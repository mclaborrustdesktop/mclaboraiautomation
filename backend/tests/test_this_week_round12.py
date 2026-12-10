"""This Week round 12: the menu combos from tblPullDownTrackingReports, and the controls made buildable this round."""
from __future__ import annotations

import json
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parents[1] / "app" / "_data" / "tracking_menus.json").read_text(encoding="utf-8"))["rows"]


def _expected(menu_id: int, restricted: tuple = ()) -> list[str]:
    rows = [r for r in DATA if r["PullDownTrackingReportMenuID"] == menu_id and r["PullDownTrackingReportActive"]
            and r["PullDownTrackingReport"] not in restricted]
    rows.sort(key=lambda r: (r["PullDownTrackingReportSort"], r["PullDownTrackingReport"]))
    return [r["PullDownTrackingReport"] for r in rows]


def test_menus_are_the_office_lists(client, admin_headers):
    from app.routers.tracking import SEARCH_RESTRICTED
    d = client.get("/api/tracking/menus", headers=admin_headers).json()
    assert [x["item"] for x in d["cboAdmin"]] == _expected(2)
    assert [x["item"] for x in d["cboJobApplication"]] == _expected(3)
    assert [x["item"] for x in d["cboReports"]] == _expected(5)
    assert [x["item"] for x in d["cboSearch"]] == _expected(6, SEARCH_RESTRICTED)
    assert [x["item"] for x in d["cboReports2"]] == _expected(8)
    # row 0 is the heading (ItemData(0)); inactive items are not listed; Permits Search is permission-only (UNION part)
    assert [d[k][0]["item"] for k in ("cboAdmin", "cboJobApplication", "cboReports", "cboSearch", "cboReports2")] == \
        ["<Admin>", "<Job Application>", "<Reports>", "<Search>", "<Reports 2>"]
    assert "Available Manpower" not in [x["item"] for x in d["cboReports2"]]          # PullDownTrackingReportActive = False
    assert "Permits Search" not in [x["item"] for x in d["cboSearch"]]
    assert [x["item"] for x in d["cboJobApplication"]] == ["<Job Application>", "Web App MLS", "New Employee MLS", "New SUB",
                                                           "Web App HSG", "Datapay App"]
    fn = {x["item"]: x["function"] for x in d["cboReports2"]}
    assert fn["Placeholders"] == 'OpenAForm("frmTrackingReportSearch", Null, "Tracking Report Placeholders", False)'


def test_customer_drop_down_is_the_access_list(client, admin_headers, engine):
    """qryTrackingEditCustomerSelectDropDown_Append: CustomerProfileTypeID = 1 AND CustomerShowInTracking = True, ORDER BY
    CustBusName, with the Payroll Company and Status columns - not only the customers with assignments this week."""
    from sqlalchemy.orm import Session

    from app import models as m
    d = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    with Session(engine) as s:
        want = [c for c in s.query(m.Customer).order_by(m.Customer.CustBusName) if c.CustomerProfileTypeID == 1 and c.CustomerShowInTracking]
        assert [c["CustomerID"] for c in d["customers"]] == [c.CustomerID for c in want]
        hidden = sum(1 for c in s.query(m.Customer) if not (c.CustomerProfileTypeID == 1 and c.CustomerShowInTracking))
        assert hidden > 0 and len(d["customers"]) == s.query(m.Customer).count() - hidden
        for row, c in zip(d["customers"], want):
            pc = s.get(m.PullDownContractWithPayrollCo, c.CustContractWith_PayrollCoID) if c.CustContractWith_PayrollCoID else None
            st = s.get(m.PullDownCustStatus, c.CustStatusID) if c.CustStatusID else None
            assert row["payroll_co"] == (pc.PullDownContractWith_PayrollCoName if pc else None)
            assert row["status"] == (st.PulldownCustStatus if st else None)
        # customers without assignments this week are listed too; the assigned list is kept for SetCustomerID / the checks
        assert len(d["customers"]) > len(d["assigned_customers"]) > 0
        listed = {c.CustomerID for c in want}   # assigned customers outside the filter (e.g. created without a profile type) are not listed
        assert {c["CustomerID"] for c in d["assigned_customers"]} & listed <= {c["CustomerID"] for c in d["customers"]}


