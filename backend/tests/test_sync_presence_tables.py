"""Presence tables (syncagent.PRESENCE_TABLES - tblConcurrentOfficeStaff only): who is signed in to the office application. The list is empty whenever nobody is
signed in and its rows are replaced with every sign-in, so an empty list and a full replacement are both loaded. Every other table keeps its limits: an empty
normal table and an empty rebuild table (tblAlerts) are still refused."""
from __future__ import annotations

from sqlalchemy import text

from app import syncagent, syncspec, uploadsync
from tests.test_access_export import write_export
from tests.test_upload_sync import _mirror_counts, _upload, mirror_engine, source_url, upload_env  # noqa: F401 - fixtures

P = "tblConcurrentOfficeStaff"
N = 300          # well above the guard's floor of 100 rows, so the normal limits would bite


def _only(target: str, first_key: int, count: int):
    """tweak(): replace ``target`` by ``count`` rows with keys first_key.. (all other tables unchanged)."""
    pk = syncspec.primary_key(target)

    def tweak(table, rows, cols):
        if table != target:
            return rows, cols
        return [{**{c: None for c in cols}, pk: first_key + i} for i in range(count)], cols
    return tweak


def _both(*tweaks):
    def tweak(table, rows, cols):
        for t in tweaks:
            rows, cols = t(table, rows, cols)
        return rows, cols
    return tweak


def _load(client, upload_env, source_url, mirror_engine, name, tweak):
    folder = write_export(upload_env / name, source_url, tweak=tweak)
    eid, r = _upload(client, folder)
    assert r.status_code == 200, r.text
    return uploadsync.process(eid, engine=mirror_engine)


def _keys(engine, table):
    with engine.connect() as conn:
        return {int(r[0]) for r in conn.execute(text(f'SELECT "{syncspec.primary_key(table)}" FROM "{table}"'))}


def _others(counts):
    return {t: n for t, n in counts.items() if t != P}


def test_only_tblconcurrentofficestaff_is_a_presence_table():
    assert syncagent.PRESENCE_TABLES == frozenset({P})
    assert syncagent.REBUILD_TABLES == frozenset({"tblAlerts", "tblQBOpenInvoices", "ListIndexes", "ListRelationships", "TableFields", "TableRecordCounts", "RelativeTableSizes",
                                                 "tblWeeklyProfitAndLossReport", "tblClusterCommissions", "tblClusterCommissionOnOthers", "tblClusterCommissionsCluster",
                                                 "tblLicensedEmployeeSearch", "tblLicensedEmployeeSearchImportFields", "tblContractWithPermissions"})   # full mirror 2026-12-29: + the rebuilt lists among the new tables
    assert syncagent.MAX_SHRINK == 0.10 and syncagent.MAX_SHRINK_ROWS == 100


def test_an_empty_presence_table_is_loaded_and_fills_again(client, upload_env, source_url, mirror_engine):
    assert _load(client, upload_env, source_url, mirror_engine, "p1", _only(P, 1, N))["state"] == "done"
    assert _keys(mirror_engine, P) == set(range(1, N + 1))
    before = _mirror_counts(mirror_engine)
    final = _load(client, upload_env, source_url, mirror_engine, "p2", _only(P, 1, 0))               # nobody is signed in
    assert final["state"] == "done" and final["mode"] == "incremental", final
    assert _keys(mirror_engine, P) == set()
    assert _others(_mirror_counts(mirror_engine)) == _others(before)                                  # no other table moved
    assert _load(client, upload_env, source_url, mirror_engine, "p3", _only(P, 501, 2))["state"] == "done"   # someone signs in again
    assert _keys(mirror_engine, P) == {501, 502}


def test_a_full_replacement_of_the_presence_table_is_loaded(client, upload_env, source_url, mirror_engine):
    assert _load(client, upload_env, source_url, mirror_engine, "q1", _only(P, 1, N))["state"] == "done"
    final = _load(client, upload_env, source_url, mirror_engine, "q2", _only(P, 10_001, 3))           # every key new, 99 % fewer rows
    assert final["state"] == "done", final
    assert _keys(mirror_engine, P) == {10_001, 10_002, 10_003}


def test_an_empty_normal_table_is_still_refused_also_next_to_an_empty_presence_table(client, upload_env, source_url, mirror_engine):
    assert _load(client, upload_env, source_url, mirror_engine, "r1", _only(P, 1, N))["state"] == "done"
    before = _mirror_counts(mirror_engine)
    assert before["tblTracking"] > 0
    final = _load(client, upload_env, source_url, mirror_engine, "r2", _both(_only(P, 1, 0), _only("tblTracking", 1, 0)))
    assert final["state"] == "rejected", final
    assert any(p.startswith("tblTracking") and "EMPTY" in p for p in final["problems"]), final["problems"]
    assert not any(p.startswith(P) for p in final["problems"]), final["problems"]
    assert _mirror_counts(mirror_engine) == before                                                    # nothing changed, the presence rows included


def test_an_empty_rebuild_table_is_still_refused(client, upload_env, source_url, mirror_engine):
    assert _load(client, upload_env, source_url, mirror_engine, "s1", _only("tblAlerts", 1, N))["state"] == "done"
    before = _mirror_counts(mirror_engine)
    final = _load(client, upload_env, source_url, mirror_engine, "s2", _only("tblAlerts", 1, 0))
    assert final["state"] == "rejected", final
    assert any(p.startswith("tblAlerts") and "EMPTY" in p for p in final["problems"]), final["problems"]
    assert _mirror_counts(mirror_engine) == before
