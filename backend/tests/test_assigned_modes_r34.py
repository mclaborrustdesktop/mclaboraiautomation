"""Round 34: frmAssignedEmployeeSearch opened from the This Week menus in seven further modes (app/assigned_modes.py).
Expectations are computed here from the database with plain SQL, independently of the website code."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.assigned_modes import MODES, UNAVAILABLE, weeks_from_current_week_vs

BASE = ("FROM tblEmployee e JOIN tblTracking t ON e.MaxTrackingID = t.TrackingID "
        "JOIN tblCustomerWeeks cw ON cw.CustomerID = t.CustomerID AND cw.AssignWeek = t.AssignWeek AND cw.AssignYear = t.AssignYear "
        "JOIN tblCustomer c ON c.CustomerID = t.CustomerID")


def _assigned(engine) -> int:
    from app.assigned_modes import assigned_status_id

    with Session(engine) as s:
        return assigned_status_id(s)


def _get(client, headers, mode, **q):
    qs = "&".join(f"{k}={v}" for k, v in {"mode": mode, **q}.items())
    r = client.get(f"/api/tracking/assigned-search/mode?{qs}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_modes_that_read_the_last_tracking_record(client, admin_headers, engine):
    st = _assigned(engine)
    with Session(engine) as s:
        n_status17 = s.execute(text(f"SELECT COUNT(*) {BASE} WHERE e.EmEmployeeStatusID = {st}")).scalar()
        n_all = s.execute(text(f"SELECT COUNT(*) {BASE}")).scalar()
        yes = s.execute(text(f"SELECT COUNT(*) {BASE} WHERE e.EmEmployeeStatusID = {st} AND e.EmSmartPhone = 'Yes'")).scalar()
        nulls = s.execute(text(f"SELECT COUNT(*) {BASE} WHERE e.EmEmployeeStatusID = {st} AND e.EmSmartPhone IS NULL")).scalar()
        face_yes = s.execute(text(f"SELECT COUNT(*) {BASE} WHERE e.EmEmployeeStatusID = {st} AND e.FaceMeeting = 1")).scalar()
        emails = s.execute(text(f"SELECT COUNT(*) {BASE} WHERE e.EmEmployeeStatusID = {st} AND e.EmEmail IS NOT NULL")).scalar()
    assert n_all > 0 and n_status17 > 0     # the checks below must not pass on an empty result
    sp = _get(client, admin_headers, "Smart Phone")["rows"]
    assert len(sp) == n_status17
    assert sum(1 for r in sp if r["FilterID"] == -1) == yes and sum(1 for r in sp if r["FilterID"] is None) == nulls
    assert all(r["FilterText"] == (None if r["FilterID"] is None else r["FilterText"]) and r["EmEmployeeStatusID"] == st for r in sp)
    fm = _get(client, admin_headers, "Face Meeting")
    assert len(fm["rows"]) == n_status17 and sum(1 for r in fm["rows"] if r["FilterID"] == -1) == face_yes
    assert all(r["FilterText"] in ("Yes", "No") and r["FaceMeetingNotes"] is None for r in fm["rows"])
    assert fm["unavailable_columns"] == ["FaceMeetingNotes"]
    em = _get(client, admin_headers, "Email Addresses")["rows"]
    assert len(em) == n_status17 and sum(1 for r in em if r["EmEmail"]) == emails
    osha = _get(client, admin_headers, "OSHA")
    assert len(osha["rows"]) == n_status17 and osha["unavailable_columns"] == ["EmOSHANotes"] and all(r["EmOSHANotes"] is None for r in osha["rows"])
    lic = _get(client, admin_headers, "Employee Licenses")["rows"]
    with Session(engine) as s:   # LEFT JOIN tblEmployeeLicenses: one row per license, one row for an employee without one
        expected = s.execute(text(f"SELECT COUNT(*) FROM (SELECT e.EmployeeID eid {BASE}) b LEFT JOIN tblEmployeeLicenses l ON l.EmployeeID = b.eid")).scalar()
    assert len(lic) == expected >= n_all
    assert all("EmployeeLicenseExpDate" in r and "EmQualification" in r and "EmTrade" in r for r in lic)
    # every row carries the UpdateMisc fields
    for r in sp[:5]:
        assert r["Description"] == f"{r['EmLastName'] or ''}, {r['CustomerBusName'] or ''}, {r['SiteName'] or ''}, {r['Salesman'] or ''}"


def test_attendance_is_the_flag_of_the_chosen_work_date(client, admin_headers, engine):
    with Session(engine) as s:
        wk = s.execute(text("SELECT WeekEndingDate FROM tblTracking GROUP BY WeekEndingDate ORDER BY COUNT(*) DESC LIMIT 1")).scalar()
    we = date.fromisoformat(str(wk)[:10])
    work = we - timedelta(days=2)                      # Wednesday of the Sat-Fri week that ends on we
    j = _get(client, admin_headers, "Attendance", work_date=work.isoformat())
    day = {0: "Sat", 1: "Sun", 2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri"}[(work - (we - timedelta(days=6))).days]
    with Session(engine) as s:
        rows = s.execute(text(f"SELECT t.TrackingID, t.{day}StatusFlagID FROM tblTracking t JOIN tblProject p ON p.ProjectID = t.ProjectID "
                              "WHERE t.WeekEndingDate LIKE :w AND p.ExpenseTypeID IS NULL"), {"w": f"{we.isoformat()}%"}).all()
    assert len(j["rows"]) == len(rows) > 0
    want = {tid: f for tid, f in rows}
    assert all(r["FilterID"] == want[r["TrackingID"]] for r in j["rows"])
    assert all(r["WorkDate"] == work.isoformat() for r in j["rows"])


def test_deleted_employees_are_those_missing_this_week(client, admin_headers, engine):
    with Session(engine) as s:
        weeks = [str(w)[:10] for (w,) in s.execute(text("SELECT DISTINCT WeekEndingDate FROM tblTracking ORDER BY WeekEndingDate DESC")).all()]
    this = date.fromisoformat(weeks[0])
    start, end = weeks_from_current_week_vs(this, "Last 1 Month")
    assert end == this - timedelta(days=7) and start <= end
    j = _get(client, admin_headers, "Deleted Employees Tracking", week=this.isoformat(), start=start.isoformat(), end=end.isoformat())
    with Session(engine) as s:
        in_this = {e for (e,) in s.execute(text("SELECT DISTINCT EmployeeID FROM tblTracking WHERE WeekEndingDate LIKE :w"), {"w": f"{this.isoformat()}%"}).all()}
    assert all(r["EmployeeID"] not in in_this for r in j["rows"])
    assert all(start <= date.fromisoformat(str(r["WeekEndingDate"])[:10]) <= end for r in j["rows"])


def test_week_vs_options_follow_dateadd():
    d = date(2026, 12, 11)
    assert weeks_from_current_week_vs(d, "Last Week") == (date(2026, 12, 4), date(2026, 12, 4))
    assert weeks_from_current_week_vs(d, "Last 1 Month") == (date(2026, 11, 4), date(2026, 12, 4))
    assert weeks_from_current_week_vs(date(2026, 3, 31), "Last 1 Month")[0] == date(2026, 2, 24)   # end 3/24 -> 2/24
    assert weeks_from_current_week_vs(d, "Last 12 Months")[0] == date(2025, 12, 4)


def test_unknown_mode_and_the_blocked_modes_are_refused(client, admin_headers):
    for mode in ("Health Ins", "ID Drivers License", "Interview Questions", "Resume or Work History", "Nope"):
        assert client.get(f"/api/tracking/assigned-search/mode?mode={mode}", headers=admin_headers).status_code == 404
    assert set(MODES) == {"Employee Licenses", "Email Addresses", "Smart Phone", "Face Meeting", "OSHA", "Attendance", "Deleted Employees Tracking"}
    assert UNAVAILABLE == {"OSHA": ["EmOSHANotes"], "Face Meeting": ["FaceMeetingNotes"]}
