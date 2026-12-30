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


def build() -> dict:
    mirror = syncspec.mirror_spec()["tables"]
    approved = syncspec.approved_tables()
    tables = []
    for table in syncspec.table_order():
        cols = approved[table]
        entry = {"name": table, "key": syncspec.primary_key(table), "columns": cols, "types": {c: SIMPLE.get(mirror[table]["columns"][c].lower(), "text") for c in cols}}
        if syncspec.row_key(table):      # no integer key in the table: the exporter numbers the rows in this order and that number is the key
            entry["rowKey"] = syncspec.row_key(table)
        tables.append(entry)
    body = {"format": "mclabor-access-export/1", "source": "tools/prod-check/mirror_schema.json via backend/app/syncspec.py (every table and column of the office database)",
            "held_until_switched_on": syncspec.held_columns(), "tables": tables}
    digest = hashlib.sha256(json.dumps(tables, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
    body["spec_hash"] = digest
    return body


def main() -> int:
    body = build()
    text = json.dumps(body, indent=1)
    changed = not OUT.exists() or OUT.read_text(encoding="utf-8") != text
    OUT.write_text(text, encoding="utf-8")
    (LOCAL_SYNC / OUT.name).write_text(text, encoding="utf-8")                      # the sync job on the office PC reads the same list
    held = {"note": "Columns that travel as NULL until the owner switches them on: SSN, bank account / routing number, passwords. The export selects NULL in their place, so the "
                    "values do not leave the server. ONE switch: settings.json \"withholdSecrets\" (true = held, the default; false = exported from the next run on).",
            "tables": syncspec.held_columns()}
    (LOCAL_SYNC / "held-columns.json").write_text(json.dumps(held, indent=2), encoding="utf-8")
    n_cols = sum(len(t["columns"]) for t in body["tables"])
    print(f"{OUT.name}: {len(body['tables'])} tables, {n_cols} columns, spec_hash {body['spec_hash']} ({'updated' if changed else 'unchanged'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
