"""Class B menu forms rebuilt over approved data: frmActiveCustomersSearch and frmWCCOnSiteSearch; expectations from plain SQL, independent of app/search_forms.py."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session


def _a_week_with_data(engine):
    with Session(engine) as s:
        wk = s.execute(text("SELECT cw.WeekEndingDate FROM tblCustomerWeeks cw GROUP BY cw.WeekEndingDate ORDER BY COUNT(*) DESC LIMIT 1")).scalar()
    return str(wk)[:10]


def test_active_customers_follow_the_access_refresh(client, admin_headers, engine):
    week = _a_week_with_data(engine)
    j = client.get(f"/api/tracking/active-customers?week={week}", headers=admin_headers).json()
    with Session(engine) as s:
        exp = s.execute(text("SELECT cw.CustomerID, c.CustBusName FROM tblCustomerWeeks cw JOIN tblCustomer c ON c.CustomerID = cw.CustomerID "
                             "WHERE substr(cw.WeekEndingDate, 1, 10) = :w GROUP BY cw.CustomerID, c.CustBusName"), {"w": week}).all()
        prev = {r[0]: str(r[1])[:10] for r in s.execute(text("SELECT CustomerID, MAX(substr(WeekEndingDate, 1, 10)) FROM tblCustomerWeeks WHERE substr(WeekEndingDate, 1, 10) < :w GROUP BY CustomerID"), {"w": week}).all()}
    assert j["rows"] and {r["CustomerID"] for r in j["rows"]} == {e[0] for e in exp}
    names = [r["CustBusName"].lower() for r in j["rows"]]
    assert names == sorted(names)                                              # the form's default sort: CustBusName
    w = date.fromisoformat(week)
    for r in j["rows"]:
        p = prev.get(r["CustomerID"])
        want = "New" if p is None else "Existing" if date.fromisoformat(p) == w - timedelta(days=7) else "Returning"
        assert r["TrackingStatus"] == want and (str(r["WeekEndingDatePrevious"])[:10] if r["WeekEndingDatePrevious"] else None) == p
    assert {r["TrackingStatus"] for r in j["rows"]} <= {"New", "Existing", "Returning"}
    snapped = client.get(f"/api/tracking/active-customers?week={(w - timedelta(days=3)).isoformat()}", headers=admin_headers).json()   # any day: snapped to its week-ending Friday
    assert snapped["week_ending"] == week or snapped["week_ending"] == (w).isoformat()


def test_wcc_on_site_counts_assignments_per_wcc(client, admin_headers, engine):
    week = _a_week_with_data(engine)
    j = client.get(f"/api/tracking/wcc-on-site?week={week}", headers=admin_headers).json()
    with Session(engine) as s:
        exp = {r[0]: r[1] for r in s.execute(text("SELECT WCCDesc, COUNT(TrackingID) FROM tblTracking WHERE substr(WeekEndingDate, 1, 10) = :w GROUP BY WCCDesc"), {"w": week}).all()}
    got = {r["WCCDesc"]: r["CountOfTrackingID"] for r in j["rows"]}
    assert got == exp and j["rows"]
    descs = [r["WCCDesc"] for r in j["rows"] if r["WCCDesc"] is not None]
    assert descs == sorted(descs, key=str.lower)                               # the form's default sort: WCCDesc
    assert client.get("/api/tracking/wcc-on-site", headers=admin_headers).status_code == 200
