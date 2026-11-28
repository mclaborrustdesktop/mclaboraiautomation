"""Writes approved-columns.json next to this file: the 33 approved tables, their key column and approved columns, in the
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


def build() -> dict:
    spec = json.loads(syncspec.REQUIRED.read_text(encoding="utf-8"))
    approved = syncspec.approved_tables()
    tables = []
    for table in syncspec.table_order():
        cols = approved[table]
        types = {c: spec["tables"][table][c] for c in cols}
        tables.append({"name": table, "key": syncspec.primary_key(table), "columns": cols, "types": types})
    body = {"format": "mclabor-access-export/1", "source": "tools/prod-check/required_schema.json via backend/app/syncspec.py",
            "sensitive_never_exported": syncspec.sensitive_columns(), "tables": tables}
    digest = hashlib.sha256(json.dumps(tables, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
    body["spec_hash"] = digest
    return body


def main() -> int:
    body = build()
    text = json.dumps(body, indent=1)
    changed = not OUT.exists() or OUT.read_text(encoding="utf-8") != text
    OUT.write_text(text, encoding="utf-8")
    n_cols = sum(len(t["columns"]) for t in body["tables"])
    print(f"{OUT.name}: {len(body['tables'])} tables, {n_cols} columns, spec_hash {body['spec_hash']} ({'updated' if changed else 'unchanged'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
