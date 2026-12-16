"""Round 52: the complete individual-authentication flow in an isolated environment (nothing deployed, no production setting touched).

The recommended activation: ACCESS_MODE=passcode (the shared password stays, as a SECOND factor) behind Cloudflare Access, with REQUIRE_GATEWAY_IDENTITY and REQUIRE_INDIVIDUAL_IDENTITY on.
Cloudflare's published keys are replaced by a local RSA key pair; everything else is the production code path: token verification (signature, issuer, audience, expiry), the strict
e-mail -> exactly-one-active-staff mapping, the passcode unlock, the identity-bound session, the payroll-company permissions of BOTH models, exports and direct API requests.
"""
from __future__ import annotations

import time
from datetime import date

import jwt as pyjwt
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import cloudflare_access, models as m, sitepass
from app.config import settings
from app.security import hash_password
from test_class_b_forms import _company_week, _quick_search_employees, _scoped_urls  # noqa: E402

PW = "Correct-Horse-Battery-2026"
TEAM, AUD = "mclabor.cloudflareaccess.com", "aud-tag-0123456789abcdef"
SCOPED = ("Check Weekly Rates", "Employee Hours By Week", "Employee Hours By Month", "Full-Time Employees by Month", "Employees On Site", "Job Employees", "Multiple Jobs")


def _keypair():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private, private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


class _FakeJwks:
    def __init__(self, public_key):
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token):
        if pyjwt.get_unverified_header(token).get("kid") != "test-key":
            raise pyjwt.exceptions.PyJWKClientError("unknown kid")
        return type("Key", (), {"key": self.public_key})()


@pytest.fixture
def world(client, engine, monkeypatch):
    """Five people with different company permissions in both models, the gateway keys, the production-shaped settings."""
    private, pem = _keypair()
    other_private, other_pem = _keypair()
    monkeypatch.setattr(settings, "access_mode", "passcode")
    monkeypatch.setattr(settings, "site_password_hash", hash_password(PW))
    monkeypatch.setattr(settings, "site_default_user", "ADMIN")                      # the SHARED record: must never be the fallback
    monkeypatch.setattr(settings, "gateway_platform", "cloudflare-access")
    monkeypatch.setattr(settings, "cloudflare_access_team_domain", TEAM)
    monkeypatch.setattr(settings, "cloudflare_access_aud", AUD)
    monkeypatch.setattr(settings, "require_gateway_identity", True)
    monkeypatch.setattr(settings, "require_individual_identity", True)
    monkeypatch.setattr(settings, "site_lock_failures", 50)
    monkeypatch.setattr(cloudflare_access, "_jwk_client", lambda issuer: _FakeJwks(private.public_key()))
    sitepass.clear()
    now = int(time.time())

    def cf(email, key=pem, **over):
        claims = {"email": email, "aud": AUD, "iss": f"https://{TEAM}", "iat": now, "exp": now + 600, **over}
        return pyjwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key"})

    made = {"staff": [], "perm": [], "feat": []}
    with Session(engine) as s:
        feats = {int(f.ControlName): f.FeatureID for f in s.query(m.Feature).filter(m.Feature.ObjectName == "Payroll Company On Site")}

        def person(initials, email, companies, models=("A", "F"), active=True):
            o = m.OfficeStaff(Initials=initials, OfficeStaffEmail=email, OfficeStaffActive=active, OfficeStaffFullName=initials, OfficeStaffFirstName=initials, OfficeStaffLastName="E2E", Profile=True)
            s.add(o)
            s.flush()
            made["staff"].append(o.OfficeStaffID)
            for c in companies:
                if "A" in models:
                    s.add(m.PayrollCoOnSitePermission(OfficeStaffID=o.OfficeStaffID, PayrollCoOnSiteID=c))
                if "F" in models:
                    s.add(m.OfficeStaffPermission(OfficeStaffID=o.OfficeStaffID, FeatureID=feats[c]))
            return o.OfficeStaffID
        ids = {"alice": person("ZALI", "alice@mclabor.example", [1]), "bob": person("ZBOB", "bob@mclabor.example", [2, 3]), "carol": person("ZCAR", "carol@mclabor.example", []),
               "dave": person("ZDAV", "dave@mclabor.example", [1, 2, 3], active=False), "e1": person("ZE1", "shared@mclabor.example", [1, 2, 3]), "e2": person("ZE2", "SHARED@mclabor.example", [1, 2, 3]),
               "fay": person("ZFAY", "fay@mclabor.example", [1, 2, 3], models=("A",))}                      # fay: the data model grants everything, the pick-list model nothing
        s.commit()

    def unlock(email=None, token=None, password=PW, ip="203.0.113.50"):
        h = {"X-Forwarded-For": ip, "User-Agent": "pytest"}
        if token is not None:
            h["Cf-Access-Jwt-Assertion"] = token
        elif email:
            h["Cf-Access-Jwt-Assertion"] = cf(email)
        return client.post("/api/auth/unlock", json={"password": password}, headers=h)

    def session(email):
        r = unlock(email)
        assert r.status_code == 200, (email, r.status_code, r.text)
        return {"Authorization": "Bearer " + r.json()["access_token"], "Cf-Access-Jwt-Assertion": cf(email)}, r.json()
    yield type("W", (), {"ids": ids, "cf": staticmethod(cf), "unlock": staticmethod(unlock), "session": staticmethod(session), "other_pem": other_pem, "now": now})
    with Session(engine) as s:
        sid = ",".join(str(i) for i in made["staff"])
        s.execute(text(f"DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID IN ({sid})"))
        s.execute(text(f"DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffID IN ({sid})"))
        s.execute(text(f"DELETE FROM tblOfficeStaff WHERE OfficeStaffID IN ({sid})"))
        s.commit()
    sitepass.clear()


