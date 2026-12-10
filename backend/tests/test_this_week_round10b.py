"""This Week round 10 (part 2): Ready to Invoice subform, Future Calls (view / e-mail), the Open Contract / W-9 / WC / GL
buttons - each against the Access VBA rules."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models as m
from app.seed import access_week_year


def _week_customer(client, h):
    scr = client.get("/api/tracking/edit-screen", headers=h).json()
    we = scr["week_ending"]
    cid = scr["customers"][0]["CustomerID"]
    return we, cid, client.get(f"/api/tracking/edit-screen?week={we}&customer_id={cid}", headers=h).json()


def test_ready_to_invoice_missing_bill_rate_and_stamps(client, admin_headers, engine):
    we, cid, scr = _week_customer(client, admin_headers)
    aw, ay = access_week_year(date.fromisoformat(we))
    tid = scr["rows"][0]["tracking_id"]
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        old_rate = t.BillRate
        t.BillRate = None
        s.commit()
    r = client.post("/api/tracking/customer-week/ready", headers=admin_headers, json={"week": we, "customer_id": cid, "ready": True})
    body = r.json()
    assert r.status_code == 200 and body["ok"] is False and body["title"] == "Missing Bill Rate"
    assert body["message"].startswith("There are ") and body["message"].endswith(
        "assignments that do not have a Bill Rate.  Please provide those with a Bill Rate before setting Ready to Invoice.")
    # unchecking has no check, and it stamps the user and time too (it does not clear them)
    r = client.post("/api/tracking/customer-week/ready", headers=admin_headers, json={"week": we, "customer_id": cid, "ready": False})
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["ready_user"]
    with Session(engine) as s:
        s.get(m.Tracking, tid).BillRate = old_rate
        for t in s.query(m.Tracking).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).all():
            if t.BillRate is None:
                t.BillRate = 50
        s.commit()
    r = client.post("/api/tracking/customer-week/ready", headers=admin_headers, json={"week": we, "customer_id": cid, "ready": True})
    assert r.status_code == 200 and r.json()["ok"] is True
    scr2 = client.get(f"/api/tracking/edit-screen?week={we}&customer_id={cid}", headers=admin_headers).json()
    cw = scr2["customer_week"]
    assert cw["ready_to_invoice"] is True and cw["ready_user"] and cw["ready_ts"]
    assert "sent_user" in cw and "sent_ts" in cw


def test_future_calls_view_and_email(client, admin_headers, engine, monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append(
        {"to": rec, "subject": sub, "html": html}))
    with Session(engine) as s:
        sm = s.query(m.PullDownSalesman).filter(m.PullDownSalesman.PullDownSalesmanEmail.is_not(None)).first()
        c = s.query(m.Customer).first()
        c.SalesmanID = c.ContractSalesmanID = sm.PullDownSalesmanID
        c.FutureCall = date.today() - timedelta(days=1)
        s.commit()
        sid, first, last, name = sm.PullDownSalesmanID, sm.PullDownSalesmanFName, sm.PullDownSalesmanLName, c.CustBusName
    r = client.get(f"/api/tracking/future-calls?salesman_ids={sid}", headers=admin_headers)
    assert r.status_code == 200 and name in r.text and "Future Call Report" in r.text
    r = client.post("/api/tracking/email-future-calls", headers=admin_headers, json={"salesman_ids": []})
    assert r.status_code == 422 and r.json()["detail"] == "Please select some salesmen using the Select column.  Each salesman must have an email address."
    r = client.post("/api/tracking/email-future-calls", headers=admin_headers, json={"salesman_ids": [sid]})
    assert r.status_code == 200 and r.json()["message"] == "1 emails were sent." and r.json()["title"] == "Email Future Calls"
    assert sent[0]["subject"] == f"{first[:1]} {last}: Future Calls" and name in sent[0]["html"]


def test_future_calls_no_data(client, admin_headers, engine):
    with Session(engine) as s:
        ids = {c.SalesmanID for c in s.query(m.Customer).all()}
        free = max([x for x in ids if x] + [0]) + 9999
    r = client.get(f"/api/tracking/future-calls?salesman_ids={free}", headers=admin_headers)
    assert r.status_code == 404 and r.json()["detail"] == "There is no data for the report."


def test_open_header_documents_messages_and_suffix(client, admin_headers, engine):
    r = client.get("/api/tracking/customer-document/w9", headers=admin_headers)
    assert r.status_code == 422 and r.json()["detail"] == "Please select an Assigned Customer before trying to open a W-9f file."
    r = client.get("/api/tracking/customer-document/contract", headers=admin_headers)
    assert r.json()["detail"] == "Please select an Assigned Customer before trying to open a contract file."
    with Session(engine) as s:
        c = s.query(m.Customer).filter(m.Customer.CustContractWith_PayrollCoID.in_([0, 2, 6])).first()
        cid_026 = c.CustomerID if c else None
        other = s.query(m.Customer).filter(m.Customer.CustContractWith_PayrollCoID.not_in([0, 2, 6]),
                                           m.Customer.FlagshipCustomerID.is_(None)).first()
        other.HLinkGLxDate = None
        pc = s.get(m.PullDownContractWithPayrollCo, other.CustContractWith_PayrollCoID)
        ini = pc.PullDownContractWith_PayrollCoInitials or ""
        sx = "" if ini in ("", "GS") else ini.replace("&", "_")
        setattr(other, f"HLinkGLxDate{sx}", None)
        setattr(other, f"HLinkW9{sx}", f"W9#https://x.invalid/{sx}.pdf#")
        s.commit()
        oid = other.CustomerID
    if cid_026:   # Contract With 0 / 2 / 6: the header boxes stay Null -> the missing-file message
        r = client.get(f"/api/tracking/customer-document/w9?customer_id={cid_026}", headers=admin_headers)
        assert r.status_code == 404 and r.json()["detail"] == "The file is missing or the Hyperlinks button needs to be clicked."
    r = client.get(f"/api/tracking/customer-document/gl?customer_id={oid}", headers=admin_headers)
    assert r.status_code == 404 and r.json()["detail"] == "The file is missing or the Hyperlinks button needs to be clicked."
    from app import webstore
    webstore.save_document("customer", oid, "w9" + (f"-{sx}" if sx else ""), "w9.pdf", "application/pdf", b"%PDF-1.4 test")
    r = client.get(f"/api/tracking/customer-document/w9?customer_id={oid}", headers=admin_headers)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
