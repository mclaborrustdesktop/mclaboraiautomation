"""Guard for automated browser tests / audits of the website.

Every automated suite that drives the running website calls require_isolated() first. It stops the run unless the
backend on :8000 reports an ISOLATED web store (GET /api/health -> "web_store": "isolated"), so a test can never save,
delete or re-seed views, notes, locks or sign-in records in the shared backend/web_auth.db again.

Start a suitable backend with start_isolated_backend.py (fresh tracking DB + fresh web store, never reused or deleted).
"""
import json
import sys
import urllib.request


def require_isolated(backend: str = "http://127.0.0.1:8000") -> None:
    try:
        with urllib.request.urlopen(backend + "/api/health", timeout=20) as r:
            health = json.loads(r.read())
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"tw_guard: the backend at {backend} did not answer /api/health ({exc}); start one with start_isolated_backend.py")
    if health.get("web_store") != "isolated":
        sys.exit(f"tw_guard: REFUSED - the backend at {backend} uses a shared web store (web_store={health.get('web_store')!r}). "
                 "Automated tests must not modify backend/web_auth.db. Start an isolated backend with "
                 "tools/this-week-tests/start_isolated_backend.py and run the suite again.")
    if not health.get("demo"):
        sys.exit("tw_guard: REFUSED - the backend is not on demo data.")
