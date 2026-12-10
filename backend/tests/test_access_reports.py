"""The This Week reports and pass-3 workflows, checked against the office VBA / report definitions:
Access expression + Format semantics, the invoice math (qrySalesTaxByProject, GroupFooter5_Format),
Report_Open options, History Update, the job-info pop-up and Update Unassigned to Available."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app import models as m
from app.access_reports import EvalCtx, access_format, eval_source, round_to_larger
from app.seed import access_week_year, week_ending


# ---------------------------------------------------------------- Access Format() / expressions
@pytest.mark.parametrize("v,fmt,out", [
    (1234.5, "$#,##0.00;($#,##0.00)", "$1,234.50"),
    (-12.3, "$#,##0.00;($#,##0.00)", "($12.30)"),
    (0, "$#,##0.00;($#,##0.00)", "$0.00"),
    (8.0, "General Number", "8"),
    (7.25, "General Number", "7.25"),
    (0.1329, "Percent", "13.29%"),
    (13.290838, "Fixed", "13.29"),
    (2.005, "0.00", "2.01"),                      # half away from zero, like VBA Format
    ("021081234", "00000-0000", "02108-1234"),
    (datetime(2026, 12, 11), 'dddd", "mmmm d", "yyyy', "Friday, December 11, 2026"),
    (datetime(2026, 12, 11), "m/d", "12/11"),
    (datetime(2026, 12, 11), "Short Date", "12/11/2026"),
    (None, "$#,##0.00;($#,##0.00)", ""),
])
def test_access_format(v, fmt, out):
    assert access_format(v, fmt) == out


def test_access_expressions_follow_vba_null_rules():
    row = {"CustState": "MA", "CustZip": "02108", "CustPhone": None, "EmFirstName": "Ann", "EmMiddle": None,
           "EmLastName": "Lee..", "WeekEndingDate": datetime(2026, 12, 11), "Amt": 10.0}
    ctx = EvalCtx(row, [row, {**row, "Amt": 5.5}])
    assert eval_source('=[CustState] & " " & [CustZip]', ctx) == "MA 02108"
    assert eval_source('="Phone: " & [CustPhone]', ctx) == "Phone: "            # & treats Null as ""
    assert eval_source("=[CustPhone] + 1", ctx) is None                          # arithmetic propagates Null
    assert eval_source('=[EmFirstName] & " " & LTrim(Nz([EmMiddle],"") & " " & SUBEmployeeConvertLastName([EmLastName]))', ctx) == "Ann Lee"
    assert eval_source('=Format([WeekEndingDate]-6,"m/d")', ctx) == "12/5"         # date arithmetic
    assert eval_source("=Sum([Amt])", ctx) == 15.5                                 # aggregate over the group
    assert eval_source('=IIf(IsNull([CustPhone]),"none","x")', ctx) == "none"
    assert round_to_larger(2.345, 2) == 2.35


# ---------------------------------------------------------------- helpers
def _fri(weeks):
    d = date.today() + timedelta(weeks=weeks)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _cells(html: str, name: str) -> list[str]:
    return [re.sub(r"<[^>]+>", "", x) for x in re.findall(rf'data-n="{name}"[^>]*>(.*?)</div>', html)]


def _setup_invoice(engine, client, headers, *, taxed: bool, adjustment: float | None):
    """A customer-week with assignments whose job state has a sales tax percent."""
    week = _fri(61 if taxed else 62)
    aw, ay = access_week_year(week)
    with Session(engine) as s:
        proj = next(p for p in s.query(m.Project).order_by(m.Project.ProjectID)
                    if p.SiteState == "MA" and bool(p.ExcludeSalesTax) is (not taxed) and not p.DoNotShowOnInvoice)
        pid, cid = proj.ProjectID, proj.CustomerID
        emps = [e.EmployeeID for e in s.query(m.Employee).order_by(m.Employee.EmployeeID).limit(80)]
    made = []
    for eid in emps:
        r = client.post("/api/tracking", headers=headers, json={"EmployeeID": eid, "ProjectID": pid, "CustomerID": cid,
                                                               "WeekEndingDate": week.isoformat(), "PayRate": 20, "BillRate": 37.5,
                                                               "MonHours": 8, "TueHours": 9})
        if r.status_code == 201:
            made.append(r.json())
        if len(made) == 2:
            break
    with Session(engine) as s:
        s.add(m.CustomerWeek(CustomerID=cid, AssignWeek=aw, AssignYear=ay, WeekEndingDate=datetime.combine(week, datetime.min.time()),
                             InvoiceYear=ay, InvoiceNum="09", CustomerWeekContractWith_PayrollCoID=1,
                             CustomerWeekBillRateOTMultiplier=1.5, InvoiceAdjustment=adjustment,
                             InvoiceAdjustmentNote="Credit" if adjustment else None))
        s.commit()
    return week, cid, made


def test_invoice_report_totals_tax_and_adjustment(client, admin_headers, engine):
    week, cid, made = _setup_invoice(engine, client, admin_headers, taxed=True, adjustment=-10.0)
    html = client.get(f"/api/tracking/report/invoice?week={week}&customer_id={cid}", headers=admin_headers).text
    amounts = [float(t["InvoiceAmount"]) for t in made]
    assert amounts and all(a > 0 for a in amounts)
    total = sum(amounts)
    tax = sum(round_to_larger(6.25 / 100 * a, 2) for a in amounts)        # qrySalesTaxByProject, MA 6.25%
    assert _cells(html, "txtInvoiceAmountTotal") == [access_format(total, "$#,##0.00;($#,##0.00)")]
    assert _cells(html, "txtSalesTaxTotal") == [access_format(tax, "$#,##0.00;($#,##0.00)")]
    assert _cells(html, "txtInvoiceAdjustment") == ["($10.00)"]
    assert _cells(html, "txtInvoiceTotal") == [access_format(total + tax - 10, "$#,##0.00;($#,##0.00)")]
    assert "6.25% Sales Tax on MA job:" in html                          # GroupFooter4_Format caption
    assert "Invoice# " in html and "For hours worked week ending" in html
    assert len(_cells(html, "txtEmFullName")) == len(made)


def test_invoice_without_tax_or_adjustment_shows_total_due_bar(client, admin_headers, engine):
    week, cid, made = _setup_invoice(engine, client, admin_headers, taxed=False, adjustment=None)
    html = client.get(f"/api/tracking/report/invoice?week={week}&customer_id={cid}", headers=admin_headers).text
    assert ">Total Due:<" in html and not _cells(html, "txtInvoiceTotal") and not _cells(html, "txtSalesTaxTotal")
    assert re.search(r'data-n="txtInvoiceAmountTotal"[^>]*color:#ffffff', html)   # white on the black bar


def test_schedule_and_timesheet_options_follow_report_open(client, admin_headers):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    base = f"/api/tracking/report/schedule?week={scr['week_ending']}&customer_id={cid}"
    off = client.get(base, headers=admin_headers).text
    on = client.get(base + "&show_rates=true&show_cell=true", headers=admin_headers).text
    assert "Bill Rate" not in off and "Cell Phone" not in off
    assert "Bill Rate" in on and "Cell Phone" in on
    ts_off = client.get(f"/api/tracking/report/timesheet?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).text
    ts_on = client.get(f"/api/tracking/report/timesheet?week={scr['week_ending']}&customer_id={cid}&show_hours=true", headers=admin_headers).text
    assert not _cells(ts_off, "txtMonHours") and _cells(ts_on, "txtMonHours")
    assert "Timesheet for week ending" in ts_on and "#Name?" not in ts_on + on


def test_verify_report_uses_only_selected_rows_and_due_date(client, admin_headers):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"]
    pick = rows[0]["tracking_id"]
    r = client.get(f"/api/tracking/report/verify?week={scr['week_ending']}&customer_id={cid}&ids={pick}"
                   "&due_date=2026-12-04&due_time=10:00 AM&notes=Call me", headers=admin_headers)
    html = r.text
    assert len(_cells(html, "txtEmFullName")) == 1
    assert "10:00 AM on Friday, " in html and "Call me" in html
    none = client.get(f"/api/tracking/report/verify?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers)
    assert none.status_code == 422 and "select some employees" in none.json()["detail"]


# ---------------------------------------------------------------- History Update / WCC rates
def test_history_update_shows_percents_and_saves_like_access(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    tid = scr["rows"][0]["tracking_id"]
    h = client.get(f"/api/tracking/{tid}/history-update", headers=admin_headers).json()
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        assert h["WccTracking"] == pytest.approx((float(t.WccTracking) - 1) * 100)        # (x - 1) * 100
    rates = client.get(f"/api/tracking/wcc-rates?wcc={h['wccs'][0]['wcc']}&state_id={h['SiteStateID']}"
                       f"&payroll_co_id={h['CustomerWeekContractWith_PayrollCoID'] or 1}", headers=admin_headers).json()
    assert rates["desc"] == h["wccs"][0]["desc"] and rates["tracking"] is not None and rates["code"] is not None
    # Update: 1 + pct/100, then DoCalculations
    r = client.put(f"/api/tracking/{tid}", headers=admin_headers, json={
        "expected_version": h["version"], "WCC": h["wccs"][0]["wcc"], "WCCDesc": rates["desc"],
        "WccTracking": 1 + rates["tracking"] / 100, "WccCode": 1 + rates["code"] / 100, "CoExpTravelPerHr": 2.0})
    assert r.status_code == 200, r.text
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        assert float(t.WccTracking) == pytest.approx(1 + rates["tracking"] / 100)
        assert float(t.CostPerHrWithOhWccTracking) == pytest.approx(float(t.PayRate) * float(t.WccTracking))


def test_job_info_popup_text(client, admin_headers, engine):
    with Session(engine) as s:
        p = next(p for p in s.query(m.Project).order_by(m.Project.ProjectID) if p.ProjectGeneralContractorID and p.SiteForemanID)
        fm = s.get(m.CustomerForeman, p.SiteForemanID)
        lines = [p.customer.CustBusName, p.SiteName, p.SiteStreet, fm.CustomerForeman]
    txt = client.get(f"/api/tracking/job-info/{p.ProjectID}", headers=admin_headers).json()["text"].split("\r\n")
    assert txt[0] == lines[0] and txt[1].startswith(f"{lines[1]} (") and txt[2] == (lines[2] or "")
    assert txt[3].startswith(lines[3] + ", ")
    assert any(x.startswith("GC Name:  ") for x in txt) and any(x.startswith("GC Verify:  ") for x in txt)


# ---------------------------------------------------------------- Update Unassigned to Available
def test_update_unassigned_to_available(client, admin_headers, engine):
    with Session(engine) as s:
        assigned = s.query(m.PullDownEmployeeStatus).filter_by(PullDownEmployeeStatus="On Assignment").one().PullDownEmployeeStatusID
        avail = s.query(m.PullDownEmployeeStatus).filter_by(PullDownEmployeeStatus="Available").one().PullDownEmployeeStatusID
        aw, ay = access_week_year(week_ending(date.today()))
        in_week = {t.EmployeeID for t in s.query(m.Tracking).filter_by(AssignWeek=aw, AssignYear=ay)}
        idle = next(e for e in s.query(m.Employee).order_by(m.Employee.EmployeeID) if e.EmployeeID not in in_week)
        busy = next(iter(in_week))
        idle.EmEmployeeStatusID = assigned
        s.get(m.Employee, busy).EmEmployeeStatusID = assigned
        s.commit()
        idle_id = idle.EmployeeID
    n = client.get("/api/tracking/unassigned-to-available", headers=admin_headers).json()["count"]
    assert n >= 1
    out = client.post("/api/tracking/unassigned-to-available", headers=admin_headers).json()
    assert out["updated"] == n and idle_id in out["employee_ids"] and busy not in out["employee_ids"]
    with Session(engine) as s:
        assert s.get(m.Employee, idle_id).EmEmployeeStatusID == avail
        assert s.get(m.Employee, busy).EmEmployeeStatusID == assigned     # still in this week's tracking
    assert client.get("/api/tracking/unassigned-to-available", headers=admin_headers).json()["count"] == 0


def test_invoice_checkboxes_load_from_the_customer(client, admin_headers, engine):
    with Session(engine) as s:
        c = s.query(m.Customer).filter(m.Customer.TotalByJobInvoice.is_(True)).first()
        cid, sti = c.CustomerID, bool(c.SendTimesheetsWithInvoice)
    info = client.get(f"/api/tracking/edit-screen?customer_id={cid}", headers=admin_headers).json()["customer_info"]
    assert info["total_by_job_invoice"] is True and info["send_timesheets_with_invoice"] is sti


# ---------------------------------------------------------------- Refresh / Refresh Job / Refresh Employee
def test_refresh_employee_copies_the_profile_and_recalculates(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"]
    with Session(engine) as s:
        t = next(s.get(m.Tracking, r["tracking_id"]) for r in rows
                 if s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=r["employee_id"],
                                                              PayrollCoOnSiteID=s.get(m.Tracking, r["tracking_id"]).PayrollCoOnSiteID).first())
        tid, e = t.TrackingID, s.get(m.Employee, t.EmployeeID)
        e.BaseSalary, e.CoExpTravelPerHr, e.TextVerifiedUserName, e.DoesNotTextUserName = 27.0, 1.25, None, "RMV"
        s.commit()
    r = client.post("/api/tracking/refresh", headers=admin_headers, json={"scope": "employee", "week": scr["week_ending"],
                                                                          "customer_id": cid, "tracking_id": tid, "pass_code": "nope"})
    assert r.status_code == 403 and r.json()["detail"] == "The pass code entered was not correct."   # InputBox check
    r = client.post("/api/tracking/refresh", headers=admin_headers, json={"scope": "employee", "week": scr["week_ending"],
                                                                          "customer_id": cid, "tracking_id": tid, "pass_code": "demo"})
    assert r.status_code == 200 and r.json()["refreshed"] == 1, r.text
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        assert float(t.PayRate) == 27.0 and float(t.OTPayRate) == 40.5          # BaseSalary, x1.5
        assert float(t.CoExpTravelPerHr) == 1.25 and t.TextVerified == "N"
        assert float(t.EmGrossPayroll) == pytest.approx(float(t.RegularHours or 0) * 27 + float(t.OvertimeHours or 0) * 40.5)


def test_refresh_job_bill_rates_shift_differential_and_wcc(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"]
    pid = rows[0]["project_id"]
    aw, ay = access_week_year(date.fromisoformat(scr["week_ending"]))
    with Session(engine) as s:
        p = s.get(m.Project, pid)
        p.ShiftDifferential = True
        ts = s.query(m.Tracking).filter_by(ProjectID=pid, AssignWeek=aw, AssignYear=ay).all()
        ts[0].GradeChange = "X1"
        if len(ts) > 1:
            ts[1].GradeChange = None
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one()
        cust = s.get(m.Customer, cid)
        cust.PayRateToBillRateMultiplierX1, cust.BillRateOTMultiplier = 1.8, 1.5
        s.commit()
        ids = [t.TrackingID for t in ts]
    r = client.post("/api/tracking/refresh", headers=admin_headers, json={"scope": "job", "week": scr["week_ending"],
                                                                          "customer_id": cid, "project_id": pid, "pass_code": "demo"})
    assert r.status_code == 200 and r.json()["refreshed"] == len(ids)
    with Session(engine) as s:
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one()
        assert float(cw.CustomerWeekPayRateToBillRateMultiplierX1) == 1.8      # customer-week <- customer
        t0 = s.get(m.Tracking, ids[0])
        e0 = s.get(m.Employee, t0.EmployeeID)
        has_epc = s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=t0.EmployeeID, PayrollCoOnSiteID=t0.PayrollCoOnSiteID).first()
        if has_epc:
            assert float(t0.PayRate) == pytest.approx(float(e0.BaseSalary) * 1.1)       # shift differential on pay
            assert float(t0.BillRate) == pytest.approx(1.8 * float(e0.BaseSalary) * 1.1)  # X1 x pay, then x1.1
        if len(ids) > 1:
            assert s.get(m.Tracking, ids[1]).BillRate is None    # no Grade Change: LEFT JOIN on a Null grade -> Null
        p = s.get(m.Project, pid)
        assert t0.WCC == (p.wcc.PullDownWCC if p.wcc else None)
        assert t0.WccTracking is not None and t0.WccCode is not None             # from tblWccRates


def test_refresh_all_refused_when_a_later_week_exists(client, admin_headers):
    weeks = client.get("/api/tracking/weeks", headers=admin_headers).json()["weeks"]
    old = sorted(weeks)[0]
    scr = client.get(f"/api/tracking/edit-screen?week={old}", headers=admin_headers).json()
    r = client.post("/api/tracking/refresh", headers=admin_headers, json={"scope": "all", "week": old,
                                                                          "customer_id": scr["customers"][0]["CustomerID"]})
    assert r.status_code == 409 and "You may only refresh data in the latest tracking week" in r.json()["detail"]


# ---------------------------------------------------------------- Email Schedule / Email Timesheet
def _mail_capture(monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None: sent.append(
        {"to": rec, "subject": sub, "body": body, "attachment": attachment, "html": html}))
    return sent


def test_email_schedule_embeds_report_with_notes_and_stamps_sent(client, admin_headers, engine, monkeypatch):
    sent = _mail_capture(monkeypatch)
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"]
    with Session(engine) as s:
        t = s.get(m.Tracking, rows[0]["tracking_id"])
        e = s.get(m.Employee, t.EmployeeID)
        e.EmEmail = "worker@example.test"
        s.commit()
        first, last = e.EmFirstName, e.EmLastName
    r = client.post("/api/tracking/email-report", headers=admin_headers, json={
        "kind": "schedule", "week": scr["week_ending"], "customer_id": cid, "notes": "Bring hard hats",
        "contacts": [{"email": "boss@example.test", "first_name": "Pat"}], "tracking_ids": [rows[0]["tracking_id"]]})
    assert r.status_code == 200 and r.json()["message"] == "Emails were sent.", r.text
    we = date.fromisoformat(scr["week_ending"])
    assert [m_["to"] for m_ in sent] == [["boss@example.test"], ["worker@example.test"]]
    assert all(m_["subject"] == f"Manpower Schedule for Week Ending {we.month}/{we.day}/{we.year}" for m_ in sent)
    contact_html, employee_html = sent[0]["html"], sent[1]["html"]
    assert "Bring hard hats" in contact_html and "Additional Notes" in contact_html        # the report header prints the notes
    assert len(_cells(contact_html, "txtEmFullName")) == len([x for x in rows if not x["extra"].get("Placeholder")])
    assert _cells(employee_html, "txtEmFullName") and all(last in c for c in _cells(employee_html, "txtEmFullName"))   # own row only
    att = sent[0]["attachment"]
    assert att[0] == f"Manpower Schedule Week Ending {we.month}-{we.day}-{we.year}.PDF"        # Access strFileName
    assert att[1][:5] == b"%PDF-" and att[2:] == ("application", "pdf")                       # a real PDF, not HTML
    assert att[1].count(b"/Type /Page") - att[1].count(b"/Type /Pages") == contact_html.count('class="page"')
    aw, ay = access_week_year(we)
    with Session(engine) as s:
        assert s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one().ScheduleSentTimestamp is not None


def test_email_timesheet_body_is_the_additional_notes(client, admin_headers, monkeypatch):
    sent = _mail_capture(monkeypatch)
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    r = client.post("/api/tracking/email-report", headers=admin_headers, json={
        "kind": "timesheet", "week": scr["week_ending"], "customer_id": cid, "notes": "Due Friday 3 PM",
        "contacts": [{"email": "boss@example.test"}], "show_hours": True})
    assert r.status_code == 200
    assert sent[0]["body"] == "Due Friday 3 PM" and sent[0]["html"] is None
    att = sent[0]["attachment"]
    assert att[0].startswith("Timesheet Week Ending ") and att[0].endswith(".PDF") and att[1][:5] == b"%PDF-" and att[2:] == ("application", "pdf")


def test_email_report_recipient_rules(client, admin_headers, monkeypatch):
    _mail_capture(monkeypatch)
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    r = client.post("/api/tracking/email-report", headers=admin_headers, json={"kind": "schedule", "week": scr["week_ending"], "customer_id": cid})
    assert r.status_code == 422 and "Please select some customer contacts using the Select column, or select some employees" in r.json()["detail"]
    r = client.post("/api/tracking/email-report", headers=admin_headers, json={"kind": "schedule", "week": scr["week_ending"],
                                                                                "customer_id": cid, "salesman_ids": []})
    assert r.status_code == 422 and "Please select some salesmen" in r.json()["detail"]
    sm = client.get("/api/tracking/salesmen", headers=admin_headers).json()
    with_mail = [x["id"] for x in sm if x["email"]]
    r = client.post("/api/tracking/email-report", headers=admin_headers, json={"kind": "schedule", "week": scr["week_ending"],
                                                                                "customer_id": cid, "salesman_ids": with_mail[:2]})
    assert r.status_code == 200 and r.json()["sent"] == len(with_mail[:2])


# ---------------------------------------------------------------- S2 (cboS2ID_AfterUpdate, frmEmployeeS2NotesEdit)
def test_s2_change_stamps_row_employee_and_adds_note(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    row = scr["rows"][0]
    s2 = client.get("/api/tracking/s2-list", headers=admin_headers).json()
    r = client.post(f"/api/tracking/{row['tracking_id']}/s2", headers=admin_headers, json={"s2_id": s2[0]["id"], "expected_version": row["version"]})
    assert r.status_code == 200, r.text
    nid = r.json()["note_id"]
    with Session(engine) as s:
        t = s.get(m.Tracking, row["tracking_id"])
        e = s.get(m.Employee, t.EmployeeID)
        n = s.get(m.EmployeeS2Note, nid)
        assert t.S2ID == s2[0]["id"] and t.S2IDUserName and t.S2IDTimestamp
        assert e.EmS2ID == s2[0]["id"] and e.EmS2IDUserName == t.S2IDUserName          # UPDATE tblEmployeeB
        assert n.EmployeeS2ID == s2[0]["id"] and n.EmployeeS2Note is None
    # clearing writes the 'Cleared S2.' note
    ver = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}", headers=admin_headers).json()
    v = next(x for x in ver["rows"] if x["tracking_id"] == row["tracking_id"])["version"]
    nid2 = client.post(f"/api/tracking/{row['tracking_id']}/s2", headers=admin_headers, json={"s2_id": None, "expected_version": v}).json()["note_id"]
    notes = client.get(f"/api/tracking/s2-notes/{row['employee_id']}", headers=admin_headers).json()
    assert [x["EmployeeS2NoteID"] for x in notes][-2:] == [nid, nid2] and notes[-1]["EmployeeS2Note"] == "Cleared S2."
    # editing a note stamps user/date; blank clears them
    assert client.put(f"/api/tracking/s2-notes/note/{nid}", headers=admin_headers, json={"note": "Spoke to him"}).status_code == 200
    n1 = next(x for x in client.get(f"/api/tracking/s2-notes/{row['employee_id']}", headers=admin_headers).json() if x["EmployeeS2NoteID"] == nid)
    assert n1["EmployeeS2Note"] == "Spoke to him" and n1["EmployeeS2NoteUserName"] and n1["EmployeeS2NoteTimestamp"]
    client.put(f"/api/tracking/s2-notes/note/{nid}", headers=admin_headers, json={"note": "   "})
    n1 = next(x for x in client.get(f"/api/tracking/s2-notes/{row['employee_id']}", headers=admin_headers).json() if x["EmployeeS2NoteID"] == nid)
    assert n1["EmployeeS2Note"] is None and n1["EmployeeS2NoteUserName"] is None
    assert client.post("/api/tracking/s2-notes/delete", headers=admin_headers, json={"ids": [nid, nid2]}).json()["deleted"] == 2


# ---------------------------------------------------------------- New Assignment (frmNewAssignment / CreateJobAssignment)
def test_new_assignment_follows_create_job_assignment(client, admin_headers, engine):
    week = _fri(63)
    aw, ay = access_week_year(week)
    with Session(engine) as s:
        p = next(p for p in s.query(m.Project).order_by(m.Project.ProjectID)
                 if p.customer and not p.customer.FutureSales and p.customer.CustStatusID != 2 and p.customer.CustContractWith_PayrollCoID != 8)
        pid, cid = p.ProjectID, p.CustomerID
        busy = {t.EmployeeID for t in s.query(m.Tracking).filter_by(AssignWeek=aw, AssignYear=ay)}
        epc = next(x for x in s.query(m.EmployeePayrollCoOnSite).order_by(m.EmployeePayrollCoOnSite.EmployeeID) if x.EmployeeID not in busy)
        eid, pco = epc.EmployeeID, epc.PayrollCoOnSiteID
        before_alerts = s.query(m.Alert).count()
    base = {"week": week.isoformat(), "customer_id": cid}
    assert client.post("/api/tracking/new-assignment", headers=admin_headers, json=base).json()["detail"] == "Please select a value for Active Job."
    assert client.post("/api/tracking/new-assignment", headers=admin_headers, json={**base, "project_id": pid}).json()["detail"] == "Please select a value for Start Date."
    r = client.post("/api/tracking/new-assignment", headers=admin_headers, json={**base, "project_id": pid, "start_day": 3})
    assert r.json()["detail"] == "Please use the Select Employees button to select some employees first."
    body = {**base, "project_id": pid, "start_day": 3, "employees": [{"employee_id": eid, "payroll_co_on_site_id": pco}], "confirm_no_wcc": True}
    r = client.post("/api/tracking/new-assignment", headers=admin_headers, json=body)
    assert r.status_code == 200 and r.json()["message"] == "The assignment was created.", r.text
    tid = r.json()["created"][0]
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        e = s.get(m.Employee, eid)
        assert (t.SatStatusFlagID, t.SunStatusFlagID, t.MonStatusFlagID, t.TueStatusFlagID) == (5, 5, 1, None)   # start Mon
        g = s.get(m.PullDownGrade, e.EmGradeID).PullDownGrade if e.EmGradeID else None
        assert t.Grade == g and t.GradeChange == g
        assert float(t.PayRate) == pytest.approx(float(e.BaseSalary) * (1.1 if s.get(m.Project, pid).ShiftDifferential else 1))
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one()   # CreateCustomerWeek
        assert cw.InvoiceNum and cw.CustomerWeekContractWith_PayrollCoID == s.get(m.Customer, cid).CustContractWith_PayrollCoID
        assert s.query(m.ProjectWeek).filter_by(ProjectID=pid, AssignWeek=aw, AssignYear=ay).count() == 1    # CreateProjectWeek
        assert s.get(m.Customer, cid).CustStatusID == 1
        a = s.query(m.Alert).order_by(m.Alert.AlertID.desc()).first()
        assert s.query(m.Alert).count() == before_alerts + 1 and a.Alert.startswith(f"Mon {week - timedelta(days=4):%m/%d/%Y} ")
        assert a.Alert.endswith(f" at {s.get(m.Project, pid).SiteName} for {s.get(m.Customer, cid).CustBusName}")


def test_new_assignment_customer_gates(client, admin_headers, engine):
    with Session(engine) as s:
        c = s.query(m.Customer).order_by(m.Customer.CustomerID).first()
        old = c.CustStatusID
        c.CustStatusID = 2
        s.commit()
        cid, name = c.CustomerID, c.CustBusName
    r = client.get(f"/api/tracking/new-assignment/check?customer_id={cid}", headers=admin_headers)
    assert r.status_code == 409 and r.json()["detail"] == f"{name} is set to 'InActive'.  Please talk to the owner of Mc Labor Sources, Inc. before attempting to make assignments."
    with Session(engine) as s:
        s.get(m.Customer, cid).CustStatusID = old
        s.commit()


# ---------------------------------------------------------------- Save View (tblDatasheetColumnInfo)
def test_saved_views_seed_restore_save_delete(client, admin_headers):
    base = "/api/tracking/views/frmTrackingEditHolding"
    views = [v["view"] for v in client.get(base, headers=admin_headers).json()]
    assert {"01 Tracking", "02 Hours", "03 Benefits", "05 Hours 2"} <= set(views) and len(views) == 22   # the office's 22 views
    cols = client.get(f"{base}/01 Tracking", headers=admin_headers).json()
    vis = [c for c in cols if not c["hidden"]]
    assert len(vis) == 52 and vis[0]["column"] == "txtPayrollCoOnSiteInitials" and vis[0]["label"] == "Payroll Co"
    # a new view: the 'Enter Note:' note is stored; saving again keeps it
    mine = [{**c, "width": c["width"] + 100 if c["column"] == "txtEmLastName" else c["width"]} for c in cols]
    r = client.put(f"{base}/Ray Test", headers=admin_headers, json={"columns": mine, "note": "for Ray"})
    assert r.status_code == 200 and r.json()["new"] is True
    again = client.put(f"{base}/Ray Test", headers=admin_headers, json={"columns": mine, "note": "ignored"}).json()
    assert again["new"] is False
    listed = {v["view"]: v["note"] for v in client.get(base, headers=admin_headers).json()}
    assert listed["Ray Test"] == "for Ray"
    got = {c["column"]: c for c in client.get(f"{base}/Ray Test", headers=admin_headers).json()}
    assert got["txtEmLastName"]["width"] == next(c["width"] for c in cols if c["column"] == "txtEmLastName") + 100
    assert client.delete(f"{base}/Ray Test", headers=admin_headers).json()["deleted"] == len(cols)
    assert client.get(f"{base}/Ray Test", headers=admin_headers).status_code == 404
    assert client.get("/api/tracking/views/frmSomethingElse", headers=admin_headers).status_code == 404


# ---------------------------------------------------------------- frmAssignedEmployeeSearch (3 This Week modes)
def test_assigned_search_job_app_problems_rows(client, admin_headers, engine):
    rows = client.get("/api/tracking/assigned-search?mode=job_app", headers=admin_headers).json()["rows"]
    with Session(engine) as s:
        epcs = s.query(m.EmployeePayrollCoOnSite).all()
        latest = {}
        for t in s.query(m.Tracking).order_by(m.Tracking.WeekEndingDate, m.Tracking.TrackingID):
            latest[(t.EmployeeID, t.PayrollCoOnSiteID)] = t
        have_cw = {(c.CustomerID, c.AssignWeek, c.AssignYear) for c in s.query(m.CustomerWeek)}
        expected = {f"{x.EmployeeID}-{x.PayrollCoOnSiteID}" for x in epcs
                    if (x.EmployeeID, x.PayrollCoOnSiteID) in latest
                    and (latest[(x.EmployeeID, x.PayrollCoOnSiteID)].CustomerID, latest[(x.EmployeeID, x.PayrollCoOnSiteID)].AssignWeek,
                         latest[(x.EmployeeID, x.PayrollCoOnSiteID)].AssignYear) in have_cw}
        assert {r["key"] for r in rows} == expected
        r0 = rows[0]
        t = latest[(r0["EmployeeID"], r0["PayrollCoOnSiteID"])]
        assert r0["WeekEndingDate"] == t.WeekEndingDate.isoformat() and r0["FilterID"] == next(
            x.EmployeePayrollCoOnSiteJobApplicationStatusID for x in epcs if f"{x.EmployeeID}-{x.PayrollCoOnSiteID}" == r0["key"])
        assert r0["Description"] == f"{r0['EmLastName']}, {r0['CustomerBusName']}, {r0['SiteName']}, {r0['Salesman']}"
    mls = client.get("/api/tracking/assigned-search?mode=mls", headers=admin_headers).json()["rows"]
    with Session(engine) as s:
        assigned = s.query(m.PullDownEmployeeStatus).filter_by(PullDownEmployeeStatus="On Assignment").one().PullDownEmployeeStatusID
    assert all(r["EmEmployeeStatusID"] == assigned for r in mls) and {r["key"] for r in mls} <= {r["key"] for r in rows}
    html = client.get("/api/tracking/assigned-search/mls-report?keys=" + ",".join(r["key"] for r in mls[:3]), headers=admin_headers).text
    assert "MLS Job App Problems" in html and len(_cells(html, "EmLastName")) == len(mls[:3])


def test_assigned_search_tsheets_rows(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    wk = scr["week_ending"]
    r = client.get(f"/api/tracking/assigned-search?mode=tsheets&start={wk}&end={wk}", headers=admin_headers).json()["rows"]
    assert r and all(x["WeekEndingDate"] == wk for x in r)
    with Session(engine) as s:
        for x in r:
            t = s.get(m.Tracking, x["TrackingID"])
            assert s.get(m.Project, t.ProjectID).ExpenseTypeID is None
            assert x["FilterID"] == (0 if t.HLinkTimesheet is None and t.HLinkTimesheetColor is None else -1)
            same = [y for y in r if y["EmployeeID"] == x["EmployeeID"] and y["WeekEndingDate"] == x["WeekEndingDate"]]
            assert x["EmployeeWeekTotalHours"] == pytest.approx(sum(y["TotalHours"] or 0 for y in same))
            assert x["MultipleEntries"] == (len([y for y in r if y["EmployeeID"] == x["EmployeeID"]]) > 1)
            assert x["JobApplicationStatusDesc"] != "SUB"
    assert client.get("/api/tracking/assigned-search?mode=tsheets", headers=admin_headers).json()["detail"] == \
        "Please enter dates for both Start Week Ending and End Week Ending."


def _tsheet_rows(client, admin_headers):
    wk = client.get("/api/tracking/edit-screen", headers=admin_headers).json()["week_ending"]
    return wk, client.get(f"/api/tracking/assigned-search?mode=tsheets&start={wk}&end={wk}", headers=admin_headers).json()


def test_assigned_live_check_and_hl(client, admin_headers, engine):
    wk, d = _tsheet_rows(client, admin_headers)
    assert d["payroll_cos"][0]["initials"] == "<Payroll Co>" and d["time_texts"]
    r = next(x for x in d["rows"] if x["SendLiveCheck"] is None)
    res = client.post("/api/tracking/assigned-search/live-check?send=true", json={"tracking_ids": [r["TrackingID"]]}, headers=admin_headers).json()
    assert res["message"] == "Send Live Check has been set for 1 employee."
    with Session(engine) as s:
        t = s.get(m.Tracking, r["TrackingID"])
        same = s.query(m.Tracking).filter_by(EmployeeID=t.EmployeeID, AssignWeek=t.AssignWeek, AssignYear=t.AssignYear).all()
        assert all(x.SendLiveCheckColor == "Red" for x in same)
        adj = s.query(m.PayrollAdjustment).filter_by(EmployeeID=t.EmployeeID, PayrollAdjustmentNote="Send Live Check").all()
        assert len(adj) == 1 and float(adj[0].PayrollAdjustmentAmount) == 0
    again = client.post("/api/tracking/assigned-search/live-check?send=true", json={"tracking_ids": [r["TrackingID"]]}, headers=admin_headers)
    assert again.status_code == 422 and "Only employees without a Send Live Check" in again.json()["detail"]
    res = client.post("/api/tracking/assigned-search/live-check?send=false", json={"tracking_ids": [r["TrackingID"]]}, headers=admin_headers).json()
    assert res["message"] == "Send Live Check has been removed for 1 employee."
    with Session(engine) as s:
        t = s.get(m.Tracking, r["TrackingID"])
        assert t.SendLiveCheckColor is None
        assert not s.query(m.PayrollAdjustment).filter_by(EmployeeID=t.EmployeeID, PayrollAdjustmentNote="Send Live Check").all()
    res = client.post("/api/tracking/assigned-search/hl-color", json={"tracking_id": r["TrackingID"], "field": "HLinkTimesheetCV", "color": "Green"},
                      headers=admin_headers).json()
    assert res == {"auto_text": False}
    res = client.post("/api/tracking/assigned-search/hl-color", json={"tracking_id": r["TrackingID"], "field": "HLinkTimesheet", "color": "Yellow"},
                      headers=admin_headers).json()
    assert res == {"auto_text": True}
    with Session(engine) as s:
        t = s.get(m.Tracking, r["TrackingID"])
        assert (t.HLinkTimesheetColor, t.HLinkTimesheetColorCV) == ("Yellow", "Green")
        t.HLinkTimesheet = "file://timesheet.pdf"
        s.commit()
    client.post("/api/tracking/assigned-search/clear-hl", json={"tracking_id": r["TrackingID"], "field": "HLinkTimesheet"}, headers=admin_headers)
    with Session(engine) as s:
        assert s.get(m.Tracking, r["TrackingID"]).HLinkTimesheet is None


def test_assigned_texts(client, admin_headers, engine, monkeypatch):
    from app import mailer

    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None: sent.append((rec, sub, body, sender)))
    wk, d = _tsheet_rows(client, admin_headers)
    ids = [x["TrackingID"] for x in d["rows"][:3]]
    with Session(engine) as s:
        for i, tid in enumerate(ids):
            t = s.get(m.Tracking, tid)
            t.employee.TextMsgAddress = f"555000{i}@txt.example.invalid"
            t.employee.EmUseTextA = i != 1
            t.customer.UseTextA = True
            t.TimeTextSummary = None
            t.TimeTextUserDate = None
        s.commit()
    assert client.post("/api/tracking/assigned-search/send-text?freehand=true", json={"tracking_ids": ids}, headers=admin_headers).json()["detail"] \
        == "Please enter a text message to send."
    res = client.post("/api/tracking/assigned-search/send-text?freehand=true", json={"tracking_ids": ids, "freehand": "Hello"}, headers=admin_headers).json()
    assert res["message"] == "3 texts were sent." and sent[0][3] == "office@example.invalid" and sent[0][2] == "Hello"
    sent.clear()
    tt = d["time_texts"][0]
    res = client.post("/api/tracking/assigned-search/send-text?freehand=false", json={"tracking_ids": ids, "time_text_id": tt["id"]},
                      headers=admin_headers).json()
    assert res["needs_confirm"] and "do not allow time text messages" in res["prompt"] and res["prompt"].endswith("Continue?")
    res = client.post("/api/tracking/assigned-search/send-text?freehand=false", json={"tracking_ids": ids, "time_text_id": tt["id"], "confirm": True},
                      headers=admin_headers).json()
    assert res["message"] == "2 texts were sent." and res["title"] == f"Hours/Timesheet Text {tt['sort']}"
    with Session(engine) as s:
        t = s.get(m.Tracking, ids[0])
        assert t.TimeTextSummary == str(tt["sort"]) and t.TimeTextUserDate.startswith(f"{tt['sort']} ")
        assert s.get(m.Tracking, ids[1]).TimeTextSummary is None
    res = client.post("/api/tracking/assigned-search/auto-text", json={"tracking_id": ids[0]}, headers=admin_headers).json()
    assert res["needs_confirm"] and res["prompt"].startswith("Send a timesheet text to ")
    res = client.post("/api/tracking/assigned-search/auto-text", json={"tracking_id": ids[0], "confirm": True}, headers=admin_headers).json()
    assert res == {"title": "Auto HL Text 8", "message": "Text was sent."}
    with Session(engine) as s:
        t = s.get(m.Tracking, ids[0])
        assert t.TimeTextSummary == f"{tt['sort']},8" and t.AutoTextUserName2
    res = client.post("/api/tracking/assigned-search/auto-text", json={"tracking_id": ids[1], "confirm": True}, headers=admin_headers).json()
    assert res["message"].endswith("does not allow timesheet hyperlink texts.")


def test_assigned_salesman_reports(client, admin_headers, engine, monkeypatch):
    from app import mailer

    wk, d = _tsheet_rows(client, admin_headers)
    assert client.post("/api/tracking/assigned-search/email-salesman", json={"report": "hours", "start": wk, "end": wk},
                       headers=admin_headers).json()["detail"] == "Please select a Salesperson."
    sm = d["salesmen"][0]
    html = client.post("/api/tracking/assigned-search/email-salesman",
                       json={"report": "tsheets", "salesman_id": sm["id"], "start": wk, "end": wk, "preview": True}, headers=admin_headers).text
    expect = [x for x in d["rows"] if x["SalesmanID"] == sm["id"] and x["FilterID"] == 0]
    assert "All Timesheets Not In for week ending" in html and len(_cells(html, "SatHours")) >= len(expect)
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None: sent.append((rec, sub, attachment)))
    with Session(engine) as s:
        s.get(m.PullDownSalesman, sm["id"]).PullDownSalesmanEmail = "sales@example.invalid"
        s.commit()
    res = client.post("/api/tracking/assigned-search/email-salesman", json={"report": "hours", "salesman_id": sm["id"], "start": wk, "end": wk},
                      headers=admin_headers).json()
    assert res["message"] == "Email was sent." and sent[0][0] == ["sales@example.invalid"] and sent[0][1] == "All Hours Not In Report"
    assert sent[0][2][0] == "All Hours Not In.PDF" and sent[0][2][1][:5] == b"%PDF-"


def test_unformatted_datetime_is_general_date():
    from app.access_reports import access_format
    assert access_format(datetime(2026, 12, 8, 12, 50, 20, 884064), None) == "12/8/2026 12:50:20 PM"
    assert access_format(datetime(2026, 12, 8), None) == "12/8/2026"


# ---------------------------------------------------------------- frmContractReportSearch
def test_contract_report_rows_and_alarms(client, admin_headers, engine):
    wk = client.get("/api/tracking/edit-screen", headers=admin_headers).json()["week_ending"]
    aw, ay = access_week_year(date.fromisoformat(wk))
    with Session(engine) as s:
        expected = {cw.CustomerID for cw in s.query(m.CustomerWeek).filter_by(AssignWeek=aw, AssignYear=ay) if cw.CustomerID != 1277}
        cid = sorted(expected)[0]
        c = s.get(m.Customer, cid)
        c.CustContractWith_PayrollCoID = 1            # MLS in the office ID list
        c.WCxDateMLS = date.today() + timedelta(days=30)
        c.GLxDateMLS = date.today() + timedelta(days=30)
        c.HLinkWCxDateMLS = "wc#https://x.example.invalid/wc.pdf#"
        c.HLinkGLxDateMLS = "gl#https://x.example.invalid/gl.pdf#"
        c.HLinkSalesContractMLS = "c#https://x.example.invalid/c.pdf#"
        s.commit()
    rows = client.get(f"/api/tracking/contract-report?week={wk}", headers=admin_headers).json()["rows"]
    assert {r["CustomerID"] for r in rows} == expected
    r = next(x for x in rows if x["CustomerID"] == cid)
    assert r["MLSAlarm"] is False and r["AnyAlarm"] is False
    with Session(engine) as s:
        s.get(m.Customer, cid).GLxDateMLS = date.today() - timedelta(days=1)     # expired GL -> alarm
        s.commit()
    r = next(x for x in client.get(f"/api/tracking/contract-report?week={wk}", headers=admin_headers).json()["rows"] if x["CustomerID"] == cid)
    assert r["MLSAlarm"] is True and r["AnyAlarm"] is True and r["GSAlarm"] is False
    with Session(engine) as s:
        s.get(m.Customer, cid).GLxDateMLS = date.today() + timedelta(days=5)
        s.get(m.Customer, cid).HLinkSalesContractMLS = None                       # missing contract link -> alarm
        s.commit()
    r = next(x for x in client.get(f"/api/tracking/contract-report?week={wk}", headers=admin_headers).json()["rows"] if x["CustomerID"] == cid)
    assert r["MLSAlarm"] is True
    res = client.post("/api/tracking/contract-report/open", json={"week": wk, "customer_ids": [cid]}, headers=admin_headers).json()["results"]
    with Session(engine) as s:
        ini = s.get(m.PullDownContractWithPayrollCo, 1).PullDownContractWith_PayrollCoInitials
    if ini == "MLS":
        assert res[0]["link"] is None and res[0]["message"].startswith("There is not a MLS contract link in the customer profile for ")


def test_contract_field_names():
    from app.contract_report import contract_field
    assert contract_field("GS") == "HLinkSalesContract" and contract_field("T&R") == "HLinkSalesContractT_R"
    assert contract_field("IPG") == "HLinkSalesContractIPG"


def test_time_texts_are_the_office_templates(client, admin_headers, engine, monkeypatch):
    import json
    from pathlib import Path
    from app import mailer

    office = json.loads((Path(__file__).parent.parent / "app" / "_data" / "time_texts.json").read_text(encoding="utf-8"))["rows"]
    with Session(engine) as s:
        seeded = {t.PullDownTimeTextID: (t.PullDownTimeText, t.PullDownTimeTextSort) for t in s.query(m.PullDownTimeText)}
    assert seeded == {r["PullDownTimeTextID"]: (r["PullDownTimeText"], r["PullDownTimeTextSort"]) for r in office}
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None: sent.append(body))
    wk, d = _tsheet_rows(client, admin_headers)
    x = d["rows"][0]
    with Session(engine) as s:
        t = s.get(m.Tracking, x["TrackingID"])
        t.employee.TextMsgAddress, t.employee.EmUseTextA, t.customer.UseTextA = "5550001@txt.example.invalid", True, True
        t.RegularHours, t.OvertimeHours = 40, 2.5
        first, cust, job = t.employee.EmFirstName, t.customer.CustBusName, t.project.SiteName
        s.commit()
    client.post("/api/tracking/assigned-search/auto-text", json={"tracking_id": x["TrackingID"], "confirm": True}, headers=admin_headers)
    assert sent[-1] == (f"{first}, we have received your Time Sheet.  Our records show that you worked 40 regular and 2.5 O/T "
                        f"for {cust} on the {job} job. Thank you.")


# ---------------------------------------------------------------- frmSchedulesSent / frmVerifySent / frmInvoicesSent
def _sent_week(client, admin_headers):
    return client.get("/api/tracking/edit-screen", headers=admin_headers).json()["week_ending"]


def _give_contact(engine, cid, title_id, email):
    with Session(engine) as s:
        s.add(m.CustomerContact(CustomerID=cid, CustomerContactPriority=9, CustomerContactFName="Pat", CustomerContactLName="Contact",
                                CustomerContactTitleID=title_id, CustomerContactEmail=email))
        s.commit()


def test_sent_forms_rows(client, admin_headers, engine):
    wk = _sent_week(client, admin_headers)
    aw, ay = access_week_year(date.fromisoformat(wk))
    with Session(engine) as s:
        weeks = {cw.CustomerID for cw in s.query(m.CustomerWeek).filter_by(AssignWeek=aw, AssignYear=ay)}
        non_ph = {t.CustomerID for t in s.query(m.Tracking).filter_by(AssignWeek=aw, AssignYear=ay) if not t.Placeholder}
    sch = client.get(f"/api/tracking/sent/schedules?week={wk}", headers=admin_headers).json()["rows"]
    assert {r["CustomerID"] for r in sch} == weeks & non_ph and [r["CustBusName"] for r in sch] == sorted(r["CustBusName"] for r in sch)
    ver = client.get(f"/api/tracking/sent/verify?week={wk}", headers=admin_headers).json()["rows"]
    inv = client.get(f"/api/tracking/sent/invoices?week={wk}", headers=admin_headers).json()["rows"]
    assert {r["CustomerID"] for r in ver} == weeks == {r["CustomerID"] for r in inv}
    for r in inv:
        assert sum(1 for k in ("NotReady", "Ready") if r[k]) <= 1


def test_invoices_ready_and_email(client, admin_headers, engine, monkeypatch):
    from app import mailer
    from app import sent_forms as sf

    wk = _sent_week(client, admin_headers)
    aw, ay = access_week_year(date.fromisoformat(wk))
    with Session(engine) as s:
        for cw in s.query(m.CustomerWeek).filter_by(AssignWeek=aw, AssignYear=ay):
            cw.ReadyToInvoice, cw.InvoiceSent = False, False
        s.commit()
    assert client.post("/api/tracking/sent/invoices/email", json={"week": wk}, headers=admin_headers).json()["message"] \
        == "There are no invoices that are ready to send."
    inv = client.get(f"/api/tracking/sent/invoices?week={wk}", headers=admin_headers).json()["rows"]
    cid = inv[0]["CustomerID"]
    assert client.post("/api/tracking/sent/invoices/ready", json={"week": wk, "customer_id": cid, "ready": True}, headers=admin_headers).json() \
        == {"ReadyToInvoice": True}
    with Session(engine) as s:
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one()
        assert cw.ReadyToInvoiceUserName and cw.ReadyToInvoiceTimestamp
        for x in s.query(m.CustomerContact).filter_by(CustomerID=cid, CustomerContactTitleID=17):
            x.CustomerContactEmail = None
        s.commit()
    r = client.post("/api/tracking/sent/invoices/email", json={"week": wk}, headers=admin_headers).json()
    assert r["needs_confirm"] == "contacts" and "do not have an Invoices contact" in r["prompt"]
    _give_contact(engine, cid, 17, "ap@example.invalid")
    r = client.post("/api/tracking/sent/invoices/email", json={"week": wk}, headers=admin_headers).json()
    assert r.get("needs_date_time") and r["title"] == "Invoice Due Date and Time"
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None: sent.append((rec, sub, attachment, html, sender)))
    r = client.post("/api/tracking/sent/invoices/email", json={"week": wk, "due_date": wk, "due_time": "3:00 PM", "confirm_missing_files": True},
                    headers=admin_headers).json()
    assert r["message"] == f"{len(sent)} of {len(sent)} emails were sent." and sent
    we = date.fromisoformat(wk)
    rec, sub, att, html, sender = sent[0]
    assert rec == ["ap@example.invalid"] and sub.endswith(f", Invoice for Week Ending {we.month}/{we.day}/{we.year}")
    assert att[0] == f"Invoice Week Ending {we.month}-{we.day}-{we.year}.PDF" and att[1][:5] == b"%PDF-"
    assert "Please find your invoice attached." in html and "3:00 PM" in html and sender == "office@example.invalid"
    with Session(engine) as s:
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one()
        assert cw.InvoiceSent and not cw.ReadyToInvoice and cw.InvoiceSentUserName
        assert float(cw.InvoiceTotal) == pytest.approx(sf.calc_invoice_total(s, cid, ay, aw)) and cw.OpenBalance == cw.InvoiceTotal
    # a sent invoice cannot be flagged again
    assert client.post("/api/tracking/sent/invoices/ready", json={"week": wk, "customer_id": cid, "ready": True}, headers=admin_headers).json() \
        == {"ReadyToInvoice": False}


def test_schedules_and_verify_email(client, admin_headers, engine, monkeypatch):
    from app import mailer

    wk = _sent_week(client, admin_headers)
    aw, ay = access_week_year(date.fromisoformat(wk))
    sch = client.get(f"/api/tracking/sent/schedules?week={wk}", headers=admin_headers).json()["rows"]
    cid = sch[0]["CustomerID"]
    assert client.post("/api/tracking/sent/schedules/email", json={"week": wk, "customer_ids": []}, headers=admin_headers).json()["message"] \
        == "There are no schedules selected to be sent."
    _give_contact(engine, cid, 8, "manpower@example.invalid")
    _give_contact(engine, cid, 18, "verify@example.invalid")
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None: sent.append((rec, sub, attachment, html, sender)))
    r = client.post("/api/tracking/sent/schedules/email", json={"week": wk, "customer_ids": [cid], "notes": "Hard hats"}, headers=admin_headers).json()
    assert r["message"].endswith("emails were sent.") and r["sent"] >= 1
    assert any(x[0] == ["manpower@example.invalid"] for x in sent) and all(x[2][1][:5] == b"%PDF-" for x in sent)
    with Session(engine) as s:
        assert s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one().ScheduleSentTimestamp is not None
    sent.clear()
    with Session(engine) as s:
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one()
        cw.VerifySentUserName1 = cw.VerifySentUserName2 = cw.VerifySentUserName3 = None
        s.commit()
    body = {"week": wk, "customer_ids": [cid], "notes": "Call us", "due_date": wk, "due_time": "10:00 AM",
            "confirm_missing_contacts": True, "confirm_missing_files": True}
    for slot in (1, 2):
        r = client.post("/api/tracking/sent/verify/email", json=body, headers=admin_headers).json()
        assert r["title"] == "Email Verify to Selected Customers" and r["sent"] >= 1
        with Session(engine) as s:
            cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).one()
            assert getattr(cw, f"VerifySentUserName{slot}") and (slot == 2 or cw.VerifySentUserName2 is None)
    assert sent[0][1] == "Please verify hours asap" and "verify@example.invalid" in sent[0][0] and sent[0][4] == "office@example.invalid"
    assert sent[0][2][0].startswith("Verify Work Hours ") and sent[0][2][1][:5] == b"%PDF-"


# ---------------------------------------------------------------- frmEmployeesOnSitePerWeekSearch
def test_onsite_search_matches_the_office_queries(client, admin_headers, engine):
    wk = client.get("/api/tracking/edit-screen", headers=admin_headers).json()["week_ending"]
    start = (date.fromisoformat(wk) - timedelta(days=14)).isoformat()
    assert client.get(f"/api/tracking/onsite-search?start={wk}&end={start}", headers=admin_headers).json()["detail"] == \
        "Please enter a value for End Week Ending Friday that is greater than or equal to Start Week Ending Friday."
    d = client.get(f"/api/tracking/onsite-search?start={start}&end={wk}", headers=admin_headers).json()
    rows, counts = d["rows"], d["counts"]
    with Session(engine) as s:
        best = {}
        for t in s.query(m.Tracking).filter(m.Tracking.WeekEndingDate >= date.fromisoformat(start), m.Tracking.WeekEndingDate <= date.fromisoformat(wk)):
            if t.Placeholder:
                continue
            k = (t.WeekEndingDate, t.PayrollCoOnSiteID, t.EmployeeID)
            best[k] = max(best.get(k, 0), t.TrackingID)
        assert {r["TrackingID"] for r in rows} <= set(best.values()) and len(rows) > 0
        r = rows[0]
        ts = [t for t in s.query(m.Tracking).filter_by(EmployeeID=r["EmployeeID"]) if t.ExpenseTypeID is None]
        assert r["MinOfWeekEndingDate"] == min(t.WeekEndingDate for t in ts).isoformat()[:10]
        assert r["TotalHoursWorked"] == pytest.approx(sum(float(t.TotalHours) for t in ts if (t.TotalHours or 0) > 0))
    for c in counts:
        mine = [x for x in rows if x["WeekEndingDate"] == c["WeekEndingDate"]]
        assert c["CountTotal"] == len(mine) and (c["CountSUB"] or 0) == len([x for x in mine if x["JobApplicationStatusDesc"] == "SUB"])
    assert d["years"] and d["years"][0]["year"] >= d["years"][-1]["year"]


# ---------------------------------------------------------------- frmTransferEmployee
def test_transfer_employee_workflow(client, admin_headers, engine):
    wk = _fri(64).isoformat()
    we = date.fromisoformat(wk)
    aw, ay = access_week_year(we)
    with Session(engine) as s:
        projects = s.query(m.Project).filter(m.Project.ExpenseTypeID.is_(None)).all()
        from_p = projects[0]
        to_p = next(p for p in projects if p.CustomerID != from_p.CustomerID)
        e = s.query(m.Employee).first()
        assigned = s.query(m.PullDownEmployeeStatus).filter_by(PullDownEmployeeStatus="On Assignment").one().PullDownEmployeeStatusID
        e.EmEmployeeStatusID = assigned
        pco = s.query(m.PullDownPayrollCoOnSite).first().PullDownPayrollCoOnSiteID
        s.add(m.CustomerWeek(CustomerID=from_p.CustomerID, AssignWeek=aw, AssignYear=ay, WeekEndingDate=datetime.combine(we, datetime.min.time())))
        old = m.Tracking(CustomerID=from_p.CustomerID, ProjectID=from_p.ProjectID, EmployeeID=e.EmployeeID, PayrollCoOnSiteID=pco,
                         AssignWeek=aw, AssignYear=ay, WeekEndingDate=we, SatStatusFlagID=1)
        s.add(old)
        s.commit()
        ids = dict(fc=from_p.CustomerID, fp=from_p.ProjectID, tc=to_p.CustomerID, tp=to_p.ProjectID, e=e.EmployeeID, pco=pco, old=old.TrackingID)
    cand = client.get(f"/api/tracking/transfer/candidates?week={wk}&customer_id={ids['fc']}&project_id={ids['fp']}", headers=admin_headers).json()
    assert [c["EmployeeID"] for c in cand] == [ids["e"]]
    base = {"week": wk, "from_customer_id": ids["fc"], "from_project_id": ids["fp"]}
    assert client.post("/api/tracking/transfer", json=base, headers=admin_headers).json()["detail"] == "Please select a value for End Date."
    base["end_day"] = 3   # Mon
    assert client.post("/api/tracking/transfer", json=base, headers=admin_headers).json()["detail"] == \
        "Please use the Select Employees button to select some employees first."
    base["employees"] = [{"employee_id": ids["e"], "payroll_co_on_site_id": ids["pco"]}]
    base["to_customer_id"] = ids["tc"]
    assert client.post("/api/tracking/transfer", json=base, headers=admin_headers).json()["detail"] == "Please select a value for Active Job."
    base.update(to_project_id=ids["tp"], start_day=4)   # Tue
    r = client.post("/api/tracking/transfer", json=base, headers=admin_headers).json()
    assert r["message"] == "The employees were transferred." and len(r["created"]) == 1
    with Session(engine) as s:
        old = s.get(m.Tracking, ids["old"])
        assert (old.MonStatusFlagID, old.TueStatusFlagID, old.FriStatusFlagID, old.SatStatusFlagID) == (8, 5, 5, 1)
        new = s.get(m.Tracking, r["created"][0])
        assert (new.CustomerID, new.ProjectID, new.SatStatusFlagID, new.MonStatusFlagID, new.TueStatusFlagID, new.WedStatusFlagID) == \
            (ids["tc"], ids["tp"], 5, 5, 1, None)
        assert s.get(m.Customer, ids["tc"]).CustStatusID == 1
        assert s.query(m.CustomerWeek).filter_by(CustomerID=ids["tc"], AssignWeek=aw, AssignYear=ay).count() == 1
        alerts = [a.Alert for a in s.query(m.Alert).order_by(m.Alert.AlertID.desc()).limit(2)]
        assert any(a.startswith(f"Mon {we - timedelta(days=4):%m/%d/%Y} ") for a in alerts)
        assert any(a.startswith(f"Tue {we - timedelta(days=3):%m/%d/%Y} ") for a in alerts)


# ---------------------------------------------------------------- missing timesheet hours (T Sheets HL / All Hours Not In)
def test_hours_not_in_rows_report_and_email(client, admin_headers, engine, monkeypatch):
    from app import mailer

    wk, d = _tsheet_rows(client, admin_headers)
    sm_id = next(x["SalesmanID"] for x in d["rows"] if x["SalesmanID"] is not None)
    mine = [x for x in d["rows"] if x["SalesmanID"] == sm_id][:2]
    with Session(engine) as s:
        for x in mine:              # the employee has not sent in any hours this week, and no timesheet link
            t = s.get(m.Tracking, x["TrackingID"])
            for day in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
                setattr(t, f"{day}Hours", None)
            t.RegularHours = t.OvertimeHours = t.TotalHours = 0     # DoCalculations: Nz(day hours) sums to 0
            t.HLinkTimesheet = t.HLinkTimesheetColor = None
        s.get(m.PullDownSalesman, sm_id).PullDownSalesmanEmail = "sales@example.invalid"
        s.commit()
    rows = client.get(f"/api/tracking/assigned-search?mode=tsheets&start={wk}&end={wk}", headers=admin_headers).json()["rows"]
    missing = {x["TrackingID"] for x in rows if all(x[f"{dd}Hours"] is None for dd in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"))}
    assert {x["TrackingID"] for x in mine} <= missing                                   # fraViewsTSheetsLinked 1 = All Hours Not In
    for x in rows:
        if x["TrackingID"] in {y["TrackingID"] for y in mine}:
            assert x["FilterID"] == 0 and x["EmployeeWeekTotalHours"] == sum(y["TotalHours"] or 0 for y in rows if y["EmployeeID"] == x["EmployeeID"])
    html = client.post("/api/tracking/assigned-search/email-salesman", json={"report": "hours", "salesman_id": sm_id, "start": wk, "end": wk,
                                                                            "preview": True}, headers=admin_headers).text
    names = _cells(html, "txtEmFullName")
    for x in mine:                                                                    # each missing employee is on All Hours Not In
        assert any((x["EmFirstName"] or "") in n and (x["EmLastName"] or "") in n for n in names)
    assert len(names) == len([x for x in rows if x["SalesmanID"] == sm_id and x["TrackingID"] in missing])
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None: sent.append((rec, sub, attachment)))
    r = client.post("/api/tracking/assigned-search/email-salesman", json={"report": "hours", "salesman_id": sm_id, "start": wk, "end": wk},
                    headers=admin_headers).json()
    assert r["rows"] >= len(mine) and sent[0][0] == ["sales@example.invalid"] and sent[0][2][0] == "All Hours Not In.PDF"


# ---------------------------------------------------------------- frmEmployeeAssignmentSearch / frmTrackingAddFutureAssignments
def test_employee_assignment_search_and_assign_checks(client, admin_headers, engine):
    from app import employee_assignment_search as eas

    all_rows = client.get("/api/tracking/employee-assignment-search?status_mode=1", headers=admin_headers).json()["rows"]
    av = client.get("/api/tracking/employee-assignment-search?status_mode=2", headers=admin_headers).json()["rows"]
    with Session(engine) as s:
        keep = {v for v in eas.office_status_ids(s).values() if v}
        n_emp = s.query(m.Employee).count()
    assert av and all(r["EmEmployeeStatusID"] in keep for r in av) and len(all_rows) >= n_emp > 0
    assert len({r["EmployeeID"] for r in all_rows}) == n_emp                       # LEFT JOIN: every employee profile appears
    with Session(engine) as s:
        c = s.query(m.Customer).filter(m.Customer.CustContractWith_PayrollCoID.is_not(None)).first()
        allowed = {x.PullDownPayrollCoOnSiteID for x in s.query(m.PullDownContractWithPayrollCoOnSite)
                   .filter_by(PullDownContractWith_PayrollCoID=c.CustContractWith_PayrollCoID)}
        proj = s.query(m.Project).filter_by(CustomerID=c.CustomerID).first()
        cid, pid = c.CustomerID, proj.ProjectID
    good = [r for r in all_rows if r["PayrollCoOnSiteID"] in allowed]
    bad = [r for r in all_rows if r["PayrollCoOnSiteID"] is not None and r["PayrollCoOnSiteID"] not in allowed]
    r = client.post("/api/tracking/employee-assignment-search/check", json={"customer_id": cid, "project_id": pid, "keys": []}, headers=admin_headers).json()
    assert r["message"] == "Please click the Assign column for the employees that you wish to select." and r["caption"] == "0 employees are selected"
    dup = [x for x in all_rows if sum(1 for y in all_rows if y["EmployeeID"] == x["EmployeeID"]) > 1]
    if dup:
        same = [y["key"] for y in all_rows if y["EmployeeID"] == dup[0]["EmployeeID"]][:2]
        r = client.post("/api/tracking/employee-assignment-search/check", json={"customer_id": cid, "project_id": pid, "keys": same, "status_mode": 1},
                        headers=admin_headers).json()
        assert r["message"].startswith("You have selected these employees more than once:")
    if bad:
        r = client.post("/api/tracking/employee-assignment-search/check", json={"customer_id": cid, "project_id": pid, "keys": [bad[0]["key"]], "status_mode": 1},
                        headers=admin_headers).json()
        assert r["message"].startswith("Cannot continue.  The following employees have a Payroll Co that does not match the customer:")
    g = good[0]
    with Session(engine) as s:
        x = s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=g["EmployeeID"], PayrollCoOnSiteID=g["PayrollCoOnSiteID"]).first()
        x.EmployeePayrollCoOnSiteJobApplicationStatusID = 3                 # not one of 7, 16, 22, 37, 45
        s.commit()
    r = client.post("/api/tracking/employee-assignment-search/check", json={"customer_id": cid, "project_id": pid, "keys": [g["key"]], "status_mode": 1},
                    headers=admin_headers).json()
    assert r["title"] == "Employee Issues" and "Job App Status that is not 02 STP, 03 RTG, 04 STP-OA, or 06 SUB" in r["issues"]
    assert r["confirm"] == "1 employees have been selected.  Continue?" and r["caption"] == "1 employee(s) are selected"
    with Session(engine) as s:
        s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=g["EmployeeID"], PayrollCoOnSiteID=g["PayrollCoOnSiteID"]).first() \
            .EmployeePayrollCoOnSiteJobApplicationStatusID = 7
        s.get(m.Employee, g["EmployeeID"]).EmEmployeeStatusID = eas.office_status_ids(s)[16]
        s.commit()
    r = client.post("/api/tracking/employee-assignment-search/check", json={"customer_id": cid, "project_id": pid, "keys": [g["key"]], "status_mode": 1},
                    headers=admin_headers).json()
    assert "issues" not in r and r["confirm"] == "1 employees have been selected.  Continue?"


def test_new_assignment_per_diem_and_future_assignments(client, admin_headers, engine):
    wk = _fri(66)
    aw, ay = access_week_year(wk)
    with Session(engine) as s:
        c = s.query(m.Customer).filter(m.Customer.CustContractWith_PayrollCoID.is_not(None), m.Customer.CustStatusID != 2,
                                       m.Customer.FutureSales.is_not(True)).first()
        p = s.query(m.Project).filter_by(CustomerID=c.CustomerID).first()
        p.ExpenseTypeID, p.IgnoreAutoWCCPerDiemRate = 1, False          # a per diem job
        st = s.query(m.PullDownState).filter_by(PullDownState=p.SiteState).first()
        if p.ProjectWCCID is None:
            p.ProjectWCCID = s.query(m.PullDownWCC).first().PullDownWCCID
        s.add(m.WccRate(WCCID=p.ProjectWCCID, WccRateType="Tracking", WccStateID=st.PullDownStateID if st else None,
                        WccContractWith_PayrollCoID=c.CustContractWith_PayrollCoID, WccCoExpPerDiemPerHr=12.5))
        e = s.query(m.Employee).first()
        pco = s.query(m.PullDownContractWithPayrollCoOnSite).filter_by(PullDownContractWith_PayrollCoID=c.CustContractWith_PayrollCoID).first()
        for w in (66, 67, 68):                                           # unlocked future customer weeks
            fw = _fri(w)
            faw, fay = access_week_year(fw)
            if not s.query(m.CustomerWeek).filter_by(CustomerID=c.CustomerID, AssignWeek=faw, AssignYear=fay).first():
                s.add(m.CustomerWeek(CustomerID=c.CustomerID, AssignWeek=faw, AssignYear=fay, WeekEndingDate=datetime.combine(fw, datetime.min.time()),
                                     CustomerWeekContractWith_PayrollCoID=c.CustContractWith_PayrollCoID))
        s.commit()
        ids = dict(c=c.CustomerID, p=p.ProjectID, e=e.EmployeeID, pco=pco.PullDownPayrollCoOnSiteID)
    r = client.post("/api/tracking/new-assignment", json={"week": wk.isoformat(), "customer_id": ids["c"], "project_id": ids["p"], "start_day": 3,
                                                          "employees": [{"employee_id": ids["e"], "payroll_co_on_site_id": ids["pco"]}],
                                                          "confirm_no_wcc": True, "isg_override": True}, headers=admin_headers).json()
    assert r["message"] == "The assignment was created." and r["per_diem_rate"] == 12.5
    with Session(engine) as s:
        assert float(s.get(m.Employee, ids["e"]).CoExpSpare1PerHr) == 12.5
        t = s.get(m.Tracking, r["created"][0])
        assert (t.SatStatusFlagID, t.SunStatusFlagID, t.MonStatusFlagID, t.SatHours) == (5, 5, 1, None)
    fut = client.get(f"/api/tracking/future-assignments?week={wk.isoformat()}&ids={r['created'][0]}", headers=admin_headers).json()["rows"]
    weeks = sorted({x["WeekEndingDate"] for x in fut})
    assert weeks and all(w > wk.isoformat() for w in weeks) and {_fri(67).isoformat(), _fri(68).isoformat()} <= set(weeks)
    assert client.post("/api/tracking/future-assignments", json={"picks": []}, headers=admin_headers).json()["detail"] == "Please select some assignments to add."
    picks = [{"tracking_id": x["TrackingID"], "week_ending": x["WeekEndingDate"]} for x in fut if x["WeekEndingDate"] in (_fri(67).isoformat(), _fri(68).isoformat())]
    r2 = client.post("/api/tracking/future-assignments", json={"picks": picks}, headers=admin_headers).json()
    assert r2["message"] == "2 future assignments were added."
    with Session(engine) as s:
        for tid in r2["created"]:
            t = s.get(m.Tracking, tid)
            assert (t.CustomerID, t.ProjectID, t.EmployeeID, t.SatStatusFlagID, t.MonStatusFlagID) == (ids["c"], ids["p"], ids["e"], 1, None)
            src = s.get(m.Tracking, r["created"][0])
            assert (t.PayRate, t.OTPayRate, t.BillRate, t.BillRateOT) == (src.PayRate, src.OTPayRate, src.BillRate, src.BillRateOT)   # Nulls stay Null
            assert t.WeekEndingDate.isoformat()[:10] in (_fri(67).isoformat(), _fri(68).isoformat())
    again = client.get(f"/api/tracking/future-assignments?week={wk.isoformat()}&ids={r['created'][0]}", headers=admin_headers).json()["rows"]
    assert not ({_fri(67).isoformat(), _fri(68).isoformat()} & {x["WeekEndingDate"] for x in again})   # already there -> not offered


# ---------------------------------------------------------------- frmEmployeeNotesEdit / grid notes
def test_employee_notes_window_rules(client, admin_headers, engine):
    with Session(engine) as s:
        eid = s.query(m.Employee).first().EmployeeID
        assert [t.PullDownEmployeeNoteType for t in s.query(m.PullDownEmployeeNoteType).order_by(m.PullDownEmployeeNoteType.PullDownEmployeeNoteTypeID)][6] == "Review"
    base = f"/api/tracking/employee-notes/{eid}"
    assert client.post(base, json={"note": "x"}, headers=admin_headers).json()["detail"] == "Please select a value for Note Type."
    assert client.post(base, json={"type_id": 1}, headers=admin_headers).json()["detail"] == "Please enter a value for Notes."
    assert client.post(base, json={"type_id": 7}, headers=admin_headers).json()["detail"] == \
        "Please enter a value for Review Request Date, Review Schedule Date, or Review Complete Date."
    assert client.post(base, json={"type_id": 7, "request": "2026-12-01"}, headers=admin_headers).json()["detail"] == \
        "A review has been requested.  Please select a value for Review Type."
    nid = client.post(base, json={"type_id": 1, "note": "Good worker", "calling_form": "frmTrackingEditHolding", "screen_customer_id": None,
                                  "screen_week": "2026-12-11"}, headers=admin_headers).json()["EmployeeNoteID"]
    lst = client.get(base, headers=admin_headers).json()
    assert lst["notes"][0]["EmployeeNoteID"] == nid and lst["notes"][0]["EmployeeNoteUserName"] and lst["full_name"]
    # reviews: request -> schedule -> complete
    client.post(base + "/review", json={"action": "request", "review_type_id": 3}, headers=admin_headers)
    client.post(base + "/review", json={"action": "schedule", "date": "2026-12-20"}, headers=admin_headers)
    assert client.get(base, headers=admin_headers).json()["open_review"].startswith("2026-12-20")
    client.post(base + "/review", json={"action": "complete", "date": "2026-12-21"}, headers=admin_headers)
    notes = client.get(base, headers=admin_headers).json()["notes"]
    done = next(n for n in notes if (n["EmployeeNote"] or "").startswith("Completed a review on 12/21/2026."))
    sched = next(n for n in notes if (n["EmployeeNote"] or "").startswith("Scheduled a review for 12/20/2026."))
    assert sched["EmployeeNote"].endswith("Completed on 12/21/2026.") and sched["EmployeeNoteReviewCompleteDate"]
    assert all(n["EmployeeNoteReviewCompleteDate"] is None for n in client.get(base + "?show_completed=false", headers=admin_headers).json()["notes"])
    # changing a review row to another type asks first, then clears the review fields
    r = client.put(f"/api/tracking/employee-notes/note/{sched['EmployeeNoteID']}", json={"type_id": 5, "note": "x"}, headers=admin_headers).json()
    assert r["needs_confirm"] and "you will lose those entries" in r["prompt"]
    # deleting the completion note reopens the review
    assert client.post(base + "/delete", json={"ids": [done["EmployeeNoteID"]]}, headers=admin_headers).json()["deleted"] == 1
    sched2 = next(n for n in client.get(base, headers=admin_headers).json()["notes"] if n["EmployeeNoteID"] == sched["EmployeeNoteID"])
    assert sched2["EmployeeNoteReviewCompleteDate"] is None and sched2["EmployeeNote"] == "Scheduled a review for 12/20/2026."


def test_grid_front_desk_and_health_notes_and_flags(client, admin_headers, engine):
    wk, d = _tsheet_rows(client, admin_headers)
    assert d["flags"] and {"id", "flag", "desc"} <= set(d["flags"][0])
    x = d["rows"][0]
    r = client.put(f"/api/tracking/assigned-search/emnote5/{x['EmployeeID']}", json={"note": "Called in"}, headers=admin_headers).json()
    today = date.today()
    assert r["EmNote5"].startswith("Called in ") and r["EmNote5"].endswith(f"{today.month}/{today.day}/{today.year}")
    assert client.put(f"/api/tracking/assigned-search/emnote5/{x['EmployeeID']}", json={"note": "   "}, headers=admin_headers).json()["EmNote5"] is None
    client.put(f"/api/tracking/assigned-search/health-notes/{x['EmployeeID']}", json={"payroll_co_on_site_id": x["PayrollCoOnSiteID"], "note": "Enrolled"},
               headers=admin_headers)
    rows = client.get(f"/api/tracking/assigned-search?mode=tsheets&start={wk}&end={wk}", headers=admin_headers).json()["rows"]
    same = [y for y in rows if y["EmployeeID"] == x["EmployeeID"] and y["PayrollCoOnSiteID"] == x["PayrollCoOnSiteID"]]
    assert same and all(y["HealthInsuranceNotes"] == "Enrolled" for y in same) and all(y["EmployeeNotesHistory"] == "Notes" for y in same)
    # a day flag edited in this grid goes through the same Access rules as This Week's grid
    with Session(engine) as s:
        ld = s.query(m.PullDownStatusFlag).filter_by(PullDownStatusFlag="LD").first()
    if ld is not None:
        r = client.put(f"/api/tracking/{x['TrackingID']}", json={"WedStatusFlagID": ld.PullDownStatusFlagID}, headers=admin_headers)
        assert r.status_code == 422 and r.json()["detail"].startswith("You may not change a status flag to LD.")


def test_referral_agency_name_edit_renames_the_agency(client, admin_headers, engine):
    with Session(engine) as s:
        t = s.query(m.Tracking).filter(m.Tracking.ReferralAgencyID.is_not(None)).first()
        if t is None:
            t = s.query(m.Tracking).first()
            t.ReferralAgencyID = s.query(m.PullDownReferralAgency).first().PullDownReferralAgencyID
            s.commit()
        tid, aid = t.TrackingID, t.ReferralAgencyID
        other = s.query(m.Tracking).filter(m.Tracking.ReferralAgencyID.is_(None)).first().TrackingID
        if t.WeekEndingDate and _week_locked(s, t):
            return
    r = client.put(f"/api/tracking/{tid}/referral-agency-name", json={"name": "Harbor Referrals East"}, headers=admin_headers).json()
    assert r == {"PullDownReferralAgency": "Harbor Referrals East", "PullDownReferralAgencyID": aid}
    with Session(engine) as s:
        assert s.get(m.PullDownReferralAgency, aid).PullDownReferralAgency == "Harbor Referrals East"
    assert client.put(f"/api/tracking/{other}/referral-agency-name", json={"name": "X"}, headers=admin_headers).json()["detail"] == \
        "This assignment has no Referral Agency, so there is no agency name to change."


def _week_locked(s, t):
    cw = s.query(m.CustomerWeek).filter_by(CustomerID=t.CustomerID, AssignWeek=t.AssignWeek, AssignYear=t.AssignYear).first()
    return bool(cw and cw.WeekLocked)


def test_new_assignment_new_customer_payment_status_and_segment_invoice(client, admin_headers, engine):
    """CreateJobAssignment: a customer never in tracking gets CustPaymentStatusID 3 (New) + one
    tblCustomerCustPaymentStatusNotes row; CreateCustomerWeek numbers a segmented customer's invoices from N x 53 + 1."""
    w1, w2 = _fri(64), _fri(65)
    with Session(engine) as s:
        worked = {cid for (cid,) in s.query(m.Tracking.CustomerID).distinct()}
        p = next(p for p in s.query(m.Project).order_by(m.Project.ProjectID)
                 if p.customer and p.CustomerID not in worked and not p.customer.FutureSales and p.customer.CustStatusID != 2
                 and p.customer.CustContractWith_PayrollCoID not in (None, 8) and (p.customer.SegmentNumber or 0) == 1)
        pid, cid = p.ProjectID, p.CustomerID
        assert s.get(m.Customer, cid).CustPaymentStatusID is None
        epcs = [x for x in s.query(m.EmployeePayrollCoOnSite).order_by(m.EmployeePayrollCoOnSite.EmployeeID)][:2]
    for week, x in ((w1, epcs[0]), (w2, epcs[1])):
        body = {"week": week.isoformat(), "customer_id": cid, "project_id": pid, "start_day": 1, "confirm_no_wcc": True, "isg_override": True,
                "employees": [{"employee_id": x.EmployeeID, "payroll_co_on_site_id": x.PayrollCoOnSiteID}]}
        r = client.post("/api/tracking/new-assignment", headers=admin_headers, json=body)
        assert r.status_code == 200 and r.json()["message"] == "The assignment was created.", r.text
    with Session(engine) as s:
        assert s.get(m.Customer, cid).CustPaymentStatusID == 3
        notes = s.query(m.CustomerCustPaymentStatusNote).filter_by(CustomerID=cid).all()
        assert len(notes) == 1 and notes[0].CustomerCustPaymentStatusID == 3 and notes[0].CustomerCustPaymentStatusNote is None
        assert notes[0].CustomerCustPaymentStatusNoteUserName == "ADMIN" and notes[0].CustomerCustPaymentStatusNoteTimestamp is not None
        nums = [s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=a, AssignYear=y).one().InvoiceNum
                for a, y in (access_week_year(w1), access_week_year(w2))]
        if access_week_year(w1)[1] == access_week_year(w2)[1]:
            assert nums == ["54", "55"]          # segment 1: 1 x 53 + 1, then + 1 (no zero padding)
        else:
            assert nums == ["54", "54"]          # a new year restarts the segment


