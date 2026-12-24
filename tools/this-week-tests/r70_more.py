"""Round 70: the remaining This Week behaviours against the exported VBA and the Access copy (read-only, nothing that writes or sends):
fraViewName (the four view toggles), tabMain_Change (selections cleared and Schedule reset on entering a tab), txtActionSelect_Click
(Salesmen / Referral Agencies / Customer Contacts), txtCustomerContactNotes_DblClick, txtEmployeeNotesHistory_Click,
txtHLinkTimesheet / txtHLinkTimesheetCV double-click, the Customer Note and Invoice Note boxes. Prints control names only.

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r70_more.py <key dir> <access copy> <ref runner .ps1> [customer] [yyyy-mm-dd]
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
    A = access({"v": "SELECT ViewName, ColumnName, COrder, CHidden FROM tblDatasheetColumnInfo WHERE FormName='frmTrackingEditHolding' AND ViewName In ('01 Tracking','02 Hours','03 Benefits','05 Hours 2')"})
    want = {}
    for v in ("01 Tracking", "02 Hours", "03 Benefits", "05 Hours 2"):
        want[v] = [r["ColumnName"] for r in sorted([r for r in A["v"] if r["ViewName"] == v], key=lambda r: r["COrder"] or 0) if not r["CHidden"]]
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        ctx = br.new_context(viewport={"width": 1920, "height": 1080})
        pg = ctx.new_page()
        pg.goto(f"{FE}/login", wait_until="networkidle"); pg.locator("#site-password").fill(PW); pg.get_by_role("button", name="Enter").click(); pg.wait_for_timeout(3000)
        tok = pg.evaluate("() => window.localStorage.getItem('mclabor.token')")
        H = {"Authorization": f"Bearer {tok}"}
        api = lambda path: ctx.request.get(BE + path, headers=H, timeout=120000).json()  # noqa: E731
        pg.goto(f"{FE}/tracking/week?week={WEEK}", wait_until="networkidle"); pg.wait_for_timeout(3000)
        if pg.locator("[role=alertdialog]").count():
            pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
        pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUST); pg.wait_for_timeout(6000)
        cust_id = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.input_value()
        one = api(f"/api/tracking/edit-screen?week={WEEK}&customer_id={cust_id}")
        ax = lambda n: pg.locator(f'[data-ax="{n}"]').first  # noqa: E731
        vis = lambda n: ax(n).count() > 0 and ax(n).is_visible()  # noqa: E731
        cols = lambda: [c for c in pg.evaluate("() => [...document.querySelectorAll('table.wk-sheet thead th')].map(t => t.getAttribute('data-col'))") if c]  # noqa: E731

        def clear_dialogs():
            for _ in range(4):
                if pg.locator("[role=alertdialog]").count():
                    pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
                elif pg.locator('[role=dialog] button:has-text("Close")').count():
                    pg.locator('[role=dialog] button:has-text("Close")').last.click(); pg.wait_for_timeout(400)
                elif pg.locator(".axs-overlay").count():
                    pg.locator(".axs-overlay").last.click(position={"x": 3, "y": 3}); pg.wait_for_timeout(400)   # the backdrop closes the window
                elif pg.locator("[role=dialog]").count():
                    pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
                else:
                    return

        def tab(name):
            clear_dialogs()
            top = pg.evaluate("""(n) => { const t = [...document.querySelectorAll('.axh-tab')].find(x => x.innerText.trim() === n); if (!t) return 'no tab';
                const r = t.getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                return e === t ? '' : (e ? e.tagName + '.' + (e.className || '') + ' role=' + (e.getAttribute('role') || '') + ' aria=' + (e.getAttribute('aria-label') || '') : 'none'); }""", name)
            if top:
                print(f"note: the {name} tab is covered by {top[:160]}", flush=True)
                pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
            pg.locator(".axh-tab", has_text=re.compile(rf"^\s*{re.escape(name)}\s*$")).first.click(); pg.wait_for_timeout(1500)

        def marks(grid):
            return sum(1 for c in ax(grid).locator("td[role=checkbox]").all() if c.get_attribute("aria-checked") == "true")

        # ---- fraViewName_AfterUpdate: the four toggles apply 01 / 02 / 03 / 05 and hide cmdSelectAll
        tab("Verify Hours"); ax("cmdSelectVHours").click(); pg.wait_for_timeout(2500)
        for tg, v in (("tglTracking", "01 Tracking"), ("tglHours", "02 Hours"), ("tblBenefits", "03 Benefits"), ("tglHours2", "05 Hours 2")):
            pg.locator(f'[data-ax="{tg}"], input[aria-label="{tg}"]').first.click(); pg.wait_for_timeout(2500)
            got = cols()
            check(got == want[v], f"fraViewName_AfterUpdate / {tg}: applies '{v}' ({len(want[v])} columns in the saved order)", f"web {len(got)}")
        check(not vis("cmdSelectAll"), "fraViewName_AfterUpdate: hides cmdSelectAll (Me.cmdSelectAll.Visible = False)")
        # ---- txtActionSelect_Click: a click marks X, a second click clears it (Salesmen, Referral Agencies, Customer Contacts)
        for t_, grid in (("Salesmen", "sfrTrackingEditSalesman"), ("Referral Agencies", "sfrTrackingEditReferralAgencies"), ("Invoice", "sfrTrackingEditCustomerContacts")):
            tab(t_)
            cells = ax(grid).locator("td[role=checkbox]")
            if not cells.count():
                check(False, f"txtActionSelect_Click [{grid}]: a Select cell to click", "the grid has no rows")
                continue
            cells.first.click(); pg.wait_for_timeout(300)
            on = cells.first.get_attribute("aria-checked") == "true" and cells.first.inner_text().strip() == "X"
            cells.first.click(); pg.wait_for_timeout(300)
            off = cells.first.get_attribute("aria-checked") != "true" and cells.first.inner_text().strip() == ""
            check(on and off, f"txtActionSelect_Click [{grid}]: a click sets X, a second click clears it (IsNull -> 'X' else Null)")
        # ---- tabMain_Change: entering Salesmen / Referral Agencies / Invoice clears their selections; Schedule resets its options
        for t_, grid, sel in (("Salesmen", "sfrTrackingEditSalesman", "cmdSelectAllTrackingEditSalesman"), ("Referral Agencies", "sfrTrackingEditReferralAgencies", "cmdSelectAllReferralAgencies")):
            tab(t_); ax(sel).click(); pg.wait_for_timeout(400)
            n0 = marks(grid)
            tab("Job Info"); tab(t_)
            check(n0 > 0 and marks(grid) == 0, f"tabMain_Change [{t_}]: entering the tab clears the selections (ActionSelect = Null)", f"{n0} -> {marks(grid)}")
        tab("Invoice")
        cc = ax("sfrTrackingEditCustomerContacts").locator("td[role=checkbox]")
        if cc.count():
            cc.first.click(); pg.wait_for_timeout(300)
            tab("Job Info"); tab("Invoice")
            check(marks("sfrTrackingEditCustomerContacts") == 0, "tabMain_Change [Invoice]: entering the tab clears the contact selections")
        tab("Schedule/Timesheet")
        pg.locator('input[data-ax="Option377"], input[aria-label="Option377"]').first.click()
        for n in ("chkShowRates", "chkShowCell", "chkShowHoursTimesheet"):
            el = pg.locator(f'input[data-ax="{n}"], input[aria-label="{n}"]').first
            if not el.is_checked():
                el.click()
        pg.wait_for_timeout(300)
        tab("Job Info"); tab("Schedule/Timesheet")
        reset = all(not pg.locator(f'input[data-ax="{n}"], input[aria-label="{n}"]').first.is_checked() for n in ("chkShowRates", "chkShowCell", "chkShowHoursTimesheet"))
        check(reset, "tabMain_Change [Schedule/Timesheet]: chkShowRates / chkShowCell / chkShowHoursTimesheet are cleared on entering the tab")
        check(pg.locator('input[data-ax="Option375"], input[aria-label="Option375"]').first.is_checked(), "tabMain_Change [Schedule/Timesheet]: fraCustomersSalesmen goes back to Customers (= 1)")
        tab("Verify Hours"); ax("cmdSelectVHours").click(); pg.wait_for_timeout(2500)
        tab("Job Info"); tab("Schedule/Timesheet"); pg.wait_for_timeout(2000)
        check(cols() == want["01 Tracking"], "tabMain_Change [Schedule/Timesheet]: the default view '01 Tracking' is applied (mstrcDefaultView)", f"{len(cols())} columns")
        # ---- txtCustomerContactNotes_DblClick: OpenEditText ... "Notes"
        tab("Invoice")
        notes = ax("sfrTrackingEditCustomerContacts").locator("tbody tr td:nth-child(4)")
        if notes.count():
            notes.first.dblclick(); pg.wait_for_timeout(600)
            dlg = pg.locator("[role=alertdialog], [role=dialog]").last
            check(dlg.count() > 0 and "Notes" in dlg.inner_text(), "txtCustomerContactNotes_DblClick: opens the contact's notes in a 'Notes' box (OpenEditText)")
            if pg.locator("[role=alertdialog]").count():
                pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
        # ---- txtEmployeeNotesHistory_Click: frmEmployeeNotesEdit for that employee
        tab("Job Info"); pg.locator('[data-ax="tglTracking"], input[aria-label="tglTracking"]').first.click(); pg.wait_for_timeout(2500)
        btn = pg.locator("table.wk-sheet button.wk-linkbtn", has_text="Notes").first
        if btn.count():
            before = pg.locator("[role=dialog], .axs-overlay").count()
            btn.click(); pg.wait_for_timeout(2500)
            check(pg.locator("[role=dialog], .axs-overlay").count() > before, "txtEmployeeNotesHistory_Click: opens the employee's notes (frmEmployeeNotesEdit)")
            clear_dialogs()
            close = pg.locator('[role=dialog] button:has-text("Close")')
            if close.count():
                close.last.click(); pg.wait_for_timeout(500)
        else:
            check(False, "txtEmployeeNotesHistory_Click: the Notes column is shown in 01 Tracking")
        # ---- txtHLinkTimesheet / txtHLinkTimesheetCV: FollowHyperlink -> the stored copy of the file
        for key, name in (("HLinkTimesheet", "txtHLinkTimesheet_DblClick"), ("HLinkTimesheetCV", "txtHLinkTimesheetCV_DblClick")):
            clear_dialogs()
            found = None
            for c in api(f"/api/tracking/edit-screen?week={WEEK}")["assigned_customers"]:
                o = api(f"/api/tracking/edit-screen?week={WEEK}&customer_id={c['CustomerID']}")
                if any((r.get("extra") or {}).get(key) for r in o["rows"] if r.get("tracking_id")):
                    found = (c["CustomerID"], o)
                    break
            if found is None:
                check(False, f"{name}: a row with a {key} link this week", "no assignment this week has the link")
                continue
            pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(found[0])); pg.wait_for_timeout(6000)
            tab("Job Info")
            pg.locator('[data-ax="tglTracking"], input[aria-label="tglTracking"]').first.click(); pg.wait_for_timeout(2500)
            rows = [r for r in found[1]["rows"] if r.get("tracking_id")]
            k = next((i for i, r in enumerate(rows) if (r.get("extra") or {}).get(key)), None)
            idx = -1
            for tg in ("tglTracking", "tglHours", "tglHours2", "tblBenefits"):
                pg.locator(f'[data-ax="{tg}"], input[aria-label="{tg}"]').first.click(); pg.wait_for_timeout(2500)
                idx = pg.evaluate("(c) => [...document.querySelectorAll('table.wk-sheet thead th')].findIndex(t => t.getAttribute('data-col') === c)", "txt" + key)
                if idx >= 0:
                    break
            if k is None or idx < 0:
                check(False, f"{name}: a row with a {key} link in one of the four saved views", "no such row or column for this customer / week")
                continue
            cell = pg.locator("tr.wk-datarow").nth(k).locator("td").nth(idx)
            try:
                with ctx.expect_page(timeout=8000) as newp:
                    cell.dblclick()
                check(newp.value.url.startswith("blob:"), f"{name}: opens the stored copy of the linked file")
                newp.value.close()
            except Exception:
                m = pg.locator("[role=alertdialog]")
                text = " ".join(m.first.inner_text().split()) if m.count() else ""
                kind = "not uploaded" if re.search(r"not (been )?uploaded|not on file|not on the website|no copy|not found", text, re.I) else "other"
                check(False, f"{name}: opens the stored copy of the linked file", f"no file opened; message kind: {kind}")
                if m.count():
                    m.locator("button").first.click(); pg.wait_for_timeout(300)
        # ---- sfrTrackingEditCustomerNote / sfrTrackingEditInvoiceNote: the customer's own notes (tblCustomer.CustomerNote / InvoiceNote)
        clear_dialogs()
        pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(cust_id)); pg.wait_for_timeout(6000)
        AC = access({"c": f"SELECT CustomerNote, InvoiceNote FROM tblCustomer WHERE CustomerID={int(cust_id)}"})["c"][0]
        info = one["customer_info"]
        norm = lambda s: re.sub(r"<[^>]+>|&nbsp;|\s+", " ", s or "").strip()  # noqa: E731
        check(norm(AC["CustomerNote"]) == norm(info.get("customer_note")), "txtCustomerNote: the Customer Note equals tblCustomer.CustomerNote")
        check(norm(AC["InvoiceNote"]) == norm(info.get("invoice_note")), "txtInvoiceNote: the Invoice Note equals tblCustomer.InvoiceNote")
        tab("Job Info")
        check(bool(ax("sfrTrackingEditCustomerNote").inner_text().strip()) == bool(norm(AC["CustomerNote"])), "txtCustomerNote: the box shows the note when Access has one")
        tab("Invoice")
        check(bool(ax("sfrTrackingEditInvoiceNote").inner_text().strip()) == bool(norm(AC["InvoiceNote"])), "txtInvoiceNote: the box shows the note when Access has one")
        cw = one.get("customer_week") or {}
        cwa = access({"w": f"SELECT InvoiceSentTimestamp, ReadyToInvoiceTimestamp FROM tblCustomerWeeks WHERE CustomerID={int(cust_id)} AND AssignWeek=49 AND AssignYear=2026"})["w"]
        cwa = cwa[0] if cwa else {}
        check(str(cwa.get("InvoiceSentTimestamp") or "")[:16].replace("T", " ") == str(cw.get("sent_ts") or "")[:16].replace("T", " "), "txtInvoiceSentTimestamp: equals tblCustomerWeeks.InvoiceSentTimestamp")
        check(str(cwa.get("ReadyToInvoiceTimestamp") or "")[:16].replace("T", " ") == str(cw.get("ready_ts") or "")[:16].replace("T", " "), "txtReadyToInvoiceTimestamp: equals tblCustomerWeeks.ReadyToInvoiceTimestamp")
        # ---- cboSearch: the Access row source for the shared default user (the UNION adds the permission-only entries), and the six permission-only functions
        sid = access({"s": "SELECT OfficeStaffID FROM tblOfficeStaff WHERE Initials='RMV'"})["s"][0]["OfficeStaffID"]
        excl = "'PPP Loans', 'D&B', 'Hold', 'Research', 'Deleted', 'Health Care Employees', '[Sub Div 1] Recruit Employee Search', '[Sub Div 3] Hold Employee Search', '[Sub Div 2] Research Employee Search', 'Spare 1', 'Spare 2', 'Spare 3', 'Health Care Customers', 'Permits Search'"
        AS = access({"m": "SELECT tblPullDownTrackingReports.PullDownTrackingReport AS r, tblPullDownTrackingReports.PullDownTrackingReportSort AS s FROM tblPullDownTrackingReports "
                          f"WHERE tblPullDownTrackingReports.PullDownTrackingReport Not In ({excl}) AND tblPullDownTrackingReports.PullDownTrackingReportActive=True AND tblPullDownTrackingReports.PullDownTrackingReportMenuID=6 "
                          "UNION SELECT tblPullDownTrackingReports.PullDownTrackingReport, tblPullDownTrackingReports.PullDownTrackingReportSort FROM (tblFeature INNER JOIN tblPullDownTrackingReports ON tblFeature.ControlName = tblPullDownTrackingReports.PullDownTrackingReport) "
                          "INNER JOIN tblOfficeStaffPermission ON tblFeature.FeatureID = tblOfficeStaffPermission.FeatureID WHERE tblPullDownTrackingReports.PullDownTrackingReportActive=True AND tblPullDownTrackingReports.PullDownTrackingReportMenuID=6 "
                          f"AND tblFeature.ObjectName='Tracking <Search>' AND tblOfficeStaffPermission.OfficeStaffID={sid} ORDER BY 2, 1"})["m"]
        want_s = [r["r"] for r in AS]
        clear_dialogs()
        web_s = [o.replace(" ", " ").strip() for o in pg.locator('select[data-ax="cboSearch"] option').all_inner_texts() if o.strip()]
        ws = [x.strip() for x in want_s]
        check(web_s == ws, f"cboSearch: the same {len(ws)} entries as Access for the shared default user, in the Access order",
              f"web {len(web_s)}; only Access {[x for x in ws if x not in web_s]}; only web {[x for x in web_s if x not in ws]}")
        inactive = {r["PullDownTrackingReport"].strip() for r in access({"i": "SELECT PullDownTrackingReport FROM tblPullDownTrackingReports WHERE PullDownTrackingReportMenuID=6 AND PullDownTrackingReportActive=False"})["i"]}
        for item, fn in (("D&B", "DandB"), ("Hold", "Hold"), ("Spare 1", "Spare1"), ("Spare 2", "Spare2"), ("Spare 3", "Spare3"), ("Health Care Customers", "HealthCareCustomers")):
            opt = pg.locator('select[data-ax="cboSearch"] option').filter(has_text=re.compile(rf"^\s*{re.escape(item)}\s*$"))
            if item in inactive:     # PullDownTrackingReportActive = False: the cboSearch row source never lists it, so Access cannot run it from This Week
                check(not opt.count(), f"{fn}: cboSearch '{item}' is inactive in Access (PullDownTrackingReportActive = False) and not offered on the web either")
                continue
            if not opt.count():
                check(False, f"{fn}: cboSearch '{item}' opens frmCustomerSearch / the employee search in that mode", "the entry is not in the web menu")
                continue
            before = pg.locator("[role=dialog], .axs-overlay").count()
            pg.locator('select[data-ax="cboSearch"]').first.select_option(value=opt.first.get_attribute("value")); pg.wait_for_timeout(2500)
            opened = pg.locator("[role=dialog], .axs-overlay").count() > before
            msg = pg.locator("[role=alertdialog]").count()
            left = "/tracking/week" not in pg.url
            check((opened or left) and not msg, f"{fn}: cboSearch '{item}' opens frmCustomerSearch / the employee search in that mode", "a message instead" if msg else "nothing opened")
            clear_dialogs()
            if left:
                pg.goto(f"{FE}/tracking/week?week={WEEK}", wait_until="networkidle"); pg.wait_for_timeout(3000); clear_dialogs()
                pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(cust_id)); pg.wait_for_timeout(5000)
        # ---- txtAssignDate_KeyDown: typing is refused - "Please select a date from the date picker." (Use Date Picker)
        box = pg.locator('input[data-ax="txtAssignDate"]').first
        before_val = box.input_value()
        box.focus(); pg.keyboard.press("5"); pg.wait_for_timeout(600)   # (a click opens the picker, which then has the focus, as in Access)
        m = pg.locator("[role=alertdialog]")
        text = " ".join(m.first.inner_text().split()) if m.count() else ""
        check("Please select a date from the date picker." in text and box.input_value() == before_val, "txtAssignDate_KeyDown: a key in the week box shows 'Use Date Picker' and changes nothing (KeyCode = 0)", "the key was typed" if not text else text[:60])
        clear_dialogs(); pg.keyboard.press("Escape")
        # ---- cboTimeText_AfterUpdate: Me.cmdTimeText.SetFocus
        pg.goto(f"{FE}/tracking/week?week={WEEK}", wait_until="networkidle"); pg.wait_for_timeout(3000); clear_dialogs()
        pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(cust_id)); pg.wait_for_timeout(6000)
        tab("Employees")
        tt = pg.locator('select[data-ax="cboTimeText"]').first
        if tt.count() and tt.is_visible():
            vals = [v for v in tt.locator("option").evaluate_all("os => os.map(o => o.value)") if v]
            if vals:
                tt.select_option(value=vals[0]); pg.wait_for_timeout(500)
                foc = pg.evaluate("() => document.activeElement && (document.activeElement.getAttribute('data-ax') || document.activeElement.tagName)")
                check(foc == "cmdTimeText", "cboTimeText_AfterUpdate: choosing a text moves the focus to cmdTimeText", f"focus on {foc}")
            else:
                check(False, "cboTimeText_AfterUpdate: choosing a text moves the focus to cmdTimeText", "no time texts to choose")
        else:
            check(False, "cboTimeText_AfterUpdate: choosing a text moves the focus to cmdTimeText", "cboTimeText not visible on the Employees tab")
        br.close()
    print(f"{len(passes)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
