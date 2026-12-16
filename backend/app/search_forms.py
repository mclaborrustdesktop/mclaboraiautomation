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
VACATION_MISSING = ("tblEmployee.VacationHoursStartDate, tblEmployee.VacationHours, tblEmployee.VacationHoursBlock and tblEmployeeVacationHours are not approved for the website, "
                    "so the Vacation Hours report is not available on real data (request: docs/production/this-week-sick-vacation-column-approval-request.md).")
COMPENSATION_COLUMNS = ["PayRate", "TravelRate", "TotalDollars", "CoExpVacationPerHr"]     # pay-rate / dollar columns: withheld unless the staff member holds the financials permission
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


def sick_hours(db: Session, year: str = "*", payroll_co_id: int = 0, fill: tuple[str, ...] = (), permitted: set | None = None, compensation: bool = True) -> dict:
    """The holding rows of "Sick Hours Report - All" for the chosen Assign Year ("*" = every year, as the form's own prompt says).
    SECURITY (intentional differences from Access): `permitted` = the payroll companies the request may see (Access joins qryPayrollCoOnSitePermissions in its append queries; every row here is
    one employee / payroll company / year, so a company that is not permitted never contributes a row, a total or a balance); `compensation` False withholds the pay-rate / dollar columns."""
    T = m.Tracking
    q = (select(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear, func.sum(T.TotalHours), func.sum(T.RegularHours), func.sum(T.OvertimeHours))
         .where(T.WeekEndingDate >= SICK_START, T.ExpenseTypeID.is_(None)).group_by(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear))
    if permitted is not None:
        q = q.where(T.PayrollCoOnSiteID.in_(list(permitted) or [-1]))
    if year != "*":
        q = q.where(T.AssignYear == int(year))
    if payroll_co_id:
        q = q.where(T.PayrollCoOnSiteID == payroll_co_id)
    sums = db.execute(q).all()
    pyreg: dict = {}
    if m.EmployeeSickHours is not None:                      # qryTracking_EmployeeIDSumOfHours_SickHours_All_PY: regular hours of year - 1
        pq = (select(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear, func.sum(T.RegularHours)).where(T.WeekEndingDate >= SICK_START, T.ExpenseTypeID.is_(None))
              .group_by(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear))
        if permitted is not None:
            pq = pq.where(T.PayrollCoOnSiteID.in_(list(permitted) or [-1]))
        pyreg = {(e, p, y + 1): _f(v) for e, p, y, v in db.execute(pq).all() if y is not None}
    pco = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    emp = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_({s[0] for s in sums}))).scalars()} if sums else {}
    trade = {t.PullDownTradeID: t.PullDownTrade for t in db.execute(select(m.PullDownTrade)).scalars()}
    qual = {x.PullDownQualificationID: x.PullDownQualification for x in db.execute(select(m.PullDownQualification)).scalars()}
    agency = {a.PullDownReferralAgencyID: a.PullDownReferralAgency for a in db.execute(select(m.PullDownReferralAgency)).scalars()}
    # qryEmployeePayrollCoOnSite_Customer: the employee / payroll company record with its MAX tracking record (customer, last week)
    epc = {(x.EmployeeID, x.PayrollCoOnSiteID): x for x in db.execute(select(m.EmployeePayrollCoOnSite)).scalars()}
    mt = {t.TrackingID: t for t in db.execute(select(T).where(T.TrackingID.in_([x.EmployeePayrollCoOnSiteMaxTrackingID for x in epc.values() if x.EmployeePayrollCoOnSiteMaxTrackingID]))).scalars()} if epc else {}
    cust = {c.CustomerID: c.CustBusName for c in db.execute(select(m.Customer.CustomerID, m.Customer.CustBusName)).all()}
    used, used_py = _sick_used(db) if m.EmployeeSickHours is not None else ({}, {})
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
        if m.EmployeeSickHours is not None:        # qrySickHoursSearchHolding_Update (only when the usage table is mapped: demo / isolated tests)
            r = rows[-1]
            u, z = used.get((eid, pid, ay), (0.0, 0.0))
            upy, _z = used_py.get((eid, pid, ay), (0.0, 0.0))
            r["SickHoursUsed"], r["ZeroOutHours"] = u, z
            r["SickHoursBalance"] = r["SickHoursEarned"] - u
            r["SickHoursEarnedPY"] = int(pyreg.get((eid, pid, ay), 0.0) * (SICK_PER_BLOCK / SICK_BLOCK))
            r["SickHoursUsedPY"] = upy
            r["SickHoursBalancePY"] = r["SickHoursEarnedPY"] - upy
            r["TotalDollars"] = (_f(r["PayRate"]) + _f(r["TravelRate"])) * (r["SickHoursEarned"] - u)
            r["OpenSickHours"] = "Yes" if u > 0 else "No"
    if "Days Worked" in fill:
        _days_worked(db, rows, year)
    if "First Date on Job" in fill:
        _first_date(db, rows)
    unavailable = [] if m.EmployeeSickHours is not None else list(SICK_UNAVAILABLE)
    if not compensation:
        for r in rows:
            for c in COMPENSATION_COLUMNS:
                if c in r:
                    r[c] = None
        unavailable = sorted(set(unavailable) | {c for c in COMPENSATION_COLUMNS if c != "CoExpVacationPerHr"})
    return {"rows": rows, "unavailable_columns": unavailable, "years": sick_years(db)}