def test_unlock_needs_a_verified_individual_identity_and_never_falls_back_to_the_shared_record(world):
    assert world.unlock(email=None).status_code == 403                                                                  # the right password alone: refused (no SITE_DEFAULT_USER session)
    assert world.unlock(token="not.a.token").status_code == 401
    assert world.unlock(token=world.cf("alice@mclabor.example", key=world.other_pem)).status_code == 401              # signed by somebody else
    assert world.unlock(token=world.cf("alice@mclabor.example", aud="another-app")).status_code == 401
    assert world.unlock(token=world.cf("alice@mclabor.example", iss="https://evil.example")).status_code == 401
    assert world.unlock(token=world.cf("alice@mclabor.example", exp=world.now - 300)).status_code == 401              # expired
    assert world.unlock(email="stranger@mclabor.example").status_code == 403                                           # verified, but not a staff record
    assert world.unlock(email="dave@mclabor.example").status_code == 403                                               # an inactive record (revoked)
    assert world.unlock(email="shared@mclabor.example").status_code == 403                                             # two active records share it: ambiguous, refused
    assert world.unlock(email="alice@mclabor.example", password="wrong-password").status_code == 401                  # the second factor is still checked
    ok = world.unlock(email="alice@mclabor.example")
    assert ok.status_code == 200 and ok.json()["user"]["Initials"] == "ZALI"                                          # exactly her record - not ADMIN
    log = sitepass.recent(50)
    assert any(r["identity"] == "cloudflare:alice@mclabor.example" and r["note"] == "ok" for r in log)                   # the audit trail names the person


def test_a_session_belongs_to_the_person_and_the_gateway_it_was_issued_for(client, world):
    alice, _ = world.session("alice@mclabor.example")
    assert client.get("/api/auth/me", headers=alice).json()["Initials"] == "ZALI"
    bob_cf = {"Authorization": alice["Authorization"], "Cf-Access-Jwt-Assertion": world.cf("bob@mclabor.example")}
    assert client.get("/api/auth/me", headers=bob_cf).status_code == 401                                                # alice's session with bob's gateway identity
    assert client.get("/api/auth/me", headers={"Authorization": alice["Authorization"]}).status_code == 401              # a request that bypassed the gateway
    from app.security import create_site_token
    with Session(__import__("app.database", fromlist=["x"]).SessionLocal().get_bind()) as s:
        admin = s.query(m.OfficeStaff).filter(m.OfficeStaff.Initials == "ADMIN").first()
        shared = create_site_token(admin, "default:admin")                                                           # a session issued BEFORE the identity was required
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + shared, "Cf-Access-Jwt-Assertion": world.cf("alice@mclabor.example")}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + shared}).status_code == 401


