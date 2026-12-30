"""Full mirror (2026-12-29, the owner's decision): the website mirrors EVERY table and column of the office database.

* the spec is the whole database (298 tables); what the screens were approved to read before (86 tables / 977 columns) is a
  subset of it, with the same keys and the same column types (add-only: no column of the existing mirror changes);
* SSN, bank account / routing number and passwords are HELD: columns of the mirror that arrive empty until the office
  switches them on with one setting; an export that carries them is loaded, with a recorded note;
* a table without an integer key is keyed by a row number;
* the rebuilt lists among the new tables may be replaced completely, every other new table keeps the 10 % deletion guard.
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import Integer, Text

from app import syncagent, syncspec, syncstage, uploadsync
from tests.test_access_export import write_export
from tests.test_upload_sync import _mirror_counts, _upload, mirror_engine, source_url, upload_env  # noqa: F401 - fixtures

ROOT = Path(__file__).resolve().parents[2]
N = 300          # well above the guard's floor of 100 rows, so the 10 % rule would bite


def test_the_spec_is_the_whole_office_database():
    approved = syncspec.approved_tables()
    assert len(approved) == 298 and sum(len(c) for c in approved.values()) == 3399      # 3,396 columns of the server + 3 row-number keys
    screens = syncspec.screen_tables()
    assert len(screens) == 86 and sum(len(c) for c in screens.values()) == 977            # what the screens read is unchanged ...
    assert all(set(cols) <= set(approved[t]) for t, cols in screens.items())                # ... and is part of the mirror
    for t in ("tblCustomerSalesHistory", "tblCustomerFutureCallNotes", "tblEmployeeCallNumberNotes", "tblEmployeeRates", "tblCustomerPermits", "tblPayrollCheckNotes"):
        assert t in approved and syncspec.primary_key(t) in approved[t]


def test_the_schema_files_agree():
    src = json.loads((ROOT / "tools" / "prod-check" / "mirror_schema.json").read_text(encoding="utf-8"))
    assert json.loads((ROOT / "backend" / "app" / "_data" / "mirror_schema.json").read_text(encoding="utf-8")) == src
    from app._schema_data import MIRROR_SCHEMA

    assert MIRROR_SCHEMA == src                                                               # the copy that travels with the app


def test_the_columns_the_mirror_already_had_keep_their_key_and_type():
    from app._schema_data import STRUCTURE
    from app.synthdb import _sa_type

    md = syncspec.mirror_metadata()
    for table, cols in syncspec.screen_tables().items():
        pk = syncspec.primary_key(table)
        assert [c.name for c in md.tables[table].primary_key.columns] == [pk]
        for col in cols:
            if col == pk:
                assert isinstance(md.tables[table].c[col].type, Integer)
                continue
            before = _sa_type(col, STRUCTURE.get(table.lower(), {}).get(col.lower(), "nvarchar"))
            now = md.tables[table].c[col].type
            assert type(now) is (Text if type(before).__name__ == "String" else type(before)), (table, col)
    assert syncspec.primary_key("tblEmployeeB") == "EmployeeID"                               # still read by the 1:1 link column


def test_every_column_named_like_a_secret_is_held():
    held = syncspec.held_columns()
    looks = {(t, c) for t, cols in syncspec.approved_tables().items() for c in cols if syncspec.HELD_NAME.search(c)}
    assert looks == {(t, c) for t, cols in held.items() for c in cols} and len(looks) == 6
    md = syncspec.mirror_metadata()
    assert all(c in md.tables[t].c for t, c in looks)                                         # the columns exist, so switching them on needs no deploy
    assert not any(syncspec.primary_key(t) in cols for t, cols in held.items())


def test_tables_without_an_integer_key_are_keyed_by_a_row_number():
    keyed = {t: syncspec.row_key(t) for t in syncspec.approved_tables() if syncspec.row_key(t)}
    assert keyed == {"RelativeTableSizes": ["TableName", "TableRecordCount", "TableSize"], "WebCustomerSavedView": ["UserKey", "Slot"], "WebEmployeeSavedView": ["UserKey", "Slot"]}
    md = syncspec.mirror_metadata()
    for t, order in keyed.items():
        assert syncspec.primary_key(t) == "MirrorRowID" and [c.name for c in md.tables[t].primary_key.columns] == ["MirrorRowID"]
        assert all(c in md.tables[t].c for c in order)


def _only(table: str, first_key: int, count: int, extra: dict | None = None):
    pk = syncspec.primary_key(table)

    def tweak(t, rows, cols):
        if t != table:
            return rows, cols
        return [{**{c: None for c in cols}, **(extra or {}), pk: first_key + i} for i in range(count)], cols
    return tweak


def _load(client, upload_env, source_url, mirror_engine, name, tweak, table=None):
    # the tables added by the full mirror travel on the extra lane, one or a few per export (tests/test_sync_lanes.py); without a table: a core export
    folder = write_export(upload_env / name, source_url, tweak=tweak, **({"lane": "extra", "only": [table]} if table else {}))
    eid, r = _upload(client, folder)
    assert r.status_code == 200, r.text
    return uploadsync.process(eid, engine=mirror_engine)


def test_a_new_table_loads_and_a_rebuilt_list_among_them_may_be_replaced(client, upload_env, source_url, mirror_engine):
    t = "tblWeeklyProfitAndLossReport"
    assert t in syncagent.REBUILD_TABLES
    assert _load(client, upload_env, source_url, mirror_engine, "f1", _only(t, 1, N), t)["state"] == "done"
    assert _mirror_counts(mirror_engine)[t] == N
    final = _load(client, upload_env, source_url, mirror_engine, "f2", _only(t, 10_001, 250), t)   # every key is new, 17 % fewer rows
    assert final["state"] == "done" and final["mode"] == "incremental", final
    assert _mirror_counts(mirror_engine)[t] == 250


def test_every_other_new_table_keeps_the_deletion_guard(client, upload_env, source_url, mirror_engine):
    t = "tblCustomerSalesHistory"
    assert t not in syncagent.REBUILD_TABLES and t not in syncagent.PRESENCE_TABLES
    assert _load(client, upload_env, source_url, mirror_engine, "g1", _only(t, 1, N), t)["state"] == "done"
    before = _mirror_counts(mirror_engine)
    final = _load(client, upload_env, source_url, mirror_engine, "g2", _only(t, 10_001, N), t)     # same size, but every remembered row is gone
    assert final["state"] == "rejected", final
    assert _mirror_counts(mirror_engine) == before                                                   # the website keeps what it had
    final = _load(client, upload_env, source_url, mirror_engine, "g3", _only(t, 1, 0), t)          # emptied
    assert final["state"] == "rejected" and _mirror_counts(mirror_engine) == before


def test_held_columns_arrive_empty_and_a_switched_on_export_is_noted(client, upload_env, source_url, mirror_engine):
    from sqlalchemy import text

    final = _load(client, upload_env, source_url, mirror_engine, "h1", None)
    assert final["state"] == "done" and not [w for w in final["warnings"] if "held columns" in w]
    with mirror_engine.connect() as conn:
        assert conn.execute(text('SELECT COUNT(*) FROM "tblEmployee" WHERE "SSNum" IS NOT NULL OR "BankAccountNumber" IS NOT NULL OR "BankRoutingNumber" IS NOT NULL')).scalar() == 0
    # the office switches the held columns on (settings.json withholdSecrets = false): the next export carries values and the load says so
    final = _load(client, upload_env, source_url, mirror_engine, "h2", _only("tblWebsiteAccess", 1, 3, {"WebsiteAccessPassword": "test-value"}), "tblWebsiteAccess")
    assert final["state"] == "done", final
    assert [w for w in final["warnings"] if "held columns ON" in w and "tblWebsiteAccess (3 cells)" in w], final["warnings"]


def test_the_note_counts_only_filled_held_cells(tmp_path):
    p = tmp_path / "t.jsonl.gz"
    import gzip

    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write('{"EmployeeID":1,"SSNum":null}\n{"EmployeeID":2,"SSNum":"x","BankAccountNumber":"y"}\n')
    assert syncstage._scan(p, "EmployeeID", ("SSNum", "BankAccountNumber"))["held_filled"] == 2
    assert syncstage._scan(p, "EmployeeID")["held_filled"] == 0