def test_create_customer_week_invoice_numbers_text_maximum(engine):
    """qryCustomerWeeks_LastInvoiceByYear is Max(InvoiceNum) over TEXT: '99' sorts above '100' (kept as in Access)."""
    from app.routers.tracking import _create_customer_week

    with Session(engine) as s:
        cid = s.query(m.Customer.CustomerID).order_by(m.Customer.CustomerID.desc()).first()[0]
        c = s.get(m.Customer, cid)
        weeks = [date(2031, 1, 3) + timedelta(weeks=k) for k in range(4)]
        ws = [(access_week_year(w), w) for w in weeks]

        def add(i, num):
            (aw, ay), we = ws[i]
            s.add(m.CustomerWeek(CustomerID=cid, AssignWeek=aw, AssignYear=ay, InvoiceYear=ay, InvoiceNum=num, WeekEndingDate=datetime.combine(we, datetime.min.time())))
            s.flush()

        c.SegmentNumber = 1
        add(0, "99"), add(1, "100")
        (aw, ay), we = ws[2]
        assert _create_customer_week(s, cid, aw, ay, we).InvoiceNum == "100"   # Access repeats 100: Max('99','100') = '99'
        s.rollback()
        c = s.get(m.Customer, cid)
        c.SegmentNumber = 0
        add(0, "09")
        (aw, ay), we = ws[1]
        assert _create_customer_week(s, cid, aw, ay, we).InvoiceNum == "10"
        (aw, ay), we = ws[2]
        assert _create_customer_week(s, cid, aw, ay, we).InvoiceNum == "11"
        s.rollback()
        c = s.get(m.Customer, cid)
        c.SegmentNumber = 2
        (aw, ay), we = ws[3]
        assert _create_customer_week(s, cid, aw, ay, we).InvoiceNum == "107"   # 2 x 53 + 1
        s.rollback()