def _rows(client, h, url):
    r = client.get(url, headers=h)
    return r


def test_the_eight_windows_show_each_person_only_the_companies_they_may_see(client, engine, world):
    week, ids, cleanup = _company_week(engine)
    qs, qs_cleanup = _quick_search_employees(engine)
    try:
        urls = _scoped_urls(engine, client, {"Authorization": "x"}) if False else None
        from test_class_b_forms import _start_week
        wk = _start_week(engine)
        yr = date.fromisoformat(wk).year
        urls = {"Check Weekly Rates": f"/api/tracking/check-weekly-rates?week={wk}", "Employee Hours By Week": f"/api/tracking/employee-hours?kind=week&year={yr}",
                "Full-Time Employees by Month": f"/api/tracking/full-time-employees-by-month?year={yr}", "Employees On Site": f"/api/tracking/onsite-search?start={wk}&end={wk}",
                "Job Employees": "/api/tracking/project-search/jobs?mode=Job%20Employees", "Multiple Jobs": f"/api/tracking/multiple-jobs?week={week}"}
        seen = {}
        for who, cos in (("alice", {1}), ("bob", {2, 3})):
            h, _ = world.session(f"{who}@mclabor.example")
            for form, url in urls.items():
                r = client.get(url, headers=h)
                assert r.status_code == 200, (who, form, r.status_code)
                rows = r.json()["rows"]
                companies = {x["PayrollCoOnSiteID"] for x in rows if x.get("PayrollCoOnSiteID") is not None}
                assert companies <= cos, (who, form, companies)
                assert {p["id"] for p in r.json().get("payroll_cos", [])} <= cos, (who, form)
                seen[(who, form)] = {str(x["key"]) for x in rows}
            q = client.get("/api/tracking/empl-quick-search", headers=h)
            assert q.status_code == 200
            got = {x["EmployeeID"] for x in q.json()}
            if who == "alice":
                assert qs["E1"] in got and qs["E3"] in got and qs["E2"] not in got          # E2 belongs to company 2 only
                assert {x["PayrollCoOnSiteID"] for x in client.get(f"/api/tracking/empl-quick-search/pcos/{qs['E3']}", headers=h).json()} == {1}
            else:
                assert qs["E2"] in got and qs["E1"] not in got
            assert client.get(f"/api/tracking/wcc-payroll-report/init", headers=h).status_code == 200
            assert {c["id"] for c in client.get("/api/tracking/wcc-payroll-report/init", headers=h).json()["payroll_cos"]} <= cos
            forbidden = sorted({1, 2, 3} - cos)[0]
            assert client.post("/api/tracking/wcc-payroll-report/refresh", headers=h, json={"start": wk, "end": wk, "state_ids": [1], "payroll_co_ids": [forbidden]}).status_code == 403
            # an unscoped window keeps working for everybody
            assert client.get(f"/api/tracking/invoices-by-week?start={wk}", headers=h).status_code == 200
            assert client.get("/api/tracking/edit-screen", headers=h).status_code == 200
        for form in urls:                                                                       # the two people never see the same record
            assert not (seen[("alice", form)] & seen[("bob", form)]) or form in ("Job Employees",), form
        # carol has no permission rows in either model: every window is empty, nothing leaks
        h, _ = world.session("carol@mclabor.example")
        for form, url in urls.items():
            r = client.get(url, headers=h)
            assert r.status_code == 200 and r.json()["rows"] == [] and r.json().get("payroll_cos", []) == [], form
        assert client.get("/api/tracking/empl-quick-search", headers=h).json() == []
        assert client.get("/api/tracking/wcc-payroll-report/init", headers=h).json()["payroll_cos"] == []
        # fay: the DATA model (tblPayrollCoOnSitePermissions) grants all three companies, the older PICK-LIST model none. Access joins only the data model for Check Weekly Rates ...
        h, _ = world.session("fay@mclabor.example")
        assert client.get(urls["Check Weekly Rates"], headers=h).json()["rows"]
        # ... but Employee Quick Search and the WCC report use both: the intersection is empty
        assert client.get("/api/tracking/empl-quick-search", headers=h).json() == []
        assert client.get("/api/tracking/wcc-payroll-report/init", headers=h).json()["payroll_cos"] == []
    finally:
        qs_cleanup()
        cleanup()


