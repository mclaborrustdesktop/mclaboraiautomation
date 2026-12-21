"""Round 56: can the Railway origin be used to get around individual authentication?  Everything here goes through the website's own /api proxy (the only public address
Railway gives the site) exactly like a visitor who reaches the Railway address directly, without Cloudflare Access in front.

    python r56_origin_probe.py <key dir given to start_staging_real_cf.py> <out.json> <RMV-initials:email,PILOT:email> [individual|rollback]

individual: the staging stack with REQUIRE_GATEWAY_IDENTITY / REQUIRE_INDIVIDUAL_IDENTITY on (what production becomes).
rollback  : the same stack after the flags were switched off (or the previous release started): records what the shared password alone can reach.
Statuses only; e-mail addresses are never printed."""
import secrets
import json
import sys
import time
from pathlib import Path

import httpx
import jwt as pyjwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEYDIR, OUT = Path(sys.argv[1]), sys.argv[2]
PEOPLE = dict(x.split(":", 1) for x in sys.argv[3].split(",") if x)
MODE = sys.argv[4] if len(sys.argv) > 4 else "individual"
SITE, BACKEND = "http://localhost:3000", "http://127.0.0.1:8000"
PASSWORD, TEAM, AUD = (KEYDIR / "settings.txt").read_text(encoding="utf-8").split()
WRONG_PASSWORD = "wrong-" + secrets.token_hex(8)   # Round 66: a random value that is not the password (negative test), not a hardcoded string
PEM = (KEYDIR / "private.pem").read_bytes()
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
RES, LOG = [], {}
_n = [0]


def check(name, ok, detail=""):
    RES.append(bool(ok))
    LOG[name] = {"ok": bool(ok), "detail": detail}
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")


def tok(email, key=PEM, aud=AUD, iss=None, exp=3000, alg="RS256"):
    now = int(time.time())
    return pyjwt.encode({"email": email, "aud": aud, "iss": iss or f"https://{TEAM}", "iat": now - 5, "exp": now + exp}, key, algorithm=alg, headers={"kid": "k"})


def call(method, path, base=SITE, headers=None, **kw):
    _n[0] += 1
    h = {"X-Forwarded-For": f"198.51.100.{_n[0] % 250 + 1}", **(headers or {})}
    return httpx.request(method, base + path, headers=h, timeout=60, **kw)


def unlock(headers=None, password=PASSWORD, base=SITE):
    return call("POST", "/api/auth/unlock", base=base, headers=headers, json={"password": password})


ini = list(PEOPLE)
first, second = ini[0], ini[1]
E1, E2 = PEOPLE[first], PEOPLE[second]
ROUTES = ["/api/tracking/empl-quick-search", "/api/tracking/sick-hours?year=2026", "/api/tracking/assigned-search/mode?mode=Email%20Addresses&week=2026-12-04"]

if MODE == "individual":
    print("Origin cannot be used to get around the individual login")
    r = unlock()
    check("password alone (no company sign-in) is refused at the Railway origin", r.status_code in (401, 403) and "access_token" not in r.text, r.status_code)
    for label, hdrs in {"plain e-mail header (cf-access-authenticated-user-email) is not an identity": {"Cf-Access-Authenticated-User-Email": E1},
                        "x-forwarded-email header is not an identity": {"X-Forwarded-Email": E1, "X-Auth-Request-Email": E1},
                        "a token signed with someone else's key is refused": {"Cf-Access-Jwt-Assertion": tok(E1, key=OTHER)},
                        "a token for a different Access application (audience) is refused": {"Cf-Access-Jwt-Assertion": tok(E1, aud="another-app")},
                        "a token from a different Cloudflare team (issuer) is refused": {"Cf-Access-Jwt-Assertion": tok(E1, iss="https://evil.cloudflareaccess.com")},
                        "an expired token is refused": {"Cf-Access-Jwt-Assertion": tok(E1, exp=-3600)},
                        "an unsigned (alg none) token is refused": {"Cf-Access-Jwt-Assertion": pyjwt.encode({"email": E1, "aud": AUD, "iss": f"https://{TEAM}", "exp": int(time.time()) + 900}, None, algorithm="none")},
                        "a valid token for an e-mail that is not a staff record is refused": {"Cf-Access-Jwt-Assertion": tok("stranger@nowhere.example")}}.items():
        r = unlock(hdrs)
        check(label, r.status_code in (401, 403) and "access_token" not in r.text, r.status_code)
    r = unlock({"Cf-Access-Jwt-Assertion": tok(E1)}, password=WRONG_PASSWORD)
    check("second factor: right person, wrong shared password is refused", r.status_code == 401, r.status_code)
    r = unlock({"Cf-Access-Jwt-Assertion": tok(E1)})
    check(f"second factor: {first} with the right shared password signs in", r.status_code == 200 and "access_token" in r.text, r.status_code)
    t1 = r.json().get("access_token", "")
    r = unlock({"Cf-Access-Jwt-Assertion": tok(E2)})
    t2 = r.json().get("access_token", "") if r.status_code == 200 else ""
    check(f"second person ({second}) with the right shared password signs in", bool(t2), r.status_code)
    me = call("GET", "/api/auth/me", headers={"Authorization": f"Bearer {t1}", "Cf-Access-Jwt-Assertion": tok(E1)})
    check(f"{first}'s session acts as {first}", me.status_code == 200 and me.json().get("Initials") == first, me.status_code)
    me2 = call("GET", "/api/auth/me", headers={"Authorization": f"Bearer {t2}", "Cf-Access-Jwt-Assertion": tok(E2)})
    check(f"{second}'s session acts as {second}", me2.status_code == 200 and me2.json().get("Initials") == second, me2.status_code)
    for route in ROUTES:
        a = call("GET", route, headers={"Authorization": f"Bearer {t1}", "Cf-Access-Jwt-Assertion": tok(E1)}).status_code
        b = call("GET", route, headers={"Authorization": f"Bearer {t2}", "Cf-Access-Jwt-Assertion": tok(E2)}).status_code
        check(f"protected window works for both authorized users: {route.split('?')[0]}", a == 200 and b == 200, f"{first} {a}, {second} {b}")
    print("Stolen or replayed session tokens")
    for route in ["/api/auth/me"] + ROUTES:
        r = call("GET", route, headers={"Authorization": f"Bearer {t1}"})
        check(f"a session token replayed at the origin WITHOUT the company sign-in is refused: {route.split('?')[0]}", r.status_code in (401, 403), r.status_code)
    r = call("GET", ROUTES[0], headers={"Authorization": f"Bearer {t1}", "Cf-Access-Authenticated-User-Email": E1})
    check("a session token plus a plain e-mail header (no signed token) is refused", r.status_code in (401, 403), r.status_code)
    r = call("GET", ROUTES[0], headers={"Authorization": f"Bearer {t1}", "Cf-Access-Jwt-Assertion": tok(E2)})
    check(f"{first}'s session token with {second}'s signed identity is refused (no borrowing)", r.status_code in (401, 403), r.status_code)
    r = call("GET", ROUTES[0], headers={"Cf-Access-Jwt-Assertion": tok(E1)})
    check("a signed company identity alone (no password session) is refused", r.status_code in (401, 403), r.status_code)
    r = call("GET", "/api/tracking/duplicate-mobile-phone/1", headers={"Cf-Access-Jwt-Assertion": tok(E1)})
    check("protected window without the password session is refused", r.status_code in (401, 403), r.status_code)
