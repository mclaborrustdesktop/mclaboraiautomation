"""Round 70: the This Week header and its 13 tab pages compared control by control with the Access form definition
(frmTrackingEdit exported from the kept Access copy: Left / Top / Width / Height in twips, Visible, Enabled, Caption, font, colours).
At 1920x1080 the page is not scaled (fit scale 1), so 1 twip = 1/15 px. Read-only; prints control names and pixel numbers only.

Per control: drawn where Access draws it (every edge within 1 px), shown / hidden as in Access, the Access caption, enabled state,
font (family, size within 0.7 px, bold) and colours (within 2 per channel; transparent where Access is).

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r70_layout.py <key dir> <access_ctl_frmTrackingEdit.csv> [customer] [yyyy-mm-dd]
"""
import csv
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS, ACC = Path(sys.argv[1]), sys.argv[2]
CUST = sys.argv[3] if len(sys.argv) > 3 else "The Ryan Company"
WEEK = sys.argv[4] if len(sys.argv) > 4 else "2026-12-04"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
TYPES = {'100':'Label','101':'Rectangle','102':'Line','104':'CommandButton','105':'OptionButton','106':'CheckBox','107':'OptionGroup','109':'TextBox','111':'ComboBox','112':'Subform','122':'ToggleButton','123':'Tab','124':'Page'}
SYS = {'sys-2147483630': (0,0,0), 'sys-2147483633': (240,240,240), 'sys-2147483643': (255,255,255), 'sys-2147483640': (0,0,0), 'sys-2147483638':(255,255,255), 'sys-2147483632':(160,160,160), 'sys-2147483646':(0,0,0)}
JS = r"""() => {
 const out = {}; const hdr = document.querySelector('.axh-canvas'); const hr = hdr ? hdr.getBoundingClientRect() : {left:0,top:0};
 out.origin = {left: hr.left, top: hr.top, w: hr.width, h: hr.height};
 out.vp = {iw: innerWidth, ih: innerHeight, docW: document.documentElement.scrollWidth, docH: document.documentElement.scrollHeight};
 const sc = document.querySelector('.axh-scroll'); if (sc) { const r = sc.getBoundingClientRect(); out.scroll = {left:r.left, top:r.top, w:r.width, h:r.height, scrollW: sc.scrollWidth, clientW: sc.clientWidth}; }
 out.ctl = {};
 document.querySelectorAll('[data-ax]').forEach(e => { const n = e.getAttribute('data-ax'); const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
   const vis = r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
   if (out.ctl[n]) return;
   out.ctl[n] = {x: r.left - hr.left, y: r.top - hr.top, w: r.width, h: r.height, vis, dis: !!e.disabled || e.getAttribute('aria-disabled')==='true', ro: !!e.readOnly, tag: e.tagName, ti: e.tabIndex,
     ff: cs.fontFamily, fs: cs.fontSize, fw: cs.fontWeight, fg: cs.color, bg: cs.backgroundColor, bc: cs.borderTopColor, bw: cs.borderTopWidth, txt: (e.innerText||e.value||'').slice(0,40)}; });
 const tbl = document.querySelector('table.wk-sheet');
 if (tbl) { const th = tbl.querySelector('thead tr'); const tr = [...tbl.querySelectorAll('tbody tr')].filter(r=>r.querySelector('td.axs-sel[role=checkbox]'));
   const tw = document.querySelector('.wk-sheetwrap').getBoundingClientRect(); out.sheet = {wrap:{x:tw.left, y:tw.top, w:tw.width, h:tw.height}, headH: th.getBoundingClientRect().height, rows: tr.length, rowH: tr.slice(0,5).map(r=>r.getBoundingClientRect().height), headFont: getComputedStyle(th.children[1]).font, cellFont: tr[0]? getComputedStyle(tr[0].children[2]).font : null, cols: [...th.children].slice(0,14).map(c=>Math.round(c.getBoundingClientRect().width)), headBg: getComputedStyle(th.children[1]).backgroundColor, ncols: th.children.length}; }
 const rn = document.querySelector('.axs-recnav'), sb = document.querySelector('.axs-statusbar');
 if (rn) { const r = rn.getBoundingClientRect(); out.recnav = {y:r.top, h:r.height, txt: rn.innerText.replace(/\s+/g,' ').slice(0,120)}; }
 if (sb) { const r = sb.getBoundingClientRect(); out.status = {y:r.top, h:r.height}; }
 // tab order of header controls
 out.tab = [...document.querySelectorAll('.axh-canvas [data-ax]')].filter(e => (e.tabIndex >= 0) && !e.disabled).map(e => e.getAttribute('data-ax'));
 out.bodyFont = getComputedStyle(document.body).fontFamily;
 out.txt = [...document.querySelectorAll('.axh-canvas *')].map(e => [e, [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim()]).filter(([e, s]) => s).map(([e, s]) => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e); return {t: s.slice(0,40), x: r.left-hr.left, y: r.top-hr.top, w: r.width, h: r.height, fs: cs.fontSize, ff: cs.fontFamily.split(',')[0], fg: cs.color, tag: e.tagName}; });
 return out; }"""