def _mail(monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append((rec, sub, body, html)))
    return sent


def _job_with_rows(client, admin_headers):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    week = scr["week_ending"]
    for c in scr["assigned_customers"]:
        d = client.get(f"/api/tracking/edit-screen?week={week}&customer_id={c['CustomerID']}", headers=admin_headers).json()
        for p in d["projects"]:
            dp = client.get(f"/api/tracking/edit-screen?week={week}&customer_id={c['CustomerID']}&project_id={p['ProjectID']}",
                            headers=admin_headers).json()
            rows = [r for r in dp["rows"] if r.get("employee_id")]
            if len(rows) >= 2:
                return week, c["CustomerID"], p["ProjectID"], rows
    raise AssertionError("no job with two employees")


def test_email_directions_salesmen(client, admin_headers, engine, monkeypatch):
    from sqlalchemy.orm import Session

    from app import models as m
    from app.routers.tracking import IMPORTANT_NOTICE_URL
    sent = _mail(monkeypatch)
    week, cid, pid, rows = _job_with_rows(client, admin_headers)
    ids = [r["tracking_id"] for r in rows]
    url = "/api/tracking/email-directions-salesmen"
    r = client.post(url, headers=admin_headers, json={"week": week, "customer_id": cid, "project_id": None, "salesman_ids": [], "tracking_ids": ids}).json()
    assert r == {"ok": False, "title": "Email Directions Failed",
                 "message": "Please select an Assigned Customer and Assigned Job before trying to email the Directions report."}
    with Session(engine) as s:
        sm = [x for x in s.query(m.PullDownSalesman).all() if x.PullDownSalesmanEmail][:2]
        no_mail = next((x for x in s.query(m.PullDownSalesman).all() if not x.PullDownSalesmanEmail), None)
        sids = [x.PullDownSalesmanID for x in sm]
        subj = [f"{(x.PullDownSalesmanFName or '')[:1]} {x.PullDownSalesmanLName or ''}: {(s.get(m.Customer, cid).CustBusName or '')[:7]}" for x in sm]
    r = client.post(url, headers=admin_headers, json={"week": week, "customer_id": cid, "project_id": pid,
                                                      "salesman_ids": [no_mail.PullDownSalesmanID] if no_mail else [], "tracking_ids": ids}).json()
    assert r["message"] == "Please select some salesmen using the Select column.  Each salesman must have an email address."
    r = client.post(url, headers=admin_headers, json={"week": week, "customer_id": cid, "project_id": pid, "salesman_ids": sids, "tracking_ids": []}).json()
    assert r["message"] == "There are no employees assigned to this Job."
    r = client.post(url, headers=admin_headers, json={"week": week, "customer_id": cid, "project_id": pid, "salesman_ids": sids, "tracking_ids": ids}).json()
    assert r == {"ok": True, "title": "Email Directions", "message": "Emails were sent."}
    assert [x[1] for x in sent] == subj
    first_name = rows[0]["first"]
    assert all(IMPORTANT_NOTICE_URL in x[3] and "<img" in x[3] for x in sent)          # the Important Notice image first
    assert all(first_name in x[3] for x in sent)                                         # directions of the FIRST sheet employee


