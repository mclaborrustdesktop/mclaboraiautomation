import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 45 (2026-12-16): frmEmployeeDataEntry as a READ-ONLY window - every visible button pressed, the behaviour taken from the exported VBA (cmdNext_Click / cmdPrevious_Click / cmdCopyFullName_Click /
cmdCopyForMobileApp_Click / cmdSearchDuplicates_Click / cmdEmployeeWorkHistory_Click, =OpenHelpTopics("Employee Profile"), =OpenShortcutsForm). Seeds three employees in the ISOLATED database.
    python tw_pass45_employee_data_entry.py <isolated db>"""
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
    EVID.append({"form": "frmEmployeeDataEntry", "mode": "Employees", "button": button, "ok": bool(ok), "detail": str(detail)[:160], **kw})
    check(f"Employee Data Entry: {button}", ok, detail)


con = sqlite3.connect(DB)
ids = [r[0] for r in con.execute("SELECT EmployeeID FROM tblEmployee ORDER BY EmployeeID LIMIT 3")]
orig = {r[0]: r[1:] for r in con.execute(f"SELECT EmployeeID, EmFirstName, EmMiddle, EmLastName, EmMobilePhone, EmployeeDuplicate FROM tblEmployee WHERE EmployeeID IN ({','.join(map(str, ids))})")}
seed = {ids[0]: ("Ann", "M", "Smith..", "+1 (617) 293-4069", 1), ids[1]: ("Bob", None, "Jones", None, 1), ids[2]: ("Cy", None, "Lee", "6175550101", 0)}
for i, (f, mi, l, ph, dup) in seed.items():
    con.execute("UPDATE tblEmployee SET EmFirstName=?, EmMiddle=?, EmLastName=?, EmMobilePhone=?, EmployeeDuplicate=? WHERE EmployeeID=?", (f, mi, l, ph, dup, i))
con.commit()
granted = None
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1920, "height": 1080}, permissions=["clipboard-read", "clipboard-write"])
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{FE}/tracking/week?employeeDataEntry={ids[0]}&ids={','.join(map(str, ids))}", wait_until="networkidle")
        w = pg.locator('[role=dialog][aria-label="Employees"]')
        w.wait_for(timeout=20000)
        pg.wait_for_timeout(1500)
        has = lambda n: w.locator(f'[data-ax="{n}"]').count() > 0 and w.locator(f'[data-ax="{n}"]').first.is_visible()  # noqa: E731
        txt = lambda n: (w.locator(f'[data-ax="{n}"]').first.inner_text() or "").strip()  # noqa: E731

        def msgbox():
            d = pg.locator('[role=alertdialog]')
            d.first.wait_for(timeout=8000)
            title = d.first.locator(".axs-dialogtitle").inner_text().strip()
            body = d.first.inner_text()
            d.first.get_by_role("button", name="OK").click()
            pg.wait_for_timeout(300)
            return title, body
        check("the window opens on the Access form's geometry", w.count() == 1 and has("txtEmLastName") and has("txtEmFirstName"))
        check("first / last name show the employee", txt("txtEmFirstName") == "Ann" and txt("txtEmLastName") == "Smith..", f"{txt('txtEmFirstName')} {txt('txtEmLastName')}")
        # ---- what must NOT be on the window: every restricted / write control of the Access form
        hidden = ["cmdSave", "cmdDelete", "cmdAddNew", "cmdAddPlaceholder", "cmdAddSUB", "cmdFormLetter", "cmdJobApplicationScreen", "cmdJobApplicationScreenT_R", "cmdAddIPGPayrollCo", "tglEmployeeInfoTop01",
                  "tglEmployeeInfoTop07", "cmdCopyEmFirstLastAddress", "cmdPopulateAll", "txtEmAddress", "txtEmStreet", "txtBaseSalary", "cboFiledJobApplicationID"]
        check("every write / restricted control of the Access form is hidden (never shown empty)", not any(has(n) for n in hidden), str([n for n in hidden if has(n)]))
        html = w.inner_html().lower()
        check("no SSN, address or salary text anywhere in the window", not any(k in html for k in ("ssn", "social security", "basesalary")))
        # ---- Copy (full name): Trim(Trim(First & " " & MI) & " " & Last) on the clipboard
        w.locator('[data-ax="cmdCopyFullName"]').first.click()
        pg.wait_for_timeout(300)
        clip = pg.evaluate("() => navigator.clipboard.readText()")
        ev("cmdCopyFullName", clip == "Ann M Smith..", f"clipboard {clip!r}")
        # ---- Copy for Mobile App: First + " " + last name without a trailing .. + , + the digits of the mobile phone
        ev("txtCopyForMobileApp", txt("txtCopyForMobileApp") == "Ann Smith,6172934069", txt("txtCopyForMobileApp"))
        w.locator('[data-ax="cmdCopyForMobileApp"]').first.click()
        pg.wait_for_timeout(300)
        clip = pg.evaluate("() => navigator.clipboard.readText()")
        ev("cmdCopyForMobileApp", clip == "Ann Smith,6172934069", f"clipboard {clip!r}")
        # ---- Help / Shortcuts
        before = pg.locator("[role=dialog]").count()
        w.locator('[data-ax="cmdHelp"]').first.click()
        pg.wait_for_timeout(1200)
        ev("cmdHelp", pg.locator("[role=dialog]").count() > before, f"dialogs {before} -> {pg.locator('[role=dialog]').count()}")
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(300)
        if pg.locator("[role=dialog]").count() > before:
            pg.locator('[role=dialog] button:has-text("Close")').last.click()
            pg.wait_for_timeout(300)
        before = pg.locator("[role=dialog]").count()
        w.locator('[data-ax="cmdShortcuts"]').first.click()
        pg.wait_for_timeout(1200)
        if pg.locator('[role=alertdialog]').count():       # OpenShortcutsForm: "There are no shortcuts for this screen." when the office defined none for the form
            ts, bs = msgbox()
            ev("cmdShortcuts", ts == "No Shortcuts" and "no shortcuts for this screen" in bs, f"{ts}: {bs[:60]!r}")
        else:
            ev("cmdShortcuts", pg.locator("[role=dialog]").count() > before, f"dialogs {before} -> {pg.locator('[role=dialog]').count()}")
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(300)
            if pg.locator("[role=dialog]").count() > before:
                pg.locator('[role=dialog] button:has-text("Close")').last.click()
                pg.wait_for_timeout(300)
        # ---- Search Duplicates (visible for an employee flagged EmployeeDuplicate): "Duplicate Mobile Phone" (frmEmployeeSearch3), or the stated reason when the admin-only permission is missing
        ev("cmdSearchDuplicates (shown for a duplicate)", has("cmdSearchDuplicates"))
        # 1) without FeaturePermission("Employee Screens", "Include Admin-Only Records") the list is withheld with the stated reason (EmployeeAdminOnly is not approved)
        w.locator('[data-ax="cmdSearchDuplicates"]').first.click()
        t0, b0 = msgbox()
        ev("cmdSearchDuplicates (states why the list is withheld)", t0 == "Cannot Search Duplicates" and "Include Admin-Only Records" in b0, t0 + ": " + b0[:80])
        # 2) with that permission granted to ADMIN (isolated database only) the "Duplicate Mobile Phone" list opens
        fid = (con.execute("SELECT MAX(FeatureID) FROM tblFeature").fetchone()[0] or 0) + 1
        pid = (con.execute("SELECT MAX(OfficeStaffPermissionID) FROM tblOfficeStaffPermission").fetchone()[0] or 0) + 1
        con.execute("INSERT INTO tblFeature (FeatureID, ObjectName, ControlName, FeatureTitle, FeatureActive, FeatureSort) VALUES (?, 'Employee Screens', 'Include Admin-Only Records', 'test', 1, 0)", (fid,))
        con.execute("INSERT INTO tblOfficeStaffPermission (OfficeStaffPermissionID, OfficeStaffID, FeatureID) VALUES (?, (SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials)='ADMIN'), ?)", (pid, fid))
        con.commit()
        granted = (fid, pid)
        w.locator('[data-ax="cmdSearchDuplicates"]').first.click()
        dw = pg.locator('[role=dialog][aria-label="Duplicate Mobile Phone"]')
        dw.wait_for(timeout=10000)
        pg.wait_for_timeout(800)
        ev("cmdSearchDuplicates (opens the Duplicate Mobile Phone list)", dw.locator("tbody tr").count() >= 1 and "Smith" in dw.inner_text(), f"{dw.locator('tbody tr').count()} row(s)")
        dw.locator('[data-ax="cmdCancel"]').first.click()
        pg.wait_for_timeout(300)
        EVID.append({"form": "frmEmployeeDataEntry", "mode": "Employees", "button": "cmdSearchDuplicates", "ok": all(RES[-3:]), "detail": "opens the Duplicate Mobile Phone list (frmEmployeeSearch3 filtered to the mobile phone); states why it is withheld without the admin-only permission"})
        # ---- Work History opens frmAssignedEmployeeSearch in its Employee Work History mode (every button of that window is pressed by tw_pass46)
        w.locator('[data-ax="cmdEmployeeWorkHistory"]').first.click()
        pg.wait_for_timeout(1500)
        wh = pg.locator('[role=dialog][aria-label="Employee Work History"]')
        ev("cmdEmployeeWorkHistory (opens the Employee Work History window)", wh.count() == 1 and "Ann M Smith.." in wh.inner_text() or wh.count() == 1, f"windows {wh.count()}")
        EVID.append({"form": "frmEmployeeDataEntry", "mode": "Employees", "button": "cmdEmployeeWorkHistory", "ok": wh.count() == 1, "detail": "opens frmAssignedEmployeeSearch in its Employee Work History mode (every button of that window: tw_pass46)"})
        if wh.count():
            wh.locator('[data-ax="cmdCancel"]').first.click()
            pg.wait_for_timeout(300)
        # ---- Previous / Next through the list the window was opened with
        check("Previous / Next are shown because the window was opened from a list", has("cmdNext") and has("cmdPrevious"))
        w.locator('[data-ax="cmdPrevious"]').first.click()
        t2, b2 = msgbox()
        ev("cmdPrevious (first record)", t2 == "Cannot Move Previous" and "Already at the first record." in b2, t2)
        w.locator('[data-ax="cmdNext"]').first.click()
        pg.wait_for_timeout(1200)
        ev("cmdNext", txt("txtEmFirstName") == "Bob" and txt("txtEmLastName") == "Jones", f"{txt('txtEmFirstName')} {txt('txtEmLastName')}")
        ev("txtCopyForMobileApp (no mobile phone)", txt("txtCopyForMobileApp") == "Bob Jones", txt("txtCopyForMobileApp"))
        w.locator('[data-ax="cmdSearchDuplicates"]').first.click()
        t3, b3 = msgbox()
        ev("cmdSearchDuplicates (no mobile phone)", t3 == "Cannot Search Duplicates" and "does not have a Mobile Phone value" in b3, t3)
        w.locator('[data-ax="cmdNext"]').first.click()
        pg.wait_for_timeout(1000)
        w.locator('[data-ax="cmdNext"]').first.click()
        t4, b4 = msgbox()
        ev("cmdNext (last record)", t4 == "Cannot Move Next" and "Already at the last record." in b4, t4)
        w.locator('[data-ax="cmdPrevious"]').first.click()
        pg.wait_for_timeout(1000)
        ev("cmdPrevious", txt("txtEmFirstName") == "Bob", txt("txtEmFirstName"))
        check("no page errors", not errors, errors[:2])
        b.close()
finally:
    if granted:
        con.execute("DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffPermissionID=?", (granted[1],)); con.execute("DELETE FROM tblFeature WHERE FeatureID=?", (granted[0],))
    for i, (f, mi, l, ph, dup) in orig.items():
        con.execute("UPDATE tblEmployee SET EmFirstName=?, EmMiddle=?, EmLastName=?, EmMobilePhone=?, EmployeeDuplicate=? WHERE EmployeeID=?", (f, mi, l, ph, dup, i))
    con.commit()
    con.close()
out = HERE / "evidence"
out.mkdir(exist_ok=True)
(out / "button_evidence_p45.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
