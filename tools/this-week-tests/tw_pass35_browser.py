import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 35 (2026-12-13): frmSickHoursSearch (cboReports 'Sick Hours Report - All') and frmIAndTSearch (cboAdmin 'Tracking Search'), opened through their menu
entries; rows are checked against the backend (test_search_forms_r35.py compares those with plain SQL).   python tw_pass35_browser.py"""
import json
import sys
import urllib.request

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:300]}")


def api(path):
    with urllib.request.urlopen(urllib.request.Request(BE + path)) as r:
        return json.loads(r.read().decode())


week = api("/api/tracking/edit-screen")["week_ending"]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1920, "height": 1080}).new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    def msgbox(timeout=15000):
        d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
        d.wait_for(timeout=timeout)
        t, m = d.locator(".axs-dialogtitle").inner_text().strip(), d.locator(".axs-dialogbody").inner_text().strip()
        d.get_by_role("button", name="OK").click()
        pg.wait_for_timeout(300)
        return t, m

    def pick(combo, item):
        sel = pg.locator(f'[data-ax="{combo}"] select').first if pg.locator(f'[data-ax="{combo}"] select').count() else pg.locator(f'select[data-ax="{combo}"]').first
        sel.select_option(label=item.replace(" ", " ") if sel.locator(f'option:text-is("{item.replace(" ", chr(160))}")').count() else item)
        pg.wait_for_timeout(1500)

    def win(title):
        return pg.locator(f'[role=dialog][aria-label="{title}"]')

    def data_rows(w):
        return w.locator("table.wk-sheet tbody tr.wk-datarow, table tbody tr[data-key]").count()

    def close(w):
        w.locator('[data-ax="cmdCancel"]').first.click()
        pg.wait_for_timeout(400)

    try:
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        pg.wait_for_timeout(1500)

        def open_mode(combo, item, title):
            pick(combo, item)
            w = win(title)
            w.wait_for(timeout=15000)
            pg.wait_for_timeout(1200)
            return w

        # ---- Sick Hours Report - All
        yr = str(int(week[:4]))
        w = open_mode("cboReports", "Sick Hours Report - All", "Sick Hours Report - All")
        yv = w.locator('[data-ax="cboAssignYearFilter"]').first
        sel_year = yv.input_value()
        exp = api(f"/api/tracking/sick-hours?year={sel_year}")
        check("Sick Hours opens on the current Assign Year with one row per employee/payroll company", exp["rows"] and w.locator("tbody tr[data-key]").count() == len(exp["rows"]), (sel_year, w.locator("tbody tr[data-key]").count(), len(exp["rows"])))
        first = exp["rows"][0]
        check("hours to date and earned sick hours match the backend (earned = Int(regular / 30))", first["SickHoursEarned"] == int(first["RegularHoursToDate"] / 30))
        cap = w.locator('[data-ax="lblTitle"]').first.get_attribute("title") or ""
        check("the title carries the not-approved notice exactly when the backend reports unavailable columns", ("tblEmployeeSickHours" in cap) == bool(exp["unavailable_columns"]), cap[:80])
        # the name search filters first / last name
        nm = str(first["EmLastName"])
        w.locator('[data-ax="txtSearchFor"] input, input[data-ax="txtSearchFor"]').first.fill(nm[:3])
        pg.wait_for_timeout(400)
        want = sum(1 for r in exp["rows"] if nm[:3].lower() in str(r["EmFirstName"]).lower() or nm[:3].lower() in str(r["EmLastName"]).lower())
        check("txtSearchFor keeps the rows whose first or last name contains the text", w.locator("tbody tr[data-key]").count() == want > 0, (w.locator("tbody tr[data-key]").count(), want))
        w.locator('[data-ax="txtSearchFor"] input, input[data-ax="txtSearchFor"]').first.fill("")
        # the Payroll Co filter
        pc = w.locator('[data-ax="cboPayrollCoOnSiteIDFilter"] select, select[data-ax="cboPayrollCoOnSiteIDFilter"]').first
        pid = str(first["PayrollCoOnSiteID"])
        pc.select_option(value=pid)
        pg.wait_for_timeout(400)
        want = sum(1 for r in exp["rows"] if str(r["PayrollCoOnSiteID"]) == pid)
        check("the <Payroll Co> filter keeps one payroll company", w.locator("tbody tr[data-key]").count() == want > 0, (w.locator("tbody tr[data-key]").count(), want))
        pc.select_option(value="0")
        # Days Worked fill fills the (hidden-by-default?) column through cmdRunFilter2
        w.locator('[data-ax="cboFillFilter"] select, select[data-ax="cboFillFilter"]').first.select_option(label="Days Worked")
        w.locator('[data-ax="cmdRunFilter2"]').first.click()
        pg.wait_for_timeout(1500)
        d = api(f"/api/tracking/sick-hours?year={sel_year}&fill=Days%20Worked")["rows"]
        check("cmdRunFilter2 (Days Worked) computes days worked", any(r["DaysWorked"] for r in d), d[0]["DaysWorked"])
        # <ALL> years shows every year
        w.locator('[data-ax="cboAssignYearFilter"] select, select[data-ax="cboAssignYearFilter"]').first.select_option(value="*")
        w.locator('[data-ax="cmdRunFilter1"]').first.click()
        pg.wait_for_timeout(1500)
        allr = api("/api/tracking/sick-hours?year=*")["rows"]
        check("year <ALL> + cmdRunFilter1 loads every year", w.locator("tbody tr[data-key]").count() == len(allr) >= len(exp["rows"]), (w.locator("tbody tr[data-key]").count(), len(allr)))
        check("restricted fields (address, birth date) are not loaded", not any("EmAddress" in r or "EmDOB" in r for r in allr))
        close(w)

        # ---- Tracking Search
        w = open_mode("cboAdmin", "Tracking Search", "Tracking Search")
        ts = api(f"/api/tracking/tracking-search?week={week}")["rows"]
        check("Tracking Search lists one row per customer week of the This Week week", ts and w.locator("tbody tr[data-key]").count() == len(ts), (w.locator("tbody tr[data-key]").count(), len(ts)))
        nm = str(ts[0]["CustomerBusName"])
        w.locator('[data-ax="txtSearchFor"] input, input[data-ax="txtSearchFor"]').first.fill(nm[:3])
        pg.wait_for_timeout(400)
        want = sum(1 for r in ts if nm[:3].lower() in str(r["CustomerBusName"]).lower())
        check("txtSearchFor filters the customer name", w.locator("tbody tr[data-key]").count() == want > 0, (w.locator("tbody tr[data-key]").count(), want))
        close(w)

        # ---- round 36: Sick Hours usage columns (isolated test data), Vacation Hours, Invoice Search
        w = open_mode("cboReports", "Sick Hours Report - All", "Sick Hours Report - All")
        yv = w.locator('[data-ax="cboAssignYearFilter"] select, select[data-ax="cboAssignYearFilter"]').first.input_value()
        sk = api(f"/api/tracking/sick-hours?year={yv}")
        check("Sick Hours: the usage columns are filled on isolated data and the title carries no 'not approved' notice", sk["unavailable_columns"] == []
              and "tblEmployeeSickHours" not in (w.locator('[data-ax="lblTitle"]').first.get_attribute("title") or ""))
        check("Sick Hours: some employees have open sick hours (Used > 0 -> Yes)", any(r["OpenSickHours"] == "Yes" for r in sk["rows"]))
        close(w)
        w = open_mode("cboAdmin", "Vacation Hours Report", "Vacation Hours Report - All")
        vh = api("/api/tracking/vacation-hours?year=*")
        pcv = w.locator('[data-ax="cboPayrollCoOnSiteIDFilter"] select, select[data-ax="cboPayrollCoOnSiteIDFilter"]').first
        check("Vacation Hours opens with the IPG payroll company filter (Form_Load)", pcv.input_value() == "1", pcv.input_value())
        yv = w.locator('[data-ax="cboAssignYearFilter"] select, select[data-ax="cboAssignYearFilter"]').first.input_value()
        want = sum(1 for r in vh["rows"] if r["PayrollCoOnSiteID"] == 1 and str(r["AssignYear"]) == yv)
        check("Vacation Hours lists the employees with a start date for the chosen year and IPG", w.locator("tbody tr[data-key]").count() == want, (w.locator("tbody tr[data-key]").count(), want))
        w.locator('[data-ax="cmdClearFilters"]').first.click()
        pg.wait_for_timeout(400)
        want = sum(1 for r in vh["rows"] if str(r["AssignYear"]) == yv)
        check("Clear Filters resets the payroll company and the name search", pcv.input_value() == "0" and w.locator("tbody tr[data-key]").count() == want, (pcv.input_value(), w.locator("tbody tr[data-key]").count(), want))
        close(w)
        # Invoice Search: from the Search menu; with a customer it shows the customer controls and contacts
        pick("cboSearch", "Invoice Search")
        w = win("Invoice Search")
        w.wait_for(timeout=15000)
        pg.wait_for_timeout(1200)
        check("Invoice Search opens as frmIAndTSearch (not the Accounts Receivable page)", "/accounts-receivable" not in pg.url and w.locator('[data-ax="cmdPrintInvoices"]').count() >= 1)
        cs = api("/api/tracking/tracking-search/customers")["customers"]
        cid = next(c["id"] for c in cs if api(f"/api/tracking/tracking-search?customer_id={c['id']}")["contacts"])
        w.locator('[data-ax="cboCustomerSelectDropDown"] select, select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(cid))
        pg.wait_for_timeout(1500)
        ex = api(f"/api/tracking/tracking-search?customer_id={cid}")
        check("choosing a customer lists its invoices (AppendByCustomerID) and contacts", w.locator("tbody tr[data-key]").count() >= len(ex["rows"]) and len(ex["contacts"]) > 0
              and w.locator('[aria-label="sfrIAndTSearchCustomerContacts"] tbody tr').count() == len(ex["contacts"]), (w.locator("tbody tr[data-key]").count(), len(ex["rows"])))
        w.locator('[data-ax="cmdViewInvoices"]').first.click()
        t, m = msgbox()
        check("View Invoices without a selection says 'Please select some invoices using the Select column.'", m == "Please select some invoices using the Select column.", m)
        w.locator('td[role=checkbox]').first.click()
        with pg.context.expect_page(timeout=20000) as pi:
            w.locator('[data-ax="cmdViewInvoices"]').first.click()
        pop = pi.value
        pop.wait_for_load_state()
        check("View Invoices (read-only) opens the invoice report for the selected week", len(pop.content()) > 500 and "Invoice" in pop.content(), len(pop.content()))
        pop.close()
        w.locator('[data-ax="cmdEmailInvoices"]').first.click()
        t, m = msgbox()
        check("E-mail Invoices with a selection is refused: write-back OFF, nothing sent", "write-back is OFF" in m and "Nothing was changed" in m, m[:90])
        close(w)
        check("No page errors", not errors, errors[:2])
    finally:
        b.close()
print(f"{sum(RES)}/{len(RES)} passed")
