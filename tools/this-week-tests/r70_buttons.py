"""Round 70: the This Week buttons, toggles and double-clicks that no earlier suite names, each against the Access behaviour
(the exported VBA) and, where Access reads data, the Access copy's own rows (read-only through DAO). Nothing that writes or sends
is pressed: every Send-as-Text check stops at Access's validation message (no text / nothing selected).

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r70_buttons.py <key dir> <access copy> <ref runner .ps1> [customer] [yyyy-mm-dd]
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS, COPY, RUNNER = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
CUST = sys.argv[4] if len(sys.argv) > 4 else "The Ryan Company"
WEEK = sys.argv[5] if len(sys.argv) > 5 else "2026-12-04"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
passes, fails = [], []


def check(ok, msg, detail=""):
    (passes if ok else fails).append(msg)
    print(("PASS " if ok else "FAIL ") + msg + (f"  [{detail}]" if detail and not ok else ""), flush=True)


def access(queries):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(queries, f)
        qf = f.name
    try:
        p = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", RUNNER, "-Copy", COPY, "-QueryFile", qf], capture_output=True, timeout=600)
    finally:
        os.unlink(qf)
    raw = json.loads(p.stdout.decode("utf-8-sig"))
    out = {}
    for k, rows in raw.items():
        if rows and rows[0] and rows[0][0] == "__error__":
            raise SystemExit(f"Access query {k} failed: {rows[0][1][:300]}")
        out[k] = [dict(zip(rows[0], r)) for r in rows[1:]]
    return out


def main():
    A = access({
        "sm": "SELECT tblPullDownSalesman.PullDownSalesmanID AS id FROM tblPullDownSalesman WHERE tblPullDownSalesman.PullDownSalesmanActive=True "
              "ORDER BY tblPullDownSalesman.PullDownSalesmanSort, tblPullDownSalesman.PullDownSalesmanFName, tblPullDownSalesman.PullDownSalesmanLName",
        "ra": "SELECT tblPullDownReferralAgenciesLocal.PullDownReferralAgencyID AS id FROM tblPullDownReferralAgenciesLocal "
              "WHERE tblPullDownReferralAgenciesLocal.PullDownReferralAgencyTextMsgAddress Is Not Null AND tblPullDownReferralAgenciesLocal.PullDownReferralAgencyActive=True",
        "sel": "SELECT ColumnName, ColumnLabel, COrder, CHidden FROM tblDatasheetColumnInfo WHERE FormName='frmTrackingEditHolding' AND ViewName='Select Employee'",
    })
    # round 71: the headings are the captions of the controls' own labels - RestoreDatasheetColumnInfo never applies ColumnLabel
    # (the label captions come from the Access export via tools/access-export/build_holding_design.py; r70_views checks them against the inventory)
    _d = (Path(__file__).resolve().parents[2] / "frontend/src/app/tracking/week/holding-design.ts").read_text(encoding="utf-8")
    caps = json.loads(_d.split("export const HOLDING_CAPTIONS: Record<string, string> = ", 1)[1].rsplit(";", 1)[0])
    sel_caps = [(caps.get(r["ColumnName"]) or r["ColumnLabel"] or "").strip() for r in sorted(A["sel"], key=lambda r: r["COrder"] or 0) if not r["CHidden"]]
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        ctx = br.new_context(viewport={"width": 1920, "height": 1080})
        pg = ctx.new_page()
        pg.goto(f"{FE}/login", wait_until="networkidle"); pg.locator("#site-password").fill(PW); pg.get_by_role("button", name="Enter").click(); pg.wait_for_timeout(3000)
        tok = pg.evaluate("() => window.localStorage.getItem('mclabor.token')")
        H = {"Authorization": f"Bearer {tok}"}
        api = lambda path: ctx.request.get(BE + path, headers=H, timeout=120000).json()  # noqa: E731

        def open_week(with_customer=True):
            pg.goto(f"{FE}/tracking/week?week={WEEK}", wait_until="networkidle"); pg.wait_for_timeout(3000)
            if pg.locator("[role=alertdialog]").count():
                pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
            if with_customer:
                pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUST); pg.wait_for_timeout(6000)

        def msgbox():
            dlg = pg.locator("[role=alertdialog]")
            dlg.first.wait_for(timeout=8000)
            t = " ".join(dlg.first.inner_text().split())
            dlg.locator("button").first.click(); pg.wait_for_timeout(300)
            return t

        def tab(name):
            pg.locator(".axh-tab", has_text=re.compile(rf"^\s*{re.escape(name)}\s*$")).first.click(); pg.wait_for_timeout(1200)

        def heads():
            return [t.replace("▾", "").strip() for t in pg.locator("table.wk-sheet thead th").all_inner_texts()][1:]

        def colcell(row, ctl):
            """The body cell under the header whose data-col is the Access control (the selector column is the first <th> and <td>)."""
            idx = pg.evaluate("(c) => [...document.querySelectorAll('table.wk-sheet thead th')].findIndex(t => t.getAttribute('data-col') === c)", ctl)
            return row.locator("td").nth(idx) if idx >= 0 else None

        def refused(m):
            return "search-only" in m

        def ax(n):
            return pg.locator(f'[data-ax="{n}"]').first

        # ---- the three Show check boxes start cleared (Form_Load / txtAssignDate_AfterUpdate: chkShowRates/Cell/HoursTimesheet = False)
        open_week()
        tab("Schedule/Timesheet")
        for n in ("chkShowRates", "chkShowCell", "chkShowHoursTimesheet"):
            el = pg.locator(f'input[data-ax="{n}"], input[aria-label="{n}"]').first
            check(el.count() > 0 and not el.is_checked(), f"{n}: cleared when This Week opens (= False)")
        # ---- fraCustomersSalesmen (Option375 customers / Option377 salesmen) swaps the grids and buttons
        pg.locator('input[data-ax="Option377"], input[aria-label="Option377"]').first.click(); pg.wait_for_timeout(800)
        vis = lambda n: ax(n).count() > 0 and ax(n).is_visible()  # noqa: E731
        check(vis("sfrTrackingEditSalesmanSchedule") and vis("cmdSelectAllTrackingEditSalesmanSchedule") and vis("cmdClearAllTrackingEditSalesmanSchedule")
              and not vis("sfrTrackingEditCustomerContactsSchedule") and not vis("cmdSelectEmployeesSchedule"),
              "fraCustomersSalesmen / Option377: Salesmen shows the salesman grid and its Select All / Clear All, hides the contacts and Select Employees")
        pg.locator('input[data-ax="Option375"], input[aria-label="Option375"]').first.click(); pg.wait_for_timeout(800)
        check(vis("sfrTrackingEditCustomerContactsSchedule") and vis("cmdSelectEmployeesSchedule") and not vis("sfrTrackingEditSalesmanSchedule")
              and not vis("cmdSelectAllTrackingEditSalesmanSchedule"), "fraCustomersSalesmen / Option375: Customers shows the contacts and Select Employees, hides the salesman grid")
        # ---- the four Select buttons apply the 'Select Employee' view (cboViewName = "Select Employee": cboViewName_AfterUpdate)
        for t_, n in (("Employees", "cmdSelect"), ("Schedule/Timesheet", "cmdSelectEmployeesSchedule"), ("Verify Hours", "cmdSelectVHours"), ("Admin", "cmdSelectTrackingExport")):
            open_week()
            tab(t_)
            if not vis(n):
                check(False, f"{n} [{t_}]: on its Access tab")
                continue
            ax(n).click(); pg.wait_for_timeout(3000)
            got = heads()
            check(got == sel_caps, f"{n} [{t_}]: applies the Access 'Select Employee' view ({len(sel_caps)} columns, captions and order)", f"web {len(got)}")
            if n == "cmdSelectVHours":
                check(vis("cmdSelectAll"), "cmdSelectVHours: shows cmdSelectAll (Me.cmdSelectAll.Visible = True)")
                ax("cmdSelectAll").click(); pg.wait_for_timeout(800)
                rows = pg.locator("tr.wk-datarow")
                marked = sum(1 for i in range(rows.count()) if (rows.nth(i).locator('td[aria-label="Select (X)"]').count() and rows.nth(i).locator('td[aria-label="Select (X)"]').first.get_attribute("aria-checked") == "true"))
                firsts = sum(1 for i in range(rows.count()) if colcell(rows.nth(i), "txtEmFirstName") is not None and colcell(rows.nth(i), "txtEmFirstName").inner_text().strip())
                check(rows.count() > 0 and marked == max(firsts, 1) if firsts else marked == rows.count(),
                      "cmdSelectAll: marks every assignment that has a first name (ActionSelect='X' WHERE EmFirstName Is Not Null)", f"{marked} of {rows.count()}")
        # ---- Send as Text (Employees tab): Access's two validation messages, nothing is sent
        open_week()
        tab("Employees")
        if vis("cmdSendAsText"):
            pg.locator('[data-ax="txtSendAsText"]').first.fill("")
            ax("cmdSendAsText").click()
            m = msgbox()
            check("Send as Text Failed" in m and "Please enter a text message to send." in m, "cmdSendAsText: no text -> 'Please enter a text message to send.'", m[:80])
            pg.locator('[data-ax="txtSendAsText"]').first.fill("r70 validation only")
            ax("cmdSendAsText").click()
            m = msgbox()
            check("Please select some employees using the Select column." in m and "Each employee must have a text address." in m,
                  "cmdSendAsText: text but nobody selected -> 'Please select some employees using the Select column. Each employee must have a text address.'", m[:80])
            pg.locator('[data-ax="txtSendAsText"]').first.fill("")
        # ---- Salesmen tab: the list = qryTrackingEditSalesman_Append (active, ORDER BY Sort, first, last); Select All / Clear All; Send as Text validation
        tab("Salesmen")
        web_sm = [s["id"] for s in api("/api/tracking/salesmen")]
        check(web_sm == [r["id"] for r in A["sm"]], f"sfrTrackingEditSalesman: the same {len(A['sm'])} salesmen in the Access order", f"web {len(web_sm)}")
        grid = ax("sfrTrackingEditSalesman")
        cnt = lambda g: sum(1 for c in g.locator("td[role=checkbox]").all() if c.get_attribute("aria-checked") == "true")  # noqa: E731
        ax("cmdSelectAllTrackingEditSalesman").click(); pg.wait_for_timeout(500)
        check(cnt(grid) == len(web_sm) > 0, "cmdSelectAllTrackingEditSalesman: every salesman marked X", f"{cnt(grid)} of {len(web_sm)}")
        ax("cmdClearAllTrackingEditSalesman").click(); pg.wait_for_timeout(500)
        check(cnt(grid) == 0, "cmdClearAllTrackingEditSalesman: no salesman marked (ActionSelect = Null)", f"{cnt(grid)}")
        if vis("cmdSendAsTextSalesmen"):
            pg.locator('[data-ax="txtSendAsTextSalesmen"]').first.fill("")
            ax("cmdSendAsTextSalesmen").click()
            m = msgbox()
            check("Please enter a text message to send." in m, "cmdSendAsTextSalesmen: no text -> 'Please enter a text message to send.'", m[:80])
            pg.locator('[data-ax="txtSendAsTextSalesmen"]').first.fill("r70 validation only")
            ax("cmdSendAsTextSalesmen").click()
            m = msgbox()
            check("Please select some salesmen using the Select column." in m and "Text Directions Failed" in m, "cmdSendAsTextSalesmen: nobody selected -> Access's 'Text Directions Failed' message", m[:80])
            pg.locator('[data-ax="txtSendAsTextSalesmen"]').first.fill("")
        # ---- Referral Agencies tab: the list = qryTrackingEditReferralAgencies_Append; Select All / Clear All; Send as Text validation
        tab("Referral Agencies")
        ra = api("/api/tracking/referral-agencies")
        ra = ra.get("rows", ra.get("agencies", [])) if isinstance(ra, dict) else ra
        web_ra = [r.get("id", r.get("PullDownReferralAgencyID")) for r in ra]
        check(sorted(web_ra) == sorted(r["id"] for r in A["ra"]), f"sfrTrackingEditReferralAgencies: the same {len(A['ra'])} agencies (active, with a text address)", f"web {len(web_ra)}")
        g2 = ax("sfrTrackingEditReferralAgencies")
        ax("cmdSelectAllReferralAgencies").click(); pg.wait_for_timeout(500)
        check(cnt(g2) == len(web_ra) > 0, "cmdSelectAllReferralAgencies: every agency marked X", f"{cnt(g2)} of {len(web_ra)}")
        ax("cmdClearAllReferralAgencies").click(); pg.wait_for_timeout(500)
        check(cnt(g2) == 0, "cmdClearAllReferralAgencies: no agency marked", f"{cnt(g2)}")
        if vis("cmdSendAsTextReferralAgencies"):
            pg.locator('[data-ax="txtSendAsTextReferralAgencies"]').first.fill("")
            ax("cmdSendAsTextReferralAgencies").click()
            m = msgbox()
            check("Please enter a text message to send." in m, "cmdSendAsTextReferralAgencies: no text -> 'Please enter a text message to send.'", m[:80])
            pg.locator('[data-ax="txtSendAsTextReferralAgencies"]').first.fill("r70 validation only")
            ax("cmdSendAsTextReferralAgencies").click()
            m = msgbox()
            check("Please select some referral agencies using the Select column." in m, "cmdSendAsTextReferralAgencies: nobody selected -> Access's message", m[:80])
            pg.locator('[data-ax="txtSendAsTextReferralAgencies"]').first.fill("")
        # ---- the double-clicks and the open-a-record buttons: Access opens the record's own form over This Week
        open_week()
        cust_id = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.input_value()
        one = api(f"/api/tracking/edit-screen?week={WEEK}&customer_id={cust_id}")
        r0 = next((r for r in one["rows"] if r.get("first")), None)
        def window(label):
            w = pg.locator(f'[role=dialog][aria-label="{label}"]')
            return w.last if w.count() else None

        def close_window(label):
            w = window(label)
            if w is not None:
                w.locator('button[aria-label="Close"], button:has-text("Close")').first.click(); pg.wait_for_timeout(500)

        if r0:
            k = next(i for i, r in enumerate(x for x in one["rows"] if x.get("tracking_id")) if r is r0)
            cell = colcell(pg.locator("tr.wk-datarow").nth(k), "txtEmFirstName")
            cell.dblclick(); pg.wait_for_timeout(3000)
            w = window("Employees")
            shown_last = w.locator('[data-ax="txtEmLastName"]').first.evaluate("e => (e.value !== undefined ? e.value : e.innerText) || ''").strip() if w is not None and w.locator('[data-ax="txtEmLastName"]').count() else None
            check(w is not None and shown_last == (r0.get("last") or "").strip(), "txtEmFirstName_DblClick: opens that assignment's employee (cboEmployeeSearchDropDown = EmployeeID)")
            check(w is not None and "/tracking/week" in pg.url, "txtEmFirstName_DblClick: opens frmEmployeeDataEntry over This Week (Access keeps This Week open behind it)", pg.url.replace(FE, ""))
            close_window("Employees")
        hdr = pg.locator("td.wk-jobhdr").first
        if hdr.count():
            pid = next((r.get("project_id") for r in one["rows"] if r.get("project_id")), None)
            hdr.dblclick(); pg.wait_for_timeout(3000)
            w = window("Project Data Entry")
            check(w is not None and w.get_attribute("data-record-id") == str(pid), "txtJob_DblClick: opens the job (frmProjectDataEntry with the customer and job)")
            check(w is not None and "/tracking/week" in pg.url, "txtJob_DblClick: the job opens over This Week (Access keeps This Week open behind it)", pg.url.replace(FE, ""))
            close_window("Project Data Entry")
        ax("cmdAssignedCustomer").click(); pg.wait_for_timeout(3000)
        w = window("Customer Data Entry")
        check(w is not None and w.get_attribute("data-record-id") == str(cust_id), "cmdAssignedCustomer_Click: opens the assigned customer (frmCustomerDataEntry)")
        check(w is not None and "/tracking/week" in pg.url, "cmdAssignedCustomer_Click: the customer opens over This Week (Access keeps This Week open)", pg.url.replace(FE, ""))
        close_window("Customer Data Entry")
        open_week(with_customer=False)
        ax("cmdAssignedCustomer").click(); pg.wait_for_timeout(1500)
        check(window("Customer Data Entry") is None and not pg.locator("[role=alertdialog]").count(), "cmdAssignedCustomer_Click: with no customer nothing happens (If Not IsNull(txtCustomerID))")
        ax("cmdAssignedJob").click(); pg.wait_for_timeout(1500)
        check(window("Project Data Entry") is None and not pg.locator("[role=alertdialog]").count(), "cmdAssignedJob_Click: with no job nothing happens (If Not IsNull(cboProjectSelectDropDown))")
        open_week()
        jo = pg.locator('select[data-ax="cboProjectSelectDropDown"] option').evaluate_all("os => os.map(o => o.value).filter(v => v)")
        if jo:
            pg.locator('select[data-ax="cboProjectSelectDropDown"]').first.select_option(value=jo[0]); pg.wait_for_timeout(3000)
            ax("cmdAssignedJob").click(); pg.wait_for_timeout(3000)
            w = window("Project Data Entry")
            check(w is not None and w.get_attribute("data-record-id") == str(jo[0]), "cmdAssignedJob_Click: opens the chosen job (frmProjectDataEntry ProjectID=)")
            check(w is not None and "/tracking/week" in pg.url, "cmdAssignedJob_Click: the job opens over This Week (Access keeps This Week open)", pg.url.replace(FE, ""))
            close_window("Project Data Entry")
        open_week()
        ax("cmdNewJobApp").click(); pg.wait_for_timeout(3000)
        w = window("Employee Data Entry")
        check(w is not None and w.get_attribute("data-record-window") == "newjobapp", "cmdNewJobApp_Click: opens Employee Data Entry for a new job application")
        check(w is not None and "/tracking/week" in pg.url, "cmdNewJobApp_Click: Employee Data Entry opens over This Week (Access keeps This Week open)", pg.url.replace(FE, ""))
        br.close()
    print(f"{len(passes)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
