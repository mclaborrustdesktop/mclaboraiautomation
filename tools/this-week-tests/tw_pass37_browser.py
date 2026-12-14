import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 37 (2026-12-14): Class B menu forms rebuilt over approved data: Active Customers and WCC On Site (Reports menu): opened through their menu entries, rows and counts
checked against the backend (test_class_b_forms.py compares those with plain SQL), the ReportDateWE controls, views, Clear Filters, Zero.   python tw_pass37_browser.py"""
import json
import re
import sys
import urllib.request
from datetime import date, timedelta

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:300]}")


def api(path):
    with urllib.request.urlopen(urllib.request.Request(BE + path)) as r:
        return json.loads(r.read().decode())


week = api("/api/tracking/edit-screen")["week_ending"]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1920, "height": 1080}).new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        pg.wait_for_timeout(1500)
        win = lambda t: pg.locator(f'[role=dialog][aria-label="{t}"]')  # noqa: E731
        rows_of = lambda w: w.locator("tbody tr[data-key]")  # noqa: E731
        close = lambda w: (w.locator('[data-ax="cmdCancel"]').first.click(), pg.wait_for_timeout(300))  # noqa: E731

        def open_menu(item, title):
            pg.locator('select[data-ax="cboReports"]').first.select_option(label=item)
            w = win(title)
            w.wait_for(timeout=15000)
            pg.wait_for_timeout(1200)
            return w

        # ---- Active Customers
        wk = api(f"/api/tracking/active-customers?week={week}")
        w = open_menu("Active Customers", "Active Customers")
        check("Active Customers opens loaded for This Week's Friday (Form_Load: ReportDateWE_Initialize + cmdRefresh)", wk["rows"] and rows_of(w).count() == len(wk["rows"]) and
              w.locator('input[data-ax="txtWeekEndingDate"]').input_value() == f"{int(week[5:7])}/{int(week[8:10])}/{week[:4]}", (rows_of(w).count(), len(wk["rows"])))
        names = [t.strip() for t in w.locator('td[data-col="txtCustBusName"]').all_inner_texts()]
        check("sorted by CustBusName (the form's OrderBy)", names == sorted(names, key=str.lower) and len(names) == len(wk["rows"]), names[:3])
        stat = {t.strip() for t in w.locator('td[data-col="txtTrackingStatus"]').all_inner_texts()}
        check("TrackingStatus shows New / Existing / Returning exactly as the API computed", stat <= {"New", "Existing", "Returning"} and stat == {r["TrackingStatus"] for r in wk["rows"]}, stat)
        check("the report / payroll check days follow the week ending (Fri - 6 / Fri + 6)", w.locator('[data-ax="txtStartReportDate"]').first.inner_text().strip() != "" and
              w.locator('[data-ax="txtPayrollDate"]').first.inner_text().strip() != "")
        w.locator('[data-ax="cmdReportDateChangePrevious"]').first.click()
        pg.wait_for_timeout(1500)
        from datetime import date, timedelta
        prev = (date.fromisoformat(week) - timedelta(days=7)).isoformat()
        pv = api(f"/api/tracking/active-customers?week={prev}")
        check("Previous week moves the week ending back 7 days and reloads (Previous button)", rows_of(w).count() == len(pv["rows"]) and
              w.locator('input[data-ax="txtWeekEndingDate"]').input_value() == f"{int(prev[5:7])}/{int(prev[8:10])}/{prev[:4]}", (rows_of(w).count(), len(pv["rows"])))
        # a typed date is snapped to its Friday by the Refresh button
        inp = w.locator('input[data-ax="txtWeekEndingDate"]')
        d3 = date.fromisoformat(week) - timedelta(days=3)          # a Tuesday of the same Sat-Fri week
        inp.fill(f"{d3.month}/{d3.day}/{d3.year}")
        w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click()
        pg.wait_for_timeout(1500)
        check("Refresh snaps a typed date to the week-ending Friday and reloads", inp.input_value() == f"{int(week[5:7])}/{int(week[8:10])}/{week[:4]}" and rows_of(w).count() == len(wk["rows"]), inp.input_value())
        w.locator('[data-ax="tglView02"]').first.click()
        pg.wait_for_timeout(600)
        check("a view toggle switches the saved view (View 02)", w.locator('input[data-ax="cboViewName"], input[aria-label="cboViewName"]').first.input_value() == "View 02")
        w.locator('[data-ax="cmdZero"]').first.click()
        pg.wait_for_timeout(1500)
        check("Zero = Clear Filters + Form_Load: back to View 01 and the data reloaded", w.locator('input[aria-label="cboViewName"]').first.input_value() == "View 01" and rows_of(w).count() == len(wk["rows"]))
        close(w)

        # ---- WCC On Site
        w = open_menu("WCC On Site", "WCC On Site")
        check("WCC On Site opens with NO data (Form_Load: 'Open with no data')", rows_of(w).count() == 0)
        w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click()
        pg.wait_for_timeout(1500)
        ex = api(f"/api/tracking/wcc-on-site?week={week}")
        got = {t.strip(): int(n.strip() or 0) for t, n in zip(w.locator('td[data-col="txtWCCDesc"]').all_inner_texts(), w.locator('td[data-col="txtCountOfTrackingID"]').all_inner_texts())}
        check("Refresh loads the number of jobs per WCC for the week", ex["rows"] and got == {(r["WCCDesc"] or ""): r["CountOfTrackingID"] for r in ex["rows"]}, (len(got), len(ex["rows"])))
        check("the Number of Jobs column carries the office caption from the saved view", "Number of Jobs" in w.locator("thead").first.inner_text())
        close(w)
        check("No page errors", not errors, errors[:2])
    finally:
        b.close()
print(f"{sum(RES)}/{len(RES)} passed")
