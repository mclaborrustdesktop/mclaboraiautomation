"""HTTPS upload of an export file set (tools/access-export) straight to the website, and its processing on the website.

A staff PC runs the Access exporter, then uploads the approved compressed table files and the manifest with the upload key
(UPLOAD_API_KEY, separate from the office agent's SYNC_API_KEY). The website keeps the files in a private folder
(SYNC_UPLOAD_DIR, never served), validates them (format, approved tables and exactly the approved columns, checksums,
size, age, not partial) and loads them into its own mirror with the same code the office agent uses (syncagent.run with
ExportSource), then deletes the files. Every request is written to the upload log (sync_upload_log) with the caller's
address and outcome; wrong keys are counted per address and locked out.

States of an upload (status.json in its folder): receiving -> validating -> processing -> done | nothing_new | failed | rejected (the staging gates of app/syncstage.py refused it; the mirror is unchanged).
"""
from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO

from sqlalchemy import DateTime, Integer, LargeBinary, String, select
from sqlalchemy.orm import Mapped, mapped_column

from . import arupload
from . import syncspec
from .config import settings
from .webauth import AuthBase, _session

log = logging.getLogger("mclabor.upload")

EXPORT_ID = re.compile(r"^\d{8}-\d{6}-[A-Za-z0-9][A-Za-z0-9_-]{0,40}$")
TABLE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,60}$")
LOCK_FAILURES = 10          # wrong keys from one address ...
LOCK_WINDOW_MIN = 15        # ... within this many minutes lock that address for the same time
PROCESSING_STALE_MIN = 480  # a processing lock older than this is considered dead (8 h: the first load of the full mirror rewrites every row and may run for hours)
# A load is one long transaction of many small requests. The website's searches are limited to 20 seconds per statement (database.py); a load gets its own,
# longer limit for its own transaction only (SET LOCAL), so one slow request can no longer undo a whole load. Searches keep their 20 seconds.
LOAD_STATEMENT_TIMEOUT_S = 900


class UploadLog(AuthBase):
    """One line per upload request: who (address), what, outcome. Never a key, never a row of data."""

    __tablename__ = "sync_upload_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    environment: Mapped[str] = mapped_column(String(12), index=True)
    ip: Mapped[str | None] = mapped_column(String(64), index=True)
    export_id: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(24))          # file | manifest | status | ping | auth-failed | process
    table: Mapped[str | None] = mapped_column(String(64))
    bytes: Mapped[int | None] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(16))         # ok | refused | failed | locked
    detail: Mapped[str | None] = mapped_column(String(400))


class SyncStateSnapshot(AuthBase):
    """Round 68: a copy of the loader's remembered state (state.db: one hash per mirror row + the last load's meta) in the
    website's own DATABASE, one row per environment. state.db itself lives in SYNC_UPLOAD_DIR, which on Railway is the container's
    /tmp and is emptied by every deploy; without it the next upload had to rewrite the whole mirror (a full run, about an hour).
    Saved after every committed load, restored when the file is missing. Holds hashes and ids only - never a row of data."""

    __tablename__ = "sync_state_snapshot"
    environment: Mapped[str] = mapped_column(String(12), primary_key=True)
    export_id: Mapped[str | None] = mapped_column(String(64))
    saved_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)                 # bytes of the uncompressed state.db
    data: Mapped[bytes] = mapped_column(LargeBinary)          # gzip of state.db


_table_ready = False


def _ensure_table() -> None:
    global _table_ready
    if not _table_ready:
        from . import webauth

        with webauth._session():   # opens the store (and creates the tables known at that moment)
            pass
        AuthBase.metadata.create_all(webauth._engine, tables=[UploadLog.__table__, SyncStateSnapshot.__table__], checkfirst=True)
        _table_ready = True


def record(ip: str | None, action: str, outcome: str, export_id: str | None = None, table: str | None = None, nbytes: int | None = None, detail: str | None = None) -> None:
    _ensure_table()
    with _session() as s:
        s.add(UploadLog(environment=settings.environment, ip=(ip or "")[:64] or None, export_id=(export_id or "")[:64] or None, action=action[:24],
                        table=(table or "")[:64] or None, bytes=nbytes, outcome=outcome[:16], detail=(detail or "")[:400] or None))
        s.commit()
    (log.warning if outcome != "ok" else log.info)("upload %s %s %s %s %s %s", action, outcome, ip, export_id or "-", table or "-", detail or "")


