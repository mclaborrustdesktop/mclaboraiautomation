"""Round 67: This Week parity with the Access sheet on ALL office data (the full comparison of 64,406 customer-weeks).
Each test asserts the Access behaviour (qryTrackingEdit_Append, FillTrackingEditHolding, the subform record source)."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models as m
from app import syncspec
from app.routers.tracking import access_text_key
from app.seed import access_week_year


def _friday(weeks_ahead: int) -> date:
    d = date.today() + timedelta(weeks=weeks_ahead)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _stage(client, headers, week: date, n: int):
    emps = client.get("/api/employees?page=1&page_size=80", headers=headers).json()["items"]
    proj = client.get("/api/projects?page=1&page_size=1", headers=headers).json()["items"][0]
    made = []
    for emp in emps:
        r = client.post("/api/tracking", headers=headers, json={"EmployeeID": emp["EmployeeID"], "ProjectID": proj["ProjectID"],
                                                               "CustomerID": proj["CustomerID"], "WeekEndingDate": week.isoformat(),
                                                               "PayRate": 20, "BillRate": 40})
        if r.status_code == 201:
            made.append(r.json()["TrackingID"])
        if len(made) == n:
            break
    assert len(made) == n, "could not stage assignments"
    return made, proj


def _sheet(client, headers, week, cust):
    return client.get(f"/api/tracking/edit-screen?week={week}&customer_id={cust}", headers=headers).json()


def _cleanup(client, headers, ids):
    for t in ids:
        client.delete(f"/api/tracking/{t}", headers=headers)


def test_the_eleven_saved_columns_are_approved_and_city_and_cell_are_not():
    cols = set(syncspec.approved_tables()["tblTracking"])
    assert {"EmFirstName", "EmLastName", "EmMiddle", "SiteName", "SiteState", "RateJob", "ShiftDifferential", "OCIPJob",
            "PayrollCoOnSiteInitials", "GradePrefix", "GradeSuffix"} <= cols
    assert "EmCity" in cols and "EmMobilePhone" in cols      # approved later, in round 72 (2026-12-28)


def test_access_text_order():
    """ACE 'General' order: case and accents alike, hyphen / apostrophe ignored first, punctuation before digits before letters."""
    names = ["beta", "Alpha", "GAMMA", "O'Brien", "Obama", "AC Hotel Parking", "AC Hotel ….", "AC Hotel", "Rémy", "Remy", "9 Lives", "Ann-Marie", "Anna"]
    got = sorted(names, key=access_text_key)
    assert got.index("Alpha") < got.index("beta") < got.index("GAMMA")
    assert got.index("AC Hotel") < got.index("AC Hotel ….") < got.index("AC Hotel Parking")      # punctuation before letters
    assert got.index("9 Lives") < got.index("AC Hotel")                                              # digits before letters
    assert got.index("Obama") < got.index("O'Brien")                                                 # apostrophe ignored: obama < obrien
    assert got.index("Anna") < got.index("Ann-Marie")                                                # hyphen ignored: anna < annmarie
    assert abs(got.index("Rémy") - got.index("Remy")) == 1                                       # accents compared alike


def test_saved_names_job_state_and_initials_are_shown_and_sorted_like_access(client, admin_headers, engine):
    week = _friday(71)
    made, proj = _stage(client, admin_headers, week, 3)
    try:
        with Session(engine) as s:
            for tid, first in zip(made, ("beta", "Alpha", None)):
                t = s.get(m.Tracking, tid)
                if first is not None:
                    t.EmFirstName, t.EmLastName, t.EmMiddle = first, "Saved", None
                    t.SiteName, t.SiteState, t.PayrollCoOnSiteInitials = "Saved Job R67", "ZZ", "SV"
            s.commit()
            third = s.get(m.Tracking, made[2])
            cur = (third.employee.EmFirstName, third.employee.EmLastName, third.project.SiteName)
        rows = {r["tracking_id"]: r for r in _sheet(client, admin_headers, week, proj["CustomerID"])["rows"]}
        a, b, c = rows[made[1]], rows[made[0]], rows[made[2]]
        assert (a["first"], a["last"], a["middle"], a["job"], a["wcc_state"], a["payroll_initials"]) == ("Alpha", "Saved", None, "Saved Job R67", "ZZ", "SV")
        assert (b["first"], b["job"]) == ("beta", "Saved Job R67")
        assert (c["first"], c["last"], c["job"]) == cur                       # nothing saved yet (not synchronized): the current record
        order = [r["tracking_id"] for r in _sheet(client, admin_headers, week, proj["CustomerID"])["rows"] if r["tracking_id"] in made[:2]]
        assert order == [made[1], made[0]]                                     # "Alpha" before "beta": case-insensitive, by the saved name
        with Session(engine) as s:                                             # same first name: LAST name before middle name (Access ORDER BY)
            for tid, last, mid in ((made[0], "Bravo", "A"), (made[1], "Alpha", "Z")):
                t = s.get(m.Tracking, tid); t.EmFirstName, t.EmLastName, t.EmMiddle = "Same", last, mid
            s.commit()
        order = [r["tracking_id"] for r in _sheet(client, admin_headers, week, proj["CustomerID"])["rows"] if r["tracking_id"] in made[:2]]
        assert order == [made[1], made[0]]
    finally:
        _cleanup(client, admin_headers, made)


def test_the_week_is_selected_by_the_stored_week_number(client, admin_headers, engine):
    week, nxt = _friday(72), _friday(73)
    made, proj = _stage(client, admin_headers, week, 1)
    try:
        aw, ay = access_week_year(nxt)
        with Session(engine) as s:
            t = s.get(m.Tracking, made[0]); t.AssignWeek, t.AssignYear = aw, ay       # an office row whose week number belongs to the next date
            s.commit()
        assert made[0] not in {r["tracking_id"] for r in _sheet(client, admin_headers, week, proj["CustomerID"])["rows"]}
        assert made[0] in {r["tracking_id"] for r in _sheet(client, admin_headers, nxt, proj["CustomerID"])["rows"]}
    finally:
        _cleanup(client, admin_headers, made)


def test_blank_total_hours_y_markers_names_and_hidden_columns(client, admin_headers, engine):
    week = _friday(74)
    made, proj = _stage(client, admin_headers, week, 2)
    try:
        with Session(engine) as s:
            t, other = s.get(m.Tracking, made[0]), s.get(m.Tracking, made[1])
            ref = other.employee
            saved_mid = ref.EmMiddle
            ref.EmMiddle = "Q"
            t.TotalHours = None
            t.FaceMeeting, t.PayrollInfoSent, t.OCIPJob, t.RateJob, t.ShiftDifferential = True, True, True, None, False
            t.ReferrerEmployeeID = t.AccumulatedReferralEmployeeID = ref.EmployeeID
            s.commit()
            first, last, color = ref.EmFirstName, ref.EmLastName, t.PayrollCoOnSiteColorID
        try:
            r = next(x for x in _sheet(client, admin_headers, week, proj["CustomerID"])["rows"] if x["tracking_id"] == made[0])
            assert r["total_hours"] is None                                                 # an empty Total Hours stays blank
            ex = r["extra"]
            assert (ex.get("FaceMeetingText"), ex.get("PayrollInfoSentText"), ex.get("OCIPJobText")) == ("Y", "Y", "Y")
            assert "RateJobText" not in ex and "ShiftDifferentialText" not in ex          # IIf([X]=True,"Y",Null)
            assert ex["ReferrerEmployee"] == f"{first} {last}"                              # First & " " & Last (no middle name)
            assert ex["AccumulatedReferralEmployeeName"] == f"{first} Q {last}"            # Trim(First & " " & Middle) & " " & Last
            assert ex.get("Grade") == r["grade"] and ex["ProjectID"] == proj["ProjectID"] and ex["EmployeeNotesCount"] >= 0
            assert ex.get("PayrollCoOnSiteColorID") == color
        finally:
            with Session(engine) as s:
                s.get(m.Employee, ref.EmployeeID).EmMiddle = saved_mid
                s.commit()
    finally:
        _cleanup(client, admin_headers, made)


def test_rate_job_and_shift_differential_markers_are_withheld_like_the_billing_fields():
    from app import financial_policy
    assert financial_policy.is_financial_key("RateJobText") and financial_policy.is_financial_key("ShiftDifferentialText")
    assert not financial_policy.is_financial_key("OCIPJobText") and not financial_policy.is_financial_key("FaceMeetingText")
