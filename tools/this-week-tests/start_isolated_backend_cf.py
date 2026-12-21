"""Start an ISOLATED backend on :8000 in the recommended individual-authentication shape, for the browser test of the complete flow (round 52). Nothing production is touched.

    backend\\.venv\\Scripts\\python.exe tools\\this-week-tests\\start_isolated_backend_cf.py <key dir>

* a FRESH demo database + web store (mclabor_testrun_N.db, web_auth_testrun_N.db; existing files are never reused)
* ACCESS_MODE=passcode: the shared password stays as the second factor (generated per start, or pinned with R57_SITE_PASSWORD; written to <key dir>/settings.txt)
* GATEWAY_PLATFORM=cloudflare-access with REQUIRE_GATEWAY_IDENTITY and REQUIRE_INDIVIDUAL_IDENTITY on
* Cloudflare's published keys are replaced by a LOCAL RSA key pair generated here (written to <key dir>: private.pem for the test to sign "gateway" tokens); signature, issuer, audience and
  expiry are verified exactly as in production (app/cloudflare_access.verify) - only the key source differs.
"""
import secrets
import os
import socket
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend"
PASSWORD = os.environ.get("R57_SITE_PASSWORD") or secrets.token_urlsafe(24)   # Round 66: never hardcoded - set R57_SITE_PASSWORD to pin one, otherwise a fresh value per start (written to <key dir>/settings.txt)
TEAM, AUD = "mclabor-test.cloudflareaccess.com", "aud-tag-isolated-0123456789"


def main() -> None:
    keydir = Path(sys.argv[1])
    keydir.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", 8000)) == 0:
            sys.exit("Port 8000 is in use. Stop it first; nothing was started.")
    n = 1
    while (BACKEND / f"mclabor_testrun_{n}.db").exists() or (BACKEND / f"web_auth_testrun_{n}.db").exists():
        n += 1
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (keydir / "private.pem").write_bytes(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (keydir / "db.txt").write_text(f"mclabor_testrun_{n}.db", encoding="utf-8")
    (keydir / "settings.txt").write_text(f"{PASSWORD}\n{TEAM}\n{AUD}\n", encoding="utf-8")
    os.environ.update(DATA_SOURCE="demo", ACCESS_MODE="passcode", SEED_ON_STARTUP="true", MCLABOR_ENV_FILE="none",
                      DATABASE_URL=f"sqlite:///./mclabor_testrun_{n}.db", WEB_AUTH_DATABASE_URL=f"sqlite:///./web_auth_testrun_{n}.db",
                      CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000", SITE_DEFAULT_USER="ADMIN", GATEWAY_PLATFORM="cloudflare-access",
                      CLOUDFLARE_ACCESS_TEAM_DOMAIN=TEAM, CLOUDFLARE_ACCESS_AUD=AUD, REQUIRE_GATEWAY_IDENTITY="true", REQUIRE_INDIVIDUAL_IDENTITY="true", SITE_LOCK_FAILURES="100")
    from app.security import hash_password

    from app.config import settings

    settings.site_password_hash = hash_password(PASSWORD)          # (the settings object already exists once app.security is imported)
    from app import cloudflare_access

    class Jwks:
        def get_signing_key_from_jwt(self, token):
            return type("Key", (), {"key": private.public_key()})()
    cloudflare_access._jwk_client = lambda issuer: Jwks()
    print(f"Isolated individual-authentication backend: mclabor_testrun_{n}.db (Ctrl+C to stop)", flush=True)
    import uvicorn

    uvicorn.run("app.main:app", port=8000, host="127.0.0.1")


if __name__ == "__main__":
    main()