def _snapshot_key(lane: str) -> str:
    """One remembered state per lane: the core lane keeps the row it always had (the environment's name); the extra lane has its own."""
    return settings.environment if lane == syncspec.CORE else ("x:" + settings.environment)[:12]


def lane_state(lane: str) -> dict[str, Any] | None:
    """Which export a lane's remembered state belongs to and when it was saved (never the state itself)."""
    try:
        _ensure_table()
        with _session() as s:
            row = s.execute(select(SyncStateSnapshot.export_id, SyncStateSnapshot.saved_at, SyncStateSnapshot.size)
                            .where(SyncStateSnapshot.environment == _snapshot_key(lane))).first()
        return {"export_id": row[0], "saved_at": row[1], "state_bytes": row[2]} if row else None
    except Exception:  # noqa: BLE001 - an extra line of a status answer must never fail it
        return None


def save_state_snapshot(path: Path, export_id: str | None, lane: str = syncspec.CORE) -> bool:
    """Keep a copy of the committed state.db in the database (survives deploys). Never fails a load: a problem is logged."""
    try:
        _ensure_table()
        # streamed: the state file (about 220 MB for the full mirror) is never held in memory at once, only its gzip (about 65 MB)
        sha, size = hashlib.sha256(), 0
        z = zlib.compressobj(6, 8, 31)      # wbits 31 = a gzip stream, readable by gzip.decompress
        parts = []
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(4 << 20), b""):
                sha.update(chunk); size += len(chunk); parts.append(z.compress(chunk))
        parts.append(z.flush())
        comp = b"".join(parts); parts = []
        with _session() as s:
            row = s.get(SyncStateSnapshot, _snapshot_key(lane)) or SyncStateSnapshot(environment=_snapshot_key(lane))
            row.export_id, row.saved_at, row.sha256, row.size, row.data = export_id, datetime.utcnow(), sha.hexdigest(), size, comp
            s.add(row)
            s.commit()
        log.info("upload state: saved a copy of the remembered state (%s bytes, %s compressed, export %s) in the database", size, len(comp), export_id)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("upload state: the copy in the database could not be saved: %s", exc)
        record(None, "state", "failed", export_id, detail=f"state copy not saved: {type(exc).__name__}: {str(exc)[:200]}")
        return False


def restore_state_snapshot(path: Path, lane: str = syncspec.CORE) -> str | None:
    """state.db is missing (a new container after a deploy): put back the copy from the database, if there is one and it is intact.
    Returns the export id the restored state belongs to, or None."""
    if path.exists():
        return None
    try:
        _ensure_table()
        with _session() as s:
            row = s.get(SyncStateSnapshot, _snapshot_key(lane))
            if row is None:
                return None
            data, want_sha, want_size, export_id = row.data, row.sha256, row.size, row.export_id
        tmp = path.with_suffix(".restoring")
        sha, size = hashlib.sha256(), 0
        z = zlib.decompressobj(31)
        with tmp.open("wb") as out:                     # streamed back to disk; the uncompressed file is never held in memory
            for i in range(0, len(data), 4 << 20):
                piece = z.decompress(data[i:i + (4 << 20)])
                sha.update(piece); size += len(piece); out.write(piece)
            tail = z.flush(); sha.update(tail); size += len(tail); out.write(tail)
        data = None
        if sha.hexdigest() != want_sha or size != want_size:
            tmp.unlink(missing_ok=True)
            log.warning("upload state: the copy in the database is damaged and was NOT used (the next load runs in full)")
            return None
        os.replace(tmp, path)
        log.info("upload state: restored the remembered state of export %s from the database (%s bytes)", export_id, size)
        record(None, "state", "ok", export_id, detail=f"remembered state restored from the database ({size} bytes)")
        return export_id
    except Exception as exc:  # noqa: BLE001
        log.warning("upload state: the copy in the database could not be restored: %s", exc)
        return None


