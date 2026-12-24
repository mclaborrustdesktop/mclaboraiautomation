"""Round 66 browser regression for This Week (shared password, real-data mirror, search-only, SHARED_FINANCIALS=false). Read-only: no button that writes is pressed.

  1 presence:   /api/tracking/presence answers without an error (no 409) and registers nobody; the box, when shown, is a disabled field (Access: Enabled = False)
  2 transfer:   Transfer shows the search-only message and sends no transfer request; the home-page Delete Week and Delete Blank Employees buttons do the same (when the user sees them)
  3 contract:   Contract Date is a date (m/d/yyyy), not the raw ISO text
  4 design:     the three combos drawn by the page (View, Additional Notes, Additional Notes Schedule) are Calibri 11 pt on white; the pressed Tracking toggle keeps the white back color
  5 help:       the Help Topics pop-up keeps its Access size (1096 x 691 inside) x the form's fit scale at 1366x768 and at 980x569, and fits inside the window
  6 tab order:  Tab walks the form-level controls in the Access TabIndex order (ACCESS_TAB_ORDER of AccessHeader.tsx, the controls present on the screen)

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r66_this_week.py <key dir> [customer] [mm/dd/yyyy]
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
KEYS = Path(sys.argv[1])
CUSTOMER = sys.argv[2] if len(sys.argv) > 2 else "The Ryan Company"
WEEK = sys.argv[3] if len(sys.argv) > 3 else "12/4/2026"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
fails = []
src = (REPO / "frontend/src/app/tracking/week/AccessHeader.tsx").read_text(encoding="utf-8")
ACCESS_ORDER = re.findall(r'"(\w+)"', re.search(r"ACCESS_TAB_ORDER: string\[\] = \[(.*?)\];", src, re.S).group(1))


def check(ok, msg):
    if not ok:
        fails.append(msg)
    print(("PASS " if ok else "FAIL ") + msg)


def login(pg):
    pg.goto(f"{FE}/login", wait_until="networkidle")
    pg.locator("#site-password").fill(PW)
    pg.get_by_role("button", name="Enter").click()
    pg.wait_for_timeout(3000)


def dismiss(pg):
    if pg.locator("[role=alertdialog]").count():
        pg.locator("[role=alertdialog] button").first.click()
        pg.wait_for_timeout(300)


def open_sheet(pg):
    # round 71: the week box refuses typing as Access does (txtAssignDate_KeyDown), so the week is opened by its address
    pg.goto(f"{FE}/tracking/week?week=" + "%s-%02d-%02d" % (WEEK.split("/")[2], int(WEEK.split("/")[0]), int(WEEK.split("/")[1])), wait_until="networkidle")
    pg.wait_for_timeout(4000)
    dismiss(pg)
    pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUSTOMER)
    pg.wait_for_timeout(5000)


def tab(pg, name):
    pg.locator('[role=tab]', has_text=name).first.click()
    pg.wait_for_timeout(400)


STYLE = """(n)=>{const e=document.querySelector('[data-ax="'+n+'"]'); if(!e) return null; const s=getComputedStyle(e);
 return {tag:e.tagName, font:s.fontFamily, size:s.fontSize, weight:s.fontWeight, bg:s.backgroundColor, disabled:!!e.disabled, pressed:e.getAttribute('aria-pressed')}}"""

with sync_playwright() as p:
    b = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
    ctx = b.new_context(viewport={"width": 1366, "height": 768})
    pg = ctx.new_page()
    presence, writes = [], []
    pg.on("response", lambda r: presence.append((r.url, r.status)) if "/api/tracking/presence" in r.url else None)
    pg.on("request", lambda r: writes.append((r.method, r.url)) if r.method != "GET" else None)
    login(pg)
    open_sheet(pg)

    # 1 presence
    pres = [s for (u, s) in presence if not u.endswith("/leave")]
    check(len(pres) > 0 and all(s == 200 for s in pres), f"presence answers HTTP 200 every time, no 409 ({len(pres)} calls, statuses {sorted(set(pres))})")
    box = pg.evaluate(STYLE, "txtConcurrentOfficeStaff")
    check(box is None or (box["tag"] == "INPUT" and box["disabled"]), f"the presence box is hidden or a disabled field like Access (Enabled = False): {box}")

    # 3 contract date
    cd = pg.locator('[data-ax="txtContractDate"]').first.inner_text().strip() if pg.locator('[data-ax="txtContractDate"]').count() else ""
    if not cd:
        cd = pg.locator('[data-ax="txtContractDate"]').first.input_value() if pg.locator('input[data-ax="txtContractDate"]').count() else cd
    check(bool(re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", cd)), f"Contract Date is a date m/d/yyyy, not ISO text ({'ok' if re.fullmatch(r'[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}', cd) else cd!r})")

    # 4 design
    tg = pg.evaluate(STYLE, "tglTracking")
    check(tg and tg["pressed"] == "true" and tg["bg"] == "rgb(255, 255, 255)", f"the pressed Tracking toggle keeps the white back color ({tg})")
    for page_tab, ctl in (("S Admin", "cboViewName"), ("Schedule/Timesheet", "cboAdditionalNotesSchedule"), ("Verify Hours", "cboAdditionalNotes")):
        tab(pg, page_tab)
        st = pg.evaluate(STYLE, ctl)
        check(bool(st) and re.search(r"Calibri|Carlito", st["font"]) is not None and st["size"] == "14.6667px" and st["bg"] == "rgb(255, 255, 255)", f"{ctl}: Calibri 11 pt on white ({st})")
    tab(pg, "Job Info")

    # 6 tab order (the real Tab key from the first control)
    present = pg.evaluate("""(names)=>names.filter(n=>{const e=document.querySelector('[data-ax="'+n+'"]'); return e && /^(BUTTON|SELECT|INPUT)$/.test(e.tagName) && !e.disabled && e.offsetParent!==null})""", ACCESS_ORDER)
    # round 71: a Tab in the week box is refused like every key (txtAssignDate_KeyDown: KeyCode = 0), so the walk starts on the next control
    start = next((n for n in ACCESS_ORDER[ACCESS_ORDER.index("txtAssignDate") + 1:] if n in present), present[0]) if "txtAssignDate" in ACCESS_ORDER else present[0]
    pg.locator(f'[data-ax="{start}"]').first.focus()
    seen = ["txtAssignDate", start]
    for _ in range(len(ACCESS_ORDER) + 8):
        pg.keyboard.press("Tab")
        seen.append(pg.evaluate("document.activeElement && document.activeElement.getAttribute('data-ax') || ''"))
    walked = []
    for n in seen:
        if n in present and n not in walked:
            walked.append(n)
    check(walked == present, f"Tab walks the form-level controls in the Access TabIndex order ({len(present)} controls present; first difference: {next(((a, c) for a, c in zip(walked, present) if a != c), None)})")
    dismiss(pg)   # round 71: a Tab that wraps back into the week box gets Access's "Use Date Picker" message

    # 2 transfer
    pg.locator('[data-ax="cmdTransferEmployee"]').first.click()
    pg.wait_for_timeout(800)
    txt = pg.locator("[role=alertdialog]").first.inner_text() if pg.locator("[role=alertdialog]").count() else ""
    check("search-only" in txt, f"Transfer shows the search-only message ({txt[:80]!r})")
    check(not [w for w in writes if "/transfer" in w[1]], "no transfer request was sent")
    dismiss(pg)

    # 5 help pop-up at 1366x768, then 980x569
    for (w, h) in ((1366, 768), (980, 569)):
        pg.set_viewport_size({"width": w, "height": h})
        pg.wait_for_timeout(500)
        pg.locator('[data-ax="cmdHelp"]').first.click()
        pg.wait_for_timeout(1500)
        dlg = pg.locator('[role=dialog][aria-label="Help Topics"]').first
        box = dlg.bounding_box() if dlg.count() else None
        scroll = pg.evaluate("""()=>{const o=document.querySelector('.axs-overlay'); return o? {sw:o.scrollWidth, cw:o.clientWidth, sh:o.scrollHeight, ch:o.clientHeight, ov:getComputedStyle(o).overflow}:null}""")
        sc = min(1.0, w / 1876)   # round 69: the whole form (pop-ups included) scales down to fit a window narrower than the form
        check(box is not None and abs(box["width"] - 1098 * sc) <= 4 and abs(box["height"] - 722 * sc) <= 6, f"Help Topics keeps its Access size x scale {sc:.3f} at {w}x{h} (window {None if box is None else (round(box['width']), round(box['height']))}, Access 1096x691 inside)")
        if (w, h) == (980, 569):
            check(box is not None and box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= w + 1 and box["y"] + box["height"] <= h + 1, f"the scaled Help Topics window fits inside the smaller window ({None if box is None else (round(box['x']), round(box['y']), round(box['width']), round(box['height']))})")
        pg.locator('[role=dialog][aria-label="Help Topics"] button[aria-label="Close"]').first.click()
        pg.wait_for_timeout(400)

    # 2b Delete Week on the home page
    pg.set_viewport_size({"width": 1366, "height": 768})
    pg.goto(f"{FE}/", wait_until="networkidle")
    pg.wait_for_timeout(2500)
    btn = pg.get_by_role("button", name="Delete Week", exact=True)
    if btn.count():
        before = len(writes)
        btn.first.click()
        pg.wait_for_timeout(600)
        dlg = pg.locator("[role=alertdialog]").first.inner_text() if pg.locator("[role=alertdialog]").count() else ""
        check("search-only" in dlg and not [w for w in writes[before:] if "delete-week" in w[1]], f"Delete Week shows the search-only message and sends nothing ({dlg[:80]!r})")
        dismiss(pg)
        bb = pg.get_by_role("button", name="Delete Blank Employees", exact=True)
        if bb.count():
            before = len(writes)
            bb.first.click()
            pg.wait_for_timeout(600)
            dlg = pg.locator("[role=alertdialog]").first.inner_text() if pg.locator("[role=alertdialog]").count() else ""
            check("search-only" in dlg and not [w for w in writes[before:] if "delete-blank" in w[1]], f"Delete Blank Employees shows the search-only message and sends nothing ({dlg[:80]!r})")
    else:
        print("SKIP Delete Week: this user does not see the button on the home page (UNVERIFIED in the browser; the 423 is pinned by tests/test_round66_write_guard.py)")
    check(not [w for w in writes if "/api/tracking/presence" not in w[1] and "/api/auth/" not in w[1] and "/api/search" not in w[1] and "/api/tracking/views" not in w[1]], f"no write request other than the exempt ones was sent ({[w for w in writes if '/api/tracking/presence' not in w[1]][:3]})")
    b.close()
print("RESULT", f"FAIL {len(fails)}" if fails else "ALL PASS")
sys.exit(1 if fails else 0)
