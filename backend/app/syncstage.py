"""Staging and validation of an uploaded office export, so an invalid export can never replace the active mirror.

Two gates, both before the dataset becomes visible:

1. PRE-FLIGHT (no write at all): the export is read as a staged dataset and judged against the manifest and against what the mirror holds now:
   completeness (every file holds exactly the rows the manifest announces, the row total adds up), duplicate keys, the authority of the source (the announced
   server / label is the pinned one, the newest record in it is recent, not older than data already on the website: an outdated local snapshot exported today
   is refused), and unexpected deletions (a table that is empty or drops by more than the allowed share). A problem rejects the upload; the mirror is untouched.
2. TRANSACTIONAL LOAD: the load runs inside ONE database transaction on the mirror (PostgreSQL readers keep seeing the old data until it commits). After the
   load the counts are reconciled (every approved table present, source rows = mirror rows) and a load that skipped or would perform mass deletions is a
   failure. Anything wrong = ROLLBACK: the active mirror is exactly as it was, and the agent's remembered state is thrown away with it.

An administrator can accept ONE specific export that trips a soft rule (shrink, duplicates, data age) by naming its id in SYNC_ACCEPT_EXPORT_ID. Completeness,
checksum, column-set and source-identity failures can never be accepted.
"""
from __future__ import annotations

import gzip
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import settings

HARD = "hard"     # never overridable
SOFT = "soft"     # an administrator may accept one named export


class Problem(str):
    """A refusal reason; .kind says whether an administrator may accept it."""

    kind: str = HARD

    def __new__(cls, text: str, kind: str = HARD):
        o = super().__new__(cls, text)
        o.kind = kind
        return o


def _count_lines(path: Path) -> int:
    n = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                n += 1
    return n


def _parse_time(v: Any) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def allowed_duplicate_tables() -> set[str]:
    return {t.strip() for t in (settings.sync_allowed_duplicate_tables or "").split(",") if t.strip()}


def preflight(src, mirror_counts: dict[str, int], last_loaded_activity: str | None = None, now: datetime | None = None) -> list[Problem]:
    """Judge a staged export (an ExportSource) before anything is written. Returns the refusal reasons (empty = may be loaded)."""
    m = src.manifest
    folder = src.folder
    problems: list[Problem] = []
    now = now or datetime.now(timezone.utc)

    # --- completeness / row counts
    total = 0
    for table, info in m["tables"].items():
        path = folder / info["file"]
        if not path.exists():
            problems.append(Problem(f"{table}: the table file is missing from the export (incomplete export)"))
            continue
        n = _count_lines(path)
        total += n
        if n != int(info.get("rows", -1)):
            problems.append(Problem(f"{table}: the file holds {n:,} rows but the manifest announces {int(info.get('rows', -1)):,} (row-count mismatch: incomplete or altered export)"))
    if m.get("row_total") is not None and int(m["row_total"]) != total:
        problems.append(Problem(f"the manifest announces {int(m['row_total']):,} rows in total but the files hold {total:,}"))

    # --- duplicate records
    allowed = allowed_duplicate_tables()
    for table, info in m["tables"].items():
        dup = int(info.get("duplicate_keys") or 0)
        if dup and table not in allowed:
            problems.append(Problem(f"{table}: {dup:,} duplicate key(s) in the export (only {', '.join(sorted(allowed)) or 'no table'} is known to carry duplicates)", SOFT))

    # --- authority of the source: the announced server / label, and a current (not outdated) database
    if settings.sync_expected_server:
        got = str(m.get("server_name") or m.get("server") or "").strip().lower()
        if got != settings.sync_expected_server.strip().lower():
            problems.append(Problem(f"the export comes from server '{got or 'unknown'}', not the authorized '{settings.sync_expected_server}'"))
    if settings.sync_expected_source and src.label.strip().lower() != settings.sync_expected_source.strip().lower():
        problems.append(Problem(f"the export announces the source '{src.label}', not the authorized '{settings.sync_expected_source}'"))
    la = _parse_time(m.get("latest_activity"))
    if la is None:
        problems.append(Problem("the export carries no 'latest activity' time stamp, so it cannot be shown to come from the current database", SOFT))
    else:
        age = (src.exported_at - la)
        limit = timedelta(hours=float(settings.sync_max_data_age_hours))
        if age > limit:
            problems.append(Problem(f"the newest record in the export is {age.total_seconds() / 86400:.1f} days older than the export itself (limit {limit.total_seconds() / 86400:g}): "
                                    "this looks like an outdated copy of the database, not the current one", SOFT))
        prev = _parse_time(last_loaded_activity)
        if prev is not None and la < prev:
            problems.append(Problem(f"the newest record in the export ({la:%Y-%m-%d %H:%M}) is older than the data already on the website ({prev:%Y-%m-%d %H:%M}): refusing to go back in time", SOFT))

    # --- unexpected deletions: how far a table falls below what the mirror holds now
    pct = max(1, int(settings.sync_max_shrink_pct)) / 100.0
    floor = int(settings.sync_max_shrink_rows)
    for table, info in m["tables"].items():
        cur = int(mirror_counts.get(table, -1))
        new = int(info.get("rows", 0)) - int(info.get("duplicate_keys") or 0)
        if cur <= 0:
            continue
        if new == 0:
            problems.append(Problem(f"{table}: the export is EMPTY but the website holds {cur:,} rows (would delete them all)", SOFT))
        elif cur - new > floor and (cur - new) / cur > pct:
            problems.append(Problem(f"{table}: the export holds {new:,} rows, the website {cur:,} (a drop of {(cur - new) / cur:.0%}, limit {pct:.0%}): unexpected deletions", SOFT))
    return problems


def blocking(problems: list[Problem], export_id: str) -> list[Problem]:
    """Problems that stop the load: all hard ones, and the soft ones unless an administrator accepted exactly this export."""
    accepted = bool(settings.sync_accept_export_id) and settings.sync_accept_export_id.strip() == export_id
    return [p for p in problems if p.kind == HARD or not accepted]


class TxEngine:
    """Looks like the mirror's engine but runs everything on ONE connection / transaction: begin() and connect() yield that connection and never commit."""

    def __init__(self, conn):
        self._conn = conn
        self.dialect = conn.dialect

    @contextmanager
    def begin(self):
        yield self._conn

    @contextmanager
    def connect(self):
        yield self._conn

    def dispose(self) -> None:  # pragma: no cover - the owner closes the connection
        return None
