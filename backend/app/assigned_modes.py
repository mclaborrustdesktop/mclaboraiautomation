"""frmAssignedEmployeeSearch - the seven further modes the This Week menus (cboAdmin / cboReports) open it in:
Employee Licenses, Email Addresses, Smart Phone, Face Meeting, OSHA, Attendance and Deleted Employees Tracking.

Each mode is the holding rows of its office append query (+ qryAssignedEmployeeSearchHolding_UpdateMisc), built from the website database:

  Employee Licenses   qryAssignedEmployeeSearchHolding_AppendEmployeeLicenses
  Email Addresses     ..._AppendEmailAddresses     (employees with status 17)
  Smart Phone         ..._AppendSmartPhone         (status 17; FilterID Null / -1 Yes / 1 other)
  Face Meeting        ..._AppendFaceMeeting        (status 17; FilterID -1 Yes / 1 No)
  OSHA                ..._AppendOSHA               (status 17; FilterID = OSHA10StatusID)
  Attendance          ..._AppendAttendance         (one row per tracking row of the week, the flag of the chosen work date)
  Deleted Employees   ..._AppendDeletedEmployeesTracking (employees tracked in the start..end weeks but not in this week)

qryTracking_EmployeeIDLastCustomerInTracking = the employee's tblEmployee.MaxTrackingID record joined to its customer week.

NOT built here (columns / tables the website was never approved to read, see docs/production/this-week-menu-entry-classification.md):
tblEmployee.EmOSHANotes and FaceMeetingNotes (the two note columns stay empty in OSHA / Face Meeting), and the modes ID Drivers License,
Interview Questions, Resume or Work History and Health Ins."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .assigned_search import _misc

MODES = ("Employee Licenses", "Email Addresses", "Smart Phone", "Face Meeting", "OSHA", "Attendance", "Deleted Employees Tracking")
ASSIGNED_STATUS = 17            # the WHERE of the Smart Phone / Face Meeting / OSHA / Email Addresses queries (tblEmployee.EmEmployeeStatusID = 17)


def assigned_status_id(db: Session) -> int:
    """EmEmployeeStatusID 17 = the office's 'Assigned' status; the demo pull-down list has no id 17, so its 'On Assignment' status stands in there
    (the same rule as routers/tracking._assigned_status_id)."""
    if db.get(m.PullDownEmployeeStatus, ASSIGNED_STATUS) is not None:
        return ASSIGNED_STATUS
    row = db.execute(select(m.PullDownEmployeeStatus).where(m.PullDownEmployeeStatus.PullDownEmployeeStatus == "On Assignment")).scalars().first()
    return row.PullDownEmployeeStatusID if row else ASSIGNED_STATUS
UNAVAILABLE = {"OSHA": ["EmOSHANotes"], "Face Meeting": ["FaceMeetingNotes"]}   # not approved columns: shown empty, said so in the answer
DAY_COL = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]    # Access week: Saturday .. Friday
CURRENT_WEEK_VS = ["Last Week", "Last 1 Month", "Last 2 Months", "Last 4 Months", "Last 6 Months", "Last 12 Months"]


def _d(v):
    return v.date() if isinstance(v, datetime) else v


def _add_months(d: date, n: int) -> date:
    y, mo = divmod(d.year * 12 + d.month - 1 + n, 12)
    mo += 1
    last = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]
    return date(y, mo, min(d.day, last))


def weeks_from_current_week_vs(week_end: date, vs: str) -> tuple[date, date]:
    """SetWeeksFromCurrentWeekVs: End = txtWeekEndingDate - 1 week; Start = End (Last Week) or End - n months (DateAdd "m")."""
    end = week_end - timedelta(days=7)
    n = {"Last Week": 0, "Last 1 Month": -1, "Last 2 Months": -2, "Last 4 Months": -4, "Last 6 Months": -6, "Last 12 Months": -12}[vs]
    return (end if n == 0 else _add_months(end, n)), end


def _base(db: Session):
    """qryTracking_EmployeeIDLastCustomerInTracking joined to the employee: one dict per employee with a MaxTrackingID."""
    sm = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    status = {s.PullDownEmployeeStatusID: s.PullDownEmployeeStatus for s in db.execute(select(m.PullDownEmployeeStatus)).scalars()}
    trade = {t.PullDownTradeID: t.PullDownTrade for t in db.execute(select(m.PullDownTrade)).scalars()}
    q = (select(m.Employee, m.Tracking, m.Customer, m.Project, m.CustomerWeek)
         .join(m.Tracking, m.Employee.MaxTrackingID == m.Tracking.TrackingID)
         .join(m.CustomerWeek, (m.CustomerWeek.CustomerID == m.Tracking.CustomerID) & (m.CustomerWeek.AssignWeek == m.Tracking.AssignWeek) & (m.CustomerWeek.AssignYear == m.Tracking.AssignYear))   # INNER JOIN tblCustomerWeeks (the customer's week of that tracking record, matched by its week / year)
         .join(m.Customer, m.Customer.CustomerID == m.Tracking.CustomerID)
         .outerjoin(m.Project, m.Project.ProjectID == m.Tracking.ProjectID))
    out = {}
    for e, t, c, p, cw in db.execute(q).all():
        s = sm.get(cw.CustomerWeekSalesmanID)
        out[e.EmployeeID] = {
            "e": e, "status": status.get(e.EmEmployeeStatusID), "trade": trade.get(e.EmTradeID),
            "r": {"EmployeeID": e.EmployeeID, "CustomerID": t.CustomerID, "ProjectID": t.ProjectID, "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear, "PayrollCoOnSiteID": t.PayrollCoOnSiteID,
                  "CustomerBusName": c.CustBusName, "SiteName": p.SiteName if p else None, "SiteCity": p.SiteCity if p else None, "SiteState": p.SiteState if p else None,
                  "EmLastName": e.EmLastName, "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmMobilePhone": e.EmMobilePhone,
                  "WeekEndingDate": _d(cw.WeekEndingDate), "Grade": t.Grade, "GradeChange": t.GradeChange,
                  "AssignmentUserName": t.AssignmentUserName, "AssignmentTimestamp": t.AssignmentTimestamp,
                  "Salesman": f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}" if s else " ",
                  "EmEmployeeStatusID": e.EmEmployeeStatusID}}
    return out


def _finish(rows: list[dict]) -> list[dict]:
    for i, r in enumerate(rows):
        r["key"] = f"{r.get('EmployeeID')}-{i}"
        r.setdefault("EmployeeNotesHistory", "Notes")
        _misc(r)
    return rows


def _only(rows: list[dict], permitted: set | None) -> list[dict]:
    """SECURITY FILTER (intentional difference from Access, which joins no company permission in these modes): every row is an ASSIGNMENT (the employee's last tracking record, or the tracking
    row of the week); it is kept only when that assignment's payroll company is one the staff member may see. A row whose assignment has no company cannot be associated with an authorized
    company and is dropped, never guessed. permitted=None is the unrestricted Access result (parity comparisons)."""
    return rows if permitted is None else [r for r in rows if r.get("PayrollCoOnSiteID") in permitted]


def rows_for(db: Session, mode: str, *, week_end: date, work_date: date | None = None, start: date | None = None, end: date | None = None, permitted: set | None = None) -> list[dict]:
    if mode not in MODES:
        raise ValueError(mode)
    if mode == "Attendance":
        return _attendance(db, work_date or date.today(), permitted)
    if mode == "Deleted Employees Tracking":
        return _deleted(db, week_end, start, end, permitted)
    base = _base(db)
    rows: list[dict] = []
    if mode == "Employee Licenses":
        lic: dict[int, list] = {}
        states = {s.PullDownStateID: s.PullDownState for s in db.execute(select(m.PullDownState)).scalars()}
        for lc in db.execute(select(m.EmployeeLicense)).scalars():
            lic.setdefault(lc.EmployeeID, []).append(lc)
        qual = {x.PullDownQualificationID: x.PullDownQualification for x in db.execute(select(m.PullDownQualification)).scalars()}
        for eid, b in base.items():              # LEFT JOIN tblEmployeeLicenses: one row per license, one row when there is none
            for lc in (lic.get(eid) or [None]):
                r = dict(b["r"])
                r.update({"EmQualification": qual.get(b["e"].EmQualificationID), "EmployeeLicenseState": states.get(lc.EmployeeLicenseStateID) if lc else None,
                          "EmployeeLicenseExpDate": _d(lc.EmployeeLicenseExpDate) if lc else None, "EmployeeLicenseCopyOnFile": lc.EmployeeLicenseCopyOnFile if lc else None,
                          "EmployeeLicenseNotes": lc.EmployeeLicenseNotes if lc else None, "FilterID": b["e"].EmEmployeeStatusID, "FilterText": b["status"],
                          "EmTrade": b["trade"]})
                rows.append(r)
    else:
        osha = {x.PullDownOSHA10StatusID: x.PullDownOSHA10StatusDesc for x in db.execute(select(m.PullDownOSHA10Status)).scalars()}
        assigned = assigned_status_id(db)
        for eid, b in base.items():
            e = b["e"]
            if e.EmEmployeeStatusID != assigned:
                continue
            r = dict(b["r"])
            if mode == "Email Addresses":
                r.update({"EmEmail": e.EmEmail, "FilterID": None, "FilterText": None})
            elif mode == "Smart Phone":
                r.update({"FilterID": None if e.EmSmartPhone is None else (-1 if e.EmSmartPhone == "Yes" else 1), "FilterText": e.EmSmartPhone})
            elif mode == "Face Meeting":
                r.update({"FilterID": -1 if e.FaceMeeting else 1, "FilterText": "Yes" if e.FaceMeeting else "No", "FaceMeetingNotes": None})
            elif mode == "OSHA":
                r.update({"FilterID": e.OSHA10StatusID, "FilterText": osha.get(e.OSHA10StatusID), "EmOSHANotes": None})
            rows.append(r)
    return _finish(_only(rows, permitted))


def _attendance(db: Session, work: date, permitted: set | None = None) -> list[dict]:
    """AppendAttendance: this work week's tracking rows (no expense jobs); FilterID / FilterText = the status flag of the work date's day column."""
    from .seed import access_week_year, week_ending

    we = week_ending(work)
    aw, ay = access_week_year(we)
    day = DAY_COL[(work - (we - timedelta(days=6))).days]       # Sat..Fri of the week that ends on `we`
    flags = {f.PullDownStatusFlagID: f.PullDownStatusFlagDesc for f in db.execute(select(m.PullDownStatusFlag)).scalars()}
    sm = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    q = (select(m.Tracking, m.Employee, m.Customer, m.Project, m.CustomerWeek)
         .join(m.Project, m.Project.ProjectID == m.Tracking.ProjectID).join(m.Employee, m.Employee.EmployeeID == m.Tracking.EmployeeID)
         .join(m.Customer, m.Customer.CustomerID == m.Tracking.CustomerID)
         .join(m.CustomerWeek, (m.CustomerWeek.CustomerID == m.Tracking.CustomerID) & (m.CustomerWeek.AssignWeek == m.Tracking.AssignWeek) & (m.CustomerWeek.AssignYear == m.Tracking.AssignYear))
         .where(m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay, m.Project.ExpenseTypeID.is_(None)))
    rows = []
    for t, e, c, p, cw in db.execute(q).all():
        fid = getattr(t, f"{day}StatusFlagID")
        s = sm.get(cw.CustomerWeekSalesmanID)
        r = {"TrackingID": t.TrackingID, "CustomerID": t.CustomerID, "EmployeeID": t.EmployeeID, "ProjectID": t.ProjectID, "AssignWeek": aw, "AssignYear": ay,
             "CustomerBusName": c.CustBusName, "Salesman": f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}" if s else " ",
             "SiteName": p.SiteName, "SiteStreet": p.SiteStreet, "SiteCity": p.SiteCity, "SiteState": p.SiteState,
             "EmLastName": e.EmLastName, "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmMobilePhone": e.EmMobilePhone,
             "WeekEndingDate": _d(cw.WeekEndingDate), "FilterID": fid, "FilterText": flags.get(fid), "HoursNote": t.HoursNote,
             "AssignmentUserName": t.AssignmentUserName, "AssignmentTimestamp": t.AssignmentTimestamp, "LastWeekEndingDate": _d(e.MaxWeekEndingDate),
             "WorkDate": work, "EmEmployeeStatusID": e.EmEmployeeStatusID}
        for d in DAY_COL:
            r[f"{d}StatusFlagID"] = getattr(t, f"{d}StatusFlagID")
        r["PayrollCoOnSiteID"] = t.PayrollCoOnSiteID
        rows.append(r)
    return _finish(_only(rows, permitted))


def _deleted(db: Session, week_end: date, start: date | None, end: date | None, permitted: set | None = None) -> list[dict]:
    """AppendDeletedEmployeesTracking: employees tracked in [start, end] (qryTracking_EmployeeIDLastWeekTracking, week/year pairs) that have no tracking
    row this week (qryTracking_EmployeeIDMissingThisWeekTracking); their rows of those weeks (no expense jobs) with the last customer's week."""
    from .seed import access_week_year

    start, end = start or end or (week_end - timedelta(days=7)), end or week_end - timedelta(days=7)
    aw, ay = access_week_year(week_end)
    this_week = {r for (r,) in db.execute(select(m.Tracking.EmployeeID).where(m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay).distinct()).all()}
    pairs = {(eid, w, y) for eid, w, y in db.execute(select(m.Tracking.EmployeeID, m.Tracking.AssignWeek, m.Tracking.AssignYear)
                                                     .where(m.Tracking.WeekEndingDate >= start, m.Tracking.WeekEndingDate <= end).distinct()).all() if eid not in this_week}
    if not pairs:
        return []
    sm = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    trade = {t.PullDownTradeID: t.PullDownTrade for t in db.execute(select(m.PullDownTrade)).scalars()}
    last = {eid: b["r"]["WeekEndingDate"] for eid, b in _base(db).items()}
    emp_ids = {p[0] for p in pairs}
    q = (select(m.Tracking, m.Employee, m.Customer, m.Project, m.CustomerWeek)
         .join(m.Project, m.Project.ProjectID == m.Tracking.ProjectID).join(m.Employee, m.Employee.EmployeeID == m.Tracking.EmployeeID)
         .join(m.Customer, m.Customer.CustomerID == m.Tracking.CustomerID)
         .join(m.CustomerWeek, (m.CustomerWeek.CustomerID == m.Tracking.CustomerID) & (m.CustomerWeek.AssignWeek == m.Tracking.AssignWeek) & (m.CustomerWeek.AssignYear == m.Tracking.AssignYear))
         .where(m.Tracking.EmployeeID.in_(emp_ids), m.Project.ExpenseTypeID.is_(None)))
    rows = []
    for t, e, c, p, cw in db.execute(q).all():
        if (t.EmployeeID, t.AssignWeek, t.AssignYear) not in pairs:
            continue
        s = sm.get(cw.CustomerWeekSalesmanID)
        rows.append({"EmployeeID": t.EmployeeID, "CustomerID": t.CustomerID, "ProjectID": t.ProjectID, "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear,
                     "CustomerBusName": c.CustBusName, "Salesman": f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}" if s else " ", "SiteName": p.SiteName,
                     "EmLastName": e.EmLastName, "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmMobilePhone": e.EmMobilePhone,
                     "WeekEndingDate": _d(cw.WeekEndingDate), "LastWeekEndingDate": last.get(t.EmployeeID), "EmTrade": trade.get(e.EmTradeID),
                     "AssignmentUserName": t.AssignmentUserName, "AssignmentTimestamp": t.AssignmentTimestamp, "EmEmployeeStatusID": e.EmEmployeeStatusID,
                     "PayrollCoOnSiteID": t.PayrollCoOnSiteID})
    return _finish(_only(rows, permitted))
