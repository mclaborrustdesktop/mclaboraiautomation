"""Round 71: the three items Round 70 could not test, plus the Round 71 fixes that no Round 70 test reaches, each against the
Access copy (read-only through DAO) or the exported VBA. Read-only; prints control names only.

  ShowContractProblems   lblMissingWC / lblExpiredWC / cmdContractReport / lblMissingGL / lblExpiredGL red and bold exactly when the
                         Access FindFirst checks find a customer (Contract With 4, its tblCustomerWeeks row of the week)
  JobOrdersReport        cboReports "Job Orders Report" opens frmCriteria ("Criteria") with lstReport = "Job Orders Report"
  Weeks-B Form_Load      ShowControls Me: chkAllHoursIn shown exactly when the signed-in record has feature 134
  EmployeeBonusExpenseAlarm  lblAccRef red and bold (the function returns True in both branches)
  Alt+S / Alt+H          the access keys of cmdShortcuts ("&Shortcuts") and cmdHelp ("&Help")
  Co Contacts datasheet  the headings and widths of frmTrackingEditCoContacts (ColumnWidth / twips)

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r71_this_week.py <key dir> <access copy> <ref runner .ps1> <forms export dir> [default user initials] [weeks yyyy-mm-dd,...]
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS, COPY, RUNNER, FORMS = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
USER = sys.argv[5] if len(sys.argv) > 5 else "RMV"
WEEKS = (sys.argv[6] if len(sys.argv) > 6 else "2026-12-11,2026-12-04").split(",")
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


def red_bold(el):
    st = el.evaluate("e => { const c = getComputedStyle(e); return [c.color, c.fontWeight]; }")
    return st[0].replace(" ", "") in ("rgb(255,0,0)",) and int(st[1]) >= 600


def main():
    pc4 = access({"p": "SELECT PullDownContractWith_PayrollCoInitials AS ini FROM tblPullDownContractWith_PayrollCo WHERE PullDownContractWith_PayrollCoID=4"})["p"]
    ini = (pc4[0]["ini"] or "") if pc4 else ""
    sfx = "" if ini in ("", "GS") else ini.replace("&", "_")
    perm = access({"p": "SELECT tblOfficeStaffPermission.OfficeStaffID FROM (tblOfficeStaffPermission INNER JOIN tblOfficeStaff ON tblOfficeStaffPermission.OfficeStaffID = tblOfficeStaff.OfficeStaffID) "
                        f"INNER JOIN tblFeature ON tblOfficeStaffPermission.FeatureID = tblFeature.FeatureID WHERE tblFeature.ObjectName='frmTrackingEditCustomerWeeksB' AND tblFeature.ControlName='chkAllHoursIn' "
                        f"AND tblFeature.FeatureActive=True AND tblOfficeStaff.Initials='{USER}'"})["p"]
    feature_rows = access({"f": "SELECT FeatureID FROM tblFeature WHERE ObjectName='frmTrackingEditCustomerWeeksB' AND ControlName='chkAllHoursIn' AND FeatureActive=True"})["f"]
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        ctx = br.new_context(viewport={"width": 1920, "height": 1080})
        pg = ctx.new_page()
        pg.goto(f"{FE}/login", wait_until="networkidle"); pg.locator("#site-password").fill(PW); pg.get_by_role("button", name="Enter").click(); pg.wait_for_timeout(3000)

        def dismiss():
            for _ in range(3):
                if pg.locator("[role=alertdialog]").count():
                    pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)

        # ---- ShowContractProblems, both weeks
        today = date.today().isoformat()
        for wk in WEEKS:
            rows = access({"c": f"SELECT tblCustomer.CustomerID, tblCustomer.WCxDate{sfx} AS WC, tblCustomer.GLxDate{sfx} AS GL, tblCustomer.HLinkWCxDate{sfx} AS HW, "
                                f"tblCustomer.HLinkGLxDate{sfx} AS HG, tblCustomer.HLinkSalesContract{sfx} AS HS FROM tblCustomer INNER JOIN tblCustomerWeeks ON tblCustomer.CustomerID = tblCustomerWeeks.CustomerID "
                                f"WHERE tblCustomer.CustContractWith_PayrollCoID=4 AND tblCustomerWeeks.WeekEndingDate=#{int(wk[5:7])}/{int(wk[8:10])}/{wk[:4]}#"})["c"]
            want = {"lblMissingWC": any(not r["HW"] for r in rows), "lblExpiredWC": any(r["WC"] and r["WC"][:10] < today for r in rows),
                    "cmdContractReport": any(not r["HS"] for r in rows), "lblMissingGL": any(not r["HG"] for r in rows),
                    "lblExpiredGL": any(r["GL"] and r["GL"][:10] < today for r in rows)}
            pg.goto(f"{FE}/tracking/week?week={wk}", wait_until="networkidle"); pg.wait_for_timeout(4000); dismiss()
            for n, on in want.items():
                el = pg.locator(f'[data-ax="{n}"]').first
                check(el.count() > 0 and red_bold(el) == on, f"ShowContractProblems / {n} (week {wk}): {'red and bold' if on else 'black'} as Access ({len(rows)} Contract With 4 customers)")
        # ---- JobOrdersReport: cboReports "Job Orders Report" -> OpenAForm "frmCriteria", lstReport = "Job Orders Report"
        pg.goto(f"{FE}/tracking/week?week={WEEKS[0]}", wait_until="networkidle"); pg.wait_for_timeout(4000); dismiss()
        sel = pg.locator('select[data-ax="cboReports"]').first
        opt = sel.locator("option").filter(has_text=re.compile(r"^[\s ]*Job[\s ]+Orders[\s ]+Report[\s ]*$"))   # the menu text uses no-break spaces
        if opt.count():
            sel.select_option(value=opt.first.get_attribute("value")); pg.wait_for_timeout(2500)
            crit = pg.locator('[role=dialog][aria-label="Criteria"]')
            chosen = crit.locator('[data-ax="lstReport"]').first.evaluate("e => e.value || e.innerText") if crit.count() and crit.locator('[data-ax="lstReport"]').count() else ""
            check(crit.count() > 0 and "Job Orders Report" in (chosen or ""), "JobOrdersReport: opens frmCriteria ('Criteria') with lstReport = 'Job Orders Report'",
                  "a 'Job Orders Report' list opens instead" if pg.locator('[role=dialog]').filter(has_text="Job Orders").count() else "no Criteria window")
            dismiss(); pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        else:
            check(False, "JobOrdersReport: cboReports lists 'Job Orders Report'", "not in the web menu")
        # ---- frmTrackingEditCustomerWeeksB Form_Load (ShowControls Me)
        pg.goto(f"{FE}/tracking/week?week={WEEKS[0]}", wait_until="networkidle"); pg.wait_for_timeout(4000); dismiss()
        el = pg.locator('[data-ax="sfrTrackingEditCustomerWeeksB"] input[type=checkbox]')
        shown = el.count() > 0 and el.first.is_visible()
        expect = bool(perm) if feature_rows else True
        check(shown == expect, f"frmTrackingEditCustomerWeeksB Form_Load (ShowControls): chkAllHoursIn {'shown' if expect else 'hidden'} for {USER} (feature 134 {'granted' if perm else 'not granted'})")
        # ---- EmployeeBonusExpenseAlarm: lblAccRef always red and bold
        el = pg.locator('[data-ax="lblAccRef"]').first
        check(el.count() > 0 and red_bold(el), "EmployeeBonusExpenseAlarm / lblAccRef: red and bold (the Access function returns True in both branches)")
        # ---- Alt+S / Alt+H
        pg.locator("body").click(position={"x": 1700, "y": 600}); pg.wait_for_timeout(200)
        before = pg.locator("[role=dialog], [role=alertdialog]").count()
        pg.keyboard.press("Alt+s"); pg.wait_for_timeout(1500)
        opened = pg.locator("[role=dialog], [role=alertdialog]").count() > before
        txt = " ".join(pg.locator("[role=dialog], [role=alertdialog]").last.inner_text().split())[:80] if opened else ""
        check(opened and ("Shortcut" in txt or "shortcuts" in txt.lower()), "cmdShortcuts access key Alt+S (Caption '&Shortcuts'): opens the shortcuts")
        dismiss()
        for _ in range(3):
            if pg.locator('[role=dialog] button[aria-label="Close"], [role=dialog] button:has-text("Close")').count():
                pg.locator('[role=dialog] button[aria-label="Close"], [role=dialog] button:has-text("Close")').last.click(); pg.wait_for_timeout(300)
        before = pg.locator("[role=dialog]").count()
        pg.keyboard.press("Alt+h"); pg.wait_for_timeout(1500)
        check(pg.locator("[role=dialog]").count() > before and "Help" in pg.locator("[role=dialog]").last.inner_text(), "cmdHelp access key Alt+H (Caption '&Help'): opens Help Topics")
        for _ in range(3):
            if pg.locator('[role=dialog] button[aria-label="Close"], [role=dialog] button:has-text("Close")').count():
                pg.locator('[role=dialog] button[aria-label="Close"], [role=dialog] button:has-text("Close")').last.click(); pg.wait_for_timeout(300)
        # ---- the Co Contacts datasheet: headings (label captions) in TabIndex order and ColumnWidth
        text = (FORMS / "frmTrackingEditCoContacts.txt").read_text(encoding="utf-8", errors="replace")
        ctls, cur = [], None
        for line in text.splitlines():
            t = line.strip()
            if re.match(r"Begin (TextBox|ComboBox|CheckBox)$", t):
                cur = {"tab": 0, "cw": None, "cap": None}
                ctls.append(cur)
            elif cur is not None and t.startswith("Begin Label"):
                cur["in_label"] = True
            elif cur is not None and cur.get("in_label") and t.startswith('Caption ="'):
                cur["cap"], cur["in_label"] = t[10:-1], False
            elif cur is not None and not cur.get("in_label") and t.startswith("TabIndex ="):
                cur["tab"] = int(t.split("=")[1])
            elif cur is not None and not cur.get("in_label") and t.startswith("ColumnWidth ="):
                cur["cw"] = int(t.split("=")[1])
        want = sorted([c for c in ctls if c["cap"]], key=lambda c: c["tab"])   # the Detail column controls (each has its attached label)
        cid = None
        es = ctx.request.get(f"{BE}/api/tracking/edit-screen?week={WEEKS[0]}", headers={"Authorization": "Bearer " + pg.evaluate("() => localStorage.getItem('mclabor.token')")}).json()
        if es["assigned_customers"]:
            cid = es["assigned_customers"][0]["CustomerID"]
            pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(cid)); pg.wait_for_timeout(5000)
        pg.locator(".axh-tab", has_text=re.compile(r"^\s*Co Contacts\s*$")).first.click(); pg.wait_for_timeout(2000)
        heads = pg.locator('[data-ax="sfrfrmTrackingEditCoContacts"] thead th').evaluate_all("ts => ts.slice(1).map(t => [t.innerText.trim(), Math.round(t.getBoundingClientRect().width)])")
        check([h[0] for h in heads] == [c["cap"] for c in want], f"frmTrackingEditCoContacts: the {len(want)} datasheet headings in TabIndex order (the label captions)", str([h[0] for h in heads]))
        bad = [(c["cap"], h[1]) for c, h in zip(want, heads) if c["cw"] and abs(h[1] - round(c["cw"] / 15)) > 2]
        check(not bad and len(heads) == len(want), "frmTrackingEditCoContacts: every column at its Access ColumnWidth", str(bad[:3]))
        br.close()
    print(f"{len(passes)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
