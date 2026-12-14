"""Benchmark of the staged load for a REAL export folder (written by Export-ApprovedTables.ps1): pre-flight, one-transaction load into a LOCAL PostgreSQL 16 (pgserver, never Railway,
never the office), count reconciliation and commit; then the same export again as the "nothing changed" daily case.  Prints seconds, rows and the peak memory only - no value of any row.

    cd backend ; .venv\\Scripts\\python.exe ..\\tools\\sync\\benchmark_real_export.py <export folder> <workdir>
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

export = Path(sys.argv[1]).resolve()
work = Path(sys.argv[2]).resolve()
work.mkdir(parents=True, exist_ok=True)
os.environ.update(DATA_SOURCE="demo", ACCESS_MODE="open", MCLABOR_ENV_FILE="none", SEED_ON_STARTUP="false",
                  DATABASE_URL=f"sqlite:///{(work / 'app.db').as_posix()}", WEB_AUTH_DATABASE_URL=f"sqlite:///{(work / 'web.db').as_posix()}")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

import psutil  # noqa: E402
import pgserver  # noqa: E402

from app import database, syncagent, syncmirror, syncstage, uploadsync  # noqa: E402

proc = psutil.Process()
peak = {"rss": 0}
stop = threading.Event()


def sampler():
    while not stop.is_set():
        peak["rss"] = max(peak["rss"], proc.memory_info().rss)
        time.sleep(0.2)


threading.Thread(target=sampler, daemon=True).start()
R: dict = {"export": export.name}
logging.getLogger("pgserver").handlers = [logging.NullHandler()]
pg = pgserver.get_server(str(work / "pg"))
uri = pg.get_uri().rsplit("/", 1)[0] + "/realbench"
try:
    pg.psql("CREATE DATABASE realbench;")
except Exception:  # noqa: BLE001
    pass
engine = database.make_engine(uri.replace("postgresql://", "postgresql+psycopg://", 1))
syncmirror.bootstrap(engine)

for label in ("first", "again"):
    state = syncagent.State(work / "state.db")
    t0 = time.perf_counter()
    source = syncagent.ExportSource(export, max_age_hours=10 ** 6)          # the age of THIS export is the point of the benchmark, not a gate
    R["manifest"] = {k: source.manifest.get(k) for k in ("server_name", "server_reported", "database_reported", "latest_activity", "exported_at", "row_total", "seconds")}
    t = time.perf_counter()
    problems = syncstage.preflight(source, syncmirror.row_counts(engine), state.get_meta("last_latest_activity"))
    R[f"{label}_preflight_s"] = round(time.perf_counter() - t, 1)
    R[f"{label}_preflight_problems"] = [f"{p.kind}: {p}"[:220] for p in problems]
    conn = engine.connect()
    tx = conn.begin()
    t = time.perf_counter()
    rep = syncagent.run(source, syncagent.DirectTarget(engine=syncstage.TxEngine(conn)), state, full=(label == "first"))
    R[f"{label}_load_s"] = round(time.perf_counter() - t, 1)
    t = time.perf_counter()
    post = uploadsync.reconcile_counts(rep, syncstage.TxEngine(conn))
    R[f"{label}_reconcile_s"] = round(time.perf_counter() - t, 1)
    R[f"{label}_post_problems"] = post[:5]
    if post:
        tx.rollback()
    else:
        tx.commit()
    conn.close()
    R[f"{label}_total_s"] = round(time.perf_counter() - t0, 1)
    R[f"{label}_upserted"], R[f"{label}_unchanged"], R[f"{label}_deleted"] = rep["upserted"], rep["unchanged"], rep["deleted"]
    R[f"{label}_peak_rss_mb"] = round(peak["rss"] / 1e6)
    (work / "real_benchmark.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
    state.close()
R["mirror_rows"] = sum(max(0, n) for n in syncmirror.row_counts(engine).values())
stop.set()
(work / "real_benchmark.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
print(json.dumps(R, indent=1))
