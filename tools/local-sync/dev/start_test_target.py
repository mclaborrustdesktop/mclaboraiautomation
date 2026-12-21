"""A LOCAL stand-in for the website, for the dry run of Sync-LocalSql.ps1. Nothing production is touched.

    backend\\.venv\\Scripts\\python.exe tools\\local-sync\\dev\\start_test_target.py <pgserver data dir> <work dir> [port=8010] [template database=mirror_real_rehearsal]

* a NEW local PostgreSQL database (r66_sync_target_N) created as a copy of the template (the Dec 10 load, i.e. what production holds) - existing databases are never touched or removed
* the backend on 127.0.0.1:<port> in the production shape (DATA_SOURCE=staging, SITE_MODE=search-only, SYNC_EXPECTED_SOURCE as on Railway) with fresh random upload / sync keys
* the upload key is written to <work dir>\\upload-key.plain.txt ONLY so that Protect-TestKey.ps1 can store it DPAPI-encrypted; that script deletes the plain file at once
"""
import logging
import os
import secrets
import socket
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3] / "backend"


def main() -> None:
    pgdir, work = Path(sys.argv[1]), Path(sys.argv[2])
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 8010
    template = sys.argv[4] if len(sys.argv) > 4 else "mirror_real_rehearsal"
    reuse = sys.argv[5] if len(sys.argv) > 5 else ""          # an existing r66_sync_target_N database made by an earlier start (kept, not recreated)
    work.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            sys.exit(f"Port {port} is in use. Stop it first; nothing was started.")
    import pgserver
    from sqlalchemy import create_engine, text

    lg = logging.getLogger("pgserver")
    lg.handlers, lg.propagate = [logging.NullHandler()], False
    server = pgserver.get_server(str(pgdir))
    base = server.get_uri().rsplit("/", 1)[0]
    admin = create_engine((base + "/postgres").replace("postgresql://", "postgresql+psycopg://", 1), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        have = {r[0] for r in c.execute(text("select datname from pg_database"))}
        if reuse:
            if not reuse.startswith("r66_sync_target_") or reuse not in have:
                sys.exit(f"{reuse} is not an existing r66_sync_target_N database")
            dbname = reuse
        else:
            n = 1
            while f"r66_sync_target_{n}" in have:
                n += 1
            dbname = f"r66_sync_target_{n}"
            c.execute(text(f'CREATE DATABASE "{dbname}" TEMPLATE "{template}"'))
    admin.dispose()
    pg = (base + f"/{dbname}").replace("postgresql://", "postgresql+psycopg://", 1)
    upload_key, sync_key = secrets.token_urlsafe(36), secrets.token_urlsafe(48)
    import base64
    import hashlib

    salt = os.urandom(16)      # a random site password nobody knows: the same pbkdf2 format as app.security.hash_password
    site_hash = f"pbkdf2$120000${base64.b64encode(salt).decode()}${base64.b64encode(hashlib.pbkdf2_hmac('sha256', secrets.token_urlsafe(24).encode(), salt, 120000)).decode()}"
    (work / "upload-key.plain.txt").write_text(upload_key, encoding="ascii")
    (work / "target-db.txt").write_text(dbname, encoding="ascii")
    uploads = work / "uploads"
    uploads.mkdir(exist_ok=True)
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    os.environ.update(DATA_SOURCE="staging", STAGING_DATABASE_URL=pg, WEB_AUTH_DATABASE_URL=pg, JWT_SECRET=secrets.token_urlsafe(48), ACCESS_MODE="passcode", ANTHROPIC_API_KEY="",
                      MCLABOR_ENV_FILE="none", SEED_ON_STARTUP="false", SITE_MODE="search-only", SYNC_EXPECTED_SOURCE="COMP-27/McLabor via Access export",
                      SYNC_API_KEY=sync_key, UPLOAD_API_KEY=upload_key, SITE_PASSWORD_HASH=site_hash, SYNC_UPLOAD_DIR=str(uploads), SITE_LOCK_FAILURES="100000", ACCESS_SEAT_LIMIT="1000",
                      SHARED_FINANCIALS="false", SITE_DEFAULT_USER="RMV", REQUIRE_GATEWAY_IDENTITY="false", REQUIRE_INDIVIDUAL_IDENTITY="false")
    for k in ("DATABASE_URL", "STAGING_DB_SERVER", "DB_SHAPE", "REQUIRED_SCHEMA_JSON", "SCHEMA_CSV_DIR", "FACE_SHEET_ENABLED"):
        os.environ.pop(k, None)
    print(f"Local test target on http://127.0.0.1:{port}  database {dbname}  uploads in {uploads} (Ctrl+C to stop)", flush=True)
    import uvicorn

    uvicorn.run("app.main:app", port=port, host="127.0.0.1")


if __name__ == "__main__":
    main()
