"""The export upload from a staff PC (routers/sync.py upload endpoints + uploadsync): key and lockout, file and manifest
validation (approved tables and columns, checksums, size, gzip), processing into the mirror, nothing-new, the access log,
and that the data files never stay on disk. Uses the export written by test_access_export's helper."""
from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone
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
        s.query(uploadsync.SyncStateSnapshot).delete()
        s.commit()
    yield tmp_path
    with syncmirror._session() as s:
        s.query(syncmirror.SyncRun).delete()
        s.query(uploadsync.UploadLog).delete()
        s.query(uploadsync.SyncStateSnapshot).delete()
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
    assert final["tables"] == len(syncspec.lane_tables("core")) and final["mode"] == "full" and final["warnings"] == []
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
    # a column outside the mirror's schema inside an otherwise complete export
    def tweak(table, rows, columns):
        if table == "tblEmployee":
            columns = columns + ["SSNumCopy"]
            for row in rows:
                row["SSNumCopy"] = "000-00-0000"
        return rows, columns

    folder = write_export(upload_env / "exp3", source_url, tweak=tweak)
    eid, r = _upload(client, folder)
    assert r.status_code == 422 and "SSNumCopy" in r.text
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


# ---- staging and validation: an invalid export can never replace the active mirror -----------------------------------------------------------------
def test_the_remembered_state_survives_a_deploy(client, upload_env, source_url, mirror_engine):
    """Round 68: a deploy starts a new container with an empty SYNC_UPLOAD_DIR. The copy of state.db kept in the database is put
    back, so the next load is incremental (nothing rewritten) instead of a full run of the whole mirror."""
    folder = write_export(upload_env / "exp", source_url)
    eid, r = _upload(client, folder)
    first = uploadsync.process(eid, engine=mirror_engine)
    assert first["state"] == "done" and first["mode"] == "full"
    with syncmirror._session() as s:
        snap = s.get(uploadsync.SyncStateSnapshot, settings.environment)
        assert snap is not None and snap.export_id == eid and snap.size > 0
    state_file = Path(settings.sync_upload_dir) / "state.db"
    state_file.unlink()                                              # the deploy: the container's /tmp is empty
    folder2 = write_export(upload_env / "exp2", source_url)
    eid2, r = _upload(client, folder2)
    final = uploadsync.process(eid2, engine=mirror_engine)
    assert state_file.exists()                                       # restored from the database
    assert final["state"] == "done" and final["mode"] == "incremental" and final["upserted"] == 0 and final["unchanged"] == final["source_rows"]
    assert any(e["action"] == "state" and e["outcome"] == "ok" for e in uploadsync.log_entries(20))


def test_without_the_copy_a_lost_state_still_means_a_full_run(client, upload_env, source_url, mirror_engine):
    folder = write_export(upload_env / "exp", source_url)
    eid, r = _upload(client, folder)
    assert uploadsync.process(eid, engine=mirror_engine)["state"] == "done"
    (Path(settings.sync_upload_dir) / "state.db").unlink()
    with syncmirror._session() as s:
        s.query(uploadsync.SyncStateSnapshot).delete()
        s.commit()
    folder2 = write_export(upload_env / "exp2", source_url)
    eid2, r = _upload(client, folder2)
    assert uploadsync.process(eid2, engine=mirror_engine)["mode"] == "full"     # the old behaviour: what the copy prevents


def _mirror_counts(engine) -> dict:
    return syncmirror.row_counts(engine)


def _rewrite_manifest(folder: Path, fn) -> None:
    p = folder / "manifest.json"
    m = json.loads(p.read_text(encoding="utf-8"))
    fn(m)
    p.write_text(json.dumps(m), encoding="utf-8")


def _load_good(client, upload_env, source_url, mirror_engine, **kw):
    folder = write_export(upload_env / "good", source_url, **kw)
    eid, r = _upload(client, folder)
    assert r.status_code == 200, r.text
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "done", final
    return folder, final


