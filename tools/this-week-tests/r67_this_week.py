"""Round 67 browser check for This Week (shared password, real-data mirror, search-only, SHARED_FINANCIALS=false). Read-only.

  1 totals row:  the datasheet Totals row has a cell under every visible column; Total Hours / Overtime / Regular show the Sum of the
                 sheet's values (as the API gives them), Semus the Count, and the financial sums are blank (withheld)
  2 record box:  "Record X of N" counts every sheet line (blank and job-header lines included), N = the number of <tbody> lines
  3 timesheet:   the HL / HL CV cells show the stored text (never a lone "#")
  4 views:       04 Invoice keeps the columns of the previous view that it does not list (RestoreDatasheetColumnInfo)

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r67_this_week.py <key dir> [customer] [mm/dd/yyyy]
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS = Path(sys.argv[1])
CUSTOMER = sys.argv[2] if len(sys.argv) > 2 else "The Ryan Company"
WEEK = sys.argv[3] if len(sys.argv) > 3 else "12/4/2026"
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE = "http://localhost:3000"
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)
    print(("PASS " if ok else "FAIL ") + msg)


def login(pg):
    pg.goto(f"{FE}/login", wait_until="networkidle")
    pg.locator("#site-password").fill(PW)
    pg.get_by_role("button", name="Enter").click()
    pg.wait_for_timeout(3000)


def open_sheet(pg):
    # round 71: the week box refuses typing as Access does (txtAssignDate_KeyDown), so the week is opened by its address
    pg.goto(f"{FE}/tracking/week?week=" + "%s-%02d-%02d" % (WEEK.split("/")[2], int(WEEK.split("/")[0]), int(WEEK.split("/")[1])), wait_until="networkidle")
    pg.wait_for_timeout(4000)
    if pg.locator("[role=alertdialog]").count():
        pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)
    pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(label=CUSTOMER)
    pg.wait_for_timeout(5000)


def main():
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        pg = br.new_context(viewport={"width": 1366, "height": 768}).new_page()
        login(pg)
        pg.goto(f"{FE}/tracking/week", wait_until="networkidle"); pg.wait_for_timeout(2500)       # no customer chosen yet
        empty_bar = pg.locator(".wk-totals").inner_text()
        check("$" not in empty_bar, f"with no customer the bottom bar shows no dollar value ({' '.join(empty_bar.split())[:60]})")
        open_sheet(pg)
        data_rows = pg.locator("tr.wk-datarow").count()
        lines = pg.locator("tbody tr.wk-datarow, tbody tr.wk-blankrow, tbody tr.wk-hdrrow").count()
        check(data_rows > 0, f"the sheet shows assignments ({data_rows})")
        tot = pg.locator('[data-testid="totals-row"]')
        sheet = pg.locator("tr.axs-newrow").locator("xpath=ancestor::table[1]")
        cols = sheet.locator("thead tr").first.locator("th").count()
        spans = sum(int(td.get_attribute("colspan") or 1) for td in tot.locator("td").all())
        check(spans == cols, f"the Totals row covers every column ({spans} / {cols})")
        lbl = tot.locator("td[data-total-label]")
        check(lbl.count() == 1 and lbl.first.inner_text().strip() == "Total" and lbl.first.evaluate("e => e.scrollWidth <= e.clientWidth"),
              "the Totals row shows the whole word 'Total' (not cut off)")
        # the Totals row stays at the bottom of the datasheet while the rows scroll (Access datasheet Totals row)
        sheet_box = pg.locator(".wk-sheetwrap").bounding_box(); pg.evaluate("document.querySelector('.wk-sheetwrap').scrollTop = 0"); pg.wait_for_timeout(300)
        tb = tot.bounding_box()
        check(tb is not None and sheet_box is not None and sheet_box["y"] < tb["y"] and tb["y"] + tb["height"] <= sheet_box["y"] + sheet_box["height"] + 1,
              "the Totals row is visible at the bottom of the datasheet without scrolling to the end")
        th = tot.locator('td[data-total="TotalHours"]')
        if th.count():
            check(th.first.inner_text().strip() != "", "Total Hours shows its Sum in the Totals row")
        sem = tot.locator('td[data-total="Semus"]')
        if sem.count():
            check(sem.first.inner_text().strip().isdigit(), "Semus shows its Count in the Totals row")
        inv = tot.locator('td[data-total="InvoiceAmount"]')
        if inv.count():
            check(inv.first.inner_text().strip() == "", "the Invoice Amount Sum is blank (withheld for the shared password)")
        box = pg.locator('input[aria-label="Record position"]').input_value()
        check(box == f"1 of {lines}", f'"Record" box counts every sheet line: "{box}" (lines {lines}, assignments {data_rows})')
        bar = pg.locator(".wk-totals").inner_text()
        check("$" not in bar, f"the bottom bar shows no dollar value for the shared password ({' '.join(bar.split())[:60]})")
        hl = [t.strip() for t in pg.locator("tr.wk-datarow td.wk-center").all_inner_texts()]
        check("#" not in hl, "no timesheet cell shows a lone '#'")
        # 04 Invoice after 01 Tracking keeps 01's visible columns that 04 does not list
        pg.locator('[role=tab]', has_text="S Admin").first.click(); pg.wait_for_timeout(500)
        pg.locator('input[aria-label="View name"]').first.fill("04 Invoice")
        pg.wait_for_timeout(3000)
        n_inv = sheet.locator("thead tr").first.locator("th").count()
        check(n_inv - 1 > 19, f"04 Invoice shows more than its 19 listed columns after the previous view ({n_inv - 1} data columns)")
        br.close()
    print(f"{'ALL PASSED' if not fails else str(len(fails)) + ' FAILED'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
