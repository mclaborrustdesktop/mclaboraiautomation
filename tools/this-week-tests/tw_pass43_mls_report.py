import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Round 48 pass 43: the MLS Job App Problems Report button, reached the way the office reaches it - the "S Admin" tab of the This Week screen -> "MLS Job App Problems" -> Report.

Clicks the real controls (tab, cmdMLSJobAppProblems, cmdReport) and checks that rptJobAppProblemsMLS opens in a new window with the datasheet's rows; then narrows the grid with the
datasheet filter and checks the report is narrowed with it (cmdReport_Click uses the form's filter)."""
import json
import re
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
HERE = Path(__file__).resolve().parent
RES, EVID = [], []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")


def api(path):
    return json.load(urllib.request.urlopen(urllib.request.Request(BE + path)))


def ev(button, ok, detail=""):
    EVID.append({"form": "frmAssignedEmployeeSearch", "mode": "MLS Job App Problems", "button": button, "ok": bool(ok), "detail": str(detail)[:160]})
    check(f"MLS Job App Problems: {button}", ok, detail)


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    tab = pg.locator('[role="tab"]', has_text="S Admin")
    check("the S Admin tab exists on the This Week screen", tab.count() > 0)
    tab.first.click()
    pg.wait_for_timeout(500)
    btn = pg.locator('[data-ax="cmdMLSJobAppProblems"]').first
    check("cmdMLSJobAppProblems is shown on the S Admin tab", btn.is_visible())
    btn.click()
    w = pg.locator('[role=dialog][aria-label="MLS Job App Problems"]')
    w.wait_for(timeout=15000)
    pg.wait_for_timeout(1500)
    rows = w.locator("tbody tr[data-key]")
    n = rows.count()
    check("the MLS Job App Problems window lists the problem rows", n > 0, f"{n} rows")
    report = w.locator('[data-ax="cmdReport"]').first
    check("cmdReport is shown in this mode", report.is_visible())
    with ctx.expect_page(timeout=20000) as pr:
        report.click()
    rp = pr.value
    rp.wait_for_load_state()
    html = rp.content()
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    ev("cmdReport", "MLS Job App Problems" in text and len(html) > 2000, f"report opened ({len(html)} bytes), title present")
    rp.close()
    # the report follows the form's filter: search for one row's first cell text
    srch = w.locator('input[data-ax="txtSearchFor"]')
    n2, picked = 0, ""
    if srch.count() and srch.first.is_visible():
        for t in [x.strip() for x in w.locator("tbody tr[data-key]").first.locator("td").all_inner_texts()]:      # the text the name search matches: the first cell of the first row that leaves rows
            if len(t) >= 3 and re.search(r"[A-Za-z]", t):
                srch.first.fill(t[:8])
                pg.wait_for_timeout(400)
                n2 = rows.count()
                if 0 < n2:
                    picked = t[:8]
                    break
    check("the name search narrows the grid", 0 < n2 <= n, f"'{picked}' leaves {n2} of {n} rows")
    with ctx.expect_page(timeout=20000) as pr2:
        report.click()
    rp2 = pr2.value
    rp2.wait_for_load_state()
    html2 = rp2.content()
    ev("cmdReport (filtered)", 0 < n2 and len(html2) < len(html) and "MLS Job App Problems" in html2, f"{n2} of {n} rows -> the report is {len(html2)} bytes vs {len(html)}")
    rp2.close()
    w.locator('[data-ax="cmdCancel"]').first.click()
    check("No page errors", not errors, errors[:2])
    b.close()
out = HERE / "evidence"
out.mkdir(exist_ok=True)
(out / "button_evidence_p43.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
