"""Class B report search forms rebuilt from their Access VBA (the FillXxxSearchHolding procedures and the saved queries), over APPROVED tables and columns only.

Round 44 batch A: frmInvoicesByWeekSearch ("Invoices by Week Report"), frmMarginByWeekSearch ("Margin by Week Report").
Both: 14 week columns (mintcNumWeeks), Start Week Ending = the LATEST week (week 1) and each next column one week earlier (DateAdd("ww", 1 - n, Start)); End = Start - 13 weeks;
the form opens with no data until Start is entered and Refresh is pressed (cmdRefresh validates "Please enter a value for Start Week Ending Friday.")."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import models as m
from .access_reports import round_to_larger

NUM_WEEKS = 14


def permitted_pcos(db: Session, user) -> set:
    """qryPayrollCoOnSitePermissions: the payroll companies on site this office staff member may see (tblPayrollCoOnSitePermissions). INNER JOIN semantics: no rows = no data."""
    return {p for (p,) in db.execute(select(m.PayrollCoOnSitePermission.PayrollCoOnSiteID).where(m.PayrollCoOnSitePermission.OfficeStaffID == user.OfficeStaffID)).all()}


def feature_pcos(db: Session, user) -> set:
    """The OLDER company-permission model: FeaturePermission(me, "Payroll Company On Site", <PullDownPayrollCoOnSiteID>) = tblOfficeStaffPermission x tblFeature (ObjectName, ControlName =
    the company id, FeatureActive). Access uses it for pick-lists (qryPullDownPayrollCoOnSite_Permissions: Employee Quick Search rows, the WCC report's company box). It is a separate set of
    rows from tblPayrollCoOnSitePermissions and is NOT assumed to grant the same companies."""
    out = set()
    for (cn,) in db.execute(select(m.Feature.ControlName).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID)
                            .where(m.OfficeStaffPermission.OfficeStaffID == user.OfficeStaffID, m.Feature.ObjectName == "Payroll Company On Site", m.Feature.FeatureActive.is_(True))).all():
        if cn is not None and str(cn).strip().isdigit():
            out.add(int(str(cn).strip()))
    return out


def _d(v):
    return v.date() if isinstance(v, datetime) else v


def week_columns(start: date, n: int = NUM_WEEKS) -> list[date]:
    """Column n (1-based) holds the week ending DateAdd("ww", 1 - n, Start)."""
    return [start - timedelta(days=7 * i) for i in range(n)]


def _customers(db: Session, ids) -> dict:
    cu = {c.CustomerID: c for c in db.execute(select(m.Customer).where(m.Customer.CustomerID.in_(list(ids) or [-1]))).scalars()}
    types = {t.PullDownCustomerTypeID: t.PullDownCustomerType for t in db.execute(select(m.PullDownCustomerType)).scalars()}
    return cu, types


def _salesman_initials(db: Session) -> dict:
    """qryInvoicesByWeekSearchHolding_UpdateSalesman: tblPullDownSalesman INNER JOIN tblOfficeStaff ON OfficeStaffID -> Initials, keyed by PullDownSalesmanID."""
    staff = {s.OfficeStaffID: s.Initials for s in db.execute(select(m.OfficeStaff)).scalars()}
    return {s.PullDownSalesmanID: staff.get(s.OfficeStaffID) for s in db.execute(select(m.PullDownSalesman)).scalars() if s.OfficeStaffID in staff}


def invoices_by_week(db: Session, start: date, end: date | None = None) -> list[dict]:
    """FillInvoicesByWeekSearchHolding: Sum(InvoiceAmount) per customer and week (tblTracking, Between End And Start), a row per customer that has any, week columns
    rounded RoundToLarger(.., 4), WeekInvoicesTotal = the sum of the 14 columns; rows whose total is 0 are deleted; CustomerType and Salesman (initials) added.
    Default sort of the form: CustBusName."""
    weeks = week_columns(start)
    end = end or weeks[-1]                              # txtEndWeekEndingDate (default Start - 13 weeks); only the raw range follows it, the 14 columns follow Start
    T = m.Tracking
    per: dict = defaultdict(dict)
    for cid, we, tot in db.execute(select(T.CustomerID, T.WeekEndingDate, func.sum(T.InvoiceAmount)).where(T.WeekEndingDate.between(end, start)).group_by(T.CustomerID, T.WeekEndingDate)).all():
        per[cid][_d(we)] = float(tot or 0)
    cu, types = _customers(db, per)
    sal = _salesman_initials(db)
    rows = []
    for cid, byweek in per.items():
        c = cu.get(cid)
        if c is None:                                   # INNER JOIN tblCustomer
            continue
        row = {"key": str(cid), "CustomerID": cid, "CustBusName": c.CustBusName, "CustomerType": types.get(c.CustomerTypeID), "SalesmanID": c.SalesmanID,
               "Salesman": sal.get(c.SalesmanID)}
        total = 0.0
        for n, w in enumerate(weeks, 1):
            v = byweek.get(w)
            row[f"WeekInvoices{n:02d}"] = None if v is None else round_to_larger(v, 4)
            total += row[f"WeekInvoices{n:02d}"] or 0
        row["WeekInvoicesTotal"] = total
        if total != 0:
            rows.append(row)
    rows.sort(key=lambda r: (r["CustBusName"] or "").lower())
    return rows


def margin_by_week(db: Session, start: date, end: date | None = None) -> list[dict]:
    """FillMarginByWeekSearchHolding: per customer and week Margin = IIf(Sum(InvoiceAmount) = 0, Null, Sum(WccTrackingProfit) / Sum(InvoiceAmount)), the 14 week columns
    RoundToLarger(.., 4); customers whose WEEK 1 margin is Null are deleted (the VBA's own rule)."""
    weeks = week_columns(start)
    end = end or weeks[-1]                              # txtEndWeekEndingDate (default Start - 13 weeks); only the raw range follows it, the 14 columns follow Start
    T = m.Tracking
    per: dict = defaultdict(dict)
    for cid, we, inv, prof in db.execute(select(T.CustomerID, T.WeekEndingDate, func.sum(T.InvoiceAmount), func.sum(T.WccTrackingProfit))
                                         .where(T.WeekEndingDate.between(end, start)).group_by(T.CustomerID, T.WeekEndingDate)).all():
        inv = float(inv or 0)
        per[cid][_d(we)] = None if inv == 0 else float(prof or 0) / inv
    cu, _types = _customers(db, per)
    rows = []
    for cid, byweek in per.items():
        c = cu.get(cid)
        if c is None:
            continue
        row = {"key": str(cid), "CustomerID": cid, "CustBusName": c.CustBusName}
        for n, w in enumerate(weeks, 1):
            row[f"WeekMargin{n:02d}"] = None if byweek.get(w) is None else round_to_larger(byweek[w], 4)
        if row["WeekMargin01"] is not None:
            rows.append(row)
    rows.sort(key=lambda r: (r["CustBusName"] or "").lower())
    return rows


# ------------------------------------------------------------------------------------------------ batch B: frmCheckWeeklyRatesSearch
def check_weekly_rates(db: Session, week_end: date, permitted: set | None = None) -> dict:
    """"Check Weekly Rates": qryCheckWeeklyRatesSearchHolding_Append (every tblTracking assignment of the week, ordered CustomerBusName, WeekEndingDate, EmFirstName, EmLastName, EmMiddle)
    + _UpdateContractFullName (the customer's ContractSalesman) + _UpdateSalesmanID (tblCustomerWeeks.CustomerWeekSalesmanID of the same customer week) + _Update (payroll company initials /
    colour) + _UpdateMisc (MarginDollars = RoundToLarger(BillRate * Margin / 100, 2)); Margin = tblTracking.TrackMargin. The customer / employee names are read from tblCustomer /
    tblEmployee (tblTracking's denormalized name columns are not approved: the same values by join). The payroll-company permission join of the query is not applied (shared website access)."""
    from .seed import access_week_year

    aw, ay = access_week_year(week_end)
    T = m.Tracking
    trs = [t for t in db.execute(select(T).where(T.AssignWeek == aw, T.AssignYear == ay)).scalars().all() if permitted is None or t.PayrollCoOnSiteID in permitted]   # INNER JOIN qryPayrollCoOnSitePermissions
    cu = {c.CustomerID: c for c in db.execute(select(m.Customer).where(m.Customer.CustomerID.in_({t.CustomerID for t in trs} or {-1}))).scalars()}
    em = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_({t.EmployeeID for t in trs} or {-1}))).scalars()}
    pco = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    sm = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman).order_by(m.PullDownSalesman.PullDownSalesmanSort)).scalars()}
    full = lambda s_: f"{s_.PullDownSalesmanFName or ''} {s_.PullDownSalesmanLName or ''}"  # noqa: E731
    cw = {(w.CustomerID): w.CustomerWeekSalesmanID for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay)).scalars()}
    rows = []
    for t in trs:
        c, e, p = cu.get(t.CustomerID), em.get(t.EmployeeID), pco.get(t.PayrollCoOnSiteID)
        margin = t.TrackMargin
        csid = c.ContractSalesmanID if c else None
        rows.append({
            "key": str(t.TrackingID), "TrackingID": t.TrackingID, "CustomerID": t.CustomerID, "CustomerBusName": c.CustBusName if c else None, "WeekEndingDate": _d(t.WeekEndingDate),
            "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear, "EmployeeID": t.EmployeeID, "PayrollCoOnSiteID": t.PayrollCoOnSiteID,
            "EmFirstName": e.EmFirstName if e else None, "EmLastName": e.EmLastName if e else None, "EmMiddle": e.EmMiddle if e else None,
            "PayRate": t.PayRate, "GradeChange": t.GradeChange, "BillRate": t.BillRate, "Margin": margin, "Grade": t.Grade,
            "CoExpHealthInsPerHr": t.CoExpHealthInsPerHr, "CoExpTravelPerHr": t.CoExpTravelPerHr, "CoExpVacationPerHr": t.CoExpVacationPerHr, "CoExpOther3PerHr": t.CoExpOther3PerHr,
            "CoExpSchoolingPerHr": t.CoExpSchoolingPerHr, "CoExpToolsPerHr": t.CoExpToolsPerHr, "CoExpSpare1PerHr": t.CoExpSpare1PerHr, "CoExpSpare2PerHr": t.CoExpSpare2PerHr,
            "CoExpParkingPerHr": t.CoExpParkingPerHr, "SickTime": t.SickTime, "AssignmentUserName": t.AssignmentUserName, "AssignmentTimestamp": t.AssignmentTimestamp,
            "PayrollCoOnSiteInitials": p.PullDownPayrollCoOnSiteInitials if p else None, "PayrollCoOnSiteColorID": getattr(p, "PullDownPayrollCoOnSiteColorID", None) if p else None,
            "ContractSalesmanFullName": full(sm[csid]) if csid in sm else None, "SalesmanID": cw.get(t.CustomerID),
            "MarginDollars": None if t.BillRate is None or margin is None else round_to_larger(float(t.BillRate) * float(margin) / 100, 2)})
    rows.sort(key=lambda r: ((r["CustomerBusName"] or "").lower(), str(r["WeekEndingDate"]), (r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower(), (r["EmMiddle"] or "").lower()))
    return {"rows": rows, "salesmen": [{"id": k, "name": full(v)} for k, v in sm.items()],
            "payroll_cos": [{"id": k, "initials": v.PullDownPayrollCoOnSiteInitials} for k, v in pco.items() if permitted is None or k in permitted]}


def set_customer_salesman(db: Session, customer_id: int, week_end: date, salesman_id: int | None) -> dict:
    """cboSalesmanID_AfterUpdate: tblCustomer.SalesmanID for the customer, and CustomerWeekSalesmanID of every customer week ending on or after the row's week."""
    c = db.get(m.Customer, customer_id)
    if c is None:
        raise ValueError("unknown customer")
    c.SalesmanID = salesman_id
    n = 0
    for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == customer_id)).scalars():
        if _d(w.WeekEndingDate) >= week_end:
            w.CustomerWeekSalesmanID = salesman_id
            n += 1
    db.flush()
    return {"customer_weeks_updated": n}


