# Automated This Week tests: always on isolated databases

Automated browser suites and audits click Save View, Delete View, Seamus Y, notes and similar controls, so they change data.
They must never run against the shared demo store `backend/web_auth.db` (sign-in records, views, notes, locks, audit log).
On 2026-12-08 an audit clicked Delete View there and removed the office view "01 Tracking"; it was restored from the
Access definitions (backup kept as `backend/web_auth.db.backup-2026-12-08-before-view-repair.db`).

1. Start an isolated backend (fresh tracking DB + fresh web store, never reused or deleted):
   `backend\.venv\Scripts\python.exe tools\this-week-tests\start_isolated_backend.py`
2. Run the suites. Each one calls `tw_guard.require_isolated()` first and stops unless `/api/health` reports
   `"web_store": "isolated"` on demo data.

The backend pytest suite is already isolated (`tests/conftest.py` sets `WEB_AUTH_DATABASE_URL=sqlite:///./test_web_auth.db`)
and `tests/test_api.py::test_health` asserts it.
