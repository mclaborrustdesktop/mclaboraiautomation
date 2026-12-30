"""Two lanes (2026-12-30). The first load of the full mirror on 2026-12-29 sent all 298 tables as one export that loads all or nothing; one slow request undid it
and the tables the screens read went stale with it. Since then the office sends two kinds of export and the website loads each on its own:

  core  - the tables the screens read (required_schema.json), every table in every export; exactly what was synchronized before the full mirror;
  extra - every other table of the office database; an export carries any number of them (a batch of the first load, or the tables that changed).

Each lane has its own lock, its own remembered state and its own transaction, and the extra lane writes nothing into the run history (the banner's "last updated").
Rows go to the database in small requests, and a load has its own statement time limit."""
from __future__ import annotations

import itertools
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import event

from app import syncagent, syncmirror, syncspec, uploadsync
from tests.test_access_export import write_export
from tests.test_full_mirror import _only
from tests.test_upload_sync import _mirror_counts, _rewrite_manifest, _upload, mirror_engine, source_url, upload_env  # noqa: F401 - fixtures

X1, X2, X3 = "tblCustomerSalesHistory", "tblCustomerFutureCallNotes", "tblEmployeeCallNumberNotes"
N = 300


_tick = itertools.count(1)


def _export(folder, source_url, **kw):
    # every export of a test gets its own second (the export id is its time stamp), in rising order
    return write_export(folder, source_url, when=datetime.now(timezone.utc) + timedelta(seconds=2 * next(_tick)), **kw)


def _send(client, upload_env, source_url, mirror_engine, name, **kw):
    folder = _export(upload_env / name, source_url, **kw)
    eid, r = _upload(client, folder)
    assert r.status_code == 200, r.text
    return eid, uploadsync.process(eid, engine=mirror_engine)


def _core_counts(engine) -> dict:
    core = syncspec.lane_tables("core")
    return {t: n for t, n in _mirror_counts(engine).items() if t in core}


def test_the_lanes_split_the_office_database_without_overlap():
    core, extra, everything = syncspec.lane_tables("core"), syncspec.lane_tables("extra"), syncspec.approved_tables()
    assert core == syncspec.screen_tables() and len(core) == 86 and sum(map(len, core.values())) == 977       # the core lane is what was synchronized before
    assert not set(core) & set(extra) and set(core) | set(extra) == set(everything) and len(extra) == 212
    assert all(set(core[t]) <= set(everything[t]) for t in core) and all(extra[t] == everything[t] for t in extra)
    assert syncspec.manifest_lane({}) == "core" and syncspec.manifest_lane({"lane": "extra"}) == "extra"


def test_extra_batches_load_on_their_own_and_leave_the_core_lane_alone(client, upload_env, source_url, mirror_engine):
    core_id, final = _send(client, upload_env, source_url, mirror_engine, "c1")
    assert final["state"] == "done" and final["tables"] == 86 and final["mode"] == "full", final
    core_before, runs_before = _core_counts(mirror_engine), [r["id"] for r in syncmirror.recent_runs(50)]
    assert _mirror_counts(mirror_engine)[X1] == 0
    core_state = (uploadsync.upload_dir() / "state.db").read_bytes()

    # batch 1 of the extra lane's first load: two tables
    eid1, final = _send(client, upload_env, source_url, mirror_engine, "x1", lane="extra", only=[X1, X2], tweak=_only(X1, 1, N))
    assert final["state"] == "done" and final["lane"] == "extra" and final["tables"] == 2 and final["upserted"] == N, final
    assert _mirror_counts(mirror_engine)[X1] == N
    # batch 2: another table; the lane's state already exists, the new table is still loaded completely
    eid2, final = _send(client, upload_env, source_url, mirror_engine, "x2", lane="extra", only=[X3], tweak=_only(X3, 1, 40))
    assert final["state"] == "done" and final["tables"] == 1 and final["mode"] == "incremental" and _mirror_counts(mirror_engine)[X3] == 40, final

    assert _core_counts(mirror_engine) == core_before                                             # no core table was touched
    assert [r["id"] for r in syncmirror.recent_runs(50)] == runs_before                           # and the run history (the banner's "last updated") has no new entry
    assert (uploadsync.upload_dir() / "state.db").read_bytes() == core_state                      # the core lane's remembered state is byte for byte the same
    assert (uploadsync.upload_dir() / "state-extra.db").exists()
    assert uploadsync.lane_state("extra")["export_id"] == eid2 and uploadsync.lane_state("core")["export_id"] == core_id

    # the core lane goes on as before: the rows in the extra tables do not disturb its count check
    _, final = _send(client, upload_env, source_url, mirror_engine, "c2")
    assert final["state"] == "done" and final["mode"] == "incremental" and final["tables"] == 86, final
    assert _mirror_counts(mirror_engine)[X1] == N and _mirror_counts(mirror_engine)[X3] == 40
    # a changed extra table is sent again alone: new rows arrive, rows that are gone are removed (within the deletion guard)
    _, final = _send(client, upload_env, source_url, mirror_engine, "x3", lane="extra", only=[X1], tweak=_only(X1, 11, N))
    assert final["state"] == "done" and final["upserted"] == 10 and final["deleted"] == 10 and _mirror_counts(mirror_engine)[X1] == N, final