def log_entries(limit: int = 100) -> list[dict[str, Any]]:
    _ensure_table()
    with _session() as s:
        rows = s.execute(select(UploadLog).where(UploadLog.environment == settings.environment).order_by(UploadLog.id.desc()).limit(limit)).scalars().all()
        return [{"at": r.at, "ip": r.ip, "export_id": r.export_id, "action": r.action, "table": r.table, "bytes": r.bytes, "outcome": r.outcome, "detail": r.detail} for r in rows]


# ---------------------------------------------------------------- key and lockout
def locked(ip: str | None) -> bool:
    _ensure_table()
    since = datetime.utcnow() - timedelta(minutes=LOCK_WINDOW_MIN)
    with _session() as s:
        n = s.execute(select(UploadLog.id).where(UploadLog.environment == settings.environment, UploadLog.ip == (ip or ""), UploadLog.action == "auth-failed",
                                                 UploadLog.at >= since)).all()
    return len(n) >= LOCK_FAILURES


def key_ok(offered: str | None) -> bool:
    key = (settings.upload_api_key or "").strip()
    return bool(offered) and bool(key) and hmac.compare_digest(offered.encode(), key.encode())


# ---------------------------------------------------------------- storage
def upload_dir() -> Path:
    base = (settings.sync_upload_dir or "").strip() or os.path.join(tempfile.gettempdir(), "mclabor-uploads")
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _folder(export_id: str) -> Path:
    if not EXPORT_ID.match(export_id):
        raise ValueError("export id has an unexpected form")
    return upload_dir() / export_id


def _write_status(folder: Path, **fields: Any) -> dict[str, Any]:
    cur = read_status(folder.name) or {}
    cur.update(fields)
    cur["updated_at"] = datetime.utcnow().isoformat(timespec="seconds")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "status.json").write_text(json.dumps(cur, default=str), encoding="utf-8")
    return cur


def read_status(export_id: str) -> dict[str, Any] | None:
    try:
        p = _folder(export_id) / "status.json"
    except ValueError:
        return None
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def store_file(export_id: str, table: str, stream: BinaryIO, declared_length: int | None) -> dict[str, Any]:
    """Store one table file. Refuses unknown tables, a wrong size, anything that is not gzip, and an upload already closed."""
    if not TABLE_NAME.match(table) or (table not in syncspec.approved_tables() and not arupload.is_aux_table(table)):
        raise ValueError(f"{table} is not an approved table")
    max_bytes = int(settings.upload_max_file_mb) * 1024 * 1024
    if declared_length is not None and declared_length > max_bytes:
        raise ValueError(f"file larger than {settings.upload_max_file_mb} MB")
    folder = _folder(export_id)
    st = read_status(export_id)
    if st and st.get("state") == "rejected":
        # a rejected export may be sent again unchanged (same export id): that is how an export that an administrator has since authorized is loaded
        _write_status(folder, state="receiving", resent_after_rejection=True)
    elif st and st.get("state") not in (None, "receiving"):
        raise ValueError(f"upload {export_id} is already {st.get('state')}; start a new export")
    (folder / "tables").mkdir(parents=True, exist_ok=True)
    total = sum(f.stat().st_size for f in (folder / "tables").glob("*.jsonl.gz"))
    max_total = int(settings.upload_max_total_mb) * 1024 * 1024
    target = folder / "tables" / f"{table}.jsonl.gz"
    tmp = target.with_suffix(".part")
    h = hashlib.sha256()
    n = 0
    with tmp.open("wb") as out:
        first = True
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            if first:
                if chunk[:2] != b"\x1f\x8b":
                    out.close(); tmp.unlink(missing_ok=True)
                    raise ValueError("not a gzip file")
                first = False
            n += len(chunk)
            if n > max_bytes or total + n > max_total:
                out.close(); tmp.unlink(missing_ok=True)
                raise ValueError("upload exceeds the size limit")
            h.update(chunk)
            out.write(chunk)
    if n == 0:
        tmp.unlink(missing_ok=True)
        raise ValueError("empty file")
    tmp.replace(target)
    _write_status(folder, state="receiving", files=len(list((folder / "tables").glob("*.jsonl.gz"))))
    return {"table": table, "bytes": n, "sha256": h.hexdigest()}


