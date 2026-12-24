"""Round 65 browser regression for This Week (shared password, real-data mirror, SHARED_FINANCIALS=false).

  1 financial: Benefits > Sick Time and Tracking > OH are empty on every row; the TIA / profit / CPM box shows no "$0.00" and no figure; no financial column shows a value in any view
  2 loading:   after choosing a customer the sheet is empty with a loading line until THAT customer's answer arrives; a slow answer for customer A never overwrites customer B chosen later
               (answers delayed and returned out of order); choosing a customer right after a week change never shows the whole week's assignments under the customer
  3 sync note: the last-update note is on the screen (stale / aging / fresh variants) and the bottom controls stay inside the window at 980x569, 1366x768, 1920x1080
  4 empty:     no customer chosen -> "Select an Assigned Customer ..."; a week after the last data -> "may not be loaded yet"
  5 headings:  the column headings of the four views stay at the top of the grid while it scrolls

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r65_this_week.py <key dir> [customerA] [customerB] [mm/dd/yyyy]
Read-only: no button that writes is pressed. Screenshots (no personal data is added to them; the sheet shows what the shared password sees) go to <key dir>/../r65_*.png
"""
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS = Path(sys.argv[1])
CUST_A = sys.argv[2] if len(sys.argv) > 2 else "The Ryan Company"
CUST_B = sys.argv[3] if len(sys.argv) > 3 else ""
WEEK = sys.argv[4] if len(sys.argv) > 4 else "12/4/2026"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)
    print(("PASS " if ok else "FAIL ") + msg)


ROWS = "()=>document.querySelectorAll('table.wk-sheet tbody tr:not(.wk-blankrow):not(.axs-totalrow)').length"
DATAROWS = "()=>[...document.querySelectorAll('table.wk-sheet tbody tr')].filter(r=>r.querySelector('td.axs-sel[role=checkbox]')).length"
EMPTYMSG = "()=>document.querySelector('[data-testid=sheet-empty]')?.innerText||''"
HEADS = "()=>[...document.querySelectorAll('table.wk-sheet thead th')].slice(1).map(t=>t.innerText.replace(/\\s*▾$/,'').trim())"
COLVALS = """(cap)=>{const ths=[...document.querySelectorAll('table.wk-sheet thead th')].slice(1);
 const i=ths.findIndex(t=>t.innerText.replace(/\\s*▾$/,'').trim()===cap); if(i<0) return null;
 const rows=[...document.querySelectorAll('table.wk-sheet tbody tr')].filter(r=>r.querySelector('td.axs-sel[role=checkbox]'));
 return rows.map(r=>{const c=r.children[i+1]; return ((c.innerText||'').trim()||(c.querySelector('select,input')?.value||''))});}"""


def open_week(pg, week):
    # round 71: the week box refuses typing as Access does (txtAssignDate_KeyDown), so the week is opened by its address
    mo, dd, yy = week.split("/")
    pg.goto(f"{FE}/tracking/week?week={yy}-{int(mo):02d}-{int(dd):02d}", wait_until="networkidle")
    if pg.locator("[role=alertdialog]").count():
        pg.locator("[role=alertdialog] button").first.click()


def login(pg):
    pg.goto(f"{FE}/login", wait_until="networkidle")
    pg.locator("#site-password").fill(PW)
    pg.get_by_role("button", name="Enter").click()
    pg.wait_for_timeout(3000)


def dismiss(pg):
    if pg.locator("[role=alertdialog]").count():
        pg.locator("[role=alertdialog] button").first.click()


def settle(pg, ms=1500):
    pg.wait_for_timeout(ms)


