"""Class B report search forms rebuilt from their Access VBA (the FillXxxSearchHolding procedures and the saved queries), over APPROVED tables and columns only.

Round 44 batch A: frmInvoicesByWeekSearch ("Invoices by Week Report"), frmMarginByWeekSearch ("Margin by Week Report").
Both: 14 week columns (mintcNumWeeks), Start Week Ending = the LATEST week (week 1) and each next column one week earlier (DateAdd("ww", 1 - n, Start)); End = Start - 13 weeks;
the form opens with no data until Start is entered and Refresh is pressed (cmdRefresh validates "Please enter a value for Start Week Ending Friday.")."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models as m
from .access_reports import round_to_larger

NUM_WEEKS = 14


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
def check_weekly_rates(db: Session, week_end: date) -> dict:
    """"Check Weekly Rates": qryCheckWeeklyRatesSearchHolding_Append (every tblTracking assignment of the week, ordered CustomerBusName, WeekEndingDate, EmFirstName, EmLastName, EmMiddle)
    + _UpdateContractFullName (the customer's ContractSalesman) + _UpdateSalesmanID (tblCustomerWeeks.CustomerWeekSalesmanID of the same customer week) + _Update (payroll company initials /
    colour) + _UpdateMisc (MarginDollars = RoundToLarger(BillRate * Margin / 100, 2)); Margin = tblTracking.TrackMargin. The customer / employee names are read from tblCustomer /
    tblEmployee (tblTracking's denormalized name columns are not approved: the same values by join). The payroll-company permission join of the query is not applied (shared website access)."""
    from .seed import access_week_year

    aw, ay = access_week_year(week_end)
    T = m.Tracking
    trs = db.execute(select(T).where(T.AssignWeek == aw, T.AssignYear == ay)).scalars().all()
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
            "payroll_cos": [{"id": k, "initials": v.PullDownPayrollCoOnSiteInitials} for k, v in pco.items()]}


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
