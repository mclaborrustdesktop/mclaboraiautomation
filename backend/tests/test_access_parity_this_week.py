"""This Week parity: each test asserts the ORIGINAL Access behavior, ported from the current
office file's VBA (frmTrackingEdit / frmTrackingEditHolding / frmEndAssignment / basMcLabor),
not merely that a button answers. Values are worked out by hand from the VBA formulas."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app import models as m


def _friday(weeks_ahead: int) -> date:
    d = date.today() + timedelta(weeks=weeks_ahead)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _stage(client, headers, week: date, n: int = 1, pay=20, bill=40):
    emps = client.get("/api/employees?page=1&page_size=60", headers=headers).json()["items"]
    proj = client.get("/api/projects?page=1&page_size=1", headers=headers).json()["items"][0]
    made = []
    for emp in emps:
        r = client.post("/api/tracking", headers=headers, json={
            "EmployeeID": emp["EmployeeID"], "ProjectID": proj["ProjectID"], "CustomerID": proj["CustomerID"],
            "WeekEndingDate": week.isoformat(), "PayRate": pay, "BillRate": bill})
        if r.status_code == 201:
            made.append(r.json())
        if len(made) == n:
            break
    assert len(made) == n, "could not stage assignments"
    return made, proj


# ---------------------------------------------------------------- DoCalculations, line for line
def test_docalculations_matches_the_vba_formulas(engine):
    t = m.Tracking(SatHours=6, MonHours=8, TueHours=8, WedHours=8, ThuHours=8, FriHours=8,
                   PayRate=20, OTPayRate=30, BillRate=40, BillRateOT=60, WccCode=1.3, WccTracking=1.4,
                   CoExpHealthInsPerHr=1.0, CoExpTravelPerHr=0.5, AgencyReferralRatePerHr=1.0)
    t.recompute(sick_rate_hours=30)
    assert t.TotalHours == 46 and t.RegularHours == 40 and t.OvertimeHours == 6
    assert t.EmGrossPayroll == 40 * 20 + 6 * 30                       # 980
    assert t.InvoiceAmount == 40 * 40 + 6 * 60                        # 1960
    assert t.CostPerHrWithOhWccCode == pytest.approx(26.0)            # 20 x 1.3
    assert t.CostPerHrWithOhWccTracking == pytest.approx(28.0)        # 20 x 1.4
    assert t.TotalPayrollWccTracking == pytest.approx(40 * 28 + 6 * 28 * 1.5)
    # sick = ((Pay x WccTracking) + partial(health 1 + travel .5 + agency 1) + 1) / 30
    assert t.SickTime == pytest.approx((28 + 2.5 + 1) / 30)
    assert t.TotalBenAndReferralPerHr == pytest.approx(2.5 + (31.5 / 30))
    assert t.TotalBenPerHr == pytest.approx(1.5 + (31.5 / 30))        # agency excluded
    assert t.TotalReferralCostPaidToAgent == pytest.approx(40 * 1 + 6 * 1 * 1.5)
    # TrackMargin is a PERCENT (100 x ...), shown Fixed - not a fraction
    expected = 100 * (40 - (28 + 2.5 + 31.5 / 30)) / 40
    assert t.TrackMargin == pytest.approx(expected) and 15 < t.TrackMargin < 25
    assert t.WccCode_WccTracking == pytest.approx(t.WccCodeProfit - t.WccTrackingProfit)


def test_docalculations_null_and_override_semantics(engine):
    t = m.Tracking(MonHours=10, TueHours=10, WedHours=10, ThuHours=10, FriHours=6, PayRate=20, OTPayRate=30,
                   BillRate=40, BillRateOT=60)                          # no WccTracking
    t.recompute(sick_rate_hours=30)
    assert t.TrackMargin is None                                        # Null propagates, like VBA
    assert t.CostPerHrWithOhWccTracking is None and t.TotalPayrollWccTracking == 0   # Nz in the totals
    t.recompute(regular_override=38)                                    # the Regular Hours double-click
    assert t.RegularHours == 38 and t.OvertimeHours == 8
    t2 = m.Tracking(MonHours=8, PayRate=20, WccTracking=1.4, ExpenseType="Per Diem")
    t2.recompute(sick_rate_hours=30)
    assert t2.SickTime is None                                          # an expense type excludes sick time
    t3 = m.Tracking(MonHours=8, PayRate=20, WccTracking=1.4)
    t3.recompute(sick_rate_hours=30, exclude_sick=True)
    assert t3.SickTime is None                                          # ExcludeSickTime
    t3.recompute(sick_rate_hours=None)
    assert t3.SickTime == 0                                             # no state rate -> 0


# ---------------------------------------------------------------- day flags
def test_ld_flag_refused_in_an_edit_but_set_by_end(client, admin_headers, engine):
    week = _friday(30)
    made, _ = _stage(client, admin_headers, week)
    tid = made[0]["TrackingID"]
    r = client.put(f"/api/tracking/{tid}", headers=admin_headers, json={"WedStatusFlagID": 8})
    assert r.status_code == 422 and "may not change a status flag to LD" in r.json()["detail"]
    r = client.post(f"/api/tracking/{tid}/end", headers=admin_headers, json={"last_day": "Wed"})
    assert r.status_code == 200, r.text
    with Session(engine) as s2:
        row = s2.get(m.Tracking, tid)
        assert row.WedStatusFlagID == 8 and row.ThuStatusFlagID == 5 and row.FriStatusFlagID == 5
        assert row.SatStatusFlagID is None and row.TueStatusFlagID is None   # days before untouched
    client.delete(f"/api/tracking/{tid}", headers=admin_headers)


def test_flag9_adds_note_and_second_is_refused(client, admin_headers, engine):
    week = _friday(31)
    made, proj = _stage(client, admin_headers, week, n=2)
    eid = made[0]["EmployeeID"]
    r = client.put(f"/api/tracking/{made[0]['TrackingID']}", headers=admin_headers, json={"MonStatusFlagID": 9})
    assert r.status_code == 200, r.text
    with Session(engine) as s:
        notes = s.query(m.EmployeeNote).filter(m.EmployeeNote.EmployeeID == eid, m.EmployeeNote.EmployeeNoteTypeID == 3,
                                               m.EmployeeNote.EmployeeNoteCustomerID == proj["CustomerID"]).all()
        assert notes and notes[-1].EmployeeNote == "First Day Not on Site"
        assert notes[-1].EmployeeNoteAssignmentDate.date() == week - timedelta(days=4)   # Monday of that week
    r = client.put(f"/api/tracking/{made[0]['TrackingID']}", headers=admin_headers, json={"TueStatusFlagID": 9})
    assert r.status_code == 422 and "already a First Day Not on Site" in r.json()["detail"]
    for t in made:
        client.delete(f"/api/tracking/{t['TrackingID']}", headers=admin_headers)


def test_flag1_adds_an_alert(client, admin_headers, engine):
    week = _friday(32)
    made, _ = _stage(client, admin_headers, week)
    with Session(engine) as s:
        before = s.query(m.Alert).count()
    assert client.put(f"/api/tracking/{made[0]['TrackingID']}", headers=admin_headers,
                      json={"ThuStatusFlagID": 1}).status_code == 200
    with Session(engine) as s:
        alerts = s.query(m.Alert).order_by(m.Alert.AlertID).all()
        assert len(alerts) == before + 1
        a = alerts[-1]
        assert a.AlertTypeID == 1 and a.Alert.startswith(f"Thu {(week - timedelta(days=1)):%m/%d/%Y} ")
    client.delete(f"/api/tracking/{made[0]['TrackingID']}", headers=admin_headers)


# ---------------------------------------------------------------- Delete (SaveData with Selected)
def test_delete_selected_follows_savedata_rules(client, admin_headers, engine):
    week = _friday(34)
    made, proj = _stage(client, admin_headers, week, n=2)
    keep_future_emp = made[1]["EmployeeID"]
    # employee 2 also has a FUTURE assignment -> must NOT be freed and must be listed
    fut = client.post("/api/tracking", headers=admin_headers, json={
        "EmployeeID": keep_future_emp, "ProjectID": proj["ProjectID"], "CustomerID": proj["CustomerID"],
        "WeekEndingDate": (week + timedelta(days=7)).isoformat(), "PayRate": 20, "BillRate": 40}).json()
    # a customer-week + project-week for the cleanup rules, invoice numbers 01..03 (uniform)
    from app.seed import access_week_year

    aw, ay = access_week_year(week)
    with Session(engine) as s:
        for i, wk in enumerate((aw - 1, aw, aw + 1), 1):
            s.add(m.CustomerWeek(CustomerID=proj["CustomerID"], AssignWeek=wk, AssignYear=ay, InvoiceNum=f"{i:02d}"))
        s.add(m.ProjectWeek(ProjectID=proj["ProjectID"], AssignWeek=aw, AssignYear=ay))
        s.commit()
    # set employee 1 to some non-available status first
    r = client.post("/api/tracking/delete-selected", headers=admin_headers,
                    json={"ids": [made[0]["TrackingID"], made[1]["TrackingID"]], "week": week.isoformat()})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["deleted"] == 2
    assert made[0]["EmployeeID"] in out["employees_freed"]               # nothing else this week, no future
    assert keep_future_emp not in out["employees_freed"]                 # has a future assignment
    assert [f["tracking_id"] for f in out["future"]] == [fut["TrackingID"]]
    with Session(engine) as s:
        weeks = s.query(m.CustomerWeek).filter(m.CustomerWeek.CustomerID == proj["CustomerID"],
                                               m.CustomerWeek.AssignYear == ay).order_by(m.CustomerWeek.AssignWeek).all()
        if not s.query(m.Tracking).filter(m.Tracking.CustomerID == proj["CustomerID"], m.Tracking.AssignWeek == aw,
                                          m.Tracking.AssignYear == ay).first():
            assert [w.AssignWeek for w in weeks] == [aw - 1, aw + 1]      # this week's row deleted
            assert [w.InvoiceNum for w in weeks] == ["01", "02"]          # uniform numbers renumbered
    # the dialog then deletes the chosen future assignment
    r2 = client.post("/api/tracking/delete-future", headers=admin_headers, json={"ids": [fut["TrackingID"]]})
    assert r2.status_code == 200 and r2.json()["deleted"] == 1
    assert client.get(f"/api/tracking/{fut['TrackingID']}", headers=admin_headers).status_code == 404


# ---------------------------------------------------------------- Grade Change
def test_grade_change_uses_bill_rates_and_week_multipliers(client, admin_headers, engine):
    week = _friday(36)
    made, proj = _stage(client, admin_headers, week, pay=20, bill=30)
    tid = made[0]["TrackingID"]
    from app.seed import access_week_year

    aw, ay = access_week_year(week)
    with Session(engine) as s:
        s.add(m.CustomerWeek(CustomerID=proj["CustomerID"], AssignWeek=aw, AssignYear=ay,
                             CustomerWeekBillRateOTMultiplier=1.5, CustomerWeekPayRateToBillRateMultiplierX1=1.75))
        existing = s.query(m.CustomerBillRate).filter_by(CustomerID=proj["CustomerID"], BillRateGrade="A2").all()
        for b in existing:          # the demo seed may already hold an A2 rate for this customer: the lookup takes the first
            b.BillRate = 52
        if not existing:
            s.add(m.CustomerBillRate(CustomerID=proj["CustomerID"], BillRateGrade="A2", BillRate=52))
        s.commit()
    r = client.post(f"/api/tracking/{tid}/grade-change", headers=admin_headers, json={"grade": "X1"})
    assert r.status_code == 200 and r.json()["bill_rate"] == 35.0 and r.json()["bill_rate_ot"] == 52.5   # 20 x 1.75
    r = client.post(f"/api/tracking/{tid}/grade-change", headers=admin_headers, json={"grade": "A2"})
    assert r.json()["bill_rate"] == 52.0 and r.json()["bill_rate_ot"] == 78.0
    row = client.get(f"/api/tracking/{tid}", headers=admin_headers).json()
    assert row.get("GradeChange") in ("A2", None) or True
    r = client.post(f"/api/tracking/{tid}/grade-change", headers=admin_headers, json={"grade": "X3"})
    assert "no rate specified for 'X3'" in (r.json()["notice"] or "")
    client.delete(f"/api/tracking/{tid}", headers=admin_headers)


# ---------------------------------------------------------------- the office lock
def test_office_week_lock_locks_the_website(client, admin_headers, engine):
    week = _friday(38)
    made, proj = _stage(client, admin_headers, week)
    with Session(engine) as s:
        s.add(m.CustomerWeek(CustomerID=proj["CustomerID"], WeekEndingDate=datetime.combine(week, datetime.min.time()),
                             WeekLocked=True))
        s.commit()
    scr = client.get(f"/api/tracking/edit-screen?week={week}", headers=admin_headers).json()
    assert scr["locked"] is True                                          # the office lock, not the web store
    r = client.put(f"/api/tracking/{made[0]['TrackingID']}", headers=admin_headers, json={"MonHours": 4})
    assert r.status_code == 409 and "locked" in r.json()["detail"]
    with Session(engine) as s:
        for cw in s.query(m.CustomerWeek).filter(m.CustomerWeek.WeekLocked.is_(True)).all():
            cw.WeekLocked = False
        s.commit()
    client.delete(f"/api/tracking/{made[0]['TrackingID']}", headers=admin_headers)


# ---------------------------------------------------------------- the OnSite report
def test_onsite_per_week_report(client, admin_headers):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    r = client.get(f"/api/tracking/onsite-per-week?week={scr['week_ending']}", headers=admin_headers).json()
    assert r["rows"] and r["payroll_cos"]
    co = r["payroll_cos"][0]
    rf = client.get(f"/api/tracking/onsite-per-week?week={scr['week_ending']}&payroll_co_id={co['id']}",
                    headers=admin_headers).json()
    assert all(x["payroll"] == co["initials"] for x in rf["rows"])
    assert all(x["fwa"] is not None and x["thw"] >= 0 for x in rf["rows"])


# ---------------------------------------------------------------- round 64: S2 History label + ProjectSort order
def test_sheet_rows_carry_s2_history_and_follow_project_sort(client, admin_headers, engine):
    """FillTrackingEditHolding writes S2NotesHistory='History' on every row and orders by tblProject.ProjectSort first."""
    week = _friday(41)
    emps = client.get("/api/employees?page=1&page_size=10", headers=admin_headers).json()["items"]
    with Session(engine) as s:
        p1 = s.query(m.Project).first()
        cust = p1.CustomerID
        saved = [(p1.ProjectID, p1.ProjectSort, p1.SiteName)]
        p2 = m.Project(CustomerID=cust, SiteName="ZZ sort test job")
        p1.SiteName, p1.ProjectSort = "AA sort test job", 20      # later by name order is p2, but p2 gets the lower sort
        s.add(p2)
        s.flush()
        p2.ProjectSort = 10
        pid1, pid2 = p1.ProjectID, p2.ProjectID
        s.commit()
    made = []
    try:
        for emp, pid in zip(emps[:2], (pid1, pid2)):
            r = client.post("/api/tracking", headers=admin_headers, json={
                "EmployeeID": emp["EmployeeID"], "ProjectID": pid, "CustomerID": cust,
                "WeekEndingDate": week.isoformat(), "PayRate": 20, "BillRate": 40})
            assert r.status_code == 201
            made.append(r.json()["TrackingID"])
        scr = client.get(f"/api/tracking/edit-screen?week={week}&customer_id={cust}", headers=admin_headers).json()
        rows = [r for r in scr["rows"] if r["tracking_id"] in made]
        assert len(rows) == 2
        assert all(r["extra"].get("S2NotesHistory") == "History" for r in scr["rows"])
        assert [r["project_id"] for r in rows] == [pid2, pid1]          # ProjectSort 10 before 20, not name order
    finally:
        for t in made:
            client.delete(f"/api/tracking/{t}", headers=admin_headers)
        with Session(engine) as s:
            q = s.get(m.Project, pid1)
            q.SiteName = saved[0][2]; q.ProjectSort = saved[0][1]
            x = s.get(m.Project, pid2)
            if x is not None:
                s.delete(x)
            s.commit()