# ------------------------------------------------------------------------------------------------ batch C: Employee Hours By Week / By Month
def hours_years(db: Session) -> list[int]:
    """cboYearNumFilter: SELECT DISTINCT AssignYear FROM tblCustomerWeeks (descending, after "<Select Year>")."""
    return sorted({y for (y,) in db.execute(select(m.CustomerWeek.AssignYear).distinct()).all() if y}, reverse=True)


def employee_hours(db: Session, kind: str, year: int, quarter: str | None = None, start: date | None = None, end: date | None = None,
                   hours_type: str = "Regular Hours", work_hours: str | None = None, permitted: set | None = None) -> list[dict]:
    """FillEmployeeHoursByWeekNumData + FillEmployeeHoursByWeekSearchHolding (kind="week", 53 week columns) / ...ByMonth... (kind="month", 12 columns).
    tblTracking rows with ExpenseTypeID Is Null are summed per employee / payroll company / week-ending, day by day (Sat..Fri = week ending - 6..0); a day counts when its hours are > 0
    and its date lies in the year; WeekNum = the Access "ww" week with the weekday of Jan 1 as first day of week, MonthNum / Quarter from the date. The filters (quarter, start / end
    date on the day) restrict the rows summed; "Regular Hours" caps each week's sum at 40 (weeks only); WorkDays = Int(total / 8) after the cap; DaysOnSite = count of day rows;
    Work Hours "Less than 30" / "30 or More" zero the weeks on the other side of 30 (weeks only) AFTER those two; a row whose columns total 0 is dropped.
    The payroll-company permission join is not applied (shared website access). Names are read from tblEmployee."""
    T = m.Tracking
    fields = (("SatHours", 6), ("SunHours", 5), ("MonHours", 4), ("TueHours", 3), ("WedHours", 2), ("ThuHours", 1), ("FriHours", 0))
    jan1 = date(year, 1, 1)
    lo, hi = date(year - 1, 12, 1), date(year + 1, 1, 31)
    per: dict = defaultdict(lambda: defaultdict(float))
    days: dict = defaultdict(int)
    q = select(T.EmployeeID, T.PayrollCoOnSiteID, T.WeekEndingDate, *[getattr(T, f) for f, _ in fields]).where(T.ExpenseTypeID.is_(None), T.WeekEndingDate.between(lo, hi))
    agg: dict = defaultdict(lambda: [0.0] * 7)
    for r in db.execute(q).all():
        if permitted is not None and r[1] not in permitted:      # INNER JOIN qryPayrollCoOnSitePermissions
            continue
        a = agg[(r[0], r[1], _d(r[2]))]
        for i in range(7):
            a[i] += float(r[3 + i] or 0)
    for (emp, pco, we), hrs in agg.items():
        for (f, back), h in zip(fields, hrs):
            if h <= 0:
                continue
            d = we - timedelta(days=back)
            if d.year != year:
                continue
            if quarter and quarter not in ("<Quarter>", "") and (d.month - 1) // 3 + 1 != int(quarter[-1]):
                continue
            if (start and d < start) or (end and d > end):
                continue
            col = ((d - jan1).days // 7 + 1) if kind == "week" else d.month
            per[(emp, pco)][col] += h
            days[(emp, pco)] += 1
    n = 53 if kind == "week" else 12
    P = "WeekHours" if kind == "week" else "MonthHours"
    names = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_({k[0] for k in per} or {-1}))).scalars()}
    pcs = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    rows = []
    for (emp, pco), cols in per.items():
        cols = dict(cols)
        if kind == "week" and hours_type == "Regular Hours":
            cols = {k: min(v, 40.0) for k, v in cols.items()}
        work_days = int(sum(cols.values()) // 8)
        if kind == "week" and work_hours == "Less than 30":
            cols = {k: (0.0 if v >= 30 else v) for k, v in cols.items()}
        elif kind == "week" and work_hours == "30 or More":
            cols = {k: (0.0 if v < 30 else v) for k, v in cols.items()}
        total = sum(cols.values())
        if total == 0:
            continue
        e, p = names.get(emp), pcs.get(pco)
        row = {"key": f"{emp}|{pco}", "EmployeeID": emp, "PayrollCoOnSiteID": pco, "EmFirstName": e.EmFirstName if e else None, "EmLastName": e.EmLastName if e else None,
               "EmMiddle": e.EmMiddle if e else None, "PayrollCoOnSiteInitials": p.PullDownPayrollCoOnSiteInitials if p else None,
               "PayrollCoOnSiteColorID": getattr(p, "PullDownPayrollCoOnSiteColorID", None) if p else None, "WorkDays": work_days, "DaysOnSite": days[(emp, pco)],
               f"{P}Total": total}
        for i in range(1, n + 1):
            row[f"{P}{i:02d}"] = cols.get(i)
        rows.append(row)
    rows.sort(key=lambda r: ((r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower(), (r["EmMiddle"] or "").lower(), (r["PayrollCoOnSiteInitials"] or "").lower()))
    return rows


# ------------------------------------------------------------------------------------------------ batch D: frmFullTimeEmployeesByMonthSearch
FULL_TIME_HOURS = 130


def full_time_employees_by_month(db: Session, year: int, permitted: set | None = None) -> dict:
    """FillFullTimeEmployeesByMonthSearchHolding: the per-day hours of the year (tblTracking, ExpenseTypeID Null; employees on tblEmployeeExcludeFromReports removed -
    EmployeeExcludeFromReports_Fill / _DeleteData) summed per employee / payroll company / month; per payroll company and month: Employees = count, EmployeesFullTime = count with
    >= 130 hours, EmployeesPartTime = count < 130, PartTimeHours = their hours, EmployeesFullTimeEquivalent = Int(PartTimeHours / 130), TotalEmployeesFullTime = FT + FTE. A row exists for
    every (payroll company, month) pair seen in the year's data. Sorted YearNum, PayrollCoOnSiteInitials, MonthNum.
    tblEmployeeB.EmployeeExcludeFromReports is NOT an approved column: on real data the report is blocked (`blocked` is set) instead of counting excluded employees."""
    if m.EmployeeBRow is None:
        return {"rows": [], "blocked": "Full-Time Employees by Month removes the employees marked Exclude From Reports (tblEmployeeExcludeFromReports <- tblEmployeeB.EmployeeExcludeFromReports), which is not an approved column. "
                                        "Counting them would give different numbers than Access, so the report stays closed until that column is approved."}
    excluded = {e for (e,) in db.execute(select(m.EmployeeBRow.EmployeeID).where(m.EmployeeBRow.EmployeeExcludeFromReports.is_(True))).all()}
    T = m.Tracking
    fields = (("SatHours", 6), ("SunHours", 5), ("MonHours", 4), ("TueHours", 3), ("WedHours", 2), ("ThuHours", 1), ("FriHours", 0))
    agg: dict = defaultdict(lambda: [0.0] * 7)
    for r in db.execute(select(T.EmployeeID, T.PayrollCoOnSiteID, T.WeekEndingDate, *[getattr(T, f) for f, _ in fields])
                        .where(T.ExpenseTypeID.is_(None), T.WeekEndingDate.between(date(year - 1, 12, 1), date(year + 1, 1, 31)))).all():
        if r[0] in excluded or (permitted is not None and r[1] not in permitted):   # INNER JOIN qryPayrollCoOnSitePermissions
            continue
        a = agg[(r[0], r[1], _d(r[2]))]
        for i in range(7):
            a[i] += float(r[3 + i] or 0)
    per: dict = defaultdict(float)                       # (employee, payco, month) -> hours
    for (emp, pco, we), hrs in agg.items():
        for (f, back), h in zip(fields, hrs):
            d = we - timedelta(days=back)
            if h > 0 and d.year == year:
                per[(emp, pco, d.month)] += h
    months = sorted({k[2] for k in per})
    pcos = sorted({k[1] for k in per}, key=lambda x: (x is None, x))
    pc = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    import calendar

    rows = []
    for pco in pcos:
        for mo in months:
            hrs = [h for (e, p, mm), h in per.items() if p == pco and mm == mo]
            ft = [h for h in hrs if h >= FULL_TIME_HOURS]
            pt = [h for h in hrs if h < FULL_TIME_HOURS]
            pth = sum(pt) if pt else None
            fte = None if pth is None else int(pth // FULL_TIME_HOURS)
            p = pc.get(pco)
            rows.append({"key": f"{year}|{pco}|{mo:02d}", "YearNum": year, "PayrollCoOnSiteID": pco, "MonthNum": f"{mo:02d}", "MonthDesc": calendar.month_name[mo],
                         "PayrollCoOnSiteInitials": p.PullDownPayrollCoOnSiteInitials if p else None, "PayrollCoOnSiteColorID": getattr(p, "PullDownPayrollCoOnSiteColorID", None) if p else None,
                         "Employees": len(hrs) or None, "EmployeesFullTime": len(ft) or None, "EmployeesPartTime": len(pt) or None, "PartTimeHours": pth,
                         "EmployeesFullTimeEquivalent": fte, "TotalEmployeesFullTime": (len(ft) or 0) + (fte or 0)})
    rows.sort(key=lambda r: (r["YearNum"], (r["PayrollCoOnSiteInitials"] or "").lower(), r["MonthNum"]))
    return {"rows": rows}


# ------------------------------------------------------------------------------------------------ batch D: frmYearlyRevenueSearch
YEARLY_MAX_YEARS = 15


def yearly_revenue(db: Session, today: date | None = None) -> dict:
    """FillYearlyRevenueSearchHolding: one row per tblCustomer (customer data, customer type, salesman "First Last"); the revenue crosstab = Sum(tblTracking.InvoiceAmount) per customer and
    AssignYear for the years Year(Date) - 15 .. Year(Date) that exist in the data; the n-th year (ascending) fills Revenue{n}, the last one is captioned "YTD <year>"; RevenueTotal =
    the Nz sum of the columns (Null when 0); CustomerSince / LastWeekEndingDate = first / last tblCustomerWeeks week; FirstWeekEndingDate = first tblTracking week with hours;
    CustEntryDate = CustEntryTimestamp. With no tracking data in the range the holding keeps just the customers and Access says "There was no Tracking data in the date range."."""
    today = today or date.today()
    T = m.Tracking
    lo, hi = today.year - YEARLY_MAX_YEARS, today.year
    sums: dict = defaultdict(lambda: defaultdict(lambda: None))
    years: set = set()
    for cid, ay, tot in db.execute(select(T.CustomerID, T.AssignYear, func.sum(T.InvoiceAmount)).where(T.AssignYear.between(lo, hi)).group_by(T.CustomerID, T.AssignYear)).all():
        years.add(ay)
        sums[cid][ay] = None if tot is None else float(tot)
    years_sorted = sorted(y for y in years if y is not None)
    cw = {cid: (mn, mx) for cid, mn, mx in db.execute(select(m.CustomerWeek.CustomerID, func.min(m.CustomerWeek.WeekEndingDate), func.max(m.CustomerWeek.WeekEndingDate)).group_by(m.CustomerWeek.CustomerID)).all()}
    hours = or_(*[func.coalesce(getattr(T, f), 0) > 0 for f in ("SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours")])
    first = {cid: mn for cid, mn in db.execute(select(T.CustomerID, func.min(T.WeekEndingDate)).where(hours).group_by(T.CustomerID)).all()}
    types = {t.PullDownCustomerTypeID: t.PullDownCustomerType for t in db.execute(select(m.PullDownCustomerType)).scalars()}
    sm = {s.PullDownSalesmanID: f"{s.PullDownSalesmanFName or ''} {s.PullDownSalesmanLName or ''}" for s in db.execute(select(m.PullDownSalesman)).scalars()}
    rows = []
    cq = select(m.Customer.CustomerID, m.Customer.CustBusName, m.Customer.Street, m.Customer.City, m.Customer.State, m.Customer.CustomerTypeID, m.Customer.SalesmanID, m.Customer.CustEntryTimestamp)
    for c in db.execute(cq).all():                      # only the columns the holding table gets (107,881 customers on the real data)
        row = {"key": str(c.CustomerID), "CustomerID": c.CustomerID, "CustBusName": c.CustBusName, "Street": c.Street, "City": c.City, "State": c.State,
               "CustomerTypeID": c.CustomerTypeID, "CustomerType": types.get(c.CustomerTypeID), "SalesmanID": c.SalesmanID, "Salesman": sm.get(c.SalesmanID),
               "CustomerSince": _d(cw[c.CustomerID][0]) if c.CustomerID in cw else None, "LastWeekEndingDate": _d(cw[c.CustomerID][1]) if c.CustomerID in cw else None,
               "FirstWeekEndingDate": _d(first[c.CustomerID]) if c.CustomerID in first else None, "CustEntryDate": c.CustEntryTimestamp}
        total = 0.0
        for n in range(1, YEARLY_MAX_YEARS + 2):
            v = sums[c.CustomerID].get(years_sorted[n - 1]) if c.CustomerID in sums and n <= len(years_sorted) else None
            if v is not None:                          # an empty year cell is simply absent (107,881 customers x 16 columns would be ~65 MB of nulls)
                row[f"Revenue{n:02d}"] = v
            total += v or 0
        row["RevenueTotal"] = total or None
        rows.append(row)
    rows.sort(key=lambda r: (r["CustBusName"] or "").lower())
    caps = [f"YTD {y}" if i == len(years_sorted) - 1 else str(y) for i, y in enumerate(years_sorted)]
    return {"rows": rows, "years": years_sorted, "captions": caps, "message": None if years_sorted else "There was no Tracking data in the date range."}


# ------------------------------------------------------------------------------------------------ batch D: frmEmployeeReviewSearch
def employee_reviews(db: Session, weeks_assigned: bool = False) -> list[dict]:
    """qryEmployeeReviewSearchHolding_Append + the _Update queries: one row per employee and review GROUP (employee notes of type 7; GroupNum = the review complete date as yyyymmdd, 99999999 while not
    completed). ReviewRequests = count of the group's notes with a request date; ReviewRequestDate / ReviewScheduleDate = the group's latest dates; the user names (and the review type of the
    request) come from the note carrying that date; EmployeeNotesCount = all of the employee's notes; FullName = "First Last"; EmployeeNotesHistory = "Notes". FirstWeekAssigned / LastWeekAssigned
    stay empty until the Access button "First and Last Weeks Assigned" (cmdFirstAndLastWeeksAssigned: min / max tblTracking.WeekEndingDate with TotalHours > 0). The health insurance notes
    column is restricted health information and is never read. Sorted FullName, GroupNum."""
    N = m.EmployeeNote
    notes = db.execute(select(N).where(N.EmployeeNoteTypeID == 7).order_by(N.EmployeeNoteID)).scalars().all()
    allcount = {e: c for e, c in db.execute(select(N.EmployeeID, func.count(N.EmployeeNoteID)).group_by(N.EmployeeID)).all()}
    types = {t.PullDownEmployeeReviewTypeID: t.PullDownEmployeeReviewType for t in db.execute(select(m.PullDownEmployeeReviewType)).scalars()}
    emp = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_({n.EmployeeID for n in notes} or {-1}))).scalars()}
    groups: dict = {}
    for n in notes:
        cd = _d(n.EmployeeNoteReviewCompleteDate)
        gn = 99999999 if cd is None else int(cd.strftime("%Y%m%d"))
        groups.setdefault((n.EmployeeID, gn), []).append(n)
    first_last: dict = {}
    if weeks_assigned:
        T = m.Tracking
        for e, mn, mx in db.execute(select(T.EmployeeID, func.min(T.WeekEndingDate), func.max(T.WeekEndingDate)).where(T.TotalHours > 0).group_by(T.EmployeeID)).all():
            first_last[e] = (_d(mn), _d(mx))

    def latest(ns, attr):
        vals = [getattr(n, attr) for n in ns if getattr(n, attr) is not None]
        return max(vals) if vals else None

    rows = []
    for (eid, gn), ns in groups.items():
        e = emp.get(eid)
        if e is None:                                      # INNER JOIN tblEmployee
            continue
        rq, sc = latest(ns, "EmployeeNoteReviewRequestDate"), latest(ns, "EmployeeNoteReviewScheduleDate")
        cd = _d(ns[0].EmployeeNoteReviewCompleteDate)
        rq_note = [n for n in ns if rq is not None and n.EmployeeNoteReviewRequestDate == rq]
        sc_note = [n for n in ns if sc is not None and n.EmployeeNoteReviewScheduleDate == sc]
        cd_note = [n for n in ns if cd is not None and _d(n.EmployeeNoteReviewCompleteDate) == cd]
        fl = first_last.get(eid, (None, None))
        rows.append({"key": f"{eid}|{gn}", "EmployeeID": eid, "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmLastName": e.EmLastName, "GroupNum": gn,
                     "FullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}",
                     "ReviewRequests": sum(1 for n in ns if n.EmployeeNoteReviewRequestDate is not None) or None,
                     "ReviewRequestDate": _d(rq), "ReviewRequestDateUserName": rq_note[-1].EmployeeNoteUserName if rq_note else None,
                     "ReviewType": types.get(rq_note[-1].EmployeeNoteReviewTypeID) if rq_note else None,
                     "ReviewScheduleDate": _d(sc), "ReviewScheduleDateUserName": sc_note[-1].EmployeeNoteUserName if sc_note else None,
                     "ReviewCompleteDate": cd, "ReviewCompleteDateUserName": cd_note[-1].EmployeeNoteUserName if cd_note else None,
                     "EmployeePayrollCoOnSiteHealthInsuranceNotes": None, "EmployeeNotesCount": allcount.get(eid), "EmployeeNotesHistory": "Notes",
                     "FirstWeekAssigned": fl[0], "LastWeekAssigned": fl[1]})
    rows.sort(key=lambda r: (r["FullName"].lower(), r["GroupNum"]))
    return rows


