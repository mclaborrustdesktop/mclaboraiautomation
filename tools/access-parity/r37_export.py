"""Export the isolated test database (NOT production, NOT the office database) into JSON for a local Access test file; also compute the expected website answers."""
import json
import sqlite3
import sys
import urllib.request
from datetime import date

DB = sys.argv[1]
OUT = sys.argv[2]
BE = "http://127.0.0.1:8000"
c = sqlite3.connect(DB)
c.row_factory = sqlite3.Row


def d(v):
    return None if v is None else str(v)[:10]


def rows(sql):
    return [dict(r) for r in c.execute(sql)]


trk = rows("""SELECT t.TrackingID, t.EmployeeID, t.PayrollCoOnSiteID, t.CustomerID, cu.CustBusName AS CustomerBusName, t.AssignYear, t.AssignWeek, t.WeekEndingDate, t.ExpenseTypeID,
              t.TotalHours, t.RegularHours, t.OvertimeHours, t.InvoiceAmount, t.WccTrackingProfit, t.SatHours, t.SunHours, t.MonHours, t.TueHours, t.WedHours, t.ThuHours, t.FriHours
              FROM tblTracking t LEFT JOIN tblCustomer cu ON cu.CustomerID = t.CustomerID""")
for r in trk:
    r["WeekEndingDate"] = d(r["WeekEndingDate"])
cw = rows("SELECT CustomerWeekID, CustomerID, AssignWeek, AssignYear, WeekEndingDate, InvoiceNum, CustomerWeekSalesmanID, InvoiceSentUserName, InvoiceSentTimestamp FROM tblCustomerWeeks")
for r in cw:
    r["WeekEndingDate"] = d(r["WeekEndingDate"])
cust = rows("SELECT CustomerID, InvoiceNote FROM tblCustomer")
sm = rows("SELECT PullDownSalesmanID, PullDownSalesmanFName, PullDownSalesmanLName FROM tblPullDownSalesman")
sick = rows("SELECT EmployeeID, EmployeeSickHoursPayrollCoOnSiteID, EmployeeSickHoursAssignYear, EmployeeSickHoursQuantity, EmployeeSickHoursZeroOut FROM tblEmployeeSickHours")
for r in sick:
    r["EmployeeSickHoursZeroOut"] = bool(r["EmployeeSickHoursZeroOut"])
yr = max(r["AssignYear"] for r in trk if r["AssignYear"])
week = json.load(urllib.request.urlopen(BE + "/api/tracking/edit-screen"))["week_ending"]
we = [r for r in cw if r["WeekEndingDate"] == week]
aw, ay = (we[0]["AssignWeek"], we[0]["AssignYear"]) if we else (None, None)
json.dump({"tracking": trk, "customerweeks": cw, "customer": cust, "salesman": sm, "sick": sick, "year": yr, "week": week, "aw": aw, "ay": ay}, open(OUT, "w", encoding="utf-8"), default=str)
print(len(trk), len(cw), len(sick), yr, week, aw, ay)
