"""Export folder written straight from a SQL Server with the dedicated READ-ONLY login (no Microsoft Access in the way), in exactly the format the staging gates read.

    cd backend ; python -m app.sqlexport --out C:\\MCLaborExport [--label "SERVER-1/McLabor via SQL export"]

It reuses the agent's read-only source (`syncagent.Source`): SELECT-only guard, the server identity check of app/production.py (the instance must answer as the
expected server name), approved columns only, keyset paging. The result is `<out>\\export-<stamp>\\manifest.json` + `tables\\<table>.jsonl.gz` + `latest.txt`, with the SQL Server's
own answer (`server_reported` = @@SERVERNAME), the newest assignment time stamp and per-table row / duplicate counts / SHA-256, ready for `Upload-Export.ps1` and the website's
pre-flight (completeness, duplicates, source identity, age, deletions) and one-transaction load. Nothing is written to the database; nothing is uploaded by this module.

Difference from the Access exporter: the office summaries that need an Access query (the Health Ins alarm count) cannot be computed here, so `summaries` is empty."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from . import syncagent, syncspec
from .config import settings


def export(out_dir: str | Path, source_url: str | None = None, server_name: str | None = None, label: str | None = None) -> Path:
    out_dir = Path(out_dir)
    src = syncagent.Source(url=source_url)
    try:
        started = time.perf_counter()
        now = datetime.now(timezone.utc)
        stamp = now.strftime("%Y%m%d-%H%M%S")
        pc = os.environ.get("COMPUTERNAME", "SQL-EXPORT")
        name = f"export-{stamp}"
        work = out_dir / f"{name}.partial"
        (work / "tables").mkdir(parents=True)
        # who answers: the SQL Server's own name (never the host name we asked for)
        with src.engine.connect() as conn:
            if src.engine.dialect.name == "mssql":
                reported = str(conn.execute(text("SELECT CAST(@@SERVERNAME AS nvarchar(128))")).scalar())
                database = str(conn.execute(text("SELECT DB_NAME()")).scalar())
            else:
                reported, database = "sqlite (given)", server_name or "test"
            latest = conn.execute(text("SELECT MAX(AssignmentTimestamp) FROM tblTracking")).scalar()
            conn.rollback()
        base_name = (server_name or reported).split("\\")[0]
        tables: dict[str, dict] = {}
        total = total_dup = 0
        for table, cols in syncspec.lane_tables(syncspec.CORE).items():      # the core lane: what a complete export carries
            pk = syncspec.primary_key(table)
            path = work / "tables" / f"{table}.jsonl.gz"
            seen: set[int] = set()
            rows = dup = 0
            with gzip.open(path, "wt", encoding="utf-8", newline="\n") as f:
                for page in src.read(table, cols):
                    for raw in page:
                        row = {c: syncagent._canon(raw.get(c)) for c in cols}
                        key = row.get(pk)
                        if key is not None:
                            if int(key) in seen:
                                dup += 1
                            else:
                                seen.add(int(key))
                        f.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")
                        rows += 1
            tables[table] = {"file": f"tables/{table}.jsonl.gz", "rows": rows, "duplicate_keys": dup, "key": pk, "columns": list(cols),
                             "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
            total += rows
            total_dup += dup
        manifest = {"format": syncagent.ExportSource.FORMAT, "export_id": f"{stamp}-{pc}", "exported_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "pc": pc,
                    "access_file": "direct SQL export (no Access)", "server": base_name, "server_name": base_name, "server_reported": reported, "database": database,
                    "database_reported": database, "driver": "SQL Server (pyodbc)", "source_label": label or f"{base_name}/{database} via SQL export",
                    "latest_activity": latest.strftime("%Y-%m-%dT%H:%M:%S") if hasattr(latest, "strftime") else (str(latest) if latest else None),
                    "partial": False, "row_total": total, "duplicate_keys_total": total_dup, "seconds": round(time.perf_counter() - started, 1), "summaries": {}, "tables": tables}
        (work / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        final = out_dir / name
        work.rename(final)
        (out_dir / "latest.txt").write_text(name, encoding="ascii")
        return final
    finally:
        src.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.sqlexport", description="Write an export folder from the SQL Server with the read-only login.")
    ap.add_argument("--out", required=True)
    ap.add_argument("--source-url", help="a test source (sqlite:///...) instead of the environment's SQL Server")
    ap.add_argument("--server-name", help="name to announce (default: what the SQL Server answers)")
    ap.add_argument("--label", help='source label announced to the website (default "<server>/<database> via SQL export")')
    a = ap.parse_args(argv)
    folder = export(a.out, a.source_url, a.server_name, a.label)
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    print(f"EXPORT COMPLETE: {folder}  ({m['row_total']:,} rows, {m['seconds']} s, server answers as '{m['server_reported']}', newest assignment {m['latest_activity']})")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