def test_header_payment_status_and_flagship(client, admin_headers, engine):
    """txtCustPaymentStatus = tblPullDownCustPaymentStatusLocal label; with a FlagshipCustomerID the header reads the flagship's
    salesman, payment status, contract date and invoice options (cboCustomerSelectDropDown_AfterUpdate)."""
    with Session(engine) as s:
        assert {p.PullDownCustPaymentStatusID: p.PullDownCustPaymentStatus for p in s.query(m.PullDownCustPaymentStatus)}[3] == "New"
        c = s.query(m.Customer).filter(m.Customer.FlagshipCustomerID.isnot(None)).first()
        fs = s.get(m.Customer, c.FlagshipCustomerID)
        fs.CustPaymentStatusID, c.CustPaymentStatusID = 16, 13           # flagship "A Plus", the customer itself "Bad"
        fs.ContractDate, c.ContractDate = date(2025, 5, 6), date(2020, 1, 2)
        s.commit()
        cid, fid = c.CustomerID, fs.CustomerID
        sm = s.get(m.PullDownSalesman, fs.SalesmanID) if fs.SalesmanID else None
        exp_salesman = f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}".strip() if sm else None
    info = client.get(f"/api/tracking/edit-screen?customer_id={cid}", headers=admin_headers).json()["customer_info"]
    assert info["payment_status"] == "A Plus" and info["flagship_customer_id"] == fid
    assert str(info["contract_date"])[:10] == "2025-05-06" and info["salesman"] == exp_salesman
    own = client.get(f"/api/tracking/edit-screen?customer_id={fid}", headers=admin_headers).json()["customer_info"]
    assert own["payment_status"] == "A Plus" and own["flagship_customer_id"] is None