# ------------------------------------------------------------------------------------------------ round 47: frmMultipleJobsPerEmployeeSearch
def multiple_jobs(db: Session, week_end: date, pcos: set | None = None) -> list[dict]:
    """qryMultipleJobsPerEmployeeSearchCount + _Append + _UpdateMisc + SetNotMostRecent: the employees with MORE THAN ONE project (Count(ProjectID) > 1) on tblTracking rows of the week, every
    one of their assignment rows (INNER JOIN tblCustomerWeeks of the same customer week and tblEmployee, LEFT JOIN salesman -> office staff initials). tblTracking.CustomerBusName / SiteName
    (denormalized copies) are read from tblCustomer.CustBusName / tblProject.SiteName. NotMostRecent = "X" on every row of an employee except the newest AssignmentTimestamp.
    Appended in the query's ORDER BY (first name, last name, EmployeeID); the form sorts by first name, last name, middle, customer, site."""
    T = m.Tracking
    q = select(T).where(T.WeekEndingDate == week_end)
    if pcos is not None:          # SECURITY FILTER (intentional difference from the Access query): only the permitted payroll companies' assignments take part - in the count too, so an unauthorized company's job never makes an employee appear
        q = q.where(T.PayrollCoOnSiteID.in_(list(pcos) or [-1]))
    rows = db.execute(q).scalars().all()
    count: dict = defaultdict(int)
    for t in rows:
        if t.ProjectID is not None:
            count[t.EmployeeID] += 1
    multi = {e for e, n in count.items() if n > 1}
    cu = {c.CustomerID: c for c in db.execute(select(m.Customer).where(m.Customer.CustomerID.in_({t.CustomerID for t in rows if t.EmployeeID in multi} or {-1}))).scalars()}
    pr = {p.ProjectID: p for p in db.execute(select(m.Project).where(m.Project.ProjectID.in_({t.ProjectID for t in rows if t.EmployeeID in multi and t.ProjectID} or {-1}))).scalars()}
    em = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_(multi or {-1}))).scalars()}
    cw = {(w.CustomerID, w.AssignYear, w.AssignWeek): w for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID.in_(set(cu) or {-1}))).scalars()}
    sal = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    staff = {o.OfficeStaffID: o.Initials for o in db.execute(select(m.OfficeStaff)).scalars()}
    out = []
    for t in rows:
        if t.EmployeeID not in multi:
            continue
        w, e = cw.get((t.CustomerID, t.AssignYear, t.AssignWeek)), em.get(t.EmployeeID)
        if w is None or e is None:                       # INNER JOIN tblCustomerWeeks / tblEmployee
            continue
        s_ = sal.get(w.CustomerWeekSalesmanID)
        c, p = cu.get(t.CustomerID), pr.get(t.ProjectID)
        out.append({"key": str(t.TrackingID), "TrackingID": t.TrackingID, "CustomerID": t.CustomerID, "EmployeeID": t.EmployeeID, "ProjectID": t.ProjectID, "WeekEndingDate": _d(t.WeekEndingDate),
                    "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName, "EmMiddle": e.EmMiddle, "CustomerBusName": c.CustBusName if c else None, "SiteName": p.SiteName if p else None,
                    "ExpenseTypeID": t.ExpenseTypeID, "AssignmentTimestamp": t.AssignmentTimestamp, "Salesman": staff.get(s_.OfficeStaffID) if s_ else None,
                    "FullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}", "NotMostRecent": None})
    out.sort(key=lambda r: ((r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower(), r["EmployeeID"]))
    newest: dict = {}
    for r in sorted(out, key=lambda r: (r["EmployeeID"], r["AssignmentTimestamp"] or datetime.min), reverse=False):
        pass
    by_emp: dict = defaultdict(list)
    for r in out:
        by_emp[r["EmployeeID"]].append(r)
    for rs in by_emp.values():
        rs_sorted = sorted(rs, key=lambda r: (r["AssignmentTimestamp"] or datetime.min), reverse=True)
        for r in rs_sorted[1:]:
            r["NotMostRecent"] = "X"
    return out


# ------------------------------------------------------------------------------------------------ round 47: frmProjectSearch ("Current Jobs")
PROJECT_UNAPPROVED = ("ARateNote", "BRateNote", "CRateNote", "CustomerCertMailNumber", "GCCertMailNumber", "OwnerCertMailNumber", "DateNoticeWasSent")


def current_jobs(db: Session, week_end: date | None, flag: str | None = None) -> list[dict]:
    """qryProjectSearchHolding_CurrentJobs / _AppendCurrentJobs (mode "Current Jobs"): DISTINCT job x week rows of tblTracking for the week, joined to the customer week (salesman name), the job
    (status, expense type, foreman, site city / state) and the customer (tblTracking.CustomerBusName is read from tblCustomer). The A / B / C rate notes, the certified-mail numbers and
    DateNoticeWasSent (tblProject / tblProjectGeneralContractors / tblProjectOwners columns that are not approved) are empty - never zero - and listed in `unavailable`."""
    T = m.Tracking
    q = select(T.ProjectID, T.CustomerID, T.AssignYear, T.AssignWeek, T.WeekEndingDate).where(T.ProjectID.is_not(None)).distinct()
    if flag is not None:                                 # OCIPJob / RateJob / ShiftDifferential: only the projects with that flag (a SQL filter - the real data has millions of tracking rows)
        q = q.where(T.ProjectID.in_(select(m.Project.ProjectID).where(getattr(m.Project, flag).is_(True))))
    if week_end is not None:                            # the form opens filtered to the week (Filter = "WeekEndingDate = #..#"); Clear Filters shows every week (week_end = None)
        q = q.where(T.WeekEndingDate == week_end)
    pairs = {tuple(r) for r in db.execute(q).all()}
    pr = {p.ProjectID: p for p in db.execute(select(m.Project).where(m.Project.ProjectID.in_({k[0] for k in pairs} or {-1}))).scalars()}
    cu = {c.CustomerID: c for c in db.execute(select(m.Customer).where(m.Customer.CustomerID.in_({k[1] for k in pairs} or {-1}))).scalars()}
    cw = {(w.CustomerID, w.AssignYear, w.AssignWeek): w for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID.in_(set(cu) or {-1}))).scalars()}
    sal = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    st = {s.PullDownProjStatusID: s.PullDownProjStatus for s in db.execute(select(m.PullDownProjStatus)).scalars()}
    ex = {e.PullDownExpenseTypeID: e.PullDownExpenseType for e in db.execute(select(m.PullDownExpenseType)).scalars()}
    fm = {f.CustomerForemanID: f for f in db.execute(select(m.CustomerForeman)).scalars()}
    city = {c.PullDownStateCityID: c for c in db.execute(select(m.PullDownStateCity)).scalars()}
    states = {s.PullDownStateID: s.PullDownState for s in db.execute(select(m.PullDownState)).scalars()}
    rows = []
    for pid, cid, ay, aw, we in pairs:
        w = cw.get((cid, ay, aw))
        if w is None:                                   # INNER JOIN tblCustomerWeeks (WeekEndingDate + CustomerID)
            continue
        p, c = pr.get(pid), cu.get(cid)
        if p is None:
            continue
        s_, f, ct = sal.get(w.CustomerWeekSalesmanID), fm.get(p.SiteForemanID), city.get(p.SiteStateCityID)
        rows.append({"key": f"{pid}|{_d(we)}", "ProjectID": pid, "CustomerID": cid, "CustBusName": c.CustBusName if c else None,
                     "Salesman": f"{s_.PullDownSalesmanFName or ''} {s_.PullDownSalesmanLName or ''}" if s_ else None, "PullDownProjStatus": st.get(p.ProjStatusID),
                     "SiteName": p.SiteName, "SiteStreet": p.SiteStreet, "SiteCity": ct.City if ct else None, "PullDownState": states.get(ct.StateID) if ct else None,
                     "SiteForemanName": f.CustomerForeman if f else None, "SiteForemanPhone": f.CustomerForemanPhone if f else None, "ProjStartTime": p.ProjStartTime, "ProjNote": p.ProjNote,
                     "ProjOfficeNote": p.ProjOfficeNote, "StartDate": _d(p.StartDate), "EndDate": _d(p.EndDate), "OCIPJob": p.OCIPJob, "RateJob": p.RateJob, "ShiftDifferential": p.ShiftDifferential,
                     "JobBeingManned": p.JobBeingManned, "ARateQty": p.ARateQty, "BRateQty": p.BRateQty, "CRateQty": p.CRateQty, "PullDownExpenseType": ex.get(p.ExpenseTypeID),
                     "ExpensePayRate": p.ExpensePayRate, "ExpenseBillRate": p.ExpenseBillRate, "WeekEndingDate": _d(we), **{k: None for k in PROJECT_UNAPPROVED}})
    rows.sort(key=lambda r: ((r["CustBusName"] or "").lower(), str(r["WeekEndingDate"]), (r["SiteName"] or "").lower()))
    return rows