def accept_manifest(export_id: str, manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate the complete file set against the manifest and the approved list; on success mark it ready for processing."""
    folder = _folder(export_id)
    if str(manifest.get("export_id", "")) != export_id:
        raise ValueError("the manifest's export_id differs from the upload's")
    tables_dir = folder / "tables"
    if not tables_dir.exists():
        raise ValueError("no table files were uploaded")
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    _write_status(folder, state="validating")
    # AR-only (historical snapshot) upload: validated against the AR schema, kept separate from the office sync.
    if arupload.is_aux_manifest(manifest):
        try:
            summary = arupload.validate(tables_dir.parent, manifest)
        except Exception as exc:  # noqa: BLE001 - every refusal is recorded the same way
            _write_status(folder, state="failed", error=str(exc)[:400])
            shutil.rmtree(tables_dir, ignore_errors=True)
            raise ValueError(str(exc)) from exc
        return _write_status(folder, state="validated", aux=True, label=f"AR snapshot as of {manifest.get('as_of')}",
                             exported_at=manifest.get("exported_at"), latest_activity=manifest.get("as_of"), row_total=summary["rows"])
    try:
        from .syncagent import ExportSource

        src = ExportSource(folder, max_age_hours=float(settings.upload_max_age_hours))   # format, partial, age, tables, columns
        for table, info in manifest["tables"].items():
            path = tables_dir / f"{table}.jsonl.gz"
            if not path.exists():
                raise ValueError(f"{table}: file missing from the upload")
            if hashlib.sha256(path.read_bytes()).hexdigest() != str(info.get("sha256", "")).lower():
                raise ValueError(f"{table}: checksum differs from the manifest")
            if int(info.get("bytes", path.stat().st_size)) != path.stat().st_size:
                raise ValueError(f"{table}: size differs from the manifest")
            with gzip.open(path, "rb") as f:   # the whole file must decompress
                while f.read(4 * 1024 * 1024):
                    pass
        extra = [p.name for p in tables_dir.glob("*.jsonl.gz") if p.name[: -len(".jsonl.gz")] not in manifest["tables"]]
        if extra:
            raise ValueError(f"files not listed in the manifest: {', '.join(extra[:5])}")
    except Exception as exc:  # noqa: BLE001 - every refusal is recorded the same way
        _write_status(folder, state="failed", error=str(exc)[:400])
        shutil.rmtree(tables_dir, ignore_errors=True)
        raise ValueError(str(exc)) from exc
    return _write_status(folder, state="validated", label=src.label, exported_at=src.exported_at.isoformat(timespec="seconds"),
                         latest_activity=manifest.get("latest_activity"), row_total=manifest.get("row_total"))


# ---------------------------------------------------------------- processing
_lock = threading.Lock()


def _lock_file(lane: str = syncspec.CORE) -> Path:
    return upload_dir() / ("processing.lock" if lane == syncspec.CORE else f"processing-{lane}.lock")


def _take_processing_lock(export_id: str, lane: str = syncspec.CORE) -> bool:
    """One load at a time PER LANE: a long load of the extra tables never makes a core upload wait."""
    lf = _lock_file(lane)
    with _lock:
        if lf.exists():
            try:
                held = json.loads(lf.read_text(encoding="utf-8"))
                age = time.time() - float(held.get("at", 0))
                if age < PROCESSING_STALE_MIN * 60:
                    return False
            except (json.JSONDecodeError, ValueError):
                pass
        lf.write_text(json.dumps({"export_id": export_id, "at": time.time(), "pid": os.getpid()}), encoding="utf-8")
        return True


def _release_processing_lock(lane: str = syncspec.CORE) -> None:
    _lock_file(lane).unlink(missing_ok=True)


def process(export_id: str, engine=None) -> dict[str, Any]:
    """Load a validated upload into the mirror (blocking; the router runs it in a thread). Returns the final status."""
    from . import search as search_service
    from . import syncagent
    from .database import engine as app_engine

    folder = _folder(export_id)
    st = read_status(export_id) or {}
    if st.get("state") != "validated":
        raise ValueError(f"upload {export_id} is {st.get('state') or 'unknown'}, not validated")
    try:
        _manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        _manifest = {}
    try:
        lane = syncspec.CORE if arupload.is_aux_manifest(_manifest) else syncspec.manifest_lane(_manifest)
    except ValueError:
        lane = syncspec.CORE
    extra = lane == syncspec.EXTRA
    if not _take_processing_lock(export_id, lane):
        raise ValueError("another upload is being processed; try again in a few minutes")
    _write_status(folder, state="processing", lane=lane, started_at=datetime.utcnow().isoformat(timespec="seconds"))
    # AR-only snapshot: isolated upsert into the AR tables; never reads, writes or deletes the core 33-table mirror.
    if arupload.is_aux_manifest(_manifest):
        try:
            rep = arupload.load(engine or app_engine, folder, _manifest)
            search_service.clear_result_cache()
            final = _write_status(folder, state="done", finished_at=datetime.utcnow().isoformat(timespec="seconds"),
                                  mode="ar-snapshot", tables=len(rep), upserted=sum(rep.values()), deleted=0, as_of=_manifest.get("as_of"))
            record(None, "process", "ok", export_id, detail=f"AR snapshot loaded: {rep}")
            return final
        except Exception as exc:  # noqa: BLE001
            record(None, "process", "failed", export_id, detail=f"{type(exc).__name__}: {exc}")
            return _write_status(folder, state="failed", finished_at=datetime.utcnow().isoformat(timespec="seconds"), error=f"{type(exc).__name__}: {str(exc)[:300]}")
        finally:
            shutil.rmtree(folder / "tables", ignore_errors=True)
            _release_processing_lock()
            _prune(keep=10)
    from . import syncstage

    real_state = upload_dir() / ("state-extra.db" if extra else "state.db")      # each lane remembers its own tables
    work_state = upload_dir() / f"state-{export_id}.work.db"      # the agent's remembered state of THIS load; it replaces the real one only after the commit
    restore_state_snapshot(real_state, lane)                     # a deploy empties SYNC_UPLOAD_DIR: take the copy kept in the database
    if real_state.exists():
        shutil.copyfile(real_state, work_state)
    state = syncagent.State(work_state)
    mirror_engine = engine or app_engine
    target_cls = syncagent.QuietTarget if extra else syncagent.DirectTarget      # the extra lane writes no entry in the run history (the banner's "last updated")
    target = target_cls(engine=mirror_engine)
    source = None
    conn = None
    committed = False
    state_kept = False
    try:
        source = syncagent.ExportSource(folder, max_age_hours=float(settings.upload_max_age_hours))
        target.bootstrap()
        # ---- gate 1: pre-flight on the staged export. Nothing has been written to the mirror yet.
        from . import syncmirror as _sm

        carried = set(source.spec)                                # the tables this export carries: the only ones this load reads, writes, counts or deletes from
        problems = syncstage.preflight(source, _sm.row_counts(mirror_engine, carried), state.get_meta("last_latest_activity"))
        stop = syncstage.blocking(problems, export_id)
        if stop:
            record(None, "process", "rejected", export_id, detail="; ".join(stop[:10]))
            return _write_status(folder, state="rejected", finished_at=datetime.utcnow().isoformat(timespec="seconds"), phase="pre-flight",
                                 error=f"The export was NOT loaded; the website keeps its current data. {len(stop)} problem(s): " + " | ".join(stop[:6])[:600],
                                 problems=[str(p) for p in stop[:30]])
        soft_accepted = [str(p) for p in problems if p not in stop and p.kind == syncstage.SOFT]
        notes = [str(p) for p in problems if p.kind == syncstage.NOTE]
        auth = syncstage.override_authorization(export_id) if soft_accepted else None
        if soft_accepted and auth:
            record(None, "override", "ok", export_id, detail=f"accepted by {auth['authorized_by']}: {auth['reason']} | problems accepted: " + "; ".join(soft_accepted)[:600])
        # ---- gate 2: the load runs in ONE transaction; the mirror changes only if the post-load checks pass
        load_started = datetime.utcnow() - timedelta(seconds=2)
        first_time = [t for t in source.spec if not state.knows(t)]   # tables this lane's state has never loaded (a batch of the extra lane's first load)
        conn = mirror_engine.connect()
        tx = conn.begin()
        if conn.dialect.name == "postgresql":
            conn.exec_driver_sql(f"SET LOCAL statement_timeout = {int(LOAD_STATEMENT_TIMEOUT_S) * 1000}")     # this transaction only
        txt = target_cls(engine=syncstage.TxEngine(conn))
        rep = syncagent.run(source, txt, state, allow_mass_delete=bool(soft_accepted))
        # A fresh state cannot know what disappeared since the mirror was last loaded; every table in an export is complete by
        # construction, so anything in the mirror that is not in the export is removed now: all tables of a full run, and in the
        # extra lane every table that is loaded for the first time.
        complete = list(source.spec) if rep["mode"] == "full" else (first_time if extra else [])
        if complete:
            removed = _delete_rows_missing_from_export(source, txt, rep, complete, record_run=not extra)
            rep["deleted"] += removed
        post = reconcile_counts(rep, syncstage.TxEngine(conn), carried)
        if rep.get("skipped_deletions") and not soft_accepted:
            post.append(f"{rep['skipped_deletions']} deletion(s) were held back as implausible (unexpected deletions)")
        if post:
            tx.rollback()
            tx = None
            if not extra:
                _fail_runs_since(load_started, "rolled back after validation: " + "; ".join(post[:3]))
            record(None, "process", "rejected", export_id, detail="post-load validation: " + "; ".join(post[:10]))
            return _write_status(folder, state="rejected", finished_at=datetime.utcnow().isoformat(timespec="seconds"), phase="post-load",
                                 error="The export failed validation after a trial load and was rolled back; the website keeps its current data: " + " | ".join(post[:6])[:600],
                                 problems=post[:30])
        tx.commit()
        committed = True
        rep["integrity_problems"] = []
        if soft_accepted:
            rep["warnings"] = list(rep.get("warnings") or []) + [f"ACCEPTED by {auth['authorized_by']} ({auth['reason']}): {p}" for p in soft_accepted]
        if notes:
            rep["warnings"] = list(rep.get("warnings") or []) + [f"NOTE: {p}" for p in notes]
            record(None, "process", "warning", export_id, detail="; ".join(notes)[:600])
        state.set_meta("last_export_id", source.export_id)
        if source.manifest.get("latest_activity"):
            state.set_meta("last_latest_activity", str(source.manifest["latest_activity"]))
        try:   # single numbers the office computed instead of sending the records (e.g. the Health Ins alarm count)
            from . import webstore

            if not extra:
                webstore.set_summaries(source.manifest.get("summaries"), f"{source.label} / {source.export_id}")
        except Exception as exc:  # noqa: BLE001 - a summary must never fail a data load
            record(None, "process", "warning", export_id, detail=f"summaries not stored: {type(exc).__name__}: {exc}")
        search_service.clear_result_cache()
        search_service.clear_vocab_cache()
        # the remembered state of this committed load replaces the old one, and a copy goes to the database BEFORE "done" is
        # reported: a deploy right after the upload finished can never leave the website with an older copy
        state.close()
        try:
            os.replace(work_state, real_state)
            state_kept = True
            save_state_snapshot(real_state, export_id, lane)
        except OSError as exc:
            log.warning("upload state: the remembered state could not be kept: %s", exc)
        final = _write_status(folder, state="done", lane=lane, finished_at=datetime.utcnow().isoformat(timespec="seconds"), mode=rep["mode"], tables=rep["tables"],
                              upserted=rep["upserted"], deleted=rep["deleted"], unchanged=rep["unchanged"], source_rows=rep["source_rows"],
                              seconds=rep["seconds"], warnings=rep["warnings"], integrity_problems=rep["integrity_problems"])
        record(None, "process", "ok", export_id, detail=f"{lane} lane, {rep['tables']} table(s), {rep['mode']}: {rep['upserted']} upserted, {rep['deleted']} deleted, {rep['unchanged']} unchanged, {rep['seconds']:.0f} s")
        return final
    except syncagent.NothingNew as exc:
        record(None, "process", "ok", export_id, detail=f"nothing new: {exc}")
        return _write_status(folder, state="nothing_new", finished_at=datetime.utcnow().isoformat(timespec="seconds"), detail=str(exc)[:400])
    except Exception as exc:  # noqa: BLE001
        try:
            if conn is not None and not committed:
                conn.rollback()                 # nothing of this load stays in the mirror
        except Exception:  # noqa: BLE001
            pass
        record(None, "process", "failed", export_id, detail=f"{type(exc).__name__}: {exc}")
        return _write_status(folder, state="failed", finished_at=datetime.utcnow().isoformat(timespec="seconds"), error=f"{type(exc).__name__}: {str(exc)[:300]}")
    finally:
        shutil.rmtree(folder / "tables", ignore_errors=True)   # the data files never stay on the website's disk
        state.close()
        try:
            if conn is not None:
                if not committed:
                    conn.rollback()
                conn.close()
        except Exception:  # noqa: BLE001
            pass
        try:   # the remembered state follows the mirror: kept only when the load was committed (or nothing new was found)
            if committed and not state_kept:                   # (normally already done before "done" was reported)
                os.replace(work_state, real_state)
                save_state_snapshot(real_state, export_id, lane)  # ... and keep a copy in the database, so the next deploy does not force a full reload
            elif not committed:
                work_state.unlink(missing_ok=True)
        except OSError:
            pass
        if source is not None:
            source.close()
        _release_processing_lock(lane)
        _prune(keep=10)


def _fail_runs_since(since: datetime, why: str) -> None:
    """The load was rolled back: the run records the agent wrote as successful must not stay 'success' (the banner would show fresh data)."""
    from . import syncmirror

    for r in syncmirror.recent_runs(6):
        if r["status"] == "success" and r["started_at"] and r["started_at"] >= since:
            syncmirror.finish_run(r["id"], "failed", error=why[:480])


def reconcile_counts(rep: dict, engine, tables=None) -> list[str]:
    """Row counts of what the export said (per table) against the mirror after the load; [] = every table matches.
    ``tables``: the tables the export carried (the other lane's tables are not this load's business)."""
    from . import syncagent, syncmirror

    try:
        return syncagent.compare_counts(rep, {"counts": syncmirror.row_counts(engine, tables)})
    except Exception as exc:  # noqa: BLE001 - the check must never fail a data load
        return [f"the count check itself failed: {type(exc).__name__}: {str(exc)[:120]}"]


def _delete_rows_missing_from_export(source, target, rep: dict[str, Any], tables: list[str] | None = None, record_run: bool = True) -> int:
    from sqlalchemy import select, text

    from . import syncmirror

    removed = 0
    md = syncspec.mirror_metadata()
    spec = getattr(source, "spec", None) or syncspec.approved_tables()
    names = [t for t in spec if tables is None or t in tables]
    run_id = None
    if record_run:
        run_id = syncmirror.start_run("incremental", source.label, "website-upload", allow_mass_delete=False,
                                      mirror_rows=sum(max(0, n) for n in syncmirror.row_counts(target.engine, set(spec)).values()))
    try:
        for table in names:
            cols = spec[table]
            pk = syncspec.primary_key(table)
            keep: set[int] = set()
            for page in source.read(table, cols):
                keep.update(int(r[pk]) for r in page if r.get(pk) is not None)
            with target.engine.connect() as conn:
                have = {int(r[0]) for r in conn.execute(select(md.tables[table].c[pk]))}
            gone = sorted(have - keep)
            for i in range(0, len(gone), syncmirror.BATCH_MAX):
                removed += target.delete(run_id, table, gone[i:i + syncmirror.BATCH_MAX])
        if run_id is not None:
            syncmirror.finish_run(run_id, "success", tables=rep["tables"], upserted=0, deleted=removed, source_rows=rep["source_rows"])
    except Exception as exc:  # noqa: BLE001
        if run_id is not None:
            syncmirror.finish_run(run_id, "failed", error=f"completeness deletion: {exc}")
        raise
    return removed


def _prune(keep: int) -> None:
    folders = sorted((p for p in upload_dir().iterdir() if p.is_dir() and EXPORT_ID.match(p.name)), key=lambda p: p.name, reverse=True)
    for p in folders[keep:]:
        shutil.rmtree(p, ignore_errors=True)


def _process_safely(export_id: str) -> None:
    try:
        process(export_id)
    except Exception as exc:  # noqa: BLE001 - a thread must not die silently
        log.error("upload %s: processing could not start: %s", export_id, exc)
        try:
            _write_status(_folder(export_id), state="failed", error=str(exc)[:400])
        except Exception:  # noqa: BLE001
            pass


def start_processing(export_id: str) -> None:
    threading.Thread(target=_process_safely, args=(export_id,), name=f"upload-{export_id}", daemon=True).start()
