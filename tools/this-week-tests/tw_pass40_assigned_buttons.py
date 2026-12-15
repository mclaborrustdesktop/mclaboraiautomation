import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 40 (2026-12-15): frmAssignedEmployeeSearch in its "T Sheets HL Tracking" mode (the This Week button cmdTSheetsHL), button by button, with the EXPECTED behaviour taken from the exported
Access VBA and compared with the actual website behaviour: the nine fraViewsTSheetsLinked toggles (SetFilter predicates), Select All / Clear Select, Send Live Check / No Live Check (the exact
Access messages, the tblPayrollAdjustments row and tblTracking.SendLiveCheckColor), Send As Text / Email All (validation messages), Quick Refresh / Week Ending Refresh / Refresh / Zero (a new
data request), HL Browse (cannot run on the web: stated), Clear HL, TS History.  Writes (Send Live Check) run on the isolated database only.   python tw_pass40_assigned_buttons.py <isolated db>"""
import json
import sqlite3
import sys
import urllib.request

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
DB = sys.argv[1]
RES, EVID = [], []
MODE = ["T Sheets HL Tracking"]
FORM = "frmAssignedEmployeeSearch"
DAYS = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:240]}")


def ev(button, ok, detail=""):
    lim = "(limitation)" in button                      # the website states that the Access action needs the office drives / Access itself
    base = button.split(" ")[0]                         # "cmdSendLiveCheck (nothing selected)" -> the button
    EVID.append({"form": FORM, "mode": MODE[0], "button": base, "case": button, "ok": bool(ok), "detail": str(detail)[:160], "limitation": lim})
    check(button, ok, detail)


def api(path):
    return json.loads(urllib.request.urlopen(urllib.request.Request(BE + path)).read().decode())


week = api("/api/tracking/edit-screen")["week_ending"]
rows = lambda: api(f"/api/tracking/assigned-search?mode=tsheets&start={week}&end={week}")["rows"]  # noqa: E731
none = lambda r: all(r.get(f"{d}Hours") is None for d in DAYS)  # noqa: E731
PRED = {"Toggle10": ("All Hours Not In", none), "Toggle27": ("All Hours In", lambda r: not none(r)), "Toggle11": ("All T Sheets Not In", lambda r: r["FilterID"] == 0),
        "Toggle25": ("All T Sheets In", lambda r: r["FilterID"] == -1), "Toggle39": ("All Verify Not Sent", lambda r: r["VerifySent"] is None),
        "Toggle38": ("All Verify Sent", lambda r: r["VerifySent"] is not None),
        "Toggle48": ("Co Verify Not In", lambda r: r["HLinkTimesheetCV"] is None and r["HLinkTimesheetColorCV"] is None),
        "Toggle49": ("Co Verify In", lambda r: r["HLinkTimesheetCV"] is not None or r["HLinkTimesheetColorCV"] is not None), "Toggle26": ("All", lambda r: True)}

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1920, "height": 1080}).new_page()
    errors, reqs = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("request", lambda r: reqs.append(r.method + " " + r.url) if "/api/tracking/assigned-search" in r.url else None)
    pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    pg.locator('[data-ax="cmdTSheetsHL"]').first.click()
    w = pg.locator("[role=dialog]").last
    w.wait_for(timeout=15000)
    pg.wait_for_timeout(2000)
    all_rows = rows()
    n_rows = lambda: w.locator("tbody tr[data-key]").count()  # noqa: E731

    def msgbox():
        d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
        d.wait_for(timeout=8000)
        t = d.locator(".axs-dialogbody").inner_text().strip()
        title = d.locator(".axs-dialogtitle, [class*=title]").first.inner_text().strip() if d.locator(".axs-dialogtitle, [class*=title]").count() else ""
        d.get_by_role("button", name="OK").click()
        pg.wait_for_timeout(300)
        return title, t

    # ---- the nine linked-frame toggles: the grid holds exactly the rows the VBA SetFilter keeps
    for tg, (cap, pred) in PRED.items():
        w.locator(f'[data-ax="{tg}"]').first.click()
        pg.wait_for_timeout(500)
        want = sum(1 for r in all_rows if pred(r))
        pressed = w.locator(f'[data-ax="{tg}"]').first.get_attribute("aria-pressed")
        ev(tg, n_rows() == want and pressed == "true", f"'{cap}': grid {n_rows()} rows, Access predicate keeps {want} of {len(all_rows)}; pressed={pressed}")
    # ---- Select All / Clear Select (selection is shown in the Select column)
    w.locator('[data-ax="Toggle26"]').first.click()
    pg.wait_for_timeout(400)
    total = n_rows()
    if w.locator('td[role="checkbox"]').count():
        w.locator('[data-ax="cmdSelectAll"]').first.click()
        pg.wait_for_timeout(400)
        marked = w.locator('td[role="checkbox"][aria-checked="true"]').count()
        ev("cmdSelectAll", total > 0 and marked == total, f"{marked} of {total} rows marked")
        w.locator('[data-ax="cmdClearSelect"]').first.click()
        pg.wait_for_timeout(400)
        marked = w.locator('td[role="checkbox"][aria-checked="true"]').count()
        ev("cmdClearSelect", marked == 0, f"{marked} still marked")
    else:
        check("Select column visible in this view", False)
    # ---- Send Live Check / No Live Check: nothing selected -> the exact Access messages
    w.locator('[data-ax="cmdSendLiveCheck"]').first.click()
    t, m = msgbox()
    SEND_NONE = "Please check mark the employees that you wish to send a live check to by clicking in the Select column.  Only employees without a Send Live Check check mark will be considered."
    NO_NONE = "Please check mark the employees that you wish remove sending a live check to by clicking in the Select column.  Only employees with an existing Send Live Check check mark will be considered."
    ev("cmdSendLiveCheck (nothing selected)", " ".join(m.split()) == " ".join(SEND_NONE.split()), f"{t!r}: {m[:60]}")
    w.locator('[data-ax="cmdNoLiveCheck"]').first.click()
    t, m = msgbox()
    ev("cmdNoLiveCheck (nothing selected)", " ".join(m.split()) == " ".join(NO_NONE.split()), f"{t!r}: {m[:60]}")
    # ---- with a selection: the payroll adjustment + the colour are written (isolated database), then removed again
    cand = next(r for r in all_rows if not r.get("SendLiveCheck"))
    w.locator('[data-ax="Toggle26"]').first.click()
    pg.wait_for_timeout(400)
    w.locator(f'tr[data-key="{cand["key"]}"] td[role="checkbox"]').first.click()
    pg.wait_for_timeout(300)
    con = sqlite3.connect(DB)
    adj = lambda: con.execute("SELECT COUNT(*) FROM tblPayrollAdjustments WHERE EmployeeID = ? AND PayrollAdjustmentNote = 'Send Live Check'", (cand["EmployeeID"],)).fetchone()[0]  # noqa: E731
    col = lambda: con.execute("SELECT COUNT(*) FROM tblTracking WHERE EmployeeID = ? AND AssignWeek = ? AND AssignYear = ? AND SendLiveCheckColor = 'Red'", (cand["EmployeeID"], cand["AssignWeek"], cand["AssignYear"])).fetchone()[0]  # noqa: E731
    before = (adj(), col())
    w.locator('[data-ax="cmdSendLiveCheck"]').first.click()
    t, m = msgbox()
    con.close(); con = sqlite3.connect(DB)
    ev("cmdSendLiveCheck (1 selected)", m.strip() == "Send Live Check has been set for 1 employee." and t == "Send Live Check" and adj() == before[0] + 1 and col() > 0,
       f"{t!r}: {m}; adjustments {before[0]} -> {adj()}, red tracking rows {before[1]} -> {col()}")
    w.locator(f'tr[data-key="{cand["key"]}"] td[role="checkbox"]').first.click()
    pg.wait_for_timeout(300)
    w.locator('[data-ax="cmdNoLiveCheck"]').first.click()
    t, m = msgbox()
    con.close(); con = sqlite3.connect(DB)
    ev("cmdNoLiveCheck (1 selected)", m.strip() == "Send Live Check has been removed for 1 employee." and t == "No Live Check" and adj() == before[0] and col() == before[1],
       f"{t!r}: {m}; adjustments {adj()}, red tracking rows {col()}")
    con.close()
    # ---- Send As Text / Email All: the validation messages of the VBA
    w.locator('[data-ax="cmdSendAsText"]').first.click()
    t, m = msgbox()
    ev("cmdSendAsText (no text)", m.strip() == "Please enter a text message to send." and t == "Send as Text Failed", f"{t!r}: {m}")
    for nm in ("cmdEmailAllHoursNotIn", "cmdEmailAllTSheetsNotIn"):
        w.locator(f'[data-ax="{nm}"]').first.click()
        t, m = msgbox()
        ev(nm + " (no salesperson)", m.strip() == "Please select a Salesperson." and t == "Email Salesperson", f"{t!r}: {m}")
    # ---- the refresh family requests the data again
    for nm in ("cmdQuickRefresh", "cmdWeekEndingDateRefresh", "cmdRefresh", "cmdZero"):
        reqs.clear()
        w.locator(f'[data-ax="{nm}"]').first.click()
        pg.wait_for_timeout(1500)
        ev(nm, any(r.startswith("GET") for r in reqs), f"requests: {len(reqs)}")
    # ---- HL Browse cannot run on the web (OpenSaveFile on the office drives): stated, not silently ignored
    w.locator('[data-ax="cmdHLinkTimesheetBrowse"]').first.click()
    t, m = msgbox()
    ev("cmdHLinkTimesheetBrowse (limitation)", "done from Microsoft Access" in m, m[:90])
    # ---- Clear HL without the cursor on an HL / HL CV cell: the exact Access prompt and title
    w.locator('[data-ax="cmdClearHL"]').first.click()
    t, m = msgbox()
    ev("cmdClearHL (no HL cell)", t == "Clear Hyperlink" and m == "Please place your cursor on the HL or HL CV field that you would like to clear.", f"{t!r}: {m}")
    # ---- TS History: opens frmEmployeeTimesheetHistory for the current record - a form on the office drives that the website cannot open: stated
    w.locator("tbody tr[data-key]").first.locator("td").nth(3).click()
    w.locator('[data-ax="cmdTSHistory"]').first.click()
    t, m = msgbox()
    ev("cmdTSHistory (limitation)", "frmEmployeeTimesheetHistory" in m, m[:100])
    # ---- close the timesheet window, open "Job App Problems" (cmdJobAppProblems): Last / This / Next Week = fraWeekEndingDate_AfterUpdate
    w.locator('[data-ax="cmdCancel"]').first.click()
    pg.wait_for_timeout(500)
    MODE[0] = "Job App Problems"
    pg.locator('[data-ax="cmdJobAppProblems"]').first.click()
    w = pg.locator("[role=dialog]").last
    w.wait_for(timeout=15000)
    pg.wait_for_timeout(2000)
    ja = api("/api/tracking/assigned-search?mode=job_app")
    jrows = ja["rows"]
    from datetime import date, timedelta
    tw = date.fromisoformat(ja["this_week"])
    for tg, delta, cap in (("Toggle20", -7, "Last Week"), ("Toggle21", 0, "This Week"), ("Toggle22", 7, "Next Week")):
        we = (tw + timedelta(days=delta)).isoformat()
        w.locator(f'[data-ax="{tg}"]').first.click()
        pg.wait_for_timeout(500)
        want = sum(1 for r in jrows if int(r.get("FilterID") or 0) not in (7, 15) and str(r["WeekEndingDate"])[:10] == we)
        got = w.locator("tbody tr[data-key]").count()
        ev(tg, got == want and w.locator(f'[data-ax="{tg}"]').first.get_attribute("aria-pressed") == "true", f"'{cap}' {we}: grid {got} rows, Access filter 'Nz(FilterID,0) Not In(7,15) AND WeekEndingDate=...' keeps {want} of {len(jrows)}")
    reqs.clear()
    w.locator('[data-ax="cmdRefresh"]').first.click()
    pg.wait_for_timeout(1500)
    ev("cmdRefresh (Job App Problems)", any(r.startswith("GET") for r in reqs), f"requests: {len(reqs)}")
    check("No page errors", not errors, errors[:2])
    b.close()
import pathlib

out = pathlib.Path(__file__).resolve().parent / "evidence"
out.mkdir(exist_ok=True)
(out / "button_evidence_p40.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
