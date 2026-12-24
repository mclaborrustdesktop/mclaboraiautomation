import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 38 (2026-12-14): Class B report forms batch A: Invoices by Week and Margin by Week (Reports menu), opened through their menu entries; the opening state (no data until a Start
Week Ending is entered), the validation message, the 14 week columns, the Start / End lock, Previous / Now / Next, the name search, saved views.   python tw_pass38_browser.py"""
import json
import re
import sys
import urllib.request
from datetime import date, timedelta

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


def newest_billed(path):
    d = date.fromisoformat(week)
    for _ in range(60):
        d -= timedelta(days=7)
        if api(f"{path}?start={d.isoformat()}")["rows"]:
            return d.isoformat()
    return None


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1920, "height": 1080}).new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        pg.wait_for_timeout(1500)
        win = lambda t: pg.locator(f'[role=dialog][aria-label="{t}"]')  # noqa: E731
        rows_of = lambda w: w.locator("tbody tr[data-key]")  # noqa: E731

        def msgbox():
            d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
            d.wait_for(timeout=10000)
            t = d.locator(".axs-dialogbody").inner_text().strip()
            d.get_by_role("button", name="OK").click()
            pg.wait_for_timeout(300)
            return t

        for item, path, pre, label in (("Invoices by Week Report", "/api/tracking/invoices-by-week", "WeekInvoices", "Invoices"), ("Margin by Week Report", "/api/tracking/margin-by-week", "WeekMargin", "Margin")):
            start = newest_billed(path)
            check(f"{label}: a billed week exists in the test data", start is not None, start)
            pg.locator('select[data-ax="cboReports"]').first.select_option(label=item)
            w = win(item)
            w.wait_for(timeout=15000)
            pg.wait_for_timeout(1200)
            check(f"{label}: opens with NO data and an empty Start Week Ending (Form_Load fills nothing)", rows_of(w).count() == 0 and w.locator('input[data-ax="txtStartWeekEndingDate"]').input_value() == "")
            w.locator('[data-ax="cmdRefresh"]').first.click()
            check(f"{label}: Refresh without a start date says 'Please enter a value for Start Week Ending Friday.'", msgbox() == "Please enter a value for Start Week Ending Friday.")
            sd = date.fromisoformat(start)
            inp = w.locator('input[data-ax="txtStartWeekEndingDate"]')
            inp.fill(f"{sd.month}/{sd.day}/{sd.year}")
            inp.press("Tab")
            pg.wait_for_timeout(300)
            ed = sd - timedelta(days=7 * 13)
            check(f"{label}: the End Week Ending follows (Start - 13 weeks) and the report / payroll-check days are filled",
                  w.locator('input[data-ax="txtEndWeekEndingDate"]').input_value() == f"{ed.month}/{ed.day}/{ed.year}" and w.locator('[data-ax="txtStartPayrollDate"]').first.inner_text().strip() != "")
            w.locator('[data-ax="cmdWeekEndingDateRefresh"]').first.click()
            pg.wait_for_timeout(2000)
            ex = api(f"{path}?start={start}&end={ed.isoformat()}")
            check(f"{label}: Refresh loads one row per customer as the Access fill computes", ex["rows"] and rows_of(w).count() == len(ex["rows"]), (rows_of(w).count(), len(ex["rows"])))
            heads = w.locator("thead th").all_inner_texts()
            want = [f"{int(x[5:7])}/{int(x[8:10])}/{x[:4]}" for x in ex["weeks"][:3]]
            check(f"{label}: the week columns are captioned with the week-ending dates (column 1 = Start)", all(t in [h.strip() for h in heads] for t in want), heads[:8])
            names = [t.strip() for t in w.locator('td[data-col="txtCustBusName"]').all_inner_texts()]
            check(f"{label}: sorted by CustBusName", names == sorted(names, key=str.lower) and len(names) == len(ex["rows"]), names[:3])
            first = ex["rows"][0]
            key = pre + "01"
            cell = w.locator(f'tr[data-key="{first["key"]}"] td[data-col="txt{key}"]').first
            check(f"{label}: a cell shows the week-1 value of the API row", cell.count() == 1 and cell.inner_text().strip() != "" or first[key] is None, cell.inner_text() if cell.count() else None)
            nm = names[0]
            w.locator('input[data-ax="txtSearchFor"]').fill(nm[:3])
            pg.wait_for_timeout(300)
            want_n = sum(1 for r in ex["rows"] if nm[:3].lower() in str(r["CustBusName"]).lower())
            check(f"{label}: txtSearchFor filters CustBusName", rows_of(w).count() == want_n > 0, (rows_of(w).count(), want_n))
            w.locator('input[data-ax="txtSearchFor"]').fill("")
            w.locator('[data-ax="cmdReportDateChangePrevious"]').first.click()
            pg.wait_for_timeout(2000)
            ps = sd - timedelta(days=7)
            check(f"{label}: Previous moves BOTH dates back a week (lock) and reloads", inp.input_value() == f"{ps.month}/{ps.day}/{ps.year}" and
                  w.locator('input[data-ax="txtEndWeekEndingDate"]').input_value() == f"{(ed - timedelta(days=7)).month}/{(ed - timedelta(days=7)).day}/{(ed - timedelta(days=7)).year}")
            w.locator('[data-ax="cmdReportDateChangeNow"]').first.click()
            pg.wait_for_timeout(2000)
            today = date.today()
            fri = today + timedelta(days=(4 - today.weekday()) % 7)
            check(f"{label}: Now puts this week's Friday into Start and keeps the 13-week span", inp.input_value() == f"{fri.month}/{fri.day}/{fri.year}", inp.input_value())
            w.locator('[data-ax="cmdCancel"]').first.click()
            pg.wait_for_timeout(300)

        # ---- batch B: Check Weekly Rates
        pg.locator('select[data-ax="cboReports"]').first.select_option(label="Check Weekly Rates")
        w = win("Check Weekly Rates")
        w.wait_for(timeout=15000)
        pg.wait_for_timeout(1800)
        cw = api(f"/api/tracking/check-weekly-rates?week={week}")
        check("Check Weekly Rates opens loaded for This Week's Friday (Form_Load: ReportDateWE_Initialize + cmdRefresh)", cw["rows"] and rows_of(w).count() == len(cw["rows"]), (rows_of(w).count(), len(cw["rows"])))
        names = [t.strip() for t in w.locator('td[data-col="txtCustomerBusName"]').all_inner_texts()]
        check("rows are in the INSERT's order (CustomerBusName, week, employee names): CheckWeeklyRatesSearchHoldingID", names == [r["CustomerBusName"] or "" for r in cw["rows"]], names[:3])
        r0 = cw["rows"][0]
        md = w.locator(f'tr[data-key="{r0["key"]}"] td[data-col="txtMarginDollars"]').first.inner_text().strip()
        def money(t):
            t = t.strip()
            if not t:
                return None
            neg = t.startswith("(")
            v = float(t.replace("$", "").replace(",", "").strip("()"))
            return -v if neg else v
        check("Margin Dollars = RoundToLarger(BillRate * Margin / 100, 2) as the API computed (shown as $#,##0.00)", money(md) == (None if r0["MarginDollars"] is None else round(r0["MarginDollars"], 2)), (md, r0["MarginDollars"]))
        w.locator('input[data-ax="txtSearchFor"]').fill(names[0][:3])
        pg.wait_for_timeout(300)
        want = sum(1 for r in cw["rows"] if names[0][:3].lower() in (r["CustomerBusName"] or "").lower())
        check("txtSearchFor filters CustomerBusName only", rows_of(w).count() == want > 0, (rows_of(w).count(), want))
        w.locator('[data-ax="cmdClearFilters"]').first.click()
        pg.wait_for_timeout(300)
        check("Clear Filters removes the filter", rows_of(w).count() == len(cw["rows"]))
        pcsel = w.locator('select[data-ax="cboPayrollCoOnSiteIDFilter"]').first
        pc = str(cw["rows"][0]["PayrollCoOnSiteID"])
        pcsel.select_option(value=pc)
        pg.wait_for_timeout(300)
        check("the <Payroll Co> filter keeps one payroll company", rows_of(w).count() == sum(1 for r in cw["rows"] if str(r["PayrollCoOnSiteID"]) == pc) > 0)
        w.locator('[data-ax="cmdClearFilters"]').first.click()
        # the salesman combo of a row writes the customer and its customer weeks (isolated database only)
        sel = w.locator(f'tr[data-key="{r0["key"]}"] select[aria-label="cboSalesmanID"]').first
        new = str(cw["salesmen"][-1]["id"] if str(r0["SalesmanID"]) != str(cw["salesmen"][-1]["id"]) else cw["salesmen"][0]["id"])
        sel.select_option(value=new)
        pg.wait_for_timeout(1500)
        after = api(f"/api/tracking/check-weekly-rates?week={week}")
        check("choosing a salesman writes tblCustomer / customer weeks (isolated DB) and the row shows it", all(str(r["SalesmanID"]) == new for r in after["rows"] if r["CustomerID"] == r0["CustomerID"]), new)
        with pg.context.expect_page(timeout=15000) as pi:
            w.locator(f'tr[data-key="{r0["key"]}"] td[data-col="txtCustomerBusName"]').first.dblclick()
        popup = pi.value
        check("double-click on the customer name opens the customer (txtCustomerBusName_DblClick)", "/customers/" in popup.url, popup.url)
        popup.close()
        w.locator(f'tr[data-key="{r0["key"]}"] td[data-col="txtWeekEndingDate"]').first.dblclick()
        pg.wait_for_timeout(1500)
        check("double-click on the week ending returns to This Week on that customer (txtWeekEndingDate_DblClick)", win("Check Weekly Rates").count() == 0, pg.url)

        # ---- batch C: Employee Hours By Week / By Month
        for item, kind, pre, ncols in (("Employee Hours By Week Report", "week", "WeekHours", 53), ("Employee Hours By Month Report", "month", "MonthHours", 12)):
            pg.locator('select[data-ax="cboAdmin"]').first.select_option(label=item.replace(' ', ' '))
            w = win(item)
            w.wait_for(timeout=15000)
            pg.wait_for_timeout(1200)
            check(f"{item}: opens with no data, red 'run filter 1' square, Year = this year", rows_of(w).count() == 0 and w.locator('select[data-ax="cboYearNumFilter"]').first.input_value() == str(date.today().year)
                  and w.locator('[data-ax="shpRunFilter1"]').count() == 1)
            years = api(f"/api/tracking/employee-hours?kind={kind}&year={date.today().year}")["years"]
            # round 70: the year list can start with a year that has assignments but no hours yet (late December: next year's weeks
            # exist); pick the newest year that has rows, as a user would
            yr = next((y for y in years if api(f"/api/tracking/employee-hours?kind={kind}&year={y}")["rows"]), years[0])
            w.locator('select[data-ax="cboYearNumFilter"]').first.select_option(value="0")
            w.locator('[data-ax="cmdRunFilter1"]').first.click()
            check(f"{item}: Run Filter 1 with <Select Year> says 'Please select a Year filter.'", msgbox() == "Please select a Year filter.")
            w.locator('select[data-ax="cboYearNumFilter"]').first.select_option(value=str(yr))
            w.locator('[data-ax="cmdRunFilter1"]').first.click()
            pg.wait_for_timeout(2500)
            ht = "Regular Hours" if kind == "week" else "Total Hours"
            ex = api(f"/api/tracking/employee-hours?kind={kind}&year={yr}&hours_type={ht.replace(' ', '%20')}")["rows"]
            check(f"{item}: Run Filter 1 loads one row per employee / payroll company ({ht})", ex and rows_of(w).count() == len(ex), (rows_of(w).count(), len(ex)))
            names = [t.strip() for t in w.locator('td[data-col="txtEmFirstName"]').all_inner_texts()]
            check(f"{item}: ordered by first name, last name, middle, payroll co (the form's OrderBy)", [n.lower() for n in names] == sorted(n.lower() for n in names), names[:3])
            heads = [h.strip() for h in w.locator("thead th").all_inner_texts()]
            check(f"{item}: short column captions (01, 02, ...)", "01" in heads and f"{ncols:02d}" in heads, heads[:10])
            w.locator('input[data-ax="Option14"], input[aria-label="Option14"]').first.click()
            pg.wait_for_timeout(300)
            heads = [h.strip() for h in w.locator("thead th").all_inner_texts()]
            want = "01 January" if kind == "month" else "02 01/08" if date.today().year else ""
            check(f"{item}: Show Dates = the date captions ({want})", want in heads, heads[:12])
            w.locator('input[aria-label="Option12"]').first.click()
            r0 = ex[0]
            tot = w.locator(f'tr[data-key="{r0["key"]}"] td[data-col="txt{pre}Total"]').first.inner_text().strip().replace(",", "")
            check(f"{item}: the Total column = the API total", abs(float(tot) - r0[f"{pre}Total"]) < 0.06, (tot, r0[f"{pre}Total"]))
            w.locator('input[data-ax="txtSearchFor"]').fill(names[0][:2])
            pg.wait_for_timeout(300)
            wantn = sum(1 for r in ex if names[0][:2].lower() in str(r["EmFirstName"]).lower() or names[0][:2].lower() in str(r["EmLastName"]).lower())
            check(f"{item}: the name search filters first / last name", rows_of(w).count() == wantn > 0, (rows_of(w).count(), wantn))
            w.locator('input[data-ax="txtSearchFor"]').fill("")
            sel = "13" if kind == "week" else "03 March"
            w.locator(f'select[data-ax="{"cboWeekFilter" if kind == "week" else "cboMonthFilter"}"]').first.select_option(label=sel)
            pg.wait_for_timeout(300)
            heads = [h.strip() for h in w.locator("thead th").all_inner_texts()]
            check(f"{item}: choosing one {kind} shows only that column and hides the totals", sum(1 for h in heads if h[:2].isdigit()) == 1 and "Total" not in " ".join(heads), heads[:8])
            w.locator('select[data-ax="' + ("cboWeekFilter" if kind == "week" else "cboMonthFilter") + '"]').first.select_option(index=0)
            w.locator('select[data-ax="cboWorkDaysFilter"]').first.select_option(label="130 Days or More")
            pg.wait_for_timeout(300)
            check(f"{item}: Work Days >= 130 keeps the matching rows", rows_of(w).count() == sum(1 for r in ex if r["WorkDays"] >= 130), (rows_of(w).count(), sum(1 for r in ex if r["WorkDays"] >= 130)))
            w.locator('[data-ax="cmdZero"]').first.click()
            pg.wait_for_timeout(500)
            check(f"{item}: Zero clears the grid and resets the filters", rows_of(w).count() == 0 and w.locator('select[data-ax="cboWorkDaysFilter"]').first.input_value() == "<Work Days>")
            w.locator('[data-ax="cmdCancel"]').first.click()
            pg.wait_for_timeout(300)

        # ---- batch D: Full-Time Employees by Month, Yearly Revenue, Employee Review Search
        def open_item(item):
            nb = item.replace(" ", "\u00a0")
            sel = pg.evaluate("(t) => { const s = [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.text === t)); return s ? s.getAttribute('data-ax') : null }", nb)
            pg.locator(f'select[data-ax="{sel}"]').first.select_option(label=nb)
            w = win(item)
            w.wait_for(timeout=15000)
            pg.wait_for_timeout(1500)
            return w

        w = open_item("Full-Time Employees by Month")
        check("Full-Time Employees by Month opens with no data", rows_of(w).count() == 0)
        w.locator('[data-ax="cmdRunFilter1"]').first.click()
        check("Run Filter with <Select Year> says to select a year", msgbox() == "Please select a value for <Select Year> and refresh the screen.")
        yrs = api(f"/api/tracking/full-time-employees-by-month?year={date.today().year}")["years"]
        yrs = [y for y in yrs if api(f"/api/tracking/full-time-employees-by-month?year={y}")["rows"]] or yrs   # round 70: skip a year with no rows yet
        w.locator('select[data-ax="cboYearNumFilter"]').first.select_option(value=str(yrs[0]))
        w.locator('[data-ax="cmdRunFilter1"]').first.click()
        pg.wait_for_timeout(2500)
        ft = api(f"/api/tracking/full-time-employees-by-month?year={yrs[0]}")
        check("Full-Time: Run Filter loads the payroll company / month rows", ft["rows"] and rows_of(w).count() == len(ft["rows"]), (rows_of(w).count(), len(ft["rows"])))
        r0 = ft["rows"][0]
        tot = w.locator(f'tr[data-key="{r0["key"]}"] td[data-col="txtTotalEmployeesFullTime"]').first.inner_text().strip()
        check("Full-Time: Total Employees Full Time = FT + FTE", float(tot) == r0["TotalEmployeesFullTime"] == (r0["EmployeesFullTime"] or 0) + (r0["EmployeesFullTimeEquivalent"] or 0), (tot, r0["TotalEmployeesFullTime"]))
        pcid = str(r0["PayrollCoOnSiteID"])
        w.locator('select[data-ax="cboPayrollCoOnSiteIDFilter"]').first.select_option(value=pcid)
        pg.wait_for_timeout(300)
        check("Full-Time: the Payroll Co filter keeps one company", rows_of(w).count() == sum(1 for r in ft["rows"] if str(r["PayrollCoOnSiteID"]) == pcid) > 0)
        w.locator('[data-ax="cmdClearFilters"]').first.click()
        pg.wait_for_timeout(300)
        check("Full-Time: Clear Filters shows all rows again", rows_of(w).count() == len(ft["rows"]))
        w.locator('[data-ax="cmdZero"]').first.click()
        pg.wait_for_timeout(400)
        check("Full-Time: Zero empties the grid and resets the year", rows_of(w).count() == 0 and w.locator('select[data-ax="cboYearNumFilter"]').first.input_value() == "0")
        w.locator('[data-ax="cmdCancel"]').first.click()
        pg.wait_for_timeout(300)

        w = open_item("Yearly Revenue")
        yr = api("/api/tracking/yearly-revenue")
        check("Yearly Revenue opens loaded with every customer", rows_of(w).count() == len(yr["rows"]) > 0, (rows_of(w).count(), len(yr["rows"])))
        heads = [h.strip() for h in w.locator("thead th").all_inner_texts()]
        check("Yearly Revenue: the year columns are captioned, the last one 'YTD <year>'", yr["captions"][-1] in heads and yr["captions"][0] in heads, heads[:14])
        check("Yearly Revenue: unused year columns are hidden", sum(1 for h in heads if h.startswith("Revenue") or h.isdigit() and len(h) == 4) <= len(yr["captions"]), heads)
        names = [t.strip() for t in w.locator('td[data-col="txtCustBusName"]').all_inner_texts()]
        check("Yearly Revenue: sorted by CustBusName", [n.lower() for n in names] == sorted(n.lower() for n in names))
        w.locator('input[data-ax="txtSearchFor"]').fill(names[0][:3])
        pg.wait_for_timeout(300)
        wantn = sum(1 for r in yr["rows"] if names[0][:3].lower() in str(r["CustBusName"]).lower())
        check("Yearly Revenue: the name search filters live", rows_of(w).count() == wantn > 0, (rows_of(w).count(), wantn))
        w.locator('[data-ax="cmdClearFilters"]').first.click()
        pg.wait_for_timeout(300)
        check("Yearly Revenue: Clear Filters empties the search", rows_of(w).count() == len(yr["rows"]) and w.locator('input[data-ax="txtSearchFor"]').input_value() == "")
        w.locator('input[aria-label="Option22"], input[data-ax="Option24"]').first.click()
        w.locator('input[data-ax="Option24"]').first.click()
        pg.wait_for_timeout(300)
        no2 = [r for r in yr["rows"] if r["RevenueTotal"] is not None and all(r.get(f"Revenue{n:02d}") is None for n in range(13, 16))]
        check("Yearly Revenue: Years of No Business = 2 keeps customers with revenue but none in the last years", rows_of(w).count() == len(no2), (rows_of(w).count(), len(no2)))
        w.locator('input[data-ax="Option22"]').first.click()
        with pg.context.expect_page(timeout=15000) as pi:
            w.locator('tr[data-key] td[data-col="txtCustBusName"]').first.dblclick()
        check("Yearly Revenue: double-click on the customer name opens the customer", "/customers/" in pi.value.url, pi.value.url)
        pi.value.close()
        w.locator('[data-ax="cmdCancel"]').first.click()
        pg.wait_for_timeout(300)

        w = open_item("Employee Review Search")
        rv = api("/api/tracking/employee-reviews")["rows"]
        open_n = sum(1 for r in rv if r["ReviewCompleteDate"] is None)
        check("Employee Review Search opens loaded with the open reviews only (Show Completed = No)", rows_of(w).count() == open_n, (rows_of(w).count(), open_n, len(rv)))
        w.locator('[data-ax="Toggle32"]').first.click()
        pg.wait_for_timeout(300)
        check("Employee Review Search: Show Completed = Yes adds the completed reviews", rows_of(w).count() == len(rv), (rows_of(w).count(), len(rv)))
        w.locator('input[data-ax="txtSearchFor"]').fill(rv[0]["FullName"][:3])
        pg.wait_for_timeout(300)
        wantn = sum(1 for r in rv if rv[0]["FullName"][:3].lower() in r["FullName"].lower())
        check("Employee Review Search: the name search filters FullName", rows_of(w).count() == wantn > 0, (rows_of(w).count(), wantn))
        w.locator('input[data-ax="txtSearchFor"]').fill("")
        check("Employee Review Search: First Week Assigned empty until the button is pressed", all(t.strip() == "" for t in w.locator('td[data-col="txtFirstWeekAssigned"]').all_inner_texts()))
        w.locator('[data-ax="cmdFirstAndLastWeeksAssigned"]').first.click()
        pg.wait_for_timeout(1500)
        check("Employee Review Search: First and Last Weeks Assigned fills the week columns", any(t.strip() != "" for t in w.locator('td[data-col="txtFirstWeekAssigned"]').all_inner_texts()))
        w.locator('button[aria-label="Notes"]').first.click()
        pg.wait_for_timeout(1200)
        check("Employee Review Search: the Notes link opens the employee's notes", pg.locator('[role=dialog]').count() >= 2 or pg.get_by_text("Employee Notes").count() > 0)
        pg.keyboard.press("Escape")
        check("No page errors", not errors, errors[:2])
    finally:
        b.close()
print(f"{sum(RES)}/{len(RES)} passed")
