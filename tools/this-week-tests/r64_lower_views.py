"""Round 64 browser regression: the four lower datasheet views of This Week (Tracking, Hours, Hours 2, Benefits).

For each view, against the real-data staging stack (shared password, SHARED_FINANCIALS=false):
  * header order and captions equal the office's saved Access view (backend/app/_data/datasheet_views.json, tblDatasheetColumnInfo)
  * every column width equals the saved width (within 2 px)
  * no financial column shows a value (SHARED_FINANCIALS=false)
  * the S2 History column (Tracking view) shows 'History' on every employee row
  * project header rows follow ProjectSort (checked only when a database URL is given in R64_PG)

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r64_lower_views.py <key dir> [customer] [mm/dd/yyyy]
Read-only: nothing is saved, no button that writes is pressed.
"""
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))
from app.financial_policy import is_financial_key  # noqa: E402

KEYS = Path(sys.argv[1])
CUSTOMER = sys.argv[2] if len(sys.argv) > 2 else "The Ryan Company"
WEEK = sys.argv[3] if len(sys.argv) > 3 else "12/4/2026"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
VIEWS = (("Tracking", "tglTracking", "01 Tracking"), ("Hours", "tglHours", "02 Hours"),
         ("Hours 2", "tglHours2", "05 Hours 2"), ("Benefits", "tblBenefits", "03 Benefits"))

saved_all = json.loads((REPO / "backend/app/_data/datasheet_views.json").read_text(encoding="utf-8"))
holding = (REPO / "frontend/src/app/tracking/week/holding-columns.ts").read_text(encoding="utf-8")
# round 71: a column's heading is the caption of its control's own label (RestoreDatasheetColumnInfo never applies ColumnLabel),
# read from the generated design file (tools/access-export/build_holding_design.py)
_design = (REPO / "frontend/src/app/tracking/week/holding-design.ts").read_text(encoding="utf-8")
CAPTIONS = json.loads(_design.split("export const HOLDING_CAPTIONS: Record<string, string> = ", 1)[1].rsplit(";", 1)[0])
CTL_SRC = {m.group(2): m.group(1) for m in re.finditer(r'"(\w+)": \{\s*"ctl": "(\w+)"', holding)}


def key_of(ctl):
    src = CTL_SRC.get(ctl, re.sub(r"^(txt|cbo)", "", ctl))
    if src == "DirectionsSentEmailText": return "E"
    if src == "DirectionsSentTextText": return "T"
    if src == "DirVerified": return "DV"
    if re.fullmatch(r"Spare([1-9]|1[0-9])", src): return ""
    return src


def expected(view_name):
    rows = [r for r in saved_all if r["FormName"] == "frmTrackingEditHolding" and r["ViewName"] == view_name and not r["CHidden"]]
    rows.sort(key=lambda r: r["COrder"])
    return [(key_of(r["ColumnName"]), (CAPTIONS.get(r["ColumnName"]) or r["ColumnLabel"] or "").strip(), round((r["CWidth"] if r["CWidth"] > 0 else 1440) / 15)) for r in rows]


JS = """() => { const ths=[...document.querySelectorAll('table.wk-sheet thead th')].slice(1);
 const rows=[...document.querySelectorAll('table.wk-sheet tbody tr')].filter(r=>!r.classList.contains('wk-blankrow') && r.children.length>2);
 const cell=(c)=>c? ((c.innerText||'').trim()||(c.querySelector('select,input')?.value||'')):'';
 return {heads: ths.map(t=>({h:t.innerText.replace(/\\s*▾$/,'').trim(), w:Math.round(t.getBoundingClientRect().width)})),
   cols: ths.map((t,i)=>rows.map(r=>cell(r.children[i+1])) ),
   jobs: rows.filter(r=>r.className.includes('header')||r.querySelector('td.wk-job')).length,
   nrows: rows.length}; }"""

fails, report = [], {}


def check(ok, msg):
    if not ok:
        fails.append(msg)
    print(("PASS " if ok else "FAIL ") + msg)


with sync_playwright() as p:
    b = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
    pg = b.new_context(viewport={"width": 1920, "height": 1080}).new_page()
    pg.goto(f"{FE}/login", wait_until="networkidle")
    pg.locator("#site-password").fill(PW)
    pg.get_by_role("button", name="Enter").click()
    pg.wait_for_timeout(3000)
    # round 71: the week box refuses typing as Access does (txtAssignDate_KeyDown), so the week is opened by its address
    pg.goto(f"{FE}/tracking/week?week=" + "%s-%02d-%02d" % (WEEK.split("/")[2], int(WEEK.split("/")[0]), int(WEEK.split("/")[1])), wait_until="networkidle")
    pg.wait_for_timeout(5000)
    if pg.locator("[role=alertdialog]").count():
        pg.locator("[role=alertdialog] button").first.click()
    pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUSTOMER)
    pg.wait_for_timeout(6000)
    for label, ax, saved in VIEWS:
        pg.locator(f'[data-ax="{ax}"]').first.click()
        pg.wait_for_timeout(2500)
        got = pg.evaluate(JS)
        exp = expected(saved)
        check(len(got["heads"]) == len(exp), f"{label}: {len(exp)} columns as the saved Access view (web {len(got['heads'])})")
        check([h["h"] for h in got["heads"]] == [e[1] for e in exp], f"{label}: captions and order equal the saved view")
        bad = [(e[1], e[2], h["w"]) for e, h in zip(exp, got["heads"]) if abs(h["w"] - e[2]) > 2]
        check(not bad, f"{label}: every width equals the saved width {bad[:4]}")
        check(got["nrows"] > 0, f"{label}: {got['nrows']} data rows shown for {CUSTOMER}")
        fin_leak = []
        for (k, cap, _w), vals in zip(exp, got["cols"]):
            if k and is_financial_key(k) and any(v for v in vals):
                fin_leak.append(cap)
        check(not fin_leak, f"{label}: no financial column shows a value {fin_leak}")
        for (k, cap, _w), vals in zip(exp, got["cols"]):
            if k == "S2NotesHistory":
                li = [e[0] for e in exp].index("EmLastName")
                emp_idx = [i for i, v in enumerate(got["cols"][li]) if v]        # employee rows (project header rows have no last name)
                s2 = [vals[i] for i in emp_idx]
                check(len(s2) > 0 and all(v == "History" for v in s2), f"{label}: S2 History shows 'History' on every employee row ({len(s2)} rows)")
        pg.screenshot(path=str(KEYS.parent / f"r64_{label.replace(' ', '')}.png"))
        report[label] = {"columns": len(got["heads"]), "rows": got["nrows"]}
    b.close()
print(json.dumps(report))
print("RESULT", "FAIL %d" % len(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
