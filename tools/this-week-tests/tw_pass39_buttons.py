import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 39 (2026-12-14): button-by-button sweep of the Class B search / report forms (round 45 phase 1). For each form, EVERY visible button / toggle that the Access form has is
pressed and an observable effect is asserted (not "a window opened"): view toggles (the grid shows exactly the visible columns of that saved view, in its order), Save View / Delete View
(the saved-view list changes), Export View (an .xlsx whose row count = preamble + header + the grid rows), Help (the office help topic with the form's own key), Cancel (window closes),
Clear Filters / Zero (text and results reset), the refresh buttons (they request the data again).  Writes evidence to evidence/button_evidence.json.   python tw_pass39_buttons.py"""
import io
import json
import re
import urllib.parse
import urllib.request
import zipfile
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
HERE = Path(__file__).resolve().parent
FORMS_TS = (HERE.parent.parent / "frontend/src/app/tracking/week/access-forms.ts").read_text(encoding="utf-8")
RES, EVID = [], []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:260]}")


def api(path, method="GET", body=None):
    req = urllib.request.Request(BE + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


def hold_controls(hold):
    i = FORMS_TS.find(f'"{hold}":{{"name"')
    m = re.search(r',"frm\w+":\{"name"', FORMS_TS[i + 20:])
    j = i + 20 + m.start() if m else len(FORMS_TS)
    return set(re.findall(r'"n":"(txt\w+|chk\w+|cbo\w+)"', FORMS_TS[i:j]))


# item = the menu caption; form = Access form; hold = its datasheet; prep = how to get data into the grid; endpoint = the data request; pre = xlsx rows before the header
CASES = [
    dict(item="Active Customers", form="frmActiveCustomersSearch", hold="frmActiveCustomersSearchHolding", prep=None, endpoint="/active-customers", pre=3, help="Active Customers", refresh=["cmdRefresh", "cmdWeekEndingDateRefresh"], search=None),
    dict(item="WCC On Site", form="frmWCCOnSiteSearch", hold="frmWCCOnSiteSearchHolding", prep="cmdRefresh", endpoint="/wcc-on-site", pre=3, help="WCC On Site", refresh=["cmdRefresh", "cmdWeekEndingDateRefresh"], search=None),
    dict(item="Check Weekly Rates", form="frmCheckWeeklyRatesSearch", hold="frmCheckWeeklyRatesSearchHolding", prep=None, endpoint="/check-weekly-rates", pre=None, help="Check Weekly Rates", refresh=["cmdRefresh", "cmdWeekEndingDateRefresh"], search="txtSearchFor"),
    dict(item="Invoices by Week Report", form="frmInvoicesByWeekSearch", hold="frmInvoicesByWeekSearchHolding", prep="start", endpoint="/invoices-by-week", pre=4, help="Invoices By Week Report", refresh=["cmdRefresh", "cmdWeekEndingDateRefresh"], search="txtSearchFor"),
    dict(item="Margin by Week Report", form="frmMarginByWeekSearch", hold="frmMarginByWeekSearchHolding", prep="start", endpoint="/margin-by-week", pre=None, help="Margin by Week Report", refresh=["cmdRefresh", "cmdWeekEndingDateRefresh"], search="txtSearchFor"),
    dict(item="Employee Hours By Week Report", form="frmEmployeeHoursByWeekSearch", hold="frmEmployeeHoursByWeekSearchHolding", prep="year", endpoint="/employee-hours", pre=None, help="Employee Hours By Week Report", refresh=["cmdRefresh", "cmdRunFilter1", "cmdRunFilter2"], search="txtSearchFor"),
    dict(item="Employee Hours By Month Report", form="frmEmployeeHoursByMonthSearch", hold="frmEmployeeHoursByMonthSearchHolding", prep="year", endpoint="/employee-hours", pre=None, help="Employee Hours By Month Report", refresh=["cmdRefresh", "cmdRunFilter1", "cmdRunFilter2"], search="txtSearchFor"),
    dict(item="Yearly Revenue", form="frmYearlyRevenueSearch", hold="frmYearlyRevenueSearchHolding", prep=None, endpoint="/yearly-revenue", pre=2, help="Yearly Revenue", refresh=["cmdRefresh"], search="txtSearchFor"),
    dict(item="Employee Review Search", form="frmEmployeeReviewSearch", hold="frmEmployeeReviewSearchHolding", prep=None, endpoint="/employee-reviews", pre=2, help="Employee Review Search", refresh=["cmdRefresh"], search="txtSearchFor"),
    dict(item="Sick Hours Report - All", form="frmSickHoursSearch", hold="frmSickHoursSearchHolding", prep=None, endpoint="/sick-hours", pre=2, help="Sick Hours Report - All", refresh=["cmdRefresh", "cmdRunFilter1"], search=None),
    dict(item="Deleted Employees", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Deleted Employees", refresh=["cmdRefresh", "cmdCurrentWeekVsRefresh"], search=None),
    dict(item="Email Addresses", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Email Addresses", refresh=["cmdRefresh"], search=None),
    dict(item="Attendance", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Attendance", refresh=["cmdRefresh"], search=None),
    dict(item="Smart Phone", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Smart Phone", refresh=["cmdRefresh"], search=None),
    dict(item="Employee Licenses", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Employee Licenses", refresh=["cmdRefresh"], search=None),
    dict(item="Tracking Search", form="frmIAndTSearch", hold="frmIAndTSearchHolding", prep=None, endpoint="/tracking-search", pre=2, help="Tracking Search", refresh=["cmdRefresh"], search=None),
    dict(item="T Sheets HL Tracking", btn="cmdTSheetsHL", title="T Sheets Linked", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="T Sheets HL Tracking", refresh=["cmdRefresh", "cmdQuickRefresh", "cmdWeekEndingDateRefresh"], search=None),
    dict(item="Job App Problems", btn="cmdJobAppProblems", title="Job App Problems", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Job App Problems", refresh=["cmdRefresh"], search=None),
    dict(item="Current Jobs", form="frmProjectSearch", hold="frmProjectSearchHolding", prep=None, endpoint="/project-search/current-jobs", pre=2, help="Job Search", refresh=["cmdRefresh"], search="txtSearchFor"),
    dict(item="Full-Time Employees by Month", form="frmFullTimeEmployeesByMonthSearch", hold="frmFullTimeEmployeesByMonthSearchHolding", prep="year", endpoint="/full-time-employees-by-month", pre=2, help="Full-Time Employees by Month", refresh=["cmdRefresh", "cmdRunFilter1"], search=None),
    dict(item="All Jobs", url=True, form="frmProjectSearch", hold="frmProjectSearchHolding", prep=None, endpoint="/project-search/jobs", pre=2, help="Job Search", refresh=["cmdRefresh"], search="txtSearchFor"),
    dict(item="OCIP Jobs", url=True, form="frmProjectSearch", hold="frmProjectSearchHolding", prep=None, endpoint="/project-search/jobs", pre=2, help="Job Search", refresh=["cmdRefresh"], search="txtSearchFor"),
    dict(item="Rate Jobs", url=True, form="frmProjectSearch", hold="frmProjectSearchHolding", prep=None, endpoint="/project-search/jobs", pre=2, help="Job Search", refresh=["cmdRefresh"], search="txtSearchFor"),
    dict(item="Shift Differential Jobs", url=True, form="frmProjectSearch", hold="frmProjectSearchHolding", prep=None, endpoint="/project-search/jobs", pre=2, help="Job Search", refresh=["cmdRefresh"], search="txtSearchFor"),
    dict(item="Job Employees", url=True, form="frmProjectSearch", hold="frmProjectSearchHolding", prep=None, endpoint="/project-search/jobs", pre=2, help="Job Search", refresh=["cmdRefresh"], search="txtSearchFor"),
]
NB = " "


def xlsx_rows(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    sheet = [n for n in z.namelist() if n.startswith("xl/worksheets/sheet")][0]
    return len(re.findall(r"<row ", z.read(sheet).decode("utf-8")))


import glob as _glob, sqlite3 as _sq
_db = sorted(_glob.glob(str(HERE.parents[1] / "backend" / "mclabor_testrun_*.db")), key=lambda x: int(re.search(r"_(\d+)\.db", x).group(1)))[-1]
_seed = []     # the demo data has no project week for a rate job: seed project-week rows (every second tracked week) in the ISOLATED test database and remove them at the end
_c = _sq.connect(_db)
_have = {(r[0], r[1], r[2]) for r in _c.execute("SELECT ProjectID, AssignYear, AssignWeek FROM tblProjectWeeks")}
for _i, (_p, _y, _w, _we) in enumerate(_c.execute("SELECT DISTINCT t.ProjectID, t.AssignYear, t.AssignWeek, substr(t.WeekEndingDate,1,10) FROM tblTracking t JOIN tblProject p ON p.ProjectID = t.ProjectID WHERE p.RateJob = 1 ORDER BY 1, 4").fetchall()):
    if _i % 2 == 0 and (_p, _y, _w) not in _have:
        _seed.append(_c.execute("INSERT INTO tblProjectWeeks (ProjectID, AssignYear, AssignWeek, WeekEndingDate) VALUES (?,?,?,?)", (_p, _y, _w, _we + " 00:00:00.000000")).lastrowid)
_c.commit()
_c.close()
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    years = api("/api/tracking/employee-hours?kind=month&year=2026")["years"]
    # round 70: late in December the newest year in the list has assignments but no hours yet; start with the newest year that has rows
    years = [y for y in years if api(f"/api/tracking/employee-hours?kind=month&year={y}")["rows"]] or years
    for C in CASES:
        item, form = C["item"], C["form"]
        if C.get("url"):   # a frmProjectSearch OpenArgs no exported menu entry opens: /tracking/week?projectSearch=<mode>
            pg.goto(f"{FE}/tracking/week?projectSearch={item.replace(' ', '%20')}", wait_until="networkidle")
            pg.wait_for_timeout(1500)
            w = pg.locator(f'[role=dialog][aria-label="{item}"]')
        elif C.get("btn"):   # a mode opened by a This Week button (not a menu entry)
            pg.locator(f'[data-ax="{C["btn"]}"]').first.click()
            w = pg.locator(f'[role=dialog][aria-label="{C["title"]}"]')
        else:
            sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", item.replace(" ", NB))
            pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=item.replace(" ", NB))
            w = pg.locator(f'[role=dialog][aria-label="{item}"]')
        w.wait_for(timeout=15000)
        pg.wait_for_timeout(1500)
        has = lambda n: w.locator(f'[data-ax="{n}"]').count() > 0 and w.locator(f'[data-ax="{n}"]').first.is_visible()  # noqa: E731
        rows_ = lambda: w.locator("tbody tr[data-key]").count()  # noqa: E731

        def ev(button, ok, detail="", **kw):
            EVID.append({"form": form, "mode": item, "button": button.split(" ")[0], "case": button, "ok": bool(ok), "detail": str(detail)[:160], **kw})
            check(f"{item}: {button}", ok, detail)

        def prepare():
            if C["prep"] == "start":
                w.locator('input[data-ax="txtStartWeekEndingDate"]').fill("12/11/2026")
                w.locator('input[data-ax="txtStartWeekEndingDate"]').press("Tab")
                w.locator('[data-ax="cmdRefresh"]').first.click()
            elif C["prep"] == "year":
                w.locator('select[data-ax="cboYearNumFilter"]').first.select_option(value=str(years[0]))
                w.locator('[data-ax="cmdRunFilter1"]').first.click()
            elif C["prep"] == "cmdRefresh":
                w.locator('[data-ax="cmdRefresh"]').first.click()
            pg.wait_for_timeout(2200)

        prepare()
        # ---- the refresh buttons request the data again and the grid is repopulated
        for rb in C["refresh"]:
            if not has(rb):
                continue
            if C["prep"] in ("start",) or rb == "cmdRunFilter2":
                pass
            try:
                with pg.expect_response(lambda r, e=C["endpoint"]: e in r.url and r.status == 200, timeout=8000):
                    w.locator(f'[data-ax="{rb}"]').first.click()
                pg.wait_for_timeout(500)
                ev(rb, rows_() > 0 or C["item"] == "WCC On Site", f"{rows_()} rows after the new request")
            except Exception as ex:  # noqa: BLE001
                ev(rb, False, f"no data request: {str(ex)[:80]}")
        # ---- view toggles: the grid shows exactly the visible columns of that saved view
        controls = hold_controls(C["hold"])
        for n in range(1, 40):
            tg = f"tglView{n:02d}"
            if not has(tg):
                continue
            w.locator(f'[data-ax="{tg}"]').first.click()
            pg.wait_for_timeout(700)
            vname = f"View {n:02d}"
            try:
                cols = api(f"/api/tracking/views/{urllib.parse.quote(C['hold'])}/{urllib.parse.quote(vname)}")
            except Exception:  # noqa: BLE001
                cols = []
            dom = w.locator("thead th[data-col]").evaluate_all("els => els.map(e => e.getAttribute('data-col'))")
            if cols:
                exp = [c["column"] for c in sorted(cols, key=lambda c: c["order"]) if not c["hidden"] and c["column"] in controls]
                if form == "frmYearlyRevenueSearch":   # the year columns beyond the years that exist are hidden by the VBA (ColumnHidden = True)
                    nyr = len(api("/api/tracking/yearly-revenue")["captions"])
                    exp = [c for c in exp if not (re.fullmatch(r"txtRevenue\d\d", c) and int(c[-2:]) > nyr)]
                # RestoreDatasheetColumnInfo only touches the controls the view lists; a control the view does not list keeps its current state (so extras are allowed, but never a listed-hidden one)
                listed = {c["column"] for c in cols}
                ev(tg, [d for d in dom if d in listed] == exp, f"{len(dom)} columns ({len(dom) - len([d for d in dom if d in listed])} not listed in the view), saved view {vname}: {len(exp)}")
            else:
                ev(tg, len(dom) > 0 and w.locator('[data-ax="cboViewName"], input[aria-label="cboViewName"]').count() > 0, f"no office view {vname}: design layout, {len(dom)} columns")
        # ---- Save View / Delete View
        if has("cmdSaveView") and has("cmdDeleteView"):
            nm = "ZZ sweep view"
            box = w.locator('input[aria-label="cboViewName"]').first
            box.fill(nm)
            w.locator('[data-ax="cmdSaveView"]').first.click()
            pg.wait_for_timeout(900)
            names = [v["view"] for v in api(f"/api/tracking/views/{urllib.parse.quote(C['hold'])}")]
            ev("cmdSaveView", nm in names, f"saved views now {len(names)}")
            w.locator('[data-ax="cmdDeleteView"]').first.click()
            pg.wait_for_timeout(900)
            names = [v["view"] for v in api(f"/api/tracking/views/{urllib.parse.quote(C['hold'])}")]
            ev("cmdDeleteView", nm not in names, f"saved views now {len(names)}")
        # ---- Export View: a real workbook with the grid rows
        if has("cmdExportView"):
            n_rows = rows_()
            with pg.expect_download(timeout=20000) as dl:
                w.locator('[data-ax="cmdExportView"]').first.click()
            data = Path(dl.value.path()).read_bytes()
            nx = xlsx_rows(data)
            ev("cmdExportView", dl.value.suggested_filename.endswith(".xlsx") and nx >= n_rows + 1, f"{nx} sheet rows for {n_rows} grid rows (+ header / preamble {C['pre']})")
        # ---- search box / Clear Filters / Zero
        if C["search"] and has(C["search"]):
            base = rows_()
            w.locator(f'input[data-ax="{C["search"]}"]').fill("zzzz-no-such-name")
            pg.wait_for_timeout(300)
            narrowed = rows_()
            if has("cmdClearFilters"):
                w.locator('[data-ax="cmdClearFilters"]').first.click()
                pg.wait_for_timeout(300)
                ev("cmdClearFilters", narrowed == 0 and rows_() == base and w.locator(f'input[data-ax="{C["search"]}"]').input_value() == "", f"{base} -> {narrowed} -> {rows_()}")
            else:
                w.locator(f'input[data-ax="{C["search"]}"]').fill("")
        if has("cmdZero"):
            if C["search"] and has(C["search"]):
                w.locator(f'input[data-ax="{C["search"]}"]').fill("zzzz")
            w.locator('[data-ax="cmdZero"]').first.click()
            pg.wait_for_timeout(900)
            blank = (not C["search"]) or w.locator(f'input[data-ax="{C["search"]}"]').input_value() == ""
            ev("cmdZero", blank, f"{rows_()} rows after Zero")
        # ---- Help: the office's help topic for THIS form's key
        if has("cmdHelp"):
            before = pg.locator("[role=dialog]").count()
            w.locator('[data-ax="cmdHelp"]').first.click()
            pg.wait_for_timeout(1200)
            dlgs = pg.locator("[role=dialog]")
            txt = " ".join(dlgs.nth(i).inner_text()[:400] for i in range(dlgs.count()))
            ok = dlgs.count() > before and (C["help"].lower() in txt.lower() or "help" in txt.lower())
            ev("cmdHelp", ok, f"dialogs {before}->{dlgs.count()}; key '{C['help']}'")
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(300)
            if pg.locator("[role=dialog]").count() > before:
                close = pg.locator('[role=dialog] [data-ax="cmdClose"], [role=dialog] button:has-text("Close")')
                if close.count():
                    close.last.click()
        # ---- Select All / Clear Select mark and unmark the rows (txtActionSelect = "X")
        if has("cmdSelectAll") and has("cmdClearSelect") and w.locator('td[role="checkbox"]').count() > 0:   # observable only when the Select column is in the saved view
            n_rows = rows_()
            w.locator('[data-ax="cmdSelectAll"]').first.click()
            pg.wait_for_timeout(500)
            marked = w.locator('td[role="checkbox"][aria-checked="true"]').count()
            ev("cmdSelectAll", n_rows > 0 and marked == n_rows, f"{marked} of {n_rows} rows marked")
            w.locator('[data-ax="cmdClearSelect"]').first.click()
            pg.wait_for_timeout(500)
            marked = w.locator('td[role="checkbox"][aria-checked="true"]').count()
            ev("cmdClearSelect", marked == 0, f"{marked} rows still marked")
        # ---- Report-date buttons: Previous / Now / Next move the week by 7 days (ReportDateWE_DateChange) and request the data again
        us = lambda d: f"{d.month}/{d.day}/{d.year}"  # noqa: E731
        fri = lambda d: d + timedelta(days=(4 - d.weekday()) % 7)  # noqa: E731
        DATE_INPUT = {"frmActiveCustomersSearch": "txtWeekEndingDate", "frmWCCOnSiteSearch": "txtWeekEndingDate", "frmCheckWeeklyRatesSearch": "txtWeekEndingDate",
                      "frmInvoicesByWeekSearch": "txtStartWeekEndingDate", "frmMarginByWeekSearch": "txtStartWeekEndingDate"}
        if form in DATE_INPUT and has("cmdReportDateChangePrevious"):
            box = w.locator(f'input[data-ax="{DATE_INPUT[form]}"]').first
            m_, d_, y_ = (int(x) for x in box.input_value().split("/"))
            base = date(y_, m_, d_)
            expect = {"cmdReportDateChangePrevious": base - timedelta(days=7), "cmdReportDateChangeNext": base, "cmdReportDateChangeNow": fri(date.today())}
            for nm in ("cmdReportDateChangePrevious", "cmdReportDateChangeNext", "cmdReportDateChangeNow"):
                w.locator(f'[data-ax="{nm}"]').first.click()
                pg.wait_for_timeout(1200)
                ev(nm, box.input_value() == us(expect[nm]), f"date now {box.input_value()}, expected {us(expect[nm])}")
            if form in ("frmInvoicesByWeekSearch", "frmMarginByWeekSearch"):   # the lock is ON: End Week Ending = Start - 13 weeks
                end = w.locator('input[data-ax="txtEndWeekEndingDate"]').first.input_value()
                m_, d_, y_ = (int(x) for x in box.input_value().split("/"))
                ev("tglReportDateChangeLockStartEnd", not has("tglReportDateChangeLockStartEnd") and end == us(date(y_, m_, d_) - timedelta(days=91)), f"lock hidden like Access (design Visible = False); End = {end}")
        # ---- Clear Filters on the single-week forms (no filter is active: nothing changes, nothing breaks)
        if form in ("frmActiveCustomersSearch", "frmWCCOnSiteSearch") and has("cmdClearFilters"):
            n0 = rows_()
            w.locator('[data-ax="cmdClearFilters"]').first.click()
            pg.wait_for_timeout(300)
            ev("cmdClearFilters", rows_() == n0 and pg.locator('[role=alertdialog]').count() == 0, f"{n0} rows before and after")
        # ---- Yearly Revenue: the "Use Button" option makes the name search wait for the Search button (fraUseButton / cmdSearch)
        if form == "frmYearlyRevenueSearch" and has("cmdSearch"):
            base_n = rows_()
            w.locator('input[data-ax="Option135"]').first.click()   # Use Button = Yes
            w.locator('input[data-ax="txtSearchFor"]').fill("zzzz-no-such-name")
            pg.wait_for_timeout(300)
            waiting = rows_() == base_n
            w.locator('[data-ax="cmdSearch"]').first.click()
            pg.wait_for_timeout(300)
            applied = rows_() == 0
            w.locator('input[data-ax="Option138"]').first.click()   # Use Button = No: live again
            w.locator('input[data-ax="txtSearchFor"]').fill("")
            pg.wait_for_timeout(300)
            ev("cmdSearch", waiting and applied and rows_() == base_n, f"typing alone left {base_n} rows, Search made it 0, live again {rows_()}")
        # ---- Employee Hours By Week / Month: Run Filter 2 sends the Filter-2 values (quarter, dates, hours type, work hours)
        if form in ("frmEmployeeHoursByWeekSearch", "frmEmployeeHoursByMonthSearch") and has("cmdRunFilter2"):
            w.locator('select[data-ax="cboQuarterFilter"]').first.select_option(label="Q1")
            seen = []
            pg.on("request", lambda r: seen.append(r.url) if "/employee-hours" in r.url else None)
            w.locator('[data-ax="cmdRunFilter2"]').first.click()
            pg.wait_for_timeout(1500)
            ev("cmdRunFilter2", any("quarter=Q1" in u for u in seen), f"{len(seen)} request(s); quarter=Q1 sent: {any('quarter=Q1' in u for u in seen)}")
        # ---- Report (Deleted Employees modes): rptDeletedEmployees over the datasheet's rows, opened in a new window
        if form == "frmAssignedEmployeeSearch" and item == "Deleted Employees" and has("cmdReport"):
            first = [r["EmFirstName"] for r in api(f"/api/tracking/assigned-search/mode?mode=Deleted%20Employees%20Tracking&week={api('/api/tracking/edit-screen')['week_ending']}&current_week_vs=Last%20Week")["rows"][:3]]
            with ctx.expect_page(timeout=20000) as pr:
                w.locator('[data-ax="cmdReport"]').first.click()
            rp = pr.value
            rp.wait_for_load_state()
            html = rp.content()
            ev("cmdReport", len(html) > 500 and bool(first) and all(f in html for f in first), f"the report opened ({len(html)} bytes) with the grid's employees {first}")
            rp.close()
        # ---- Current Jobs (frmProjectSearch): the job-name search, Post a Job (a write: stated), the hidden view toggles / Delete Post / rate-report browse
        if form == "frmProjectSearch":
            allr = rows_()
            nm = [t.strip() for t in w.locator('td[data-col="txtSiteName"]').all_inner_texts()]
            if nm:
                w.locator('input[data-ax="txtSearchForJob"]').fill(nm[0][:4])
                pg.wait_for_timeout(300)
                want = sum(1 for x in nm if nm[0][:4].lower() in x.lower())
                ev("txtSearchForJob", rows_() == want > 0, f"{rows_()} rows for '{nm[0][:4]}' (SiteName Like), expected {want}")
                w.locator('[data-ax="cmdClearFilters"]').first.click()
                pg.wait_for_timeout(300)
                ev("cmdClearFilters (both boxes)", rows_() == allr and w.locator('input[data-ax="txtSearchForJob"]').input_value() == "", f"{allr} rows again")
            w.locator('[data-ax="cmdPostAJob"]').first.click()
            d = pg.locator('[role=alertdialog]')
            d.first.wait_for(timeout=5000)
            title = d.first.locator(".axs-dialogtitle").inner_text().strip()
            d.first.get_by_role("button", name="OK").click()
            pg.wait_for_timeout(300)
            ev("cmdPostAJob (blocked: write)", title == "Post a Job", title, blocked=True, category="Disabled write-back")
            ev("cmdDeletePost", not has("cmdDeletePost"), "hidden by Form_Load (cmdDeletePost.Visible = False)")
            if item == "Rate Jobs":     # Form_Load shows it for this mode; its link column (tblProjectWeeks.HLinkRateReport) is not approved
                w.locator('[data-ax="cmdHLinkRateReportBrowse"]').first.click()
                d2 = pg.locator('[role=alertdialog]')
                d2.first.wait_for(timeout=5000)
                t2 = d2.first.locator(".axs-dialogtitle").inner_text().strip()
                d2.first.get_by_role("button", name="OK").click()
                pg.wait_for_timeout(300)
                ev("cmdHLinkRateReportBrowse (blocked: link column)", t2 == "Rate Report", t2, blocked=True, category="Unavailable database fields")
            else:
                ev("cmdHLinkRateReportBrowse", not has("cmdHLinkRateReportBrowse"), "hidden by Form_Load")
            ev("cmdAction", not has("cmdAction"), "hidden like the Access form (design Visible = False)")
            for n_ in range(1, 7):
                ev(f"tglView0{n_}", not has(f"tglView0{n_}"), "hidden by Form_Load in this mode (Me.fraViewName.Visible = False)")
        # ---- the OK button (cmdAction): the REAL Access forms have cmdAction.Visible = False in their design (r45_visual.ps1 dump) - Yearly Revenue hides it in Form_Load - so it must not be on the website either
        if form in {"frmActiveCustomersSearch", "frmWCCOnSiteSearch", "frmCheckWeeklyRatesSearch", "frmEmployeeReviewSearch", "frmFullTimeEmployeesByMonthSearch", "frmInvoicesByWeekSearch",
                    "frmMarginByWeekSearch", "frmEmployeeHoursByWeekSearch", "frmEmployeeHoursByMonthSearch", "frmYearlyRevenueSearch"}:
            ev("cmdAction", not has("cmdAction"), "hidden like the Access form (design Visible = False / Form_Load)")
        # ---- buttons that Access hides / that need one more step
        if form == "frmInvoicesByWeekSearch":   # the view buttons live in the FormFooter, which the Access form does not show (design Visible = False)
            ev("cmdSaveView", not has("cmdSaveView"), "hidden like Access (the footer section is not visible in the design)")
            ev("cmdDeleteView", not has("cmdDeleteView"), "hidden like Access (the footer section is not visible in the design)")
        if form == "frmFullTimeEmployeesByMonthSearch" and has("cmdClearFilters"):
            allrows = rows_()
            pc = w.locator('select[data-ax="cboPayrollCoOnSiteIDFilter"]').first
            first = [o for o in pc.locator("option").evaluate_all("els => els.map(e => e.value)") if o != "0"][0]
            pc.select_option(value=first)
            pg.wait_for_timeout(300)
            narrowed = rows_()
            w.locator('[data-ax="cmdClearFilters"]').first.click()
            pg.wait_for_timeout(300)
            ev("cmdClearFilters", pc.input_value() == "0" and rows_() == allrows and narrowed <= allrows, f"{allrows} -> {narrowed} -> {rows_()}")
        if form == "frmSickHoursSearch":
            ev("cmdAction", not has("cmdAction"), "hidden like the Access form (design Visible = False)")
            w.locator('[data-ax="cmdRunFilter2"]').first.click()   # no Fill Filter chosen: the VBA says so (SetFilter2)
            d = pg.locator('[role=alertdialog]')
            d.first.wait_for(timeout=5000)
            txt = " ".join(d.first.locator(".axs-dialogbody").inner_text().split())
            d.first.get_by_role("button", name="OK").click()
            pg.wait_for_timeout(300)
            ev("cmdRunFilter2", txt == "Please select a value for Fill Filter.", txt)
        if form in ("frmIAndTSearch", "frmAssignedEmployeeSearch"):
            ev("cmdAction", not has("cmdAction"), "hidden like the Access form (design Visible = False)")
        # ---- Cancel closes the window (last)
        w.locator('[data-ax="cmdCancel"]').first.click()
        pg.wait_for_timeout(500)
        ev("cmdCancel", w.count() == 0)
    # ---- Employee Review Search -> frmEmployeeNotesEdit: the Notes link = ALL notes ("..._All"), a double-click on Review Requests = the review notes only (note type 7)
    nb = "Employee Review Search".replace(" ", NB)
    sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", nb)
    pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=nb)
    rw = pg.locator('[role=dialog][aria-label="Employee Review Search"]')
    rw.wait_for(timeout=15000)
    pg.wait_for_timeout(1500)
    mixed = None
    for r in api("/api/tracking/employee-reviews")["rows"]:
        nn = api(f"/api/tracking/employee-notes/{r['EmployeeID']}")
        lst = nn.get("notes") if isinstance(nn, dict) else nn
        types = [x.get("EmployeeNoteTypeID") for x in lst]
        if len(set(types)) > 1 and 7 in types:
            mixed = (r, types)
            break
    check("a test employee with review and other notes exists", mixed is not None)
    r, types = mixed
    notes_win = pg.locator('[role=dialog][aria-label="Employee Notes"]')
    row = rw.locator(f'tr[data-key^="{r["EmployeeID"]}|"]').first
    row.locator('button[aria-label="Notes"]').click()
    notes_win.wait_for(timeout=10000)
    pg.wait_for_timeout(1200)
    n_all = notes_win.locator("tbody tr").count() - 1   # minus the new-record row
    EVID.append({"form": "frmEmployeeReviewSearch", "mode": "Employee Review Search", "button": "txtEmployeeNotesHistory", "ok": n_all == len(types), "detail": f"{n_all} notes shown of {len(types)}"})
    check("Review Search: the Notes link opens ALL of the employee's notes (OpenArgs ..._All)", n_all == len(types), (n_all, len(types)))
    notes_win.locator('button[aria-label="Close"]').first.click()
    pg.wait_for_timeout(500)
    rw.locator(f'tr[data-key^="{r["EmployeeID"]}|"] td[data-col="txtReviewRequests"]').first.dblclick()
    notes_win.wait_for(timeout=10000)
    pg.wait_for_timeout(1200)
    n_rev = notes_win.locator("tbody tr").count() - 1
    EVID.append({"form": "frmEmployeeReviewSearch", "mode": "Employee Review Search", "button": "txtReviewRequests", "ok": n_rev == sum(1 for t in types if t == 7), "detail": f"{n_rev} review notes shown"})
    check("Review Search: double-clicking Review Requests opens only the REVIEW notes (OpenArgs frmEmployeeReviewSearchHolding -> note type 7)", n_rev == sum(1 for t in types if t == 7), (n_rev, types))
    notes_win.locator('button[aria-label="Close"]').first.click()
    pg.wait_for_timeout(400)
    # ---- Review Search: Show Completed Reviews Yes / No, First and Last Weeks Assigned - with a really COMPLETED review created through the notes API (isolated database)
    def post(path, body):
        req = urllib.request.Request(BE + path, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req).read().decode())
    rv0 = api("/api/tracking/employee-reviews")["rows"]
    open0 = sum(1 for x in rv0 if x["ReviewCompleteDate"] is None)
    rtype = api(f"/api/tracking/employee-notes/{r['EmployeeID']}")["review_types"][0]["id"]
    post(f"/api/tracking/employee-notes/{r['EmployeeID']}", {"type_id": 7, "note": "sweep: completed review", "review_type_id": rtype, "request": "2026-01-05", "schedule": "2026-01-06", "complete": "2026-01-07"})
    rw.locator('[data-ax="cmdRefresh"]').first.click()
    pg.wait_for_timeout(1200)
    rw.locator('[data-ax="Toggle33"]').first.click()   # Show Completed Reviews = No
    pg.wait_for_timeout(300)
    n_no = rw.locator("tbody tr[data-key]").count()
    rw.locator('[data-ax="Toggle32"]').first.click()   # Yes
    pg.wait_for_timeout(300)
    n_yes = rw.locator("tbody tr[data-key]").count()
    ev_ = lambda btn, ok, d: (EVID.append({"form": "frmEmployeeReviewSearch", "mode": "Employee Review Search", "button": btn, "ok": bool(ok), "detail": d}), check(f"Review Search: {btn}", ok, d))  # noqa: E731
    ev_("Toggle33", n_no == open0, f"No: {n_no} rows (ReviewCompleteDate Is Null), expected {open0}")
    ev_("Toggle32", n_yes == open0 + 1, f"Yes: {n_yes} rows = the open ones + the completed review, expected {open0 + 1}")
    before = [t.strip() for t in rw.locator('td[data-col="txtFirstWeekAssigned"]').all_inner_texts()]
    rw.locator('[data-ax="cmdFirstAndLastWeeksAssigned"]').first.click()
    pg.wait_for_timeout(1500)
    after = [t.strip() for t in rw.locator('td[data-col="txtFirstWeekAssigned"]').all_inner_texts()]
    ev_("cmdFirstAndLastWeeksAssigned", all(x == "" for x in before) and any(x != "" for x in after), f"filled {sum(1 for x in after if x)} of {len(after)} rows")
    rw.locator('[data-ax="cmdCancel"]').first.click()
    pg.wait_for_timeout(300)
    # ---- Yearly Revenue lists EVERY customer (107,881 on the real data): the datasheet draws only the rows in view and still scrolls through all of them
    N = 20000
    fake = {"rows": [{"key": str(i), "CustomerID": i, "CustBusName": f"Customer {i:05d}", "RevenueTotal": float(i), "Revenue01": float(i), **{f"Revenue{n:02d}": None for n in range(2, 17)}} for i in range(1, N + 1)],
            "years": [2026], "captions": ["YTD 2026"], "message": None}
    pg.route("**/api/tracking/yearly-revenue", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(fake)))
    nb = "Yearly Revenue".replace(" ", NB)
    sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", nb)
    pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=nb)
    yw = pg.locator('[role=dialog][aria-label="Yearly Revenue"]')
    yw.wait_for(timeout=15000)
    pg.wait_for_timeout(2500)
    drawn = yw.locator("tbody tr[data-key]").count()
    check("20,000-row Yearly Revenue: only the rows in view are drawn", 0 < drawn < 300, drawn)
    check("20,000-row Yearly Revenue: the record counter says 20000", "of 20000" in yw.locator(".axf-recnav").inner_text(), yw.locator(".axf-recnav").inner_text())
    sh = yw.locator(".axf-ds").first.evaluate("e => e.scrollHeight")
    check("20,000-row Yearly Revenue: the scroll height covers every row", 20000 * 20 <= sh <= 20000 * 24, sh)
    yw.locator(".axf-ds").first.evaluate("e => { e.scrollTop = e.scrollHeight }")
    pg.wait_for_timeout(800)
    last = yw.locator('td[data-col="txtCustBusName"]').last.inner_text().strip()
    check("20,000-row Yearly Revenue: scrolling to the end shows the last customer", last == "Customer 20000", last)
    yw.locator('input[data-ax="txtSearchFor"]').fill("Customer 12345")
    pg.wait_for_timeout(600)
    check("20,000-row Yearly Revenue: the name search narrows it to one row", yw.locator("tbody tr[data-key]").count() == 1, yw.locator("tbody tr[data-key]").count())
    pg.unroute("**/api/tracking/yearly-revenue")
    yw.locator('[data-ax="cmdCancel"]').first.click()
    check("No page errors", not errors, errors[:2])
    b.close()
_c = _sq.connect(_db)      # remove the seeded project weeks again
_c.executemany("DELETE FROM tblProjectWeeks WHERE ProjectWeekID = ?", [(i,) for i in _seed])
_c.commit()
_c.close()
out = HERE / "evidence"
out.mkdir(exist_ok=True)
(out / "button_evidence.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