else:
    print("Rollback: flags off / previous release (shared password only, no company sign-in)")
    r = unlock()
    got = r.status_code == 200 and "access_token" in r.text
    check("shared password alone signs in again (today's behaviour)", got, r.status_code)
    t = r.json().get("access_token", "") if got else ""
    H = {"Authorization": f"Bearer {t}"} if t else {}
    rows = {}
    for route in ROUTES + ["/api/tracking/employee-work-history/1?adjustments=2", "/api/tracking/duplicate-mobile-phone/1", "/api/tracking/wcc-payroll-report/init", "/api/tracking/vacation-hours?year=2026",
                           "/api/tracking/employees-on-site", "/api/tracking/employee-data-entry/1"]:
        rows[route.split("?")[0]] = call("GET", route, headers=H).status_code
    LOG["statuses"] = rows
    print("  statuses:", rows)
    for route in ("/api/tracking/wcc-payroll-report/init", "/api/tracking/vacation-hours"):
        body = call("GET", route + ("?year=2026" if "vacation" in route else ""), headers=H)
        empty = body.status_code == 200 and not (body.json().get("rows") or body.json().get("data")) and bool(body.json().get("blocked"))
        check(f"{route} stays closed on the real data (refused, or no rows with the not-approved notice)", rows.get(route, 0) in (403, 404, 409, 501) or empty, f"{rows.get(route)} {'empty+notice' if empty else ''}")
    sample = []
    for wk in call("GET", "/api/tracking/weeks", headers=H).json().get("weeks", [])[:6]:
        sample += call("GET", f"/api/tracking/edit-screen?week={wk}", headers=H).json().get("rows", [])[:4]
    tally = {}
    for r_ in sample:
        for label, route in {"menu documents (customer)": f"/api/menu/documents/customer/{r_['customer_id']}", "menu documents (tracking)": f"/api/menu/documents/tracking/{r_['tracking_id']}",
                             "timesheet file": f"/api/tracking/timesheet-file/{r_['tracking_id']}/HLinkTimesheet", "customer contract": f"/api/tracking/customer-document/contract?customer_id={r_['customer_id']}",
                             "job info": f"/api/tracking/job-info/{r_['project_id']}", "face sheet": f"/api/tracking/employee-face-sheet/{r_['employee_id']}?check=true",
                             "customer record": f"/api/customers/{r_['customer_id']}"}.items():
            code = call("GET", route, headers=H).status_code
            tally.setdefault(label, {})[code] = tally.setdefault(label, {}).get(code, 0) + 1
    LOG["exposure_sample_rows"] = len(sample)
    LOG["exposure"] = {k: dict(sorted(v.items())) for k, v in tally.items()}
    print("  data-route statuses over", len(sample), "tracking rows (shared password only):", LOG["exposure"])
    w = call("POST", "/api/tracking/save", headers=H, json={})
    check("writes stay refused (search-only)", w.status_code in (403, 404, 405, 409, 422, 423), w.status_code)
Path(OUT).write_text(json.dumps(LOG, indent=1, default=str), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
sys.exit(0 if all(RES) else 1)