def test_semus_reset_on_selection_change(client, admin_headers, engine):
    """cboCustomerSelectDropDown / cboProjectSelectDropDown_AfterUpdate -> UpdateSemus Null: Y cleared, X kept, other customers untouched."""
    with Session(engine) as s:
        t0 = s.query(m.Tracking).order_by(m.Tracking.TrackingID.desc()).first()
        rows = s.query(m.Tracking).filter_by(CustomerID=t0.CustomerID, WeekEndingDate=t0.WeekEndingDate).all()
        other = s.query(m.Tracking).filter(m.Tracking.CustomerID != t0.CustomerID, m.Tracking.WeekEndingDate == t0.WeekEndingDate).first()
        for i, r in enumerate(rows):
            r.Semus = "X" if i == 0 else "Y"
        if other is not None:
            other.Semus = "Y"
        s.commit()
        ids, oid, week, cid = [r.TrackingID for r in rows], other.TrackingID if other else None, t0.WeekEndingDate, t0.CustomerID
    r = client.post("/api/tracking/semus-reset", headers=admin_headers, json={"week": week.isoformat(), "customer_id": cid})
    assert r.status_code == 200 and r.json()["cleared"] == len(ids) - 1
    with Session(engine) as s:
        vals = [s.get(m.Tracking, i).Semus for i in ids]
        assert vals[0] == "X" and all(v is None for v in vals[1:])
        if oid:
            assert s.get(m.Tracking, oid).Semus == "Y"
            s.get(m.Tracking, oid).Semus = None
        s.get(m.Tracking, ids[0]).Semus = None
        s.commit()


