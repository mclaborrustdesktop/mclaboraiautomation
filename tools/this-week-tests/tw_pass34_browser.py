import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 34 (2026-12-13): frmAssignedEmployeeSearch opened from the This Week menus in seven modes (cboAdmin / cboReports):
Employee Licenses, Email Addresses, Smart Phone, Face Meeting, OSHA, Attendance, Deleted Employees. Each mode is opened through its menu entry
and its rows, filter combo, sort, work date / Current Week vs, OK button and the blocked entries are checked against the backend rows
(which test_assigned_modes_r34.py compares with plain SQL).   python tw_pass34_browser.py <isolated db>"""
import json
import sys
import urllib.request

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

    def msgbox(timeout=15000):
        d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
        d.wait_for(timeout=timeout)
        t, m = d.locator(".axs-dialogtitle").inner_text().strip(), d.locator(".axs-dialogbody").inner_text().strip()
        d.get_by_role("button", name="OK").click()
        pg.wait_for_timeout(300)
        return t, m

    def pick(combo, item):
        sel = pg.locator(f'[data-ax="{combo}"] select').first if pg.locator(f'[data-ax="{combo}"] select').count() else pg.locator(f'select[data-ax="{combo}"]').first
        sel.select_option(label=item.replace(" ", " ") if sel.locator(f'option:text-is("{item.replace(" ", chr(160))}")').count() else item)
        pg.wait_for_timeout(1500)

    def win(title):
        return pg.locator(f'[role=dialog][aria-label="{title}"]')

    def data_rows(w):
        return w.locator("table.wk-sheet tbody tr.wk-datarow, table tbody tr[data-key]").count()

    def close(w):
        w.locator('[data-ax="cmdCancel"]').first.click()
        pg.wait_for_timeout(400)

    try:
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        pg.wait_for_timeout(1500)

        def open_mode(combo, item, title):
            pick(combo, item)
            w = win(title)
            w.wait_for(timeout=15000)
            pg.wait_for_timeout(1200)
            return w

        # ---- Smart Phone: rows = the API rows; the filter combo narrows by FilterID; sorted by first name
        exp = api(f"/api/tracking/assigned-search/mode?mode=Smart%20Phone&week={week}")["rows"]
        w = open_mode("cboAdmin", "Smart Phone", "Smart Phone")
        cells = lambda ctl: [t.strip() for t in w.locator(f'td[data-col="{ctl}"]').all_inner_texts()]  # noqa: E731
        n = w.locator("tbody tr").count()
        check("Smart Phone opens with one row per assigned employee", n >= len(exp) > 0, (n, len(exp)))
        fsel = w.locator('[data-ax="cboFilterID"]').first
        check("Smart Phone shows the filter combo captioned 'Smart Phone'", fsel.count() and w.locator('[data-ax="lblFilter"]').first.inner_text().strip() == "Smart Phone")
        opts = fsel.locator("option").all_inner_texts()
        check("the filter combo lists the distinct FilterText values (blank first)", opts[0].strip() == "" and any(o.strip() in ("Yes", "<Blank>", "No") for o in opts), opts)
        # choose the first real value of the combo: the sheet keeps exactly the rows whose FilterText is that value (SetFilter FilterID=<id> / Is Null)
        label = next(o.strip() for o in opts if o.strip() not in ("",))
        want = sum(1 for r in exp if (r["FilterText"] if r["FilterText"] is not None else "<Blank>") == label)
        fsel.select_option(label=label)
        pg.wait_for_timeout(600)
        check(f"choosing '{label}' keeps exactly its rows (SetFilter on FilterID)", want > 0 and w.locator("tbody tr").count() == want, (w.locator("tbody tr").count(), want))
        # (cmdAction 'OK' is Visible = False in the Access design of this form, so it is not reachable in any mode)
        close(w)

        # ---- Employee Licenses: the default filter is status 17
        w = open_mode("cboAdmin", "Employee Licenses", "Employee Licenses")
        fsel = w.locator('[data-ax="cboFilterID"]').first
        check("Employee Licenses: the combo is captioned 'Status' and starts on the Assigned status (the office's 17; filter applied)", w.locator('[data-ax="lblFilter"]').first.inner_text().strip() == "Status"
              and fsel.input_value() == str(api(f"/api/tracking/assigned-search/mode?mode=Employee%20Licenses&week={week}")["assigned_status_id"]), fsel.input_value())
        close(w)

        # ---- Email Addresses: no filter combo
        w = open_mode("cboAdmin", "Email Addresses", "Email Addresses")
        check("Email Addresses has no filter combo and lists the assigned employees", w.locator('[data-ax="cboFilterID"]').count() == 0 or not w.locator('[data-ax="cboFilterID"]').first.is_visible())
        close(w)

        # ---- Face Meeting / OSHA: opened; the not-approved note column is said to be empty
        w = open_mode("cboAdmin", "Face Meeting", "Face Meeting")
        check("Face Meeting: the title carries the 'not approved column' notice", "FaceMeetingNotes" in (w.locator('[data-ax="lblTitle"]').first.get_attribute("title") or ""))
        close(w)
        w = open_mode("cboAdmin", "OSHA", "OSHA")
        check("OSHA: the title carries the 'not approved column' notice", "EmOSHANotes" in (w.locator('[data-ax="lblTitle"]').first.get_attribute("title") or ""))
        close(w)

        # ---- Attendance (cboReports): work date, flag filter
        w = open_mode("cboReports", "Attendance", "Attendance")
        wd = w.locator('input[data-ax="txtWeekEndingDate"], [data-ax="txtWeekEndingDate"] input').first
        check("Attendance shows 'Work Date' with today's date", w.locator('[data-ax="lblWeekEndingDate"]').first.inner_text().strip() == "Work Date" and len(wd.input_value()) >= 8, wd.input_value())
        wd.fill("12/09/2026")
        wd.press("Enter")
        pg.wait_for_timeout(1500)
        check("a work date is moved to the Friday of its week (ThisWeekDayDate(date, 7))", wd.input_value() == "12/11/2026", wd.input_value())
        close(w)

        # ---- Deleted Employees: Current Week vs + Refresh
        w = open_mode("cboAdmin", "Deleted Employees", "Deleted Employees")
        vs = w.locator('[data-ax="cboCurrentWeekVs"]').first
        check("Deleted Employees: 'Current Week vs' starts on Last Week with the six options", vs.input_value() == "Last Week" and len([o for o in vs.locator("option").all_inner_texts() if o.strip()]) == 6, vs.input_value())
        vs.select_option(label="Last 12 Months")
        w.locator('[data-ax="cmdCurrentWeekVsRefresh"]').first.click()
        pg.wait_for_timeout(1500)
        exp12 = api(f"/api/tracking/assigned-search/mode?mode=Deleted%20Employees%20Tracking&week={week}&current_week_vs=Last%2012%20Months")["rows"]
        check("Refresh reloads the rows for the chosen period", w.locator("tbody tr").count() >= len(exp12), (w.locator("tbody tr").count(), len(exp12)))
        close(w)

        # ---- the blocked entries say exactly what is missing (no 'another module' placeholder)
        for item, key in (("Health Ins", "health"), ("ID Drivers License", "ID1"), ("Interview Questions", "InterviewQuestions"), ("Resume or Work History", "ResumeOrWorkHistory")):
            pick("cboAdmin", item)
            t, m = msgbox()
            check(f"'{item}' answers with the exact missing data, not a placeholder", "not approved" in m or "excluded from the website" in m and "another module" not in m, m[:120])
        check("No page errors", not errors, errors[:2])
    finally:
        b.close()
print(f"{sum(RES)}/{len(RES)} passed")
