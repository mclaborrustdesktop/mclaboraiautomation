"""Round 20: Email Invoice attaches the timesheet files (cmdEmailInvoice_Click's strFiles loop) from the website's document
store, with Access's 'Missing File - Continue?' prompt for a file that is not there. Test files only."""
from datetime import date

from sqlalchemy.orm import Session

from app import models as m
from app.seed import access_week_year

E = "/api/tracking/email-invoice"


def test_email_invoice_attaches_the_timesheets(client, admin_headers, engine, monkeypatch):
    from app import mailer, webstore
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    week = scr["week_ending"]
    aw, ay = access_week_year(date.fromisoformat(week))
    with Session(engine) as s:
        # a customer of this week with at least two assignments on real employees / jobs
        by = {}
        for t in s.query(m.Tracking).filter_by(AssignWeek=aw, AssignYear=ay).filter(m.Tracking.EmployeeID.isnot(None), m.Tracking.ProjectID.isnot(None)):
            by.setdefault(t.CustomerID, []).append(t)
        cid, ts = next((c, v) for c, v in by.items() if len(v) >= 2 and s.query(m.CustomerWeek).filter_by(CustomerID=c, AssignWeek=aw, AssignYear=ay).first())
        ts = sorted(ts, key=lambda t: ((t.project.SiteName or "").lower(), (t.employee.EmFirstName or "").lower(), (t.employee.EmLastName or "").lower()))[:2]
        have, missing = ts[0], ts[1]
        keep = [(t.TrackingID, t.HLinkTimesheet) for t in s.query(m.Tracking).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay)]
        for t in s.query(m.Tracking).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay):
            t.HLinkTimesheet = None
        have.HLinkTimesheet, missing.HLinkTimesheet = "Round20 Timesheet A.pdf", "Round20 Timesheet B.pdf"
        cust = s.get(m.Customer, cid)
        flag, name = cust.SendTimesheetsWithInvoice, cust.CustBusName
        cust.SendTimesheetsWithInvoice = True
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).first()
        cw_keep = (cw.ReadyToInvoice, cw.InvoiceSent, cw.InvoiceSentUserName, cw.InvoiceSentTimestamp, cw.InvoiceSentTake)
        cw.ReadyToInvoice, cw.InvoiceSentUserName = True, None
        s.commit()
        have_id, miss_id = have.TrackingID, missing.TrackingID
        who = (missing.employee.EmFirstName, missing.employee.EmLastName, missing.project.SiteName)
    old = webstore.get_document("tracking", have_id, "timesheet")
    webstore.save_document("tracking", have_id, "timesheet", "Round20 Timesheet A.pdf", "application/pdf", b"%PDF-1.4 round 20 test timesheet A")
    body = {"week": week, "customer_id": cid, "contacts": ["ap@example.invalid", "boss@example.invalid"], "due_date": week, "due_time": "3:00 PM", "comments_ok": True}
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda to, subject, text, attachment=None, **kw: sent.append((to, subject, attachment, kw)))
    try:
        # the file that is not in the store: Access's prompt, word for word, once per missing file
        r = client.post(E, headers=admin_headers, json=body).json()
        assert r["title"] == "Missing File - Continue?" and r["files"] == [
            f"{name} requires that the timesheet files be attached to the invoice.  The timesheet file for {who[0]} {who[1]} on job {who[2]} "
            "could not be found:\r\n\r\nRound20 Timesheet B.pdf\r\n\r\nContinue anyway?"]
        assert "drafts" not in r and sent == []                              # No = Exit: nothing is created
        # Yes: the missing file is left out, the one that exists is attached after the invoice PDF - one message per contact, for review
        r = client.post(E, headers=admin_headers, json={**body, "confirm_files": True}).json()
        d = r["drafts"]
        assert len(d) == 2 and [x["to"] for x in d] == body["contacts"] and sent == []
        for x in d:
            assert len(x["attachments"]) == 2 and x["attachments"][0] == x["attachment"] and x["attachments"][0].lower().endswith(".pdf")
            assert x["attachments"][1] == "Round20 Timesheet A.pdf"
        a0 = client.get(f"/api/tracking/email-drafts/{d[0]['id']}/attachment", headers=admin_headers)
        a1 = client.get(f"/api/tracking/email-drafts/{d[0]['id']}/attachment?index=1", headers=admin_headers)
        assert a0.status_code == 200 and a0.content[:4] == b"%PDF" and a1.content == b"%PDF-1.4 round 20 test timesheet A"
        assert client.get(f"/api/tracking/email-drafts/{d[0]['id']}/attachment?index=2", headers=admin_headers).status_code == 404
        # closing a message sends nothing
        assert client.delete(f"/api/tracking/email-drafts/{d[0]['id']}", headers=admin_headers).status_code == 200 and sent == []
        assert client.get(f"/api/tracking/email-drafts/{d[0]['id']}/attachment", headers=admin_headers).status_code == 404
        # Send on the other one: the edited To / Cc / Subject, the invoice PDF and the timesheet
        s2 = client.post(f"/api/tracking/email-drafts/{d[1]['id']}/send", headers=admin_headers,
                         json={"to": "boss@example.invalid; second@example.invalid", "cc": "cc@example.invalid", "subject": "Edited subject", "html": d[1]["html"]})
        assert s2.status_code == 200 and len(sent) == 1
        to, subject, attachment, kw = sent[0]
        assert to == ["boss@example.invalid", "second@example.invalid"] and subject == "Edited subject" and kw["cc"] == ["cc@example.invalid"]
        assert attachment[0].lower().endswith(".pdf") and [(a[0], a[1], a[2], a[3]) for a in kw["attachments"]] == [
            ("Round20 Timesheet A.pdf", b"%PDF-1.4 round 20 test timesheet A", "application", "pdf")]
        # both files there -> no prompt at all; a customer that does not want timesheets -> the invoice alone
        webstore.save_document("tracking", miss_id, "timesheet", "Round20 Timesheet B.pdf", "application/pdf", b"%PDF-1.4 B")
        with Session(engine) as s:
            cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).first()
            cw.ReadyToInvoice = True
            s.commit()
        r = client.post(E, headers=admin_headers, json={**body, "contacts": ["ap@example.invalid"]}).json()
        assert "files" not in r and r["drafts"][0]["attachments"][1:] == ["Round20 Timesheet A.pdf", "Round20 Timesheet B.pdf"]   # ORDER BY SiteName, first, last
        client.delete(f"/api/tracking/email-drafts/{r['drafts'][0]['id']}", headers=admin_headers)
        with Session(engine) as s:
            s.get(m.Customer, cid).SendTimesheetsWithInvoice = False
            s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).first().ReadyToInvoice = True
            s.commit()
        r = client.post(E, headers=admin_headers, json={**body, "contacts": ["ap@example.invalid"]}).json()
        assert len(r["drafts"][0]["attachments"]) == 1
        client.delete(f"/api/tracking/email-drafts/{r['drafts'][0]['id']}", headers=admin_headers)
    finally:
        with Session(engine) as s:                                            # put the shared database and store back
            for tid, v in keep:
                s.get(m.Tracking, tid).HLinkTimesheet = v
            s.get(m.Customer, cid).SendTimesheetsWithInvoice = flag
            cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).first()
            cw.ReadyToInvoice, cw.InvoiceSent, cw.InvoiceSentUserName, cw.InvoiceSentTimestamp, cw.InvoiceSentTake = cw_keep
            s.commit()
        if old is not None:
            webstore.save_document("tracking", have_id, "timesheet", old["filename"], old["content_type"], old["data"])
