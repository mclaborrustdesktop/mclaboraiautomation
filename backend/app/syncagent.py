"""The office-side synchronization agent: office SQL Server -> (one way) -> the cloud mirror.

    .venv\\Scripts\\python.exe -m app.syncagent run --api https://app.<domain> --key-env SYNC_API_KEY [--full] [--dry-run]
    .venv\\Scripts\\python.exe -m app.syncagent run --source-url sqlite:///synthetic.db --target-url sqlite:///mirror.db
    .venv\\Scripts\\python.exe -m app.syncagent status [--state <file>]

What it does, every run:
  1. opens the source READ-ONLY (the restricted login, the SELECT-only statement guard and the server identity check
     of the staging/production settings; a test may pass --source-url for a synthetic file instead);
  2. for each approved table (syncspec), reads exactly the approved columns, in primary-key order, in pages;
  3. hashes every row and compares it with the agent's own state file from the previous run: new or changed rows
     are sent, rows that disappeared from the source are deleted on the mirror, unchanged rows are not touched.
     No "last modified" column is needed and none is trusted (the office tables have no reliable one);
  4. sends batches to the cloud (HTTPS, the sync key, retries with back-off); the state file is updated only for
     batches the cloud has acknowledged, so an interrupted run is simply resumed by the next run;
  5. reports the run (started, finished, counts, error) to the cloud, which the website shows as "last updated".

Nothing ever flows back: the agent only SELECTs from the office database. Row contents are never logged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import socket
import sqlite3
import sys
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from sqlalchemy import Column, MetaData, Table, select, text
from sqlalchemy import column as sa_column

from . import syncspec
from .config import settings

log = logging.getLogger("mclabor.syncagent")
AGENT_VERSION = "mclabor-sync-agent/1.0"
PAGE = 5000          # rows read from the source per page
BATCH = 1000         # rows sent to the cloud per request
RETRIES = (2, 4, 8, 16, 32)  # seconds between retries of one batch
# Deletion guard: rows that vanished from the source are deleted on the mirror ONLY when the table was read completely
# and the source did not shrink implausibly (a half-read table, a wrong database, an empty result must never wipe the
# mirror). A shrink above MAX_SHRINK of the remembered rows AND above MAX_SHRINK_ROWS rows is treated as suspicious:
# the run keeps the upserts, skips those deletions, and reports a warning; --allow-mass-delete overrides after a human check.
MAX_SHRINK = 0.10
MAX_SHRINK_ROWS = 100
# Rebuild tables: lists the office application deletes and writes again with NEW keys (tblAlerts: the alerts of the day). Every remembered key is gone on each
# rebuild, so the shrink guard above would refuse every load. For these tables - and only these - a full replacement is allowed, with their own guard instead:
# the new list must not be empty and must hold at least half as many rows as the mirror holds now. Every other table keeps the guard above unchanged.
# Round 72: tblQBOpenInvoices (the QuickBooks open-invoice list) is rebuilt the same way: the office deletes the whole list and imports it again (new ids).
# Full mirror (2026-12-29): the lists below are rebuilt the same way, as their keys show (a short list whose keys all start far above 1 and run without a gap, or
# a list that is replaced in large parts): the database's own table lists, the weekly profit-and-loss work table, the cluster commission lists, the licensed-employee
# import and the contract-with permission list.
REBUILD_TABLES = frozenset({"tblAlerts", "tblQBOpenInvoices",
                            "ListIndexes", "ListRelationships", "TableFields", "TableRecordCounts", "RelativeTableSizes",
                            "tblWeeklyProfitAndLossReport", "tblClusterCommissions", "tblClusterCommissionOnOthers", "tblClusterCommissionsCluster",
                            "tblLicensedEmployeeSearch", "tblLicensedEmployeeSearchImportFields", "tblContractWithPermissions"})
# Presence tables: who is signed in to the office application right now (tblConcurrentOfficeStaff). Empty whenever nobody is signed in, and its few rows come and go
# with every sign-in. For these tables - and only these - an empty list and a full replacement are both normal: no shrink guard applies (a limited/partial read
# still never deletes). Every other table keeps its guard unchanged.
PRESENCE_TABLES = frozenset({"tblConcurrentOfficeStaff"})


def rebuild_too_small(table: str, new_rows: int, current_rows: int) -> bool:
    """True when a rebuild table's new list is implausibly small: empty, or less than half of what the mirror holds."""
    return table in REBUILD_TABLES and current_rows > 0 and (new_rows == 0 or new_rows * 2 < current_rows)


