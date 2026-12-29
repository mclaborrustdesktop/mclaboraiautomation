"""Staging and validation of an uploaded office export, so an invalid export can never replace the active mirror.

Two gates, both before the dataset becomes visible:

1. PRE-FLIGHT (no write at all): the export is read as a staged dataset and judged against the manifest and against what the mirror holds now:
   completeness (every file holds exactly the rows the manifest announces, the row total adds up), duplicate keys, the authority of the source (the announced
   server / label is the pinned one, and the newest record in it is not older than the data already on the website - "no going backwards" since round 66;
   the age of the data alone does not block), and unexpected deletions (a table that is empty or drops by more than the allowed share). A problem rejects the upload; the mirror is untouched.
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

from . import syncagent
from .config import settings

HARD = "hard"     # never overridable
SOFT = "soft"     # may be accepted for ONE named export by a recorded authorization (id + who + why)
NOTE = "note"     # does not block; recorded in the load's warnings so it is never silent


class Problem(str):
    """A refusal reason; .kind says whether an administrator may accept it."""

    kind: str = HARD

    def __new__(cls, text: str, kind: str = HARD):
        o = super().__new__(cls, text)
        o.kind = kind
        return o


def _scan(path: Path, pk: str, held: tuple[str, ...] = ()) -> dict[str, Any]:
    """One pass over a table file: rows, unreadable rows, rows without a valid integer primary key, and REAL duplicate keys (not just what the manifest says)."""
    import json

    seen: set[int] = set()
    n = bad_json = bad_key = dup = held_filled = 0
    examples: list[int] = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            n += 1
            try:
                row = json.loads(line)
            except ValueError:
                bad_json += 1
                continue
            if held and isinstance(row, dict):
                held_filled += sum(1 for c in held if row.get(c) is not None)
            try:
                key = row[pk] if isinstance(row, dict) else None
                if key is None or isinstance(key, bool):
                    raise ValueError
                key = int(key)
            except (ValueError, TypeError, KeyError):
                bad_key += 1
                continue
            if key in seen:
                dup += 1
                if len(examples) < 3:
                    examples.append(key)
            else:
                seen.add(key)
    return {"rows": n, "bad_json": bad_json, "bad_key": bad_key, "duplicates": dup, "examples": examples, "held_filled": held_filled}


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

    # --- completeness / row counts, readable rows, valid primary keys, REAL duplicate keys (counted from the files, compared with the manifest)
    from . import syncspec

    total = 0
    allowed = allowed_duplicate_tables()
    actual_dups: dict[str, int] = {}
    held = syncspec.held_columns()
    held_sent: dict[str, int] = {}
    for table, info in m["tables"].items():
        path = folder / info["file"]
        if not path.exists():
            problems.append(Problem(f"{table}: the table file is missing from the export (incomplete export)"))
            continue
        sc = _scan(path, info.get("key") or syncspec.primary_key(table), tuple(held.get(table, ())))
        if sc["held_filled"]:
            held_sent[table] = sc["held_filled"]
        n = sc["rows"]
        total += n
        actual_dups[table] = sc["duplicates"]
        if n != int(info.get("rows", -1)):
            problems.append(Problem(f"{table}: the file holds {n:,} rows but the manifest announces {int(info.get('rows', -1)):,} (row-count mismatch: incomplete or altered export)"))
        if sc["bad_json"] or sc["bad_key"]:
            problems.append(Problem(f"{table}: {sc['bad_json']:,} unreadable row(s) and {sc['bad_key']:,} row(s) without a valid primary key (integrity violation)"))
        declared = int(info.get("duplicate_keys") or 0)
        if sc["duplicates"] != declared:
            problems.append(Problem(f"{table}: the file holds {sc['duplicates']:,} duplicate key(s) but the manifest declares {declared:,} (the export is not what it claims to be)"))
        if sc["duplicates"]:
            if table not in allowed:
                problems.append(Problem(f"{table}: {sc['duplicates']:,} duplicate primary key(s), e.g. {sc['examples']} (this table is not known to carry duplicates; duplicates are never loaded silently)"))
            elif sc["duplicates"] > max(1, n * float(settings.sync_max_duplicate_pct) / 100.0):
                problems.append(Problem(f"{table}: {sc['duplicates']:,} duplicate primary keys is more than {settings.sync_max_duplicate_pct:g} % of its {n:,} rows"))
            else:
                problems.append(Problem(f"{table}: {sc['duplicates']:,} duplicate primary key(s), e.g. {sc['examples']}: the FIRST row of each key is loaded, the others are skipped (known quirk of this table)", NOTE))
    if m.get("row_total") is not None and int(m["row_total"]) != total:
        problems.append(Problem(f"the manifest announces {int(m['row_total']):,} rows in total but the files hold {total:,}"))

    # --- held columns (SSN, bank account / routing number, passwords): they travel as NULL until the owner switches them on in the office.
    # An export that carries values in them is loaded (that switch is the owner's one step), but never silently: the load's warnings say so.
    if held_sent:
        problems.append(Problem("the office switched the held columns ON: this export carries values in the held columns of "
                                + ", ".join(f"{t} ({n:,} cells)" for t, n in sorted(held_sent.items())), NOTE))

    # --- authority of the source: the announced server / label, and a current (not outdated) database
    if settings.sync_expected_server:
        want = settings.sync_expected_server.strip().lower()
        got = str(m.get("server_name") or m.get("server") or "").strip().lower()
        if got != want:
            problems.append(Problem(f"the export comes from server '{got or 'unknown'}', not the authorized '{settings.sync_expected_server}'"))
        # the link text only says where Access was pointed; @@SERVERNAME is what the SQL Server itself answered (instance name after the backslash is ignored)
        reported = str(m.get("server_reported") or "").strip().lower().split("\\")[0]
        if not reported:
            problems.append(Problem("the export carries no verified server identity (the SQL Server's own answer); update the staff PC's export utility"))
        elif reported != want:
            problems.append(Problem(f"the SQL Server behind the export answers as '{reported}', not the authorized '{settings.sync_expected_server}': it is another server or a restored copy"))
    if settings.sync_expected_source and src.label.strip().lower() != settings.sync_expected_source.strip().lower():
        problems.append(Problem(f"the export announces the source '{src.label}', not the authorized '{settings.sync_expected_source}'"))
    la = _parse_time(m.get("latest_activity"))
    if la is None:
        problems.append(Problem("the export carries no 'latest activity' time stamp, so it cannot be shown to come from the current database", SOFT))
    else:
        # Round 66: "no going backwards". The data may be days old (the office PC uploads what its local SQL Server holds - a restored backup); it is refused only when its
        # newest record is OLDER than what the website already holds. The age of the data alone no longer blocks (the former SYNC_MAX_DATA_AGE_HOURS gate).
        # SYNC_ACCEPT_EXPORT_ID / _BY / _REASON stays the manual override for exactly one export.
        prev = _parse_time(last_loaded_activity)
        if prev is not None and la < prev:
            problems.append(Problem(f"the newest record in the export ({la:%Y-%m-%d %H:%M}) is older than the data already on the website ({prev:%Y-%m-%d %H:%M}): refusing to go back in time", SOFT))

    # --- unexpected deletions: how far a table falls below what the mirror holds now
    pct = max(1, int(settings.sync_max_shrink_pct)) / 100.0
    floor = int(settings.sync_max_shrink_rows)
    for table, info in m["tables"].items():
        cur = int(mirror_counts.get(table, -1))
        new = int(info.get("rows", 0)) - int(info.get("duplicate_keys") or 0)
        if cur <= 0 or table in syncagent.PRESENCE_TABLES:      # a presence list is empty whenever nobody is signed in: no size rule
            continue
        if new == 0:
            problems.append(Problem(f"{table}: the export is EMPTY but the website holds {cur:,} rows (would delete them all)", SOFT))
        elif table in syncagent.REBUILD_TABLES:
            # a list the office rebuilds with new keys: its size moves freely, but a list of less than half the current size is not believed
            if syncagent.rebuild_too_small(table, new, cur):
                problems.append(Problem(f"{table}: the export holds {new:,} rows, the website {cur:,} (a rebuilt list of less than half the current size): unexpected deletions", SOFT))
        elif cur - new > floor and (cur - new) / cur > pct:
            problems.append(Problem(f"{table}: the export holds {new:,} rows, the website {cur:,} (a drop of {(cur - new) / cur:.0%}, limit {pct:.0%}): unexpected deletions", SOFT))
    return problems


def override_authorization(export_id: str) -> dict[str, str] | None:
    """The recorded authorization for ONE exceptional export: its id, who authorized it and why. Anything missing = no authorization."""
    if not settings.sync_accept_export_id or settings.sync_accept_export_id.strip() != export_id:
        return None
    by, why = (settings.sync_accept_by or "").strip(), (settings.sync_accept_reason or "").strip()
    if not by or len(why) < 20:
        return None
    return {"export_id": export_id, "authorized_by": by, "reason": why}


def blocking(problems: list[Problem], export_id: str) -> list[Problem]:
    """Problems that stop the load: all hard ones, and the soft ones unless this exact export carries a complete, recorded authorization. Notes never block."""
    accepted = override_authorization(export_id) is not None
    return [p for p in problems if p.kind == HARD or (p.kind == SOFT and not accepted)]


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
