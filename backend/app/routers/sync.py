"""Ingest endpoints for the office synchronization agent, and the "last updated" status the website shows.

The agent is not a person: it proves itself with the sync key (and, behind Cloudflare Access, a service token that
Cloudflare has already checked). These endpoints exist only when SYNC_API_KEY is set and the backend's database is
the PostgreSQL mirror (never SQL Server). They accept only approved tables and columns (syncspec).
"""
from __future__ import annotations

import hmac
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from .. import models as m
from .. import search as search_service
from .. import syncmirror
from .. import syncspec
from ..config import settings
from ..database import engine
from ..security import get_current_user, require_admin

log = logging.getLogger("mclabor.sync")
router = APIRouter(prefix="/api/sync", tags=["sync"])


def require_agent(request: Request) -> None:
    if not settings.sync_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    offered = request.headers.get("X-Sync-Key", "")
    if not offered or not hmac.compare_digest(offered.encode(), settings.sync_api_key.strip().encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sync key missing or wrong")
    if settings.access == "gateway" and (settings.gateway_platform or "").strip().lower() == "cloudflare-access":
        # the agent comes through Cloudflare with a service token; its token has a common_name instead of an e-mail
        from .. import cloudflare_access

        token = request.headers.get("Cf-Access-Jwt-Assertion") or request.cookies.get("CF_Authorization")
        try:
            cloudflare_access.verify(token, require_email=False)
        except cloudflare_access.AccessTokenInvalid:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This address is only reachable through the company gateway.")


class RunIn(BaseModel):
    mode: str = Field("incremental", pattern="^(full|incremental)$")
    source: str | None = Field(None, max_length=120)
    agent: str | None = Field(None, max_length=60)
    allow_mass_delete: bool = False  # lifts the cloud-side deletion guard for this run (the agent's --allow-mass-delete)


class UpsertIn(BaseModel):
    table: str = Field(..., max_length=60)
    rows: list[dict[str, Any]] = Field(..., max_length=syncmirror.BATCH_MAX)


class DeleteIn(BaseModel):
    table: str = Field(..., max_length=60)
    ids: list[int] = Field(..., max_length=syncmirror.BATCH_MAX)


class FinishIn(BaseModel):
    status: str = Field(..., pattern="^(success|failed)$")
    tables: int = 0
    upserted: int = 0
    deleted: int = 0
    source_rows: int | None = None
    error: str | None = Field(None, max_length=500)


def _open(run_id: int) -> None:
    if not syncmirror.run_is_open(run_id):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Run {run_id} is not open (finished, abandoned or unknown). Start a new run.")


@router.post("/bootstrap", dependencies=[Depends(require_agent)])
def bootstrap():
    """Create the mirror tables that do not exist yet (approved columns only, no foreign keys)."""
    return {"tables": syncmirror.bootstrap(engine), "counts": syncmirror.row_counts(engine)}


@router.post("/runs", dependencies=[Depends(require_agent)])
def start_run(body: RunIn):
    mirror_rows = sum(max(0, n) for n in syncmirror.row_counts(engine).values())
    if body.allow_mass_delete:
        log.warning("sync run started WITH the deletion guard lifted (allow_mass_delete) by agent %s", body.agent)
    try:
        run_id = syncmirror.start_run(body.mode, body.source, body.agent, allow_mass_delete=body.allow_mass_delete, mirror_rows=mirror_rows)
    except ValueError as exc:
        log.warning("sync run refused: %s", exc)
        raise HTTPException(status.HTTP_409_CONFLICT, f"Run refused: {exc}")
    return {"run_id": run_id}


@router.post("/runs/{run_id}/upsert", dependencies=[Depends(require_agent)])
def upsert(run_id: int, body: UpsertIn):
    _open(run_id)
    try:
        n = syncmirror.upsert_rows(engine, body.table, body.rows)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))
    return {"upserted": n}


@router.post("/runs/{run_id}/delete", dependencies=[Depends(require_agent)])
def delete(run_id: int, body: DeleteIn):
    _open(run_id)
    try:
        n = syncmirror.delete_rows(engine, body.table, body.ids, run_id=run_id)
    except syncmirror.MassDeleteRefused as exc:
        log.error("sync: %s", exc)
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))  # a 4xx: the agent stops the run instead of retrying
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))
    return {"deleted": n}


@router.post("/runs/{run_id}/finish", dependencies=[Depends(require_agent)])
def finish(run_id: int, body: FinishIn):
    _open(run_id)
    syncmirror.finish_run(run_id, body.status, tables=body.tables, upserted=body.upserted, deleted=body.deleted, source_rows=body.source_rows, error=body.error)
    if body.status == "success":
        search_service.clear_result_cache()
        search_service.clear_vocab_cache()
    log.info("sync run %s finished: %s (%s upserted, %s deleted)", run_id, body.status, body.upserted, body.deleted)
    return {"ok": True}


@router.get("/counts", dependencies=[Depends(require_agent)])
def counts():
    """Row count per mirror table and the source of the last successful run: what the office agent compares its own
    source counts with after a run (reconciliation). Counts only, never a row."""
    last = syncmirror.recent_runs(1)
    return {"environment": settings.environment, "counts": syncmirror.row_counts(engine), "extra_lane": uploadsync.lane_state(syncspec.EXTRA),
            "last_run": {"status": last[0]["status"], "source": last[0]["source"], "finished_at": last[0]["finished_at"]} if last else None}


@router.get("/status")
def sync_status(_: m.OfficeStaff = Depends(get_current_user)):
    """When the information was last refreshed from the office system, and whether it is outdated (every signed-in user)."""
    return syncmirror.status()


