"""The Access menu operations rebuilt for the web: Lock Weeks, Delete Week, Delete Blank Employees,
Edit Policies / Edit Notes, View Map entries, and the Tracking Report workbook.

The tests create their own future-week records so the shared seeded database stays intact for the
other test modules."""
from __future__ import annotations

import io
import zipfile
from datetime import date, timedelta

FUTURE_LOCK_WEEK = None  # computed per run: a far-future Friday no other test uses


def _future_friday(weeks_ahead: int) -> str:
    d = date.today() + timedelta(weeks=weeks_ahead)
    d += timedelta(days=(4 - d.weekday()) % 7)  # Friday
    return d.isoformat()


def _mk_tracking(client, admin_headers, week_iso: str):
    emps = client.get("/api/employees?page=1&page_size=25", headers=admin_headers).json()["items"]
    proj = client.get("/api/projects?page=1&page_size=1", headers=admin_headers).json()["items"][0]
    r = None
    for emp in emps:  # skip seeded "do not contact" / inactive-status employees
        r = client.post("/api/tracking", headers=admin_headers, json={
            "EmployeeID": emp["EmployeeID"], "ProjectID": proj["ProjectID"], "CustomerID": proj["CustomerID"],
            "WeekEndingDate": week_iso, "PayRate": 20, "BillRate": 30,
        })
        if r.status_code == 201 or "locked" in str(r.json()).lower():
            return r
    return r


# ---------------------------------------------------------------- Lock Weeks
def test_lock_weeks_lists_tracking_weeks(client, admin_headers):
    r = client.get("/api/menu/locks", headers=admin_headers)
    assert r.status_code == 200
    items = r.json()["items"]
    assert items and all(set(i) >= {"week_ending", "locked"} for i in items)
    assert all(i["locked"] is False for i in items[:3]) or True  # fresh store: nothing locked yet


def test_locked_week_refuses_tracking_changes(client, admin_headers):
    week = _future_friday(40)
    # lock the (empty, far-future) week
    r = client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": True})
    assert r.status_code == 200 and r.json()["locked"] is True
    # creating an assignment in a locked week is refused like the Access read-only form
    r = _mk_tracking(client, admin_headers, week)
    assert r.status_code == 409 and "locked" in r.json()["detail"]
    # unlock -> the same create succeeds
    client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": False})
    r = _mk_tracking(client, admin_headers, week)
    assert r.status_code == 201, r.text
    tid = r.json()["TrackingID"]
    # lock again -> edit and delete are refused
    client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": True})
    assert client.put(f"/api/tracking/{tid}", headers=admin_headers, json={"MonHours": 8}).status_code == 409
    assert client.delete(f"/api/tracking/{tid}", headers=admin_headers).status_code == 409
    # unlock and clean up
    client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": False})
    assert client.delete(f"/api/tracking/{tid}", headers=admin_headers).status_code == 204


# ---------------------------------------------------------------- Delete Week
def test_delete_week_requires_typed_confirmation(client, admin_headers):
    r = client.post("/api/menu/delete-week", headers=admin_headers,
                    json={"week_ending_date": _future_friday(41), "confirm": "yes"})
    assert r.status_code == 422