def test_this_week_time_text(client, admin_headers, engine, monkeypatch):
    """frmTrackingEdit cmdTimeText_Click: Cannot Text / Missing Information / no selection / Text Issues, then the texts with
    the office template, from the default mailbox, and the TimeTextSummary / TimeTextUserDate history."""
    from app import mailer

    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, **k: sent.append((rec, sub, body, sender)))
    with Session(engine) as s:
        t = s.query(m.Tracking).join(m.Employee, m.Tracking.EmployeeID == m.Employee.EmployeeID).filter(
            m.Employee.TextMsgAddress.isnot(None), m.Employee.EmUseTextA.is_(True)).order_by(m.Tracking.TrackingID.desc()).first()
        c = s.get(m.Customer, t.CustomerID)
        hc = s.get(m.Customer, c.FlagshipCustomerID) if c.FlagshipCustomerID else c
        tt = s.query(m.PullDownTimeText).order_by(m.PullDownTimeText.PullDownTimeTextSort).first()
        hc.UseTextA = False
        t.TimeTextSummary = t.TimeTextUserDate = None
        s.commit()
        tid, cid, ttid, num, name = t.TrackingID, c.CustomerID, tt.PullDownTimeTextID, tt.PullDownTimeTextSort, c.CustBusName
        first, cust, reg = s.get(m.Employee, t.EmployeeID).EmFirstName, c.CustBusName, t.RegularHours
    post = lambda **b: client.post("/api/tracking/time-text", headers=admin_headers, json={"customer_id": cid, **b}).json()  # noqa: E731
    assert post(tracking_ids=[tid], time_text_id=ttid) == {"title": "Cannot Text", "message": f"The customer {name} does not allow hours/timesheet texts.", "sent": 0}
    with Session(engine) as s:
        c = s.get(m.Customer, cid)
        (s.get(m.Customer, c.FlagshipCustomerID) if c.FlagshipCustomerID else c).UseTextA = True
        s.commit()
    assert post(tracking_ids=[tid])["message"] == "Please select a value for Hours/Timesheet Text."
    r = post(tracking_ids=[], time_text_id=ttid)
    assert r["title"] == f"Hours/Timesheet Text {num} Failed" and r["message"] == "Please select some employees using the Select column."
    r = post(tracking_ids=[tid], time_text_id=ttid)
    assert r == {"title": f"Hours/Timesheet Text {num}", "message": "1 text was sent.", "sent": 1} and len(sent) == 1
    assert sent[0][1] == "" and sent[0][3] is None                      # no subject, default mailbox
    assert "[" not in sent[0][2] or "[Employee First Name]" not in sent[0][2]
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        assert t.TimeTextSummary == str(num) and t.TimeTextUserDate.startswith(f"{num} ADMIN ")
    post(tracking_ids=[tid], time_text_id=ttid)
    with Session(engine) as s:
        assert s.get(m.Tracking, tid).TimeTextSummary == f"{num},{num}"   # appended, comma separated


