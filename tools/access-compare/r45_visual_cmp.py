"""Round 45 phase 5: website window geometry versus the REAL Access form geometry (r45_visual.ps1 opened each form in Access and dumped every control's Left / Top / Width / Height in twips).
A control matches when |delta| <= 1 px of twips / 15 for left, top, width and height. Reports per form: controls Access shows (Visible) / matched / mismatched / not drawn on the website at open.
python r45_visual_cmp.py <access_geometry.json> <screenshot dir>"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

geo = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
shots = Path(sys.argv[2])
FE = "http://localhost:3000"
ITEM = {"frmActiveCustomersSearch": "Active Customers", "frmWCCOnSiteSearch": "WCC On Site", "frmCheckWeeklyRatesSearch": "Check Weekly Rates", "frmInvoicesByWeekSearch": "Invoices by Week Report",
        "frmMarginByWeekSearch": "Margin by Week Report", "frmEmployeeHoursByWeekSearch": "Employee Hours By Week Report", "frmEmployeeHoursByMonthSearch": "Employee Hours By Month Report",
        "frmYearlyRevenueSearch": "Yearly Revenue", "frmEmployeeReviewSearch": "Employee Review Search", "frmFullTimeEmployeesByMonthSearch": "Full-Time Employees by Month",
        "frmMultipleJobsPerEmployeeSearch": "Multiple Jobs per Employee", "frmProjectSearch": "Current Jobs", "frmSickHoursSearch": "Sick Hours Report - All", "frmIAndTSearch": "Tracking Search", "frmAssignedEmployeeSearch": ("T Sheets HL Tracking", "cmdTSheetsHL", "T Sheets Linked")}
NB = " "
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1920, "height": 1080}).new_page()
    pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    for form, g in geo.items():
        item = ITEM[form]
        if isinstance(item, tuple):   # a mode opened by a This Week button
            item, btn, title = item
            pg.locator(f'[data-ax="{btn}"]').first.click()
            w = pg.locator(f'[role=dialog][aria-label="{title}"]')
        else:
            sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", item.replace(" ", NB))
            pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=item.replace(" ", NB))
            w = pg.locator(f'[role=dialog][aria-label="{item}"]')
        w.wait_for(timeout=15000)
        pg.wait_for_timeout(1800)
        w.screenshot(path=str(shots / f"web_{form}.png"))
        dom = w.evaluate("""(root) => { const o = {}; root.querySelectorAll('[data-ax]').forEach(e => { const n = e.getAttribute('data-ax'); if (n in o) return; const cs = getComputedStyle(e);
            const pe = (e.offsetLeft === 0 && e.offsetTop === 0 && e.parentElement && e.parentElement !== root) ? e.parentElement : e;   /* date boxes: the control sits inside a positioned wrapper */
            o[n] = { l: pe.offsetLeft, t: pe.offsetTop, w: e.offsetWidth, h: e.offsetHeight, vis: cs.display !== 'none' && cs.visibility !== 'hidden' && e.offsetWidth > 0 }; }); return o; }""")
        body = w.locator(".axf-body, .axs-body, [class*=body]").first
        box = {"w": w.evaluate("e => e.offsetWidth"), "h": w.evaluate("e => e.offsetHeight")}
        rows = {"controls_access_visible": 0, "matched": 0, "mismatched": [], "not_drawn_at_open": []}
        for c in g["controls"]:
            if c.get("Visible") is False or c["name"] in ("Calibri",):
                continue
            rows["controls_access_visible"] += 1
            d = dom.get(c["name"])
            if d is None or not d["vis"]:
                rows["not_drawn_at_open"].append(c["name"])
                continue
            exp = [round(c["Left"] / 15), round(c["Top"] / 15), round(c["Width"] / 15), round(c["Height"] / 15)]
            got = [d["l"], d["t"], d["w"], d["h"]]
            if all(abs(a - b2) <= 1 for a, b2 in zip(exp, got)):
                rows["matched"] += 1
            else:
                rows["mismatched"].append({"name": c["name"], "access_px": exp, "website_px": got})
        rows["window_access_inside_px"] = [round(g["insideWidth"] / 15), round(g["insideHeight"] / 15)]
        rows["window_website_px"] = [box["w"], box["h"]]
        out[form] = rows
        print(f"{form}: Access shows {rows['controls_access_visible']} controls; matched {rows['matched']}; mismatched {len(rows['mismatched'])}; not drawn at open {len(rows['not_drawn_at_open'])} {rows['not_drawn_at_open'][:6]}")
        for m in rows["mismatched"][:4]:
            print("    ", m)
        w.locator('[data-ax="cmdCancel"]').first.click()
        pg.wait_for_timeout(400)
    b.close()
Path(sys.argv[1]).with_name("visual_compare_result.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