def test_a_row_count_mismatch_is_rejected_before_anything_is_written(client, upload_env, source_url, mirror_engine):
    _, _ = _load_good(client, upload_env, source_url, mirror_engine)
    before = _mirror_counts(mirror_engine)
    folder = write_export(upload_env / "bad", source_url)
    _rewrite_manifest(folder, lambda m: m["tables"]["tblEmployee"].update(rows=m["tables"]["tblEmployee"]["rows"] + 5))   # the file still matches its checksum
    eid, r = _upload(client, folder)
    assert r.status_code == 200
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and final["phase"] == "pre-flight"
    assert any("row-count mismatch" in p and p.startswith("tblEmployee") for p in final["problems"]), final
    assert _mirror_counts(mirror_engine) == before                                   # the active mirror is untouched


def test_unexpected_deletions_and_an_emptied_table_prevent_activation(client, upload_env, source_url, mirror_engine):
    _load_good(client, upload_env, source_url, mirror_engine)
    before = _mirror_counts(mirror_engine)
    folder = write_export(upload_env / "shrunk", source_url, tweak=lambda t, rows, cols: (rows[: len(rows) // 3] if t == "tblTracking" else [] if t == "tblCustomerContacts" else rows, cols))
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected"
    assert any(p.startswith("tblTracking") and "unexpected deletions" in p for p in final["problems"]), final["problems"]
    assert any(p.startswith("tblCustomerContacts") and "EMPTY" in p for p in final["problems"]), final["problems"]
    assert _mirror_counts(mirror_engine) == before


def _dup_first_row(table_name, count=2):
    """tweak for write_export: the first `count` rows of the table are written twice (real duplicate primary keys in the file)."""
    def tweak(t, rows, cols):
        return (rows + rows[:count] if t == table_name else rows), cols
    return tweak


def test_duplicate_primary_keys_are_never_loaded_silently_nor_overridable(client, upload_env, source_url, mirror_engine, monkeypatch):
    # duplicates in the file that the manifest does not declare: the export is not what it claims to be
    folder = write_export(upload_env / "d1", source_url, tweak=_dup_first_row("tblCustomer"))
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and any("manifest declares 0" in p for p in final["problems"]), final["problems"]
    # declared honestly, but the table is not known to carry duplicates: refused, and a complete authorization does not change that
    folder = write_export(upload_env / "d2", source_url, tweak=_dup_first_row("tblCustomer"))
    _rewrite_manifest(folder, lambda m: m["tables"]["tblCustomer"].update(duplicate_keys=2))
    eid, _ = _upload(client, folder)
    monkeypatch.setattr(settings, "sync_accept_export_id", eid)
    monkeypatch.setattr(settings, "sync_accept_by", "Ray")
    monkeypatch.setattr(settings, "sync_accept_reason", "testing that duplicates are never accepted")
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and any("not known to carry duplicates" in p for p in final["problems"]), final["problems"]
    assert sum(max(0, n) for n in _mirror_counts(mirror_engine).values()) == 0


def test_a_known_duplicate_table_loads_first_row_wins_and_says_so(client, upload_env, source_url, mirror_engine):
    folder = write_export(upload_env / "d3", source_url, tweak=_dup_first_row("tblEmployeeB"))
    _rewrite_manifest(folder, lambda m: m["tables"]["tblEmployeeB"].update(duplicate_keys=2))
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "done", final
    assert any(w.startswith("NOTE: tblEmployeeB: 2 duplicate primary key") and "FIRST row" in w for w in final["warnings"]), final["warnings"]
    assert _mirror_counts(mirror_engine)["tblEmployeeB"] == _count(source_url, "tblEmployeeB")     # each key once


def test_a_row_without_a_primary_key_or_unreadable_is_refused(client, upload_env, source_url, mirror_engine):
    def tweak(t, rows, cols):
        if t == "tblProject":
            rows = [dict(r) for r in rows]
            rows[0][syncspec.primary_key("tblProject")] = None
        return rows, cols
    folder = write_export(upload_env / "pk", source_url, tweak=tweak)
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and any("without a valid primary key" in p for p in final["problems"]), final["problems"]


def test_an_exceptional_export_needs_a_complete_recorded_authorization(client, upload_env, source_url, mirror_engine, monkeypatch):
    _load_good(client, upload_env, source_url, mirror_engine)
    before = _mirror_counts(mirror_engine)
    shrunk = lambda t, rows, cols: (rows[: len(rows) // 3] if t == "tblTracking" else rows, cols)   # noqa: E731
    folder = write_export(upload_env / "ex", source_url, tweak=shrunk)
    eid, _ = _upload(client, folder)
    # the id alone, or id + name without a reason, is not an authorization
    def attempt():
        if (uploadsync.read_status(eid) or {}).get("state") == "rejected":
            _upload(client, folder)
        return uploadsync.process(eid, engine=mirror_engine)["state"]
    monkeypatch.setattr(settings, "sync_accept_export_id", eid)
    assert attempt() == "rejected"
    monkeypatch.setattr(settings, "sync_accept_by", "Ray")
    assert attempt() == "rejected"
    monkeypatch.setattr(settings, "sync_accept_reason", "short")
    assert attempt() == "rejected"
    assert _mirror_counts(mirror_engine) == before
    # the export id, who, and a real reason: accepted for exactly this export, and the acceptance is traceable
    monkeypatch.setattr(settings, "sync_accept_reason", "tracking rows were purged on purpose by the office on 2026-12-14")
    eid_again, r = _upload(client, folder)          # the staff PC sends the same export again (a rejected export may be resent)
    assert eid_again == eid and r.status_code == 200, r.text
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "done" and any("ACCEPTED by Ray" in w for w in final["warnings"]), final
    log = uploadsync.log_entries(200)
    assert any(e["action"] == "override" and e["export_id"] == eid and "Ray" in (e["detail"] or "") and "purged on purpose" in (e["detail"] or "") for e in log)
    # a DIFFERENT export is not covered by that authorization
    folder2 = write_export(upload_env / "ex2", source_url, tweak=lambda t, rows, cols: (rows[: len(rows) // 5] if t == "tblTracking" else rows, cols))
    eid2, _ = _upload(client, folder2)
    assert uploadsync.process(eid2, engine=mirror_engine)["state"] == "rejected"


def test_old_data_is_accepted_when_the_website_holds_nothing_newer(client, upload_env, source_url, mirror_engine):
    """Round 66: the age of the data alone no longer blocks (a restored backup on the office PC is weeks old); only going backwards does."""
    old = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%S")
    folder = write_export(upload_env / "snap", source_url, latest_activity=old)
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "done", final
    assert sum(max(0, n) for n in _mirror_counts(mirror_engine).values()) > 0
    folder = write_export(upload_env / "nots", source_url, latest_activity=None)         # no time stamp at all: still refused (cannot be placed in time)
    eid, _ = _upload(client, folder)
    assert any("no 'latest activity'" in p for p in uploadsync.process(eid, engine=mirror_engine)["problems"])


def test_no_going_backwards_older_rejected_same_and_newer_accepted(client, upload_env, source_url, mirror_engine, monkeypatch):
    """Round 66 gate: an export whose newest record is OLDER than what the website holds is rejected (unless SYNC_ACCEPT_* authorizes exactly that export);
    the same newest record, or a newer one, is accepted - however old the data is."""
    base = datetime.now(timezone.utc) - timedelta(days=17)
    stamp = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S")          # noqa: E731
    _load_good(client, upload_env, source_url, mirror_engine, latest_activity=stamp(base))
    before = _mirror_counts(mirror_engine)
    folder = write_export(upload_env / "older", source_url, latest_activity=stamp(base - timedelta(hours=1)))
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and any("older than the data already on the website" in p for p in final["problems"]), final
    assert _mirror_counts(mirror_engine) == before
    folder = write_export(upload_env / "same", source_url, latest_activity=stamp(base))
    eid, _ = _upload(client, folder)
    assert uploadsync.process(eid, engine=mirror_engine)["state"] in ("done", "nothing_new")
    folder = write_export(upload_env / "newer", source_url, latest_activity=stamp(base + timedelta(hours=3)))
    eid, _ = _upload(client, folder)
    assert uploadsync.process(eid, engine=mirror_engine)["state"] in ("done", "nothing_new")
    # going back again (older than the newest record now on the website) is refused; the manual override still works for exactly that export
    folder = write_export(upload_env / "older2", source_url, latest_activity=stamp(base + timedelta(hours=1)))
    eid, _ = _upload(client, folder)
    assert uploadsync.process(eid, engine=mirror_engine)["state"] == "rejected"
    monkeypatch.setattr(settings, "sync_accept_export_id", eid)
    monkeypatch.setattr(settings, "sync_accept_by", "Ray")
    monkeypatch.setattr(settings, "sync_accept_reason", "restored an older backup on purpose for the test of the override")
    eid_again, r = _upload(client, folder)
    assert eid_again == eid and r.status_code == 200, r.text
    assert uploadsync.process(eid, engine=mirror_engine)["state"] in ("done", "nothing_new")


def test_going_back_in_time_and_the_wrong_server_are_refused(client, upload_env, source_url, mirror_engine, monkeypatch):
    _load_good(client, upload_env, source_url, mirror_engine)
    older = (datetime.now(timezone.utc) - timedelta(hours=40)).strftime("%Y-%m-%dT%H:%M:%S")
    folder = write_export(upload_env / "older", source_url, latest_activity=older)
    eid, _ = _upload(client, folder)
    assert any("older than the data already on the website" in p for p in uploadsync.process(eid, engine=mirror_engine)["problems"])
    monkeypatch.setattr(settings, "sync_expected_server", "SOMEWHERE-ELSE")
    folder = write_export(upload_env / "srv", source_url)
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and any("not the authorized 'SOMEWHERE-ELSE'" in p for p in final["problems"])
    # the pinned server, but the SQL Server itself answers as another one (a restored copy announced under the live name): refused
    monkeypatch.setattr(settings, "sync_expected_server", "LIVE-HOST")
    folder = write_export(upload_env / "srv2", source_url)
    _rewrite_manifest(folder, lambda m: m.update(server_reported="COMP-27\\SQLEXPRESS"))
    eid, _ = _upload(client, folder)
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and any("answers as 'comp-27'" in p and "restored copy" in p for p in final["problems"]), final["problems"]
    # an export without the SQL Server's own answer (an old exporter) is refused as soon as a server is pinned
    folder = write_export(upload_env / "srv3", source_url)
    _rewrite_manifest(folder, lambda m: m.pop("server_reported"))
    eid, _ = _upload(client, folder)
    assert any("no verified server identity" in p for p in uploadsync.process(eid, engine=mirror_engine)["problems"])


def test_a_failed_post_load_check_rolls_the_whole_load_back(client, upload_env, source_url, mirror_engine, monkeypatch):
    folder = write_export(upload_env / "rb", source_url)
    eid, _ = _upload(client, folder)
    monkeypatch.setattr(uploadsync, "reconcile_counts", lambda rep, eng, tables=None: ["tblEmployee: source 1, website 2 (forced for the test)"])
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "rejected" and final["phase"] == "post-load"
    assert sum(max(0, n) for n in _mirror_counts(mirror_engine).values()) == 0            # nothing of the trial load stayed in the mirror
    assert not (Path(settings.sync_upload_dir) / "state.db").exists()                      # the agent's remembered state did not advance
    assert all(r["status"] != "success" for r in syncmirror.recent_runs(5))                # no run is left claiming success (the banner stays honest)
    monkeypatch.undo()


def test_a_valid_export_is_committed_and_remembered(client, upload_env, source_url, mirror_engine):
    folder, final = _load_good(client, upload_env, source_url, mirror_engine)
    assert final["integrity_problems"] == [] and (Path(settings.sync_upload_dir) / "state.db").exists()
    assert not list(Path(settings.sync_upload_dir).glob("state-*.work.db"))                # no work file left behind
    assert sum(max(0, n) for n in _mirror_counts(mirror_engine).values()) > 0