def test_send_directions(client, admin_headers, engine, monkeypatch):
    from sqlalchemy.orm import Session

    from app import models as m
    sent = _mail(monkeypatch)
    week, cid, pid, rows = _job_with_rows(client, admin_headers)
    pick = [rows[0]["tracking_id"], rows[1]["tracking_id"]]
    base = {"week": week, "customer_id": cid, "project_id": pid}
    r = client.post("/api/tracking/send-directions/rates", headers=admin_headers, json={**base, "tracking_ids": []}).json()
    assert r == {"ok": False, "title": "Send Directions Failed", "message": "Please select some employees using the Select column."}
    with Session(engine) as s:   # make both sendable; the first has a text address, the second none; the first has an own contact row
        t0, t1 = s.get(m.Tracking, pick[0]), s.get(m.Tracking, pick[1])
        for t in (t0, t1):
            t.PayRate = t.PayRate or 20
            t.employee.EmEmail = t.employee.EmEmail or f"emp{t.EmployeeID}@example.invalid"
            t.DirectionsSentEmail = t.DirectionsSentText = False
        t0.employee.TextMsgAddress = "5550001111@txt.att.net"
        t1.employee.TextMsgAddress = None
        own = m.EmployeeContact(EmployeeID=t0.EmployeeID, EmployeeContactFName="Self", EmployeeContactTitleID=0)
        s.add(own); s.commit()
        own_id, e0, e1 = own.EmployeeContactID, t0.EmployeeID, t1.EmployeeID
        cust = s.get(m.Customer, s.get(m.Project, pid).CustomerID).CustBusName
        site = s.get(m.Project, pid).SiteName
        hist0 = s.query(m.EmployeeContactHistory).count()
    r = client.post("/api/tracking/send-directions/rates", headers=admin_headers, json={**base, "tracking_ids": pick}).json()
    assert r["ok"] and r["ok_enabled"] and [x["HasText"] for x in r["rows"]] == ["Yes", "No"] and [x["HasEmail"] for x in r["rows"]] == ["Yes", "Yes"]
    r = client.post("/api/tracking/send-directions", headers=admin_headers, json={**base, "tracking_ids": pick}).json()
    assert r == {"ok": True, "title": "Send Directions", "message": "(2) emails and (1) texts were sent."}
    assert len(sent) == 3 and sent[1][0] == ["5550001111@txt.att.net"] and sent[1][2].startswith("Co Name: ")
    with Session(engine) as s:
        t0, t1 = s.get(m.Tracking, pick[0]), s.get(m.Tracking, pick[1])
        assert t0.DirectionsSentEmail and t0.DirectionsSentText and t1.DirectionsSentEmail and not t1.DirectionsSentText
        h = s.query(m.EmployeeContactHistory).order_by(m.EmployeeContactHistory.EmployeeContactHistoryID).all()[hist0:]
        assert [x.EmployeeID for x in h] == [e0, e1] and all(x.EmployeeContactHistoryActionTypeID == -50 for x in h)
        assert h[0].EmployeeContactHistoryContactID == own_id and h[1].EmployeeContactHistoryContactID is None
        assert h[0].EmployeeContactHistoryNote.startswith(f"Emailed and texted directions for {cust}: {site}. ")
        assert h[1].EmployeeContactHistoryNote.startswith(f"Emailed directions for {cust}: {site}. ")
    # a blank Pay Rate disables OK
    with Session(engine) as s:
        s.get(m.Tracking, pick[1]).PayRate = None; s.commit()
    r = client.post("/api/tracking/send-directions/rates", headers=admin_headers, json={**base, "tracking_ids": pick}).json()
    assert r["ok_enabled"] is False
    assert client.post("/api/tracking/send-directions", headers=admin_headers, json={**base, "tracking_ids": pick}).status_code == 422


def _xlsx_b64(headers, rows):
    import base64

    from app.xlsx_writer import workbook
    return base64.b64encode(workbook("Sheet1", headers, rows)).decode()


