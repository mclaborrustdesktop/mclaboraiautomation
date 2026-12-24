"""Round 70: the small subforms of This Week (Co Contacts, Customer Contacts x3, Salesmen x2, Referral Agencies, Bill Rates,
Customer Weeks, Margin, Calculations, Customer Note, Invoice Note, Customer Weeks B) compared with their Access forms: the subform
is drawn on the tab Access puts it on, and every Access column caption / label of the subform form is shown inside it.
Read-only; prints control names only.

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r70_subforms.py <key dir> <inventory_items.csv> <access_ctl_frmTrackingEdit.csv> [customer] [yyyy-mm-dd]
"""
import csv
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS, INV, ACC = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
CUST = sys.argv[4] if len(sys.argv) > 4 else "The Ryan Company"
WEEK = sys.argv[5] if len(sys.argv) > 5 else "2026-12-04"
FORMS_DIR = Path(sys.argv[6]) if len(sys.argv) > 6 else None   # round 71: the SaveAsText exports - a ColumnHidden column of a datasheet subform is not shown in Access


def hidden_columns(form: str) -> set[str]:
    """The controls of a subform whose ColumnHidden is set (NotDefault) in the Access export."""
    if FORMS_DIR is None or not (FORMS_DIR / f"{form}.txt").exists():
        return set()
    out, cur = set(), None     # ColumnHidden comes before Name in the SaveAsText block, so both are collected per control
    for line in (FORMS_DIR / f"{form}.txt").read_text(encoding="utf-8", errors="replace").splitlines():
        t = line.strip()
        if t.startswith("Begin TextBox") or t.startswith("Begin ComboBox") or t.startswith("Begin CheckBox"):
            cur = {"name": None, "hidden": False}
        elif cur is not None and t.startswith('Name ="') and cur["name"] is None:
            cur["name"] = t[7:-1]
        elif cur is not None and t == "ColumnHidden = NotDefault":
            cur["hidden"] = True
        elif t.startswith("Begin Label") and cur is not None:
            if cur["hidden"] and cur["name"]:
                out.add(cur["name"])
            cur = None
    return out
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
SUB = {"sfrTrackingEditCustomerWeeksB": "frmTrackingEditCustomerWeeksB", "sfrTrackingEditCustomerNote": "frmTrackingEditCustomerNote",
       "sfrTrackingEditBillRates": "frmTrackingEditBillRates", "sfrfrmTrackingEditCoContacts": "frmTrackingEditCoContacts",
       "sfrTrackingEditSalesman": "frmTrackingEditSalesman", "sfrTrackingEditCustomerContactsSchedule": "frmTrackingEditCustomerContacts",
       "sfrTrackingEditSalesmanSchedule": "frmTrackingEditSalesman", "sfrTrackingEditCustomerContactsVerify": "frmTrackingEditCustomerContacts",
       "sfrTrackingEditCustomerContacts": "frmTrackingEditCustomerContacts", "sfrTrackingEditCustomerWeeks": "frmTrackingEditCustomerWeeks",
       "sfrTrackingEditInvoiceNote": "frmTrackingEditInvoiceNote", "sfrTrackingEditReferralAgencies": "frmTrackingEditReferralAgencies",
       "sfrTrackingEdit_Calculations": "frmTrackingEdit_Calculations", "sfrTrackingEditMargin": "frmTrackingEditMargin"}
passes, fails = [], []


def check(ok, msg):
    (passes if ok else fails).append(msg)
    print(("PASS " if ok else "FAIL ") + msg, flush=True)


def norm(s):
    return re.sub(r"\s+", " ", (s or "").replace("&", "")).strip().rstrip(":").strip().lower()


def main():
    inv = list(csv.DictReader(open(INV, encoding="utf-8")))
    acc = [r for r in csv.DictReader(open(ACC, encoding="utf-8-sig")) if r["Section"] == "1"]
    pagecap = {r["Name"]: r["Caption"] for r in acc if r["Type"] == "124"}
    byname = {r["Name"]: r for r in acc}

    def pageof(n):
        for _ in range(5):
            par = byname.get(n, {}).get("Parent")
            if par in pagecap:
                return pagecap[par]
            if par not in byname:
                return None
            n = par
        return None

    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        pg = br.new_context(viewport={"width": 1920, "height": 1080}).new_page()
        pg.goto(f"{FE}/login", wait_until="networkidle"); pg.locator("#site-password").fill(PW); pg.get_by_role("button", name="Enter").click(); pg.wait_for_timeout(3000)
        pg.goto(f"{FE}/tracking/week?week={WEEK}", wait_until="networkidle"); pg.wait_for_timeout(3000)
        if pg.locator("[role=alertdialog]").count():
            pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
        pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUST); pg.wait_for_timeout(6000)
        for ctl, form in SUB.items():
            page = pageof(ctl)
            if page:
                pg.locator(".axh-tab", has_text=page).first.click(); pg.wait_for_timeout(1500)
            box = pg.locator(f'[data-ax="{ctl}"]').first
            where = f" [{page}]" if page else ""
            shown = box.count() > 0 and box.is_visible()
            if byname.get(ctl, {}).get("Visible") == "False":
                check(not shown, f"{ctl} ({form}){where}: hidden as in Access")
                continue
            check(shown, f"{ctl} ({form}){where}: the subform is drawn on its Access tab")
            if not shown:
                continue
            texts = {norm(t) for t in box.evaluate("e => [...e.querySelectorAll('th, label, .axh-lbl, [data-ax], span, div')].map(x => [...x.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(''))")}
            hid = hidden_columns(form)
            for r in inv:
                if r["object"] == form and r["kind"] == "control" and r["ctype"] == "Label" and r["visible"] != "False" and r["caption"].strip():
                    owner = r["parent"].split("/")[-1]
                    if owner in hid:   # ColumnHidden: Access does not show the column (round 70 expected it shown - wrong)
                        heads = {norm(t) for t in box.locator("th").all_inner_texts()}
                        check(norm(r["caption"]) not in heads, f"{form} {r['name']} (label of {owner}) in {ctl}{where}: the column '{r['caption'].strip()}' is hidden (ColumnHidden in Access)")
                        continue
                    check(norm(r["caption"]) in texts, f"{form} {r['name']} (label of {owner}) in {ctl}{where}: the caption '{r['caption'].strip()}' is shown")
        br.close()
    print(f"{len(passes)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
