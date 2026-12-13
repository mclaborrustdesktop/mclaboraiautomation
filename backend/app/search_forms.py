"""Two more Access search forms opened from the This Week menus, rebuilt over the website data:

  frmSickHoursSearch ("Sick Hours Report - All", cboReports)   qrySickHoursSearchHolding_Append_All + _Update (+ _Update_DaysWorked / _Update_FirstDateOnJob
                                                               behind cmdRunFilter2 / cboFillFilter)
  frmIAndTSearch     ("Tracking Search", cboAdmin)             qryIAndTSearchHolding_AppendByWeek (+ _AppendByCustomerID for the Invoice Search modes)

Sick Hours: the hours part is exact (sums of tblTracking over the weeks on or after GetSickHoursStartDate() = 7/1/2015, expense jobs excluded; earned =
Int(RegularHours * (GetSickHoursEarnedPerBlock() / GetSickHoursBlock())) = Int(Regular / 30)). The SICK HOURS USED / BALANCE / ZERO-OUT / DOLLARS columns come
from tblEmployeeSickHours, which the website is NOT approved to read: they are returned as None and listed in `unavailable_columns` (never as 0).
EmAddress and EmDOB (selected into the Access holding table) are restricted fields and are never read.

Vacation Hours (frmVacationHoursSearch) is NOT built: qryEmployee_Vacation selects the employees by tblEmployee.VacationHoursStartDate Is Not Null, and
VacationHoursStartDate / VacationHours / VacationHoursBlock (tblEmployee) and tblEmployeeVacationHours are not in the approved schema."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models as m

SICK_START = date(2015, 7, 1)      # basGlobal.gvarcSickHoursStartDate
SICK_BLOCK = 30                    # gvarcSickHoursBlock
SICK_PER_BLOCK = 1                 # gvarcSickHoursEarnedPerBlock
SICK_UNAVAILABLE = ["SickHoursUsed", "SickHoursBalance", "SickHoursEarnedPY", "SickHoursUsedPY", "SickHoursBalancePY", "ZeroOutHours", "TotalDollars", "OpenSickHours"]
DAYS = ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri")
# MinWeek - k for the first day with hours: Switch([Day6]>0, Min-6, [Day5]>0, Min-5 ... [Day0]>0, Min-0)  (Day6 = Sat ... Day0 = Fri)
FIRST_DAY_ORDER = (("SatHours", 6), ("SunHours", 5), ("MonHours", 4), ("TueHours", 3), ("WedHours", 2), ("ThuHours", 1), ("FriHours", 0))


def _d(v):
    return v.date() if isinstance(v, datetime) else v


def _f(v):
    return 0.0 if v is None else float(v)


def sick_years(db: Session) -> list[dict]:
    """cboAssignYearFilter: "*" / <ALL> first, then the distinct years (descending)."""
    ys = sorted({y for (y,) in db.execute(select(m.Tracking.AssignYear).distinct()).all() if y is not None}, reverse=True)
    return [{"value": "*", "label": "<ALL>"}] + [{"value": str(y), "label": str(y)} for y in ys]


def sick_hours(db: Session, year: str = "*", payroll_co_id: int = 0, fill: tuple[str, ...] = ()) -> dict:
    """The holding rows of "Sick Hours Report - All" for the chosen Assign Year ("*" = every year, as the form's own prompt says)."""
    T = m.Tracking
    q = (select(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear, func.sum(T.TotalHours), func.sum(T.RegularHours), func.sum(T.OvertimeHours))
         .where(T.WeekEndingDate >= SICK_START, T.ExpenseTypeID.is_(None)).group_by(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear))
    if year != "*":
        q = q.where(T.AssignYear == int(year))
    if payroll_co_id:
        q = q.where(T.PayrollCoOnSiteID == payroll_co_id)
    sums = db.execute(q).all()
    pco = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    emp = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_({s[0] for s in sums}))).scalars()} if sums else {}
    trade = {t.PullDownTradeID: t.PullDownTrade for t in db.execute(select(m.PullDownTrade)).scalars()}
    qual = {x.PullDownQualificationID: x.PullDownQualification for x in db.execute(select(m.PullDownQualification)).scalars()}
    agency = {a.PullDownReferralAgencyID: a.PullDownReferralAgency for a in db.execute(select(m.PullDownReferralAgency)).scalars()}
    # qryEmployeePayrollCoOnSite_Customer: the employee / payroll company record with its MAX tracking record (customer, last week)
    epc = {(x.EmployeeID, x.PayrollCoOnSiteID): x for x in db.execute(select(m.EmployeePayrollCoOnSite)).scalars()}
    mt = {t.TrackingID: t for t in db.execute(select(T).where(T.TrackingID.in_([x.EmployeePayrollCoOnSiteMaxTrackingID for x in epc.values() if x.EmployeePayrollCoOnSiteMaxTrackingID]))).scalars()} if epc else {}
    cust = {c.CustomerID: c.CustBusName for c in db.execute(select(m.Customer.CustomerID, m.Customer.CustBusName)).all()}
    rows = []
    for eid, pid, ay, tot, reg, ot in sums:
        e, p, x = emp.get(eid), pco.get(pid), epc.get((eid, pid))
        if e is None or p is None or x is None:          # INNER JOINs to tblEmployee, tblPullDownPayrollCoOnSite and qryEmployeePayrollCoOnSite_Customer
            continue
        last = mt.get(x.EmployeePayrollCoOnSiteMaxTrackingID)
        reg_f = _f(reg)
        rows.append({
            "key": f"{eid}-{pid}-{ay}", "EmployeeID": eid, "PayrollCoOnSiteID": pid, "PayrollCoOnSiteInitials": p.PullDownPayrollCoOnSiteInitials,
            "PayrollCoOnSiteColorID": getattr(p, "PullDownPayrollCoOnSiteColorID", None), "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName, "EmMiddle": e.EmMiddle,
            "AssignYear": ay, "TotalHoursToDate": _f(tot), "RegularHoursToDate": reg_f, "OvertimeHoursToDate": _f(ot),
            "SickHoursEarned": int(reg_f * (SICK_PER_BLOCK / SICK_BLOCK)),
            "PayRate": None if e.BaseSalary is None else float(e.BaseSalary), "TravelRate": None if e.CoExpTravelPerHr is None else float(e.CoExpTravelPerHr),
            "CustomerBusName": cust.get(last.CustomerID) if last else None, "LastWeekEndingDate": _d(x.EmployeePayrollCoOnSiteMaxWeekEndingDate),
            "ReferralAgency": agency.get(e.ReferralAgencyID), "EmQualification": qual.get(e.EmQualificationID), "EmTrade": trade.get(e.EmTradeID),
            "EmMobilePhone": e.EmMobilePhone, "FirstDateOnJob": None, "DaysWorked": None,
            **{c: None for c in SICK_UNAVAILABLE}})
    if "Days Worked" in fill:
        _days_worked(db, rows, year)
    if "First Date on Job" in fill:
        _first_date(db, rows)
    return {"rows": rows, "unavailable_columns": SICK_UNAVAILABLE, "years": sick_years(db)}