def test_import_hours(client, admin_headers, engine):
    from sqlalchemy.orm import Session

    from app import models as m
    from app.xlsx_reader import first_sheet_rows
    week, cid, pid, rows = _job_with_rows(client, admin_headers)
    t0, t1 = rows[0]["tracking_id"], rows[1]["tracking_id"]
    H = ["TrackingID", "SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours", "CustomerColorCode"]
    url = "/api/tracking/import-hours"
    post = lambda h, r, **kw: client.post(url, headers=admin_headers, json={"week": week, "filename": "Tracking Hours Import.xlsx",  # noqa: E731
                                                                           "file_time": "12/9/2026 7:15:00 AM", "data_b64": _xlsx_b64(h, r), **kw}).json()
    import base64

    from app.xlsx_writer import workbook
    assert first_sheet_rows(workbook("S", ["A", "B"], [[1, "x"]])) == [["A", "B"], [1.0, "x"]]
    r = post(H + ["Bogus"], [[t0, 0, 0, 8, 8, 8, 8, 8, "Green", 1]])
    assert r["title"] == "TrackingExportImportHours()" and r["message"] == "2391 Field 'Bogus' doesn't exist in destination table 'tblTrackingExportImportHours.'"
    r = post(H, [])
    assert r == {"ok": False, "title": "Cannot Import", "message": "There were no hours records to import."}
    r = post(H, [[None, 0, 0, 8, 8, 8, 8, 8, "Green"], [t0, 0, 0, 8, 8, 8, 8, 8, None], [99999999, 0, 0, 8, 8, 8, 8, 8, "Green"],
                 [t0, 0, 0, 8, 8, 8, 8, 8, "Green"], [t1, 0, 0, 8, 8, 8, 8, 8, "Yellow"]])
    assert r["title"] == "Cannot Import - Problems"
    assert [p["Status"] for p in r["problems"]] == ["Blank TrackingID (Please delete blank rows in Excel file)", "Blank CustomerColorCode",
                                                    "Invalid TrackingID", "Multiple CustomerColorCode for the same Customer",
                                                    "Multiple CustomerColorCode for the same Customer"]
    good = [[t0, 1, 2, 9, 10, 8, 8, 8, "Green"], [t1, 0, 0, 4.5, None, "x", 8, 8, "Green"]]
    r = post(H, good)
    assert r["ask"] and r["title"] == "Import?"
    m0 = date_str = None
    with Session(engine) as s:
        we = s.get(m.Tracking, t0).WeekEndingDate
        we = we.date() if hasattr(we, "date") else we
        date_str = f"{we.month}/{we.day}/{we.year}"
        s.get(m.Tracking, t0).PayRate = 20
        s.get(m.Tracking, t0).BillRate = 30
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=s.get(m.Tracking, t0).AssignWeek, AssignYear=s.get(m.Tracking, t0).AssignYear).first()
        cw.CustomerWeekBillRateOTMultiplier = 1.5
        s.commit()
    assert r["message"] == ("Using a file from 12/9/2026 7:15:00 AM, you are about to update the hours for 2 assignments in these weeks:"
                            f"\r\n\r\n{date_str}\r\n\r\nContinue?")
    r = post(H, good, confirm=True)
    assert r == {"ok": True, "title": "Import Hours", "message": "The hours were imported."}
    with Session(engine) as s:
        a, b = s.get(m.Tracking, t0), s.get(m.Tracking, t1)
        assert [float(a.SatHours), float(a.SunHours), float(a.MonHours), float(a.TueHours)] == [1, 2, 9, 10]
        assert float(a.TotalHours) == 46 and float(a.RegularHours) == 40 and float(a.OvertimeHours) == 6
        assert float(a.OTPayRate) == 30 and float(a.BillRateOT) == 45
        assert b.TueHours is None and b.WedHours is None and float(b.MonHours) == 4.5            # non-numeric text imports Null
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=a.AssignWeek, AssignYear=a.AssignYear).first()
        assert cw.CustColorFlag == "Green"
    # 'Blank' clears the colour flag
    post(H, [[t0, 1, 2, 9, 10, 8, 8, 8, "Blank"], [t1, 0, 0, 4.5, None, 8, 8, 8, "Blank"]], confirm=True)
    with Session(engine) as s:
        a = s.get(m.Tracking, t0)
        assert s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=a.AssignWeek, AssignYear=a.AssignYear).first().CustColorFlag is None