def test_exports_and_direct_requests_cannot_get_around_the_permissions(client, engine, world):
    week, ids, cleanup = _company_week(engine)
    try:
        h, _ = world.session("alice@mclabor.example")
        mine, theirs = [str(i) for i in ids["A"]], [str(i) for i in ids["B"]]

        def exp(keys):
            return client.post("/api/tracking/assigned-search/export", headers=h, json={"view": "V", "preamble": [["Multiple Jobs per Employee"], []], "headers": ["K"], "rows": [[k] for k in keys],
                                                                                          "scope": {"form": "Multiple Jobs", "args": {"week": str(week)}, "keys": list(keys)}})
        assert exp(mine).status_code == 200
        assert exp(mine + theirs).status_code == 403 and theirs[0] not in exp(mine + theirs).text
        assert client.post("/api/tracking/assigned-search/export", headers=h, json={"view": "V", "preamble": [["Multiple Jobs per Employee"], []], "headers": ["K"], "rows": [["x"]]}).status_code == 403
        assert client.post("/api/tracking/multiple-jobs/delete-assignments", headers=h, json={"tracking_ids": mine + theirs}).status_code == 403
        r = client.post("/api/tracking/multiple-jobs/delete-assignments", headers=h, json={"tracking_ids": theirs})
        assert r.status_code == 403
        with Session(engine) as s:
            assert s.execute(text("SELECT COUNT(*) FROM tblTracking WHERE TrackingID IN (%s)" % ",".join(mine + theirs))).scalar() == 4        # nothing was deleted
    finally:
        cleanup()


def test_revoking_a_person_or_a_permission_takes_effect_on_the_next_request(client, engine, world):
    h, _ = world.session("alice@mclabor.example")
    url = "/api/tracking/employee-hours?kind=week&year=2026"
    assert client.get(url, headers=h).status_code == 200
    with Session(engine) as s:                                                                                         # an administrator removes her company permission (data model)
        s.execute(text("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = :i"), {"i": world.ids["alice"]})
        s.commit()
    r = client.get(url, headers=h)
    assert r.status_code == 200 and r.json()["rows"] == []                                                              # immediately: no company, no rows
    with Session(engine) as s:                                                                                         # ... and deactivates her record
        s.execute(text("UPDATE tblOfficeStaff SET OfficeStaffActive = 0 WHERE OfficeStaffID = :i"), {"i": world.ids["alice"]})
        s.commit()
    assert client.get(url, headers=h).status_code == 401                                                                # the session no longer works
    assert world.unlock(email="alice@mclabor.example").status_code == 403                                               # nor can she unlock again
    assert client.get(url, headers={"Authorization": h["Authorization"]}).status_code == 401                            # (and removing her from the gateway means no token at all)


def test_the_shared_passcode_mode_without_the_requirement_is_unchanged(client, world, monkeypatch):
    """Switching the two new settings off restores today's behaviour exactly: the shared record, no individual identity - so the activation is reversible."""
    monkeypatch.setattr(settings, "require_gateway_identity", False)
    monkeypatch.setattr(settings, "require_individual_identity", False)
    r = world.unlock(email=None)
    assert r.status_code == 200 and r.json()["user"]["Initials"] == "ADMIN"


