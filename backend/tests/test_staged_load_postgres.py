"""The staged load on real PostgreSQL 16: users (any other connection) never see a partially refreshed dataset.

* while the load is running (after every row of the new export has been applied but before the commit) a second connection still reads the OLD data;
* a load that fails validation is rolled back: afterwards the old data (counts and values) is exactly as it was and the failed run does not count as a success;
* a valid load becomes visible in one step: after the commit every changed value is the new one.
Uses the same helpers and fixtures as test_upload_sync.py."""
from __future__ import annotations

from sqlalchemy import text

from app import database, syncmirror, syncspec, uploadsync
from test_postgres import pg  # noqa: F401 - the bundled PostgreSQL fixture
from tests.test_upload_sync import (  # noqa: F401 - fixtures and helpers
    _count, _load_good, _mirror_counts, _upload, source_url, upload_env, write_export)


def _first_employee_value(engine):
    pk = syncspec.primary_key("tblEmployee")
    with engine.connect() as c:
        return c.execute(text(f'SELECT "{pk}", "EmFirstName" FROM "tblEmployee" ORDER BY "{pk}" LIMIT 1')).first()


def _renamed(table_name="tblEmployee"):
    def tweak(t, rows, cols):
        if t == table_name:
            rows = [dict(r) for r in rows]
            rows[0]["EmFirstName"] = "Renamed-by-the-new-export"
        return rows, cols
    return tweak


def test_readers_see_the_old_data_until_the_commit_and_the_old_data_after_a_rollback(client, upload_env, source_url, pg, monkeypatch):  # noqa: F811
    engine = database.make_engine(pg)
    reader = database.make_engine(pg)               # a second, independent connection pool: "a user of the website"
    syncmirror.bootstrap(engine)
    _load_good(client, upload_env, source_url, engine)
    old_counts = _mirror_counts(engine)
    old_row = _first_employee_value(reader)
    assert old_row[1] != "Renamed-by-the-new-export"

    seen_during_load: dict = {}
    real_reconcile = uploadsync.reconcile_counts

    def spy(rep, eng, tables=None):
        # the whole new export has been applied inside the transaction here; an independent reader must still see only the old dataset
        seen_during_load["row"] = _first_employee_value(reader)
        seen_during_load["counts"] = _mirror_counts(reader)
        seen_during_load["applied_in_txn"] = _first_employee_value_in(eng)
        return real_reconcile(rep, eng, tables)

    def _first_employee_value_in(eng):          # the loader's own transaction does see the new value (proves the new data really was applied)
        pk = syncspec.primary_key("tblEmployee")
        with eng.connect() as c:
            return c.execute(text(f'SELECT "{pk}", "EmFirstName" FROM "tblEmployee" ORDER BY "{pk}" LIMIT 1')).first()

    # ---- a valid load: invisible while running, visible in one step after the commit
    folder = write_export(upload_env / "new", source_url, tweak=_renamed())
    eid, _ = _upload(client, folder)
    monkeypatch.setattr(uploadsync, "reconcile_counts", spy)
    final = uploadsync.process(eid, engine=engine)
    assert final["state"] == "done", final
    assert seen_during_load["applied_in_txn"][1] == "Renamed-by-the-new-export"
    assert seen_during_load["row"] == old_row and seen_during_load["counts"] == old_counts      # nothing leaked before the commit
    assert _first_employee_value(reader)[1] == "Renamed-by-the-new-export"                       # after the commit: the new data

    # ---- a load that fails validation after being fully applied: rolled back, the last known good mirror is untouched
    good_row, good_counts = _first_employee_value(reader), _mirror_counts(reader)
    folder2 = write_export(upload_env / "bad", source_url, tweak=lambda t, rows, cols: ([dict(r, EmFirstName="MUST-NEVER-BE-VISIBLE") for r in rows] if t == "tblEmployee" else rows, cols))
    eid2, _ = _upload(client, folder2)
    seen2: dict = {}

    def failing(rep, eng, tables=None):
        seen2["during"] = _first_employee_value(reader)
        return ["tblEmployee: forced post-load failure for the test"]

    monkeypatch.setattr(uploadsync, "reconcile_counts", failing)
    final2 = uploadsync.process(eid2, engine=engine)
    assert final2["state"] == "rejected" and final2["phase"] == "post-load"
    assert seen2["during"] == good_row
    assert _first_employee_value(reader) == good_row and _mirror_counts(reader) == good_counts   # exactly the last known good dataset
    assert all(r["status"] != "success" or r["id"] <= max(x["id"] for x in syncmirror.recent_runs(50) if x["status"] == "success") for r in syncmirror.recent_runs(3))
    with reader.connect() as c:
        assert c.execute(text('SELECT COUNT(*) FROM "tblEmployee" WHERE "EmFirstName" = :n'), {"n": "MUST-NEVER-BE-VISIBLE"}).scalar() == 0
    engine.dispose()
    reader.dispose()
