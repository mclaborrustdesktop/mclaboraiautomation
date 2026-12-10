"""frmEmployeeAssignmentSearch opened by frmNewAssignment ("New Assignment" mode) - cmdRefresh_Click, cmdAction_Click
(the Assign checks) and the three Fill buttons.

  qryEmployeeAssignmentSearchHolding_Data      every employee profile (EmployeeProfileTypeID = 1) LEFT JOIN its
                                               employee / payroll-company records: one row per payroll company
  fraEmployeeStatus = 2                        qryEmployeeAssignmentSearchHolding_DeleteNoStatusAsAvOf keeps only
                                               statuses 9 Office interview, 16 Available, 17 Assigned
  cmdAction_Click (frmNewAssignment)           selected more than once -> refused; payroll company not allowed for the
                                               customer (ComparePayrollCoOnSite) -> refused; Job App Status not in
                                               (7 STP, 16 RTG, 22 STP-OA, 37 SUB, 45 RTG-EP) and, unless the job is an
                                               expense job, employees already Assigned -> the Employee Issues box
                                               (OK / Cancel / Override)
The office status IDs are used directly; the demo pull-down list numbers its statuses differently, so there the
same statuses are found by name."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m

OK_JOB_APP = (7, 16, 22, 37, 45)
STATUS_NAMES = {9: ("Office interview",), 16: ("Available",), 17: ("Assigned", "On Assignment")}


def office_status_ids(db: Session) -> dict[int, int | None]:
    out = {}
    for office_id, names in STATUS_NAMES.items():
        row = db.get(m.PullDownEmployeeStatus, office_id)
        if row is not None and row.PullDownEmployeeStatus in names:
            out[office_id] = office_id
            continue
        hit = db.execute(select(m.PullDownEmployeeStatus).where(m.PullDownEmployeeStatus.PullDownEmployeeStatus.in_(names))).scalars().first()
        out[office_id] = hit.PullDownEmployeeStatusID if hit else None
    return out


def _d(v):
    return v.date() if isinstance(v, datetime) else v


def rows(db: Session, status_mode: int, fill: set[str] | None = None) -> list[dict]:
    fill = fill or set()
    pcos = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    jas = {j.PullDownJobApplicationStatusID: j.PullDownJobApplicationStatusDesc for j in db.execute(select(m.PullDownJobApplicationStatus)).scalars()}
    sts = {s.PullDownEmployeeStatusID: s.PullDownEmployeeStatus for s in db.execute(select(m.PullDownEmployeeStatus)).scalars()}
    quals = {q.PullDownQualificationID: q.PullDownQualification for q in db.execute(select(m.PullDownQualification)).scalars()}
    trades = {t.PullDownTradeID: t.PullDownTrade for t in db.execute(select(m.PullDownTrade)).scalars()}
    epcs = defaultdict(list)
    for x in db.execute(select(m.EmployeePayrollCoOnSite)).scalars():
        epcs[x.EmployeeID].append(x)
    latest: dict[int, m.Tracking] = {}
    first: dict[int, date] = {}
    hours: Counter = Counter()
    for t in db.execute(select(m.Tracking).order_by(m.Tracking.WeekEndingDate, m.Tracking.TrackingID)).scalars():
        latest[t.EmployeeID] = t                                      # tblEmployee.MaxWeekEndingDate / the Max fields
        first.setdefault(t.EmployeeID, _d(t.WeekEndingDate))
        hours[t.EmployeeID] += float(t.TotalHours or 0)
    keep = None
    if status_mode == 2:
        ids = office_status_ids(db)
        keep = {v for v in ids.values() if v is not None}
    out = []
    for e in db.execute(select(m.Employee)).scalars():
        if (e.EmployeeProfileTypeID or 1) != 1:
            continue
        if keep is not None and e.EmEmployeeStatusID not in keep:
            continue
        lt = latest.get(e.EmployeeID)
        for x in epcs.get(e.EmployeeID) or [None]:                   # LEFT JOIN: an employee without one still shows
            pc = pcos.get(x.PayrollCoOnSiteID) if x else None
            jid = x.EmployeePayrollCoOnSiteJobApplicationStatusID if x else None
            r = {"key": f"{e.EmployeeID}-{x.PayrollCoOnSiteID if x else 0}", "EmployeeID": e.EmployeeID,
                 "PayrollCoOnSiteID": x.PayrollCoOnSiteID if x else None,
                 "PayrollCoOnSiteInitials": pc.PullDownPayrollCoOnSiteInitials if pc else None,
                 "PayrollCoOnSiteColorID": getattr(pc, "PullDownPayrollCoOnSiteColorID", None) if pc else None,
                 "EmployeePayrollCoOnSiteDefault": x.EmployeePayrollCoOnSiteDefault if x else None,
                 "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName, "EmMiddle": e.EmMiddle,
                 "FullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}", "EmCity": e.EmCity, "PullDownState": e.EmState,
                 "EmMobilePhone": e.EmMobilePhone, "TextMsgAddress": e.TextMsgAddress, "EmEmail": e.EmEmail,
                 "EmMailAddress": e.EmMailAddress, "EmEmployeeStatusID": e.EmEmployeeStatusID, "PullDownEmployeeStatus": sts.get(e.EmEmployeeStatusID),
                 "EmQualificationID": e.EmQualificationID, "PullDownQualification": quals.get(e.EmQualificationID),
                 "EmTradeID": e.EmTradeID, "PullDownTrade": trades.get(e.EmTradeID),
                 "JobApplicationStatusID": jid, "JobApplicationStatusDesc": jas.get(jid),
                 "UserFlag1": x.EmployeePayrollCoOnSiteUserFlag1 if x else None,
                 "WeekEndingDate": _d(lt.WeekEndingDate) if lt else None, "Placeholder": bool(e.EmPlaceholder), "EmGradeID": e.EmGradeID,
                 "SiteName": lt.project.SiteName if lt and lt.project and "last" in fill else None,
                 "CustomerBusName": lt.customer.CustBusName if lt and lt.customer and "last" in fill else None,
                 "FirstDateOnJob": first.get(e.EmployeeID) if "first" in fill else None,
                 "TotalHoursWorked": hours.get(e.EmployeeID) if "hours" in fill else None,
                 "_last_site": lt.project.SiteName if lt and lt.project else None,
                 "_last_customer": lt.customer.CustBusName if lt and lt.customer else None}
            for n, col in ((1, "SubTrade1ID"), (2, "SubTrade2ID"), (3, "SubTrade3ID"), (4, "SubTrade4ID")):
                tid = getattr(e, col, None)
                r[col] = tid
                r[f"SubTrade{n}"] = trades.get(tid)
            out.append(r)
    out.sort(key=lambda r: (-(r["WeekEndingDate"].toordinal() if r["WeekEndingDate"] else 0), r["EmFirstName"] or "", r["EmLastName"] or "", r["EmMiddle"] or ""))
    return out


def pay_co_allowed(db: Session, customer_id: int, payroll_co_on_site_id: int | None) -> bool:
    """ComparePayrollCoOnSite."""
    c = db.get(m.Customer, customer_id)
    if c is None or payroll_co_on_site_id is None:
        return False
    return db.execute(select(m.PullDownContractWithPayrollCoOnSite).where(
        m.PullDownContractWithPayrollCoOnSite.PullDownContractWith_PayrollCoID == c.CustContractWith_PayrollCoID,
        m.PullDownContractWithPayrollCoOnSite.PullDownPayrollCoOnSiteID == payroll_co_on_site_id)).first() is not None


def assign_check(db: Session, customer_id: int, project_id: int | None, picked: list[dict]) -> dict:
    """cmdAction_Click for frmNewAssignment over the selected holding rows."""
    n = len(picked)
    if not n:
        return {"title": "Assign Failed", "message": "Please click the Assign column for the employees that you wish to select."}
    counts = Counter(r["EmployeeID"] for r in picked)
    repeat = sorted({f"{r['EmFirstName'] or ''} {r['EmLastName'] or ''}" for r in picked if counts[r["EmployeeID"]] > 1})
    if repeat:
        return {"title": "Assign Failed", "message": "You have selected these employees more than once:\r\n\r\n" + ", ".join(repeat)
                + "\r\n\r\nPlease select each employee only once.  "}
    byname = sorted(picked, key=lambda r: f"{r['EmFirstName'] or ''} {r['EmLastName'] or ''}".strip())
    bad = [r for r in byname if not pay_co_allowed(db, customer_id, r["PayrollCoOnSiteID"])]
    if bad:
        lines = "".join(f"({i}) {(r['EmFirstName'] or '') + ' ' + (r['EmLastName'] or '')}".rstrip() + f", Payroll Co = {r['PayrollCoOnSiteInitials'] or ''}\r\n"
                        for i, r in enumerate(bad, 1))
        return {"title": "Assign", "message": "Cannot continue.  The following employees have a Payroll Co that does not match the customer:\r\n" + lines}
    prompt = ""
    japp = [r for r in byname if r["JobApplicationStatusID"] is None or r["JobApplicationStatusID"] not in OK_JOB_APP]
    if japp:
        prompt += ("\r\nThe following employees have a Job App Status that is not 02 STP, 03 RTG, 04 STP-OA, or 06 SUB:\r\n"
                   + "".join(f"({i}) {(r['EmFirstName'] or '') + ' ' + (r['EmLastName'] or '')}".strip()
                             + f", Job App Status = {r['JobApplicationStatusDesc'] or 'blank'}\r\n" for i, r in enumerate(japp, 1)))
    p = db.get(m.Project, project_id) if project_id else None
    if p is None or p.ExpenseTypeID is None:                       # cboProjectSelectDropDown.Column(6) = ExpenseTypeID
        assigned_id = office_status_ids(db)[17]
        assigned = [r for r in byname if r["EmEmployeeStatusID"] == assigned_id]
        if assigned:
            prompt += ("\r\nThe following employees are already assigned:\r\n"
                       + "".join(f"({i}) {(r['EmFirstName'] or '') + ' ' + (r['EmLastName'] or '')}".strip()
                                 + f", at {r['SiteName'] or ''} for {r['CustomerBusName'] or ''}\r\n" for i, r in enumerate(assigned, 1)))
    if not prompt:
        return {"confirm": f"{n} employees have been selected.  Continue?", "title": "Assign", "count": n}
    return {"issues": "***There were some problems with Job App Status, WCC, or Employee Status.***\r\n" + prompt, "title": "Employee Issues",
            "confirm": f"{n} employees have been selected.  Continue?", "count": n}


def selected_caption(db: Session, picked: list[dict]) -> str:
    """SetSelected: the lblSelected caption, placeholders counted by grade."""
    grades = {g.PullDownGradeID: g.PullDownGrade for g in db.execute(select(m.PullDownGrade)).scalars()}
    if not picked:
        return "0 employees are selected"
    ph = Counter(grades.get(r["EmGradeID"]) for r in picked if r["Placeholder"] and r["EmGradeID"] in grades)
    if not ph:
        return f"{len(picked)} employee(s) are selected"
    return f"There is a total of {len(picked)} employees selected, including these Placeholders: " + "-".join(f"{c}{g}" for g, c in ph.items())
