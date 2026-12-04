"""The prepared production write-back (OFF by default): queueing on the search-only site, the admin
gate, the office applier's plan/apply logic against a stand-in office database, and the mark flow."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

from app.config import settings

TOOL = Path(__file__).resolve().parents[2] / "tools" / "office-writeback" / "apply_writeback.py"
spec = importlib.util.spec_from_file_location("apply_writeback", TOOL)
applier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(applier)


def _staging_token(staff_id: int, admin: bool) -> dict[str, str]:
    import jwt
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    return {"Authorization": "Bearer " + jwt.encode(
        {"sub": str(staff_id), "env": "staging", "admin": admin, "initials": "RW",
         "iat": now, "exp": now + timedelta(minutes=5)},
        settings.jwt_secret, algorithm=settings.jwt_algorithm)}


def test_queue_only_when_enabled_and_admin(client, admin_headers, monkeypatch):
    from app import webstore

    monkeypatch.setattr(settings, "data_source", "staging")   # like production
    monkeypatch.setattr(settings, "site_mode", "search-only")
    assert settings.search_only
    # OFF by default: the usual 423
    assert client.put("/api/tracking/1", headers=_staging_token(1, True), json={"BillRate": 51}).status_code == 423

    monkeypatch.setattr(settings, "writeback_queue", True)
    # an administrator's edit is QUEUED (202), never written anywhere
    r = client.put("/api/tracking/1", headers=_staging_token(1, True), json={"BillRate": 51.5, "expected_version": "x"})
    assert r.status_code == 202 and r.json()["queued"] is True
    qid = r.json()["queue_id"]
    # a non-administrator still gets the 423
    assert client.put("/api/tracking/1", headers=_staging_token(2, False), json={"BillRate": 9}).status_code == 423
    # and so does a tokenless request
    assert client.put("/api/tracking/1", json={"BillRate": 9}).status_code == 423

    pend = [w for w in webstore.list_writes(status="pending") if w["id"] == qid]
    assert pend and pend[0]["table"] == "tblTracking" and pend[0]["record_id"] == 1
    assert json.loads(pend[0]["payload"])["BillRate"] == 51.5

    # the office applier reports back through the sync router (upload key); the queue rows live in
    # the web store, independent of the business-data environment
    monkeypatch.setattr(settings, "data_source", "demo")
    monkeypatch.setattr(settings, "site_mode", "full")
    monkeypatch.setattr(settings, "sync_api_key", "s" * 48)
    monkeypatch.setattr(settings, "upload_api_key", "u" * 48)
    assert client.post(f"/api/sync/writeback/{qid}/mark", json={"status": "applied", "result": "ok"}).status_code == 401
    r = client.get("/api/sync/writeback", headers={"X-Upload-Key": "u" * 48})
    assert r.status_code == 200 and any(w["id"] == qid for w in r.json()["items"])
    assert client.post(f"/api/sync/writeback/{qid}/mark", headers={"X-Upload-Key": "u" * 48},
                       json={"status": "applied", "result": "applied by test"}).status_code == 200
    done = [w for w in webstore.list_writes() if w["id"] == qid][0]
    assert done["status"] == "applied" and done["result"] == "applied by test"

    # the administrator sees the queue on the website
    r = client.get("/api/menu/writeback", headers=admin_headers)
    assert r.status_code == 200 and any(w["id"] == qid for w in r.json()["items"])


def test_applier_plans_and_applies_with_backup(tmp_path):
    # a stand-in office tblTracking
    db = sqlite3.connect(tmp_path / "office.db")
    db.execute("CREATE TABLE tblTracking (TrackingID INTEGER PRIMARY KEY, BillRate REAL, MonStatusFlagID INT, HoursNote TEXT)")
    db.execute("INSERT INTO tblTracking VALUES (7, 30.0, NULL, NULL)")
    db.commit()

    entries = [
        {"id": 1, "method": "PUT", "path": "/api/tracking/7", "table": "tblTracking", "record_id": 7,
         "payload": json.dumps({"BillRate": 44.25, "MonStatusFlagID": 2, "expected_version": "v"})},
        {"id": 2, "method": "PUT", "path": "/api/tracking/7", "table": "tblTracking", "record_id": 7,
         "payload": json.dumps({"NotAColumn": 1})},                       # refused: unknown field
        {"id": 3, "method": "DELETE", "path": "/api/tracking/999", "table": "tblOther", "record_id": 999,
         "payload": None},                                                # refused: table
    ]
    # SQLite placeholders use the same ? syntax as pyodbc
    backup = str(tmp_path / "backup.jsonl")
    marks: list[tuple[int, str]] = []
    results = applier.apply_entries(entries, db, apply=True, backup_path=backup,
                                    mark=lambda i, st, res: marks.append((i, st)))
    assert [(r[0], r[1]) for r in results] == [(1, "applied"), (2, "skipped"), (3, "skipped")]
    row = db.execute("SELECT BillRate, MonStatusFlagID FROM tblTracking WHERE TrackingID = 7").fetchone()
    assert row == (44.25, 2)
    lines = [json.loads(l) for l in open(backup, encoding="utf-8")]
    assert lines and lines[0]["TrackingID"] == 7 and lines[0]["row"]["BillRate"] == "30.0"  # the pre-change backup
    assert (1, "applied") in marks and (2, "skipped") in marks

    # dry-run changes nothing
    db.execute("UPDATE tblTracking SET BillRate = 30.0 WHERE TrackingID = 7")
    db.commit()
    results = applier.apply_entries(entries[:1], db, apply=False, backup_path=backup)
    assert results[0][1] == "dry-run"
    assert db.execute("SELECT BillRate FROM tblTracking WHERE TrackingID = 7").fetchone()[0] == 30.0
    db.close()


def test_queue_covers_create_and_delete(client, monkeypatch):
    """New (POST) and Delete (DELETE) queue exactly like updates - the full This Week write set."""
    from app import webstore

    monkeypatch.setattr(settings, "data_source", "staging")
    monkeypatch.setattr(settings, "site_mode", "search-only")
    monkeypatch.setattr(settings, "writeback_queue", True)
    hdrs = _staging_token(1, True)
    r = client.post("/api/tracking", headers=hdrs,
                    json={"EmployeeID": 3, "CustomerID": 2, "ProjectID": 4, "WeekEndingDate": "2026-12-11",
                          "PayRate": 20, "BillRate": 30})
    assert r.status_code == 202 and r.json()["queued"]
    r2 = client.delete("/api/tracking/55", headers=hdrs)
    assert r2.status_code == 202 and r2.json()["queued"]
    rows = {w["id"]: w for w in webstore.list_writes()}
    assert rows[r.json()["queue_id"]]["method"] == "POST" and rows[r.json()["queue_id"]]["record_id"] is None
    assert rows[r2.json()["queue_id"]]["method"] == "DELETE" and rows[r2.json()["queue_id"]]["record_id"] == 55
