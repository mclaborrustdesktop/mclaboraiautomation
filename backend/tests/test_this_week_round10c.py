"""This Week round 10 (part 3): the Employee Menu (Cell # Search), the Customer Menu and the shared PassCode check."""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app import models as m
from app.seed import access_week_year


def test_employee_menu_rows_match_access_query(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    we = scr["week_ending"]
    r = client.get(f"/api/tracking/employee-menu?week={we}", headers=admin_headers)
    assert r.status_code == 200
    rows = r.json()["rows"]
    with Session(engine) as s:
        ts = s.query(m.Tracking).filter(m.Tracking.WeekEndingDate == date.fromisoformat(we)).all()
        assert {(x["CustomerID"], x["EmployeeID"]) for x in rows} == {(t.CustomerID, t.EmployeeID) for t in ts}
        e = s.get(m.Employee, rows[0]["EmployeeID"])
        assert rows[0]["FullName"] == f"{e.EmFirstName} {e.EmLastName}"
    # Form_Load: OrderBy EmFirstName, EmLastName, CustBusName
    keys = [((x["EmFirstName"] or "").lower(), (x["EmLastName"] or "").lower(), (x["CustBusName"] or "").lower()) for x in rows]
    assert keys == sorted(keys)
    # the office saved views of frmEmployeeMenuSearchHolding are seeded (View 01..05)
    v = client.get("/api/tracking/views/frmEmployeeMenuSearchHolding", headers=admin_headers)
    assert v.status_code == 200
    names = [x["view"] if isinstance(x, dict) else x for x in (v.json() if isinstance(v.json(), list) else v.json().get("views", []))]
    assert {"View 01", "View 02", "View 03", "View 04", "View 05"} <= set(names)


def test_customer_menu_cells_and_reset_colors(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    we = scr["week_ending"]
    aw, ay = access_week_year(date.fromisoformat(we))
    with Session(engine) as s:
        w = s.query(m.CustomerWeek).filter_by(AssignWeek=aw, AssignYear=ay).first()
        w.CustColorFlag = "Green"
        t = s.query(m.Tracking).filter_by(CustomerID=w.CustomerID, AssignWeek=aw, AssignYear=ay).first()
        t.Placeholder, t.Grade = True, "A"
        s.commit()
        cid = w.CustomerID
    d = client.get(f"/api/tracking/customer-menu?week={we}", headers=admin_headers).json()
    names = [c["CustBusName"] or "" for c in d["customers"]]
    assert names == sorted(names, key=str.lower)                                   # ORDER BY CustBusName
    me = next(c for c in d["customers"] if c["CustomerID"] == cid)
    assert me["CustColorFlag"] == "Green" and me["Placeholders"].endswith("A")      # CountOfGrade & Grade
    assert "A" in d["all_placeholders"]
    with Session(engine) as s:
        ts = s.query(m.Tracking).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).all()
        inv = sum(float(x.InvoiceAmount or 0) for x in ts)
        prof = sum(float(x.WccTrackingProfit or 0) for x in ts)
    assert (me["CompanyProfitMargin"] is None) if inv == 0 else abs(me["CompanyProfitMargin"] - prof / inv) < 1e-9
    r = client.post("/api/tracking/customer-menu/reset-colors", headers=admin_headers, json={"week": we, "pass_code": "nope"})
    assert r.status_code == 403 and r.json()["detail"] == "The pass code entered was not correct."
    r = client.post("/api/tracking/customer-menu/reset-colors", headers=admin_headers, json={"week": we, "pass_code": "demo"})
    assert r.status_code == 200 and r.json()["cleared"] >= 1
    d = client.get(f"/api/tracking/customer-menu?week={we}", headers=admin_headers).json()
    assert all(c["CustColorFlag"] is None for c in d["customers"])
    with Session(engine) as s:
        t = s.query(m.Tracking).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).first()
        t.Placeholder = False
        s.commit()


def test_pass_code_check(client, admin_headers):
    r = client.post("/api/tracking/pass-code", headers=admin_headers, json={"code": "x"})
    assert r.status_code == 403 and r.json()["detail"] == "The pass code entered was not correct."
    assert client.post("/api/tracking/pass-code", headers=admin_headers, json={"code": "demo"}).status_code == 200


def test_salesman_send_as_text(client, admin_headers, engine, monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append((rec, sub, body)))
    with Session(engine) as s:
        sm = s.query(m.PullDownSalesman).first()
        sm.PullDownSalesmanTextMsgAddress = "5551234567@txt.example.invalid"
        c = s.query(m.Customer).first()
        s.commit()
        sid, f, last, cname, cid = sm.PullDownSalesmanID, sm.PullDownSalesmanFName, sm.PullDownSalesmanLName, c.CustBusName, c.CustomerID
    r = client.post("/api/tracking/salesman-send-text", headers=admin_headers, json={"salesman_ids": [sid], "text": None})
    assert r.json() == {"ok": False, "title": "Send as Text Failed", "message": "Please enter a text message to send."}
    r = client.post("/api/tracking/salesman-send-text", headers=admin_headers, json={"salesman_ids": [], "text": "hi"})
    assert r.json()["title"] == "Text Directions Failed"
    r = client.post("/api/tracking/salesman-send-text", headers=admin_headers, json={"salesman_ids": [sid], "text": "hi", "customer_id": cid})
    assert r.json() == {"ok": True, "title": "Send as Text", "message": "Texts were sent."}
    assert sent == [(["5551234567@txt.example.invalid"], f"{f[:1]} {last}: {cname[:7]}", "hi")]


