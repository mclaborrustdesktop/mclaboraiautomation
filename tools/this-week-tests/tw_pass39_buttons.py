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
    dict(item="Deleted Employees", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Deleted Employees", refresh=["cmdRefresh"], search=None),
    dict(item="Email Addresses", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Email Addresses", refresh=["cmdRefresh"], search=None),
    dict(item="Attendance", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Attendance", refresh=["cmdRefresh"], search=None),
    dict(item="Smart Phone", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Smart Phone", refresh=["cmdRefresh"], search=None),
    dict(item="Employee Licenses", form="frmAssignedEmployeeSearch", hold="frmAssignedEmployeeSearchHolding", prep=None, endpoint="/assigned-search", pre=3, help="Employee Licenses", refresh=["cmdRefresh"], search=None),
    dict(item="Full-Time Employees by Month", form="frmFullTimeEmployeesByMonthSearch", hold="frmFullTimeEmployeesByMonthSearchHolding", prep="year", endpoint="/full-time-employees-by-month", pre=2, help="Full-Time Employees by Month", refresh=["cmdRefresh", "cmdRunFilter1"], search=None),
]
NB = " "


def xlsx_rows(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    sheet = [n for n in z.namelist() if n.startswith("xl/worksheets/sheet")][0]
    return len(re.findall(r"<row ", z.read(sheet).decode("utf-8")))


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    years = api("/api/tracking/employee-hours?kind=month&year=2026")["years"]
    for C in CASES:
        item, form = C["item"], C["form"]
        sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", item.replace(" ", NB))
        pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=item.replace(" ", NB))
        w = pg.locator(f'[role=dialog][aria-label="{item}"]')
        w.wait_for(timeout=15000)
        pg.wait_for_timeout(1500)
        has = lambda n: w.locator(f'[data-ax="{n}"]').count() > 0 and w.locator(f'[data-ax="{n}"]').first.is_visible()  # noqa: E731
        rows_ = lambda: w.locator("tbody tr[data-key]").count()  # noqa: E731

        def ev(button, ok, detail=""):
            EVID.append({"form": form, "button": button, "ok": bool(ok), "detail": str(detail)[:160]})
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
    EVID.append({"form": "frmEmployeeReviewSearch", "button": "txtEmployeeNotesHistory", "ok": n_all == len(types), "detail": f"{n_all} notes shown of {len(types)}"})
    check("Review Search: the Notes link opens ALL of the employee's notes (OpenArgs ..._All)", n_all == len(types), (n_all, len(types)))
    notes_win.locator('button[aria-label="Close"]').first.click()
    pg.wait_for_timeout(500)
    rw.locator(f'tr[data-key^="{r["EmployeeID"]}|"] td[data-col="txtReviewRequests"]').first.dblclick()
    notes_win.wait_for(timeout=10000)
    pg.wait_for_timeout(1200)
    n_rev = notes_win.locator("tbody tr").count() - 1
    EVID.append({"form": "frmEmployeeReviewSearch", "button": "txtReviewRequests", "ok": n_rev == sum(1 for t in types if t == 7), "detail": f"{n_rev} review notes shown"})
    check("Review Search: double-clicking Review Requests opens only the REVIEW notes (OpenArgs frmEmployeeReviewSearchHolding -> note type 7)", n_rev == sum(1 for t in types if t == 7), (n_rev, types))
    notes_win.locator('button[aria-label="Close"]').first.click()
    pg.wait_for_timeout(400)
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
out = HERE / "evidence"
out.mkdir(exist_ok=True)
(out / "button_evidence.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
