"""Round 61: the This Week window stays inside the browser (no page scroll), the assignment sheet scrolls by itself, and the Record navigator (totals) and the
Form View / zoom strip stay pinned and fully visible - at 1920x1080, 1600x900, 1366x768 and 1280x720, empty sheet and populated sheet.

    python r61_layout.py <key dir> <out dir> [week date]      (staging stack with the shared password on :3000 / :8000, e.g. start_staging_real_cf.py with R57_SHARED_ONLY=1)"""
import json, sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from playwright.sync_api import sync_playwright

KEY, OUT = Path(sys.argv[1]), Path(sys.argv[2]); WEEK = sys.argv[3] if len(sys.argv) > 3 else "12/4/2026"
PW = (KEY / "settings.txt").read_text(encoding="utf-8").split()[0]; FE = "http://localhost:3000"
OUT.mkdir(parents=True, exist_ok=True)
JS = r"""() => { const q = s => document.querySelector(s); const b = s => { const e = q(s); if (!e) return null; const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, h: r.height, left: r.left, right: r.right}; };
  const sw = q('.wk-sheetwrap'); return {iw: innerWidth, ih: innerHeight, docH: document.documentElement.scrollHeight, bodyScrollY: (document.scrollingElement || document.documentElement).scrollHeight,
   header: b('.axh-scroll'), sheet: b('.wk-sheetwrap'), recnav: b('.axs-recnav'), status: b('.axs-statusbar'), sheetScrolls: sw ? sw.scrollHeight > sw.clientHeight + 1 : null,
   recText: q('.axs-recnav') ? q('.axs-recnav').innerText.replace(/\s+/g, ' ') : null, statusText: q('.axs-statusbar') ? q('.axs-statusbar').innerText.replace(/\s+/g, ' ') : null,
   headerButtons: document.querySelectorAll('.axh-scroll button, .axh-scroll select, .axh-scroll input').length}; }"""
RES = []
def chk(name, ok, detail=""):
    RES.append(bool(ok)); print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)
with sync_playwright() as p:
    br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
    for (w, h) in [(1920, 1080), (1600, 900), (1366, 768), (1280, 720)]:
        ctx = br.new_context(viewport={"width": w, "height": h}); pg = ctx.new_page()
        pg.goto(f"{FE}/login", wait_until="networkidle"); pg.locator("#site-password").fill(PW); pg.get_by_role("button", name="Enter").click(); pg.wait_for_timeout(3000)
        # round 71: the week box refuses typing as Access does (txtAssignDate_KeyDown), so the week is opened by its address
        pg.goto(f"{FE}/tracking/week?week=" + "%s-%02d-%02d" % (WEEK.split("/")[2], int(WEEK.split("/")[0]), int(WEEK.split("/")[1])), wait_until="networkidle"); pg.wait_for_timeout(5000)
        if pg.locator("[role=alertdialog]").count(): pg.locator("[role=alertdialog] button").first.click()
        for state in ("empty", "populated"):
            if state == "populated":
                cs = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first; cs.select_option(label="The Ryan Company"); pg.wait_for_timeout(6000)
            m = pg.evaluate(JS); tag = f"{w}x{h} {state}"
            chk(f"{tag}: the page does not scroll (document height = window height)", m["docH"] <= h, f"{m['docH']} vs {h}")
            chk(f"{tag}: Record navigator fully visible", m["recnav"] and m["recnav"]["bottom"] <= h + 0.5 and m["recnav"]["top"] >= 0, f"{m['recnav']['top']:.0f}-{m['recnav']['bottom']:.0f}")
            chk(f"{tag}: Form View / zoom strip fully visible at the bottom", m["status"] and m["status"]["bottom"] <= h + 0.5 and "Form View" in m["statusText"] and "100%" in m["statusText"], f"{m['status']['top']:.0f}-{m['status']['bottom']:.0f} '{m['statusText']}'")
            chk(f"{tag}: totals shown in the navigator", "Assignments:" in m["recText"] and "Total Hours:" in m["recText"] and "Estimated Invoice:" in m["recText"], m["recText"][-80:])
            sc = min(1.0, w / 1876)   # round 69: a window narrower than the form (1872 px + border) scales the whole form to fit, like Access on a smaller screen
            chk(f"{tag}: header keeps its 302 px design height x scale {sc:.3f} and its controls", m["header"] and abs(m["header"]["h"] - 302 * sc) < 2 and m["headerButtons"] >= 50, f"{m['header']['h']:.0f}px, {m['headerButtons']} controls")
            chk(f"{tag}: the sheet has usable height", m["sheet"]["h"] >= 80, f"{m['sheet']['h']:.0f}px")
            if state == "populated":
                chk(f"{tag}: the sheet scrolls by itself (rows exceed its height)", m["sheetScrolls"] is True)
                pg.evaluate("() => document.querySelector('.wk-sheetwrap').scrollTo({top: 1e6})"); pg.wait_for_timeout(300)
                m2 = pg.evaluate(JS); chk(f"{tag}: after scrolling the sheet to its end, the bars are still pinned", m2["recnav"]["bottom"] <= h + 0.5 and m2["status"]["bottom"] <= h + 0.5 and m2["docH"] <= h)
                pg.evaluate("() => document.querySelector('.wk-sheetwrap').scrollTo({top: 0})")
            pg.screenshot(path=str(OUT / f"r61_{w}x{h}_{state}.png"))
        ctx.close()
    br.close()
print(f"{sum(RES)}/{len(RES)} passed")
sys.exit(0 if all(RES) else 1)