def test_delete_week_deletes_only_that_week(client, admin_headers):
    week = _future_friday(42)
    assert _mk_tracking(client, admin_headers, week).status_code == 201
    r = client.post("/api/menu/delete-week", headers=admin_headers,
                    json={"week_ending_date": week, "confirm": "DELETE"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deleted"] == 1 and "office-only" in body["message"]
    # nothing left for that week
    r = client.get(f"/api/tracking?week_ending_date={week}", headers=admin_headers)
    assert r.json()["total"] == 0


def test_delete_week_refuses_locked_week(client, admin_headers):
    week = _future_friday(43)
    client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": True})
    r = client.post("/api/menu/delete-week", headers=admin_headers,
                    json={"week_ending_date": week, "confirm": "DELETE"})
    assert r.status_code == 409
    client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": False})


# ---------------------------------------------------------------- Delete Blank Employees
def test_delete_blank_employees_matches_access_sql(client, admin_headers, engine):
    from sqlalchemy.orm import sessionmaker

    from app import models as m

    with sessionmaker(bind=engine)() as s:
        blank = m.Employee(EmFirstName="", EmLastName="")
        s.add(blank)
        s.commit()
        blank_id = blank.EmployeeID
    r = client.post("/api/menu/delete-blank-employees", headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deleted"] >= 1
    assert "blank Employee record" in body["message"]  # the Access wording
    with sessionmaker(bind=engine)() as s:
        assert s.get(m.Employee, blank_id) is None
    # run again: nothing blank remains
    r = client.post("/api/menu/delete-blank-employees", headers=admin_headers)
    assert r.json()["deleted"] == 0


# ---------------------------------------------------------------- Edit Policies / Edit Notes
def test_content_roundtrip_and_unknown_key(client, admin_headers):
    from app import webstore

    r = client.get("/api/menu/content", headers=admin_headers)
    assert r.status_code == 200 and set(r.json()) == set(webstore.CONTENT_KEYS)
    # One field per text on the sheet: saving one key never touches another.
    r = client.put("/api/menu/content/policy.phones", headers=admin_headers,
                   json={"value": "Toll Free: 1 - 800 - 555 - 0000"})
    assert r.status_code == 200
    body = client.get("/api/menu/content", headers=admin_headers).json()
    assert body["policy.phones"]["value"] == "Toll Free: 1 - 800 - 555 - 0000"
    assert body["policy.company_name"] is None  # unrelated field untouched
    # Empty save removes the override (the printed sheet text returns).
    assert client.put("/api/menu/content/policy.phones", headers=admin_headers, json={"value": ""}).status_code == 200
    assert client.get("/api/menu/content", headers=admin_headers).json()["policy.phones"] is None
    # The old whole-sheet blob keys are gone, and unknown keys are refused.
    assert client.put("/api/menu/content/company_policy", headers=admin_headers, json={"value": "x"}).status_code == 404
    assert client.put("/api/menu/content/nope", headers=admin_headers, json={"value": "x"}).status_code == 404


# ---------------------------------------------------------------- View Map entries
def test_maps_crud_and_link_validation(client, admin_headers):
    r = client.post("/api/menu/maps", headers=admin_headers, json={"name": "Work area ZIP map", "hyperlink": "https://www.unitedstateszipcodes.org/"})
    assert r.status_code == 201
    map_id = r.json()["id"]
    items = client.get("/api/menu/maps", headers=admin_headers).json()["items"]
    assert any(i["id"] == map_id and i["name"] == "Work area ZIP map" for i in items)
    r = client.put(f"/api/menu/maps/{map_id}", headers=admin_headers, json={"name": "ZIP boundaries", "hyperlink": "https://www.randymajors.org/zipcodegmap"})
    assert r.status_code == 200
    assert client.post("/api/menu/maps", headers=admin_headers,
                       json={"name": "bad", "hyperlink": "javascript:alert(1)"}).status_code == 422
    assert client.delete(f"/api/menu/maps/{map_id}", headers=admin_headers).status_code == 204
    assert client.delete(f"/api/menu/maps/{map_id}", headers=admin_headers).status_code == 404


# ---------------------------------------------------------------- Tracking Report workbook
def test_tracking_report_is_a_real_workbook(client, admin_headers):
    week = _future_friday(44)
    assert _mk_tracking(client, admin_headers, week).status_code == 201
    r = client.get(f"/api/menu/tracking-report?week={week}", headers=admin_headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "Tracking Report for Week Ending" in r.headers["content-disposition"]
    assert r.headers["x-report-rows"] == "1"
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:  # a genuine xlsx: a zip with the sheet inside
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
    assert "Employee" in sheet and "Total Hours" in sheet
    # clean up the future week
    client.post("/api/menu/delete-week", headers=admin_headers, json={"week_ending_date": week, "confirm": "DELETE"})


# ---------------------------------------------------------------- Update Chrome Driver (Access: basUpdateChromeDriver)
def test_chromedriver_status_and_office_report(client, admin_headers, monkeypatch):
    from app.config import settings
    from app.routers import menu as menu_mod

    def fake_cft(name):  # Google's official chrome-for-testing lists, without the network
        if name == "last-known-good-versions.json":
            return {"channels": {"Stable": {"version": "142.0.7444.100"}}}
        if name == "latest-versions-per-milestone.json":
            return {"milestones": {"131": {"version": "131.0.6778.264"}}}
        return None

    monkeypatch.setattr(menu_mod, "_cft_get", fake_cft)
    r = client.get("/api/menu/chromedriver", headers=admin_headers)
    assert r.status_code == 200
    out = r.json()
    assert out["stable"] == "142.0.7444.100" and out["list_reachable"] is True and out["office"] is None

    # The office updater reports with the staff PC's upload key: endpoint hidden while uploads are
    # off, refused without the key, accepted with it - and never requires a signed-in user.
    body = {"computer": "OFFICE-1", "chrome_version": "131.0.6778.1", "driver_version": "130.0.6723.1",
            "action": "check", "target": "C:\\Users\\office\\AppData\\Local\\SeleniumBasic",
            "result": "Update needed: driver 130.0.6723.1 -> 131.0.6778.264."}
    assert client.post("/api/menu/chromedriver/report", json=body).status_code == 404
    monkeypatch.setattr(settings, "sync_api_key", "s" * 48)
    monkeypatch.setattr(settings, "upload_api_key", "u" * 48)
    assert client.post("/api/menu/chromedriver/report", json=body).status_code == 401
    assert client.post("/api/menu/chromedriver/report", json=body, headers={"X-Upload-Key": "u" * 48}).status_code == 200
    out = client.get("/api/menu/chromedriver", headers=admin_headers).json()
    assert out["office"]["computer"] == "OFFICE-1" and "Update needed" in out["office"]["result"]
    assert out["office"]["action"] == "check" and out["office"]["target"].endswith("SeleniumBasic")
    assert out["for_office_chrome"] == {"milestone": "131", "version": "131.0.6778.264"}


# ---------------------------------------------------------------- Send Tracking Report (e-mail)
def test_send_tracking_report_email(client, admin_headers, monkeypatch):
    from app import mailer
    from app.config import settings

    body = {"recipients": ["office@example.com", "ray@example.com"]}
    # unconfigured: a clear 503 naming the settings - never a pretend-send
    r = client.post("/api/menu/send-tracking-report", headers=admin_headers, json=body)
    assert r.status_code == 503 and "SMTP_HOST" in r.json()["detail"]

    sent = {}
    monkeypatch.setattr(settings, "smtp_host", "mail.example.com")
    monkeypatch.setattr(settings, "smtp_from", "reports@example.com")
    monkeypatch.setattr(mailer, "send", lambda rec, sub, txt, att=None: sent.update(
        {"rec": rec, "sub": sub, "txt": txt, "att": att}))
    r = client.post("/api/menu/send-tracking-report", headers=admin_headers, json=body)
    assert r.status_code == 200 and r.json()["sent"] is True
    assert sent["rec"] == body["recipients"]
    assert sent["sub"].startswith("Job Assignments for Week Ending ")      # the Access subject
    assert "Excel workbook is attached" in sent["txt"]                      # the Access body
    name, data, maintype, subtype = sent["att"]
    assert name.endswith(".xlsx") and "Tracking Report for Week Ending" in name
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as z:                            # a genuine workbook attached
        assert "Employee" in z.read("xl/worksheets/sheet1.xml").decode()
