"""The export upload from a staff PC (routers/sync.py upload endpoints + uploadsync): key and lockout, file and manifest
validation (approved tables and columns, checksums, size, gzip), processing into the mirror, nothing-new, the access log,
and that the data files never stay on disk. Uses the export written by test_access_export's helper."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app import syncmirror, syncspec, uploadsync
from app.config import settings
from tests.test_access_export import write_export  # noqa: F401 - the export writer (same shape as the PowerShell utility)

KEY = "u" * 40
H = {"X-Upload-Key": KEY}


@pytest.fixture
def upload_env(client, tmp_path, monkeypatch, source_url):
    monkeypatch.setattr(settings, "sync_api_key", "k" * 40)
    monkeypatch.setattr(settings, "upload_api_key", KEY)
    monkeypatch.setattr(settings, "sync_upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "sync_expected_source", "LIVE-HOST/McLabor via Access export")
    monkeypatch.setattr(uploadsync, "start_processing", lambda eid: None)   # the tests run process() inline instead of in a thread
    with syncmirror._session() as s:
        s.query(syncmirror.SyncRun).delete()
        s.query(uploadsync.UploadLog).delete()
        s.commit()
    yield tmp_path
    with syncmirror._session() as s:
        s.query(syncmirror.SyncRun).delete()
        s.query(uploadsync.UploadLog).delete()
        s.commit()


@pytest.fixture
def mirror_engine(tmp_path):
    """The website's own mirror database (on the real website: its PostgreSQL); here a fresh SQLite file."""
    from app import database

    eng = database.make_engine(f"sqlite:///{tmp_path / 'mirror.db'}")
    yield eng
    eng.dispose()


@pytest.fixture(scope="module")
def source_url(tmp_path_factory):
    from app import synthdb

    url = f"sqlite:///{tmp_path_factory.mktemp('src') / 'synthetic.db'}"
    synthdb.build(url, scale=0.01, quiet=True)
    return url


def _upload(client, folder: Path, headers=H, skip_table: str | None = None, check_sha: bool = True):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    eid = manifest["export_id"]
    for table, info in manifest["tables"].items():
        if table == skip_table:
            continue
        r = client.put(f"/api/sync/upload/{eid}/tables/{table}", content=(folder / info["file"]).read_bytes(), headers={**headers, "Content-Type": "application/gzip"})
        assert r.status_code == 200, r.text
        if check_sha:
            assert r.json()["sha256"] == info["sha256"]
    return eid, client.post(f"/api/sync/upload/{eid}/manifest", json=manifest, headers=headers)


def _count(url: str, table: str) -> int:
    with create_engine(url).connect() as conn:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM [{table}]")).scalar())


def test_endpoints_do_not_exist_without_a_distinct_upload_key(client, monkeypatch):
    monkeypatch.setattr(settings, "sync_api_key", "k" * 40)
    monkeypatch.setattr(settings, "upload_api_key", None)
    assert client.get("/api/sync/upload-ping", headers=H).status_code == 404
    monkeypatch.setattr(settings, "upload_api_key", "k" * 40)   # same as the sync key: not accepted
    assert client.get("/api/sync/upload-ping", headers=H).status_code == 404


def test_wrong_keys_are_logged_and_locked_out(client, upload_env):
    assert client.get("/api/sync/upload-ping", headers=H).status_code == 200
    codes = [client.get("/api/sync/upload-ping", headers={"X-Upload-Key": "wrong"}).status_code for _ in range(uploadsync.LOCK_FAILURES + 1)]
    assert codes[: uploadsync.LOCK_FAILURES] == [401] * uploadsync.LOCK_FAILURES and codes[-1] == 429
    r = client.get("/api/sync/upload-ping", headers=H)   # even the right key is refused while locked
    assert r.status_code == 429 and r.headers.get("retry-after")
    entries = uploadsync.log_entries(50)
    assert sum(e["action"] == "auth-failed" for e in entries) >= uploadsync.LOCK_FAILURES
    assert all("u" * 10 not in (e["detail"] or "") for e in entries)   # never the key


def test_a_full_upload_is_validated_processed_and_cleaned_up(client, upload_env, source_url, mirror_engine):
    folder = write_export(upload_env / "exp", source_url)
    eid, r = _upload(client, folder)
    assert r.status_code == 200 and r.json()["state"] == "processing"
    final = uploadsync.process(eid, engine=mirror_engine)   # what the background thread does (run inline here)
    assert final["state"] == "done", final
    assert final["tables"] == len(syncspec.approved_tables()) and final["mode"] == "full" and final["warnings"] == []
    assert final["integrity_problems"] == []                      # the post-load count reconciliation found every table equal
    for table in ("tblEmployee", "tblCustomer", "tblProject", "tblTracking"):
        with mirror_engine.connect() as conn:
            n = conn.execute(text(f"SELECT COUNT(*) FROM [{table}]")).scalar()
        assert n == _count(source_url, table)
    st = client.get(f"/api/sync/upload/{eid}", headers=H).json()
    assert st["state"] == "done" and st["upserted"] == final["upserted"]
    assert not (Path(settings.sync_upload_dir) / eid / "tables").exists()   # data files removed, status kept
    runs = syncmirror.recent_runs(5)
    assert runs and runs[0]["status"] == "success" and runs[0]["source"] == "LIVE-HOST/McLabor via Access export"
    actions = [e["action"] for e in uploadsync.log_entries(200)]
    assert "file" in actions and "manifest" in actions and "process" in actions