# ------------------------------------------------------------------------------------------------ round 48: the other frmProjectSearch modes
PROJECT_MODES = {"All Jobs", "OCIP Jobs", "Rate Jobs", "Shift Differential Jobs", "Job Employees"}
RATE_REPORT_UNAPPROVED = ("HLinkRateReport", "HLinkRateReportUserName", "HLinkRateReportTimestamp")


def _project_lookups(db: Session) -> dict:
    return {"sal": {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()},
            "st": {s.PullDownProjStatusID: s.PullDownProjStatus for s in db.execute(select(m.PullDownProjStatus)).scalars()},
            "ex": {e.PullDownExpenseTypeID: e.PullDownExpenseType for e in db.execute(select(m.PullDownExpenseType)).scalars()},
            "fm": {f.CustomerForemanID: f for f in db.execute(select(m.CustomerForeman)).scalars()},
            "city": {c.PullDownStateCityID: c for c in db.execute(select(m.PullDownStateCity)).scalars()},
            "states": {s.PullDownStateID: s.PullDownState for s in db.execute(select(m.PullDownState)).scalars()}}


def _project_cols(p, L: dict) -> dict:
    f, ct = L["fm"].get(p.SiteForemanID), L["city"].get(p.SiteStateCityID)
    return {"ProjectID": p.ProjectID, "CustomerID": p.CustomerID, "PullDownProjStatus": L["st"].get(p.ProjStatusID), "SiteName": p.SiteName, "SiteStreet": p.SiteStreet,
            "SiteCity": ct.City if ct else None, "PullDownState": L["states"].get(ct.StateID) if ct else None, "SiteForemanName": f.CustomerForeman if f else None,
            "SiteForemanPhone": f.CustomerForemanPhone if f else None, "ProjStartTime": p.ProjStartTime, "ProjNote": p.ProjNote, "ProjOfficeNote": p.ProjOfficeNote,
            "StartDate": _d(p.StartDate), "EndDate": _d(p.EndDate), "OCIPJob": p.OCIPJob, "RateJob": p.RateJob, "ShiftDifferential": p.ShiftDifferential, "JobBeingManned": p.JobBeingManned,
            "ARateQty": p.ARateQty, "BRateQty": p.BRateQty, "CRateQty": p.CRateQty, "PullDownExpenseType": L["ex"].get(p.ExpenseTypeID), "ExpensePayRate": p.ExpensePayRate,
            "ExpenseBillRate": p.ExpenseBillRate, **{k: None for k in PROJECT_UNAPPROVED}}


