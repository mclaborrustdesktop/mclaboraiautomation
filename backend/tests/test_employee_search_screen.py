"""The Access Employee Search (frmEmployeeSearch3): the search-screen endpoint with the exact
SetFilter semantics - name/cell/email/text/license searches, trade incl. sub-trades, the
In-Tracking date ranges - over the mirrored employee data."""
from __future__ import annotations


def test_search_screen_core(client, admin_headers):
    d = client.get("/api/employees/search-screen?limit=10", headers=admin_headers).json()
    assert d["total"] > 50 and d["shown"] == 10
    row = d["rows"][0]
    assert {"employee_id", "first", "last", "city", "cell", "extra"} <= set(row)
    assert row["extra"]["FullName"] and "EmployeeStatus" in row["extra"]
    assert d["trades"] and d["statuses"]


def test_search_screen_name_filter_matches_fullname(client, admin_headers):
    d = client.get("/api/employees/search-screen?limit=5", headers=admin_headers).json()
    target = d["rows"][0]
    first = (target["first"] or "")[:4].lower()
    r = client.get(f"/api/employees/search-screen?name={first}&limit=200", headers=admin_headers).json()
    assert r["total"] >= 1
    assert all(first in x["extra"]["FullName"].lower() for x in r["rows"])


def test_search_screen_cell_digits_only(client, admin_headers):
    d = client.get("/api/employees/search-screen?limit=5", headers=admin_headers).json()
    cellv = next((x["cell"] for x in d["rows"] if x["cell"]), None)
    assert cellv
    digits = "".join(ch for ch in cellv if ch.isdigit())[3:9]
    r = client.get(f"/api/employees/search-screen?cell=({digits[:3]}) {digits[3:]}", headers=admin_headers).json()
    assert r["total"] >= 1   # punctuation ignored, like the Access ModifyPhoneNumber


def test_search_screen_text_and_email(client, admin_headers):
    r = client.get("/api/employees/search-screen?text=txt.example.net&limit=20", headers=admin_headers).json()
    assert r["total"] >= 1 and all("txt.example.net" in (x["extra"].get("TextMsgAddress") or "") for x in r["rows"])
    r2 = client.get("/api/employees/search-screen?email=example.com&limit=5", headers=admin_headers).json()
    assert r2["total"] >= 1


def test_search_screen_license_filter(client, admin_headers):
    # find a seeded license number through the rows, then search by its middle part
    d = client.get("/api/employees/search-screen?limit=300", headers=admin_headers).json()
    lic = next((x["extra"]["LicenseNumber"].split(", ")[0] for x in d["rows"] if x["extra"].get("LicenseNumber")), None)
    assert lic, "no seeded license numbers visible"
    r = client.get(f"/api/employees/search-screen?license={lic}", headers=admin_headers).json()
    assert r["total"] >= 1
    assert any(lic in (x["extra"].get("LicenseNumber") or "") for x in r["rows"])


def test_search_screen_trade_includes_subtrades(client, admin_headers):
    d = client.get("/api/employees/search-screen?limit=5", headers=admin_headers).json()
    tid = d["trades"][0]["id"]
    r = client.get(f"/api/employees/search-screen?trade_id={tid}&limit=500", headers=admin_headers).json()
    for x in r["rows"]:
        e = x["extra"]
        assert tid in (e.get("EmTradeID"), e.get("SubTrade1ID"), e.get("SubTrade2ID"))


def test_search_screen_in_tracking_ranges(client, admin_headers):
    inn = client.get("/api/employees/search-screen?in_tracking=in", headers=admin_headers).json()
    out = client.get("/api/employees/search-screen?in_tracking=not", headers=admin_headers).json()
    allr = client.get("/api/employees/search-screen", headers=admin_headers).json()
    assert inn["total"] + out["total"] == allr["total"]
    assert all(x["extra"].get("WeekEndingDate") for x in inn["rows"])
    week = client.get("/api/employees/search-screen?in_tracking=in&date_range=Present Week", headers=admin_headers).json()
    assert week["total"] <= inn["total"]


def test_search_screen_requires_signin(client):
    assert client.get("/api/employees/search-screen").status_code in (401, 403)


def test_web_call_log_roundtrip(client, admin_headers):
    emp = client.get("/api/employees?page=1&page_size=1", headers=admin_headers).json()["items"][0]
    eid = emp["EmployeeID"]
    r = client.post(f"/api/menu/call-log/{eid}", headers=admin_headers,
                    json={"outcome": "Voicemail", "note": "test ring"})
    assert r.status_code == 201
    hist = client.get(f"/api/menu/call-log/{eid}", headers=admin_headers).json()["items"]
    assert hist and hist[0]["outcome"] == "Voicemail" and hist[0]["note"] == "test ring"
    last = client.post("/api/menu/call-log/last", headers=admin_headers,
                       json={"employee_ids": [eid, 999999]}).json()["items"]
    assert str(eid) in last and last[str(eid)]["outcome"] == "Voicemail"
    assert client.post("/api/menu/call-log/999999", headers=admin_headers,
                       json={"outcome": "Spoke"}).status_code == 404


