from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from sqlalchemy import text

from . import financial_policy
from . import search as search_service
from . import webauth
from .ai import ai_mode
from .config import settings
from .database import Base, SessionLocal, engine
from .observability import RequestContextMiddleware, configure_logging
from .production import ProductionWriteBlocked
from .routers import audit as audit_router
from .routers import accounts_receivable, auth, customers, dashboard, employees, lookups, menu, projects, search, system, tracking, users
from .routers import sync as sync_router
from .routers import tracking_email_templates, tracking_imports, tracking_kickbacks, tracking_wcc, tracking_wccreport
from .seed import seed

configure_logging()
log = logging.getLogger("mclabor")


@asynccontextmanager
async def lifespan(app: FastAPI):
    for warning in settings.security_warnings():
        log.warning("CONFIG: %s", warning)
    if settings.is_real_data:
        problems = settings.environment_problems()
        known = webauth.demo_password_holders()
        if known:
            problems.append(f"{known} web sign-in account(s) still use the demo password. Remove the demo sign-in file or set new passwords.")
        if problems:
            raise RuntimeError(f"Refusing to start in the {settings.environment} environment: " + " ".join(problems))
        # Never create tables or seed on real data (the client's SQL Server, or the cloud database built by app.pgschema).
        if settings.is_postgres:
            log.info("Environment: %s on PostgreSQL (%s shape, %s)", settings.environment_label, "production" if settings.production_shape else "demo",
                     "SEARCH-ONLY mirror fed by the office sync agent" if settings.search_only else "read-write")
            if settings.search_only and not settings.sync_enabled:
                log.warning("CONFIG: the site is search-only but SYNC_API_KEY is not set: the office agent cannot refresh it.")
            if settings.search_only:
                # ADD-ONLY mirror migration (create missing approved tables, add missing approved columns
                # as NULL). Never alters or drops anything, never touches rows: it only keeps the mirror's
                # shape in step with the deployed approved schema, so a deploy that widens the schema cannot
                # break the site. The new columns stay empty until the office agent's next synchronization.
                try:
                    from . import syncmirror

                    made = syncmirror.bootstrap(engine)
                    log.info("Mirror schema check: %s approved table(s) present (add-only migration applied where needed)", len(made))
                except Exception as exc:  # noqa: BLE001 - a shape check must never stop the site from starting
                    log.error("Mirror schema check failed: %s", exc)
        else:
            log.info("Environment: %s on SQL Server %s (%s)", settings.environment_label, settings.db_expected_server_name, "read-write" if settings.sql_writes_allowed else "read-only")
        from .routers.users import access_summary

        seats = access_summary()
        log.info("Website access: %s authorized (%s administrators, %s users), seat limit %s", seats["authorized"], seats["administrators"], seats["users"], seats["seat_limit"] or "none")
        if seats["warning"]:
            log.warning("ACCESS: %s", seats["message"])
        yield
        return
    Base.metadata.create_all(engine)
    if settings.seed_on_startup:
        with SessionLocal() as db:
            created = seed(db)
            if created:
                log.info("Seeded demo database: %s", created)
    with SessionLocal() as db:
        made = webauth.ensure_demo_credentials(db)  # demo users only; web passwords are separate from tblOfficeStaff
        if made:
            log.info("Created %s demo web sign-in credential(s)", made)
    log.info("AI search mode: %s", ai_mode())
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Employee, customer and job management for MC Labor with AI-powered search. Demo build on synthetic data.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestContextMiddleware)
for r in (auth, users, lookups, employees, customers, projects, tracking_kickbacks, tracking_wcc, tracking_wccreport, tracking_email_templates, tracking_imports, tracking, accounts_receivable, search, dashboard, system, audit_router,
          sync_router, menu):
    app.include_router(r.router)