def test_this_week_hrs_autotext(client, admin_headers, engine, monkeypatch):
    """cmdHrsAutoText_Click: text 4 to the Send Auto Text rows; a sent row gets AutoTextTimestamp1 / AutoTextUserName1 and the
    history; rows without a text address lose their mark (not 'keep'); a failed send keeps its mark."""
    from app import mailer

    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)

    def fake_send(rec, sub, body, attachment=None, html=None, sender=None, **k):
        if rec == ["fail@example.invalid"]:
            raise RuntimeError("smtp down")
        sent.append((rec, sub, body))

    monkeypatch.setattr(mailer, "send", fake_send)
    with Session(engine) as s:
        rows = (s.query(m.Tracking).join(m.Employee, m.Tracking.EmployeeID == m.Employee.EmployeeID)
                .filter(m.Employee.EmUseTextA.is_(True)).order_by(m.Tracking.TrackingID.desc()).limit(40).all())
        by_emp = {}
        for t in rows:
            by_emp.setdefault(t.EmployeeID, t)
        a, b, c3 = list(by_emp.values())[:3]
        cust = s.get(m.Customer, a.CustomerID)
        (s.get(m.Customer, cust.FlagshipCustomerID) if cust.FlagshipCustomerID else cust).UseTextA = True
        s.get(m.Employee, a.EmployeeID).TextMsgAddress = "ok@example.invalid"
        s.get(m.Employee, b.EmployeeID).TextMsgAddress = None
        s.get(m.Employee, c3.EmployeeID).TextMsgAddress = "fail@example.invalid"
        for t in (a, b, c3):
            t.TimeTextSummary = t.TimeTextUserDate = t.AutoTextUserName1 = None
            t.AutoTextTimestamp1 = None
        s.commit()
        ids, cid = [a.TrackingID, b.TrackingID, c3.TrackingID], a.CustomerID
        t4 = s.query(m.PullDownTimeText).filter_by(PullDownTimeTextSort=4).one().PullDownTimeText
    post = lambda **kw: client.post("/api/tracking/hrs-autotext", headers=admin_headers, json={"customer_id": cid, **kw}).json()  # noqa: E731
    r = post(tracking_ids=[])
    assert r["title"] == "Hours/Timesheet Text 4 Failed" and r["message"] == "Please select some employees using Send Auto Text."
    r = post(tracking_ids=ids)
    assert r["needs_confirm"] and r["title"] == "Text Issues - Continue?" and "do not have a Text Message Address" in r["prompt"]
    r = post(tracking_ids=ids, confirm=True)
    assert r["title"] == "Hours/Timesheet Text 4" and r["message"] == "1 text was sent." and r["keep"] == [ids[2]]
    assert len(sent) == 1 and sent[0][0] == ["ok@example.invalid"] and sent[0][1] == ""
    assert sent[0][2].split()[0] != "[Employee"    # the office text 4 with the placeholders filled in
    assert t4.startswith("[Employee First Name]")
    with Session(engine) as s:
        ta, tb, tc = (s.get(m.Tracking, i) for i in ids)
        assert ta.TimeTextSummary == "4" and ta.AutoTextUserName1 == "ADMIN" and ta.AutoTextTimestamp1 is not None
        assert tb.TimeTextSummary is None and tb.AutoTextTimestamp1 is None      # skipped: no address
        assert tc.TimeTextSummary is None and tc.AutoTextTimestamp1 is None      # failed send: nothing written, mark kept