def test_text_verify_on_job(client, admin_headers, engine, monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append((rec, sub, body)))
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"]
    r = client.post("/api/tracking/text-verify-on-job", headers=admin_headers, json={"customer_id": cid, "tracking_ids": []})
    assert r.json()["message"] == "Please select an Assigned Customer and Assigned Job before trying to text the Verify on Job message."
    tid, pid = rows[0]["tracking_id"], rows[0]["project_id"]
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        t.employee.TextMsgAddress = "5550001111@txt.example.invalid"
        p, c = t.project, s.get(m.Customer, cid)
        want = f"Are u on site with {c.CustBusName}, Job: {p.SiteName}, {p.SiteStreet or ''}, {p.SiteCity or ''}, {p.SiteState or ''}?"
        s.commit()
    r = client.post("/api/tracking/text-verify-on-job", headers=admin_headers, json={"customer_id": cid, "project_id": pid, "tracking_ids": [tid]})
    assert r.json() == {"ok": True, "title": "Text Verify on Job", "message": "1 Text(s) were sent."}
    assert sent == [(["5550001111@txt.example.invalid"], "", want)]


def test_text_directions_salesmen(client, admin_headers, engine, monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append((rec, sub, body)))
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"]
    pid = rows[0]["project_id"]
    ids = [r["tracking_id"] for r in rows if r["project_id"] == pid]
    with Session(engine) as s:
        sm = s.query(m.PullDownSalesman).first()
        sm.PullDownSalesmanTextMsgAddress = "5559990000@txt.example.invalid"
        s.commit()
        sid = sm.PullDownSalesmanID
        p = s.get(m.Project, pid)
        c = s.get(m.Customer, p.CustomerID)
        f = s.get(m.CustomerForeman, p.SiteForemanID) if p.SiteForemanID else None
        want = (f"Co Name: {c.CustBusName}. Job Info: {p.SiteName}, {p.SiteStreet or ''}, {p.SiteCity or ''}, {p.SiteState or ''}"
                f"{'' if p.SiteZip is None else ' ' + p.SiteZip}. Foreman Info: {(f.CustomerForeman if f else '') or ''} "
                f"{(f.CustomerForemanPhone if f else '') or ''}. Start Time: {p.ProjStartTime or ''}")
        subj = f"{sm.PullDownSalesmanFName[:1]} {sm.PullDownSalesmanLName}: {p.SiteName[:7]}"
    r = client.post("/api/tracking/text-directions-salesmen", headers=admin_headers, json={"customer_id": cid, "salesman_ids": [sid]})
    assert r.json()["message"] == "Please select an Assigned Customer and Assigned Job before trying to text the Directions report."
    r = client.post("/api/tracking/text-directions-salesmen", headers=admin_headers,
                    json={"customer_id": cid, "project_id": pid, "salesman_ids": [sid], "tracking_ids": []})
    assert r.json()["message"] == "There are no employees assigned to this Job."
    r = client.post("/api/tracking/text-directions-salesmen", headers=admin_headers,
                    json={"customer_id": cid, "project_id": pid, "salesman_ids": [sid], "tracking_ids": ids})
    assert r.json() == {"ok": True, "title": "Text Directions", "message": "Texts were sent."}
    assert sent == [(["5559990000@txt.example.invalid"], subj, want)]


def test_job_directions_report(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"]
    r0 = rows[0]
    with Session(engine) as s:
        e = s.get(m.Employee, r0["employee_id"])
        p = s.get(m.Project, r0["project_id"])
        full, site = f"{e.EmFirstName} {e.EmLastName}", p.SiteName
    r = client.get(f"/api/tracking/directions?project_id={r0['project_id']}&week={scr['week_ending']}&employee_ids={r0['employee_id']}",
                   headers=admin_headers)
    assert r.status_code == 200 and full in r.text and site in r.text and "Emp Name:" in r.text
    two = [x["employee_id"] for x in rows if x["project_id"] == r0["project_id"]][:2]
    r = client.get(f"/api/tracking/directions?project_id={r0['project_id']}&week={scr['week_ending']}&employee_ids={','.join(map(str, two))}",
                   headers=admin_headers)
    assert r.text.count("Emp Name:") == len(set(two))      # one report per employee
    r = client.get(f"/api/tracking/directions?project_id={r0['project_id']}&week=2001-01-05&employee_ids={r0['employee_id']}", headers=admin_headers)
    assert r.status_code == 404