def test_import_to_update_hunter(client, admin_headers, engine):
    from sqlalchemy.orm import Session

    from app import models as m
    # the office's field catalogue (tblCustomerImportUpdateFields) is not in the demo: the import has nothing to match until it is
    assert client.get("/api/tracking/import-hunter/meta", headers=admin_headers).json()["fields"] == []
    with Session(engine) as s:   # test-only rows shaped like the office table (which columns are required is the office's choice)
        s.add_all([m.CustomerImportUpdateField(CustomerImportUpdateFieldID=1, DatabaseFieldDescription="Customer ID", DatabaseFieldSort=1,
                                               DefaultImportField="Customer ID", MatchField=True, FieldName="CustomerID", ControlName="txtCustomerID",
                                               ControlRequired=True, ControlHidden=False),
                   m.CustomerImportUpdateField(CustomerImportUpdateFieldID=2, DatabaseFieldDescription="Company Name", DatabaseFieldSort=2,
                                               DefaultImportField="Company Name", MatchField=True, FieldName="CustBusName", ControlName="txtCustBusName",
                                               ControlRequired=True, ControlHidden=False)])
        s.commit()
    meta = client.get("/api/tracking/import-hunter/meta", headers=admin_headers).json()
    names = [h["name"] for h in meta["hunters"]]
    with Session(engine) as s:
        assert len(names) == s.query(m.PullDownSalesman).count()                       # every salesman (no Active filter)
        cids = [c.CustomerID for c in s.query(m.Customer).limit(3)]
    r = client.post("/api/tracking/import-hunter/read", headers=admin_headers,
                    json={"filename": "x.xlsx", "data_b64": _xlsx_b64(["Customer ID", "Company Name", None], [[cids[0], "A", 1], [cids[1], "B", 2]])}).json()
    assert r["fields"] == ["Customer ID", "Company Name", "F3"] and [x["FieldID"] for x in r["match"]] == [1, 2, None]
    rows = [{"CustomerImportUpdateID": 1, "CustomerID": cids[0], "CustBusName": "A"}, {"CustomerImportUpdateID": 2, "CustomerID": cids[1], "CustBusName": "B"},
            {"CustomerImportUpdateID": 3, "CustomerID": cids[0], "CustBusName": "C"}]
    c = client.post("/api/tracking/import-hunter/check", headers=admin_headers, json={"rows": rows}).json()
    assert c["status"] == {"1": "Repeated import Customer ID (ID:3);", "2": "OK to import", "3": "Repeated import Customer ID (ID:1);"}
    assert c["message"] == "There are 2 import records that have a problem that will prevent them from being imported.  Please check the Import Status column."
    c = client.post("/api/tracking/import-hunter/check", headers=admin_headers, json={"rows": rows[:2]}).json()
    assert c["message"] == "All of the import records are ready to import."
    c = client.post("/api/tracking/import-hunter/check", headers=admin_headers, json={"rows": [{"CustomerImportUpdateID": 9, "CustomerID": cids[2]}]}).json()
    assert c["status"] == {"9": "Missing Company Name;"}                       # ControlRequired rows -> "Missing <description>;"
    assert client.post("/api/tracking/import-hunter/check", headers=admin_headers, json={"rows": []}).json()["message"] == "There is no import data to check."
    hid = meta["hunters"][0]["id"]
    r = client.post("/api/tracking/import-hunter/import", headers=admin_headers, json={"customer_ids": cids[:2] + [99999999], "hunter_id": hid}).json()
    assert r["message"] == "The import was successful." and r["updated"] == 2
    with Session(engine) as s:
        assert [s.get(m.Customer, i).HunterID for i in cids[:2]] == [hid, hid]
    client.post("/api/tracking/import-hunter/import", headers=admin_headers, json={"customer_ids": cids[:1], "hunter_id": None})
    with Session(engine) as s:
        assert s.get(m.Customer, cids[0]).HunterID is None                              # a blank Hunter blanks it out


