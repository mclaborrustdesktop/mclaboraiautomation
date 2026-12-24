import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 36 (2026-12-14): the Access date picker (mini calendar) on This Week's date fields and a secondary form's date field, and read-only invoice View in
frmIAndTSearch. Opening (field click and calendar button), month and year navigation, choosing a day (Access's m/d/yyyy text, the field's own AfterUpdate: txtAssignDate
snaps to the Friday), closing (selection, outside click, Esc), keyboard entry in the field, no write request from any selection.   python tw_pass36_browser.py"""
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
wd = date.fromisoformat(week)
MON = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1920, "height": 1080}).new_page()
    errors, writes = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("request", lambda r: writes.append(f"{r.method} {r.url}") if r.method in ("POST", "PUT", "PATCH", "DELETE") and "/api/" in r.url else None)
    try:
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        pg.wait_for_timeout(1500)
        cal = pg.locator('[data-ax-cal="open"]')
        field = pg.locator('input[data-ax="txtAssignDate"]')
        title = lambda: cal.locator('[data-cal-title]').inner_text().strip()  # noqa: E731

        # ---- opening: a click on the field opens a small calendar under it, showing the field's month
        check("the date field has the Access date text (m/d/yyyy)", field.input_value() == f"{wd.month}/{wd.day}/{wd.year}", field.input_value())
        field.click()
        cal.wait_for(timeout=5000)
        fb, cb = field.bounding_box(), cal.bounding_box()
        check("clicking the field opens the calendar beside / under it", cb and fb and abs(cb["x"] - fb["x"]) < 6 and cb["y"] >= fb["y"] + fb["height"] - 2, (fb, cb))
        check("the calendar is small (about 196 px wide) and shows the field's month and year", cb and 180 <= cb["width"] <= 215 and title() == f"{MON[wd.month - 1]} {wd.year}", (cb and cb["width"], title()))
        check("the field's date is highlighted and weekday letters read S M T W T F S", cal.locator(f'[data-day="{week}"]').get_attribute("aria-selected") == "true"
              and "".join(cal.locator("div").filter(has_text=re.compile(r"^[SMTWF]$")).all_inner_texts()) == "SMTWTFS")
        check("today is marked", cal.locator('[data-today="1"]').count() == 1)
        # ---- navigating months and years
        cal.locator('[data-nav="next"]').click()
        nm = wd.month % 12 + 1
        check("the next-month button moves one month ahead", title() == f"{MON[nm - 1]} {wd.year + (1 if wd.month == 12 else 0)}", title())
        cal.locator('[data-nav="prev"]').click(); cal.locator('[data-nav="prev"]').click()
        pm = (wd.month - 2) % 12 + 1
        check("the previous-month button moves back (across a year end too)", title() == f"{MON[pm - 1]} {wd.year - (1 if wd.month == 1 else 0)}", title())
        cal.locator('[data-nav="next"]').click()
        cal.locator('[data-cal-title]').click()
        cal.locator('[data-nav="next-year"]').click()
        check("the title opens the month / year list; next year moves one year", title() == str(wd.year + 1), title())
        cal.locator('[data-month="3"]').click()
        check("choosing a month returns to the days of that month and year", title() == f"March {wd.year + 1}", title())
        # ---- choosing a day: the field's own AfterUpdate (Friday snap) runs; no write request
        writes.clear()
        cal.locator('[data-day="%d-03-10"]' % (wd.year + 1)).click()
        pg.wait_for_timeout(1500)
        want = date(wd.year + 1, 3, 10)
        want += timedelta(days=(4 - want.weekday()) % 7)           # the Friday of that week (ThisWeekDayDate(d, 7)); Monday = 0
        check("choosing a day closes the calendar", cal.count() == 0)
        check("the field takes the date and its AfterUpdate snaps it to the week-ending Friday", field.input_value() == f"{want.month}/{want.day}/{want.year}", field.input_value())
        check("the selection read data only (no POST / PUT / DELETE; the presence heartbeat is the web store, not the office database)", not [x for x in writes if "presence" not in x], writes[:3])
        # ---- closing by clicking outside, and by Esc
        field.click(); cal.wait_for(timeout=5000)
        pg.mouse.click(5, 600)
        pg.wait_for_timeout(300)
        check("clicking outside closes the calendar", cal.count() == 0)
        field.click(); cal.wait_for(timeout=5000)
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(300)
        check("Esc closes the calendar", cal.count() == 0)
        # ---- the calendar button
        field.focus()
        pg.locator('[data-ax-cal-icon="txtAssignDate"]').click()
        cal.wait_for(timeout=5000)
        check("the calendar button (shown while the field has focus) opens it too", cal.count() == 1)
        cal.locator('[data-cal-today="1"]').click()
        pg.wait_for_timeout(1500)
        t = date.today()
        tf = t + timedelta(days=(4 - t.weekday()) % 7)
        check("the Today link picks today (-> this week's Friday)", cal.count() == 0 and field.input_value() == f"{tf.month}/{tf.day}/{tf.year}", field.input_value())
        # ---- round 71: txtAssignDate_KeyDown refuses EVERY key in the week box - MsgBox "Please select a date from the date picker."
        # ("Use Date Picker"), KeyCode = 0 - so the week is chosen with the picker only, as in Access
        def use_date_picker_message():
            dlg = pg.locator("[role=alertdialog]")
            if not dlg.count():
                return ""
            t = " ".join(dlg.first.inner_text().split())
            dlg.locator("button").first.click(); pg.wait_for_timeout(300)
            return t
        before = field.input_value()
        field.focus(); pg.keyboard.press("5"); pg.wait_for_timeout(400)
        m = use_date_picker_message()
        check("a key in the week box shows 'Use Date Picker' and the box keeps its date (txtAssignDate_KeyDown, KeyCode = 0)",
              "Please select a date from the date picker." in m and "Use Date Picker" in m and field.input_value() == before, (m[:60], field.input_value()))
        field.focus(); pg.keyboard.press("Enter"); pg.wait_for_timeout(400)
        m = use_date_picker_message()
        check("Enter in the week box is refused the same way", "Please select a date from the date picker." in m and field.input_value() == before, m[:60])
        field.focus(); pg.keyboard.press("Alt+ArrowDown"); pg.wait_for_timeout(400)
        m = use_date_picker_message()
        check("Alt+Down in the week box is refused the same way (the picker is opened with the mouse)", "Please select a date from the date picker." in m and cal.count() == 0, m[:60])
        # keyboard inside the calendar: opened with the mouse it has the focus (as the Access date picker); arrows move, Enter picks
        field.click(); cal.wait_for(timeout=5000)
        pg.keyboard.press("ArrowRight"); pg.keyboard.press("ArrowDown")
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(1500)
        check("in the open calendar the arrow keys move the day and Enter picks it", cal.count() == 0 and field.input_value() != before and not pg.locator("[role=alertdialog]").count(), field.input_value())
        field.click(); cal.wait_for(timeout=5000)
        pg.keyboard.press("Tab")
        pg.wait_for_timeout(200)
        check("Tab in the open calendar closes it", cal.count() == 0)

        # ---- a secondary form's date field (Tracking Search: txtWeekEndingDate)
        sel = pg.locator('select[data-ax="cboAdmin"]').first
        sel.select_option(label="Tracking Search")
        w = pg.locator('[role=dialog][aria-label="Tracking Search"]')
        w.wait_for(timeout=15000); pg.wait_for_timeout(1000)
        wf = w.locator('input[data-ax="txtWeekEndingDate"]')
        wf.click()
        cal.wait_for(timeout=5000)
        check("a secondary form's date field opens the same calendar", cal.count() == 1 and re.match(r"^[A-Z][a-z]+ \d{4}$", title()) is not None, title())
        cal.locator('[data-nav="prev"]').click()
        day = cal.locator('[data-day]:not([style*="rgb(154"])').nth(20).get_attribute("data-day")
        cal.locator(f'[data-day="{day}"]').click()
        pg.wait_for_timeout(1500)
        got = wf.input_value()
        d2 = date.fromisoformat(day)
        d2 += timedelta(days=(4 - d2.weekday()) % 7)
        check("choosing a date in the secondary form filters its list for that week (Friday snap)", cal.count() == 0 and got == f"{d2.month}/{d2.day}/{d2.year}", got)
        w.locator('[data-ax="cmdCancel"]').first.click()
        check("no write request during any selection", not [x for x in writes if "presence" not in x], writes[:3])
        check("No page errors", not errors, errors[:2])
    finally:
        b.close()
print(f"{sum(RES)}/{len(RES)} passed")
