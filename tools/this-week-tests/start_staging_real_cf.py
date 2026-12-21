"""Release-candidate STAGING on this computer (round 55): the production-shaped backend on :8000 over the approved Computer 27 data (local PostgreSQL mirror, pgserver) with the individual
authentication of the release plan switched ON. Nothing leaves this computer; no Railway, Cloudflare or SERVER-1 setting is touched.

    backend\\.venv\\Scripts\\python.exe tools\\this-week-tests\\start_staging_real_cf.py <pgserver data dir> <key dir>

* DATA_SOURCE=staging (real-data behaviour of production: restricted columns withheld, access lists, SITE_MODE=search-only, writes refused)
* ACCESS_MODE=passcode: the shared password stays as the second factor (a staging-only test password, written to <key dir>/settings.txt - NOT the production password)
* GATEWAY_PLATFORM=cloudflare-access, REQUIRE_GATEWAY_IDENTITY and REQUIRE_INDIVIDUAL_IDENTITY ON; Cloudflare's published keys are replaced by a LOCAL RSA key pair (private.pem in <key dir>);
  signature, issuer, audience and expiry are verified by the production code.
* every active staff record is on the access list of this staging only (production's access list is the owner's to confirm).
"""
import secrets
import logging
import os
import socket
import sys
from pathlib import Path

BACKEND = Path(os.environ.get("R56_BACKEND") or Path(__file__).resolve().parents[2] / "backend")   # R56_BACKEND: a different backend folder (rollback test of the previous release)
PORT = int(os.environ.get("R58_PORT", "8000"))   # a second stack next to the demo regression
INDIVIDUAL = os.environ.get("R56_INDIVIDUAL", "true")   # "false" rehearses the rollback that switches individual authentication off
PASSWORD = os.environ.get("R57_SITE_PASSWORD") or secrets.token_urlsafe(24)   # Round 66: never hardcoded - set R57_SITE_PASSWORD to pin one, otherwise a fresh value per start (it is written to <key dir>/settings.txt for the browser suites)
TEAM, AUD = "mclabor-staging.cloudflareaccess.com", "aud-tag-staging-0123456789"


def main() -> None:
    pgdir, keydir = Path(sys.argv[1]), Path(sys.argv[2])
    keydir.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit(f"Port {PORT} is in use. Stop it first; nothing was started.")
    import pgserver

    lg = logging.getLogger("pgserver")
    lg.handlers, lg.propagate = [logging.NullHandler()], False
    server = pgserver.get_server(str(pgdir))
    pg = (server.get_uri().rsplit("/", 1)[0] + "/mirror_real_rehearsal").replace("postgresql://", "postgresql+psycopg://", 1)
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (keydir / "private.pem").write_bytes(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (keydir / "settings.txt").write_text(f"{PASSWORD}\n{TEAM}\n{AUD}\n", encoding="utf-8")
    os.environ.update(DATA_SOURCE="staging", STAGING_DATABASE_URL=pg, WEB_AUTH_DATABASE_URL=pg, JWT_SECRET=os.environ.get("R57_JWT_SECRET") or secrets.token_urlsafe(48), ACCESS_MODE="passcode",
                      ANTHROPIC_API_KEY="", MCLABOR_ENV_FILE="none", SEED_ON_STARTUP="false", SITE_MODE="search-only", SYNC_EXPECTED_SOURCE="COMP-27/McLabor via Access export",
                      SITE_DEFAULT_USER="RMV", GATEWAY_PLATFORM="cloudflare-access", CLOUDFLARE_ACCESS_TEAM_DOMAIN=TEAM, CLOUDFLARE_ACCESS_AUD=AUD,
                      REQUIRE_GATEWAY_IDENTITY=INDIVIDUAL, REQUIRE_INDIVIDUAL_IDENTITY=INDIVIDUAL, SITE_LOCK_FAILURES="100000", ACCESS_SEAT_LIMIT="1000",
                      CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000")
    if os.environ.get("R57_SHARED_ONLY"):   # round 57: the ORIGINAL model - shared password only, no Cloudflare / gateway identity at all; SHARED_PAYROLL_COMPANIES / SHARED_FINANCIALS from R57_SHARED / R57_FIN
        for k in ("GATEWAY_PLATFORM", "CLOUDFLARE_ACCESS_TEAM_DOMAIN", "CLOUDFLARE_ACCESS_AUD"):
            os.environ[k] = ""
        os.environ.update(REQUIRE_GATEWAY_IDENTITY="false", REQUIRE_INDIVIDUAL_IDENTITY="false", SHARED_PAYROLL_COMPANIES=os.environ.get("R57_SHARED", ""), SHARED_CONTRACT_WITH=os.environ.get("R59_CW", ""), SHARED_FINANCIALS=os.environ.get("R57_FIN", "false"))
    for k in ("DATABASE_URL", "STAGING_DB_SERVER", "DB_SHAPE", "REQUIRED_SCHEMA_JSON", "SCHEMA_CSV_DIR", "SITE_PASSWORD_HASH", "FACE_SHEET_ENABLED"):
        os.environ.pop(k, None)
    from sqlalchemy import select

    from app import cloudflare_access, models as m
    from app.config import settings
    from app.database import SessionLocal
    from app.security import hash_password

    settings.site_password_hash = hash_password(PASSWORD)
    with SessionLocal() as s:
        settings.web_users = ",".join(i for (i,) in s.execute(select(m.OfficeStaff.Initials).where(m.OfficeStaff.OfficeStaffActive.is_(True))).all() if i)

    class Jwks:
        def get_signing_key_from_jwt(self, token):
            return type("Key", (), {"key": private.public_key()})()
    cloudflare_access._jwk_client = lambda issuer: Jwks()
    print(f"shared-only={bool(os.environ.get('R57_SHARED_ONLY'))} shared_payroll_companies={getattr(settings, 'shared_payroll_companies', 'n/a (previous release)')!r} shared_financials={getattr(settings, 'shared_financials', 'n/a')} shared_contract_with={getattr(settings, 'shared_contract_with', 'n/a')!r} gateway={settings.gateway_platform!r}", flush=True)
    print("Staging release candidate (real-data mirror + individual authentication) on :8000 (Ctrl+C to stop)", flush=True)
    import uvicorn

    uvicorn.run("app.main:app", port=PORT, host="127.0.0.1")


if __name__ == "__main__":
    main()