def _sick_used(db: Session) -> tuple[dict, dict]:
    """qryEmployeeSickHours_SumOfEmployeeSickHoursQuantity_All and _All_PY: (used, zero-out) per employee / payroll company / year; the prior-year
    usage is keyed to the following year (year - 1 rows). Only called when tblEmployeeSickHours is mapped (isolated test data)."""
    S = m.EmployeeSickHours
    rows = db.execute(select(S.EmployeeID, S.EmployeeSickHoursPayrollCoOnSiteID, S.EmployeeSickHoursAssignYear, S.EmployeeSickHoursQuantity, S.EmployeeSickHoursZeroOut)).all()
    cur: dict = defaultdict(lambda: [0.0, 0.0])
    for e, p, y, q, z in rows:
        cur[(e, p, y)][0] += _f(q)
        if z:
            cur[(e, p, y)][1] += _f(q)
    py = {(e, p, y + 1): (v[0], v[1]) for (e, p, y), v in cur.items() if y is not None}
    return {k: (v[0], v[1]) for k, v in cur.items()}, py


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
    out: dict = {"rows": rows}
    if customer_id:
        out["contacts"] = customer_contacts(db, customer_id)
    return out


def customer_contacts(db: Session, customer_id: int) -> list[dict]:
    """qryIAndTSearchCustomerContacts_Append (the customer's contacts) / _Append_Seg (a customer billed under a flagship uses the flagship's contacts).
    The office orders by CustomerContactSort first; that column is not approved, so real data is ordered by first and last name."""
    cu = db.get(m.Customer, customer_id)
    if cu is None:
        return []
    owner = cu.FlagshipCustomerID or customer_id
    C = m.CustomerContact
    order = [C.CustomerContactFName, C.CustomerContactLName]
    if getattr(C, "CustomerContactSort", None) is not None:
        order.insert(0, C.CustomerContactSort)
    return [{"key": str(c.CustomerContactID), "CustomerContactFName": c.CustomerContactFName, "CustomerContactLName": c.CustomerContactLName,
             "CustomerContactFullName": f"{c.CustomerContactFName or ''} {c.CustomerContactLName or ''}", "CustomerContactEmail": c.CustomerContactEmail,
             "CustomerContactNotes": c.CustomerContactNotes}
            for c in db.execute(select(C).where(C.CustomerID == owner).order_by(*order)).scalars()]


def invoice_customers(db: Session) -> list[dict]:
    """cboCustomerSelectDropDown: the customers (id, name, flagship id)."""
    return [{"id": i, "name": n, "flagship": f} for i, n, f in
            db.execute(select(m.Customer.CustomerID, m.Customer.CustBusName, m.Customer.FlagshipCustomerID).order_by(m.Customer.CustBusName)).all()]