def test_count_reconciliation_names_every_difference(client, upload_env, source_url, mirror_engine):
    folder = write_export(upload_env / "exp", source_url)
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "done" and final["integrity_problems"] == []
    rep = {"per_table": {"tblEmployee": {"source_rows": _count(source_url, "tblEmployee") + 7}, "tblNoSuchTable": {"source_rows": 3}}}
    problems = uploadsync.reconcile_counts(rep, mirror_engine)
    assert any(p.startswith("tblEmployee: source") and "website" in p for p in problems)
    assert any(p.startswith("tblNoSuchTable: the website has no such table") for p in problems)
    assert any("the agent did not read that table" in p for p in problems)      # the other approved tables hold rows the report does not list


def test_the_same_export_again_is_nothing_new(client, upload_env, source_url, mirror_engine):
    folder = write_export(upload_env / "exp", source_url)
    eid, r = _upload(client, folder)
    assert uploadsync.process(eid, engine=mirror_engine)["state"] == "done"
    # re-upload the same export id: the website refuses because that upload is already closed
    r2 = client.put(f"/api/sync/upload/{eid}/tables/tblFeature", content=(folder / "tables" / "tblFeature.jsonl.gz").read_bytes(), headers=H)
    assert r2.status_code == 422
    # a new export id with identical content: processed, but nothing is sent ... the website reports it loaded nothing new
    folder2 = write_export(upload_env / "exp2", source_url)
    eid2, r = _upload(client, folder2)
    final = uploadsync.process(eid2, engine=mirror_engine)
    assert final["state"] == "done" and final["upserted"] == 0 and final["unchanged"] == final["source_rows"]


def test_refusals(client, upload_env, source_url):
    # a table that is not approved
    folder = write_export(upload_env / "exp", source_url)
    eid = json.loads((folder / "manifest.json").read_text())["export_id"]
    r = client.put(f"/api/sync/upload/{eid}/tables/tblSecret", content=gzip.compress(b"{}"), headers=H)
    assert r.status_code == 422
    # not gzip
    r = client.put(f"/api/sync/upload/{eid}/tables/tblFeature", content=b"plain text", headers=H)
    assert r.status_code == 422
    # a manifest for a file set with one file missing
    eid, r = _upload(client, folder, skip_table="tblTracking")
    assert r.status_code == 422 and "tblTracking" in r.text
    assert uploadsync.read_status(eid)["state"] == "failed"
    # a sensitive column inside an otherwise complete export
    def tweak(table, rows, columns):
        if table == "tblEmployee":
            columns = columns + ["SSNum"]
            for row in rows:
                row["SSNum"] = "000-00-0000"
        return rows, columns

    folder = write_export(upload_env / "exp3", source_url, tweak=tweak)
    eid, r = _upload(client, folder)
    assert r.status_code == 422 and "SSNum" in r.text
    # a tampered file: checksum differs from the manifest
    folder = write_export(upload_env / "exp4", source_url)
    path = folder / "tables" / "tblFeature.jsonl.gz"
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write(json.dumps({"FeatureID": 999999}) + "\n")
    eid, r = _upload(client, folder, check_sha=False)
    assert r.status_code == 422 and "checksum" in r.text
    # the upload id must have the export form
    r = client.put("/api/sync/upload/../../etc/tables/tblFeature", content=gzip.compress(b"{}"), headers=H)
    assert r.status_code in (404, 422)


def test_mirror_text_columns_are_unbounded():
    """Real office columns are often nvarchar(max) while the structure export only says 'nvarchar': the mirror must never
    truncate a value (found on 2026-11-28 with a customer note longer than 255 characters)."""
    from sqlalchemy import String

    md = syncspec.mirror_metadata()
    bounded = [(t.name, c.name, c.type.length) for t in md.tables.values() for c in t.columns if type(c.type) is String and c.type.length not in (None, 36)]
    assert bounded == []


def test_the_access_log_is_for_administrators_only(client, upload_env, admin_headers):
    assert client.get("/api/sync/uploads").status_code in (401, 403)
    r = client.get("/api/sync/uploads", headers=admin_headers)
    assert r.status_code == 200 and "items" in r.json()