def all_jobs(db: Session) -> list[dict]:
    """qryProjectSearchHolding_AllJobs (mode "All Jobs"): every tblProject INNER JOIN tblCustomer; the salesman is the customer's own (tblCustomer.SalesmanID), no week."""
    L = _project_lookups(db)
    cu = {c.CustomerID: c for c in db.execute(select(m.Customer)).scalars()}
    rows = []
    for p in db.execute(select(m.Project)).scalars():
        c = cu.get(p.CustomerID)
        if c is None:
            continue
        s_ = L["sal"].get(c.SalesmanID)
        rows.append({"key": str(p.ProjectID), **_project_cols(p, L), "CustBusName": c.CustBusName,
                     "Salesman": f"{s_.PullDownSalesmanFName or ''} {s_.PullDownSalesmanLName or ''}" if s_ else None})
    rows.sort(key=lambda r: ((r["CustBusName"] or "").lower(), (r["SiteName"] or "").lower(), r["ProjectID"]))
    return rows


def flagged_jobs(db: Session, mode: str) -> list[dict]:
    """The AppendOCIPJobs / AppendRateJobs / AppendShiftDifferentialJobs queries: the "Current Jobs" rows of every week for the projects with that flag; Rate Jobs also INNER JOINs
    tblProjectWeeks (the job must have a project-week row) and carries the rate-report link columns (not approved: empty)."""
    flag = {"OCIP Jobs": "OCIPJob", "Rate Jobs": "RateJob", "Shift Differential Jobs": "ShiftDifferential"}[mode]
    rows = [r for r in current_jobs(db, None, flag) if r[flag]]
    if mode == "Rate Jobs":
        have = {(w.ProjectID, w.AssignYear, w.AssignWeek) for w in db.execute(select(m.ProjectWeek)).scalars()}
        tr = {(pid, _d(we)): (ay, aw) for pid, we, ay, aw in db.execute(select(m.Tracking.ProjectID, m.Tracking.WeekEndingDate, m.Tracking.AssignYear, m.Tracking.AssignWeek)
              .where(m.Tracking.ProjectID.in_(select(m.Project.ProjectID).where(m.Project.RateJob.is_(True)))).distinct()).all()}
        rows = [r for r in rows if (r["ProjectID"], *tr.get((r["ProjectID"], r["WeekEndingDate"]), (None, None))) in have]
        rows = [{**r, **{k: None for k in RATE_REPORT_UNAPPROVED}} for r in rows]
        rows.sort(key=lambda r: (str(r["WeekEndingDate"]), ), reverse=True)           # the form sorts WeekEndingDate DESC, CustBusName, SiteName
        rows.sort(key=lambda r: ((r["CustBusName"] or "").lower(), (r["SiteName"] or "").lower()))
        rows.sort(key=lambda r: str(r["WeekEndingDate"]), reverse=True)
    return rows


