"""Round 72 browser check for This Week (shared password, real-data mirror, search-only). Read-only.

Compares what the PAGE draws with what the API sent, by the Access rules:
  1 sheet lines:  a blank line, the job header, two blank lines + header on a new job, ONE blank line when the grade OR Nz(BillRate,0)
                  changes (FillTrackingEditHolding), two blank lines at the end
  2 money cells:  Bill Rate and Invoice Amount cells = "$#,##0.00;($#,##0.00)" of the value; an empty value is an empty cell
  3 totals row:   the Invoice Amount sum = the exact sum of the row values
  4 calc boxes:   TIA, the tracking profit and CPM (Percent, 2 decimals) = totals of the API (empty when the API sends null)
  5 city / cell:  the City and Cell # cells show the values saved on the assignment
  6 header:       Total Owed ("$#,##0.00;($#,##0.00)") and Oldest Invoice (Standard, 0 decimals)
  7 no write request is sent

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r72_this_week.py <key dir> on|off [customer] [mm/dd/yyyy]
       on  = the stack runs with SHARED_FINANCIALS=true (values must show);  off = false (every money cell and box must be empty)
Prints counts only - never a name, a phone number or an amount.
"""
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS, MODE = Path(sys.argv[1]), sys.argv[2]
CUSTOMER = sys.argv[3] if len(sys.argv) > 3 else "The Ryan Company"
WEEK = sys.argv[4] if len(sys.argv) > 4 else "12/4/2026"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
ISO = "%s-%02d-%02d" % (WEEK.split("/")[2], int(WEEK.split("/")[0]), int(WEEK.split("/")[1]))
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)
    print(("PASS " if ok else "FAIL ") + msg)


def cur(v):
    """Format "$#,##0.00;($#,##0.00)": half-up to cents, negatives in parentheses, empty for Null."""
    if v is None:
        return ""
    d = Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = f"{abs(d):,.2f}"
    return f"(${s})" if d < 0 else f"${s}"


def pct(v):
    return "" if v is None else f"{(Decimal(str(v)) * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}%"


def lines(rows):
    """FillTrackingEditHolding (text compared without regard to case; the grade / rate memory is not reset on a new job)."""
    if not rows:
        return [], 0
    low = lambda s: (s or "").lower()
    out, job, grade, bill, rate_only = ["blank", "header"], rows[0]["job"], rows[0]["grade"], rows[0]["bill_rate"] or 0, 0
    out.append("row")
    for r in rows[1:]:
        rate = r["bill_rate"] or 0
        if low(r["job"]) != low(job):
            out += ["blank", "blank", "header"]; job = r["job"]
        elif low(r["grade"]) != low(grade) or rate != bill:
            rate_only += low(r["grade"]) == low(grade)
            out.append("blank"); grade, bill = r["grade"], rate
        out.append("row")
    return out + ["blank", "blank"], rate_only


