"""frmSchedulesSent / frmVerifySent / frmInvoicesSent - the This Week send hubs (cmdSchedulesSent, cmdVerifySent,
cmdInvoicesSent): their record sources, the contact queries they send to, CalcInvoiceTotal and the e-mail user
lookups (basEmailUsers). The send loops live in routers/tracking.py.

  qrySchedulesSentHolding_Append   customers with non-placeholder assignments in the week (qrySchedulesSent_NonPlaceholders)
                                   joined to tblCustomerWeeks: salesman (0 / "<blank>" when none), ScheduleSentTimestamp
  qryVerifySent_Append             every tblCustomerWeeks row of the week: contract payroll co, Verify Sent 1..3, SendTimesheets
  frmInvoicesSent RecordSource     every tblCustomerWeeks row of the week: Not Ready / Ready / Sent, invoice note, sent stamps
  qryCustomerContacts_<X>WithEmail contacts with an e-mail and title Manpower (8) / Invoices (17) / Verify Hours (18), plus the
                                   same-titled contacts of each customer's FlagshipCustomerID (UNION ALL)

The Schedules Sent holding table is cut to the salesmen the signed-in office staff member may see
(qryPullDownSalesmanScheduleReportOther_ForOfficeStaffID). The website has one office login with every permission,
so no salesman is removed - the same rule as the payroll company permissions."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .access_reports import round_to_larger

TITLE_MANPOWER, TITLE_INVOICES, TITLE_VERIFY = 8, 17, 18


def _week(db: Session, aw: int, ay: int):
    return db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay)).scalars().all()


def _cos(db: Session) -> dict:
    return {p.PullDownContractWith_PayrollCoID: p for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()}


def schedules_rows(db: Session, aw: int, ay: int) -> list[dict]:
    sms = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    non_ph = {}
    for t in db.execute(select(m.Tracking).where(m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay,
                                                 m.Tracking.Placeholder.is_not(True))).scalars():
        non_ph.setdefault(t.CustomerID, t.customer.CustBusName if t.customer else None)
    out = []
    for cw in _week(db, aw, ay):
        if cw.CustomerID not in non_ph:
            continue
        sm = sms.get(cw.CustomerWeekSalesmanID)
        out.append({"key": str(cw.CustomerID), "CustomerID": cw.CustomerID, "CustBusName": non_ph[cw.CustomerID],
                    "SalesmanID": cw.CustomerWeekSalesmanID or 0,
                    "Salesman": f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}" if sm else "<blank>",
                    "ScheduleSentTimestamp": cw.ScheduleSentTimestamp, "AssignWeek": aw, "AssignYear": ay})
    return sorted(out, key=lambda r: r["CustBusName"] or "")


def verify_rows(db: Session, aw: int, ay: int) -> list[dict]:
    cos = _cos(db)
    out = []
    for cw in _week(db, aw, ay):
        c = db.get(m.Customer, cw.CustomerID)
        if c is None:
            continue
        co = cos.get(cw.CustomerWeekContractWith_PayrollCoID)
        r = {"key": str(c.CustomerID), "CustomerID": c.CustomerID, "CustBusName": c.CustBusName,
             "PullDownContractWith_PayrollCoName": co.PullDownContractWith_PayrollCoName if co else None,
             "SendTimesheets": "X" if c.SendTimesheetsWithVerify else None, "AssignWeek": aw, "AssignYear": ay,
             "CustColorFlag": cw.CustColorFlag}
        for n in (1, 2, 3):
            r[f"VerifySentUserName{n}"] = getattr(cw, f"VerifySentUserName{n}")
            r[f"VerifySentTimestamp{n}"] = getattr(cw, f"VerifySentTimestamp{n}")
        out.append(r)
    return sorted(out, key=lambda r: r["CustBusName"] or "")


def invoices_rows(db: Session, aw: int, ay: int) -> list[dict]:
    cos = _cos(db)
    out = []
    for cw in _week(db, aw, ay):
        c = db.get(m.Customer, cw.CustomerID)
        if c is None:
            continue
        co = cos.get(cw.CustomerWeekContractWith_PayrollCoID)
        ready, sent = bool(cw.ReadyToInvoice), bool(cw.InvoiceSent)
        out.append({"key": str(c.CustomerID), "CustomerID": c.CustomerID, "CustBusName": c.CustBusName,
                    "NotReady": "X" if not ready and not sent else None, "Ready": "X" if ready else None, "Sent": "X" if sent else None,
                    "InvoiceNote": c.InvoiceNote, "InvoiceSentUserName": cw.InvoiceSentUserName, "InvoiceSentTimestamp": cw.InvoiceSentTimestamp,
                    "PullDownContractWith_PayrollCoName": co.PullDownContractWith_PayrollCoName if co else None,
                    "SendTimesheets": "X" if c.SendTimesheetsWithInvoice else None, "TotalByJob": "X" if c.TotalByJobInvoice else None,
                    "AssignWeek": aw, "AssignYear": ay})
    return sorted(out, key=lambda r: r["CustBusName"] or "")


def contacts(db: Session, customer_id: int, title_id: int) -> list[m.CustomerContact]:
    """qryCustomerContacts_<X>WithEmail for one customer: its own contacts with the title and an e-mail, then those
    of its flagship customer."""
    c = db.get(m.Customer, customer_id)
    ids = [customer_id] + ([c.FlagshipCustomerID] if c is not None and c.FlagshipCustomerID else [])
    out = []
    for cid in ids:
        out += [x for x in db.execute(select(m.CustomerContact).where(m.CustomerContact.CustomerID == cid,
                                                                      m.CustomerContact.CustomerContactTitleID == title_id)).scalars()
                if x.CustomerContactEmail]
    return out


def email_user(db: Session, kind: str) -> tuple[str | None, str | None, str | None]:
    """GetPullDownEmailUserEmail / FullName / Title: the mailbox for a purpose and its office staff member."""
    u = db.execute(select(m.PullDownEmailUser).where(m.PullDownEmailUser.PullDownEmailUserType == kind)
                   .order_by(m.PullDownEmailUser.PullDownEmailUserSort)).scalars().first()
    if u is None:
        return None, None, None
    st = db.get(m.OfficeStaff, u.OfficeStaffID) if u.OfficeStaffID else None
    return u.PullDownEmailUserEmail, (st.OfficeStaffFullName if st else None), (st.OfficeStaffTitle if st else None)


def calc_invoice_total(db: Session, customer_id: int, ay: int, aw: int) -> float | None:
    """basInvoices.CalcInvoiceTotal: per project Sum(InvoiceAmount) + RoundToLarger(Sum(pct/100 * InvoiceAmount), 2)
    over the jobs shown on the invoice, then RoundToLarger(total, 2); Null when the week has no assignments."""
    states = {s.PullDownState: s for s in db.execute(select(m.PullDownState)).scalars()}
    per: dict[int, list[float]] = {}
    q = (select(m.Tracking, m.Project).join(m.Project, m.Tracking.ProjectID == m.Project.ProjectID)
         .where(m.Tracking.CustomerID == customer_id, m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay))
    for t, p in db.execute(q).all():
        if p.DoNotShowOnInvoice:
            continue
        st = states.get(p.SiteState) if p.SiteState else None
        pct = st.PullDownStateSalesTaxPercent if st else None
        amt = float(t.InvoiceAmount or 0)
        d = per.setdefault(p.ProjectID, [0.0, 0.0])
        d[0] += amt
        d[1] += 0 if (p.ExcludeSalesTax or pct is None) else (float(pct) / 100) * amt
    if not per:
        return None
    total = sum(a + (round_to_larger(tx, 2) or 0) for a, tx in per.values())
    return round_to_larger(total, 2)


def week_ending_of(aw: int, ay: int) -> date:
    """DateFromWeek(AssignYear, AssignWeek, 6): the Friday of the Access week."""
    from .seed import access_week_year

    d = date(ay, 1, 1)
    from datetime import timedelta
    d += timedelta(days=(4 - d.weekday()) % 7)        # first Friday
    while access_week_year(d) != (aw, ay):
        d += timedelta(days=7)
        if d.year > ay + 1:
            raise ValueError("week not found")
    return d


def now() -> datetime:
    return datetime.now().replace(microsecond=0)
