"""The This Week completion round: the office document store (upload + fetch), saved searches,
the Schedule / Verify Hours / Hrs AutoText sends, the Admin tab's filtered exports, and the
write-back queue end-to-end with the office applier."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date, timedelta

import pytest

from app import webstore
from app.config import settings


def _friday(weeks_ahead: int = 0) -> str:
    d = date.today() + timedelta(weeks=weeks_ahead)
    d += timedelta(days=(4 - d.weekday()) % 7)
    return d.isoformat()


# ---------------------------------------------------------------- office documents
def test_document_upload_fetch_and_list(client, admin_headers, monkeypatch):
    monkeypatch.setattr(settings, "sync_api_key", "s" * 48)
    monkeypatch.setattr(settings, "upload_api_key", "u" * 48)
    pdf = b"%PDF-1.4 test document bytes"
    # wrong key refused, right key stores
    assert client.put("/api/sync/documents/customer/1/w9?filename=w9.pdf", content=pdf,
                      headers={"X-Upload-Key": "wrong", "Content-Type": "application/pdf"}).status_code == 401
    r = client.put("/api/sync/documents/customer/1/w9?filename=w9.pdf", content=pdf,
                   headers={"X-Upload-Key": "u" * 48, "Content-Type": "application/pdf"})
    assert r.status_code == 200 and r.json()["ok"] is True
    # unknown kind refused
    assert client.put("/api/sync/documents/customer/1/ssncard?filename=x.pdf", content=pdf,
                      headers={"X-Upload-Key": "u" * 48}).status_code == 422
    # staff fetch round-trips the bytes and content type; the list names the kind
    r = client.get("/api/menu/documents/customer/1/w9", headers=admin_headers)
    assert r.status_code == 200 and r.content == pdf and r.headers["content-type"].startswith("application/pdf")
    assert 'filename="w9.pdf"' in r.headers.get("content-disposition", "")
    kinds = {d["kind"] for d in client.get("/api/menu/documents/customer/1", headers=admin_headers).json()["items"]}
    assert "w9" in kinds
    # a missing document answers honestly, and anonymous fetch is refused
    r = client.get("/api/menu/documents/customer/999999/gl", headers=admin_headers)
    assert r.status_code == 404 and "not been uploaded" in r.json()["detail"] and "tools/" not in r.json()["detail"]
    assert client.get("/api/menu/documents/customer/1/w9").status_code in (401, 403)
    # re-upload replaces, never duplicates
    client.put("/api/sync/documents/customer/1/w9?filename=w9b.pdf", content=pdf + b"2",
               headers={"X-Upload-Key": "u" * 48, "Content-Type": "application/pdf"})
    docs = [d for d in webstore.list_documents("customer", 1) if d["kind"] == "w9"]
    assert len(docs) == 1 and docs[0]["filename"] == "w9b.pdf"


def test_demo_seeds_documents(client, admin_headers):
    """The demo seeds real PDFs for the first customers so the Open buttons work in preview."""
    custs = client.get("/api/customers?page=1&page_size=50", headers=admin_headers).json()["items"]
    with_docs = None
    for c in custs:
        kinds = {d["kind"] for d in client.get(f"/api/menu/documents/customer/{c['CustomerID']}",
                                               headers=admin_headers).json()["items"]}
        if {"w9", "wc", "gl", "contract"} <= kinds:
            with_docs = c
            break
    assert with_docs, "no customer carries the seeded demo documents"
    pdf = client.get(f"/api/menu/documents/customer/{with_docs['CustomerID']}/w9", headers=admin_headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")


# ---------------------------------------------------------------- saved searches
def test_saved_searches_crud(client, admin_headers):
    params = json.dumps({"customer_id": 3, "view": "2", "filter": "mason"})
    r = client.post("/api/menu/searches", headers=admin_headers, json={"name": "Masons wk", "params": params})
    assert r.status_code == 200
    sid = r.json()["id"]
    items = client.get("/api/menu/searches", headers=admin_headers).json()["items"]
    mine = [s for s in items if s["id"] == sid]
    assert mine and json.loads(mine[0]["params"])["filter"] == "mason"
    # same name replaces (one row per name), delete removes
    client.post("/api/menu/searches", headers=admin_headers, json={"name": "Masons wk", "params": json.dumps({"view": "1"})})
    items = [s for s in client.get("/api/menu/searches", headers=admin_headers).json()["items"] if s["name"] == "Masons wk"]
    assert len(items) == 1
    assert client.delete(f"/api/menu/searches/{items[0]['id']}", headers=admin_headers).status_code == 204
    # anonymous cannot save or list
    assert client.post("/api/menu/searches", json={"name": "x", "params": "{}"}).status_code in (401, 403)
    assert client.get("/api/menu/searches").status_code in (401, 403)


# ---------------------------------------------------------------- the sends
def _capture_mailer(monkeypatch):
    from app import mailer

    sent: list[dict] = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda recipients, subject, body, attachment=None:
                        sent.append({"recipients": recipients, "subject": subject, "body": body, "attachment": attachment}))
    return sent


def _week_with_rows(client, admin_headers):
    weeks = client.get("/api/menu/locks", headers=admin_headers).json()["items"]
    for w in weeks:
        scr = client.get(f"/api/tracking/edit-screen?week={w['week_ending']}", headers=admin_headers).json()
        if scr["rows"]:
            return w["week_ending"], scr
    raise AssertionError("no seeded week with assignments")


def test_send_schedule_and_timesheet(client, admin_headers, monkeypatch):
    week, scr = _week_with_rows(client, admin_headers)
    cust_id = scr["rows"][0]["customer_id"]
    # unconfigured SMTP answers 503 naming the settings - never pretends
    from app import mailer

    assert not mailer.configured()
    r = client.post("/api/menu/send-schedule", headers=admin_headers,
                    json={"week": week, "customer_id": cust_id, "recipients": ["pm@example.com"]})
    assert r.status_code == 503 and "SMTP_HOST" in r.json()["detail"]
    sent = _capture_mailer(monkeypatch)
    r = client.post("/api/menu/send-schedule", headers=admin_headers,
                    json={"week": week, "customer_id": cust_id, "recipients": ["pm@example.com"],
                          "include_rates": True, "include_cell": True})
    assert r.status_code == 200 and r.json()["sent"] is True and r.json()["rows"] >= 1
    assert sent[0]["subject"].startswith("Manpower Schedule for Week Ending")
    name, content, maintype, subtype = sent[0]["attachment"]
    assert name.endswith(".xlsx") and "Manpower Schedule" in name
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8", "replace")
    assert "Bill Rate" in sheet and "Cell #" in sheet
    # the Timesheet variant carries the day grid
    r = client.post("/api/menu/send-schedule", headers=admin_headers,
                    json={"week": week, "customer_id": cust_id, "recipients": ["pm@example.com"], "timesheet": True})
    assert r.status_code == 200 and sent[-1]["subject"].startswith("Timesheet for Week Ending")


def test_send_verify_hours_stamps(client, admin_headers, monkeypatch):
    week, scr = _week_with_rows(client, admin_headers)
    row = scr["rows"][0]
    sent = _capture_mailer(monkeypatch)
    r = client.post("/api/menu/send-verify-hours", headers=admin_headers,
                    json={"week": week, "customer_id": row["customer_id"], "recipients": ["pm@example.com"],
                          "tracking_ids": [row["tracking_id"]], "due": "Friday 10 AM"})
    assert r.status_code == 200, r.text
    assert r.json()["rows"] == 1 and r.json()["stamped"] == 1
    assert sent[0]["attachment"][0].startswith("Verify Work Hours ")
    assert "Friday 10 AM" in sent[0]["body"]
    # VerifySent stamped like the Access update (demo writes directly)
    scr2 = client.get(f"/api/tracking/edit-screen?week={week}&customer_id={row['customer_id']}", headers=admin_headers).json()
    mine = [x for x in scr2["rows"] if x["tracking_id"] == row["tracking_id"]][0]
    assert mine["extra"].get("VerifySentUserName")


def test_send_hours_autotext(client, admin_headers, monkeypatch):
    week, scr = _week_with_rows(client, admin_headers)
    ids = [r["tracking_id"] for r in scr["rows"][:8]]
    sent = _capture_mailer(monkeypatch)
    r = client.post("/api/menu/send-hours-autotext", headers=admin_headers,
                    json={"week": week, "tracking_ids": ids})
    assert r.status_code == 200, r.text
    out = r.json()
    assert len(out["sent"]) + len(out["skipped"]) == len(ids)
    # every delivered text went to a gateway address with an empty subject (the Access send)
    assert all(m["subject"] == "" and "@txt.example.net" in m["recipients"][0] for m in sent)
    if sent:  # placeholders filled per employee
        assert "[Employee First Name]" not in sent[0]["body"] and "regular" in sent[0]["body"]
    # skipped reasons are the Access prompts
    assert all(s["reason"] in ("no Text Message Address", "does not allow time text messages") for s in out["skipped"])


# ---------------------------------------------------------------- the Admin tab exports
def test_tracking_report_filters(client, admin_headers):
    week, scr = _week_with_rows(client, admin_headers)
    cust_id = scr["rows"][0]["customer_id"]
    all_rows = int(client.get(f"/api/menu/tracking-report?week={week}", headers=admin_headers).headers["x-report-rows"])
    cust_rows = int(client.get(f"/api/menu/tracking-report?week={week}&customer_id={cust_id}",
                               headers=admin_headers).headers["x-report-rows"])
    ids = ",".join(str(r["tracking_id"]) for r in scr["rows"][:2])
    sel_rows = int(client.get(f"/api/menu/tracking-report?week={week}&ids={ids}", headers=admin_headers).headers["x-report-rows"])
    assert all_rows >= cust_rows >= 1 and sel_rows == min(2, all_rows)
    assert client.get(f"/api/menu/tracking-report?week={week}&ids=abc", headers=admin_headers).status_code == 422


# ---------------------------------------------------------------- write-back end-to-end
def test_writeback_queue_to_applier_roundtrip(client, admin_headers, monkeypatch, tmp_path):
    """Queue on the search-only site -> office applier against a safe stand-in database -> mark
    back through the sync router -> the queue shows applied. No production database involved."""
    import sqlite3
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "office-writeback"))
    import apply_writeback as aw

    week, scr = _week_with_rows(client, admin_headers)
    row = scr["rows"][0]
    monkeypatch.setattr(settings, "site_mode", "search-only")
    monkeypatch.setattr(settings, "writeback_queue", True)
    r = client.put(f"/api/tracking/{row['tracking_id']}", headers=admin_headers, json={"HoursNote": "e2e test note"})
    assert r.status_code == 202 and r.json()["queued"] is True
    qid = r.json()["queue_id"]
    monkeypatch.setattr(settings, "site_mode", "full")

    # a safe stand-in office database (sqlite file), never the real server
    db_path = tmp_path / "standin.db"
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE tblTracking (TrackingID INTEGER PRIMARY KEY, HoursNote TEXT)")
    con.execute("INSERT INTO tblTracking VALUES (?, ?)", (row["tracking_id"], "before"))
    con.commit()

    entry = [w for w in webstore.list_writes(status="pending") if w["id"] == qid][0]
    marks: list[tuple] = []
    results = aw.apply_entries([entry], con, apply=True, backup_path=str(tmp_path / "backup.jsonl"),
                               mark=lambda i, s, res: marks.append((i, s, res)))
    assert [(i, s) for i, s, _ in results] == [(qid, "applied")], results
    assert con.execute("SELECT HoursNote FROM tblTracking WHERE TrackingID=?",
                       (row["tracking_id"],)).fetchone()[0] == "e2e test note"
    assert marks and marks[0][0] == qid and marks[0][1] == "applied"
    backup = (tmp_path / "backup.jsonl").read_text(encoding="utf-8")
    assert '"before"' in backup  # the pre-change row was saved
    con.close()


# ---------------------------------------------------------------- Copy Forward (frmCopyTrackingForward)
def test_copy_forward_matches_access_semantics(client, admin_headers):
    """The extracted qryTracking_Append_CopyTrackingForward behavior: rows with a red/ended Friday
    flag do not copy; carried fields persist; hours/flags reset; re-running never duplicates; the
    ended employee is freed (qryEmployee_UpdateEmployeeStatus_CopyTrackingForward)."""
    week = _friday(45)
    flags = client.get("/api/lookups/status-flags", headers=admin_headers)
    if flags.status_code == 404:  # fall back to the edit-screen lookup
        flags = client.get(f"/api/tracking/edit-screen?week={week}", headers=admin_headers).json()["status_flags"]
    else:
        flags = flags.json()["items"]
    red_id = 5 if any(f["id"] == 5 for f in flags) else flags[0]["id"]
    end_id = 8 if any(f["id"] == 8 for f in flags) else flags[-1]["id"]

    emps = client.get("/api/employees?page=1&page_size=40", headers=admin_headers).json()["items"]
    proj = client.get("/api/projects?page=1&page_size=1", headers=admin_headers).json()["items"][0]
    made = []
    for emp in emps:
        r = client.post("/api/tracking", headers=admin_headers, json={
            "EmployeeID": emp["EmployeeID"], "ProjectID": proj["ProjectID"], "CustomerID": proj["CustomerID"],
            "WeekEndingDate": week, "PayRate": 21, "BillRate": 33})
        if r.status_code == 201:
            made.append(r.json())
        if len(made) == 3:
            break
    assert len(made) == 3, "could not stage three assignments"
    # row 1: red Friday -> will NOT copy; row 2: ended Monday -> copies, employee freed;
    # row 3: plain -> copies
    client.put(f"/api/tracking/{made[0]['TrackingID']}", headers=admin_headers, json={"FriStatusFlagID": red_id})
    # the Last Day flag can only come from End (Access refuses LD in a normal edit)
    client.put(f"/api/tracking/{made[1]['TrackingID']}", headers=admin_headers,
               json={"MonHours": 8, "HoursNote": "last day"})
    r_end = client.post(f"/api/tracking/{made[1]['TrackingID']}/end", headers=admin_headers, json={"last_day": "Mon"})
    assert r_end.status_code == 200, r_end.text

    pv = client.get(f"/api/tracking/copy-forward/preview?week={week}", headers=admin_headers).json()
    # a real End on Monday leaves Tue-Fri red (5), so that row has a red Friday and does NOT copy;
    # only the plain row copies (qryTracking_Append_CopyTrackingForward: Fri flag Not In (5,8))
    assert pv["will_copy"] == 1 and pv["already_in_target"] == 0 and pv["ended_employees_to_free"] == 1

    r = client.post("/api/tracking/copy-forward", headers=admin_headers, json={"week": week})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["copied"] == 1 and out["skipped_existing"] == 0

    to_week = out["to_week"]
    scr = client.get(f"/api/tracking/edit-screen?week={to_week}", headers=admin_headers).json()
    rows = {x["employee_id"]: x for x in scr["rows"]}
    assert made[0]["EmployeeID"] not in rows          # red Friday did not copy
    assert made[1]["EmployeeID"] not in rows          # ended (red Tue-Fri) did not copy
    carried = rows[made[2]["EmployeeID"]]
    assert carried["bill_rate"] == 33 and carried["pay_rate"] == 21
    assert carried["total_hours"] == 0 and carried["hours_note"] in (None, "")   # fresh week
    assert all(v is None for v in carried["day_flags"].values())                 # flags reset
    # the ended employee was freed by End (Access status 16; "Available" stands in on the demo)
    emp = client.get(f"/api/employees/{made[1]['EmployeeID']}", headers=admin_headers).json()
    statuses = client.get("/api/lookups", headers=admin_headers).json().get("employee_statuses", [])
    by_id = {x.get("id"): x.get("label") for x in statuses}
    got = by_id.get(emp.get("EmEmployeeStatusID"), "")
    assert emp.get("EmEmployeeStatusID") == 16 or "avail" in str(got).lower(), (emp.get("EmEmployeeStatusID"), got)

    # re-run: nothing duplicates
    r2 = client.post("/api/tracking/copy-forward", headers=admin_headers, json={"week": week}).json()
    assert r2["copied"] == 0 and r2["skipped_existing"] == 1

    # a locked target week refuses, like every other change
    assert client.put(f"/api/menu/locks/{to_week}", headers=admin_headers, json={"locked": True}).status_code == 200
    assert client.post("/api/tracking/copy-forward", headers=admin_headers, json={"week": week}).status_code == 409
    client.put(f"/api/menu/locks/{to_week}", headers=admin_headers, json={"locked": False})

    # tidy: remove the staged rows so other tests see the shared database unchanged
    for t in made:
        client.delete(f"/api/tracking/{t['TrackingID']}", headers=admin_headers)
    for x in scr["rows"]:
        client.delete(f"/api/tracking/{x['tracking_id']}", headers=admin_headers)


# ---------------------------------------------------------------- actual e-mail delivery (no mocks)
def test_send_tracking_report_actual_smtp_delivery(client, admin_headers, monkeypatch):
    """Spins up a REAL local SMTP server (socket level) and proves the report e-mail is delivered
    over the wire: envelope, recipients, subject and the Excel attachment bytes."""
    import base64
    import socket
    import socketserver
    import threading

    messages = []

    class SMTPHandler(socketserver.StreamRequestHandler):
        def handle(self):
            def send(line):
                self.wfile.write((line + "\r\n").encode())
            send("220 localtest ESMTP")
            mail_from, rcpts, data = None, [], None
            while True:
                raw = self.rfile.readline()
                if not raw:
                    return
                line = raw.decode("utf-8", "replace").strip()
                up = line.upper()
                if up.startswith("EHLO") or up.startswith("HELO"):
                    self.wfile.write(b"250-localtest\r\n250 OK\r\n")
                elif up.startswith("MAIL FROM"):
                    mail_from = line.split(":", 1)[1].strip(); send("250 OK")
                elif up.startswith("RCPT TO"):
                    rcpts.append(line.split(":", 1)[1].strip()); send("250 OK")
                elif up == "DATA":
                    send("354 go ahead")
                    chunks = []
                    while True:
                        dl = self.rfile.readline()
                        if dl in (b".\r\n", b".\n", b""):
                            break
                        chunks.append(dl)
                    data = b"".join(chunks)
                    messages.append({"from": mail_from, "rcpts": list(rcpts), "data": data})
                    send("250 accepted")
                elif up == "QUIT":
                    send("221 bye"); return
                else:
                    send("250 OK")

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), SMTPHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
        monkeypatch.setattr(settings, "smtp_port", port)
        monkeypatch.setattr(settings, "smtp_username", None)
        monkeypatch.setattr(settings, "smtp_from", "tracking@mclabor.example")
        monkeypatch.setattr(settings, "smtp_starttls", False)  # trusted local relay for the test
        r = client.post("/api/menu/send-tracking-report", headers=admin_headers,
                        json={"recipients": ["office@example.com", "ray@example.com"]})
        assert r.status_code == 200, r.text
        assert len(messages) == 1
        msgd = messages[0]
        assert "tracking@mclabor.example" in msgd["from"]
        assert any("office@example.com" in x for x in msgd["rcpts"]) and any("ray@example.com" in x for x in msgd["rcpts"])
        text = msgd["data"].decode("utf-8", "replace")
        assert "Job Assignments for Week Ending" in text
        assert "Tracking Report for Week Ending" in text  # the Access attachment name
        # the attachment is a real xlsx: find the base64 body and check the zip magic
        b64 = "".join(l for l in text.splitlines() if l and " " not in l and len(l) > 60)
        blob = base64.b64decode(b64[: len(b64) - len(b64) % 4])
        assert blob[:2] == b"PK"
    finally:
        srv.shutdown()
        srv.server_close()
