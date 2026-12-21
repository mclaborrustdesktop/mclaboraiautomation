"""Round 66: the search-only write guard (main._production_read_only) uses an EXACT allow-list of route shapes, not suffix / prefix matching.

Before: a route whose path merely ENDED like an allowed one ("/password", "/web-access", "/check-duplicates", "/api/search") or STARTED like one ("/api/auth/", "/api/sync/",
"/api/menu/maps", "/api/tracking/presence" ...) was exempt from the 423 - so a new business-write route added with such a name would have written on the search-only site.
These tests fail on that code (the first three assertions) and pin the list of exempt routes.
"""
from __future__ import annotations

from starlette.requests import Request

from app import main
from tests.test_company_scope import shared  # noqa: F401 - fixture: the shared password on real-shaped data


def _req(method: str, path: str) -> Request:
    return Request({"type": "http", "method": method, "path": path, "headers": [], "query_string": b"", "scheme": "http", "server": ("t", 80), "client": ("c", 1)})


def test_new_route_ending_in_an_allowed_suffix_is_refused():
    for path in ("/api/employees/5/password", "/api/customers/5/web-access", "/api/tracking/new-thing/check-duplicates", "/api/tracking/anything/api/search",
                 "/api/tracking/x/assigned-search/export", "/api/employees/5/api/auth/login"):
        assert main._is_business_write(_req("POST", path)), f"{path} must be treated as a business write (423 on the search-only site)"


def test_new_route_starting_like_an_allowed_prefix_is_refused():
    for path in ("/api/auth/new-write", "/api/sync/new-write", "/api/menu/mapsX", "/api/menu/maps/1/extra", "/api/tracking/presence-reset", "/api/tracking/presence/extra",
                 "/api/tracking/views", "/api/menu/locks", "/api/menu/content", "/api/menu/send-schedule/extra", "/api/menu/delete-week", "/api/menu/delete-blank-employees"):
        assert main._is_business_write(_req("POST", path)), f"{path} must be refused"
        assert main._is_business_write(_req("DELETE", path)), f"{path} must be refused"


def test_the_exempt_routes_are_exactly_the_listed_ones():
    ok = [("POST", "/api/auth/login"), ("POST", "/api/auth/unlock"), ("POST", "/api/search"), ("POST", "/api/users/7/password"), ("PUT", "/api/users/7/web-access"),
          ("POST", "/api/customers/check-duplicates"), ("POST", "/api/tracking/assigned-search/export"), ("PUT", "/api/menu/locks/2026-12-04"), ("PUT", "/api/menu/content/policies"),
          ("DELETE", "/api/menu/maps/3"), ("POST", "/api/tracking/presence"), ("POST", "/api/tracking/presence/leave/"), ("PUT", "/api/tracking/views/frmTrackingEdit/01 Tracking"),
          ("DELETE", "/api/tracking/views/frmTrackingEdit/Sick Hours/Report"), ("POST", "/api/sync/runs/5/upsert"), ("POST", "/api/tracking/date-time")]
    for method, path in ok:
        assert not main._is_business_write(_req(method, path)), f"{method} {path} must stay exempt"
    assert not main._is_business_write(_req("GET", "/api/tracking/edit-screen"))        # reads are never writes


def test_every_write_route_of_the_app_is_refused_unless_it_is_in_the_exact_list():
    """Walks the OpenAPI schema (every route): a write route is exempt only if some listed template matches it exactly; the exempt set equals the listed set."""
    import re
    schema = main.app.openapi()["paths"]
    exempt_seen: set[str] = set()
    for template, ops in schema.items():
        for method in ops:
            if method.upper() not in ("POST", "PUT", "PATCH", "DELETE"):
                continue
            concrete = re.sub(r"\{[^}:]+(:path)?\}", "x", template)
            if not main._is_business_write(_req(method.upper(), concrete)):
                exempt_seen.add(template)
    listed = {t.replace(":path", "") for t in main.EXEMPT_WRITE_ROUTES}
    assert exempt_seen == listed, (sorted(exempt_seen - listed), sorted(listed - exempt_seen))


def test_search_only_site_answers_423_for_a_write_that_looks_allowed(monkeypatch):
    """End to end through the middleware: a POST to /api/employees/1/password (not an exempt route) gets the 423 on a search-only site."""
    from fastapi.testclient import TestClient
    monkeypatch.setattr(type(main.settings), "search_only", property(lambda self: True))
    r = TestClient(main.app).post("/api/employees/1/password", json={})
    assert r.status_code == 423


class _FakeDb:
    """Records what a handler does to the database: statements executed, rows added, commits."""
    def __init__(self):
        self.statements: list[str] = []
        self.added = 0
        self.commits = 0

    def execute(self, stmt, *a, **k):
        self.statements.append(str(stmt).split()[0].upper())

        class _R:
            def first(self_inner):
                return (1,)

            def all(self_inner):
                return []
        return _R()

    def add(self, obj):
        self.added += 1

    def commit(self):
        self.commits += 1


