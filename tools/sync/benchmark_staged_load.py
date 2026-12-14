"""Benchmark of the complete staged load (synthetic data only, local PostgreSQL, never the office or Railway):

    synthetic McLabor-shaped source (app.synthdb, scale x the real row counts)  ->  export folder exactly like Export-ApprovedTables.ps1 writes it
    ->  pre-flight  ->  ONE-transaction load into PostgreSQL 16 (pgserver)  ->  count reconciliation  ->  commit
    then a second run of a NEW export with 1 % of the rows changed (the daily case) and a third identical run (nothing changed).

    cd backend ; .venv\\Scripts\\python.exe ..\\tools\\sync\\benchmark_staged_load.py <workdir> [scale]

Measures seconds per phase, export size, rows, and the peak memory (resident set) of the loading process. The EXPORT step on a staff PC (Microsoft Access links to the live
server) is not part of this benchmark: it needs the live source and is measured by the first approved run (the 33-table export took 39.6 s / 49 MB on 2026-11-28)."""
from __future__ import annotations

import gzip
import json
import os
import sys
import threading
import time
from pathlib import Path

work = Path(sys.argv[1]).resolve()
scale = float(sys.argv[2]) if len(sys.argv) > 2 else 0.25
work.mkdir(parents=True, exist_ok=True)
os.environ.update(DATA_SOURCE="demo", ACCESS_MODE="open", MCLABOR_ENV_FILE="none", SEED_ON_STARTUP="false",
                  DATABASE_URL=f"sqlite:///{(work / 'app.db').as_posix()}", WEB_AUTH_DATABASE_URL=f"sqlite:///{(work / 'web.db').as_posix()}")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

import psutil  # noqa: E402
import pgserver  # noqa: E402

from app import database, syncagent, syncmirror, syncspec, syncstage, synthdb  # noqa: E402
from app.config import settings  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from tests.test_access_export import write_export  # noqa: E402

proc = psutil.Process()
peak = {"rss": 0}
stop = threading.Event()


def sampler():
    while not stop.is_set():
        peak["rss"] = max(peak["rss"], proc.memory_info().rss)
        time.sleep(0.2)


threading.Thread(target=sampler, daemon=True).start()
R: dict = {"scale": scale}


def phase(name):
    class _P:
        def __enter__(self):
            self.t = time.perf_counter()

        def __exit__(self, *a):
            R[name + "_s"] = round(time.perf_counter() - self.t, 1)
            R[name + "_peak_rss_mb"] = round(peak["rss"] / 1e6)
    return _P()


src = f"sqlite:///{(work / 'synthetic.db').as_posix()}"
if not (work / "synthetic.db").exists():
    with phase("generate_source"):
        counts = synthdb.build(src, scale=scale, quiet=True)
    R["source_rows"] = sum(counts.values())
R["tables"] = len(syncspec.approved_tables())

with phase("export_files"):
    exp1 = write_export(work / "exports", src)
R["export_mb"] = round(sum(p.stat().st_size for p in (exp1 / "tables").glob("*.gz")) / 1e6, 1)
m1 = json.loads((exp1 / "manifest.json").read_text(encoding="utf-8"))
R["export_rows"] = m1["row_total"]

import logging  # noqa: E402

logging.getLogger("pgserver").handlers = [logging.NullHandler()]
pg = pgserver.get_server(str(work / "pg"))
uri = pg.get_uri().rsplit("/", 1)[0] + "/bench"
pg.psql("CREATE DATABASE bench;") if "bench" not in (pg.psql("SELECT datname FROM pg_database;") or "") else None
engine = database.make_engine(uri.replace("postgresql://", "postgresql+psycopg://", 1))
syncmirror.bootstrap(engine)


def staged_load(folder: Path, label: str):
    state = syncagent.State(work / f"state-{label}.db")
    if label != "first":
        state = syncagent.State(work / "state-first.db")
    t0 = time.perf_counter()
    source = syncagent.ExportSource(folder, max_age_hours=36)
    with phase(f"{label}_preflight"):
        problems = syncstage.preflight(source, syncmirror.row_counts(engine), state.get_meta("last_latest_activity"))
    R[f"{label}_preflight_problems"] = [str(p) for p in problems]
    if syncstage.blocking(problems, source.export_id):
        return
    conn = engine.connect()
    tx = conn.begin()
    with phase(f"{label}_load"):
        rep = syncagent.run(source, syncagent.DirectTarget(engine=syncstage.TxEngine(conn)), state, full=(label == "first"))
    with phase(f"{label}_reconcile"):
        from app import uploadsync
        post = uploadsync.reconcile_counts(rep, syncstage.TxEngine(conn))
    if post:
        tx.rollback()
        R[f"{label}_rolled_back"] = post[:5]
    else:
        tx.commit()
    conn.close()
    state.set_meta("last_export_id", source.export_id)
    R[f"{label}_total_s"] = round(time.perf_counter() - t0, 1)
    R[f"{label}_upserted"], R[f"{label}_unchanged"], R[f"{label}_deleted"] = rep["upserted"], rep["unchanged"], rep["deleted"]


staged_load(exp1, "first")
R["mirror_rows_after_first"] = sum(max(0, n) for n in syncmirror.row_counts(engine).values())

# the daily case: a NEW export in which about 1 % of the tracking and employee rows changed
def tweak(table, rows, cols):
    if table in ("tblTracking", "tblEmployee"):
        for i, r in enumerate(rows):
            if i % 100 == 0:
                for c in ("HoursNote", "EmNote5", "EmFirstName"):
                    if c in r and isinstance(r[c], str):
                        r[c] = r[c] + "."
                        break
    return rows, cols


time.sleep(1.1)
exp2 = write_export(work / "exports", src, tweak=tweak)
staged_load(exp2, "daily")
R["peak_rss_mb"] = round(peak["rss"] / 1e6)
stop.set()
(work / "benchmark.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
print(json.dumps(R, indent=1))
