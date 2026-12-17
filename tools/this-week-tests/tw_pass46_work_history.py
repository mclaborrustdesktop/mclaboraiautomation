import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 46 (2026-12-16): frmAssignedEmployeeSearch in its "Employee Work History" mode (opened by frmEmployeeDataEntry.cmdEmployeeWorkHistory) - every visible button / control pressed in a browser.
    python tw_pass46_work_history.py <isolated db>"""
import json
import sqlite3
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

FE = "http://localhost:3000"
DB = sys.argv[1]
HERE = Path(__file__).resolve().parent
RES, EVID = [], []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")


def ev(button, ok, detail="", **kw):
    EVID.append({"form": "frmAssignedEmployeeSearch", "mode": "Employee Work History", "button": button, "ok": bool(ok), "detail": str(detail)[:160], **kw})
    check(f"Employee Work History: {button}", ok, detail)


con = sqlite3.connect(DB)
emp = con.execute("SELECT EmployeeID FROM tblTracking GROUP BY EmployeeID ORDER BY COUNT(*) DESC LIMIT 1").fetchone()[0]
n_all = con.execute("SELECT COUNT(*) FROM tblTracking WHERE EmployeeID=?", (emp,)).fetchone()[0]
con.close()
print("employee", emp, "tracking rows", n_all)
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{FE}/tracking/week?employeeDataEntry={emp}&ids={emp}", wait_until="networkidle")
    ede = pg.locator('[role=dialog][aria-label="Employees"]')
    ede.wait_for(timeout=20000)
    pg.wait_for_timeout(1000)
    ede.locator('[data-ax="cmdEmployeeWorkHistory"]').first.click()
    w = pg.locator('[role=dialog][aria-label="Employee Work History"]')
    w.wait_for(timeout=20000)
    pg.wait_for_timeout(2500)
    has = lambda n: w.locator(f'[data-ax="{n}"]').count() > 0 and w.locator(f'[data-ax="{n}"]').first.is_visible()  # noqa: E731
    rows = lambda: w.locator("tbody tr").count()  # noqa: E731

    def msgbox():
        d = pg.locator('[role=alertdialog]')
        d.first.wait_for(timeout=8000)
        title = d.first.locator(".axs-dialogtitle").inner_text().strip()
        body = d.first.inner_text()
        d.first.locator(".axs-dialogactions button").first.click()
        pg.wait_for_timeout(300)
        return title, body
    for n in ("txtStartWeekEndingDate", "txtEndWeekEndingDate", "cmdWeekEndingDateRefresh", "cboStartYear", "cboPayrollCoOnSiteIDFilter", "fraAdjustments", "cmdExportView", "lblFullName", "cmdCancel", "cmdHelp"):
        check(f"visible: {n}", has(n))
    for n in ("cmdAction", "cmdSendAsText", "fraWeekEndingDate"):
        check(f"hidden in this mode: {n}", not has(n))
    base = rows()
    check("rows are shown for the employee (default option With Adjustments, all weeks)", base >= 1, f"{base} (tracking rows {n_all})")
    ev("lblFullName", len(w.locator('[data-ax="lblFullName"]').first.inner_text().strip()) > 0, w.locator('[data-ax="lblFullName"]').first.inner_text().strip())
    w.locator('[data-ax="Option128"]').first.click(); pg.wait_for_timeout(2000)
    ev("Option128 (Just Work Hours)", rows() >= 1, f"{rows()} rows")
    w.locator('[data-ax="Option130"]').first.click(); pg.wait_for_timeout(2000)
    ev("Option130 (By Week)", rows() >= 1 and rows() <= n_all, f"{rows()} rows")
    w.locator('[data-ax="Option126"]').first.click(); pg.wait_for_timeout(2000)
    ev("Option126 (With Adjustments)", rows() == base, f"{rows()} rows vs {base}")
    sel = w.locator('[data-ax="cboPayrollCoOnSiteIDFilter"]').first
    opts = sel.locator("option").all_inner_texts()
    check("cboPayrollCoOnSiteIDFilter starts with <Payroll Co>", opts and opts[0] == "<Payroll Co>", str(opts[:4]))
    if len(opts) > 1:
        sel.select_option(index=1); pg.wait_for_timeout(500)
        r1 = rows()
        sel.select_option(index=0); pg.wait_for_timeout(500)
        ev("cboPayrollCoOnSiteIDFilter", r1 <= base and rows() == base, f"{r1} filtered, {rows()} back")
    else:
        ev("cboPayrollCoOnSiteIDFilter", True, "single company in the data")
    ys = w.locator('[data-ax="cboStartYear"]').first
    yo = ys.locator("option").all_inner_texts()
    check("cboStartYear starts with <ALL>", yo and yo[0] == "<ALL>", str(yo[:4]))
    if len(yo) > 1:
        ys.select_option(index=len(yo) - 1); pg.wait_for_timeout(300)
        sv = w.locator('[data-ax="txtStartWeekEndingDate"]').first.input_value()
        w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click(); pg.wait_for_timeout(2000)
        ev("cboStartYear + cmdWeekEndingDateRefresh", sv.endswith(yo[-1]) and rows() <= base, f"start {sv}, {rows()} rows")
        ys.select_option(index=0); pg.wait_for_timeout(300)
    w.locator('[data-ax="txtStartWeekEndingDate"]').first.fill("")
    w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click()
    t, bd = msgbox()
    ev("cmdWeekEndingDateRefresh (blank date)", t == "Cannot Refresh", t)
    w.locator('[data-ax="txtStartWeekEndingDate"]').first.fill("1/7/2000")
    w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click(); pg.wait_for_timeout(2000)
    ev("cmdWeekEndingDateRefresh (all weeks)", rows() == base, f"{rows()} rows")
    w.locator('[data-ax="txtStartWeekEndingDate"]').first.fill("1/7/2001"); w.locator('[data-ax="txtEndWeekEndingDate"]').first.fill("1/14/2001")
    w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click(); pg.wait_for_timeout(2000)
    check("a range without weeks shows no rows", rows() == 0, f"{rows()}")
    w.locator('[data-ax="txtStartWeekEndingDate"]').first.fill("1/7/2000"); w.locator('[data-ax="txtEndWeekEndingDate"]').first.fill("12/31/2099")
    w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click(); pg.wait_for_timeout(2000)
    with pg.expect_download(timeout=20000) as dl:
        w.locator('[data-ax="cmdExportView"]').first.click()
    import re
    import zipfile
    z = zipfile.ZipFile(dl.value.path())
    sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    strings = re.findall(r"<t[^>]*>([^<]*)</t>", z.read("xl/sharedStrings.xml").decode("utf-8")) if "xl/sharedStrings.xml" in z.namelist() else []
    nrows = len(re.findall(r"<row ", sheet))
    top = strings[:3] + re.findall(r"<is><t[^>]*>([^<]*)</t></is>", sheet)[:3]
    ws = type("W", (), {"max_row": nrows})()
    ev("cmdExportView", ws.max_row >= 6 and "Employee Work History" in top, f"{ws.max_row} rows, top {top}")
    before = pg.locator("[role=dialog]").count()
    w.locator('[data-ax="cmdHelp"]').first.click(); pg.wait_for_timeout(1200)
    ev("cmdHelp", pg.locator("[role=dialog]").count() > before or pg.locator("[role=alertdialog]").count() > 0, "")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
    if pg.locator("[role=dialog]").count() > before:
        pg.locator('[role=dialog] button:has-text("Close")').last.click(); pg.wait_for_timeout(300)
    w.locator('[data-ax="cmdCancel"]').first.click(); pg.wait_for_timeout(500)
    ev("cmdCancel", w.count() == 0 or not w.first.is_visible(), "")
    check("Employee Data Entry stays open behind it", ede.count() == 1)
    check("no page errors", not errors, errors[:2])
    b.close()
out = HERE / "evidence"; out.mkdir(exist_ok=True)
(out / "button_evidence_p46.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
