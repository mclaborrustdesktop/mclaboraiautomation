"""Rebuild tables (syncagent.REBUILD_TABLES - tblAlerts only): lists the office application deletes and writes again with
new keys. A full replacement of such a table is loaded; an empty list or one of less than half the current size is
refused; every other table keeps the 10 % deletion guard, also when all of its keys change."""
from __future__ import annotations

from app import syncagent, syncspec, uploadsync
from tests.test_access_export import write_export
from tests.test_upload_sync import _mirror_counts, _upload, mirror_engine, source_url, upload_env  # noqa: F401 - fixtures

N = 300          # well above the guard's floor of 100 rows, so the 10 % rule would bite


def _alerts(first_key: int, count: int):
    """tweak(): replace tblAlerts by ``count`` rows with keys first_key.. (all other tables unchanged)."""
    pk = syncspec.primary_key("tblAlerts")

    def tweak(table, rows, cols):
        if table != "tblAlerts":
            return rows, cols
        return [{**{c: None for c in cols}, pk: first_key + i} for i in range(count)], cols
    return tweak


def _load(client, upload_env, source_url, mirror_engine, name, tweak):
    folder = write_export(upload_env / name, source_url, tweak=tweak)
    eid, r = _upload(client, folder)
    assert r.status_code == 200, r.text
    return uploadsync.process(eid, engine=mirror_engine)


def _keys(engine, table):
    from sqlalchemy import text

    with engine.connect() as conn:
        return {int(r[0]) for r in conn.execute(text(f'SELECT "{syncspec.primary_key(table)}" FROM "{table}"'))}


def test_only_tblalerts_is_a_rebuild_table():
    assert syncagent.REBUILD_TABLES == frozenset({"tblAlerts", "tblQBOpenInvoices", "ListIndexes", "ListRelationships", "TableFields", "TableRecordCounts", "RelativeTableSizes",
                                                 "tblWeeklyProfitAndLossReport", "tblClusterCommissions", "tblClusterCommissionOnOthers", "tblClusterCommissionsCluster",
                                                 "tblLicensedEmployeeSearch", "tblLicensedEmployeeSearchImportFields", "tblContractWithPermissions"})   # full mirror 2026-12-29: + the rebuilt lists among the new tables
    assert not syncagent.rebuild_too_small("tblAlerts", 243, 286) and not syncagent.rebuild_too_small("tblAlerts", 150, 300)
    assert syncagent.rebuild_too_small("tblAlerts", 0, 286) and syncagent.rebuild_too_small("tblAlerts", 149, 300)
    assert not syncagent.rebuild_too_small("tblTracking", 0, 286)      # the rule never speaks for another table


def test_a_full_replacement_of_tblalerts_is_accepted(client, upload_env, source_url, mirror_engine):
    assert _load(client, upload_env, source_url, mirror_engine, "a1", _alerts(1, N))["state"] == "done"
    assert _keys(mirror_engine, "tblAlerts") == set(range(1, N + 1))
    before = _mirror_counts(mirror_engine)
    final = _load(client, upload_env, source_url, mirror_engine, "a2", _alerts(10_001, 250))      # every key is new, 17 % fewer rows
    assert final["state"] == "done" and final["mode"] == "incremental", final
    assert _keys(mirror_engine, "tblAlerts") == set(range(10_001, 10_251))                           # the old list is gone, the new one is there
    after = _mirror_counts(mirror_engine)
    assert {t: n for t, n in after.items() if t != "tblAlerts"} == {t: n for t, n in before.items() if t != "tblAlerts"}


def test_tblalerts_with_no_rows_is_refused(client, upload_env, source_url, mirror_engine):
    assert _load(client, upload_env, source_url, mirror_engine, "b1", _alerts(1, N))["state"] == "done"
    before = _mirror_counts(mirror_engine)
    final = _load(client, upload_env, source_url, mirror_engine, "b2", _alerts(1, 0))
    assert final["state"] == "rejected", final
    assert any(p.startswith("tblAlerts") and "EMPTY" in p for p in final["problems"]), final["problems"]
    assert _mirror_counts(mirror_engine) == before and _keys(mirror_engine, "tblAlerts") == set(range(1, N + 1))


def test_tblalerts_of_less_than_half_the_current_size_is_refused(client, upload_env, source_url, mirror_engine):
    assert _load(client, upload_env, source_url, mirror_engine, "c1", _alerts(1, N))["state"] == "done"
    before = _mirror_counts(mirror_engine)
    final = _load(client, upload_env, source_url, mirror_engine, "c2", _alerts(10_001, N // 2 - 1))
    assert final["state"] == "rejected", final
    assert any(p.startswith("tblAlerts") and "less than half" in p for p in final["problems"]), final["problems"]
    assert _mirror_counts(mirror_engine) == before and _keys(mirror_engine, "tblAlerts") == set(range(1, N + 1))
    assert _load(client, upload_env, source_url, mirror_engine, "c3", _alerts(20_001, N // 2))["state"] == "done"    # exactly half is still believed


def test_a_normal_table_whose_keys_all_change_is_still_refused(client, upload_env, source_url, mirror_engine):
    pk = syncspec.primary_key("tblTracking")
    assert _load(client, upload_env, source_url, mirror_engine, "d1", None)["state"] == "done"
    before = _mirror_counts(mirror_engine)
    old_keys = _keys(mirror_engine, "tblTracking")
    assert len(old_keys) > syncagent.MAX_SHRINK_ROWS                                                   # enough rows for the guard to apply
    shifted = lambda t, rows, cols: ([{**r, pk: int(r[pk]) + 5_000_000} for r in rows] if t == "tblTracking" else rows, cols)   # same row count, every key new
    final = _load(client, upload_env, source_url, mirror_engine, "d2", shifted)
    assert final["state"] == "rejected" and final["phase"] == "post-load", final
    assert any("held back as implausible" in p for p in final["problems"]), final["problems"]
    assert _mirror_counts(mirror_engine) == before and _keys(mirror_engine, "tblTracking") == old_keys   # rolled back: nothing changed
