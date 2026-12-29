r"""Writes tools/prod-check/mirror_schema.json: EVERY table and column of the office database (SERVER-1 McLabor), which is what the
website mirrors since 2026-12-29 (the owner's decision: 100 % of the database, view only).

    backend\.venv\Scripts\python.exe tools\prod-check\build_mirror_schema.py <schema dump.json>
    backend\.venv\Scripts\python.exe tools\prod-check\build_schema_data.py          (embeds it in the app)
    backend\.venv\Scripts\python.exe tools\access-export\build_spec.py              (the exporter's column list)

The schema dump is a list of {table, key, pk, columns: [{c, t}]} read from INFORMATION_SCHEMA with SELECT statements: names and
types only, never a value.

Rules:
  * the 977 columns approved before keep exactly the type the mirror already uses (add-only: no column of the mirror changes);
  * every other column takes the SQL Server's own type;
  * a table without a single integer key gets a row number (MirrorRowID) in a fixed order as its key (ROW_KEYS);
  * HELD_COLUMNS (SSN, bank account / routing number, passwords) are part of the mirror but travel as NULL until the owner
    switches them on in the office (settings.json "withholdSecrets": false). One setting, one step.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tools" / "prod-check" / "mirror_schema.json"
SYNTHETIC_KEY = "MirrorRowID"
# tables without a single integer key: the order that numbers their rows
ROW_KEYS = {"RelativeTableSizes": ["TableName", "TableRecordCount", "TableSize"], "WebCustomerSavedView": ["UserKey", "Slot"], "WebEmployeeSavedView": ["UserKey", "Slot"]}
# keys the mirror already uses that are not the server's primary key (tblEmployeeB is read by EmployeeID, the 1:1 link)
KEY_OVERRIDES = {"tblEmployeeB": "EmployeeID"}
HELD_COLUMNS = {
    "tblEmployee": ["BankAccountNumber", "BankRoutingNumber", "SSNum"],
    "tblOfficeStaff": ["OfficeStaffPassword"],
    "SettingsBE": ["DatapayPassword"],
    "tblWebsiteAccess": ["WebsiteAccessPassword"],
}
# every column whose NAME says SSN, account / routing number or password must be on the held list (checked here and in the tests)
HELD_NAME = re.compile(r"(SSN|SSNum|[Ss]ocialSec|[Rr]outingN|[Aa]ccountNumber|[Aa]cctNum|[Pp]assword|[Pp]asswd|[Pp]wd)")


def as_list(x):
    return x if isinstance(x, list) else ([] if x is None else [x])


def main(argv: list[str]) -> int:
    dump = json.loads(Path(argv[1]).read_text(encoding="utf-8-sig"))
    sys.path.insert(0, str(ROOT / "backend"))
    os.environ.setdefault("MCLABOR_ENV_FILE", "none")
    from app._schema_data import REQUIRED_SCHEMA, STRUCTURE

    old = REQUIRED_SCHEMA["tables"]
    tables: dict[str, dict] = {}
    for t in sorted(dump, key=lambda x: x["table"].lower()):
        name = t["table"]
        server_types = {c["c"]: c["t"] for c in as_list(t["columns"])}
        cols = {}
        for c in sorted(server_types):
            # a column the mirror already holds keeps the type it was created with
            cols[c] = STRUCTURE.get(name.lower(), {}).get(c.lower(), "nvarchar") if c in old.get(name, {}) else server_types[c]
        entry: dict = {}
        if name in ROW_KEYS:
            assert all(k in server_types for k in ROW_KEYS[name]), name
            cols[SYNTHETIC_KEY] = "int"
            entry["key"], entry["row_key"] = SYNTHETIC_KEY, ROW_KEYS[name]
        else:
            entry["key"] = KEY_OVERRIDES.get(name) or t["key"]
            assert entry["key"] in server_types, f"{name}: no integer key"
        missing = [c for c in old.get(name, {}) if c not in server_types]
        assert not missing, f"{name}: approved column(s) not on the server: {missing}"
        entry["columns"] = dict(sorted(cols.items()))
        tables[name] = entry
    assert not [t for t in old if t not in tables], "an approved table is missing on the server"
    for t, cs in HELD_COLUMNS.items():
        assert all(c in tables[t]["columns"] for c in cs), t
    unlisted = [(t, c) for t, e in tables.items() for c in e["columns"] if HELD_NAME.search(c) and c not in HELD_COLUMNS.get(t, [])]
    assert not unlisted, f"columns that look like a secret but are not on the held list: {unlisted}"
    body = {"database": "McLabor", "schema": "dbo",
            "source": "SERVER-1 McLabor, INFORMATION_SCHEMA read 2026-12-29 (names and types only)",
            "synthetic_key": SYNTHETIC_KEY, "held_columns": {t: sorted(c) for t, c in sorted(HELD_COLUMNS.items())}, "tables": tables}
    OUT.write_text(json.dumps(body, indent=1), encoding="utf-8")
    n_cols = sum(len(e["columns"]) for e in tables.values())
    print(f"{OUT.name}: {len(tables)} tables, {n_cols} columns ({len(ROW_KEYS)} row-number keys), {sum(len(c) for c in HELD_COLUMNS.values())} held; "
          f"{len(tables) - len(old)} tables and {n_cols - sum(len(v) for v in old.values())} columns more than before")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