def _days_worked(db: Session, rows: list[dict], year: str) -> None:
    """qryTrackingEmployeeIDSumOfWorkDaysByYear_Append_SickHours_All + _Update_DaysWorked: per week the days with hours, summed by year."""
    T = m.Tracking
    q = (select(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear, T.AssignWeek, *[func.sum(func.coalesce(getattr(T, f"{d}Hours"), 0)) for d in DAYS])
         .where(T.WeekEndingDate >= SICK_START, T.ExpenseTypeID.is_(None)).group_by(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear, T.AssignWeek))
    if year != "*":
        q = q.where(T.AssignYear == int(year))
    tot: dict = defaultdict(int)
    for eid, pid, ay, _aw, *days in db.execute(q).all():
        tot[(eid, pid, ay)] += sum(1 for h in days if (h or 0) > 0)
    for r in rows:
        r["DaysWorked"] = tot.get((r["EmployeeID"], r["PayrollCoOnSiteID"], r["AssignYear"]), 0)


def _first_date(db: Session, rows: list[dict]) -> None:
    """qryFirstEmployeeWorkDate_Append_SickHoursStartDate_All + _Update + _Update_FirstDateOnJob: the first week on or after the start date, then its first day with hours."""
    T = m.Tracking
    ids = {r["EmployeeID"] for r in rows}
    if not ids:
        return
    mins = dict(((e, p), w) for e, p, w in db.execute(select(T.EmployeeID, T.PayrollCoOnSiteID, func.min(T.WeekEndingDate))
                .where(T.WeekEndingDate >= SICK_START, T.ExpenseTypeID.is_(None), T.EmployeeID.in_(ids)).group_by(T.EmployeeID, T.PayrollCoOnSiteID)).all())
    day_sums: dict = defaultdict(lambda: defaultdict(float))
    for t in db.execute(select(T).where(T.EmployeeID.in_(ids), T.WeekEndingDate >= SICK_START, T.ExpenseTypeID.is_(None))).scalars():
        w = mins.get((t.EmployeeID, t.PayrollCoOnSiteID))
        if w is not None and t.WeekEndingDate == w:
            for col, _k in FIRST_DAY_ORDER:
                day_sums[(t.EmployeeID, t.PayrollCoOnSiteID)][col] += float(getattr(t, col) or 0)
    first = {}
    for key, w in mins.items():
        ds = day_sums.get(key, {})
        k = next((k for col, k in FIRST_DAY_ORDER if ds.get(col, 0) > 0), None)
        first[key] = None if k is None else _d(w) - timedelta(days=k)
    for r in rows:
        r["FirstDateOnJob"] = first.get((r["EmployeeID"], r["PayrollCoOnSiteID"]))