def make_stub(stub):
    return lambda route: route.fulfill(json=stub)


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        ctx = b.new_context(viewport={"width": 1366, "height": 768})
        pg = ctx.new_page()
        answers = []          # (customer_id or '', rows) for every edit-screen answer, in the order the PAGE received them
        hold = set()          # customer ids ('' = the week-only request) whose answer is held back until release()
        weekrows = {}         # customer id -> assignments, from the week-only answer
        held = {}             # cid -> [(route, response, body)]

        def on_route(route):
            m = re.search(r"customer_id=(\d+)", route.request.url)
            cid = m.group(1) if m else ""
            resp = route.fetch()
            body = resp.json()
            if cid == "" and body.get("rows"):
                weekrows.clear()
                for r in body["rows"]:
                    weekrows[str(r.get("customer_id"))] = weekrows.get(str(r.get("customer_id")), 0) + 1
            if cid in hold:
                held.setdefault(cid, []).append((route, resp, body))
                return
            answers.append((cid, len(body.get("rows", []))))
            route.fulfill(response=resp)

        def release(cid):
            hold.discard(cid)
            for route, resp, body in held.pop(cid, []):
                answers.append((cid, len(body.get("rows", []))))
                route.fulfill(response=resp)

        pg.route("**/api/tracking/edit-screen**", on_route)
        login(pg)
        pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
        settle(pg, 2500); dismiss(pg)

        # ---------------- 4 empty messages
        open_week(pg, WEEK); settle(pg, 5000)
        msg = pg.evaluate(EMPTYMSG)
        check(msg.startswith("Select an Assigned Customer"), f"4: no customer chosen says to select one (not 'no assignments'): '{msg[:80]}...'")
        check("no job assignments" not in msg.lower(), "4: the no-customer message does not claim there are no assignments")
        pg.screenshot(path=str(KEYS.parent / "r65_empty_no_customer.png"))
        open_week(pg, "1/1/2027"); settle(pg, 5000)
        msg2 = pg.evaluate(EMPTYMSG)
        check("may not be loaded yet" in msg2, f"4: a week after the last data says the data may not be loaded yet: '{msg2[:110]}...'")
        open_week(pg, WEEK); settle(pg, 5000)

        # ---------------- 3 sync note, three window sizes
        sizes = ((980, 569), (1366, 768), (1920, 1080))
        sel = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first
        sel.select_option(label=CUST_A); settle(pg, 7000)
        for w, h in sizes:
            pg.set_viewport_size({"width": w, "height": h}); settle(pg, 700)
            n = pg.locator("[data-testid=sync-note]")
            info = pg.evaluate("""()=>{const n=document.querySelector('[data-testid=sync-note]'); const nav=document.querySelector('.axs-recnav'); const app=document.querySelector('.axs-app');
              const r=nav?nav.getBoundingClientRect():null; return {note:n?n.innerText:'', noteVisible:n?n.getBoundingClientRect().width>0:false, navBottom:r?r.bottom:null, navTop:r?r.top:null,
              pageScroll:document.documentElement.scrollHeight-window.innerHeight, appH:app.getBoundingClientRect().height}}""")
            check(n.count() == 1 and info["noteVisible"] and "Data as of" in info["note"] and ("Information" in info["note"] or "Last update:" in info["note"]), f"3: note with the data date shown at {w}x{h}: '{info['note'][:70]}'")   # round 66: "Data as of <newest record>"; round 70: a fresh load shows it without the "Information ..." warning prefix
            check(info["navBottom"] is not None and info["navBottom"] <= h + 1 and info["navTop"] >= 0, f"3: record navigator inside the window at {w}x{h} (top {info['navTop']}, bottom {info['navBottom']}, window {h})")
            check(info["pageScroll"] <= 1 and info["appH"] <= h + 1, f"3: the page itself does not scroll at {w}x{h} (extra {info['pageScroll']}px)")
            pg.screenshot(path=str(KEYS.parent / f"r65_layout_{w}x{h}.png"))
        pg.set_viewport_size({"width": 1366, "height": 768}); settle(pg, 700)
        # the note's other levels (the endpoint is stubbed for this check only)
        for level, hours in (("aging", 20), ("fresh", 2)):
            stub = {"applies": True, "search_only": True, "source": "the office McLabor system", "last_success_at": "2026-12-19T12:00:00", "data_as_of": "2026-12-04T16:43:10", "age_hours": hours, "stale_after_hours": 14,
                    "level": level, "automatic_refresh": False}
            pg.route("**/api/sync/status", make_stub(stub))   # (route, request) call: the default argument must not take the request
            pg.reload(wait_until="domcontentloaded"); settle(pg, 2500); dismiss(pg)
            t = pg.locator("[data-testid=sync-note]").first.inner_text() if pg.locator("[data-testid=sync-note]").count() else ""
            check(bool(t) and "Data as of Dec 4, 2026" in t and (("getting old" in t) if level == "aging" else t.startswith("Data as of Dec 4, 2026")), f"3: {level} variant of the note: '{t[:60]}'")
            pg.unroute("**/api/sync/status")
        pg.reload(wait_until="domcontentloaded"); settle(pg, 2500); dismiss(pg)
        open_week(pg, WEEK); settle(pg, 5000)

        # ---------------- 2 loading, stale rows, out-of-order answers
        sel = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first
        opts = pg.evaluate("()=>[...document.querySelectorAll('select[data-ax=cboCustomerSelectDropDown] option')].map(o=>({v:o.value,t:o.textContent.trim()}))")
        a_id = next(o["v"] for o in opts if o["t"] == CUST_A)
        b_id = next((o["v"] for o in opts if CUST_B and o["t"] == CUST_B), None) or max((c for c in weekrows if c != a_id and c in {o["v"] for o in opts}), key=lambda c: weekrows[c])
        # (a) customer A's answer is held back; customer B is chosen meanwhile and answers at once; A's answer is let through last (out of order)
        hold.clear(); hold.add(a_id); answers.clear()
        sel.select_option(value=a_id)
        pg.wait_for_timeout(1200)
        check(pg.evaluate(DATAROWS) == 0, "2: right after choosing a customer, with its answer pending, no assignment row is on screen")
        check("Loading" in pg.evaluate(EMPTYMSG), "2: a loading line is shown while the answer is awaited")
        pg.screenshot(path=str(KEYS.parent / "r65_loading.png"))
        sel.select_option(value=b_id)
        for _ in range(60):                    # (the handlers run one after the other: wait until B's answer has really reached the page)
            if any(c == b_id for c, _n in answers):
                break
            pg.wait_for_timeout(500)
        pg.wait_for_timeout(1500)
        rows_b = [n for c, n in answers if c == b_id]
        check(bool(rows_b) and pg.evaluate(DATAROWS) == rows_b[-1], f"2: B's answer is shown ({pg.evaluate(DATAROWS)} rows; B's answer has {rows_b[-1:]})")
        release(a_id)                         # A's late answer reaches the page now
        pg.wait_for_timeout(2500)
        order = [c for c, _ in answers]
        check(a_id in order and b_id in order and order.index(a_id) > order.index(b_id), f"2: the answers arrived out of order (B then A): {order}")
        check(pg.evaluate(DATAROWS) == rows_b[-1], "2: A's late answer did not replace B's rows")
        check(sel.evaluate("e=>e.value") == b_id, "2: the customer box still shows B")
        # (b) a week change, then a customer at once: the week-only answer (all assignments of the week) is already there, the customer's answer is still pending
        hold.clear(); answers.clear()
        open_week(pg, "12/11/2026")
        for _ in range(60):
            if any(c == "" for c, _n in answers):
                break
            pg.wait_for_timeout(500)
        pg.wait_for_timeout(1500)
        wk_all = [n for c, n in answers if c == ""]
        hold.add(a_id)
        pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUST_A)
        seen = []
        for _ in range(12):
            seen.append(pg.evaluate(DATAROWS)); pg.wait_for_timeout(250)
        check(bool(wk_all) and wk_all[-1] > 100, f"2: the week-only answer carried the whole week ({wk_all[-1:]} assignments)")
        check(max(seen) == 0, f"2: while the customer's answer is pending no row is shown under the customer (max seen {max(seen)})")
        release(a_id); pg.wait_for_timeout(2500)
        expected_a = [n for c, n in answers if c == a_id][-1:]
        check(bool(expected_a) and pg.evaluate(DATAROWS) == expected_a[0] < wk_all[-1], f"2: settles on the customer's own {expected_a} rows")
        hold.clear()
        pg.unroute("**/api/tracking/edit-screen**")

        # ---------------- 1 + 5 the four views
        open_week(pg, WEEK); settle(pg, 5000)
        pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUST_A); settle(pg, 7000)
        calc = pg.evaluate("()=>document.querySelector('.axh-calc')?.innerText||''")
        check("$" not in calc and "%" not in calc and not re.search(r"\d", calc.replace("TIA", "").replace("CPM", "")), f"1: the TIA / profit / CPM box shows no figure and no $0.00: '{calc.strip()[:40]}'")
        for label, ax in (("Tracking", "tglTracking"), ("Hours", "tglHours"), ("Hours 2", "tglHours2"), ("Benefits", "tblBenefits")):
            pg.locator(f'[data-ax="{ax}"]').first.click(); settle(pg, 2000)
            heads = pg.evaluate(HEADS)
            for cap in ("Sick Time", "OH"):
                if cap in heads:
                    vals = pg.evaluate(COLVALS, cap)
                    check(vals is not None and len(vals) > 0 and not any(vals), f"1: {label}: '{cap}' is empty on all {len(vals or [])} rows")
            sc = pg.evaluate("""()=>{const w=document.querySelector('.wk-sheetwrap'); w.scrollTop=0; const h=document.querySelector('table.wk-sheet thead th:nth-child(3)');
              const t0=h.getBoundingClientRect().top-w.getBoundingClientRect().top; w.scrollTop=400; const t1=h.getBoundingClientRect().top-w.getBoundingClientRect().top;
              w.scrollTop=0; return {can:w.scrollHeight>w.clientHeight, t0:Math.round(t0), t1:Math.round(t1), pos:getComputedStyle(h).position}}""")
            check(sc["pos"] == "sticky" and abs(sc["t1"] - sc["t0"]) <= 1, f"5: {label}: heading stays put while the grid scrolls (top {sc['t0']} -> {sc['t1']}, {sc['pos']}, scrollable={sc['can']})")
            pg.screenshot(path=str(KEYS.parent / f"r65_{label.replace(' ', '')}.png"))
        b.close()
    print("RESULT", f"FAIL {len(fails)}" if fails else "ALL PASS")
    sys.exit(1 if fails else 0)


main()