# ------------------------------------------------------------------------------------------------ frmVacationHoursSearch
def vacation_hours(db: Session, year: str = "*", payroll_co_id: int = 0, permitted: set | None = None, compensation: bool = True) -> dict:
    """"Vacation Hours Report - All": the employees with a VacationHoursStartDate, their tblTracking hours on or after that date (expense jobs excluded) by
    Assign Year and payroll company, earned = Int(Regular * (1 / VacationHoursBlock)), used = Sum(EmployeeVacationHoursQuantity) by the year of its date.
    Needs tables / columns that are not approved: returns blocked = <what is missing> on real data."""
    if m.EmployeeVacationHours is None or getattr(m.Employee, "VacationHoursStartDate", None) is None:
        return {"rows": [], "blocked": VACATION_MISSING, "years": sick_years(db)}
    T, E = m.Tracking, m.Employee
    emps = {e.EmployeeID: e for e in db.execute(select(E).where(E.VacationHoursStartDate.is_not(None))).scalars()}
    q = (select(T.EmployeeID, T.PayrollCoOnSiteID, T.AssignYear, T.WeekEndingDate, T.TotalHours, T.RegularHours, T.OvertimeHours)
         .where(T.EmployeeID.in_(list(emps) or [-1]), T.ExpenseTypeID.is_(None)))
    if year != "*":
        q = q.where(T.AssignYear == int(year))
    if payroll_co_id:
        q = q.where(T.PayrollCoOnSiteID == payroll_co_id)
    if permitted is not None:                                  # SECURITY: only the permitted companies' hours (Access: qryPayrollCoOnSitePermissions in the append queries)
        q = q.where(T.PayrollCoOnSiteID.in_(list(permitted) or [-1]))
    agg: dict = defaultdict(lambda: [0.0, 0.0, 0.0])
    for eid, pid, ay, we, tot, reg, ot in db.execute(q).all():
        if _d(we) - timedelta(days=6) < _d(emps[eid].VacationHoursStartDate):     # CDate(DateFromWeek(year, week, 6)) >= VacationHoursStartDate
            continue
        a = agg[(eid, pid, ay)]
        a[0] += _f(tot)
        a[1] += _f(reg)
        a[2] += _f(ot)
    used: dict = defaultdict(float)
    V = m.EmployeeVacationHours
    for e, p, d, qy in db.execute(select(V.EmployeeID, V.EmployeeVacationHoursPayrollCoOnSiteID, V.EmployeeVacationHoursDate, V.EmployeeVacationHoursQuantity)).all():
        if d is not None:
            used[(e, p, d.year)] += _f(qy)
    pco = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    epc = {(x.EmployeeID, x.PayrollCoOnSiteID): x for x in db.execute(select(m.EmployeePayrollCoOnSite)).scalars()}
    mt = {t.TrackingID: t for t in db.execute(select(T).where(T.TrackingID.in_([x.EmployeePayrollCoOnSiteMaxTrackingID for x in epc.values() if x.EmployeePayrollCoOnSiteMaxTrackingID]))).scalars()} if epc else {}
    cust = {c.CustomerID: c.CustBusName for c in db.execute(select(m.Customer.CustomerID, m.Customer.CustBusName)).all()}
    rows = []
    for (eid, pid, ay), (tot, reg, ot) in agg.items():
        e, p, x = emps[eid], pco.get(pid), epc.get((eid, pid))
        if p is None or x is None:
            continue
        block = e.VacationHoursBlock or 0
        earned = int(reg * (1 / block)) if block else 0
        u = used.get((eid, pid, ay), 0.0)
        pay, trv = _f(e.BaseSalary), _f(e.CoExpTravelPerHr)
        last = mt.get(x.EmployeePayrollCoOnSiteMaxTrackingID)
        rows.append({"key": f"{eid}-{pid}-{ay}", "EmployeeID": eid, "PayrollCoOnSiteID": pid, "PayrollCoOnSiteInitials": p.PullDownPayrollCoOnSiteInitials,
                     "PayrollCoOnSiteColorID": getattr(p, "PullDownPayrollCoOnSiteColorID", None), "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName,
                     "EmMiddle": e.EmMiddle, "AssignYear": ay, "TotalHoursToDate": tot, "RegularHoursToDate": reg, "OvertimeHoursToDate": ot,
                     "VacationHoursEarned": earned, "VacationHoursUsed": u, "VacationHoursBalance": earned - u, "PayRate": pay, "TravelRate": trv,
                     "TotalDollars": (pay + trv) * (earned - u), "CustomerBusName": cust.get(last.CustomerID) if last else None,
                     "OpenVacationHours": "Yes" if u > 0 else "No", "CoExpVacationPerHr": None if e.CoExpVacationPerHr is None else float(e.CoExpVacationPerHr),
                     "VacationHoursStartDate": _d(e.VacationHoursStartDate), "VacationHours": e.VacationHours, "VacationHoursBlock": e.VacationHoursBlock})
    _vacation_first_dates(db, rows, emps)
    unavailable: list = []
    if not compensation:
        for r in rows:
            for c in COMPENSATION_COLUMNS:
                r[c] = None
        unavailable = list(COMPENSATION_COLUMNS)
    return {"rows": rows, "blocked": None, "years": sick_years(db), "unavailable_columns": unavailable}