# ------------------------------------------------------------------------------------------------ frmIAndTSearch
def tracking_search(db: Session, week_end: date | None = None, customer_id: int | None = None) -> dict:
    """qryIAndTSearchHolding_AppendByWeek (the customer weeks of one Assign Week / Year) or _AppendByCustomerID (every week of one customer):
    one row per customer week: Total = Sum(InvoiceAmount), Margin = Sum(WccTrackingProfit) / Sum(InvoiceAmount) (Null when the total is 0), the invoice number,
    the salesman of the customer week, the customer's invoice note and who sent the invoice."""
    from .seed import access_week_year

    T, CW = m.Tracking, m.CustomerWeek
    q = (select(CW, m.Customer.CustBusName, m.Customer.InvoiceNote, func.sum(T.InvoiceAmount), func.sum(T.WccTrackingProfit))
         .join(T, (T.CustomerID == CW.CustomerID) & (T.AssignWeek == CW.AssignWeek) & (T.AssignYear == CW.AssignYear))   # the customer week of the tracking row
         .join(m.Customer, m.Customer.CustomerID == T.CustomerID).group_by(CW.CustomerWeekID, m.Customer.CustBusName, m.Customer.InvoiceNote))
    if customer_id:
        q = q.where(CW.CustomerID == customer_id)
    else:
        aw, ay = access_week_year(week_end or date.today())
        q = q.where(CW.AssignWeek == aw, CW.AssignYear == ay)
    sm = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    rows = []
    for cw, name, note, total, profit in db.execute(q).all():
        s = sm.get(cw.CustomerWeekSalesmanID)
        total_f = float(total or 0)
        rows.append({"key": str(cw.CustomerWeekID), "CustomerID": cw.CustomerID, "CustomerBusName": name, "AssignWeek": cw.AssignWeek, "AssignYear": cw.AssignYear,
                     "WeekEndingDate": _d(cw.WeekEndingDate), "Total": total_f, "InvoiceNum": cw.InvoiceNum,
                     "Salesman": f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}" if s else " ",
                     "Margin": None if total_f == 0 else float(profit or 0) / total_f, "InvoiceNote": note,
                     "InvoiceSentUserName": cw.InvoiceSentUserName, "InvoiceSentTimestamp": cw.InvoiceSentTimestamp})
    return {"rows": rows}