def test_this_week_send_as_text(client, admin_headers, engine, monkeypatch):
    """cmdSendAsText_Click: empty text / no selected employee with a text address -> 'Send as Text Failed'; otherwise the text to
    each selected employee with an address (no subject) and 'Texts were sent.'; nothing is written to the assignment."""
    from app import mailer

    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, **k: sent.append((rec, sub, body)))
    with Session(engine) as s:
        rows = s.query(m.Tracking).order_by(m.Tracking.TrackingID.desc()).limit(30).all()
        by_emp = {}
        for t in rows:
            by_emp.setdefault(t.EmployeeID, t)
        a, b = list(by_emp.values())[:2]
        s.get(m.Employee, a.EmployeeID).TextMsgAddress = "a@example.invalid"
        s.get(m.Employee, b.EmployeeID).TextMsgAddress = None
        s.commit()
        ids, before = [a.TrackingID, b.TrackingID], (a.TimeTextSummary, a.version if hasattr(a, "version") else None)
    post = lambda **kw: client.post("/api/tracking/send-as-text", headers=admin_headers, json=kw).json()  # noqa: E731
    assert post(tracking_ids=ids, text="  ") == {"title": "Send as Text Failed", "message": "Please enter a text message to send.", "sent": 0}
    r = post(tracking_ids=[ids[1]], text="Hello")
    assert r["title"] == "Send as Text Failed" and r["message"] == "Please select some employees using the Select column.  Each employee must have a text address."
    assert post(tracking_ids=ids, text="Hello") == {"title": "Send as Text", "message": "Texts were sent.", "sent": 1}
    assert sent == [(["a@example.invalid"], "", "Hello")]
    with Session(engine) as s:
        assert s.get(m.Tracking, ids[0]).TimeTextSummary == before[0]


