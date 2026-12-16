"""frmEmployeesOnSitePerWeekSearch ("Employees On Site Per Week Report", This Week's cmdOnSite) - cmdRefresh_Click:

  qryEmployeesOnSitePerWeekSearch_MaxTrackingID   per WeekEndingDate / PayrollCoOnSiteID / EmployeeID the MAX TrackingID
                                                  of the non-placeholder assignments between the Start and End week
  qryEmployeesOnSitePerWeekSearchHolding_Append   that assignment, INNER JOIN tblCustomerWeeks (salesman), tblEmployee
  _UpdateSalesman                                 the salesman's office staff Initials, else "First Last"
  _UpdateMisc                                     FullName
  _AppendFWA / _UpdateFWA                         FWA = the employee's first week on any non-expense assignment
  _AppendTHW / _UpdateTHW                         THW = Sum(TotalHours) of every non-expense assignment with hours
  EmployeesOnSitePerWeekSearchCounts_Fill         per week: SUB count, other count, total

Not mirrored (columns of tblEmployeeB awaiting approval): EmployeeUserFlag1..4 and the COVID-19 vaccination status
columns - they are health / HR data, so the datasheet shows them empty until Ray approves adding them."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m


def _d(v):
    return v.date() if isinstance(v, datetime) else v


def rows(db: Session, start: date, end: date, permitted: set | None = None) -> tuple[list[dict], list[dict]]:
    pcos = {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    sms = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    staff = {o.OfficeStaffID: o.Initials for o in db.execute(select(m.OfficeStaff)).scalars()}
    best: dict[tuple, m.Tracking] = {}
    q = select(m.Tracking).where(m.Tracking.WeekEndingDate >= start, m.Tracking.WeekEndingDate <= end, m.Tracking.Placeholder.is_not(True))
    for t in db.execute(q).scalars():
        if permitted is not None and t.PayrollCoOnSiteID not in permitted:      # INNER JOIN qryPayrollCoOnSitePermissions (frmEmployeesOnSitePerWeekSearch fill)
            continue
        k = (_d(t.WeekEndingDate), t.PayrollCoOnSiteID, t.EmployeeID)
        if k not in best or t.TrackingID > best[k].TrackingID:
            best[k] = t
    cws: dict = {}
    out = []
    for (we, pco, eid), t in best.items():
        ck = (t.CustomerID, t.AssignWeek, t.AssignYear)
        if ck not in cws:
            cws[ck] = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == t.CustomerID, m.CustomerWeek.AssignWeek == t.AssignWeek,
                                                              m.CustomerWeek.AssignYear == t.AssignYear)).scalars().first()
        cw, e = cws[ck], t.employee
        if cw is None or e is None:                                     # INNER JOINs
            continue
        sm = sms.get(cw.CustomerWeekSalesmanID)
        p = pcos.get(pco)
        out.append({"key": str(t.TrackingID), "TrackingID": t.TrackingID, "WeekEndingDate": we, "PayrollCoOnSiteID": pco,
                    "PayrollCoOnSiteInitials": p.PullDownPayrollCoOnSiteInitials if p else None,
                    "PayrollCoOnSiteColorID": getattr(p, "PullDownPayrollCoOnSiteColorID", None) if p else None,
                    "EmployeeID": eid, "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName, "EmMiddle": e.EmMiddle,
                    "FullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}", "CustBusName": t.customer.CustBusName if t.customer else None,
                    "CustomerID": t.CustomerID, "SalesmanID": cw.CustomerWeekSalesmanID,
                    "Salesman": (staff.get(sm.OfficeStaffID) if sm.OfficeStaffID in staff else f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}") if sm else None,
                    "EmMobilePhone": e.EmMobilePhone, "SiteName": t.project.SiteName if t.project else None,
                    "JobApplicationStatusDesc": t.JobApplicationStatusDesc,
                    "EmployeeUserFlag1": None, "EmployeeUserFlag2": None, "EmployeeUserFlag3": None, "EmployeeUserFlag4": None,
                    "Covid19VaccinationStatus": None, "Covid19VaccinationStatusIDDate": None, "Covid19VaccinationStatusHistory": "History",
                    "EmployeeCovid19VaccinationStatusNoteCount": None})
    emps = {r["EmployeeID"] for r in out}
    fwa: dict[int, date] = {}
    thw: dict[int, float] = defaultdict(float)
    if emps:
        for t in db.execute(select(m.Tracking).where(m.Tracking.EmployeeID.in_(emps))).scalars():
            if t.ExpenseTypeID is not None:
                continue
            if permitted is not None and t.PayrollCoOnSiteID not in permitted:    # SECURITY FILTER (intentional difference from Access): the employee-level totals count only the permitted companies' rows
                continue
            w = _d(t.WeekEndingDate)
            if t.EmployeeID not in fwa or w < fwa[t.EmployeeID]:
                fwa[t.EmployeeID] = w
            if float(t.TotalHours or 0) > 0:
                thw[t.EmployeeID] += float(t.TotalHours)
    for r in out:
        r["MinOfWeekEndingDate"] = fwa.get(r["EmployeeID"])
        r["TotalHoursWorked"] = thw.get(r["EmployeeID"])
    counts: dict[date, dict] = {}
    for r in out:
        c = counts.setdefault(r["WeekEndingDate"], {"WeekEndingDate": r["WeekEndingDate"], "CountSUB": None, "CountOther": None})
        k = "CountSUB" if r["JobApplicationStatusDesc"] == "SUB" else "CountOther"
        c[k] = (c[k] or 0) + 1
    cnt = []
    for w in sorted(counts):
        c = counts[w]
        c["CountTotal"] = (c["CountSUB"] or 0) + (c["CountOther"] or 0)
        cnt.append(c)
    return out, cnt


def years(db: Session) -> list[dict]:
    """cboAssignYear: AssignYear, Min / Max tblCustomerWeeks.WeekEndingDate, newest first."""
    acc: dict[int, list] = {}
    for cw in db.execute(select(m.CustomerWeek)).scalars():
        w = _d(cw.WeekEndingDate)
        if cw.AssignYear is None or w is None:
            continue
        a = acc.setdefault(cw.AssignYear, [w, w])
        a[0], a[1] = min(a[0], w), max(a[1], w)
    return [{"year": y, "min": v[0], "max": v[1]} for y, v in sorted(acc.items(), reverse=True)]
