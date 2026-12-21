"""Pass 47 (round 55): the release candidate in a REAL browser on the local STAGING stack - production frontend build (next start), backend over the approved Computer 27 data
(local PostgreSQL mirror) with individual authentication ON (start_staging_real_cf.py). Nothing leaves this computer.

For real staff records (people whose e-mail maps to exactly one active record) the browser carries the person's signed gateway token, types the staging password on the real password
screen, opens This Week and every window through the real menus, and records what opens, what is refused with a stated reason, row counts and load times. People whose e-mail is
missing or shared must be refused on the password screen.

    python tw_pass47_real_staging.py <key dir given to start_staging_real_cf.py> <out.json> <initials:email,...>   (e-mails are read from the mirror by the caller; never printed)"""
import secrets
import json
import sys
import time
from pathlib import Path

import jwt as pyjwt
from playwright.sync_api import sync_playwright

KEYDIR, OUT = Path(sys.argv[1]), sys.argv[2]
WEEK_DATE = sys.argv[4] if len(sys.argv) > 4 else "12/4/2026"
PEOPLE = [x.split(":", 1) for x in sys.argv[3].split(",") if x]
FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
PASSWORD, TEAM, AUD = (KEYDIR / "settings.txt").read_text(encoding="utf-8").split()
WRONG_PASSWORD = "wrong-" + secrets.token_hex(8)   # Round 66: a random value that is not the password (negative test), not a hardcoded string
PEM = (KEYDIR / "private.pem").read_bytes()
NB = " "
RES, REPORT = [], {}


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")


def gateway_token(email):
    now = int(time.time())
    return pyjwt.encode({"email": email, "aud": AUD, "iss": f"https://{TEAM}", "iat": now, "exp": now + 3000}, PEM, algorithm="RS256", headers={"kid": "k"})


BUTTONS = ["Empl Quick Search", "Job App Problems", "OnSite", "T Sheets HL"]
ITEMS = ["Check Weekly Rates", "Employee Hours By Week Report", "Employee Hours By Month Report", "Full-Time Employees by Month", "Multiple Jobs per Employee",
          "WCC Payroll / Sales Report", "Sick Hours Report - All", "Vacation Hours Report", "Yearly Revenue", "Active Customers", "Employee Review Search", "WCC On Site", "Current Jobs", "Employee Licenses",
         "Email Addresses", "Smart Phone", "Attendance", "Deleted Employees"]

