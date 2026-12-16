"""This Week round 13: Help Topics, Referral Agency Invoices, kickbacks, Email Invoice, Employee Quick Search, Office Staff
Notes, Email Templates, WCC Rates - each against the original VBA."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app import models as m


def _me(client, h):
    return client.get("/api/auth/me", headers=h).json()


def test_help_topics(client, admin_headers, engine):
    H = "/api/tracking/help-topics"
    assert client.get(H, headers=admin_headers).json() == []                     # no invented topics in the demo
    body = {"HelpTopicObjectName": "Tracking", "HelpTopicTitle": "Colours", "HelpTopicText": "<div>Red = <b>late</b></div>",
            "HelpTopicStepByStepPath": None, "HelpTopicAdmin": False}
    assert client.post(H, headers=admin_headers, json={**body, "HelpTopicObjectName": None}).json()["message"] == "Please enter a value for Screen."
    assert client.post(H, headers=admin_headers, json={**body, "HelpTopicTitle": None}).json()["message"] == "Please enter a value for Topic Title."
    assert client.post(H, headers=admin_headers, json={**body, "HelpTopicText": None}).json()["message"] == "Please enter a value for Topic Text."
    a = client.post(H, headers=admin_headers, json=body).json()
    assert a["ok"] and a["saved"] == "Insert" and a["topic"]["HelpTopicSort"] == 1
    r = client.post(H, headers=admin_headers, json=body).json()
    assert (r["title"], r["message"]) == ("Repeated Topic - Cannot Save", "The same combination of Scren and Topic Title has already been used.")
    b = client.post(H, headers=admin_headers, json={**body, "HelpTopicTitle": "Hours"}).json()["topic"]
    c = client.post(H, headers=admin_headers, json={**body, "HelpTopicTitle": "Admin only", "HelpTopicAdmin": True}).json()["topic"]
    assert [b["HelpTopicSort"], c["HelpTopicSort"]] == [2, 3]                    # DCount(all) + 1
    # admin topics only with a frmHelpTopics feature (HelpTopicAdmin Like IIf(FeaturePermission(...), "*", False))
    titles = [t["HelpTopicTitle"] for t in client.get(H, headers=admin_headers).json()]
    with Session(engine) as s:
        has = s.query(m.Feature).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID).filter(
            m.OfficeStaffPermission.OfficeStaffID == _me(client, admin_headers)["OfficeStaffID"], m.Feature.ObjectName == "frmHelpTopics").count() > 0
    assert ("Admin only" in titles) == has
    # update keeps the sort; the duplicate check excludes the topic itself
    u = client.put(f"{H}/{a['topic']['HelpTopicID']}", headers=admin_headers, json={**body, "HelpTopicText": "<div>changed</div>"}).json()
    assert u["saved"] == "Update" and u["topic"]["HelpTopicSort"] == 1
    ids = [a["topic"]["HelpTopicID"], b["HelpTopicID"], c["HelpTopicID"]]
    mv = lambda d, top, h: client.post(f"{H}/move?direction={d}", headers=admin_headers, json={"ids": ids, "sel_top": top, "sel_height": h}).json()  # noqa: E731
    assert mv("up", 1, 1)["message"] == "The selection of records is already as far up as it will go."
    assert mv("down", 3, 1)["message"] == "The selection of records is already as far down as it will go."
    assert mv("up", 1, 3)["message"] == "Rather than select all the records, select a subset of records that you wish to move."
    assert mv("up", 1, 0)["message"].startswith("Please use your mouse to select some records.")
    assert mv("down", 1, 1)["ok"]
    with Session(engine) as s:
        assert [s.get(m.HelpTopic, i).HelpTopicSort for i in ids] == [2, 1, 3]
    ids = [b["HelpTopicID"], a["topic"]["HelpTopicID"], c["HelpTopicID"]]
    client.post(f"{H}/delete", headers=admin_headers, json={"ids": ids, "sel_top": 1, "sel_height": 1})
    with Session(engine) as s:   # the rows after the deleted one are renumbered from its sort
        assert s.get(m.HelpTopic, b["HelpTopicID"]) is None
        assert [s.get(m.HelpTopic, i).HelpTopicSort for i in ids[1:]] == [1, 2]
    rep = client.get(f"{H}/report?ids={a['topic']['HelpTopicID']}", headers=admin_headers)
    assert rep.status_code == 200 and "changed" in rep.text and "Topic Title" in rep.text


def test_show_controls(client, admin_headers, engine):
    with Session(engine) as s:
        f = m.Feature(ObjectName="frmHelpTopics", ControlName="cmdPrintAllTopics", FeatureTitle="Print All Topics", FeatureActive=True)
        g = m.Feature(ObjectName="frmHelpTopics", ControlName="tglEdit", FeatureTitle="Edit Topic", FeatureActive=True)
        s.add_all([f, g]); s.flush()
        s.add(m.OfficeStaffPermission(OfficeStaffID=_me(client, admin_headers)["OfficeStaffID"], FeatureID=g.FeatureID))
        s.commit()
    r = client.get("/api/tracking/show-controls?form=frmHelpTopics", headers=admin_headers).json()
    assert r == {"cmdPrintAllTopics": False, "tglEdit": True}


def _mail(monkeypatch):
    from app import mailer, pdf
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "attachment", lambda stem, html: (f"{stem}.pdf", b"%PDF", "application", "pdf"))
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append((rec, sub, body, html, attachment)))
    return sent


def test_referral_agency_invoices(client, admin_headers, engine, monkeypatch):
    from datetime import date, datetime, timedelta

    sent = _mail(monkeypatch)
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    week = scr["week_ending"]
    we = date.fromisoformat(week)
    assert client.post("/api/tracking/referral-invoices/open", headers=admin_headers).json()["message"] == \
        "Please select a week ending Date on the Tracking Screen before attempting to use this screen."
    with Session(engine) as s:   # agency 1 (with contact) and agency 2 (without) on this week's tracking; a stale row for agency 3
        ts = s.query(m.Tracking).filter(m.Tracking.WeekEndingDate == we, m.Tracking.EmployeeID.is_not(None)).limit(3).all()
        ts[0].ReferralAgencyID, ts[1].ReferralAgencyID, ts[2].ReferralAgencyID = 1, 1, 2
        ts[0].AgencyReferralRatePerHr = 2
        for t in s.query(m.Tracking).filter(m.Tracking.WeekEndingDate == we, m.Tracking.TrackingID.not_in([x.TrackingID for x in ts])):
            t.ReferralAgencyID = None
        s.add(m.ReferralAgencyWeek(ReferralAgencyID=3, WeekEndingDate=datetime.combine(we, datetime.min.time()), ReferralAgencyInvoiceSentUserName="XX"))
        s.commit()
    r = client.post(f"/api/tracking/referral-invoices/open?week={week}", headers=admin_headers).json()
    assert [x["ReferralAgencyID"] for x in r["rows"]] == [1, 2]                     # by agency name; the stale (even sent) row deleted
    a1 = r["rows"][0]
    assert a1["ReferralAgencyInvoicePrintName"] == "Dana Reyes" and a1["ReferralAgencyInvoiceEmail"]
    v = client.get(f"/api/tracking/referral-invoices/view?week={week}&agency_id=1", headers=admin_headers)
    assert v.status_code == 200 and "Brightline Staffing" in v.text and "I certify to the best of my knowledge" in v.text
    q = client.post("/api/tracking/referral-invoices/email", headers=admin_headers, json={"week": week}).json()
    assert q["title"] == "Email 1 out of 2 of the Invoices?" and q["message"].startswith("1 out of 2 do not have an Email Address, a Name, or a Position")
    d = client.post("/api/tracking/referral-invoices/email", headers=admin_headers, json={"week": week, "confirm": True}).json()
    assert d["message"] == "1 of 1 emails were sent." and len(sent) == 1
    rec, sub, _, html, att = sent[0]
    assert sub == f"Brightline Staffing - {we.month}/{we.day}/{we.year}" and att[0] == f"Invoice Week Ending {we.month}-{we.day}-{we.year}.pdf"
    assert "I, Dana Reyes, in my position as Branch Manager, am authorized by Brightline Staffing to:" in html
    assert d["rows"][0]["ReferralAgencyInvoiceSentUserName"] is not None
    n = client.post("/api/tracking/referral-invoices/email", headers=admin_headers, json={"week": week}).json()
    assert n["title"] == "No Invoices to Email"
    # a later open keeps the sent row's stamp (only unsent rows take the agency's values)
    r2 = client.post(f"/api/tracking/referral-invoices/open?week={week}", headers=admin_headers).json()
    assert r2["rows"][0]["ReferralAgencyInvoiceSentUserName"] == d["rows"][0]["ReferralAgencyInvoiceSentUserName"]


def _xlsx(headers, rows):
    import base64

    from app.xlsx_writer import workbook
    return base64.b64encode(workbook("Sheet1", headers, rows)).decode()


def test_customer_contact_kickbacks(client, admin_headers, engine):
    B = "/api/tracking/kickbacks/customer-email"
    with Session(engine) as s:
        cc = s.query(m.CustomerContact).filter(m.CustomerContact.CustomerContactEmail.is_not(None)).first()
        addr, cid = cc.CustomerContactEmail, cc.CustomerContactID
    r = client.post(f"{B}/browse", headers=admin_headers, json={"filename": "k.xlsx", "data_b64": _xlsx(["Kickback Email Address", "Other"], [["a", "b"]])}).json()
    assert r["message"] == "2391 Field 'Other' doesn't exist in destination table 'tblCustomerContactEmailAddressKickbacksImport.'"
    r = client.post(f"{B}/browse", headers=admin_headers, json={"filename": "k.xlsx", "data_b64": _xlsx(["Kickback Email Address"], [[addr.upper()], ["  "], ["nobody@x.invalid"]])}).json()
    assert r["message"] == "2 kickback email addresses have been added to the list." and len(r["rows"]) == 2
    a = client.post(f"{B}/apply", headers=admin_headers, json={}).json()
    assert a["title"] == "Set to Kickback Failed" and a["message"].startswith("There are 2 contact email address records that have not been Checked")
    c = client.post(f"{B}/check", headers=admin_headers).json()
    assert [x["RemovalStatus"] for x in c["rows"]] == ["Ok for Kickback", "No match"]          # case-insensitive match
    assert c["message"] == ("There are 1 kickback email address records that have a problem that will prevent them from being set to Kickback.  "
                            "Please check the Status column.")
    client.delete(f"{B}/rows/{c['rows'][1]['key']}", headers=admin_headers)                      # 'You may delete no match email addresses.'
    c = client.post(f"{B}/check", headers=admin_headers).json()
    assert c["message"] == "All of the Contacts have been set to 'Ok for Kickback'."
    assert client.post(f"{B}/apply", headers=admin_headers, json={}).json()["message"] == "1 customer contacts will be set to Kickback.  Continue?"
    d = client.post(f"{B}/apply", headers=admin_headers, json={"confirm": True}).json()
    assert d["message"].startswith("Successful - ") and d["rows"] == []
    with Session(engine) as s:
        k = s.get(m.CustomerContact, cid)
        assert k.CustomerContactKickback is True and k.CustomerContactKickbackTimes == 1 and k.CustomerContactEmail == addr   # address kept


def test_employee_email_kickbacks(client, admin_headers, engine):
    B = "/api/tracking/kickbacks/employee-email"
    with Session(engine) as s:
        e = m.Employee(EmFirstName="Kick", EmLastName="Email", EmEmail="kick.email@example.invalid")   # a test-only employee
        s.add(e)
        s.flush()
        own = m.EmployeeContact(EmployeeID=e.EmployeeID, EmployeeContactFName="Pat", EmployeeContactLName="Lee", EmployeeContactEmail=e.EmEmail,
                                EmployeeContactTitleID=0)
        s.add(own)
        s.commit()
        oid, eid, addr = own.EmployeeContactID, e.EmployeeID, e.EmEmail
    client.post(f"{B}/rows", headers=admin_headers, json={"address": addr})                       # typed into the datasheet
    c = client.post(f"{B}/check", headers=admin_headers).json()
    assert c["message"] == "All of the kickback email addresses are ready to be removed."
    assert client.post(f"{B}/apply", headers=admin_headers, json={}).json()["message"] == \
        "1 Employee contact email address will be removed and kickback notes added.  Continue?"
    d = client.post(f"{B}/apply", headers=admin_headers, json={"confirm": True}).json()
    assert d["message"].startswith("The removal was successful - ") and d["message"].endswith(" email addresses were removed.")
    with Session(engine) as s:
        k = s.get(m.EmployeeContact, oid)
        assert k.EmployeeContactEmail is None and k.EmployeeContactEmailKickbackCount == 1
        assert k.EmployeeContactEmailKickbackNotes.startswith(f"Email kickback (Pat Lee, {addr}). ")
        assert s.get(m.Employee, eid).EmEmail is None                                             # [SAME PERSON] -> the profile too


def test_employee_text_kickbacks(client, admin_headers, engine):
    B = "/api/tracking/kickbacks/employee-text"
    with Session(engine) as s:
        e = m.Employee(EmFirstName="Kick", EmLastName="Text", EmMobilePhone="(555) 111-2222", TextMsgAddress="5551112222@txt.att.net")   # test-only
        s.add(e)
        s.flush()
        c1 = m.EmployeeContact(EmployeeID=e.EmployeeID, EmployeeContactFName="Sam", EmployeeContactCell="(555) 111-2222", EmployeeContactCellCarrierID=1,
                               EmployeeContactTextMsgAddress="5551112222@txt.att.net", EmployeeContactTitleID=0)
        c2 = m.EmployeeContact(EmployeeID=e.EmployeeID, EmployeeContactFName="Kim", EmployeeContactCell="(555) 333-4444", EmployeeContactCellCarrierID=1,
                               EmployeeContactTextMsgAddress="5553334444@txt.att.net")
        s.add_all([c1, c2])
        s.commit()
        i1, i2, eid = c1.EmployeeContactID, c2.EmployeeContactID, e.EmployeeID
    r = client.post(f"{B}/browse", headers=admin_headers, json={"filename": "t.xlsx", "data_b64": _xlsx(
        ["Kickback Text Msg Address", "Corrected Carrier"], [["5551112222@txt.att.net", "Verizon"], ["5553334444@txt.att.net", None], ["x@y", "Nope"]])}).json()
    assert r["message"] == "3 kickback Text Msg Addresses have been added to the list."
    assert [x["EmployeeContactCellCarrierIDCorrected"] for x in r["rows"]] == [3, None, None]     # Corrected Carrier -> PullDownCellCarrierMatch
    c = client.post(f"{B}/check", headers=admin_headers).json()
    assert [x["RemovalStatus"] for x in c["rows"]] == ["Ok to remove", "Ok to remove", "No match"]
    assert c["rows"][0]["EmployeeContactCellCorrected"] == "(555) 111-2222" and c["rows"][0]["EmployeeContactTextMsgAddressCorrected"] == "5551112222@vtext.com"
    client.delete(f"{B}/rows/{c['rows'][2]['key']}", headers=admin_headers)
    client.post(f"{B}/check", headers=admin_headers)
    a = client.post(f"{B}/apply", headers=admin_headers, json={}).json()
    assert a["ask"] and a["message"] == "2 Employee contact Text Msg Address will be removed and kickback notes added.  Continue?"
    d = client.post(f"{B}/apply", headers=admin_headers, json={"confirm": True}).json()
    assert d["message"] == "The removal was successful - 2 Text Msg Addresses were removed."
    with Session(engine) as s:
        k1, k2, e = s.get(m.EmployeeContact, i1), s.get(m.EmployeeContact, i2), s.get(m.Employee, eid)
        assert (k1.EmployeeContactCellCarrierID, k1.EmployeeContactTextMsgAddress) == (3, "5551112222@vtext.com")     # (3) new carrier
        assert (e.EmCellCarrierID, e.TextMsgAddress) == (3, "5551112222@vtext.com")                                     # [SAME PERSON]
        assert k2.EmployeeContactCell is None and k2.EmployeeContactTextMsgAddress is None                              # (1) removed
        assert k1.EmployeeContactTextMsgAddressKickbackCount == 1 and k2.EmployeeContactTextMsgAddressKickbackNotes.startswith("Text kickback (Kim, ")


def test_kickback_missing_carrier_and_reset(client, admin_headers):
    from app.xlsx_reader import first_sheet_rows
    B = "/api/tracking/kickbacks/employee-text"
    client.post(f"{B}/reset", headers=admin_headers)
    client.post(f"{B}/browse", headers=admin_headers, json={"filename": "t.xlsx", "data_b64": _xlsx(["Kickback Text Msg Address", "Corrected Carrier"], [["q@q", "Nope"]])})
    rows = client.get(B, headers=admin_headers).json()["rows"]
    assert rows[0]["ImportCellCarrierCorrected"] == "Nope" and rows[0]["EmployeeContactCellCarrierIDCorrected"] is None
    assert client.post(f"{B}/apply", headers=admin_headers, json={}).json()["title"] == "Remove Failed"
    assert client.post(f"{B}/reset", headers=admin_headers).json()["rows"] == []
    t = client.get(f"{B}/template", headers=admin_headers)
    assert first_sheet_rows(t.content)[0] == ["Kickback Text Msg Address", "Corrected Carrier"]


def test_email_invoice(client, admin_headers, engine, monkeypatch):
    from datetime import date

    from app.seed import access_week_year
    sent = _mail(monkeypatch)
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    week, cid = scr["week_ending"], scr["assigned_customers"][0]["CustomerID"]
    we = date.fromisoformat(week)
    aw, ay = access_week_year(we)
    E = "/api/tracking/email-invoice"
    base = {"week": week, "customer_id": cid}
    assert client.post(E, headers=admin_headers, json={"week": week}).json()["message"] == \
        "Please select an Assigned Customer and Date before trying to email the Invoice."
    with Session(engine) as s:
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).first()
        cw.ReadyToInvoice, cw.InvoiceSentUserName, cw.InvoiceSentTake, cw.InvoiceAdjustment = False, None, None, None
        s.get(m.Customer, cid).SendTimesheetsWithInvoice = False
        cwid = cw.CustomerWeekID
        s.commit()
    assert client.post(E, headers=admin_headers, json=base).json()["message"] == "The invoice has not been flagged as Ready to Invoice."
    with Session(engine) as s:
        s.get(m.CustomerWeek, cwid).ReadyToInvoice = True
        s.commit()
    assert client.post(E, headers=admin_headers, json=base).json()["message"] == \
        "Please select some customer contacts using the Select column.  Each contact must have an email address."
    step = {**base, "contacts": ["ap@example.invalid", "boss@example.invalid"]}
    assert client.post(E, headers=admin_headers, json=step).json()["needs_date_time"]
    step = {**step, "due_date": week, "due_time": "3:00 PM"}
    assert client.post(E, headers=admin_headers, json=step).json()["needs_comments"]
    r = client.post(E, headers=admin_headers, json={**step, "comments_ok": True}).json()
    name = s_name = None
    with Session(engine) as s:
        s_name = s.get(m.Customer, cid).CustBusName
        cw = s.get(m.CustomerWeek, cwid)
        assert cw.InvoiceSent and not cw.ReadyToInvoice and cw.InvoiceSentTake is None and cw.InvoiceSentUserName
        total = float(cw.InvoiceTotal or 0)
        assert float(cw.OpenBalance or 0) == total and cw.Paid == (total > 0 and float(cw.OpenBalance) == 0)
        s.add(m.CustomerInvoicePayment(CustomerWeekID=cwid, CustomerInvoicePayment=total))   # paid in full
        cw.ReadyToInvoice = True
        s.commit()
    assert (r["title"], r["message"], r["subject"]) == ("Email Invoice", "Emails were sent.", f"{s_name}, Invoice for Week Ending {we.month}/{we.day}/{we.year}")
    # DisplayMessage = True: one Outlook message per contact is opened for review - nothing is sent until the user presses Send
    assert sent == [] and [d["to"] for d in r["drafts"]] == ["ap@example.invalid", "boss@example.invalid"]
    assert all(d["attachment"] == f"Invoice Week Ending {we.month}-{we.day}-{we.year}.pdf" for d in r["drafts"])
    att = client.get(f"/api/tracking/email-drafts/{r['drafts'][0]['id']}/attachment", headers=admin_headers)
    assert att.status_code == 200 and att.content.startswith(b"%PDF")
    d0, d1 = r["drafts"]
    assert client.post(f"/api/tracking/email-drafts/{d0['id']}/send", headers=admin_headers,
                       json={"to": d0["to"], "subject": d0["subject"], "html": d0["html"] + "<p>edited</p>"}).json() == {"ok": True}
    assert client.delete(f"/api/tracking/email-drafts/{d1['id']}", headers=admin_headers).json() == {"ok": True}   # closed unsent
    assert [x[0] for x in sent] == [["ap@example.invalid"]] and sent[0][3].endswith("<p>edited</p>") and "Reason for change" not in sent[0][3]
    assert client.post(f"/api/tracking/email-drafts/{d1['id']}/send", headers=admin_headers, json={"to": "x@y", "subject": "s", "html": ""}).status_code == 404
    r = client.post(E, headers=admin_headers, json={**step, "comments_ok": True, "comments": "Hours corrected"}).json()
    assert r["subject"] == f"{s_name}, Revised Invoice for Week Ending {we.month}/{we.day}/{we.year} (Take 2)"
    assert r["drafts"][-1]["html"].startswith("<P>Reason for change:<BR>Hours corrected</P>")
    with Session(engine) as s:
        cw = s.get(m.CustomerWeek, cwid)
        assert cw.InvoiceSentTake == 2 and float(cw.OpenBalance) == 0 and cw.Paid is (float(cw.InvoiceTotal or 0) > 0)


def test_employee_quick_search(client, admin_headers, engine):
    me = _me(client, admin_headers)["OfficeStaffID"]
    Q = "/api/tracking/empl-quick-search"
    rows = client.get(Q, headers=admin_headers).json()
    with Session(engine) as s:
        allowed = {int(f.ControlName) for f in s.query(m.Feature).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID)
                   .filter(m.OfficeStaffPermission.OfficeStaffID == me, m.Feature.ObjectName == "Payroll Company On Site")}
        pc: dict = {}
        for r in s.query(m.EmployeePayrollCoOnSite):
            pc.setdefault(r.EmployeeID, set()).add(r.PayrollCoOnSiteID)
        want = {e.EmployeeID for e in s.query(m.Employee) if e.EmployeeID not in pc or pc[e.EmployeeID] & allowed}
        assert {r["EmployeeID"] for r in rows} == want                       # _Append (permitted PCOS) + _Append_NoPCOS
        # take one payroll company away from this user: employees whose only records are for it drop out
        pid = sorted(allowed)[0]
        only = {e for e, ps in pc.items() if ps == {pid}}
        f = s.query(m.Feature).filter_by(ObjectName="Payroll Company On Site", ControlName=str(pid)).first()
        s.query(m.OfficeStaffPermission).filter_by(OfficeStaffID=me, FeatureID=f.FeatureID).delete()
        s.commit()
    rows2 = client.get(Q, headers=admin_headers).json()
    assert {r["EmployeeID"] for r in rows2} == want - only
    with Session(engine) as s:   # (website demo writes do not run SetEmployeeMaxFields - take an employee whose stored row still exists)
        r0 = next(r for r in rows if r["MaxTrackingID"] and s.get(m.Tracking, r["MaxTrackingID"]) is not None
                  and s.get(m.Tracking, r["MaxTrackingID"]).EmployeeID == r["EmployeeID"])
    assert r0["PayrollCoOnSite"] == "Payroll Co On Site" and r0["FullName"] == f"{r0['EmFirstName'] or ''} {r0['EmLastName'] or ''}"
    assert r0["CustomerBusName"] is None                                       # until Fill Last Customer
    filled = {r["EmployeeID"]: r for r in client.get(f"{Q}?fill_last_customer=true", headers=admin_headers).json()}
    with Session(engine) as s:
        t = s.get(m.Tracking, r0["MaxTrackingID"])
        assert filled[r0["EmployeeID"]]["CustomerID"] == t.CustomerID
        assert s.get(m.Tracking, r0["MaxTrackingID"]).EmployeeID == r0["EmployeeID"]
    p = client.get(f"{Q}/pcos/{r0['EmployeeID']}", headers=admin_headers).json()
    with Session(engine) as s:
        mine = {x.PayrollCoOnSiteID for x in s.query(m.PayrollCoOnSitePermission).filter_by(OfficeStaffID=me)}
        feat = {int(f.ControlName) for f in s.query(m.Feature).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID)
                .filter(m.OfficeStaffPermission.OfficeStaffID == me, m.Feature.ObjectName == "Payroll Company On Site", m.Feature.FeatureActive.is_(True))}
        theirs = {x.PayrollCoOnSiteID for x in s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=r0["EmployeeID"])}
    assert mine - feat                                                          # the test took a company away from the older (FeaturePermission) model only
    assert {x["PayrollCoOnSiteID"] for x in p} == theirs & mine & feat          # round 51: tblPayrollCoOnSitePermissions INTERSECT FeaturePermission (the two models are never assumed equal)
    f = client.get(f"{Q}/folder/{r0['EmployeeID']}", headers=admin_headers).json()
    assert (f["title"], f["message"]) == ("Open Employee Face Sheet Failed", "The folder path has not been created.")


def test_office_staff_notes(client, admin_headers, engine):
    N = "/api/tracking/office-staff-notes"
    d = client.get(N, headers=admin_headers).json()
    assert d["rows"] == [] and all(t["initials"] not in ("0", "1") for t in d["to"])
    assert client.post(N, headers=admin_headers, json={"OfficeStaffNoteTo": "AB"}).json()["message"] == "Please enter a value for Note."
    assert client.post(N, headers=admin_headers, json={"OfficeStaffNote": "<div>Call back</div>"}).json()["message"] == "Please select a value for To."
    to = d["to"][0]["initials"]
    r = client.post(N, headers=admin_headers, json={"OfficeStaffNote": "<div>Call back</div>", "OfficeStaffNoteTo": to}).json()["row"]
    assert r["OfficeStaffNoteUserName"] and r["OfficeStaffNoteTimestamp"] and r["OfficeStaffNoteCompleted"] is False
    c = client.put(f"{N}/{r['key']}", headers=admin_headers, json={"OfficeStaffNoteCompleted": True}).json()["row"]
    assert c["OfficeStaffNoteCompletedUserName"] and c["OfficeStaffNoteCompletedTimestamp"]
    assert client.get(N, headers=admin_headers).json()["rows"] == []                          # Show: Incomplete (default)
    assert [x["key"] for x in client.get(f"{N}?show=2", headers=admin_headers).json()["rows"]] == [r["key"]]
    u = client.put(f"{N}/{r['key']}", headers=admin_headers, json={"OfficeStaffNoteCompleted": False}).json()["row"]
    assert u["OfficeStaffNoteCompletedUserName"] is None and u["OfficeStaffNoteCompletedTimestamp"] is None


def test_margin_calculator(client, admin_headers, engine):
    C = "/api/tracking/margin-calc/calculate"
    v = client.post(C, headers=admin_headers, json={"WccTracking": 10, "PayRate": 20, "HrsVac": 40, "Travel": 1, "Health": 2,
                                                    "BillRateRegHr": 40, "WorkHours": 30, "WeeklyPerDiem": 100}).json()["values"]
    f = 1.1
    vac = round(20 * f * 40 / 2000 + 1e-12, 2)                                  # 0.44
    partial = 1 + 2 + vac
    sick = (20 * f + partial + 1) / 30
    hpd = 2.5
    margin = round(100 * (40 + hpd - 20 * f - hpd - (partial + sick)) / (40 + hpd) + 1e-12, 2)
    assert v["Vacation"] == vac and abs(v["SickTime"] - sick) < 1e-9 and v["Margin"] == margin
    assert abs(v["MarginDollars"] - (40 + hpd) * margin / 100) < 1e-9 and v["MarkUp"] == 2.0
    assert v["WorkHoursFor1HourVacation"] == round(20 * f / vac + 1e-12, 2)
    assert client.post(C, headers=admin_headers, json={"PayRate": 20}).json()["values"]["Margin"] is None   # no bill rate
    z = client.post(C, headers=admin_headers, json={"PayRate": 0, "BillRateRegHr": 40}).json()
    assert (z["ok"], z["message"]) == (False, "11 Division by zero")                                     # Bill / PayRate
    lists = client.get("/api/tracking/margin-calc/lists", headers=admin_headers).json()
    assert lists["contract_with"] == [] and lists["wcc"] == []
    p = client.get("/api/tracking/margin-calc/per-diem", headers=admin_headers).json()
    assert (p["title"], p["message"]) == ("Cannot Retrieve Per Diem Rate", "The Site State, WCC, or Contract With is missing.")
    with Session(engine) as s:
        w = s.query(m.WccRate).filter(m.WccRate.WccRateType == "Tracking", m.WccRate.WccRateActive.is_(True)).first()
        if w is None:
            return
        sid, cw, wid = w.WccStateID, w.WccContractWith_PayrollCoID, w.WCCID
        w.WccCoExpPerDiemPerHr = None
        s.commit()
    l2 = client.get(f"/api/tracking/margin-calc/lists?state_id={sid}&contract_with_id={cw}", headers=admin_headers).json()
    assert any(x["wcc_id"] == wid for x in l2["wcc"]) and any(x["id"] == cw for x in l2["contract_with"])
    p = client.get(f"/api/tracking/margin-calc/per-diem?wcc_id={wid}&state_id={sid}&contract_with_id={cw}", headers=admin_headers).json()
    assert p["title"] == "Cannot Continue Without Per Diem Rate" and p["message"].endswith("Your Admin must enter the value in Wcc Rates before you can continue.")


def test_wcc_rates(client, admin_headers, engine):
    W = "/api/tracking/wcc-rates-edit"
    with Session(engine) as s:
        wcc = s.query(m.PullDownWCC).first()
        st = s.query(m.PullDownState).first()
        s.add_all([m.WccRate(WCCID=wcc.PullDownWCCID, WccStateID=st.PullDownStateID, WccContractWith_PayrollCoID=4, WccRateType="Code", WccRate=5,
                             WccRateActive=True, WccRateHide=False),
                   m.WccRate(WCCID=wcc.PullDownWCCID, WccStateID=st.PullDownStateID, WccContractWith_PayrollCoID=4, WccRateType="Tracking", WccRate=6,
                             WccBaseNumber=4, WccRateActive=True, WccRateHide=False)])
        s.commit()
        wid, sid = wcc.PullDownWCCID, st.PullDownStateID
    d = client.get(f"{W}?contract_with_id=4&wcc_id={wid}&state_id={sid}", headers=admin_headers).json()
    assert len(d["rows"]) == 1 and d["research"] == [] and d["notes"] is None
    h = d["rows"][0]
    assert (h["WccRateCode"], h["WccRateTracking"], h["Difference"]) == (5, 6, 2)          # Difference = Nz(Rate) - Nz(BaseNumber)
    body = {k: h.get(k) for k in ("WCCID", "WccStateID", "WccContractWith_PayrollCoID", "WccRateIDCode", "WccRateIDTracking", "WccRateCode",
                                  "WccRateTracking", "WccBaseNumber")}
    body.update(WccRateActive=True, WccRateHide=False, WccRateHideOld=False)
    v = client.put(f"{W}/row", headers=admin_headers, json={**body, "WccRateTracking": None}).json()
    assert v["message"] == "Please enter a value for Tracking Wcc Rate, or enter values for State Rate, Penalty %, and MLS Markup."
    r = client.put(f"{W}/row", headers=admin_headers, json={**body, "WccRateTracking": 7.5, "WccNotes": "n"}).json()
    assert r["ok"]
    with Session(engine) as s:
        assert float(s.get(m.WccRate, h["WccRateIDTracking"]).WccRate) == 7.5 and s.get(m.WccRate, h["WccRateIDTracking"]).WccNotes == "n"
        aud = s.query(m.WccRatesAudit).all()
        assert {(a.AuditType, a.WccRateID) for a in aud} >= {("Update", h["WccRateIDCode"]), ("Update", h["WccRateIDTracking"])}
    # a blank Code rate takes the Tracking rate (Form_BeforeUpdate)
    client.put(f"{W}/row", headers=admin_headers, json={**body, "WccRateCode": None, "WccRateTracking": 8})
    with Session(engine) as s:
        assert float(s.get(m.WccRate, h["WccRateIDCode"]).WccRate) == 8
    # a new row: Valid's combos, then the Code and Tracking inserts (audited)
    new = {"WCCID": wid, "WccStateID": None, "WccContractWith_PayrollCoID": 4, "WccRateTracking": 3, "WccRateActive": True, "WccRateHide": False}
    assert client.put(f"{W}/row", headers=admin_headers, json=new).json()["message"] == "Please select a value for State."
    st2 = None
    with Session(engine) as s:
        st2 = s.query(m.PullDownState).filter(m.PullDownState.PullDownStateID != sid).first().PullDownStateID
    n = client.put(f"{W}/row", headers=admin_headers, json={**new, "WccStateID": st2}).json()
    assert n["ok"] and n["WccRateIDCode"] and n["WccRateIDTracking"]
    # Hide on one row goes to the same WCC + Contract With's other rows (SetWccRateHide)
    client.put(f"{W}/row", headers=admin_headers, json={**body, "WccRateTracking": 8, "WccRateHide": True, "WccRateHideOld": False})
    with Session(engine) as s:
        assert s.get(m.WccRate, n["WccRateIDTracking"]).WccRateHide is True
    assert client.get(f"{W}?contract_with_id=4&wcc_id={wid}", headers=admin_headers).json()["rows"] == []     # Incl Hide: No
    assert len(client.get(f"{W}?contract_with_id=4&wcc_id={wid}&incl_hidden=true", headers=admin_headers).json()["rows"]) == 2
    # Auto Fill: CalcWccRate over the filtered rows
    q = client.post(f"{W}/autofill", headers=admin_headers, json={"contract_with_id": 4, "wcc_id": wid, "state_id": sid, "incl_hidden": True,
                                                                  "values": {"WccStateRate": 2, "WccPenalty": 1.5, "WccMLSMarkup": 1, "WccSS": 0.5,
                                                                             "WccMed": 0.25, "WccStateUI": 0.25, "WccEMAC": 0, "WccFedUI": 0}}).json()
    assert q["ask"] and q["title"] == "Auto Fill?"
    q = client.post(f"{W}/autofill", headers=admin_headers, json={"contract_with_id": 4, "wcc_id": wid, "state_id": sid, "incl_hidden": True, "confirm": True,
                                                                  "values": {"WccStateRate": 2, "WccPenalty": 1.5, "WccMLSMarkup": 1, "WccSS": 0.5,
                                                                             "WccMed": 0.25, "WccStateUI": 0.25, "WccEMAC": 0, "WccFedUI": 0}}).json()
    assert q["done"] == 1
    with Session(engine) as s:
        t = s.get(m.WccRate, h["WccRateIDTracking"])
        assert float(t.WccMLSCost) == 3 and float(t.WccRate) == 5 and float(s.get(m.WccRate, h["WccRateIDCode"]).WccRate) == 5
    assert client.post(f"{W}/autofill", headers=admin_headers, json={"contract_with_id": 999, "confirm": True, "values": {"WccSS": 1}}).json()["title"] == "No Auto Fill"
    assert client.post(f"{W}/delete", headers=admin_headers, json={"rows": []}).json()["message"] == "Please select one or more records to delete."
    sel = [{"WccRateIDCode": n["WccRateIDCode"], "WccRateIDTracking": n["WccRateIDTracking"]}]
    assert client.post(f"{W}/delete", headers=admin_headers, json={"rows": sel}).json()["message"] == \
        "Deleting rates that have already been in Tracking can create problems.  Continue?"
    client.post(f"{W}/delete", headers=admin_headers, json={"rows": sel, "confirm": True})
    with Session(engine) as s:
        assert s.get(m.WccRate, n["WccRateIDTracking"]) is None
        assert s.query(m.WccRatesAudit).filter_by(AuditType="Delete", WccRateID=n["WccRateIDTracking"]).count() == 1   # audited before the delete
    assert client.put(f"{W}/notes", headers=admin_headers, json={"notes": "x", "pass_code": "nope"}).json()["message"] == "The pass code entered was not correct."
    k = client.put(f"{W}/notes", headers=admin_headers, json={"notes": "Rates for 2027", "pass_code": "demo"}).json()
    assert k["notes"].startswith("Rates for 2027 ")