def test_main_screen_customer_scope_follows_each_individual_identity(client, engine, world):
    """The Assigned Cust list of the main This Week screen is built from WHO is signed in (Access: GetPullDownSalesmanSeeCustomersID / FillOfficeStaffSalesman / qryContractWithPermissions):
    See Customers 1 = own customers (salesman or contract salesman, or customers without either), 2 = all with the others read-only, 3 = all; no salesman row = Access's refusal.
    With the (prepared) identity gate a customer outside the person's list cannot be opened by id."""
    made, before = [], {}
    with Session(engine) as s:
        cw = {int(f.ControlName): f.FeatureID for f in s.query(m.Feature).filter(m.Feature.ObjectName == "Contract With")}
        for name in ("alice", "bob"):                                                       # qryContractWithPermissions: FeaturePermission(me, "Contract With", <payroll company>)
            for fid in cw.values():
                s.add(m.OfficeStaffPermission(OfficeStaffID=world.ids[name], FeatureID=fid))
        for name, see in (("alice", 1), ("bob", 3)):
            sm = m.PullDownSalesman(PullDownSalesmanFName=name, PullDownSalesmanLName="E2E", OfficeStaffID=world.ids[name], PullDownSalesmanSeeCustomersID=see, PullDownSalesmanActive=True)
            s.add(sm)
            s.flush()
            made.append((name, sm.PullDownSalesmanID))
        s.commit()
    sm_id = dict(made)
    try:
        ha, _ = world.session("alice@mclabor.example")
        hb, _ = world.session("bob@mclabor.example")
        hc, _ = world.session("carol@mclabor.example")
        assigned_now = {x["CustomerID"] for x in client.get("/api/tracking/edit-screen", headers=ha).json()["assigned_customers"]}        # this week's assignments are opened through a second list that Access filters by payroll company only
        with Session(engine) as s:
            # customers that belong to nobody / to alice / to somebody else
            base = [dict(r._mapping) for r in s.execute(text("SELECT CustomerID, SalesmanID, ContractSalesmanID FROM tblCustomer WHERE CustomerProfileTypeID = 1 AND CustomerShowInTracking = 1")).all()]
            assert len(base) >= 3
            base = [b for b in base if b["CustomerID"] not in assigned_now][:2] + [b for b in base if b["CustomerID"] in assigned_now][:1]      # the two that matter have no assignment this week
            assert len(base) == 3 and base[0]["CustomerID"] not in assigned_now and base[1]["CustomerID"] not in assigned_now
            s.execute(text("UPDATE tblCustomer SET SalesmanID = :a, ContractSalesmanID = NULL WHERE CustomerID = :c"), {"a": sm_id["alice"], "c": base[0]["CustomerID"]})
            s.execute(text("UPDATE tblCustomer SET SalesmanID = :a, ContractSalesmanID = NULL WHERE CustomerID = :c"), {"a": sm_id["bob"], "c": base[1]["CustomerID"]})
            s.commit()
            before = {b["CustomerID"]: (b["SalesmanID"], b["ContractSalesmanID"]) for b in base}
        a = client.get("/api/tracking/edit-screen", headers=ha).json()
        b = client.get("/api/tracking/edit-screen", headers=hb).json()
        c = client.get("/api/tracking/edit-screen", headers=hc).json()
        a_ids, b_ids = {x["CustomerID"] for x in a["customers"]}, {x["CustomerID"] for x in b["customers"]}
        with Session(engine) as s:
            allc = {r[0] for r in s.execute(text("SELECT CustomerID FROM tblCustomer WHERE CustomerProfileTypeID = 1 AND CustomerShowInTracking = 1")).all()}
            own_or_free = {r[0] for r in s.execute(text("SELECT CustomerID FROM tblCustomer WHERE CustomerProfileTypeID = 1 AND CustomerShowInTracking = 1 "
                                                         "AND (SalesmanID = :a OR ContractSalesmanID = :a OR (SalesmanID IS NULL AND ContractSalesmanID IS NULL))"), {"a": sm_id["alice"]}).all()}
        assert base[0]["CustomerID"] in a_ids and base[1]["CustomerID"] not in a_ids          # alice (See Customers 1): her own customer yes, bob's customer no
        assert a_ids == own_or_free and own_or_free < allc
        assert b_ids >= {base[0]["CustomerID"], base[1]["CustomerID"]} and b_ids == allc       # bob (See Customers 3): everybody's
        assert c["customers"] == [] and c["customer_refusal"]["title"] == "Assign Cust"       # carol has no salesman row: Access's refusal
        # the prepared identity gate: alice cannot open bob's customer by id, she can open her own
        assert client.get(f"/api/tracking/edit-screen?customer_id={base[1]['CustomerID']}", headers=ha).status_code == 403
        assert client.get(f"/api/tracking/edit-screen?customer_id={base[0]['CustomerID']}", headers=ha).status_code == 200
        assert client.get(f"/api/tracking/edit-screen?customer_id={base[1]['CustomerID']}", headers=hb).status_code == 200
    finally:
        with Session(engine) as s:
            for cid, (sid, csid) in before.items():
                s.execute(text("UPDATE tblCustomer SET SalesmanID = :s, ContractSalesmanID = :c WHERE CustomerID = :i"), {"s": sid, "c": csid, "i": cid})
            s.execute(text("DELETE FROM tblPullDownSalesman WHERE PullDownSalesmanID IN (%s)" % ",".join(str(v) for v in sm_id.values())))
            s.commit()