def test_invoice_numbering_mode(engine, monkeypatch):
    """'access' (demo default) repeats '100' like the office text maximum; 'numeric' (real-data default until Ray decides)
    continues 101. Both give identical numbers everywhere else."""
    from app.config import Settings, settings
    from app.routers.tracking import _create_customer_week

    assert Settings(_env_file=None, data_source="demo").invoice_numbering == "access"
    assert Settings(_env_file=None, data_source="production").invoice_numbering == "numeric"
    assert Settings(_env_file=None, data_source="staging").invoice_numbering == "numeric"
    assert Settings(_env_file=None, data_source="production", invoice_number_mode="access").invoice_numbering == "access"
    with Session(engine) as s:
        cid = s.query(m.Customer.CustomerID).order_by(m.Customer.CustomerID.desc()).first()[0]
        weeks = [date(2032, 1, 2) + timedelta(weeks=k) for k in range(4)]
        ws = [(access_week_year(w), w) for w in weeks]

        def add(i, num):
            (aw, ay), we = ws[i]
            s.add(m.CustomerWeek(CustomerID=cid, AssignWeek=aw, AssignYear=ay, InvoiceYear=ay, InvoiceNum=num, WeekEndingDate=datetime.combine(we, datetime.min.time())))
            s.flush()

        for mode, exp in (("access", "100"), ("numeric", "101")):
            monkeypatch.setattr(settings, "invoice_number_mode", mode)
            s.get(m.Customer, cid).SegmentNumber = 1
            add(0, "99"), add(1, "100")
            (aw, ay), we = ws[2]
            assert _create_customer_week(s, cid, aw, ay, we).InvoiceNum == exp, mode
            s.rollback()
            s.get(m.Customer, cid).SegmentNumber = 0
            add(0, "41")
            (aw, ay), we = ws[1]
            assert _create_customer_week(s, cid, aw, ay, we).InvoiceNum == "42", mode   # unchanged outside the defect
            s.rollback()