def test_concurrent_office_staff(client, admin_headers, engine):
    """basConcurrentOfficeStaff_Tracking on tblConcurrentOfficeStaff (office and web users see each other)."""
    from datetime import datetime

    from sqlalchemy.orm import Session

    from app import models as m
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    week, cid = scr["week_ending"], scr["customers"][0]["CustomerID"]
    me = client.get("/api/auth/me", headers=admin_headers).json()
    we = datetime.fromisoformat(week)
    with Session(engine) as s:   # two office users already on this customer / week, and a row of mine elsewhere
        mine = me.get("OfficeStaffID") or me.get("id")
        s.add_all([m.ConcurrentOfficeStaff(ConcurrentOfficeStaffFormName="frmTrackingEdit", OfficeStaffID=900, Initials="ZZ", CustomerID=cid, WeekEndingDate=we),
                   m.ConcurrentOfficeStaff(ConcurrentOfficeStaffFormName="frmTrackingEdit", OfficeStaffID=901, Initials="BB", CustomerID=cid, WeekEndingDate=we),
                   m.ConcurrentOfficeStaff(ConcurrentOfficeStaffFormName="frmAccountsReceivableSearch", OfficeStaffID=902, Initials="AR", CustomerID=cid, WeekEndingDate=we),
                   m.ConcurrentOfficeStaff(ConcurrentOfficeStaffFormName="frmTrackingEdit", OfficeStaffID=mine, Initials="OLD", CustomerID=cid, WeekEndingDate=we)])
        s.commit()
    r = client.post(f"/api/tracking/presence?customer_id={cid}&week={week}", headers=admin_headers).json()
    assert r == {"visible": True, "others": ["BB", "ZZ"], "value": "Users: BB, ZZ"}     # ORDER BY Initials, own old row deleted first
    with Session(engine) as s:
        rows = s.query(m.ConcurrentOfficeStaff).filter_by(OfficeStaffID=mine).all()
        assert len(rows) == 1 and rows[0].CustomerID == cid and rows[0].ConcurrentOfficeStaffFormName == "frmTrackingEdit"
    other = scr["customers"][1]["CustomerID"]
    r = client.post(f"/api/tracking/presence?customer_id={other}&week={week}", headers=admin_headers).json()
    assert r["value"] == "No other users"
    r = client.post(f"/api/tracking/presence?week={week}", headers=admin_headers).json()   # customer cleared: removed, value Null
    assert r["value"] is None
    client.post(f"/api/tracking/presence?customer_id={cid}&week={week}", headers=admin_headers)
    client.post("/api/tracking/presence/leave", headers=admin_headers)                    # Form_Close
    with Session(engine) as s:
        assert s.query(m.ConcurrentOfficeStaff).filter_by(OfficeStaffID=mine).count() == 0
        assert s.query(m.ConcurrentOfficeStaff).count() == 3


def test_shortcuts(client, admin_headers, engine):
    from sqlalchemy.orm import Session

    from app import models as m
    # the demo holds no shortcuts (the office rows are only in the linked table): none -> the "No Shortcuts" message path
    assert client.get("/api/tracking/shortcuts?object_name=frmTrackingEdit", headers=admin_headers).json() == []
    with Session(engine) as s:   # rows as the office table holds them (test-only), returned by ShortcutSort
        s.add_all([m.Shortcut(ObjectName="frmTrackingEdit", ShortcutObjectName="frmB", ShortcutObjectTitle="Second", ShortcutType="Form", ShortcutSort=2),
                   m.Shortcut(ObjectName="frmTrackingEdit", ShortcutObjectName="frmA", ShortcutObjectTitle="First", ShortcutType="Form", ShortcutSort=1),
                   m.Shortcut(ObjectName="frmOther", ShortcutObjectName="frmC", ShortcutObjectTitle="Other", ShortcutType="Form", ShortcutSort=1)])
        s.commit()
    rows = client.get("/api/tracking/shortcuts?object_name=frmTrackingEdit", headers=admin_headers).json()
    with Session(engine) as s:
        want = sorted([x for x in s.query(m.Shortcut).all() if x.ObjectName == "frmTrackingEdit"], key=lambda x: x.ShortcutSort)
    assert [r["ShortcutObjectTitle"] for r in rows] == [x.ShortcutObjectTitle for x in want] and rows
    assert client.get("/api/tracking/shortcuts?object_name=frmNothing", headers=admin_headers).json() == []
