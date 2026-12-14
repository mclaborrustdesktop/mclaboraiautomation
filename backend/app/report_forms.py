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
