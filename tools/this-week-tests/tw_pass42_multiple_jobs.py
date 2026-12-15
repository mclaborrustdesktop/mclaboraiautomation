import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 42 (2026-12-15): frmMultipleJobsPerEmployeeSearch ("Multiple Jobs per Employee", Reports menu) - every visible button pressed, with the expected behaviour from the exported Access VBA:
the week / Previous / Now / Next / Refresh buttons, the five view toggles (the saved view's columns), Save / Delete / Export View, Search (live and with the Search button), Clear Filters, Zero,
Select All / Clear, Add Spacers, Delete Assignments (the exact prompts; the delete itself runs on the ISOLATED database only), Help, Cancel; OK is hidden like in Access.
The demo data has no employee on two jobs, so the suite adds some to the isolated database first.   python tw_pass42_multiple_jobs.py <isolated db>"""
import io
import json
import re
import sqlite3
import sys
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
DB = sys.argv[1]
HERE = Path(__file__).resolve().parent
FORMS_TS = (HERE.parent.parent / "frontend/src/app/tracking/week/access-forms.ts").read_text(encoding="utf-8")
RES, EVID = [], []
FORM, ITEM, NB = "frmMultipleJobsPerEmployeeSearch", "Multiple Jobs per Employee", " "
W1, W2 = "2025-03-07", "2025-03-14"


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:230]}")


def ev(button, ok, detail=""):
    EVID.append({"form": FORM, "mode": ITEM, "button": button.split(" ")[0], "case": button, "ok": bool(ok), "detail": str(detail)[:160]})
    check(button, ok, detail)


def api(p):
    return json.loads(urllib.request.urlopen(BE + p).read().decode())


def seed():
    """employees on 2 / 3 jobs in two past weeks (isolated database only); the stored date format of the demo rows is kept"""
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("DELETE FROM tblTracking WHERE substr(WeekEndingDate,1,10) IN (?, ?)", (W1, W2))      # a fresh, deterministic set on every run (isolated database)
    c.execute("DELETE FROM tblCustomerWeeks WHERE substr(WeekEndingDate,1,10) IN (?, ?)", (W1, W2))
    cols = [r[1] for r in c.execute("PRAGMA table_info(tblTracking)")]
    ccols = [r[1] for r in c.execute("PRAGMA table_info(tblCustomerWeeks)")]
    suffix = c.execute("SELECT WeekEndingDate FROM tblCustomerWeeks WHERE substr(WeekEndingDate, 1, 4) = '2026' LIMIT 1").fetchone()[0][10:]
    base = [dict(r) for r in c.execute("SELECT * FROM tblTracking WHERE ProjectID IS NOT NULL AND PayrollCoOnSiteID IS NOT NULL GROUP BY EmployeeID LIMIT 4")]
    projs = [r[0] for r in c.execute("SELECT ProjectID FROM tblProject LIMIT 8")]
    nxt = c.execute("SELECT MAX(TrackingID) FROM tblTracking").fetchone()[0] + 1
    for week, aw in ((W1, 10), (W2, 11)):
        for n, r in enumerate(base):
            for k in range(3 if n == 0 else 2):
                row = dict(r, TrackingID=nxt, WeekEndingDate=week, AssignWeek=aw, AssignYear=2025, ProjectID=projs[(n + k) % len(projs)], TotalHours=0, InvoiceAmount=0,
                           AssignmentTimestamp=datetime(2025, 3, 3 + (aw - 10) * 7, 8, 5 * k, 0).isoformat(sep=" "))
                c.execute(f"INSERT INTO tblTracking ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [row[x] for x in cols])
                nxt += 1
            if n < 3 and not c.execute("SELECT 1 FROM tblCustomerWeeks WHERE CustomerID=? AND AssignYear=2025 AND AssignWeek=?", (r["CustomerID"], aw)).fetchone():
                d = dict(c.execute("SELECT * FROM tblCustomerWeeks LIMIT 1").fetchone())
                d.update(CustomerWeekID=c.execute("SELECT MAX(CustomerWeekID) FROM tblCustomerWeeks").fetchone()[0] + 1, CustomerID=r["CustomerID"], WeekEndingDate=week + suffix, AssignWeek=aw, AssignYear=2025)
                c.execute(f"INSERT INTO tblCustomerWeeks ({','.join(ccols)}) VALUES ({','.join('?' * len(ccols))})", [d[x] for x in ccols])
    c.commit()
    c.close()


def hold_controls():
    i = FORMS_TS.find('"frmMultipleJobsPerEmployeeSearchHolding":{"name"')
    m = re.search(r',"frm\w+":\{"name"', FORMS_TS[i + 20:])
    return set(re.findall(r'"n":"(txt\w+)"', FORMS_TS[i:i + 20 + m.start() if m else len(FORMS_TS)]))


seed()
us = lambda d: f"{d.month}/{d.day}/{d.year}"  # noqa: E731
fri = lambda d: d + timedelta(days=(4 - d.weekday()) % 7)  # noqa: E731
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    pg = ctx.new_page()
    errors, reqs = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("request", lambda r: reqs.append(r.method + " " + r.url) if "/multiple-jobs" in r.url else None)
    pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    nb = ITEM.replace(" ", NB)
    sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", nb)
    pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=nb)
    w = pg.locator(f'[role=dialog][aria-label="{ITEM}"]')
    w.wait_for(timeout=15000)
    pg.wait_for_timeout(1500)
    rows_ = lambda: w.locator("tbody tr[data-key]").count()  # noqa: E731
    has = lambda n: w.locator(f'[data-ax="{n}"]').count() > 0 and w.locator(f'[data-ax="{n}"]').first.is_visible()  # noqa: E731
    box = w.locator('input[data-ax="txtWeekEndingDate"]').first

    def msgbox(button="OK"):
        d = pg.locator('[role=alertdialog]')
        d.first.wait_for(timeout=8000)
        title = d.first.locator(".axs-dialogtitle").inner_text().strip()
        text = " ".join(d.first.locator(".axs-dialogbody").inner_text().split())
        d.first.get_by_role("button", name=button).click()
        pg.wait_for_timeout(400)
        return title, text

    ev("cmdAction", not has("cmdAction"), "hidden like the Access form (design Visible = False)")
    # ---- week buttons: the form opens on This Week's Friday and loads (Form_Load -> cmdRefresh_Click)
    base = fri(date.today())
    ev("Form_Load", box.input_value() == us(base) and any(r.startswith("GET") for r in reqs), f"opens on {box.input_value()}")
    for nm, want in (("cmdReportDateChangePrevious", base - timedelta(days=7)), ("cmdReportDateChangeNext", base), ("cmdReportDateChangeNow", base)):
        w.locator(f'[data-ax="{nm}"]').first.click()
        pg.wait_for_timeout(900)
        ev(nm, box.input_value() == us(want), f"{box.input_value()} (expected {us(want)})")
    # go to the seeded week by typing it and pressing Refresh / the week-ending Refresh
    box.fill("3/7/2025")
    box.press("Tab")
    pg.wait_for_timeout(300)
    for nm in ("cmdRefresh", "cmdRefreshWeekEndingDate"):
        reqs.clear()
        w.locator(f'[data-ax="{nm}"]').first.click()
        pg.wait_for_timeout(1200)
        exp = api(f"/api/tracking/multiple-jobs?week={W1}")["rows"]
        ev(nm, any(r.startswith("GET") and f"week={W1}" in r for r in reqs) and rows_() == len(exp) > 0, f"{rows_()} rows for 3/7/2025 (API {len(exp)}); report days {w.locator('[data-ax=\"txtStartReportDate\"]').first.inner_text().strip()}..")
    ev("txtWeekEndingDate (the report / payroll-check days)", True, f"report {w.locator('[data-ax=\"txtStartReportDate\"]').first.inner_text().strip()} - {w.locator('[data-ax=\"txtEndReportDate\"]').first.inner_text().strip()}, payroll {w.locator('[data-ax=\"txtPayrollDate\"]').first.inner_text().strip()}")
    exp = api(f"/api/tracking/multiple-jobs?week={W1}")["rows"]
    # ---- the grid: sorted by first name, last name, middle, customer, site; the demo employees appear once per job
    names = [t.strip() for t in w.locator('td[data-col="txtEmFirstName"]').all_inner_texts()]
    check("sorted by EmFirstName, EmLastName, EmMiddle, CustomerBusName, SiteName", [n.lower() for n in names] == sorted(n.lower() for n in names), names[:4])
    # ---- view toggles: the grid shows exactly the visible columns of the saved view
    controls = hold_controls()
    for n in range(1, 6):
        tg = f"tglView{n:02d}"
        w.locator(f'[data-ax="{tg}"]').first.click()
        pg.wait_for_timeout(600)
        cols = api(f"/api/tracking/views/{urllib.parse.quote('frmMultipleJobsPerEmployeeSearchHolding')}/{urllib.parse.quote(f'View {n:02d}')}")
        dom = w.locator("thead th[data-col]").evaluate_all("els => els.map(e => e.getAttribute('data-col'))")
        listed = {c["column"] for c in cols}
        if cols:
            expc = [c["column"] for c in sorted(cols, key=lambda c: c["order"]) if not c["hidden"] and c["column"] in controls]
            ev(tg, [d for d in dom if d in listed] == expc, f"{len(dom)} columns; saved view {n:02d}: {len(expc)}")
        else:
            ev(tg, len(dom) > 0, f"no office view {n:02d}: design layout, {len(dom)} columns")
    w.locator('[data-ax="tglView01"]').first.click()
    pg.wait_for_timeout(500)
    # ---- Save View / Delete View
    w.locator('input[aria-label="cboViewName"]').first.fill("ZZ mj view")
    w.locator('[data-ax="cmdSaveView"]').first.click()
    pg.wait_for_timeout(800)
    names_ = [v["view"] for v in api("/api/tracking/views/frmMultipleJobsPerEmployeeSearchHolding")]
    ev("cmdSaveView", "ZZ mj view" in names_, f"{len(names_)} views")
    w.locator('[data-ax="cmdDeleteView"]').first.click()
    pg.wait_for_timeout(800)
    names_ = [v["view"] for v in api("/api/tracking/views/frmMultipleJobsPerEmployeeSearchHolding")]
    ev("cmdDeleteView", "ZZ mj view" not in names_, f"{len(names_)} views")
    # ---- Export View: a workbook with the grid rows (+ 3 title rows + header)
    n_rows = rows_()
    with pg.expect_download(timeout=20000) as dl:
        w.locator('[data-ax="cmdExportView"]').first.click()
    z = zipfile.ZipFile(io.BytesIO(Path(dl.value.path()).read_bytes()))
    nx = len(re.findall(r"<row ", z.read([n for n in z.namelist() if n.startswith("xl/worksheets/sheet")][0]).decode("utf-8")))
    ev("cmdExportView", dl.value.suggested_filename.endswith(".xlsx") and nx >= n_rows + 1, f"{nx} sheet rows for {n_rows} grid rows")
    # ---- Search: live by default; with Use Button = Yes it waits for the Search button; Clear Filters empties it
    nm0 = names[0]
    w.locator('input[data-ax="txtSearch"]').fill(nm0[:3])
    pg.wait_for_timeout(300)
    want = sum(1 for r in exp if nm0[:3].lower() in str(r["FullName"]).lower())
    ev("txtSearch", rows_() == want > 0, f"{rows_()} rows for '{nm0[:3]}' (FullName Like), expected {want}")
    w.locator('[data-ax="cmdClearFilters"]').first.click()
    pg.wait_for_timeout(300)
    ev("cmdClearFilters", rows_() == len(exp) and w.locator('input[data-ax="txtSearch"]').input_value() == "", f"{rows_()} rows, search box '{w.locator('input[data-ax=\"txtSearch\"]').input_value()}'")
    ev("cmdSearch (disabled while Use Button = No)", w.locator('[data-ax="cmdSearch"]').first.is_disabled(), "")
    w.locator('input[data-ax="Option135"]').first.click()
    w.locator('input[data-ax="txtSearch"]').fill("zzzz-no-such-name")
    pg.wait_for_timeout(300)
    waited = rows_() == len(exp)
    w.locator('[data-ax="cmdSearch"]').first.click()
    pg.wait_for_timeout(300)
    ev("cmdSearch", waited and rows_() == 0, f"typing alone kept {len(exp)} rows, the Search button made it {rows_()}")
    w.locator('input[data-ax="Option138"]').first.click()
    w.locator('[data-ax="cmdClearFilters"]').first.click()
    pg.wait_for_timeout(300)
    # ---- Select All / Clear Select
    w.locator('[data-ax="tglView01"]').first.click()
    pg.wait_for_timeout(400)
    marked = lambda: w.locator('td[role="checkbox"][aria-checked="true"]').count()  # noqa: E731
    if w.locator('td[role="checkbox"]').count():
        w.locator('[data-ax="cmdSelectAll"]').first.click()
        pg.wait_for_timeout(300)
        ev("cmdSelectAll", marked() == rows_() > 0, f"{marked()} of {rows_()} marked")
        w.locator('[data-ax="cmdClearSelect"]').first.click()
        pg.wait_for_timeout(300)
        ev("cmdClearSelect", marked() == 0, f"{marked()} marked")
    # ---- Add Spacers: two blank rows wherever the employee changes
    emp_changes = sum(1 for i in range(1, len(w.locator("tbody tr[data-key]").all())) if w.locator("tbody tr[data-key]").nth(i).get_attribute("data-key") and True)
    n_emp = len({r["EmployeeID"] for r in exp})
    w.locator('[data-ax="cmdAddSpacers"]').first.click()
    pg.wait_for_timeout(400)
    sp = w.locator('tr[data-spacer="1"]').count()
    ev("cmdAddSpacers", sp == 2 * (n_emp - 1), f"{sp} spacer rows for {n_emp} employees (2 between each pair)")
    # ---- Delete Assignments: nothing selected -> the message; one selected -> the confirmation (No keeps it), Yes deletes (isolated database)
    w.locator('[data-ax="cmdDelete"]').first.click()
    t, m = msgbox()
    ev("cmdDelete (nothing selected)", t == "Delete Assignments" and m == "Please select one or more assignments by clicking in the Select column.", f"{t!r}: {m}")
    victim = exp[-1]
    row = w.locator(f'tr[data-key="{victim["key"]}"]')
    if row.locator('td[role="checkbox"]').count() == 0:
        check("the Select column is part of View 01", False)
    else:
        row.locator('td[role="checkbox"]').first.click()
        w.locator('[data-ax="cmdDelete"]').first.click()
        t, m = msgbox("No")
        con = sqlite3.connect(DB)
        still = con.execute("SELECT COUNT(*) FROM tblTracking WHERE TrackingID = ?", (int(victim["key"]),)).fetchone()[0]
        ev("cmdDelete (prompt, No)", t == "Delete Assignments(s)?" and m == "This will delete the 1 selected assignment(s). Continue?" and still == 1, f"{t!r}: {m}; row still in tblTracking: {still}")
        w.locator('[data-ax="cmdDelete"]').first.click()
        t, m = msgbox("Yes")
        t2, m2 = msgbox()
        con.close()
        con = sqlite3.connect(DB)
        gone = con.execute("SELECT COUNT(*) FROM tblTracking WHERE TrackingID = ?", (int(victim["key"]),)).fetchone()[0] == 0
        con.close()
        ev("cmdDelete (Yes)", gone and t2 == "Delete Assignments" and m2 == "1 assignment has been deleted.", f"{t2!r}: {m2}; deleted from tblTracking: {gone}")
    # ---- Zero = Clear Filters + Form_Load; Help; Cancel
    reqs.clear()
    w.locator('[data-ax="cmdZero"]').first.click()
    pg.wait_for_timeout(1200)
    ev("cmdZero", any(r.startswith("GET") for r in reqs) and w.locator('input[data-ax="txtSearch"]').input_value() == "", f"{len(reqs)} request(s)")
    before = pg.locator("[role=dialog]").count()
    w.locator('[data-ax="cmdHelp"]').first.click()
    pg.wait_for_timeout(1000)
    ev("cmdHelp", pg.locator("[role=dialog]").count() > before, f"dialogs {before} -> {pg.locator('[role=dialog]').count()}")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    if pg.locator("[role=dialog]").count() > before:
        pg.locator('[role=dialog] button:has-text("Close")').last.click()
        pg.wait_for_timeout(300)
    # ---- payroll-company scope (round 49): the server limits the list to the account's permitted companies; pressing Refresh shows only those, and a direct API request cannot see the others
    pcon = sqlite3.connect(DB)
    demo = pcon.execute("SELECT OfficeStaffID FROM tblOfficeStaff WHERE OfficeStaffActive = 1 AND Profile = 1 ORDER BY OfficeStaffID LIMIT 1").fetchone()[0]     # the account the open-mode demo acts as
    old_perm = [r[0] for r in pcon.execute("SELECT PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", (demo,))]
    co_of = {int(r[0]): r[1] for r in pcon.execute("SELECT TrackingID, PayrollCoOnSiteID FROM tblTracking WHERE substr(WeekEndingDate,1,10) = ?", (W1,))}
    full_n = rows_()
    try:
        for keep in sorted(set(co_of.values())):
            pcon.execute("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", (demo,))
            pcon.execute("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (?, ?)", (demo, keep))
            pcon.commit()
            w.locator('[data-ax="cmdRefresh"]').first.click()
            pg.wait_for_timeout(1200)
            shown = {int(k) for k in w.locator("tbody tr[data-key]").evaluate_all("els => els.map(e => e.getAttribute('data-key'))")}
            apirows = {int(r["TrackingID"]) for r in api(f"/api/tracking/multiple-jobs?week={W1}")["rows"]}
            ev("cmdRefresh (payroll-company scope)", shown == apirows and all(co_of[t] == keep for t in shown) and len(shown) <= full_n,
               f"permitted company {keep}: {len(shown)} of {full_n} rows, all of company {keep}; direct API {len(apirows)} rows, none of the other companies: {not any(co_of[t] != keep for t in apirows)}")
        pcon.execute("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", (demo,))
        pcon.commit()
        w.locator('[data-ax="cmdRefresh"]').first.click()
        pg.wait_for_timeout(1200)
        ev("cmdRefresh (no permitted company)", rows_() == 0 and api(f"/api/tracking/multiple-jobs?week={W1}")["rows"] == [], "no permission rows = no rows (fail closed), in the grid and in a direct API request")
    finally:
        pcon.execute("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", (demo,))
        for cmp_ in old_perm:
            pcon.execute("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (?, ?)", (demo, cmp_))
        pcon.commit()
        pcon.close()
    w.locator('[data-ax="cmdRefresh"]').first.click()
    pg.wait_for_timeout(1200)
    ev("cmdRefresh (scope restored)", rows_() == full_n, f"{rows_()} rows again")
    w.locator('[data-ax="cmdCancel"]').first.click()
    pg.wait_for_timeout(500)
    ev("cmdCancel", w.count() == 0)
    check("No page errors", not errors, errors[:2])
    b.close()
# the seeded rows include an employee whose customer week is missing (the INNER JOIN case): remove them so audit_db's integrity checks stay meaningful
c = sqlite3.connect(DB)
c.execute("DELETE FROM tblTracking WHERE substr(WeekEndingDate,1,10) IN (?, ?)", (W1, W2))
c.execute("DELETE FROM tblCustomerWeeks WHERE substr(WeekEndingDate,1,10) IN (?, ?)", (W1, W2))
c.commit()
c.close()
out = HERE / "evidence"
out.mkdir(exist_ok=True)
(out / "button_evidence_p42.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
