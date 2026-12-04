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
    assert r.status_code == 404 and "tools/office-docs" in r.json()["detail"]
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