with sync_playwright() as p:
    b = p.chromium.launch()

    def open_session(email, password=PASSWORD, header=True):
        ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True, extra_http_headers={"Cf-Access-Jwt-Assertion": gateway_token(email)} if header and email else {})
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{FE}/login", wait_until="networkidle")
        pg.locator("#site-password").fill(password)
        pg.get_by_role("button", name="Enter").click()
        pg.wait_for_timeout(3000)
        return ctx, pg, errors

    # ---- refusals
    ctx, pg, _ = open_session("someone.else@nowhere.example")
    check("an e-mail that is not a staff record is refused on the password screen", not pg.evaluate("() => window.localStorage.getItem('mclabor.token')"))
    ctx.close()
    ctx, pg, _ = open_session(PEOPLE[0][1], header=False)
    check("the right password without the company sign-in (gateway) is refused", not pg.evaluate("() => window.localStorage.getItem('mclabor.token')"))
    ctx.close()
    ctx, pg, _ = open_session(PEOPLE[0][1], password=WRONG_PASSWORD)
    check("the second factor is still checked: a wrong password is refused", not pg.evaluate("() => window.localStorage.getItem('mclabor.token')"))
    ctx.close()

    for ini, email in PEOPLE:
        ctx, pg, errors = open_session(email)
        tok = pg.evaluate("() => window.localStorage.getItem('mclabor.token')")
        check(f"{ini}: signed in with the real password screen", bool(tok), pg.url.replace(FE, ""))
        if not tok:
            ctx.close()
            continue
        me = ctx.request.get(BE + "/api/auth/me", headers={"Authorization": f"Bearer {tok}", "Cf-Access-Jwt-Assertion": gateway_token(email)}).json()
        check(f"{ini}: acts as exactly their own staff record", me.get("Initials") == ini, me.get("Initials"))
        t0 = time.time()
        pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
        pg.wait_for_timeout(2500)
        d = pg.locator('input[data-ax="txtAssignDate"]')
        d.first.click()
        d.first.press("Control+A")
        pg.keyboard.type(WEEK_DATE)
        pg.keyboard.press("Tab")
        pg.wait_for_timeout(3000)
        _cs = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first
        _labels = _cs.locator("option").all_inner_texts()
        has_ryan = "The Ryan Company" in _labels
        _cs.select_option(label="The Ryan Company") if has_ryan else (_cs.select_option(index=1) if len(_labels) > 1 else None)
        pg.wait_for_timeout(4000)
        import re as _re
        _m = _re.search(r"Assignments: (\d+)", pg.locator("body").inner_text())
        rows = int(_m.group(1)) if _m else 0
        main_refused = pg.locator("[role=alertdialog]").count()
        check(f"{ini}: This Week opens with their customers and assignments", (rows > 0 or not has_ryan) and not main_refused, f"{rows} rows, {round(time.time() - t0, 1)} s")
        opts = pg.evaluate("() => [...document.querySelectorAll('select')].flatMap(s => [...s.options].map(o => [s.getAttribute('data-ax'), o.text]))")
        out = {}

        def close_all():
            for _ in range(5):
                if pg.locator("[role=alertdialog]").count():
                    pg.locator("[role=alertdialog] button").first.click()
                elif pg.locator("[role=dialog]").count():
                    dd = pg.locator("[role=dialog]").last
                    c_ = dd.locator('[data-ax="cmdCancel"]')
                    if c_.count():
                        c_.first.click()
                    else:
                        pg.keyboard.press("Escape")
                else:
                    break
                pg.wait_for_timeout(400)

        def observe(item, t1):
            for _ in range(40):
                if pg.locator("[role=dialog]").count() or pg.locator("[role=alertdialog]").count():
                    break
                pg.wait_for_timeout(500)
            pg.wait_for_timeout(5000)
            alert = pg.locator("[role=alertdialog]")
            if alert.count():
                out[item] = {"opened": False, "stated": " ".join(alert.first.inner_text().split())[:200], "seconds": round(time.time() - t1, 1)}
            else:
                dlg = pg.locator("[role=dialog]").last
                out[item] = {"opened": dlg.count() > 0, "window": dlg.get_attribute("aria-label") if dlg.count() else None, "grid_rows": dlg.locator("tbody tr").count() if dlg.count() else 0,
                             "seconds": round(time.time() - t1, 1)}
            close_all()
        for item in BUTTONS:                                  # windows opened by a button of the main screen
            close_all()
            b_ = pg.get_by_role("button", name=item, exact=True)
            if not b_.count():
                out[item] = {"button": "not found"}
                continue
            t1 = time.time()
            b_.first.click()
            observe(item, t1)
        for item in ITEMS:
            hit = next((o for o in opts if o[1].replace(NB, " ").strip() == item), None) or next((o for o in opts if item.lower() in o[1].replace(NB, " ").lower()), None)
            if not hit:
                out[item] = {"menu": "not found"}
                continue
            close_all()
            t1 = time.time()
            pg.locator(f'select[data-ax="{hit[0]}"]').first.select_option(label=hit[1])
            observe(item, t1)
        REPORT[ini] = {"customers_in_dropdown": len(_labels) - 1, "ryan_company_listed": has_ryan, "this_week_rows": rows, "menu": out, "page_errors": errors[:3]}
        check(f"{ini}: no page errors", not errors, str(errors[:2]))
        ctx.close()
    b.close()
Path(OUT).write_text(json.dumps(REPORT, indent=1, default=str), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
