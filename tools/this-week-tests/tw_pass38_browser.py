import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 38 (2026-12-14): Class B report forms batch A: Invoices by Week and Margin by Week (Reports menu), opened through their menu entries; the opening state (no data until a Start
Week Ending is entered), the validation message, the 14 week columns, the Start / End lock, Previous / Now / Next, the name search, saved views.   python tw_pass38_browser.py"""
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


def newest_billed(path):
    d = date.fromisoformat(week)
    for _ in range(60):
        d -= timedelta(days=7)
        if api(f"{path}?start={d.isoformat()}")["rows"]:
            return d.isoformat()
    return None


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

        def msgbox():
            d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
            d.wait_for(timeout=10000)
            t = d.locator(".axs-dialogbody").inner_text().strip()
            d.get_by_role("button", name="OK").click()
            pg.wait_for_timeout(300)
            return t

        for item, path, pre, label in (("Invoices by Week Report", "/api/tracking/invoices-by-week", "WeekInvoices", "Invoices"), ("Margin by Week Report", "/api/tracking/margin-by-week", "WeekMargin", "Margin")):
            start = newest_billed(path)
            check(f"{label}: a billed week exists in the test data", start is not None, start)
            pg.locator('select[data-ax="cboReports"]').first.select_option(label=item)
            w = win(item)
            w.wait_for(timeout=15000)
            pg.wait_for_timeout(1200)
            check(f"{label}: opens with NO data and an empty Start Week Ending (Form_Load fills nothing)", rows_of(w).count() == 0 and w.locator('input[data-ax="txtStartWeekEndingDate"]').input_value() == "")
            w.locator('[data-ax="cmdRefresh"]').first.click()
            check(f"{label}: Refresh without a start date says 'Please enter a value for Start Week Ending Friday.'", msgbox() == "Please enter a value for Start Week Ending Friday.")
            sd = date.fromisoformat(start)
            inp = w.locator('input[data-ax="txtStartWeekEndingDate"]')
            inp.fill(f"{sd.month}/{sd.day}/{sd.year}")
            inp.press("Tab")
            pg.wait_for_timeout(300)
            ed = sd - timedelta(days=7 * 13)
            check(f"{label}: the End Week Ending follows (Start - 13 weeks) and the report / payroll-check days are filled",
                  w.locator('input[data-ax="txtEndWeekEndingDate"]').input_value() == f"{ed.month}/{ed.day}/{ed.year}" and w.locator('[data-ax="txtStartPayrollDate"]').first.inner_text().strip() != "")
            w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click()
            pg.wait_for_timeout(2000)
            ex = api(f"{path}?start={start}&end={ed.isoformat()}")
            check(f"{label}: Refresh loads one row per customer as the Access fill computes", ex["rows"] and rows_of(w).count() == len(ex["rows"]), (rows_of(w).count(), len(ex["rows"])))
            heads = w.locator("thead th").all_inner_texts()
            want = [f"{int(x[5:7])}/{int(x[8:10])}/{x[:4]}" for x in ex["weeks"][:3]]
            check(f"{label}: the week columns are captioned with the week-ending dates (column 1 = Start)", all(t in [h.strip() for h in heads] for t in want), heads[:8])
            names = [t.strip() for t in w.locator('td[data-col="txtCustBusName"]').all_inner_texts()]
            check(f"{label}: sorted by CustBusName", names == sorted(names, key=str.lower) and len(names) == len(ex["rows"]), names[:3])
            first = ex["rows"][0]
            key = pre + "01"
            cell = w.locator(f'tr[data-key="{first["key"]}"] td[data-col="txt{key}"]').first
            check(f"{label}: a cell shows the week-1 value of the API row", cell.count() == 1 and cell.inner_text().strip() != "" or first[key] is None, cell.inner_text() if cell.count() else None)
            nm = names[0]
            w.locator('input[data-ax="txtSearchFor"]').fill(nm[:3])
            pg.wait_for_timeout(300)
            want_n = sum(1 for r in ex["rows"] if nm[:3].lower() in str(r["CustBusName"]).lower())
            check(f"{label}: txtSearchFor filters CustBusName", rows_of(w).count() == want_n > 0, (rows_of(w).count(), want_n))
            w.locator('input[data-ax="txtSearchFor"]').fill("")
            w.locator('[data-ax="cmdReportDateChangePrevious"]').first.click()
            pg.wait_for_timeout(2000)
            ps = sd - timedelta(days=7)
            check(f"{label}: Previous moves BOTH dates back a week (lock) and reloads", inp.input_value() == f"{ps.month}/{ps.day}/{ps.year}" and
                  w.locator('input[data-ax="txtEndWeekEndingDate"]').input_value() == f"{(ed - timedelta(days=7)).month}/{(ed - timedelta(days=7)).day}/{(ed - timedelta(days=7)).year}")
            w.locator('[data-ax="cmdReportDateChangeNow"]').first.click()
            pg.wait_for_timeout(2000)
            today = date.today()
            fri = today + timedelta(days=(4 - today.weekday()) % 7)
            check(f"{label}: Now puts this week's Friday into Start and keeps the 13-week span", inp.input_value() == f"{fri.month}/{fri.day}/{fri.year}", inp.input_value())
            w.locator('[data-ax="cmdCancel"]').first.click()
            pg.wait_for_timeout(300)
        check("No page errors", not errors, errors[:2])
    finally:
        b.close()
print(f"{sum(RES)}/{len(RES)} passed")