passes, fails = [], []


def check(ok, msg):
    (passes if ok else fails).append(msg)
    print(("PASS " if ok else "FAIL ") + msg, flush=True)


def rgb(s):
    m = re.match(r"rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)", s or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), float(m.group(4)) if m.group(4) is not None else 1)


def hexrgb(h):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)) if h and h.startswith("#") else None


def main():
    allrows = list(csv.DictReader(open(ACC, encoding="utf-8-sig")))
    acc = [r for r in allrows if r["Section"] == "1"]
    other = [r for r in allrows if r["Section"] != "1"]      # the Detail / footer sections: Access's hidden helper controls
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
        scale = pg.locator(".axs-app").first.get_attribute("data-fit-scale")
        check(scale in (None, "1"), f"layout: the page is not scaled at 1920x1080 (fit scale {scale})")
        meas = {None: pg.evaluate(JS)}
        sheet = pg.locator(".wk-sheetwrap table.wk-sheet").first
        if sheet.count() and sheet.is_visible():                 # sfrTrackingEditHolding is drawn as the datasheet table, not a [data-ax] element
            bb = pg.locator(".wk-sheetwrap").first.bounding_box()
            meas[None]["ctl"].setdefault("sfrTrackingEditHolding", {"x": bb["x"], "y": bb["y"], "w": bb["width"], "h": bb["height"], "vis": True})
        tabs = pg.locator(".axh-tab")
        tab_caps = [t.strip() for t in tabs.all_inner_texts()]
        for i in range(tabs.count()):
            t = tabs.nth(i); name = t.inner_text().strip()
            t.click(); pg.wait_for_timeout(1500)
            meas[name] = pg.evaluate(JS)
        br.close()

    pages = [r for r in acc if r["Type"] == "124"]
    pages.sort(key=lambda r: int(r.get("TabIndex") or 0) if (r.get("TabIndex") or "").isdigit() else 0)
    for i, r in enumerate(pages):
        cap = (r["Caption"] or "").replace("&", "").strip()
        check(cap in tab_caps, f"{r['Name']} (Page): the tab '{cap}' is drawn")
    check([(r["Caption"] or "").replace("&", "").strip() for r in pages] == tab_caps[:len(pages)] or sorted((r["Caption"] or "").replace("&", "").strip() for r in pages) == sorted(tab_caps),
          "tabMain (Tab): the 13 pages with the Access captions")
    for r in other:
        n = r["Name"]
        wc = meas[None]["ctl"].get(n)
        if n == "Line40":   # in the Detail section UNDER sfrTrackingEditHolding (Top 4800 twips inside the subform's 60-5760): Access draws the subform over
            # a line control, and the Access screen (R66 design capture) shows no line across the datasheet - so it must not be drawn
            check(not (wc and wc["vis"]), f"{n} ({TYPES.get(r['Type'], r['Type'])}) [Detail]: not visible - covered by the sheet subform, as on the Access screen")
            continue
        if r["Visible"] == "False" or r["Section"] == "2":     # FormFooter.Visible = False: nothing in the footer is shown
            check(not (wc and wc["vis"]), f"{n} ({TYPES.get(r['Type'], r['Type'])}) [section {r['Section']}]: not shown, as in Access" + (" (hidden form footer)" if r["Section"] == "2" else ""))
        else:
            check(bool(wc and wc["vis"]), f"{n} ({TYPES.get(r['Type'], r['Type'])}) [Detail]: shown as in Access")
    for r in acc:
        if r["Type"] == "124":
            continue
        n, t = r["Name"], TYPES.get(r["Type"], r["Type"])
        page = pageof(n)
        m = meas.get(page) if page in meas else meas[None]
        wc = m["ctl"].get(n)
        where = f" [{page}]" if page else ""
        ax = [int(r[k]) / 15 for k in ("L", "T", "W", "H")]
        if r["Visible"] == "False":
            check(not (wc and wc["vis"]), f"{n} ({t}){where}: hidden as in Access")
            continue
        if not wc or not wc["vis"]:
            if t == "Label" and r["Caption"]:
                key = re.sub(r"\s+", " ", r["Caption"].replace("&", "")).strip().lower()
                hit = [x for x in m.get("txt", []) if re.sub(r"\s+", " ", x["t"]).strip().lower() == key
                       and abs((x["x"] + x["w"] / 2) - (ax[0] + ax[2] / 2)) <= ax[2] / 2 + 3 and abs((x["y"] + x["h"] / 2) - (ax[1] + ax[3] / 2)) <= ax[3] / 2 + 3]
                check(bool(hit), f"{n} ({t}){where}: the caption text is drawn inside the Access label box")
                continue
            check(False, f"{n} ({t}){where}: drawn (Access shows it at {ax[0]:.0f},{ax[1]:.0f} {ax[2]:.0f}x{ax[3]:.0f}; the page has no visible element)")
            continue
        wx = [wc["x"], wc["y"], wc["w"], wc["h"]]
        if t == "Line":   # Access stores a line's Height as 0 and draws its BorderWidth centred on it: compare x, width and the centre line
            dmax = max(abs(ax[0] - wx[0]), abs(ax[2] - wx[2]), abs(ax[1] - (wx[1] + wx[3] / 2)))
        else:
            dmax = max(abs(a - b) for a, b in zip(ax, wx))
        check(dmax <= 1, f"{n} ({t}){where}: position and size within 1 px of Access (largest difference {dmax:.1f} px)")
        if n == "Line23":   # the header divider: BorderWidth = 2 (2 pt = 3 px) in the export; its colour (a system colour) measured on the Access screen: #242732
            bwpx = float((wc.get("bw") or "0").replace("px", "")); bcol = rgb(wc.get("bc"))
            check(abs(bwpx - 3) < 0.6 and bcol is not None and max(abs(x - y) for x, y in zip(bcol[:3], (36, 39, 50))) <= 8,
                  f"{n} ({t}){where}: the 3 px dark divider (BorderWidth 2 pt, web {bwpx:.0f} px)")
        if r["Enabled"] != "":
            check((r["Enabled"] == "True") == (not wc["dis"]), f"{n} ({t}){where}: enabled = {r['Enabled']} as in Access")
        cap = (r["Caption"] or "").replace("\r", "").replace("&", "")
        if cap and t in ("Label", "CommandButton", "ToggleButton") and n not in ("cmdCustomerID", "lblEstimatedInvoiceMessage"):
            wt = (wc["txt"] or "").replace("\r", "")
            same = re.sub(r"\s+", " ", cap).strip()[:38].lower() == re.sub(r"\s+", " ", wt).strip()[:38].lower()
            if n in ("cmdPrevCustomerID", "cmdNextCustomerID"):
                same = wt.strip() in ("◀", "▶", "◄", "►")      # Access draws the Prev / Next buttons as arrow pictures
            elif n in ("cmdShortcuts", "cmdHelp"):               # PictureData without a picture caption: Access shows the picture, not the caption
                same = 0 < len(wt.strip()) <= 2
                check(same, f"{n} ({t}){where}: a symbol in place of the Access picture (the caption is not shown in Access)")
                continue
            check(same, f"{n} ({t}){where}: the Access caption")
        if r["Font"] and t not in ("Rectangle", "Line", "Subform", "Tab"):
            fam = wc["ff"].split(",")[0].strip('" ')
            wpx, apx = float(wc["fs"].replace("px", "")), float(r["Size"]) * 4 / 3
            ok = fam.lower() == r["Font"].lower() and abs(wpx - apx) < 0.7 and (int(wc["fw"]) >= 600) == (int(r["Bold"] or 400) >= 600)
            check(ok, f"{n} ({t}){where}: font {r['Font']} {r['Size']}pt{' bold' if int(r['Bold'] or 400) >= 600 else ''}")
        if r["Fore"] and t in ("Label", "CommandButton", "TextBox", "ComboBox", "ToggleButton"):
            af = hexrgb(r["Fore"]) or SYS.get(r["Fore"]); wf = rgb(wc["fg"])
            if af and wf:
                check(max(abs(x - y) for x, y in zip(af, wf[:3])) <= 2, f"{n} ({t}){where}: text colour {r['Fore']}")
        if r["Back"] and t in ("Label", "CommandButton", "TextBox", "ComboBox", "Rectangle", "ToggleButton"):
            ab = hexrgb(r["Back"]) or SYS.get(r["Back"]); wb = rgb(wc["bg"])
            if wb:
                if r["BackStyle"] == "0":
                    check(wb[3] == 0, f"{n} ({t}){where}: transparent back as in Access")
                elif ab:
                    grad = t == "CommandButton" and ab == (255, 255, 255) and wb[3] == 0
                    check(grad or (wb[3] > 0 and max(abs(x - y) for x, y in zip(ab, wb[:3])) <= 2), f"{n} ({t}){where}: back colour {r['Back']}")
    print(f"{len(passes)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