def _vacation_first_dates(db: Session, rows: list[dict], emps: dict) -> None:
    """qryFirstEmployeeWorkDate_Append_VacationHoursStartDate_All + _Update: the first week on or after the employee's VacationHoursStartDate and its first day with hours."""
    T = m.Tracking
    first: dict = {}
    for t in db.execute(select(T).where(T.EmployeeID.in_(list(emps) or [-1]), T.ExpenseTypeID.is_(None))).scalars():
        if _d(t.WeekEndingDate) - timedelta(days=6) < _d(emps[t.EmployeeID].VacationHoursStartDate):
            continue
        k = (t.EmployeeID, t.PayrollCoOnSiteID)
        w = _d(t.WeekEndingDate)
        cur = first.get(k)
        if cur is None or w < cur[0]:
            first[k] = [w, defaultdict(float)]
        if first[k][0] == w:
            for col, _k in FIRST_DAY_ORDER:
                first[k][1][col] += float(getattr(t, col) or 0)
    for r in rows:
        f = first.get((r["EmployeeID"], r["PayrollCoOnSiteID"]))
        r["FirstDateOnJob"] = None
        if f:
            k = next((k for col, k in FIRST_DAY_ORDER if f[1].get(col, 0) > 0), None)
            r["FirstDateOnJob"] = None if k is None else f[0] - timedelta(days=k)
        r["FirstWeekEndingDatePayrollCoOnSite"] = f[0] if f else None


# ------------------------------------------------------------------------------------------------ Class B: frmActiveCustomersSearch / frmWCCOnSiteSearch
def active_customers(db: Session, week_end: date) -> list[dict]:
    """frmActiveCustomersSearch ("Active Customers"), cmdRefresh_Click: the customers that have a customer week ending on `week_end`
    (tblCustomerWeeks JOIN tblCustomer), each with its previous customer week (the newest earlier week) and
    TrackingStatus = IIf(Previous Is Null, "New", IIf(Previous = WeekEnding - 7, "Existing", "Returning")). Default order of the form: CustBusName."""
    from .seed import access_week_year

    aw, ay = access_week_year(week_end)
    CW = m.CustomerWeek
    cur = db.execute(select(CW.CustomerID, m.Customer.CustBusName, func.max(CW.WeekEndingDate)).join(m.Customer, m.Customer.CustomerID == CW.CustomerID)
                     .where(CW.AssignWeek == aw, CW.AssignYear == ay).group_by(CW.CustomerID, m.Customer.CustBusName)).all()
    ids = [c[0] for c in cur]
    prev: dict = {}
    if ids:
        for cid, mx in db.execute(select(CW.CustomerID, func.max(CW.WeekEndingDate)).where(
                CW.CustomerID.in_(ids), (CW.AssignYear < ay) | ((CW.AssignYear == ay) & (CW.AssignWeek < aw))).group_by(CW.CustomerID)).all():
            prev[cid] = _d(mx)
    rows = []
    for cid, name, we in cur:
        p = prev.get(cid)
        status = "New" if p is None else "Existing" if p == week_end - timedelta(days=7) else "Returning"
        rows.append({"key": str(cid), "CustomerID": cid, "CustBusName": name, "WeekEndingDate": week_end, "WeekEndingDatePrevious": p, "TrackingStatus": status})
    rows.sort(key=lambda r: (r["CustBusName"] or "").lower())
    return rows


def wcc_on_site(db: Session, week_end: date) -> list[dict]:
    """frmWCCOnSiteSearch ("WCC On Site"): qryWCCOnSiteSearchHoldingData_Append (TrackingID, WCCDesc of the week's assignments) then
    qryWCCOnSiteSearchHolding_Append: Count(TrackingID) per WCCDesc. Default order of the form: WCCDesc (the form opens with no data until a refresh)."""
    from .seed import access_week_year

    aw, ay = access_week_year(week_end)
    T = m.Tracking
    rows = [{"key": desc if desc is not None else "", "WCCDesc": desc, "CountOfTrackingID": n}
            for desc, n in db.execute(select(T.WCCDesc, func.count(T.TrackingID)).where(T.AssignWeek == aw, T.AssignYear == ay).group_by(T.WCCDesc)).all()]
    rows.sort(key=lambda r: (r["WCCDesc"] is not None, (r["WCCDesc"] or "").lower()))
    return rows