def test_search_screen_cities_filter(client, admin_headers):
    d = client.get("/api/employees/search-screen?limit=5", headers=admin_headers).json()
    city = d["rows"][0]["city"]
    r = client.get(f"/api/employees/search-screen?cities={city},Nowhereville", headers=admin_headers).json()
    assert r["total"] >= 1 and all((x["city"] or "").lower() == city.lower() for x in r["rows"])


def test_contact_person_searches(client, admin_headers):
    """The Access txtSearchForContact/Cell/Email/Text over tblEmployeeContacts (now approved)."""
    d = client.get("/api/employees/search-screen?limit=300", headers=admin_headers).json()
    with_contact = next((x for x in d["rows"] if x["extra"].get("EmployeeContactName")), None)
    assert with_contact, "no seeded employee contacts visible"
    cname = str(with_contact["extra"]["EmployeeContactName"]).split()[0]
    r = client.get(f"/api/employees/search-screen?contact={cname}", headers=admin_headers).json()
    assert r["total"] >= 1
    assert any(x["employee_id"] == with_contact["employee_id"] for x in r["rows"])
    ccell = with_contact["extra"].get("EmployeeContactCell")
    if ccell:
        digits = "".join(ch for ch in str(ccell) if ch.isdigit())[:6]
        r2 = client.get(f"/api/employees/search-screen?contact_cell={digits}", headers=admin_headers).json()
        assert r2["total"] >= 1


def test_call_number_filter_and_lookups(client, admin_headers):
    d = client.get("/api/employees/search-screen?limit=5", headers=admin_headers).json()
    assert any(c["name"] == "Available for Work" for c in d["call_numbers"])
    cid = next(c["id"] for c in d["call_numbers"] if c["name"] == "Available for Work")
    r = client.get(f"/api/employees/search-screen?call_number_id={cid}&limit=300", headers=admin_headers).json()
    assert all(x["extra"].get("CallNumber") == "Available for Work" for x in r["rows"])


def test_last_action_from_contact_history(client, admin_headers):
    d = client.get("/api/employees/search-screen?limit=300", headers=admin_headers).json()
    acted = [x for x in d["rows"] if x["extra"].get("LastActionDate")]
    assert acted, "no seeded contact history visible"
    assert acted[0]["extra"].get("LastActionNote") and acted[0]["extra"].get("ContactHistoryCount", 0) >= 1


def test_text_all_numbers_gateways(client, admin_headers, monkeypatch):
    from app import mailer
    from app.config import settings as _s

    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda recipients, subject, body, attachment=None: sent.append(recipients[0]))
    d = client.get("/api/employees/search-screen?limit=500", headers=admin_headers).json()
    multi = next((x for x in d["rows"] if x["extra"].get("TextMsgAddress2")), None)
    assert multi, "no seeded second gateway visible"
    r = client.post("/api/menu/send-employee-message", headers=admin_headers,
                    json={"employee_ids": [multi["employee_id"]], "message": "hello", "mode": "text", "all_numbers": True})
    assert r.status_code == 200, r.text
    out = r.json()
    if out["sent"]:
        assert len(sent) >= 2   # both gateways got the text (the Access Text All #)
    else:  # the employee may not allow texts - then it is skipped with the Access reason
        assert "allow" in out["skipped"][0]["reason"]


def test_merge_duplicates(client, admin_headers):
    """The AutoMergeDuplicates semantics: children repointed, empty fields filled, duplicate gone."""
    a = client.post("/api/employees", headers=admin_headers,
                    json={"EmFirstName": "Dup", "EmLastName": "Keeper"}).json()
    b = client.post("/api/employees", headers=admin_headers,
                    json={"EmFirstName": "Dup", "EmLastName": "Loser", "EmEmail": "dup.loser@example.com"}).json()
    nb = client.post(f"/api/employees/{b['EmployeeID']}/notes", headers=admin_headers,
                     json={"EmployeeNote": "note on the duplicate"})
    assert nb.status_code == 201
    r = client.post("/api/employees/merge", headers=admin_headers,
                    json={"keep_id": a["EmployeeID"], "merge_ids": [b["EmployeeID"]]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["merged"] == [b["EmployeeID"]] and out["repointed"] >= 1
    assert client.get(f"/api/employees/{b['EmployeeID']}", headers=admin_headers).status_code == 404
    kept = client.get(f"/api/employees/{a['EmployeeID']}", headers=admin_headers).json()
    assert kept["EmEmail"] == "dup.loser@example.com"   # empty keeper field filled from the duplicate
    notes = kept.get("notes") or []
    assert any("duplicate" in (n.get("EmployeeNote") or "") for n in notes)
    client.delete(f"/api/employees/{a['EmployeeID']}", headers=admin_headers)