class _User:
    OfficeStaffID = 7
    Initials = "ZZ"


def test_presence_does_nothing_while_search_only(monkeypatch):
    """Round 66: /presence and /presence/leave insert nothing, delete nothing and commit nothing on a search-only site; off search-only they still register (the test is not vacuous)."""
    from datetime import date

    from app.routers import tracking
    monkeypatch.setattr(type(tracking.settings), "search_only", property(lambda self: True))
    db = _FakeDb()
    out = tracking.screen_presence(customer_id=1, week=date(2026, 12, 4), db=db, user=_User())
    leave = tracking.screen_presence_leave(db=db, user=_User())
    assert out["others"] == [] and out["value"] is None and leave == {"ok": True}
    assert "DELETE" not in db.statements and db.added == 0 and db.commits == 0, (db.statements, db.added, db.commits)
    monkeypatch.setattr(type(tracking.settings), "search_only", property(lambda self: False))
    db2 = _FakeDb()
    tracking.screen_presence(customer_id=1, week=date(2026, 12, 4), db=db2, user=_User())
    assert "DELETE" in db2.statements and db2.added == 1 and db2.commits == 1


def test_edit_screen_does_not_look_customers_up_one_by_one(shared, engine):
    """Round 66 (loading speed): the WC/GL certificate dates used one single-row SELECT per assigned customer and one per Contract-With row (~3,300 statements on the real data).
    Count the statements of the real edit-screen endpoint: single-row tblCustomer / contract-with lookups must not grow with the number of customers."""
    import re

    from sqlalchemy import event, text
    from sqlalchemy.orm import Session
    with Session(engine) as s:
        wk = s.execute(text("SELECT WeekEndingDate FROM tblTracking GROUP BY WeekEndingDate ORDER BY COUNT(*) DESC LIMIT 1")).scalar()
    d = str(wk)[:10]
    shared.configure("default-user", "default-user", financials=False)
    seen: list[str] = []

    def grab(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)
    event.listen(engine, "before_cursor_execute", grab)
    try:
        body = shared.get(f"/api/tracking/edit-screen?week={d}").json()
    finally:
        event.remove(engine, "before_cursor_execute", grab)
    n_assigned = len(body.get("assigned_customers", []))
    single = [q for q in seen if re.search(r'FROM\s+"?tblCustomer"?\s+WHERE\s+"?tblCustomer"?\."?CustomerID"?\s*=\s*\?', q, re.I) or re.search(r'FROM\s+"?tblPullDownContractWith_PayrollCo"?\s+WHERE', q, re.I)]
    assert n_assigned >= 5, "the probe needs several assigned customers (otherwise it proves nothing)"
    assert len(single) < 5, f"{len(single)} single-row customer / contract-with lookups for {n_assigned} assigned customers: they must be set-based"


def test_customer_contract_display_uses_date_or_link_not_only_the_unmaintained_flag():
    """Round 66 (contract badge): the flag ContractOnFile is false for every customer of the mirror; a contract date or a contract file link also means 'On file' (display only)."""
    from datetime import date
    from types import SimpleNamespace

    from app.contract_display import contract_on_file_display
    from app.schemas import CustomerOut, CustomerSummary
    assert "ContractDisplayOnFile" in CustomerOut.model_fields and "ContractDisplayOnFile" in CustomerSummary.model_fields
    assert contract_on_file_display(SimpleNamespace(ContractOnFile=False, ContractDate=date(2025, 8, 27)))
    assert contract_on_file_display(SimpleNamespace(ContractOnFile=False, ContractDate=None, HLinkSalesContract=r"X:\contracts\a.pdf"))
    assert contract_on_file_display(SimpleNamespace(ContractOnFile=False, ContractDate=None, HLinkSalesContractIPG="https://x/y.pdf"))
    assert contract_on_file_display(SimpleNamespace(ContractOnFile=True, ContractDate=None))
    assert not contract_on_file_display(SimpleNamespace(ContractOnFile=False, ContractDate=None, HLinkSalesContract="  ", HLinkSalesContractIPG=None))


def test_sync_status_carries_the_date_of_the_data(engine, monkeypatch):
    """Round 66 banner: the status gives the newest assignment time stamp of the copy ("Data as of ..."), not only the upload time."""
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from app import syncmirror
    with Session(engine) as s:
        newest = s.execute(text("SELECT MAX(AssignmentTimestamp) FROM tblTracking")).scalar()
    syncmirror._DATA_AS_OF.update(at=0.0, value=None)
    got = syncmirror.data_as_of()
    assert newest is not None and got is not None and str(got)[:19].replace("T", " ") == str(newest)[:19].replace("T", " ")
    monkeypatch.setattr(type(syncmirror.settings), "search_only", property(lambda self: True))
    assert "data_as_of" in syncmirror.status()