def main():
    writes = []
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        pg = br.new_context(viewport={"width": 1366, "height": 768}).new_page()
        pg.on("request", lambda rq: writes.append((rq.method, rq.url)) if rq.method not in ("GET", "HEAD", "OPTIONS") else None)
        pg.goto(f"{FE}/login", wait_until="networkidle")
        pg.locator("#site-password").fill(PW)
        pg.get_by_role("button", name="Enter").click()
        pg.wait_for_timeout(3000)
        pg.goto(f"{FE}/tracking/week?week={ISO}", wait_until="networkidle")
        pg.wait_for_timeout(4000)
        if pg.locator("[role=alertdialog]").count():
            pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
        sel = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first
        sel.select_option(label=CUSTOMER)
        pg.wait_for_timeout(6000)
        cid = sel.input_value()
        api = pg.evaluate("""async ([week, cid]) => {
            const tok = Object.keys(localStorage).map((k) => localStorage.getItem(k)).find((v) => v && v.split('.').length === 3);
            const r = await fetch(`/api/tracking/edit-screen?week=${week}&customer_id=${cid}`, { headers: { Authorization: `Bearer ${tok}` } });
            return r.ok ? await r.json() : { error: r.status };
        }""", [ISO, cid])
        check("rows" in api and len(api["rows"]) > 0, f"the API answers with assignments ({len(api.get('rows', []))})")
        rows = api["rows"]
        dom = pg.evaluate("""() => {
            const t = document.querySelector('tr.axs-newrow').closest('table');
            const heads = [...t.querySelectorAll('thead tr:first-child th')].map((th) => th.getAttribute('data-col'));
            const body = [...t.querySelectorAll('tbody tr')].filter((tr) => /wk-(datarow|blankrow|hdrrow)/.test(tr.className)).map((tr) => ({
                kind: tr.classList.contains('wk-datarow') ? 'row' : tr.classList.contains('wk-hdrrow') ? 'header' : 'blank',
                cells: tr.classList.contains('wk-datarow') ? [...tr.children].map((td) => td.innerText.trim()) : [] }));
            const tot = {}; document.querySelectorAll('[data-testid="totals-row"] td[data-total]').forEach((td) => { tot[td.getAttribute('data-total')] = td.innerText.trim(); });
            const box = (n) => { const e = document.querySelector(`[data-ax="${n}"]`); return e ? (e.value !== undefined && e.tagName !== 'SPAN' ? e.value : e.innerText).trim() : null; };
            return { heads, body, tot, tia: box('txtTIA'), profit: box('txtTotalWccTrackingProfit'), cpm: box('txtCPM'), owed: box('txtTotalOpenBalance'), aging: box('txtMaxOfAging') };
        }""")
        want, rate_only = lines(rows)
        got = [b["kind"] for b in dom["body"]]
        check(got == want, f"sheet lines follow the Access rule ({len(got)} drawn, {len(want)} expected; {rate_only} blank line(s) come from a bill-rate change alone)")
        data = [b["cells"] for b in dom["body"] if b["kind"] == "row"]
        col = {h: i for i, h in enumerate(dom["heads"]) if h}

        def cells(ctl):
            i = col.get(ctl)
            return None if i is None else [c[i] for c in data]

        bill, inv = cells("txtBillRate"), cells("txtInvoiceAmount")
        if bill is not None:
            check(bill == [cur(r["bill_rate"]) for r in rows], f"Bill Rate cells show the value in the Access currency format ({sum(1 for x in bill if x)} filled of {len(bill)})")
        if inv is not None:
            check(inv == [cur(r["invoice_amount"]) for r in rows], f"Invoice Amount cells: currency format, an empty amount is an empty cell ({sum(1 for x in inv if x)} filled of {len(inv)})")
        city, cell = cells("txtEmCity"), cells("txtEmMobilePhone") or cells("txtCell #")
        if city is not None:
            check(city == [(r["city"] or "").strip() for r in rows], f"City cells show the city saved on the assignment ({sum(1 for x in city if x)} filled of {len(city)})")
        if cell is not None:
            check(cell == [(r["cell"] or "").strip() for r in rows], f"Cell # cells show the number saved on the assignment ({sum(1 for x in cell if x)} filled of {len(cell)})")
        vals = [Decimal(str(r["invoice_amount"])) for r in rows if r["invoice_amount"] is not None]
        if "InvoiceAmount" in dom["tot"]:
            check(dom["tot"]["InvoiceAmount"] == (cur(sum(vals, Decimal(0))) if vals else ""), "the Totals row Invoice Amount = the exact sum of the rows")
        t = api["totals"]
        check(dom["tia"] == cur(t["total_invoice"]), "TIA box = Sum(InvoiceAmount) in the Access currency format")
        check(dom["profit"] == cur(t["total_wcc_tracking_profit"]), "tracking-profit box = Sum(WccTrackingProfit) in the Access currency format")
        check(dom["cpm"] == pct(t["cpm"]), "CPM box = profit / TIA as Percent with 2 decimals")
        info = api.get("customer_info") or {}
        if info.get("qb_available"):
            check(dom["owed"] == cur(info.get("total_owed")), "Total Owed box = the customer's QuickBooks summary balance (currency), empty when there is none")
            ag = info.get("oldest_invoice_aging")
            check(dom["aging"] == ("" if ag is None else f"{int(ag):,}"), "Oldest Invoice box = the largest Aging (Standard, 0 decimals)")
        money_shown = sum(1 for x in (bill or []) + (inv or []) if x) + sum(1 for x in (dom["tia"], dom["profit"], dom["cpm"], dom["owed"] or "") if x)
        if MODE == "on":
            check(money_shown > 0 and "$" in "".join((bill or []) + (inv or []) + [dom["tia"]]), f"SHARED_FINANCIALS on: money values are shown ({money_shown} cells / boxes)")
        else:
            check(money_shown == 0 and rate_only == 0, "SHARED_FINANCIALS off: every money cell and box is empty and no blank line reveals a rate change")
        bad = [w for w in writes if "/api/auth/unlock" not in w[1] and "/api/tracking/presence" not in w[1]]
        check(not bad, f"no write request other than the sign-in and the presence heartbeat was sent ({len(bad)})")
        br.close()
    print(f"{'ALL PASSED' if not fails else str(len(fails)) + ' FAILED'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
