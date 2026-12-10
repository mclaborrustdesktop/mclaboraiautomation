"""Rows + ported code-behind for the This Week reports (rendered by access_reports.py).

Each provider reproduces the report's RecordSource over the website database: the same joins
(INNER JOIN tblCustomerWeeks, tblProject.DoNotShowOnInvoice = False, Placeholder = False ...),
the same field names, and the same filter the office screen passes (customer + Assign week/year,
or the Selected rows for Verify Work Hours). The VBA event procedures are ported as hooks."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .access_reports import EvalCtx, Report, full_address, round_to_larger


def _job_type(p: m.Project | None) -> str:
    if p is None:
        return ""
    return " ".join(x for x in ("OCIP" if p.OCIPJob else "", "Rate" if p.RateJob else "",
                                "Shift Differential" if p.ShiftDifferential else "") if x).strip()


def _f(v):
    return None if v is None else float(v)


def base_rows(db: Session, trackings: list[m.Tracking]) -> list[dict[str, Any]]:
    """One row per tracking record joined to its customer-week (INNER JOIN) and the customer-week's
    invoicing company - the shared shape of rptInvoice / rptManpowerSchedule / rptTimesheet /
    rptVerifyWorkHours."""
    states = {s.PullDownStateID: s for s in db.execute(select(m.PullDownState)).scalars()}
    pcos = {p.PullDownContractWith_PayrollCoID: p for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()}
    out = []
    cw_cache: dict[tuple, m.CustomerWeek | None] = {}
    for t in trackings:
        key = (t.CustomerID, t.AssignWeek, t.AssignYear)
        if key not in cw_cache:
            cw_cache[key] = db.execute(select(m.CustomerWeek).where(
                m.CustomerWeek.CustomerID == t.CustomerID, m.CustomerWeek.AssignWeek == t.AssignWeek,
                m.CustomerWeek.AssignYear == t.AssignYear)).scalars().first()
        cw = cw_cache[key]
        if cw is None:   # INNER JOIN tblCustomerWeeks
            continue
        c, p, e = t.customer, t.project, t.employee
        pc = pcos.get(cw.CustomerWeekContractWith_PayrollCoID)
        pc_state = states.get(pc.PullDownContractWith_PayrollCoStateID).PullDownState if pc and pc.PullDownContractWith_PayrollCoStateID in states else None
        wed = cw.WeekEndingDate or (datetime.combine(t.WeekEndingDate, datetime.min.time()) if t.WeekEndingDate else None)
        r: dict[str, Any] = {
            "TrackingID": t.TrackingID, "CustomerID": t.CustomerID, "EmployeeID": t.EmployeeID, "ProjectID": t.ProjectID,
            "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear,
            "CustomerBusName": c.CustBusName if c else None, "CustStreet": c.Street if c else None,
            "CustCity": c.City if c else None, "CustState": c.State if c else None, "CustZip": c.Zip if c else None,
            "CustPhone": c.Phone if c else None,
            "SiteName": p.SiteName if p else None, "SiteCity": p.SiteCity if p else None, "SiteState": p.SiteState if p else None,
            "JobType": _job_type(p), "ProjectSort": p.ProjectSort if p else None,
            "DoNotShowOnInvoice": bool(p.DoNotShowOnInvoice) if p else False,
            "EmFirstName": e.EmFirstName if e else None, "EmLastName": e.EmLastName if e else None,
            "EmMiddle": e.EmMiddle if e else None, "EmMobilePhone": e.EmMobilePhone if e else None,
            "Grade": t.Grade, "Placeholder": bool(t.Placeholder),
            "TotalHours": _f(t.TotalHours), "RegularHours": _f(t.RegularHours), "OvertimeHours": _f(t.OvertimeHours),
            "BillRate": _f(t.BillRate), "BillRateOT": _f(t.BillRateOT), "InvoiceAmount": _f(t.InvoiceAmount),
            "InvoiceYear": cw.InvoiceYear, "InvoiceNum": cw.InvoiceNum, "WeekEndingDate": wed,
            "InvoiceAdjustment": _f(cw.InvoiceAdjustment), "InvoiceAdjustmentNote": cw.InvoiceAdjustmentNote,
            "PullDownContractWith_PayrollCoName": pc.PullDownContractWith_PayrollCoName if pc else None,
            "PullDownContractWith_PayrollCoPhone": pc.PullDownContractWith_PayrollCoPhone if pc else None,
            "PullDownContractWith_PayrollCoFaxNum": pc.PullDownContractWith_PayrollCoFaxNum if pc else None,
            "PullDownContractWith_PayrollCoCheckPaidTo": pc.PullDownContractWith_PayrollCoCheckPaidTo if pc else None,
            "PullDownContractWith_PayrollCoInitials": pc.PullDownContractWith_PayrollCoInitials if pc else None,
            "ContractWithAddress": full_address(None, pc.PullDownContractWith_PayrollCoStreet, pc.PullDownContractWith_PayrollCoCity,
                                                pc_state, pc.PullDownContractWith_PayrollCoZip) if pc else None,
            "PayrollCoName": pc.PullDownContractWith_PayrollCoName if pc else None,
            "PayrollCoStreet": pc.PullDownContractWith_PayrollCoStreet if pc else None,
            "PayrollCoCity": pc.PullDownContractWith_PayrollCoCity if pc else None, "PayrollCoState": pc_state,
            "PayrollCoZip": pc.PullDownContractWith_PayrollCoZip if pc else None,
            "PayrollCoPhone": pc.PullDownContractWith_PayrollCoPhone if pc else None,
            "PayrollCoFaxNum": pc.PullDownContractWith_PayrollCoFaxNum if pc else None,
            "PayrollCoEmail": pc.PullDownContractWith_PayrollCoEmail if pc else None,
            "LogoFile": "",
        }
        for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
            r[f"{d}Hours"] = _f(getattr(t, f"{d}Hours"))
            r[f"{d}StatusFlagID"] = getattr(t, f"{d}StatusFlagID")
        out.append(r)
    return out


def sales_tax(db: Session, customer_id: int, aw: int, ay: int) -> dict[int, dict]:
    """qrySalesTaxByProject for one customer-week: per project, the state percent, ExcludeSalesTax and
    Sum(IIf(Exclude Or pct Is Null, 0, RoundToLarger(pct/100 * InvoiceAmount, 2)))."""
    out: dict[int, dict] = {}
    q = (select(m.Tracking, m.Project).join(m.Project, m.Tracking.ProjectID == m.Project.ProjectID)
         .where(m.Tracking.CustomerID == customer_id, m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay))
    states = {s.PullDownState: s for s in db.execute(select(m.PullDownState)).scalars()}
    for t, p in db.execute(q).all():
        if p.DoNotShowOnInvoice:
            continue
        st = states.get(p.SiteState) if p.SiteState else None
        pct = st.PullDownStateSalesTaxPercent if st else None
        d = out.setdefault(p.ProjectID, {"pct": pct, "exclude": bool(p.ExcludeSalesTax), "tax": 0.0})
        if not (p.ExcludeSalesTax or pct is None):
            d["tax"] += round_to_larger((pct / 100) * float(t.InvoiceAmount or 0), 2) or 0.0
    return out


def _hide(c: dict | None, hidden: bool = True):
    if c is not None:
        c["Visible"] = "NotDefault" if hidden else "Default"


# ------------------------------------------------------------------ rptInvoice / rptInvoiceByJob code-behind
def invoice_report(db: Session, layout_name: str) -> Report:
    tax_cache: dict[tuple, dict] = {}

    def taxes(row) -> dict:
        k = (row["CustomerID"], row["AssignWeek"], row["AssignYear"])
        if k not in tax_cache:
            tax_cache[k] = sales_tax(db, *k)
        return tax_cache[k]

    def job_footer(ctl, ctx: EvalCtx, state):   # rptInvoice GroupFooter4_Format
        t = taxes(ctx.row).get(ctx.row["ProjectID"], {"pct": None, "exclude": False, "tax": 0})
        if t["pct"] is None or t["exclude"]:
            ctl["lblJobSalesTax"]["Caption"] = ""
            _hide(ctl.get("txtJobSalesTax"))
        else:
            ctl["txtJobSalesTax"]["value"] = t["tax"]
            pct = t["pct"]
            ctl["lblJobSalesTax"]["Caption"] = f"{pct:g}% Sales Tax on {ctx.row['SiteState']} job:"
            _hide(ctl.get("txtJobSalesTax"), False)

    def totals(ctl, ctx: EvalCtx, state, *, per_job_tax: bool = False):   # GroupFooter5 (rptInvoice) / GroupFooter4 (by job)
        if per_job_tax:
            t = taxes(ctx.row).get(ctx.row["ProjectID"], {"pct": None, "exclude": False, "tax": 0})
            sales = t["tax"] if not (t["pct"] is None or t["exclude"]) else None
            pct = t["pct"]
        else:
            sales = sum(v["tax"] for v in taxes(ctx.row).values())
            sales = sales if sales > 0 else None
            pct = None
        adj = ctl["txtInvoiceAdjustment"].get("value")
        if sales is None and adj is None:
            _hide(ctl.get("shpInvoiceAmountTotal"), False)
            ctl["lblInvoiceAmountTotal"]["fore"] = "#ffffff"
            ctl["lblInvoiceAmountTotal"]["Caption"] = "Total Due:"
            ctl["txtInvoiceAmountTotal"]["fore"] = "#ffffff"
            for n in ("txtSalesTaxTotal", "txtInvoiceAdjustment", "txtInvoiceAdjustmentNote", "shpInvoiceTotal", "txtInvoiceTotal"):
                _hide(ctl.get(n))
            if per_job_tax:
                _hide(ctl.get("lblSalesTaxTotal"))
        else:
            _hide(ctl.get("shpInvoiceAmountTotal"))
            ctl["lblInvoiceAmountTotal"]["fore"] = "#000000"
            ctl["lblInvoiceAmountTotal"]["Caption"] = "Total:"
            ctl["txtInvoiceAmountTotal"]["fore"] = "#000000"
            _hide(ctl.get("shpInvoiceTotal"), False)
            _hide(ctl.get("txtInvoiceTotal"), False)
            if sales is not None:
                if per_job_tax and "lblSalesTaxTotal" in ctl:
                    ctl["lblSalesTaxTotal"]["Caption"] = f"{ctx.row['SiteState']} {pct:g}% Sales Tax"
                ctl["txtSalesTaxTotal"]["value"] = sales
                _hide(ctl.get("txtSalesTaxTotal"), False)
            else:
                _hide(ctl.get("txtSalesTaxTotal"))
                if "lblSalesTaxTotal" in ctl and per_job_tax:
                    _hide(ctl.get("lblSalesTaxTotal"))
            _hide(ctl.get("txtInvoiceAdjustment"), adj is None)
            _hide(ctl.get("txtInvoiceAdjustmentNote"), adj is None)
            ctl["txtInvoiceTotal"]["value"] = (ctl["txtInvoiceAmountTotal"].get("value") or 0) + (sales or 0) + (adj or 0)

    lay = Report.load(layout_name)
    if layout_name == "rptInvoice":
        return Report(lay, hooks={"GroupFooter4": job_footer, "GroupFooter5": totals})
    return Report(lay, hooks={"GroupFooter4": lambda c, x, s: totals(c, x, s, per_job_tax=True)})


def invoice_rows(db: Session, customer_id: int, aw: int, ay: int, by_job: bool) -> list[dict]:
    ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == customer_id, m.Tracking.AssignWeek == aw,
                                             m.Tracking.AssignYear == ay)).scalars().all()
    rows = [r for r in base_rows(db, ts) if not r["DoNotShowOnInvoice"]]
    if not by_job:
        return rows
    # FillInvoiceByJob: only jobs that have a parent job (INNER JOIN tblProject AS tblProject_1), lettered
    # A, B, C... per parent site within the customer-week. SeqNum comes from the SQL Server procedure
    # sproc_InvoiceProjectSeqNumData, which is not in the office front end - left empty.
    projects = {p.ProjectID: p for p in db.execute(select(m.Project)).scalars()}
    ibj = []
    for r in rows:
        p = projects.get(r["ProjectID"])
        parent = projects.get(p.ParentProjectID) if p and p.ParentProjectID else None
        if parent is None:
            continue
        ibj.append((parent.SiteName or "", p.ProjectSort or 0, r["SiteName"] or "", r))
    codes = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    letter, last_parent, elem = {}, None, 0
    by_order = sorted({(x[3]["ProjectID"], x[0]) for x in ibj})
    for pid, parent_name in by_order:          # ORDER BY CustomerID, AssignYear, AssignWeek, ProjectID
        if parent_name != last_parent:
            last_parent = parent_name
            code = codes[min(elem, 25)]
        letter[pid] = code
        elem += 1
    out = []
    for _parent, sort_, _site, r in ibj:
        r = dict(r)
        r["SiteNameCode"], r["SeqNum"], r["ProjectSort"] = letter[r["ProjectID"]], None, sort_
        out.append(r)
    return out


# ------------------------------------------------------------------ schedule / timesheet / verify
def schedule_report(show_rates: bool, show_cell: bool) -> Report:
    def on_open(lay):   # rptManpowerSchedule Report_Open
        ctls = {c.get("Name"): c for s in lay["sections"] for c in s["controls"]}
        for n in ("txtBillRate", "lblBillRate"):
            _hide(ctls.get(n), not show_rates)
        for n in ("txtEmMobilePhone", "lblEmMobilePhone"):
            _hide(ctls.get(n), not show_cell)
        if not show_rates and show_cell:
            for n in ("txtEmMobilePhone", "lblEmMobilePhone"):
                ctls[n]["x"] = ctls["txtBillRate"]["x"]
    return Report(Report.load("rptManpowerSchedule"), on_open=on_open)


def timesheet_report(show_hours: bool) -> Report:
    def on_open(lay):   # rptTimesheet Report_Open
        ctls = {c.get("Name"): c for s in lay["sections"] for c in s["controls"]}
        for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
            _hide(ctls.get(f"txt{d}Hours"), not show_hours)
            _hide(ctls.get(f"shp{d}Hours"), show_hours)
    return Report(Report.load("rptTimesheet"), on_open=on_open)


def verify_report() -> Report:
    return Report(Report.load("rptVerifyWorkHours"))


def holding_rows(db: Session, trackings: list[m.Tracking]) -> list[dict]:
    """tblTrackingEditHolding = the rows on the This Week screen for the customer/week."""
    return base_rows(db, trackings)
