"""Writes approved-columns.json next to this file: the approved tables, their key column and approved columns, in the
agent's table order. Export-ApprovedTables.ps1 (the staff-PC utility) reads it, so the utility can never select a
column that backend/app/syncspec.py does not approve. Regenerate after any change of required_schema.json:

    backend\\.venv\\Scripts\\python.exe tools\\access-export\\build_spec.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent.parent / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("MCLABOR_ENV_FILE", "none")

from app import syncspec  # noqa: E402

OUT = HERE / "approved-columns.json"
LOCAL_SYNC = HERE.parent / "local-sync"
SIMPLE = {"int": "int", "smallint": "int", "tinyint": "int", "bigint": "int", "bit": "bool", "money": "number", "smallmoney": "number", "decimal": "number", "numeric": "number",
          "float": "number", "real": "number", "datetime": "datetime", "datetime2": "datetime", "smalldatetime": "datetime", "date": "date"}


def _entry(table: str, cols: list[str], types: dict) -> dict:
    entry = {"name": table, "key": syncspec.primary_key(table), "columns": cols, "types": types}
    if syncspec.row_key(table):      # no integer key in the table: the exporter numbers the rows in this order and that number is the key
        entry["rowKey"] = syncspec.row_key(table)
    return entry


def _body(source: str, tables: list[dict], **more) -> dict:
    body = {"format": "mclabor-access-export/1", "source": source, **more, "tables": tables}
    body["spec_hash"] = hashlib.sha256(json.dumps(tables, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
    return body


def build() -> dict:
    """The CORE lane: the tables the website's screens read, with the columns approved for them. Every sync run exports all of them."""
    required = json.loads(syncspec.REQUIRED.read_text(encoding="utf-8"))["tables"]
    mirror = syncspec.mirror_spec()["tables"]
    core = syncspec.lane_tables(syncspec.CORE)
    tables = []
    for table in syncspec.table_order():
        if table not in core:
            continue
        cols = core[table]
        # a column approved before the full mirror keeps the type name it always had in this file; a widened table's new columns get the simple type
        types = {c: required[table][c] if c in required.get(table, {}) else SIMPLE.get(mirror[table]["columns"][c].lower(), "text") for c in cols}
        tables.append(_entry(table, cols, types))
    return _body("tools/prod-check/required_schema.json via backend/app/syncspec.py (core lane: the tables the screens read)", tables, lane="core",
                 held_until_switched_on={t: c for t, c in syncspec.held_columns().items() if t in core and set(c) & set(core[t])})


def build_extra() -> dict:
    """The EXTRA lane: every other table of the office database, all columns. Sent on its own, a few tables at a time."""
    mirror = syncspec.mirror_spec()["tables"]
    extra = syncspec.lane_tables(syncspec.EXTRA)
    tables = [_entry(t, extra[t], {c: SIMPLE.get(mirror[t]["columns"][c].lower(), "text") for c in extra[t]}) for t in syncspec.table_order() if t in extra]
    return _body("tools/prod-check/mirror_schema.json via backend/app/syncspec.py (extra lane: every table the screens do not read yet)", tables, lane="extra",
                 held_until_switched_on={t: c for t, c in syncspec.held_columns().items() if t in extra})


def main() -> int:
    body = build()
    text = json.dumps(body, indent=1)
    changed = not OUT.exists() or OUT.read_text(encoding="utf-8") != text
    OUT.write_text(text, encoding="utf-8")
    (LOCAL_SYNC / OUT.name).write_text(text, encoding="utf-8")                      # the sync job on the office PC reads the same list
    extra = build_extra()
    (LOCAL_SYNC / "extra-columns.json").write_text(json.dumps(extra, indent=1), encoding="utf-8")
    held = {"note": "Columns that travel as NULL until the owner switches them on: SSN, bank account / routing number, passwords. The export selects NULL in their place, so the "
                    "values do not leave the server. ONE switch: settings.json \"withholdSecrets\" (true = held, the default; false = exported from the next run on).",
            "tables": syncspec.held_columns()}
    (LOCAL_SYNC / "held-columns.json").write_text(json.dumps(held, indent=2), encoding="utf-8")
    for name, b in ((OUT.name, body), ("extra-columns.json", extra)):
        print(f"{name}: {len(b['tables'])} tables, {sum(len(t['columns']) for t in b['tables'])} columns, spec_hash {b['spec_hash']}" + (f" ({'updated' if changed else 'unchanged'})" if b is body else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
