"""frmAssignedEmployeeSearch - the three modes This Week opens (Job App Problems, MLS Job App Problems,
T Sheets HL Tracking): the tblAssignedEmployeeSearchHolding rows each mode loads, built from the office
queries over the website database. Filtering, sorting and record ranges are the form's own filters and
run on these rows in the page, as in Access.

  Job App Problems     qryAssignedEmployeeSearchHolding_AppendJobAppProblems + _UpdateMisc
  MLS Job App Problems qryAssignedEmployeeSearchHolding_AppendJobAppProblemsMLS (status Assigned) + _UpdateMisc
  T Sheets HL          qryAssignedEmployeeSearchHolding_AppendTSheetsHL (dates written into the WHERE, expense
                       jobs excluded), _DeleteSUB, _UpdateMultipleEntries, the employee week totals, _UpdateMisc

qryEmployeePayrollCoOnSite_Customer joins each employee/payroll-company record to its MAX tracking record
(EmployeePayrollCoOnSiteMaxTrackingID, kept current by SetEmployeeMaxFields); the website takes that latest
tracking record directly. qryPayrollCoOnSitePermissions limits payroll companies per office staff member;
the website has one office login, so every payroll company is included."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m


def _f(v):
    return None if v is None else float(v)


def _misc(r: dict) -> dict:
    """qryAssignedEmployeeSearchHolding_UpdateMisc."""
    ts = r.get("AssignmentTimestamp")
    r["AssignmentDate"] = ts.date() if isinstance(ts, datetime) else None
    r["Description"] = f"{r.get('EmLastName') or ''}, {r.get('CustomerBusName') or ''}, {r.get('SiteName') or ''}, {r.get('Salesman') or ''}"
    return r


def _notes(db: Session, r: dict, e, epc, counts: dict | None = None) -> None:
    """App Front Desk Note (tblEmployee.EmNote5), Health Ins Notes (the employee / payroll company record), and
    UpdateEmployeeNotesCount: EmployeeNotesHistory = 'Notes', EmployeeNotesCount."""
    from sqlalchemy import func

    r["EmNote5"] = e.EmNote5
    r["HealthInsuranceNotes"] = epc.EmployeePayrollCoOnSiteHealthInsuranceNotes if epc is not None else None
    r["EmployeeNotesHistory"] = "Notes"
    r["EmployeeNotesCount"] = counts.get(e.EmployeeID, 0) if counts is not None else (db.execute(select(func.count(m.EmployeeNote.EmployeeNoteID)).where(m.EmployeeNote.EmployeeID == e.EmployeeID)).scalar() or 0)
    for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
        r.setdefault(f"{d}StatusFlagID", None)


def _lookups(db: Session):
    return {
        "pco": {p.PullDownPayrollCoOnSiteID: p for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()},
        "jas": {j.PullDownJobApplicationStatusID: j.PullDownJobApplicationStatusDesc for j in db.execute(select(m.PullDownJobApplicationStatus)).scalars()},
        "sm": {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()},
        "staff": {o.OfficeStaffID: o.Initials for o in db.execute(select(m.OfficeStaff)).scalars()},
        "status": {s.PullDownEmployeeStatusID: s.PullDownEmployeeStatus for s in db.execute(select(m.PullDownEmployeeStatus)).scalars()},
        "foreman": {f.CustomerForemanID: f for f in db.execute(select(m.CustomerForeman)).scalars()},
    }


def _cw(db: Session, cache: dict, t: m.Tracking):
    k = (t.CustomerID, t.AssignWeek, t.AssignYear)
    if k not in cache:
        cache[k] = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == t.CustomerID, m.CustomerWeek.AssignWeek == t.AssignWeek,
                                                           m.CustomerWeek.AssignYear == t.AssignYear)).scalars().first()
    return cache[k]


def _latest_tracking(db: Session) -> dict:
    """{(EmployeeID, PayrollCoOnSiteID): the tracking record with the newest week (ties: the highest TrackingID)} - computed in SQL (the real data has millions of tracking rows; loading them all took
    about a minute) and only the winning rows are read."""
    from sqlalchemy import func

    T = m.Tracking
    newest = select(T.EmployeeID.label("e"), T.PayrollCoOnSiteID.label("c"), func.max(T.WeekEndingDate).label("w")).where(T.PayrollCoOnSiteID.is_not(None)).group_by(T.EmployeeID, T.PayrollCoOnSiteID).subquery()
    ids = [i for (i,) in db.execute(select(func.max(T.TrackingID)).join(newest, (T.EmployeeID == newest.c.e) & (T.PayrollCoOnSiteID == newest.c.c) & (T.WeekEndingDate == newest.c.w))
                                    .group_by(T.EmployeeID, T.PayrollCoOnSiteID)).all()]
    out: dict = {}
    for i in range(0, len(ids), 500):
        for t in db.execute(select(T).where(T.TrackingID.in_(ids[i:i + 500]))).scalars():
            out[(t.EmployeeID, t.PayrollCoOnSiteID)] = t
    return out


def _bulk(db: Session, tracks) -> tuple[dict, dict, dict, dict]:
    """The employees, jobs, customer names and customer weeks the given tracking records point to, read in chunks of 500 ids (no tuple IN: it must run on SQL Server too)."""
    tracks = list(tracks)

    def chunks(ids):
        ids = sorted({i for i in ids if i is not None})
        for i in range(0, len(ids), 500):
            yield ids[i:i + 500]
    emps, projs, custs, cws = {}, {}, {}, {}
    for c in chunks(t.EmployeeID for t in tracks):
        emps.update({e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_(c))).scalars()})
    for c in chunks(t.ProjectID for t in tracks):
        projs.update({p.ProjectID: p for p in db.execute(select(m.Project).where(m.Project.ProjectID.in_(c))).scalars()})
    years = sorted({t.AssignYear for t in tracks if t.AssignYear is not None})
    for c in chunks(t.CustomerID for t in tracks):
        custs.update(dict(db.execute(select(m.Customer.CustomerID, m.Customer.CustBusName).where(m.Customer.CustomerID.in_(c))).all()))
        for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID.in_(c), m.CustomerWeek.AssignYear.in_(years or [-1]))).scalars():
            cws[(w.CustomerID, w.AssignWeek, w.AssignYear)] = w
    return emps, projs, custs, cws


def job_app_problems(db: Session, *, mls: bool, assigned_status_id: int) -> list[dict]:
    lk = _lookups(db)
    latest = _latest_tracking(db)                             # the MAX tracking record per employee / payroll co
    from sqlalchemy import func

    note_counts = dict(db.execute(select(m.EmployeeNote.EmployeeID, func.count(m.EmployeeNote.EmployeeNoteID)).group_by(m.EmployeeNote.EmployeeID)).all())      # one query instead of one per row
    out = []
    # bulk reads (one query per 500 ids instead of one per row): the employees, jobs, customers and customer weeks of the winning tracking records
    emps, projs, custs, cws = _bulk(db, latest.values())
    for epc in db.execute(select(m.EmployeePayrollCoOnSite)).scalars():
        t = latest.get((epc.EmployeeID, epc.PayrollCoOnSiteID))
        pc = lk["pco"].get(epc.PayrollCoOnSiteID)
        if t is None or pc is None:                          # INNER JOIN tblProject / tblPullDownPayrollCoOnSite
            continue
        e, p = emps.get(t.EmployeeID), projs.get(t.ProjectID)
        if e is None or p is None:
            continue
        if mls and e.EmEmployeeStatusID != assigned_status_id:   # WHERE EmEmployeeStatusID = 17
            continue
        cw = cws.get((t.CustomerID, t.AssignWeek, t.AssignYear))
        if cw is None:                                        # INNER JOIN tblCustomerWeeks
            continue
        sm = lk["sm"].get(cw.CustomerWeekSalesmanID)
        fm = lk["foreman"].get(p.SiteForemanID) if p.SiteForemanID else None
        status_id = epc.EmployeePayrollCoOnSiteJobApplicationStatusID
        r = {"key": f"{epc.EmployeeID}-{epc.PayrollCoOnSiteID}", "EmployeeID": e.EmployeeID, "PayrollCoOnSiteID": epc.PayrollCoOnSiteID,
             "PayrollCoOnSiteInitials": pc.PullDownPayrollCoOnSiteInitials, "PayrollCoOnSiteColorID": getattr(pc, "PullDownPayrollCoOnSiteColorID", None),
             "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear, "CustomerID": t.CustomerID, "ProjectID": t.ProjectID,
             "CustomerBusName": custs.get(t.CustomerID),
             "Salesman": f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}" if sm else " ",
             "SiteName": p.SiteName, "SiteStreet": p.SiteStreet, "SiteCity": p.SiteCity, "SiteState": p.SiteState,
             "SiteForemanName": fm.CustomerForeman if fm else None, "SiteForemanPhone": fm.CustomerForemanPhone if fm else None,
             "EmLastName": e.EmLastName, "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmMobilePhone": e.EmMobilePhone,
             "WeekEndingDate": t.WeekEndingDate, "JobApplicationStatusDesc": lk["jas"].get(status_id),
             "AssignmentUserName": t.AssignmentUserName, "AssignmentTimestamp": t.AssignmentTimestamp,
             "FilterID": status_id, "FilterText": lk["jas"].get(status_id), "JobApplicationStatusID": status_id,
             "EmEmployeeStatusID": e.EmEmployeeStatusID}
        _notes(db, r, e, epc, note_counts)
        out.append(_misc(r))
    return out


def tsheets_hl(db: Session, start: date, end: date) -> list[dict]:
    lk = _lookups(db)
    epcs = {(x.EmployeeID, x.PayrollCoOnSiteID): x for x in db.execute(select(m.EmployeePayrollCoOnSite)).scalars()}
    cache: dict = {}
    out = []
    q = (select(m.Tracking).join(m.Project, m.Tracking.ProjectID == m.Project.ProjectID)
         .where(m.Tracking.WeekEndingDate >= start, m.Tracking.WeekEndingDate <= end, m.Project.ExpenseTypeID.is_(None)))
    for t in db.execute(q).scalars():
        e, c = t.employee, t.customer
        epc = epcs.get((t.EmployeeID, t.PayrollCoOnSiteID))
        cw = _cw(db, cache, t)
        if e is None or c is None or epc is None or cw is None:     # the INNER JOINs
            continue
        pc = lk["pco"].get(t.PayrollCoOnSiteID)
        sm = lk["sm"].get(cw.CustomerWeekSalesmanID)
        linked = not (t.HLinkTimesheet is None and t.HLinkTimesheetColor is None)
        r = {"key": str(t.TrackingID), "EmployeeID": e.EmployeeID, "PayrollCoOnSiteID": t.PayrollCoOnSiteID,
             "PayrollCoOnSiteInitials": pc.PullDownPayrollCoOnSiteInitials if pc else None, "CustomerID": t.CustomerID,
             "ProjectID": t.ProjectID, "TrackingID": t.TrackingID, "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear,
             "CustomerBusName": c.CustBusName, "SalesmanID": c.SalesmanID,
             "Salesman": lk["staff"].get(sm.OfficeStaffID) if sm and sm.OfficeStaffID else None,   # tblOfficeStaff.Initials
             "SiteName": t.project.SiteName if t.project else None, "SiteState": t.project.SiteState if t.project else None,
             "EmLastName": e.EmLastName, "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmMobilePhone": e.EmMobilePhone,
             "Grade": t.Grade, "WeekEndingDate": t.WeekEndingDate,
             "RegularHours": _f(t.RegularHours), "OvertimeHours": _f(t.OvertimeHours), "TotalHours": _f(t.TotalHours),
             "FilterID": -1 if linked else 0, "FilterText": "X" if linked else None, "HoursNote": t.HoursNote, "Semus": t.Semus,
             "EmployeeStatus": lk["status"].get(e.EmEmployeeStatusID),
             "JobApplicationStatusDesc": lk["jas"].get(epc.EmployeePayrollCoOnSiteJobApplicationStatusID),
             "EmEmployeeStatusID": e.EmEmployeeStatusID, "HLinkTimesheet": t.HLinkTimesheet, "HLinkTimesheetColor": t.HLinkTimesheetColor,
             "HLinkTimesheetCV": t.HLinkTimesheetCV, "HLinkTimesheetColorCV": t.HLinkTimesheetColorCV,
             "VerifySent": "X" if t.VerifySentUserName else None, "VerifySentUserName": t.VerifySentUserName,
             "VerifySentTimestamp": t.VerifySentTimestamp, "TimeTextSummary": t.TimeTextSummary, "TimeTextUserDate": t.TimeTextUserDate,
             "AutoTextUserName1": t.AutoTextUserName1, "AutoTextTimestamp1": t.AutoTextTimestamp1,
             "AutoTextUserName2": t.AutoTextUserName2, "AutoTextTimestamp2": t.AutoTextTimestamp2,
             "AssignmentUserName": t.AssignmentUserName, "AssignmentTimestamp": t.AssignmentTimestamp,
             "SendLiveCheck": None if t.SendLiveCheckColor is None else "X",
             "UseTextA": bool(c.UseTextA), "EmUseTextA": bool(e.EmUseTextA),
             # read by rptAllHoursNotIn / rptAllTSheetsNotIn through their joins to tblTracking / tblProject
             "SiteStreet": t.project.SiteStreet if t.project else None, "SiteCity": t.project.SiteCity if t.project else None,
             "CustPhone": t.CustPhone, "OCIPJob": t.project.OCIPJob if t.project else None,
             "RateJob": t.project.RateJob if t.project else None, "ShiftDifferential": t.project.ShiftDifferential if t.project else None}
        _notes(db, r, e, epc)
        for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
            r[f"{d}Hours"] = _f(getattr(t, f"{d}Hours"))
            r[f"{d}StatusFlagID"] = getattr(t, f"{d}StatusFlagID")
        out.append(r)
    out = [r for r in out if r["JobApplicationStatusDesc"] != "SUB"]                 # _DeleteSUB
    counts = Counter(r["EmployeeID"] for r in out)                                       # qryAssignedEmployeeSearchMultipleEntries
    totals: Counter = Counter()
    for r in out:
        totals[(r["EmployeeID"], r["WeekEndingDate"])] += r["TotalHours"] or 0           # EmployeeWeekTotalHours
    for r in out:
        r["MultipleEntries"] = counts[r["EmployeeID"]] > 1
        r["EmployeeWeekTotalHours"] = totals[(r["EmployeeID"], r["WeekEndingDate"])]
        _misc(r)
    return out
