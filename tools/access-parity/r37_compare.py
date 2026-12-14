import json
import urllib.request

BE = "http://127.0.0.1:8000"
acc = json.load(open(r"C:\Users\COMP-2~1\AppData\Local\Temp\claude\c79ecebb85dd6a27\a6491d1f-db4f-4744-95dd-fe8771892316\scratchpad\r37_access_out.json", encoding="utf-8-sig"))
data = json.load(open(r"C:\Users\COMP-2~1\AppData\Local\Temp\claude\c79ecebb85dd6a27\a6491d1f-db4f-4744-95dd-fe8771892316\scratchpad\r37_data.json", encoding="utf-8"))
Y, week = data["year"], data["week"]


def get(path):
    return json.load(urllib.request.urlopen(urllib.request.Request(BE + path)))


bad = 0
# ---- Sick Hours
web = {(r["EmployeeID"], r["PayrollCoOnSiteID"], r["AssignYear"]): r for r in get(f"/api/tracking/sick-hours?year={Y}&fill=Days%20Worked")["rows"]}
days = {(r["EmployeeID"], r["PayrollCoOnSiteID"], r["AssignYear"]): r["SumOfWorkDays"] for r in acc["days"]}
n = 0
for a in acc["sick"]:
    k = (a["EmployeeID"], a["PayrollCoOnSiteID"], a["AssignYear"])
    w = web.get(k)
    if w is None:
        print("missing in website", k); bad += 1; continue
    pairs = [("TotalHoursToDate", "SumOfTotalHours"), ("RegularHoursToDate", "SumOfRegularHours"), ("OvertimeHoursToDate", "SumOfOvertimeHours"), ("SickHoursEarned", "SickHoursEarned"),
             ("SickHoursUsed", "SickHoursUsed"), ("ZeroOutHours", "ZeroOutHours"), ("SickHoursEarnedPY", "SickHoursEarnedPY"), ("SickHoursUsedPY", "SickHoursUsedPY")]
    for wf, af in pairs:
        if abs(float(w[wf] or 0) - float(a[af] or 0)) > 1e-4:
            print("DIFF", k, wf, w[wf], a[af]); bad += 1
    if w["DaysWorked"] != days.get(k):
        print("DIFF days", k, w["DaysWorked"], days.get(k)); bad += 1
    n += 1
print(f"Sick Hours: {n} Access rows compared with the website; extra website rows: {len(set(web) - {(a['EmployeeID'], a['PayrollCoOnSiteID'], a['AssignYear']) for a in acc['sick']})}")
# ---- Tracking Search By Week
wk = {str(r["CustomerID"]): r for r in get(f"/api/tracking/tracking-search?week={week}")["rows"]}
m = 0
for a in acc["byweek"]:
    w = wk.get(str(a["CustomerID"]))
    if w is None:
        print("byweek missing in website", a["CustomerID"], a["CustomerBusName"], a["WeekEndingDate"]); bad += 1; continue
    for wf, af in (("Total", "Total"), ("Margin", "Margin")):
        x, y = w[wf], a[af]
        if (x is None) != (y is None) or (x is not None and abs(float(x) - float(y)) > 1e-4):
            print("DIFF", a["CustomerID"], wf, x, y); bad += 1
    for wf, af in (("InvoiceNum", "InvoiceNum"), ("Salesman", "Salesman"), ("InvoiceNote", "FirstOfInvoiceNote")):
        if (w[wf] or "").strip() != (a[af] or "").strip():
            print("DIFF", a["CustomerID"], wf, repr(w[wf]), repr(a[af])); bad += 1
    m += 1
print(f"Tracking Search By Week: Access {len(acc['byweek'])} rows, website {len(wk)} rows, compared {m}")
extra = set(wk) - {str(a["CustomerID"]) for a in acc["byweek"]}
print("website-only customers:", extra)
print("MISMATCHES:", bad)