def test_a_rejected_extra_load_changes_nothing_for_the_core_lane(client, upload_env, source_url, mirror_engine):
    _, final = _send(client, upload_env, source_url, mirror_engine, "c1")
    assert final["state"] == "done"
    _, final = _send(client, upload_env, source_url, mirror_engine, "x1", lane="extra", only=[X1], tweak=_only(X1, 1, N))
    assert final["state"] == "done"
    before, last = _mirror_counts(mirror_engine), syncmirror.status()["last_run"]
    _, final = _send(client, upload_env, source_url, mirror_engine, "x2", lane="extra", only=[X1], tweak=_only(X1, 10_001, N))     # every remembered row gone: not believed
    assert final["state"] == "rejected", final
    assert _mirror_counts(mirror_engine) == before
    assert syncmirror.status()["last_run"] == last and last["status"] == "success"               # the website's "last run" is still the core lane's good one
    _, final = _send(client, upload_env, source_url, mirror_engine, "c2")
    assert final["state"] == "done", final                                                        # and the core lane loads as if nothing had happened


def test_a_table_in_the_wrong_lane_and_an_unknown_lane_are_refused(client, upload_env, source_url):
    folder = _export(upload_env / "w1", source_url)                                          # a core export that claims to be an extra one
    _rewrite_manifest(folder, lambda m: m.update(lane="extra"))
    _, r = _upload(client, folder)
    assert r.status_code == 422 and "not an approved table of the extra lane" in r.text
    folder = _export(upload_env / "w2", source_url, lane="extra", only=[X1])                # an extra table sent as a core export
    _rewrite_manifest(folder, lambda m: m.pop("lane"))
    _, r = _upload(client, folder)
    assert r.status_code == 422 and "missing from the export" in r.text
    folder = _export(upload_env / "w3", source_url, lane="extra", only=[X1])
    _rewrite_manifest(folder, lambda m: m.update(lane="other"))
    _, r = _upload(client, folder)
    assert r.status_code == 422 and "unknown lane" in r.text
    folder = _export(upload_env / "w4", source_url, lane="extra", only=[X1])                # an extra table with a column too few is refused like a core one
    _rewrite_manifest(folder, lambda m: m["tables"][X1]["columns"].pop())
    _, r = _upload(client, folder)
    assert r.status_code == 422 and "columns differ" in r.text


def test_each_lane_has_its_own_lock(upload_env):
    try:
        assert uploadsync._take_processing_lock("a", "extra")
        assert not uploadsync._take_processing_lock("b", "extra")       # one load at a time in a lane
        assert uploadsync._take_processing_lock("c")                    # ... but a long extra load never makes a core upload wait
        assert not uploadsync._take_processing_lock("d")
    finally:
        uploadsync._release_processing_lock("extra")
        uploadsync._release_processing_lock()
    assert uploadsync._snapshot_key("core") != uploadsync._snapshot_key("extra") and len(uploadsync._snapshot_key("extra")) <= 12


def test_rows_go_to_the_database_in_small_requests(mirror_engine, monkeypatch):
    assert syncmirror.UPSERT_CHUNK == 100
    monkeypatch.setattr(syncmirror, "UPSERT_CHUNK", 7)
    syncmirror.bootstrap(mirror_engine)
    sizes: list[int] = []

    def seen(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("INSERT"):
            sizes.append(len(parameters) if executemany else 1)

    event.listen(mirror_engine, "before_cursor_execute", seen)
    try:
        pk = syncspec.primary_key(X1)
        assert syncmirror.upsert_rows(mirror_engine, X1, [{pk: i} for i in range(1, 21)]) == 20
    finally:
        event.remove(mirror_engine, "before_cursor_execute", seen)
    assert sizes == [7, 7, 6] and _mirror_counts(mirror_engine)[X1] == 20


def test_a_load_counts_only_the_tables_it_carries(mirror_engine):
    syncmirror.bootstrap(mirror_engine)
    assert set(syncmirror.row_counts(mirror_engine, {X1, X2})) == {X1, X2} and len(syncmirror.row_counts(mirror_engine)) == 298
    rep = {"per_table": {X1: {"source_rows": 0}}}
    assert uploadsync.reconcile_counts(rep, mirror_engine, {X1}) == []
    assert syncagent.QuietTarget(engine=mirror_engine).begin_run("full", "anything") == 0       # no entry in the run history
    assert json.dumps(uploadsync.lane_state("extra")) == "null"