# Round 66: the search-only guard used SUFFIX / PREFIX matching ("/password", "/web-access", "/check-duplicates", startswith("/api/auth/") ...), so a NEW route that happened to end
# (or start) like an allowed one was silently exempt from the 423. Now only these exact route shapes are exempt: nothing else is, whatever it is called. A {name} is one path segment.
# They never write to the business database or the mirror: sign-in / web passwords / device approvals / saved views / locks / send-and-log helpers use the website's OWN store
# (webstore.py), the office agent's feed has its own key, and Export View builds an .xlsx from rows the page sends.
# The business deletions under /api/menu/ (delete-week, delete-blank-employees) are NOT listed and stay blocked until production write-back is approved.
# Adding a route here is a deliberate, reviewed change (tests/test_round66_write_guard.py pins this list).
EXEMPT_WRITE_ROUTES: tuple[str, ...] = (
    # sign-in, the password screen and device approvals (web sign-in store)
    "/api/auth/login", "/api/auth/unlock", "/api/auth/change-password",
    "/api/auth/device/options", "/api/auth/device/register/options", "/api/auth/device/register/verify", "/api/auth/device/start", "/api/auth/device/verify",
    "/api/auth/devices/{device_id}/approve", "/api/auth/devices/{device_id}/revoke",
    "/api/users/{user_id}/password", "/api/users/{user_id}/web-access",
    # read-only searches that are POST only because they carry a body
    "/api/search", "/api/customers/check-duplicates", "/api/employees/check-duplicates",
    # Export View (round 59): re-validates scoped forms against the caller's company scope and withholds financial columns (assigned_export)
    "/api/tracking/assigned-search/export",
    # the website's own store (webstore.py): week locks, home sheet texts, View Map list, saved searches, call log, last Verify/Invoice date-time, saved datasheet views
    "/api/menu/locks/{week}", "/api/menu/content/{key}", "/api/menu/maps", "/api/menu/maps/{map_id}", "/api/menu/searches", "/api/menu/searches/{search_id}",
    "/api/menu/call-log/last", "/api/menu/call-log/{employee_id}", "/api/tracking/date-time", "/api/tracking/views/{form}/{view:path}",
    # the office updater's status report (upload key) and sends that write no business data
    "/api/menu/chromedriver/report", "/api/menu/send-tracking-report", "/api/menu/send-schedule", "/api/menu/send-verify-hours", "/api/menu/send-hours-autotext", "/api/menu/send-employee-message",
    # who-else-is-viewing: the handlers do nothing at all while the site is search-only (round 66)
    "/api/tracking/presence", "/api/tracking/presence/leave",
    # the office agent's one-way feed into the mirror (its own key; refused unless SYNC_API_KEY is set)
    "/api/sync/bootstrap", "/api/sync/runs", "/api/sync/runs/{run_id}/delete", "/api/sync/runs/{run_id}/finish", "/api/sync/runs/{run_id}/upsert",
    "/api/sync/documents/{entity}/{entity_id}/{kind}", "/api/sync/upload/{export_id}/manifest", "/api/sync/upload/{export_id}/tables/{table}", "/api/sync/writeback/{write_id}/mark",
)


def _exempt_pattern(template: str) -> "re.Pattern[str]":
    out = []
    for part in re.split(r"(\{[^}]+\})", template):
        if part.startswith("{") and part.endswith("}"):
            out.append(".+" if part.endswith(":path}") else "[^/]+")
        else:
            out.append(re.escape(part))
    return re.compile("".join(out))


_EXEMPT_WRITE_PATTERNS = tuple(_exempt_pattern(t) for t in EXEMPT_WRITE_ROUTES)


def _is_business_write(request: Request) -> bool:
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return False
    path = request.url.path
    if len(path) > 1:
        path = path.rstrip("/")
    return not any(p.fullmatch(path) for p in _EXEMPT_WRITE_PATTERNS)