@router.get("/runs")
def runs(limit: int = Query(20, ge=1, le=200), _: m.OfficeStaff = Depends(require_admin)):
    """Recent runs of the office agent (administrators), with the mirror's row counts."""
    return {"items": syncmirror.recent_runs(limit), "counts": syncmirror.row_counts(engine) if settings.sync_enabled else {}}


# ---------------------------------------------------------------- export upload from a staff PC (tools/access-export)
from .. import uploadsync  # noqa: E402


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[-1].strip()[:64]   # the LAST entry: added by the platform's edge, not by the client
    return (request.client.host if request.client else "")[:64]


def require_uploader(request: Request) -> str:
    """The staff PC proves itself with the upload key. Wrong keys are logged and locked out per address."""
    if not settings.upload_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    ip = _client_ip(request)
    if uploadsync.locked(ip):
        uploadsync.record(ip, "auth-failed", "locked", detail="address locked after repeated wrong keys")
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many wrong keys from this address; try again later", headers={"Retry-After": str(uploadsync.LOCK_WINDOW_MIN * 60)})
    if not uploadsync.key_ok(request.headers.get("X-Upload-Key")):
        uploadsync.record(ip, "auth-failed", "refused", detail="upload key missing or wrong")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Upload key missing or wrong")
    return ip


@router.get("/upload-ping")
def upload_ping(ip: str = Depends(require_uploader)):
    """The staff PC's connection test: key accepted, nothing else."""
    uploadsync.record(ip, "ping", "ok")
    return {"ok": True, "environment": settings.environment, "expected_source": settings.sync_expected_source}


@router.put("/upload/{export_id}/tables/{table}")
async def upload_table_file(export_id: str, table: str, request: Request, ip: str = Depends(require_uploader)):
    """One compressed table file of an export (raw gzip body)."""
    import io

    length = request.headers.get("content-length")
    body = await request.body()
    try:
        info = uploadsync.store_file(export_id, table, io.BytesIO(body), int(length) if length else len(body))
    except ValueError as exc:
        uploadsync.record(ip, "file", "refused", export_id, table, len(body), str(exc))
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))
    uploadsync.record(ip, "file", "ok", export_id, table, info["bytes"])
    return info


@router.post("/upload/{export_id}/manifest")
def upload_manifest(export_id: str, manifest: dict[str, Any], ip: str = Depends(require_uploader)):
    """The manifest closes the upload: the file set is validated (approved tables and columns, checksums, age, not partial)
    and loading into the mirror starts in the background. Poll GET /api/sync/upload/{export_id} for the outcome."""
    try:
        st = uploadsync.accept_manifest(export_id, manifest)
    except ValueError as exc:
        uploadsync.record(ip, "manifest", "refused", export_id, detail=str(exc))
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))
    uploadsync.record(ip, "manifest", "ok", export_id, detail=f"{st.get('row_total')} rows, label {st.get('label')}, newest record {st.get('latest_activity')}")
    uploadsync.start_processing(export_id)
    return {"accepted": True, "state": "processing", "export_id": export_id}


@router.get("/upload/{export_id}")
def upload_status(export_id: str, ip: str = Depends(require_uploader)):
    st = uploadsync.read_status(export_id)
    if st is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown upload")
    return st


@router.get("/uploads")
def uploads(limit: int = Query(100, ge=1, le=1000), _: m.OfficeStaff = Depends(require_admin)):
    """The upload access log (administrators): every request with its address and outcome; never a row of data."""
    if not settings.upload_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return {"items": uploadsync.log_entries(limit)}


# ---------------------------------------------------------------- the prepared production write-back
# (webstore.WebWriteQueue; see tools/office-writeback). The office applier authenticates with the
# staff PC's upload key, like the export upload.
@router.get("/writeback")
def writeback_pending(ip: str = Depends(require_uploader)):
    from .. import webstore

    return {"items": webstore.list_writes(status="pending")}


class _WritebackMark(BaseModel):
    status: str = Field(..., pattern="^(applied|failed|skipped)$")
    result: str = Field("", max_length=400)


@router.post("/writeback/{write_id}/mark")
def writeback_mark(write_id: int, body: _WritebackMark, ip: str = Depends(require_uploader)):
    from .. import webstore

    if not webstore.mark_write(write_id, body.status, body.result):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Queue entry not found")
    uploadsync.record(ip, "writeback", body.status, str(write_id), detail=body.result[:200])
    return {"ok": True}


# ---------------------------------------------------------------- office document uploads
# (webstore.WebDocument; see tools/office-docs). The office uploads the files the Access screen
# opens from the office drives (W-9 / WC / GL / contract per customer, timesheet per assignment).
@router.put("/documents/{entity}/{entity_id}/{kind}")
async def upload_document(entity: str, entity_id: int, kind: str, request: Request,
                          filename: str = "document.pdf", ip: str = Depends(require_uploader)):
    from .. import webstore

    if not webstore.doc_entity_ok(entity, kind):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown entity or document kind")
    if entity == "employee" and not settings.face_sheets_allowed:
        # personal documents: not even stored on a site that cannot tell its visitors apart
        uploadsync.record(ip, "document", "refused", f"{entity}/{entity_id}/{kind}", detail="employee face sheets are not enabled on this site")
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Employee face sheets are not accepted on this site (FACE_SHEET_ENABLED with individual staff sign-in is required).")
    data = await request.body()
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Empty file")
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Documents are limited to 10 MB")
    ctype = request.headers.get("content-type") or "application/octet-stream"
    doc_id = webstore.save_document(entity, entity_id, kind, filename[:200], ctype.split(";")[0], data)
    uploadsync.record(ip, "document", "ok", f"{entity}/{entity_id}/{kind}", detail=f"{filename} ({len(data)} bytes)")
    return {"ok": True, "id": doc_id, "size": len(data)}