def job_employees(db: Session, pcos: set | None = None) -> list[dict]:
    """qryProjectSearchHolding_AppendJobEmployees (mode "Job Employees"): DISTINCT job x employee over every tblTracking assignment (INNER JOIN tblCustomerWeeks on the assigned year / week
    / customer and tblEmployee), with the employee's city / state (tblPullDownStateCities of EmStateCityID) and mobile phone. The Access query has no payroll-company join, but the
    website lists employee names and phone numbers only for the payroll companies the staff member may see (pcos); None = no restriction (tests)."""
    L = _project_lookups(db)
    T = m.Tracking
    q = select(T.ProjectID, T.CustomerID, T.AssignYear, T.AssignWeek, T.EmployeeID).where(T.ProjectID.is_not(None), T.EmployeeID.is_not(None)).distinct()
    if pcos is not None:
        q = q.where(T.PayrollCoOnSiteID.in_(list(pcos) or [-1]))
    trs = db.execute(q).all()
    cw = {(w.CustomerID, w.AssignYear, w.AssignWeek): w for w in db.execute(select(m.CustomerWeek)).scalars()}
    pr = {p.ProjectID: p for p in db.execute(select(m.Project)).scalars()}
    em = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_({t.EmployeeID for t in trs} or {-1}))).scalars()}
    out: dict = {}
    for t in trs:
        w, p, e = cw.get((t.CustomerID, t.AssignYear, t.AssignWeek)), pr.get(t.ProjectID), em.get(t.EmployeeID)
        if w is None or p is None or e is None:
            continue
        c = L["city"].get(e.EmStateCityID)
        s_ = L["sal"].get(w.CustomerWeekSalesmanID)
        key = (t.ProjectID, t.CustomerID, t.EmployeeID, w.CustomerWeekSalesmanID)
        if key in out:
            continue
        out[key] = {"key": f"{t.ProjectID}|{t.EmployeeID}|{w.CustomerWeekSalesmanID}", **_project_cols(p, L), "CustomerID": t.CustomerID, "CustBusName": None,
                    "Salesman": f"{s_.PullDownSalesmanFName or ''} {s_.PullDownSalesmanLName or ''}" if s_ else None, "EmployeeID": e.EmployeeID, "EmLastName": e.EmLastName,
                    "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmCity": c.City if c else None, "EmState": L["states"].get(c.StateID) if c else None, "EmMobilePhone": e.EmMobilePhone}
    cu = {c.CustomerID: c.CustBusName for c in db.execute(select(m.Customer).where(m.Customer.CustomerID.in_({k[1] for k in out} or {-1}))).scalars()}
    rows = list(out.values())
    for r in rows:
        r["CustBusName"] = cu.get(r["CustomerID"])
    rows.sort(key=lambda r: ((r["CustBusName"] or "").lower(), (r["SiteName"] or "").lower(), (r["EmLastName"] or "").lower(), (r["EmFirstName"] or "").lower(), r["EmployeeID"]))
    return rows
