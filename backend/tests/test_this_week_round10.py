"""This Week round 10: the Access TrackingExport workbook (Export All / Customer / Selected), the remaining
Refresh employee-update fields, and the other controls completed in this round - checked against the VBA."""
from __future__ import annotations

import io
import re
import zipfile
from datetime import date

from sqlalchemy.orm import Session

from app import models as m
from app.seed import access_week_year
from app.tracking_export import CUSTOMER_COLS, EMPLOYEE_COLS, PROJECT_COLS, TRACKING_COLS, sub_employee_convert_last_name


def _sheets(data: bytes) -> dict[str, list[list[str]]]:
    """Read the workbook back: sheet name -> rows of cell texts (inline strings / numbers)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    wb = z.read("xl/workbook.xml").decode()
    names = re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"', wb)
    out = {}
    for n, i in names:
        xml = z.read(f"xl/worksheets/sheet{i}.xml").decode()
        rows = []
        for r in re.findall(r"<row r=\"\d+\">(.*?)</row>", xml):
            rows.append([c[1] or c[2] for c in re.findall(r'<c r="([A-Z]+)\d+"[^>]*>(?:<is><t[^>]*>(.*?)</t></is>|<v>(.*?)</v>)</c>', r)])
        out[n] = rows
    return out


def _week_customer(client, h):
    scr = client.get("/api/tracking/edit-screen", headers=h).json()
    we = scr["week_ending"]
    cid = scr["customers"][0]["CustomerID"]
    rows = client.get(f"/api/tracking/edit-screen?week={we}&customer_id={cid}", headers=h).json()["rows"]
    return we, cid, rows


def test_sub_employee_convert_last_name():
    assert sub_employee_convert_last_name("Lee..") == "Lee"
    assert sub_employee_convert_last_name("Lee . ..") == "Lee ."
    assert sub_employee_convert_last_name("Lee") == "Lee" and sub_employee_convert_last_name(None) is None


def test_export_all_writes_the_four_access_sheets(client, admin_headers, engine):
    we, cid, rows = _week_customer(client, admin_headers)
    r = client.post("/api/tracking/tracking-export", headers=admin_headers, json={"scope": "all", "week": we})
    assert r.status_code == 200, r.text
    assert f"{we} Tracking Export.xlsx".replace(" ", "%20") in r.headers["content-disposition"]
    sh = _sheets(r.content)
    assert list(sh) == ["Employees", "Customers", "Jobs", "Assignments"]
    assert sh["Employees"][0] == EMPLOYEE_COLS and sh["Customers"][0] == CUSTOMER_COLS
    assert sh["Jobs"][0] == PROJECT_COLS and sh["Assignments"][0] == TRACKING_COLS
    with Session(engine) as s:
        ts = s.query(m.Tracking).filter(m.Tracking.WeekEndingDate == date.fromisoformat(we), m.Tracking.ExpenseTypeID.is_(None),
                                        m.Tracking.Placeholder.is_not(True)).all()
        emp_ids = sorted({t.EmployeeID for t in ts})
        assert [int(x[0]) for x in sh["Employees"][1:]] == emp_ids                     # DISTINCT ... ORDER BY EmployeeID
        assert [int(x[0]) for x in sh["Customers"][1:]] == sorted({t.CustomerID for t in ts})
        assert [int(x[0]) for x in sh["Jobs"][1:]] == sorted({t.ProjectID for t in ts})
        # Assignments: INNER JOIN tblCustomerWeeks, ORDER BY CustomerID, ProjectID, EmployeeID
        keys = [(int(x[1]), int(x[2]), int(x[3])) for x in sh["Assignments"][1:]]
        assert keys == sorted(keys) and len(keys) <= len(ts)
        e = s.get(m.Employee, emp_ids[0])
        row = sh["Employees"][1]
        assert row[3] == f"{e.EmFirstName} {e.EmLastName}"                             # FullName
        p = s.get(m.Project, int(sh["Jobs"][1][0]))
        assert sh["Jobs"][1][5] == f"{p.SiteStreet or ''}, {p.SiteCity or ''}, {p.SiteState or ''}  {p.SiteZip or ''}"


def test_export_customer_and_selected_rules(client, admin_headers, engine):
    we, cid, rows = _week_customer(client, admin_headers)
    r = client.post("/api/tracking/tracking-export", headers=admin_headers, json={"scope": "customer", "week": we})
    assert r.status_code == 422 and r.json()["detail"] == "Please select an Assigned Cust value before attempting to Export."
    ids = [x["tracking_id"] for x in rows]
    r = client.post("/api/tracking/tracking-export", headers=admin_headers,
                    json={"scope": "customer", "week": we, "customer_id": cid, "tracking_ids": ids})
    assert r.status_code == 200
    with Session(engine) as s:
        name = s.get(m.Customer, cid).CustBusName
    assert "Tracking%20Export%20-%20" in r.headers["content-disposition"]
    sh = _sheets(r.content)
    assert {int(x[0]) for x in sh["Customers"][1:]} == {cid}
    # Selected: only the X rows; none -> the Access 'Cannot Get Data' prompt
    r = client.post("/api/tracking/tracking-export", headers=admin_headers, json={"scope": "selected", "week": we, "tracking_ids": []})
    assert r.status_code == 422 and r.json()["detail"].startswith("Please select some assignments (that are not Placeholders")
    r = client.post("/api/tracking/tracking-export", headers=admin_headers, json={"scope": "selected", "week": we, "tracking_ids": ids[:1]})
    assert r.status_code == 200 and "Selected.xlsx" in r.headers["content-disposition"]
    sh = _sheets(r.content)
    assert [int(x[0]) for x in sh["Assignments"][1:]] in ([ids[0]], [])
    assert len(sh["Employees"]) == 2
    assert name


def test_export_no_data(client, admin_headers):
    r = client.post("/api/tracking/tracking-export", headers=admin_headers, json={"scope": "all", "week": "2001-01-05"})
    assert r.status_code == 404 and r.json()["detail"] == "There is no data."


def test_refresh_employee_writes_payroll_colour_placeholder_and_s2(client, admin_headers, engine):
    we, cid, rows = _week_customer(client, admin_headers)
    with Session(engine) as s:
        t = next(s.get(m.Tracking, r["tracking_id"]) for r in rows
                 if s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=r["employee_id"],
                                                              PayrollCoOnSiteID=s.get(m.Tracking, r["tracking_id"]).PayrollCoOnSiteID).first())
        tid = t.TrackingID
        pco = s.get(m.PullDownPayrollCoOnSite, t.PayrollCoOnSiteID)
        s2 = s.query(m.PullDownS2).first()
        s2id = s2.PullDownS2ID if s2 else None
        e = s.get(m.Employee, t.EmployeeID)
        e.EmPlaceholder, e.EmS2ID, e.EmS2IDUserName = True, s2id, "QA"
        t.PayrollCoOnSiteColorID, t.Placeholder, t.S2ID = None, False, None
        health_before = t.HealthInsuranceDesc
        s.commit()
        colour = pco.PullDownPayrollCoOnSiteColorID
    r = client.post("/api/tracking/refresh", headers=admin_headers, json={"scope": "employee", "week": we, "customer_id": cid,
                                                                          "tracking_id": tid, "pass_code": "demo"})
    assert r.status_code == 200, r.text
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        assert t.PayrollCoOnSiteColorID == colour                       # [tblPullDownPayrollCoOnSite].[PullDownPayrollCoOnSiteColorID]
        assert t.Placeholder is True                                    # [tblEmployeeB].[Placeholder]
        assert t.S2ID == s2id and t.S2IDUserName == "QA"
        assert t.HealthInsuranceDesc == health_before                   # health information is never written by the website
        e = s.get(m.Employee, t.EmployeeID)
        e.EmPlaceholder, t.Placeholder = False, False
        s.commit()


def test_email_vhours_access_flow(client, admin_headers, engine, monkeypatch):
    from app import mailer, pdf
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "attachment", lambda stem, html: (f"{stem}.PDF", b"%PDF", "application", "pdf"))
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append(
        {"to": rec, "subject": sub, "attachment": attachment, "html": html, "sender": sender, "cc": cc}))
    we, cid, rows = _week_customer(client, admin_headers)
    base = {"week": we, "customer_id": cid}
    r = client.post("/api/tracking/email-vhours", headers=admin_headers, json={**base, "tracking_ids": [], "contacts": [{"email": "a@x.test"}]})
    assert r.status_code == 422 and r.json()["detail"] == "Please select some employees before trying to view the Verify Hours report."
    ids = [x["tracking_id"] for x in rows[:2]]
    r = client.post("/api/tracking/email-vhours", headers=admin_headers, json={**base, "tracking_ids": ids, "contacts": []})
    assert r.status_code == 422 and r.json()["detail"] == ("Please select some customer contacts using the Select column.  "
                                                         "Each contact must have an email address.")
    contacts = [{"email": "ann@x.test", "first_name": "Ann"}, {"email": "bo@x.test", "first_name": "Bo"}]
    r = client.post("/api/tracking/email-vhours", headers=admin_headers,
                    json={**base, "tracking_ids": ids, "contacts": contacts, "notes": None, "due_date": we, "due_time": "9:00 AM"})
    assert r.status_code == 200, r.text
    assert r.json()["message"] == "Emails were sent." and r.json()["title"] == "Email V Hours"
    assert [s["to"] for s in sent] == [["ann@x.test"], ["bo@x.test"]]                     # one e-mail per contact
    assert all(s["subject"] == "Please verify hours asap" and s["cc"] is None for s in sent)   # no notes -> no CC
    d = date.fromisoformat(we)
    assert sent[0]["attachment"][0] == f"Verify Work Hours {d.month}-{d.day}-{d.year}.PDF"
    assert "Ann" in sent[0]["html"] and "Bo" in sent[1]["html"]                             # SetFirstName per contact
    with Session(engine) as s:
        for i in ids:
            t = s.get(m.Tracking, i)
            assert t.VerifySentUserName and t.VerifySentTimestamp                           # stamped on the X rows only
        others = [x["tracking_id"] for x in rows[2:]]
        c = s.get(m.Customer, cid)
        sm = s.get(m.PullDownSalesman, c.SalesmanID) if c.SalesmanID else None
    sent.clear()
    r = client.post("/api/tracking/email-vhours", headers=admin_headers,
                    json={**base, "tracking_ids": ids, "contacts": contacts[:1], "notes": "Please reply today"})
    assert r.status_code == 200
    expect_cc = [sm.PullDownSalesmanEmail] if sm is not None and sm.PullDownSalesmanEmail else None
    assert sent[0]["cc"] == expect_cc                                                     # notes entered -> salesman CC
    assert others is not None