def test_the_origin_cannot_be_used_to_bypass_the_gateway_identity(client, world):
    """Somebody who reaches the Railway origin directly (not through Cloudflare) can only present what an attacker can make: no header, plain identity headers, forged / unsigned tokens, the old
    sign-in routes. None of it gives a session, and a stolen session token is useless without the gateway token of the same person."""
    import jwt as pyjwt

    h = {"X-Forwarded-For": "198.51.100.77", "User-Agent": "pytest"}

    def attempt(headers=None, cookies=None, password=PW):
        return client.post("/api/auth/unlock", json={"password": password}, headers={**h, **(headers or {})}, cookies=cookies or {})
    now = world.now
    claims = {"email": "alice@mclabor.example", "aud": AUD, "iss": f"https://{TEAM}", "iat": now, "exp": now + 600}
    assert attempt().status_code == 403                                                                        # origin hit directly with the right password: no identity, no session
    for plain in ({"Cf-Access-Authenticated-User-Email": "alice@mclabor.example"}, {"X-Auth-Request-Email": "alice@mclabor.example"}, {"X-Gateway-Secret": "x" * 40, "X-Gateway-Email": "alice@mclabor.example"},
                  {"X-MS-CLIENT-PRINCIPAL-IDP": "aad", "X-MS-CLIENT-PRINCIPAL-NAME": "alice@mclabor.example"}, {"Cf-Connecting-Ip": "1.1.1.1", "Cf-Access-Authenticated-User-Email": "alice@mclabor.example"}):
        assert attempt(headers=plain).status_code == 403, plain                                                # a plain header is never an identity
    unsigned = pyjwt.encode(claims, key=None, algorithm="none")
    hs256 = pyjwt.encode(claims, "guess-the-secret-of-the-demo", algorithm="HS256", headers={"kid": "test-key"})
    for forged in (unsigned, hs256, world.cf("alice@mclabor.example", key=world.other_pem), world.cf("alice@mclabor.example", aud="someone-elses-app")):
        assert attempt(headers={"Cf-Access-Jwt-Assertion": forged}).status_code == 401                         # unsigned / wrong algorithm / wrong key / wrong audience
        assert attempt(cookies={"CF_Authorization": forged}).status_code == 401                                 # ... also through the cookie the hosted front end forwards
    assert attempt(cookies={"CF_Authorization": world.cf("alice@mclabor.example")}).status_code == 200         # a genuine token in the cookie is accepted (how the hosted front end forwards it)
    assert client.post("/api/auth/login", json={"username": "ADMIN", "password": "anything"}, headers=h).status_code == 403          # no user-name sign-in in this mode
    # a stolen session token: useless without the gateway token of the person it was issued to
    alice, _ = world.session("alice@mclabor.example")
    for headers in ({"Authorization": alice["Authorization"]}, {"Authorization": alice["Authorization"], "Cf-Access-Jwt-Assertion": unsigned},
                    {"Authorization": alice["Authorization"], "Cf-Access-Authenticated-User-Email": "alice@mclabor.example"}):
        assert client.get("/api/tracking/check-weekly-rates", headers={**h, **headers}).status_code == 401, headers
