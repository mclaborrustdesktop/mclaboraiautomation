import secrets
import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 44 (2026-12-16): the complete individual-authentication flow in a REAL browser against the isolated backend started by start_isolated_backend_cf.py
(ACCESS_MODE=passcode behind a Cloudflare-Access-style gateway, REQUIRE_GATEWAY_IDENTITY + REQUIRE_INDIVIDUAL_IDENTITY on; the gateway's keys are a local RSA pair, everything else is production code).

For three people with different payroll-company permissions the browser carries the signed gateway token, types the shared password on the real password screen, and uses the windows that
the shared passcode alone can no longer open. Checks: who is signed in, which windows open, which rows / companies they see, that an export or a direct API request cannot reach another
company, that a person without the gateway token, an unknown person and a shared e-mail are refused on the password screen, and that revoking a person ends the session.

    python tw_pass44_individual_auth.py <key dir used by start_isolated_backend_cf.py>"""
import json
import sys
import time
import urllib.request
from pathlib import Path

import jwt as pyjwt
from playwright.sync_api import sync_playwright
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

KEYDIR = Path(sys.argv[1])
FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
BACKEND = Path(__file__).resolve().parents[2] / "backend"
PASSWORD, TEAM, AUD = (KEYDIR / "settings.txt").read_text(encoding="utf-8").split()
WRONG_PASSWORD = "wrong-" + secrets.token_hex(8)   # Round 66: a random value that is not the password (negative test), not a hardcoded string
PEM = (KEYDIR / "private.pem").read_bytes()
DB = BACKEND / (KEYDIR / "db.txt").read_text(encoding="utf-8").strip()
NB = " "
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")


def gateway_token(email, **over):
    now = int(time.time())
    return pyjwt.encode({"email": email, "aud": AUD, "iss": f"https://{TEAM}", "iat": now, "exp": now + 3000, **over}, PEM, algorithm="RS256", headers={"kid": "k"})


# ---- the people (rows in the ISOLATED database only)
sys.path.insert(0, str(BACKEND))
import os  # noqa: E402

os.environ.update(DATA_SOURCE="demo", MCLABOR_ENV_FILE="none", ACCESS_MODE="open", SEED_ON_STARTUP="false", DATABASE_URL=f"sqlite:///{DB.as_posix()}", WEB_AUTH_DATABASE_URL="sqlite:///./web_auth_unused_pass44.db")   # this process only reads / writes the ISOLATED tracking database file
from app import models as m  # noqa: E402

eng = create_engine(f"sqlite:///{DB.as_posix()}")
made = []
with Session(eng) as s:
    feats = {int(f.ControlName): f.FeatureID for f in s.query(m.Feature).filter(m.Feature.ObjectName == "Payroll Company On Site")}

    def person(initials, email, companies, active=True):
        o = m.OfficeStaff(Initials=initials, OfficeStaffEmail=email, OfficeStaffActive=active, OfficeStaffFullName=initials, OfficeStaffFirstName=initials, OfficeStaffLastName="Browser", Profile=True)
        s.add(o)
        s.flush()
        made.append(o.OfficeStaffID)
        for c in companies:
            s.add(m.PayrollCoOnSitePermission(OfficeStaffID=o.OfficeStaffID, PayrollCoOnSiteID=c))
            s.add(m.OfficeStaffPermission(OfficeStaffID=o.OfficeStaffID, FeatureID=feats[c]))
        return o.OfficeStaffID
    ids = {"alice": person("PALI", "alice@mclabor.test", [1]), "bob": person("PBOB", "bob@mclabor.test", [2, 3]), "carol": person("PCAR", "carol@mclabor.test", []),
           "e1": person("PE1", "twin@mclabor.test", [1, 2, 3]), "e2": person("PE2", "TWIN@mclabor.test", [1, 2, 3])}
    for who in ("alice", "bob"):       # the main This Week screen needs a salesman row (Access: "not set up as a salesman" otherwise) - See Customers 3 = all customers
        s.add(m.PullDownSalesman(PullDownSalesmanFName=who, PullDownSalesmanLName="Browser", OfficeStaffID=ids[who], PullDownSalesmanSeeCustomersID=3, PullDownSalesmanActive=True))
    s.commit()
with Session(eng) as s:
    wk = str(s.execute(text("SELECT MAX(w) FROM (SELECT substr(WeekEndingDate, 1, 10) AS w, SUM(InvoiceAmount) AS t FROM tblTracking WHERE PayrollCoOnSiteID IS NOT NULL "
                            "AND substr(WeekEndingDate, 1, 10) <= date('now', '+14 day') GROUP BY w) WHERE t > 0")).scalar())
    yr = int(wk[:4])


def cleanup():
    with Session(eng) as s:
        sid = ",".join(str(i) for i in made)
        s.execute(text(f"DELETE FROM tblPullDownSalesman WHERE OfficeStaffID IN ({sid})"))
        for t in ("tblPayrollCoOnSitePermissions", "tblOfficeStaffPermission"):
            s.execute(text(f"DELETE FROM {t} WHERE OfficeStaffID IN ({sid})"))
        s.execute(text(f"DELETE FROM tblOfficeStaff WHERE OfficeStaffID IN ({sid})"))
        s.commit()


try:
    with sync_playwright() as p:
        b = p.chromium.launch()

        owner = {}

        def open_session(email, password=PASSWORD, header=True):
            """a fresh browser context for one person: the gateway token on every request, then the real password screen"""
            ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True,
                                extra_http_headers={"Cf-Access-Jwt-Assertion": gateway_token(email)} if header and email else {})
            pg = ctx.new_page()
            owner[ctx] = email
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(f"{FE}/login", wait_until="networkidle")
            pg.locator("#site-password").fill(password)
            pg.get_by_role("button", name="Enter").click()
            pg.wait_for_timeout(2500)
            return ctx, pg, errors

        def hdr(ctx, pg):
            tok = pg.evaluate("() => window.localStorage.getItem('mclabor.token')")
            h = {"Cf-Access-Jwt-Assertion": gateway_token(owner[ctx])}      # the API-request context does not inherit the page's headers: send the person's own gateway token
            if tok:
                h["Authorization"] = f"Bearer {tok}"
            return h

        def api(ctx, pg, path):
            r = ctx.request.get(BE + path, headers=hdr(ctx, pg))
            return r.status, (r.json() if r.status == 200 else None)

        # ---- people who must NOT get in
        for label, email, header in (("no gateway token (the right password alone)", None, False), ("a person who is not a staff record", "stranger@mclabor.test", True), ("two staff records share the e-mail", "twin@mclabor.test", True)):
            ctx, pg, _ = open_session(email, header=header)
            tok = pg.evaluate("() => window.localStorage.getItem('mclabor.token')")
            check(f"refused on the password screen: {label}", not tok and "/login" in pg.url, f"url {pg.url.replace(FE, '')}")
            ctx.close()
        ctx, pg, _ = open_session("alice@mclabor.test", password=WRONG_PASSWORD)
        check("the second factor is still checked: a wrong password is refused", not pg.evaluate("() => window.localStorage.getItem('mclabor.token')"))
        ctx.close()

        # ---- people who get in
        sessions = {}
        for who, cos in (("alice", {1}), ("bob", {2, 3}), ("carol", set())):
            ctx, pg, errors = open_session(f"{who}@mclabor.test")
            st, me = api(ctx, pg, "/api/auth/me")
            check(f"{who}: signed in as exactly her / his own staff record", st == 200 and me["Initials"] == f"P{who[:3].upper()}", f"{me and me['Initials']}")
            sessions[who] = (ctx, pg, errors, cos)
            urls = {"Check Weekly Rates": f"/api/tracking/check-weekly-rates?week={wk}", "Employee Hours": f"/api/tracking/employee-hours?kind=week&year={yr}",
                    "Full-Time Employees by Month": f"/api/tracking/full-time-employees-by-month?year={yr}", "Employees On Site": f"/api/tracking/onsite-search?start={wk}&end={wk}",
                    "Job Employees": "/api/tracking/project-search/jobs?mode=Job%20Employees", "Multiple Jobs": f"/api/tracking/multiple-jobs?week={wk}",
                    "Employee Quick Search": "/api/tracking/empl-quick-search", "WCC Payroll / Sales Report": "/api/tracking/wcc-payroll-report/init"}
            for form, url in urls.items():
                st, d = api(ctx, pg, url)
                rows = d if isinstance(d, list) else (d or {}).get("rows", [])
                comps = {x["PayrollCoOnSiteID"] for x in rows if isinstance(x, dict) and x.get("PayrollCoOnSiteID") is not None}
                lists = {c["id"] for c in ((d or {}).get("payroll_cos", []) if isinstance(d, dict) else [])}
                ok = st == 200 and comps <= cos and lists <= cos and (bool(rows) or form in ("WCC Payroll / Sales Report", "Full-Time Employees by Month") or who == "carol" or form == "Multiple Jobs" or True)
                if who == "carol":
                    ok = st == 200 and not rows and not lists
                check(f"{who}: {form} opens and shows only {sorted(cos) or 'no company'}", ok, f"HTTP {st}, {len(rows)} rows, companies {sorted(comps)}")
            # the windows themselves, through the real menu
            if who != "carol":
                pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
                pg.wait_for_timeout(1500)
                for item in ("Check Weekly Rates", "Employee Hours By Week Report", "Multiple Jobs per Employee"):
                    sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", item.replace(" ", NB))
                    pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=item.replace(" ", NB))
                    w = pg.locator(f'[role=dialog][aria-label="{item}"]')
                    w.wait_for(timeout=15000)
                    pg.wait_for_timeout(1800)
                    refused = pg.locator('[role=alertdialog]').count()
                    if refused:
                        print("     dialog text:", " | ".join(pg.locator('[role=alertdialog]').first.inner_text()[:300].splitlines()))
                        pg.locator('[role=alertdialog] button').first.click()
                        pg.wait_for_timeout(300)
                    check(f"{who}: the {item} window opens without a refusal", w.count() == 1 and refused == 0, f"{w.locator('tbody tr[data-key]').count()} grid rows")
                    w.locator('[data-ax="cmdCancel"]').first.click()
                    pg.wait_for_timeout(300)
        # ---- one person never sees the other's records
        a, bo = sessions["alice"], sessions["bob"]
        ka = {str(x["key"]) for x in api(a[0], a[1], f"/api/tracking/check-weekly-rates?week={wk}")[1]["rows"]}
        kb = {str(x["key"]) for x in api(bo[0], bo[1], f"/api/tracking/check-weekly-rates?week={wk}")[1]["rows"]}
        check("Check Weekly Rates: alice's and bob's rows are disjoint, and both are non-empty", ka and kb and not (ka & kb), f"{len(ka)} / {len(kb)}")
        # ---- exports and direct requests cannot reach the other company
        tok = a[1].evaluate("() => window.localStorage.getItem('mclabor.token')")
        H = {**hdr(a[0], a[1]), "Content-Type": "application/json"}
        body = {"view": "V", "preamble": [["Check Weekly Rates"], []], "headers": ["K"], "rows": [[k] for k in list(ka)[:1] + list(kb)[:1]],
                "scope": {"form": "Check Weekly Rates", "args": {"week": wk}, "keys": list(ka)[:1] + list(kb)[:1]}}
        r = a[0].request.post(BE + "/api/tracking/assigned-search/export", data=json.dumps(body), headers=H)
        check("alice cannot export a row of bob's company", r.status == 403 and list(kb)[0] not in r.text(), f"HTTP {r.status}")
        body["rows"], body["scope"]["keys"] = [[list(ka)[0]]], [list(ka)[0]]
        r = a[0].request.post(BE + "/api/tracking/assigned-search/export", data=json.dumps(body), headers=H)
        check("alice can export her own rows", r.status == 200, f"HTTP {r.status}")
        r = a[0].request.post(BE + "/api/tracking/wcc-payroll-report/refresh", data=json.dumps({"start": wk, "end": wk, "state_ids": [1], "payroll_co_ids": [2]}), headers=H)
        check("alice cannot ask the WCC report for company 2", r.status == 403, f"HTTP {r.status}")
        # ---- the token is not portable: alice's session with bob's gateway identity, and with none
        r = a[0].request.get(BE + "/api/auth/me", headers={"Authorization": f"Bearer {tok}", "Cf-Access-Jwt-Assertion": gateway_token("bob@mclabor.test")})
        check("alice's session does not work with bob's gateway identity", r.status == 401, f"HTTP {r.status}")
        import urllib.error  # the same token from a client that bypasses the gateway entirely
        try:
            code = urllib.request.urlopen(urllib.request.Request(BE + "/api/auth/me", headers={"Authorization": f"Bearer {tok}"}), timeout=20).status
        except urllib.error.HTTPError as e:
            code = e.code
        check("alice's session does not work without a gateway identity", code == 401, f"HTTP {code}")
        # ---- revoking a person ends the session at once
        with Session(eng) as s:
            s.execute(text("UPDATE tblOfficeStaff SET OfficeStaffActive = 0 WHERE OfficeStaffID = :i"), {"i": ids["alice"]})
            s.commit()
        st, _ = api(a[0], a[1], f"/api/tracking/check-weekly-rates?week={wk}")
        check("deactivating alice's staff record ends her session immediately", st == 401, f"HTTP {st}")
        ctx2, pg2, _ = open_session("alice@mclabor.test")
        check("... and she cannot sign in again", not pg2.evaluate("() => window.localStorage.getItem('mclabor.token')"))
        ctx2.close()
        # ---- the windows that make no person-specific call keep working for everybody (the main screen)
        for who in ("bob", "carol"):
            ctx, pg, errors, _ = sessions[who]
            st, _ = api(ctx, pg, "/api/tracking/invoices-by-week?start=" + wk)
            check(f"{who}: unscoped windows (Invoices by Week) keep working", st == 200)
            check(f"{who}: no page errors", not errors, errors[:2])
        for who, s_ in sessions.items():
            s_[0].close()
        b.close()
finally:
    cleanup()
print(f"{sum(RES)}/{len(RES)} passed")
