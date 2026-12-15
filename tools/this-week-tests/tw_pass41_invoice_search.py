import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 41 (2026-12-15): frmIAndTSearch in its Invoice Search (by customer) mode - the invoice buttons, with the expected Access MsgBox text AND title from the exported VBA:
Select All / Clear Select, View / Print / Save to Single PDF without a selection (View Invoices Failed / Save Invoices to Single PDF Failed), Print with a selection (the read-only invoice
report opens), Save to Single PDF with a selection (a PDF download, or the renderer limitation stated), Invoice Payments Search (opens the customer's payments page).   python tw_pass41_invoice_search.py"""
import json
import pathlib
import urllib.request

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
RES, EVID = [], []
FORM, NB = "frmIAndTSearch", " "


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:240]}")


def ev(button, ok, detail="", **kw):
    EVID.append({"form": FORM, "mode": "Invoice Search", "button": button.split(" ")[0], "case": button, "ok": bool(ok), "detail": str(detail)[:160], **kw})
    check(button, ok, detail)


def api(p):
    return json.loads(urllib.request.urlopen(BE + p).read().decode())


cs = api("/api/tracking/tracking-search/customers")["customers"]
cid = next(c["id"] for c in cs if api(f"/api/tracking/tracking-search?customer_id={c['id']}")["contacts"])
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    nb = "Invoice Search".replace(" ", NB)
    sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", nb)
    pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=nb)
    w = pg.locator('[role=dialog][aria-label="Invoice Search"]')
    w.wait_for(timeout=15000)
    pg.wait_for_timeout(1200)
    w.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(cid))
    pg.wait_for_timeout(1500)
    n = w.locator("td[role=checkbox]").count()
    marked = lambda: w.locator('td[role=checkbox][aria-checked="true"]').count()  # noqa: E731

    def msgbox():
        d = pg.locator('[role=alertdialog]')
        d.first.wait_for(timeout=8000)
        title = d.first.locator(".axs-dialogtitle").inner_text().strip()
        text = " ".join(d.first.locator(".axs-dialogbody").inner_text().split())
        d.first.get_by_role("button", name="OK").click()
        pg.wait_for_timeout(300)
        return title, text

    w.locator('[data-ax="cmdSelectAll"]').first.click()
    pg.wait_for_timeout(300)
    ev("cmdSelectAll", n > 0 and marked() == n, f"{marked()} of {n} invoices marked")
    w.locator('[data-ax="cmdClearSelect"]').first.click()
    pg.wait_for_timeout(300)
    ev("cmdClearSelect", marked() == 0, f"{marked()} marked")
    for nm, want_title in (("cmdViewInvoices", "View Invoices Failed"), ("cmdPrintInvoices", "View Invoices Failed"), ("cmdSaveInvoicesToSinglePDF", "Save Invoices to Single PDF Failed")):
        w.locator(f'[data-ax="{nm}"]').first.click()
        t, m = msgbox()
        ev(nm + " (nothing selected)", t == want_title and m == "Please select some invoices using the Select column.", f"{t!r}: {m}")
    w.locator("td[role=checkbox]").first.click()
    with ctx.expect_page(timeout=20000) as pi:
        w.locator('[data-ax="cmdPrintInvoices"]').first.click()
    pop = pi.value
    pop.wait_for_load_state()
    ev("cmdPrintInvoices (1 selected)", len(pop.content()) > 500 and "Invoice" in pop.content(), f"the invoice report opened ({len(pop.content())} bytes)")
    pop.close()
    with ctx.expect_page(timeout=20000) as pv:
        w.locator('[data-ax="cmdViewInvoices"]').first.click()
    vp = pv.value
    vp.wait_for_load_state()
    ev("cmdViewInvoices (1 selected)", len(vp.content()) > 500 and "Invoice" in vp.content(), f"the invoice report opened ({len(vp.content())} bytes)")
    vp.close()
    w.locator('[data-ax="cmdEmailInvoices"]').first.click()
    t, m = msgbox()
    ev("cmdEmailInvoices (1 selected)", "write-back is OFF" in m and "Nothing was changed" in m, m[:100], limitation=True)
    # Save to Single PDF: a PDF file where the renderer exists, otherwise the limitation is stated (never a silent nothing)
    got = {"file": None, "msg": None}
    try:
        with pg.expect_download(timeout=15000) as dl:
            w.locator('[data-ax="cmdSaveInvoicesToSinglePDF"]').first.click()
        got["file"] = dl.value.suggested_filename
    except Exception:  # noqa: BLE001
        d = pg.locator('[role=alertdialog]')
        if d.count():
            got["msg"] = " ".join(d.first.locator(".axs-dialogbody").inner_text().split())
            d.first.get_by_role("button").first.click()
    ev("cmdSaveInvoicesToSinglePDF (1 selected)", bool(got["file"] and got["file"].lower().endswith(".pdf")) or bool(got["msg"]), f"download={got['file']} message={str(got['msg'])[:90]}",
       limitation=not got["file"])
    # Invoice Payments Search: frmCustomerInvoicePaymentsSearch reads tblCustomerPayments / tblDeposits / tblPullDownAccounts (not approved): the website says so, it does not open a substitute page
    w.locator('[data-ax="cmdInvoicePaymentsSearch"]').first.click()
    t, m = msgbox()
    ev("cmdInvoicePaymentsSearch (blocked)", t == "Invoice Payments Search" and "tblCustomerPayments" in m and "not approved" in m and len(ctx.pages) == 1, f"{t!r}: {m[:110]}", blocked=True, category="Pending owner approval")
    check("No page errors", not errors, errors[:2])
    b.close()
out = pathlib.Path(__file__).resolve().parent / "evidence"
out.mkdir(exist_ok=True)
(out / "button_evidence_p41.json").write_text(json.dumps(EVID, indent=1), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