# ---------------------------------------------------------------- values and hashes
def _canon(v: Any) -> Any:
    """A JSON-safe, canonical form of a value (the same on SQL Server, SQLite and PostgreSQL)."""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, Decimal):
        return format(v.normalize(), "f") if v == v.to_integral() else format(v.normalize(), "f")
    if isinstance(v, float):
        return v
    if isinstance(v, datetime):
        return v.replace(tzinfo=None).isoformat(timespec="seconds") if v.microsecond == 0 else v.replace(tzinfo=None).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    return str(v)


def row_hash(row: dict[str, Any]) -> str:
    return hashlib.sha1(json.dumps(row, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:20]


# ---------------------------------------------------------------- state (the agent's own file)
class State:
    """SQLite file with one line per synchronized row (table, key, hash) and the history of runs on this PC."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")  # WAL stays consistent after a crash; a full fsync per statement is not needed
        self.db.execute("CREATE TABLE IF NOT EXISTS rows (table_name TEXT NOT NULL, pk INTEGER NOT NULL, hash TEXT NOT NULL, PRIMARY KEY (table_name, pk))")
        self.db.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT, status TEXT, mode TEXT, "
                        "upserted INTEGER DEFAULT 0, deleted INTEGER DEFAULT 0, error TEXT, cloud_run_id INTEGER)")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")  # e.g. the id of the last export file set imported

    def get_meta(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        self.db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))

    def hashes(self, table: str) -> dict[int, str]:
        return {int(pk): h for pk, h in self.db.execute("SELECT pk, hash FROM rows WHERE table_name = ?", (table,))}

    def remember(self, table: str, pairs: list[tuple[int, str]]) -> None:
        # One transaction per batch: in autocommit mode SQLite commits (and syncs) every row, which took 10 s per 1,000 rows.
        with self.db:
            self.db.execute("BEGIN")
            self.db.executemany("INSERT INTO rows (table_name, pk, hash) VALUES (?, ?, ?) ON CONFLICT(table_name, pk) DO UPDATE SET hash = excluded.hash",
                                [(table, pk, h) for pk, h in pairs])

    def forget(self, table: str, pks: list[int]) -> None:
        with self.db:
            self.db.execute("BEGIN")
            self.db.executemany("DELETE FROM rows WHERE table_name = ? AND pk = ?", [(table, pk) for pk in pks])

    def clear(self) -> None:
        self.db.execute("DELETE FROM rows")

    def start_run(self, mode: str, cloud_run_id: int | None) -> int:
        cur = self.db.execute("INSERT INTO runs (started_at, status, mode, cloud_run_id) VALUES (?, 'running', ?, ?)", (datetime.utcnow().isoformat(timespec="seconds"), mode, cloud_run_id))
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, upserted: int, deleted: int, error: str | None) -> None:
        self.db.execute("UPDATE runs SET finished_at = ?, status = ?, upserted = ?, deleted = ?, error = ? WHERE id = ?",
                        (datetime.utcnow().isoformat(timespec="seconds"), status, upserted, deleted, (error or "")[:500] or None, run_id))

    def running(self) -> dict | None:
        row = self.db.execute("SELECT id, started_at FROM runs WHERE status = 'running' ORDER BY id DESC LIMIT 1").fetchone()
        return {"id": row[0], "started_at": row[1]} if row else None

    def last_runs(self, n: int = 10) -> list[tuple]:
        return self.db.execute("SELECT id, started_at, finished_at, status, mode, upserted, deleted, error FROM runs ORDER BY id DESC LIMIT ?", (n,)).fetchall()

    def row_count(self) -> int:
        return int(self.db.execute("SELECT COUNT(*) FROM rows").fetchone()[0])

    def knows(self, table: str) -> bool:
        """Has this state ever loaded a row of that table?"""
        return self.db.execute("SELECT 1 FROM rows WHERE table_name = ? LIMIT 1", (table,)).fetchone() is not None

    def close(self) -> None:
        self.db.close()


def default_state_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MCLabor" / "sync"
    return base / f"state-{settings.environment}.db"


# ---------------------------------------------------------------- source (read-only)
class Source:
    def __init__(self, url: str | None = None, limit: int | None = None):
        from .database import make_engine

        if url:
            self.engine = make_engine(url)
            self.label = url.split("://", 1)[0] + " (given)"
        else:
            if not settings.is_sql_server:
                raise RuntimeError("The agent reads the office SQL Server: run it with DATA_SOURCE=staging or production settings (or pass --source-url for a test file).")
            if settings.sql_writes_allowed:
                raise RuntimeError("The sync agent must run with writes DISABLED for its environment.")
            self.engine = make_engine()  # read-only guard + server identity check (production.py)
            self.label = f"{settings.db_expected_server_name}/{settings.db_name}"
        self.limit = limit

    def read(self, table: str, columns: list[str]) -> Iterator[list[dict[str, Any]]]:
        """Pages of rows with exactly the approved columns, ordered by the key (keyset paging: no OFFSET on big tables)."""
        pk = syncspec.primary_key(table)
        t = Table(table, MetaData(), *[Column(c) for c in columns])
        last = None
        sent = 0
        with self.engine.connect() as conn:
            while True:
                stmt = select(*[t.c[c] for c in columns]).order_by(t.c[pk]).limit(PAGE)
                if last is not None:
                    stmt = stmt.where(t.c[pk] > last)
                rows = [dict(r._mapping) for r in conn.execute(stmt).all()]
                conn.rollback()
                if not rows:
                    return
                if self.limit is not None:
                    rows = rows[: max(0, self.limit - sent)]
                    sent += len(rows)
                if rows:
                    yield rows
                if len(rows) < PAGE or (self.limit is not None and sent >= self.limit):
                    return
                last = rows[-1][pk]

    def close(self) -> None:
        self.engine.dispose()


class NothingNew(RuntimeError):
    """The export folder holds the same export the state already imported: there is nothing to synchronize."""


class ExportSource:
    """Rows from an export folder written by tools/access-export/Export-ApprovedTables.ps1 on a staff PC (through the
    links of its Microsoft Access file): manifest.json + tables/<table>.jsonl.gz, approved columns only.

    Refuses: a manifest of another format, a partial export (subset or row limit), a missing approved table, any column
    set that is not exactly the approved one (so an extra or sensitive column can never enter), a checksum mismatch, and
    an export older than ``max_age_hours`` (a stale file set must not pass for current data)."""

    FORMAT = "mclabor-access-export/1"

    def __init__(self, folder: str | Path, max_age_hours: float = 36.0, limit: int | None = None, now: datetime | None = None):
        import gzip  # noqa: F401 - checked here so a misconfigured Python fails early

        folder = Path(folder)
        if not (folder / "manifest.json").exists():
            pointer = folder / "latest.txt"
            if not pointer.exists():
                raise FileNotFoundError(f"{folder}: neither manifest.json nor latest.txt found (no complete export yet)")
            folder = folder / pointer.read_text(encoding="ascii").strip()
        self.folder = folder
        self.manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig"))
        m = self.manifest
        if m.get("format") != self.FORMAT:
            raise ValueError(f"{folder}: unknown export format {m.get('format')!r}")
        if m.get("partial"):
            raise ValueError(f"{folder}: a partial export (table subset or row limit) is for tests only and is not synchronized")
        self.export_id = str(m["export_id"])
        self.exported_at = datetime.fromisoformat(str(m["exported_at"]).replace("Z", "+00:00"))
        age_h = ((now or datetime.now(timezone.utc)) - self.exported_at).total_seconds() / 3600
        if age_h > max_age_hours:
            raise ValueError(f"{folder}: the export is {age_h:.0f} hours old (limit {max_age_hours:g}); refusing to pass stale data off as current")
        # Two lanes (syncspec): a core export carries every core table; an extra export carries one or more of the other tables, each complete.
        self.lane = syncspec.manifest_lane(m)
        approved = syncspec.lane_tables(self.lane)
        if not m.get("tables"):
            raise ValueError(f"{folder}: the export holds no table")
        missing = [t for t in approved if t not in m["tables"]] if self.lane == syncspec.CORE else []
        if missing:
            raise ValueError(f"{folder}: approved table(s) missing from the export: {', '.join(missing[:8])}")
        for table, info in m["tables"].items():
            if table not in approved:
                raise ValueError(f"{folder}: {table} is not an approved table" + ("" if self.lane == syncspec.CORE else " of the extra lane (the screens' tables travel in the core export)"))
            if sorted(info["columns"]) != approved[table]:
                extra = sorted(set(info["columns"]) - set(approved[table]))
                lacking = sorted(set(approved[table]) - set(info["columns"]))
                raise ValueError(f"{folder}: {table} columns differ from the approved list (extra: {extra[:5]}, missing: {lacking[:5]})")
        self.label = str(m.get("source_label") or f"{m.get('server_name') or m.get('server')}/{m.get('database')} via Access export")
        self.spec = {t: approved[t] for t in approved if t in m["tables"]}      # exactly what this export carries (run() reads these tables and no others)
        self.limit = limit
        self.age_hours = age_h

    def read(self, table: str, columns: list[str]) -> Iterator[list[dict[str, Any]]]:
        import gzip

        info = self.manifest["tables"][table]
        path = self.folder / info["file"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != str(info["sha256"]).lower():
            raise ValueError(f"{path.name}: checksum mismatch (file damaged or altered after the export)")
        page: list[dict[str, Any]] = []
        sent = 0
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                page.append({c: row.get(c) for c in columns})
                sent += 1
                if len(page) >= PAGE:
                    yield page
                    page = []
                if self.limit is not None and sent >= self.limit:
                    break
        if page:
            yield page

    def close(self) -> None:
        return None


# ---------------------------------------------------------------- targets
class DirectTarget:
    """Writes straight into a mirror database (tests; or an emergency with a public database URL)."""

    def __init__(self, url: str | None = None, engine=None):
        from .database import make_engine
        from . import syncmirror

        if engine is not None:          # the website loading an uploaded export into its own mirror
            self.engine, self._own_engine = engine, False
        else:
            if not url or url.startswith("mssql") or settings.is_office_host(url):
                raise RuntimeError("The mirror is never an office server.")
            self.engine, self._own_engine = make_engine(url), True
        self.mirror = syncmirror

    def bootstrap(self) -> list[str]:
        return self.mirror.bootstrap(self.engine)

    def begin_run(self, mode: str, source: str, allow_mass_delete: bool = False) -> int:
        core = set(syncspec.lane_tables(syncspec.CORE))      # the deletion budget of a run is measured against the tables that run can touch
        return self.mirror.start_run(mode, source, AGENT_VERSION, allow_mass_delete=allow_mass_delete, mirror_rows=sum(max(0, n) for n in self.mirror.row_counts(self.engine, core).values()))

    def upsert(self, run_id: int, table: str, rows: list[dict[str, Any]]) -> int:
        return self.mirror.upsert_rows(self.engine, table, rows)

    def delete(self, run_id: int, table: str, ids: list[int]) -> int:
        return self.mirror.delete_rows(self.engine, table, ids, run_id=run_id)

    def finish_run(self, run_id: int, status: str, **stats) -> None:
        self.mirror.finish_run(run_id, status, **stats)

    def close(self) -> None:
        if self._own_engine:
            self.engine.dispose()


class QuietTarget(DirectTarget):
    """The extra lane's target: the same writes, but no entry in the website's run history. That history is what the banner reads as "information last
    updated" and what the core lane's checks read; a load of the extra tables must neither refresh it nor mark it failed."""

    def begin_run(self, mode: str, source: str, allow_mass_delete: bool = False) -> int:
        return 0

    def delete(self, run_id: int, table: str, ids: list[int]) -> int:
        return self.mirror.delete_rows(self.engine, table, ids, run_id=None)

    def finish_run(self, run_id: int, status: str, **stats) -> None:
        return None


class ApiTarget:
    """Sends batches to the website's ingest API (routers/sync.py) with the sync key and, behind Cloudflare Access,
    a service token. ``client`` may be any httpx-like client (the tests pass the app's test client)."""

    def __init__(self, base_url: str, key: str, cf_client_id: str | None = None, cf_client_secret: str | None = None, client=None, timeout: float = 120.0):
        import httpx

        self.base = base_url.rstrip("/")
        headers = {"X-Sync-Key": key, "User-Agent": AGENT_VERSION}
        if cf_client_id and cf_client_secret:
            headers["CF-Access-Client-Id"] = cf_client_id
            headers["CF-Access-Client-Secret"] = cf_client_secret
        self.headers = headers
        self.client = client or httpx.Client(timeout=timeout)

    def _post(self, path: str, body: dict | None = None) -> dict:
        last: Exception | None = None
        for attempt, wait in enumerate((0,) + RETRIES):
            if wait:
                time.sleep(wait)
            try:
                r = self.client.post(f"{self.base}{path}", json=body or {}, headers=self.headers)
            except Exception as exc:  # noqa: BLE001 - network: retry
                last = exc
                log.warning("sync: %s failed (%s), retry %d/%d", path, type(exc).__name__, attempt + 1, len(RETRIES))
                continue
            if r.status_code < 300:
                return r.json() if r.content else {}
            if r.status_code in (408, 425, 429, 500, 502, 503, 504):
                last = RuntimeError(f"{path}: HTTP {r.status_code}")
                log.warning("sync: %s -> HTTP %s, retry %d/%d", path, r.status_code, attempt + 1, len(RETRIES))
                continue
            raise RuntimeError(f"{path}: HTTP {r.status_code}: {r.text[:300]}")  # a 4xx is a configuration problem: do not retry
        raise RuntimeError(f"{path}: gave up after {len(RETRIES)} retries ({last})")

    def bootstrap(self) -> list[str]:
        return self._post("/api/sync/bootstrap").get("tables", [])

    def begin_run(self, mode: str, source: str, allow_mass_delete: bool = False) -> int:
        return int(self._post("/api/sync/runs", {"mode": mode, "source": source, "agent": AGENT_VERSION, "allow_mass_delete": allow_mass_delete})["run_id"])

    def _get(self, path: str) -> dict:
        r = self.client.get(f"{self.base}{path}", headers=self.headers)
        if r.status_code != 200:
            raise RuntimeError(f"GET {path} -> HTTP {r.status_code}: {r.text[:200]}")
        return r.json()

    def upsert(self, run_id: int, table: str, rows: list[dict[str, Any]]) -> int:
        return int(self._post(f"/api/sync/runs/{run_id}/upsert", {"table": table, "rows": rows}).get("upserted", len(rows)))

    def delete(self, run_id: int, table: str, ids: list[int]) -> int:
        return int(self._post(f"/api/sync/runs/{run_id}/delete", {"table": table, "ids": ids}).get("deleted", len(ids)))

    def finish_run(self, run_id: int, status: str, **stats) -> None:
        self._post(f"/api/sync/runs/{run_id}/finish", {"status": status, **stats})

    def close(self) -> None:
        self.client.close()


# ---------------------------------------------------------------- the run
class SyncReport(dict):
    pass


def run(source: Source, target, state: State, full: bool = False, dry_run: bool = False, tables: list[str] | None = None, max_batches: int | None = None,
        allow_mass_delete: bool = False) -> SyncReport:
    """One synchronization. Returns counts; raises after recording a failed run when something goes wrong."""
    approved = getattr(source, "spec", None) or syncspec.approved_tables()      # an export says which tables it carries (its lane); a database source carries them all
    order = [t for t in syncspec.table_order() if t in approved and (not tables or t in tables)]
    if state.running():
        raise RuntimeError(f"Another run appears to be in progress since {state.running()['started_at']} (state {state.path}). Use --force if it crashed.")
    export_id = getattr(source, "export_id", None)
    if export_id and not full and state.get_meta("last_export_id") == export_id:
        raise NothingNew(f"export {export_id} was already synchronized; no newer export has arrived (the website's last-updated time is left as it is)")
    if full:
        state.clear()
    mode = "full" if full or state.row_count() == 0 else "incremental"
    cloud_run = None if dry_run else target.begin_run(mode, source.label, allow_mass_delete=allow_mass_delete)
    local_run = state.start_run(mode, cloud_run)
    report = SyncReport(mode=mode, tables=0, upserted=0, deleted=0, unchanged=0, source_rows=0, batches=0, per_table={}, warnings=[], skipped_deletions=0)
    t0 = time.perf_counter()
    batches_sent = 0
    partial_read = source.limit is not None or bool(tables)  # a limited or partial run never deletes anything
    try:
        deletions: list[tuple[str, list[int]]] = []
        for table in order:
            cols = approved[table]
            pk = syncspec.primary_key(table)
            known = state.hashes(table)
            seen: set[int] = set()
            pending: list[dict[str, Any]] = []
            pending_hashes: list[tuple[int, str]] = []
            up = unchanged = n_source = 0

            def flush():
                nonlocal up, batches_sent
                if not pending:
                    return
                if max_batches is not None and batches_sent >= max_batches:
                    raise InterruptedError(f"stopped on purpose after {batches_sent} batches (test)")
                if not dry_run:
                    target.upsert(cloud_run, table, pending)
                    state.remember(table, pending_hashes)  # only after the cloud acknowledged the batch
                batches_sent += 1
                up += len(pending)
                pending.clear()
                pending_hashes.clear()

            for page in source.read(table, cols):
                for raw in page:
                    row = {c: _canon(raw.get(c)) for c in cols}
                    key = int(row[pk])
                    if key in seen:
                        continue  # a duplicate key in the source (tblEmployeeB has had them): the first row wins
                    seen.add(key)
                    n_source += 1
                    h = row_hash(row)
                    if known.get(key) == h:
                        unchanged += 1
                        continue
                    pending.append(row)
                    pending_hashes.append((key, h))
                    if len(pending) >= BATCH:
                        flush()
            flush()
            gone = sorted(set(known) - seen)
            if gone:
                shrink = len(gone) / max(1, len(known))
                if partial_read:
                    report["warnings"].append(f"{table}: {len(gone)} row(s) missing from a limited/partial read: deletions skipped")
                    report["skipped_deletions"] += len(gone)
                    gone = []
                elif table in PRESENCE_TABLES:
                    deletions.append((table, gone))      # a presence list may empty out or be replaced completely
                elif n_source == 0 or (
                    (rebuild_too_small(table, n_source, len(known)) if table in REBUILD_TABLES else (shrink > MAX_SHRINK and len(gone) > MAX_SHRINK_ROWS)) and not allow_mass_delete
                ):
                    report["warnings"].append(f"{table}: the source has {n_source} rows where {len(known)} were remembered ({len(gone)} gone, {shrink:.0%}): "
                                              "deletions skipped as implausible. Check the source; rerun with --allow-mass-delete if it is right.")
                    report["skipped_deletions"] += len(gone)
                    gone = []
                else:
                    deletions.append((table, gone))
            report["per_table"][table] = {"source_rows": n_source, "upserted": up, "unchanged": unchanged, "to_delete": len(gone)}
            report["tables"] += 1
            report["upserted"] += up
            report["unchanged"] += unchanged
            report["source_rows"] += n_source
            log.info("sync: %-36s source %7d  sent %6d  unchanged %7d  gone %5d", table, n_source, up, unchanged, len(gone))
        # deletions last, children first, so a parent is never removed before its children
        for table, gone in reversed(deletions):
            for i in range(0, len(gone), BATCH):
                chunk = gone[i:i + BATCH]
                if not dry_run:
                    target.delete(cloud_run, table, chunk)
                    state.forget(table, chunk)
                report["deleted"] += len(chunk)
        report["batches"] = batches_sent
        report["seconds"] = round(time.perf_counter() - t0, 1)
        warning = "; ".join(report["warnings"])[:500] or None
        for w in report["warnings"]:
            log.warning("sync: %s", w)
        if not dry_run:
            target.finish_run(cloud_run, "success", tables=report["tables"], upserted=report["upserted"], deleted=report["deleted"], source_rows=report["source_rows"], error=warning)
        state.finish_run(local_run, "success" if not dry_run else "dry-run", report["upserted"], report["deleted"], warning)
        log.info("sync: %s run done in %ss: %d tables, %d sent, %d deleted, %d unchanged%s", mode, report["seconds"], report["tables"], report["upserted"], report["deleted"], report["unchanged"],
                 f", {report['skipped_deletions']} deletions SKIPPED (see warnings)" if report["skipped_deletions"] else "")
        return report
    except BaseException as exc:
        msg = f"{type(exc).__name__}: {exc}"[:500]
        state.finish_run(local_run, "failed", report["upserted"], report["deleted"], msg)
        if cloud_run is not None:
            try:
                target.finish_run(cloud_run, "failed", tables=report["tables"], upserted=report["upserted"], deleted=report["deleted"], error=msg)
            except Exception:  # noqa: BLE001 - the cloud may be the thing that failed
                pass
        log.error("sync: run FAILED after %d batches: %s", batches_sent, msg)
        raise


# ---------------------------------------------------------------- CLI
def _key_from(args) -> str:
    if args.key_file:
        return Path(args.key_file).read_text(encoding="utf-8").strip()
    key = os.environ.get(args.key_env or "SYNC_API_KEY", "")
    if not key:
        raise SystemExit(f"The sync key is not set ({args.key_env or 'SYNC_API_KEY'}).")
    return key


def compare_counts(report: dict, remote: dict, expect_source: str | None = None) -> list[str]:
    """Reconciliation after a run: every approved table's source count (what the agent read) must equal the website's
    mirror count, the website must hold no table the agent did not send, and its last run must come from the expected
    source. Returns the list of problems (empty = all match)."""
    problems: list[str] = []
    per_table = report.get("per_table") or {}
    counts = remote.get("counts") or {}
    for table, info in sorted(per_table.items()):
        src = int(info.get("source_rows") or 0)
        got = counts.get(table)
        if got is None:
            problems.append(f"{table}: the website has no such table")
        elif int(got) != src:
            problems.append(f"{table}: source {src:,} rows, website {int(got):,}")
    for table, n in sorted(counts.items()):
        if table not in per_table and int(n or 0) > 0:
            problems.append(f"{table}: {int(n):,} rows on the website but the agent did not read that table")
    last = remote.get("last_run") or {}
    if expect_source and (last.get("source") or "").strip().lower() != expect_source.strip().lower():
        problems.append(f"the website's last run came from '{last.get('source')}', expected '{expect_source}'")
    if last and last.get("status") not in ("success", None):
        problems.append(f"the website's last run ended with status '{last.get('status')}'")
    return problems


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.syncagent", description="One-way synchronization: office SQL Server -> cloud mirror")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="synchronize now")
    r.add_argument("--source-url", help="a test source instead of the environment's SQL Server (sqlite:///...)")
    r.add_argument("--source-export", help="an export folder written by tools/access-export/Export-ApprovedTables.ps1 (or the folder holding latest.txt)")
    r.add_argument("--max-export-age-hours", type=float, default=36.0, help="refuse an export older than this (default 36)")
    r.add_argument("--target-url", help="write straight into a mirror database (tests / emergencies)")
    r.add_argument("--api", help="the website's address, e.g. https://app.example.com")
    r.add_argument("--key-env", default="SYNC_API_KEY", help="environment variable holding the sync key")
    r.add_argument("--key-file", help="file holding the sync key (one line)")
    r.add_argument("--cf-client-id", default=os.environ.get("CF_ACCESS_CLIENT_ID"))
    r.add_argument("--cf-client-secret-env", default="CF_ACCESS_CLIENT_SECRET")
    r.add_argument("--state", help="the agent's state file (default %LOCALAPPDATA%\\MCLabor\\sync\\state-<env>.db)")
    r.add_argument("--full", action="store_true", help="forget the state and send everything again")
    r.add_argument("--dry-run", action="store_true", help="read and compare, send nothing")
    r.add_argument("--force", action="store_true", help="ignore a run marked as still running (after a crash)")
    r.add_argument("--allow-mass-delete", action="store_true", help="delete on the mirror even when a table shrank by more than 10%% (after checking the source)")
    r.add_argument("--tables", help="comma-separated subset of the approved tables")
    r.add_argument("--limit", type=int, help="rows per table (tests)")
    r.add_argument("--bootstrap", action="store_true", help="create the mirror tables first")
    r.add_argument("--log-file")
    r.add_argument("--report-file", help="write the full run report (per-table counts) as JSON here, for reconciliation")
    s = sub.add_parser("status", help="show the agent's last runs")
    s.add_argument("--state")
    c = sub.add_parser("reconcile", help="compare a run report's source counts with the website's mirror counts")
    c.add_argument("--api", required=True)
    c.add_argument("--key-env", default="SYNC_API_KEY")
    c.add_argument("--key-file")
    c.add_argument("--report-file", required=True)
    c.add_argument("--expect-source", help="the source label the website must report for its last run (e.g. the live server)")
    args = ap.parse_args(argv[1:])

    handlers = [logging.StreamHandler(sys.stdout)]
    if getattr(args, "log_file", None):
        Path(args.log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(args.log_file, encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)

    if args.cmd == "reconcile":
        report = json.loads(Path(args.report_file).read_text(encoding="utf-8"))
        target = ApiTarget(args.api, _key_from(args))
        try:
            remote = target._get("/api/sync/counts")
        finally:
            target.close()
        problems = compare_counts(report, remote, args.expect_source)
        for line in problems:
            print("  MISMATCH:", line)
        print(f"reconciliation: {len(report.get('per_table', {}))} tables compared with the website ({remote.get('environment')}): "
              f"{'ALL MATCH' if not problems else str(len(problems)) + ' problem(s)'}")
        return 0 if not problems else 1

    state = State(args.state or default_state_path())
    if args.cmd == "status":
        print(f"state file: {state.path}  rows remembered: {state.row_count():,}")
        for row in state.last_runs():
            print("  ", *row)
        return 0

    if args.force:
        state.db.execute("UPDATE runs SET status = 'failed', error = 'forced' WHERE status = 'running'")
    source = target = None
    try:
        if args.target_url:
            target = DirectTarget(args.target_url)
        elif args.api:
            secret = os.environ.get(args.cf_client_secret_env) if args.cf_client_id else None
            target = ApiTarget(args.api, _key_from(args), args.cf_client_id, secret)
        else:
            raise RuntimeError("Give --api <website address> (normal use) or --target-url (tests).")
        if args.source_export:
            source = ExportSource(args.source_export, max_age_hours=args.max_export_age_hours, limit=args.limit)
            log.info("sync: export %s from %s (%.1f h old), label %s, newest record in the database %s", source.export_id, source.folder, source.age_hours, source.label,
                     source.manifest.get("latest_activity") or "unknown")
        else:
            source = Source(args.source_url, limit=args.limit)
        if args.bootstrap:
            log.info("sync: mirror tables: %s", ", ".join(target.bootstrap()))
        rep = run(source, target, state, full=args.full, dry_run=args.dry_run, tables=args.tables.split(",") if args.tables else None, allow_mass_delete=args.allow_mass_delete)
        if isinstance(source, ExportSource):
            rep["export_id"] = source.export_id
            rep["exported_at"] = source.exported_at.isoformat(timespec="seconds")
            if not args.dry_run and not args.tables and args.limit is None:
                state.set_meta("last_export_id", source.export_id)
        print(json.dumps({k: v for k, v in rep.items() if k != "per_table"}))
        if getattr(args, "report_file", None):
            Path(args.report_file).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report_file).write_text(json.dumps({**rep, "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": source.label}, indent=1), encoding="utf-8")
        return 2 if rep["warnings"] else 0  # 2 = completed with skipped deletions: look at the log
    except NothingNew as exc:
        print(f"NOTHING NEW: {exc}")
        return 3  # 3 = no new export to synchronize (not an error, but the website's data did not get fresher)
    except Exception as exc:  # noqa: BLE001
        print(f"SYNC FAILED: {type(exc).__name__}: {exc}")
        return 1
    finally:
        for closable in (source, target):
            if closable is not None:
                closable.close()
        state.close()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv))