async def _queue_writeback(request: Request):
    """The prepared production write-back: with WRITEBACK_QUEUE=true, an ADMINISTRATOR's tracking edit
    on the search-only site is queued for the office applier instead of refused. Returns the 202
    response, or None when the request does not qualify (it then gets the usual 423)."""
    import json as _json

    import jwt as _jwt

    from . import webstore

    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    try:
        claims = _jwt.decode(auth[7:], settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except Exception:  # noqa: BLE001 - not a valid token: fall through to the 423
        return None
    if not claims.get("admin") or claims.get("env") != settings.environment:
        return None
    path = request.url.path
    rec = None
    tail = path.rsplit("/", 1)[-1]
    if tail.isdigit():
        rec = int(tail)
    body = (await request.body()).decode("utf-8", "replace") or None
    try:
        if body:
            _json.loads(body)  # store only well-formed JSON payloads
    except ValueError:
        return None
    qid = webstore.queue_write(request.method, path, "tblTracking", rec, body, claims.get("initials"))
    log.info("writeback: queued #%s %s %s by %s", qid, request.method, path, claims.get("initials"))
    return JSONResponse(status_code=202, content={
        "queued": True, "queue_id": qid,
        "detail": "The change was QUEUED for the office (write-back). It is applied to the office "
                  "McLabor system by the office applier and appears here after the next synchronization.",
    })


@app.middleware("http")
async def _production_read_only(request: Request, call_next):
    # While production writes are not approved, or while the site is a search-only mirror, edits get a clear 423.
    is_write = _is_business_write(request)
    if (is_write and settings.search_only and settings.writeback_queue
            and request.url.path.startswith("/api/tracking")):
        queued = await _queue_writeback(request)
        if queued is not None:
            return queued
    if is_write and settings.search_only:
        return JSONResponse(status_code=423, content={"detail": f"This website is search-only. Records are added and changed in {settings.sync_source_name}; the website shows a copy that is refreshed from it."})
    if not settings.writes_allowed and is_write:
        return JSONResponse(status_code=423, content={"detail": f"Read-only mode: changes to the {settings.environment} database are not enabled."})
    response = await call_next(request)
    if is_write and response.status_code < 400:
        # a record changed: forget remembered counts, filter counts and result ids so the next search is exact
        search_service.clear_result_cache()
    return response


# Whole reports whose content IS company financial figures: refused to the shared password while SHARED_FINANCIALS is false (every other response has its financial fields nulled, see financial_policy.py)
_FINANCIAL_REPORTS = ("/api/tracking/yearly-revenue", "/api/tracking/invoices-by-week", "/api/tracking/margin-by-week", "/api/tracking/margin-calc", "/api/tracking/wcc-rates-edit",
                      "/api/tracking/compare-weeks", "/api/tracking/referral-invoices", "/api/tracking/check-weekly-rates", "/api/menu/tracking-report", "/api/tracking/tracking-export")


@app.middleware("http")
async def _shared_financial_policy(request: Request, call_next):
    response = await call_next(request)
    if not getattr(request.state, "strip_financial", False):
        return response
    path = request.url.path
    if path.startswith(_FINANCIAL_REPORTS):          # whatever the handler answered (even a validation message): the report is not available, and nothing about it is revealed
        return JSONResponse(status_code=403, content={"detail": "This report shows the company's financial figures (revenue, invoices, margin, rates). The shared password is not authorized to view them."})
    if response.status_code >= 300:
        return response
    ctype = response.headers.get("content-type", "")
    if "json" not in ctype:
        return response
    chunks = [c async for c in response.body_iterator]
    body = financial_policy.strip_json_bytes(b"".join(chunks))
    headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type")}
    return Response(content=body, status_code=response.status_code, headers=headers, media_type=ctype.split(";")[0])


@app.exception_handler(ProductionWriteBlocked)
async def _write_blocked(request: Request, exc: ProductionWriteBlocked):
    return JSONResponse(status_code=423, content={"detail": str(exc)})


@app.exception_handler(OperationalError)
async def _database_busy(request: Request, exc: OperationalError):
    text = str(exc.orig).lower()
    if "hyt00" in text or "timeout" in text or "timed out" in text:
        log.warning("Query timeout on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=504, content={"detail": "That search took too long and was stopped. Add a filter (trade, state, city or ZIP) or a more specific word and try again."})
    log.error("Database error on %s %s: %s", request.method, request.url.path, exc.orig)
    return JSONResponse(status_code=503, content={"detail": "The database is not available right now. Please try again in a moment."})


@app.exception_handler(PoolTimeout)
async def _pool_busy(request: Request, exc: PoolTimeout):
    return JSONResponse(status_code=503, content={"detail": "The system is busy. Please try again in a few seconds."}, headers={"Retry-After": "3"})


@app.exception_handler(IntegrityError)
async def _integrity_error(request: Request, exc: IntegrityError):
    # Safety net: constraint violations that slipped past validation become a 409, never a 500.
    log.warning("Integrity error on %s %s: %s", request.method, request.url.path, exc.orig)
    return JSONResponse(status_code=409, content={"detail": "The change conflicts with existing data (a required field is missing or a linked record does not exist)."})


APP_BUILD = "this-week-controls-2026-12-11"


@app.get("/api/health", tags=["system"])
def health():
    """Liveness: the process is up. Cheap; touches nothing (except a count of the embedded approved tables, to confirm
    which code is deployed and that the schema loads)."""
    try:
        from . import syncspec

        schema_tables = len(syncspec.approved_tables())
    except Exception:  # noqa: BLE001
        schema_tables = -1
    return {"status": "ok", "app": settings.app_name, "ai_mode": ai_mode(), "demo": settings.is_demo, "environment": settings.environment, "access_mode": settings.access,
            "database": settings.db_backend, "writes": settings.writes_allowed, "site_mode": "search-only" if settings.search_only else "full",
            "build": APP_BUILD, "schema_tables": schema_tables,
            "web_store": "shared" if settings.web_store_shared else "isolated"}   # browser test suites require "isolated"


@app.get("/api/ready", tags=["system"])
def ready():
    """Readiness: may traffic be sent here? 503 until the database and the sign-in store answer. No secrets, no records."""
    checks: dict[str, str] = {}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            conn.rollback()
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 - any failure means "not ready", the reason goes to the log only
        log.warning("Readiness: database not reachable (%s)", type(exc).__name__)
        checks["database"] = "unavailable"
    try:
        webauth.account_count()
        checks["sign_in_store"] = "ok"
    except Exception as exc:  # noqa: BLE001
        log.warning("Readiness: sign-in store not reachable (%s)", type(exc).__name__)
        checks["sign_in_store"] = "unavailable"
    ok = all(v == "ok" for v in checks.values())
    return JSONResponse(status_code=200 if ok else 503, content={"status": "ready" if ok else "not ready", "environment": settings.environment, "checks": checks})
