"""Round 70: every saved datasheet view of the This Week sheet (sfrTrackingEditHolding) compared column by column with the
Access copy's own tblDatasheetColumnInfo (FormName = frmTrackingEditHolding), read read-only through DAO.

For each Access view: the page applies it (cboViewName, as Access's cboViewName_AfterUpdate / RestoreDatasheetColumnInfo does,
starting from 01 Tracking), then for every column the view lists: shown or hidden as listed (located by the control name),
the caption = the control's own Access label (RestoreDatasheetColumnInfo never sets a caption), the width within 2 px of ColumnWidth (twips / 15, when positive), and the listed visible columns in COrder order. Financial columns must show no value
(SHARED_FINANCIALS=false). Each line names the Holding control and its attached label. Read-only; prints names and pixels only.

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r70_views.py <key dir> <access copy> <ref runner .ps1> <inventory_items.csv> [customer] [yyyy-mm-dd]
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))
from app.financial_policy import is_financial_key  # noqa: E402

KEYS, COPY, RUNNER, INV = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
CUST = sys.argv[5] if len(sys.argv) > 5 else "The Ryan Company"
WEEK = sys.argv[6] if len(sys.argv) > 6 else "2026-12-04"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
passes, fails = [], []
holding_ts = (REPO / "frontend/src/app/tracking/week/holding-columns.ts").read_text(encoding="utf-8")
CTL_SRC = {m.group(2): m.group(1) for m in re.finditer(r'"(\w+)": \{\s*"ctl": "(\w+)"', holding_ts)}


def check(ok, msg):
    (passes if ok else fails).append(msg)
    print(("PASS " if ok else "FAIL ") + msg, flush=True)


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


JS = """() => { const ths=[...document.querySelectorAll('table.wk-sheet thead th')].slice(1);
 const rows=[...document.querySelectorAll('table.wk-sheet tbody tr.wk-datarow')];
 const cell=(c)=>c? ((c.innerText||'').trim()||(c.querySelector('select,input')?.value||'')):'';
 return ths.map((t,i)=>({h:t.innerText.replace(/\\s*▾$/,'').trim(), w:Math.round(t.getBoundingClientRect().width), col:t.getAttribute('data-col')||'',
   vals: rows.map(r=>cell(r.children[i+1]))})); }"""


def main():
    A = access({"v": "SELECT ViewName, ColumnName, ColumnLabel, COrder, CWidth, CHidden FROM tblDatasheetColumnInfo WHERE FormName='frmTrackingEditHolding'"})["v"]
    views = sorted({r["ViewName"] for r in A})
    labels, captions, on_form = {}, {}, set()
    for r in csv.DictReader(open(INV, encoding="utf-8")):
        if r["object"] == "frmTrackingEditHolding" and r["kind"] == "control":
            on_form.add(r["name"])
        if r["object"] == "frmTrackingEditHolding" and r["kind"] == "control" and r["ctype"] == "Label" and r["parent"]:
            ctl = r["parent"].split("/")[-1]
            labels[ctl], captions[ctl] = r["name"], r["caption"]
    print(f"Access views for frmTrackingEditHolding: {len(views)}")
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        pg = br.new_context(viewport={"width": 1920, "height": 1080}).new_page()
        pg.goto(f"{FE}/login", wait_until="networkidle"); pg.locator("#site-password").fill(PW); pg.get_by_role("button", name="Enter").click(); pg.wait_for_timeout(3000)
        pg.goto(f"{FE}/tracking/week?week={WEEK}", wait_until="networkidle"); pg.wait_for_timeout(3000)
        if pg.locator("[role=alertdialog]").count():
            pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
        pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUST); pg.wait_for_timeout(6000)
        pg.locator("[role=tab]", has_text="S Admin").first.click(); pg.wait_for_timeout(500)
        box = pg.locator('input[aria-label="View name"]').first
        opts = box.evaluate("e => { const l = e.list || document.getElementById(e.getAttribute('list')); return l ? [...l.options].map(o => o.value) : null }")
        if opts is not None:
            check(sorted(opts) == views, f"cboViewName: the same {len(views)} saved views as Access (tblDatasheetColumnInfo)")
        for v in views:
            box.fill("01 Tracking"); pg.wait_for_timeout(2500)
            box.fill(v); pg.wait_for_timeout(3000)
            got = pg.evaluate(JS)
            heads = [g["h"] for g in got]
            rows = sorted([r for r in A if r["ViewName"] == v], key=lambda r: r["COrder"] or 0)
            listed_vis = [r for r in rows if not r["CHidden"]]
            pos = {}
            bycol = {g["col"]: i for i, g in enumerate(got) if g["col"]}
            gone = [r["ColumnName"] for r in rows if r["ColumnName"] not in on_form]
            if gone:   # RestoreDatasheetColumnInfo: frm.Controls(!ColumnName) fails -> ToRemove = True; Access shows nothing for them
                check(not any(c in bycol for c in gone), f"view {v}: the {len(gone)} listed names that are not controls of the Access sheet are not shown (Access marks them ToRemove)")
            for r in rows:
                ctl = r["ColumnName"]
                if ctl not in on_form:
                    continue
                lab = labels.get(ctl)
                # RestoreDatasheetColumnInfo sets ColumnOrder / ColumnWidth / ColumnHidden only: the caption is always the control's own label
                cap = (captions.get(ctl) or "").strip()
                who = f"{ctl}{' / ' + lab if lab else ''} [{v}]"
                i = bycol.get(ctl)
                if r["CHidden"]:
                    check(i is None, f"{who}: hidden as the view lists")
                    continue
                check(i is not None, f"{who}: shown as the view lists")
                if i is None:
                    continue
                pos[ctl] = i
                if cap:
                    check(got[i]["h"] == cap, f"{who}: the caption '{cap}' (the control's Access label)" + ("" if got[i]["h"] == cap else f" - web '{got[i]['h']}'"))
                cw = r["CWidth"] or 0
                if cw > 0:
                    want = round(cw / 15)
                    check(abs(got[i]["w"] - want) <= 2, f"{who}: width {want} px (web {got[i]['w']})")
                src = CTL_SRC.get(ctl, re.sub(r"^(txt|cbo|chk)", "", ctl))
                if is_financial_key(src):
                    check(not any(got[i]["vals"]), f"{who}: a financial column shows no value (withheld)")
            order = [pos[r["ColumnName"]] for r in listed_vis if r["ColumnName"] in pos]
            check(order == sorted(order), f"view {v}: the listed columns are in the saved order (COrder)")
        br.close()
    print(f"{len(passes)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
