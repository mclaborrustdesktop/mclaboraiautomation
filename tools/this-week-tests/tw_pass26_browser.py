import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 26 (2026-12-10): the WCC Payroll / Sales Report by Customer (frmWCCPayrollReportByCustomerSearch) opened from This Week -
the State prompt, the State / Payroll Company / Additional Updates lists, Refresh figures, Show Customers, Change Penalty, the
State Rate cell (CalcWccMLSCost), Adjust NY visibility, MA/Others, the tip line, Export View, Zero and Cancel.
Isolated test data only (hand-built rows in a week nothing else uses; removed again at the end).
   python tw_pass26_browser.py <isolated db>"""
import json
import sqlite3
import sys
import urllib.request

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
DB = sys.argv[1]
RES = []
W1, W0 = "2031-03-07", "2031-02-28"
MA, OTHER = 3, 1          # the VBA's state IDs (3 = MA, 7 = NY)
HOLD = "frmWCCPayrollReportByCustomerSearchHolding"


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:int(__import__('os').environ.get('TW_DETAIL', '300'))]}")


def api(path, method="GET", body=None):
    req = urllib.request.Request(BE + path, method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row


def sql(q, args=()):
    cur = con.execute(q, args)
    con.commit()
    return cur.fetchall()


init = api("/api/tracking/wcc-payroll-report/init")
pco = next(c["id"] for c in init["payroll_cos"] if c["id"] != 1 and sql("SELECT 1 FROM tblPayrollCoOnSitePermissions WHERE PayrollCoOnSiteID = ?", (c["id"],)))
pco_initials = sql("SELECT PullDownPayrollCoOnSiteInitials FROM tblPullDownPayrollCoOnSite WHERE PullDownPayrollCoOnSiteID = ?", (pco,))[0][0]
cw = sql("SELECT PullDownContractWith_PayrollCoID FROM tblPullDownContractWith_PayrollCo WHERE PullDownContractWith_PayrollCoInitials = ?", (pco_initials,))
cw = cw[0][0] if cw else None
emps = [r[0] for r in sql("SELECT EmployeeID FROM tblEmployee ORDER BY EmployeeID LIMIT 3")]
e1, e2, e3 = emps
c1, c2 = [r[0] for r in sql("SELECT CustomerID FROM tblCustomer ORDER BY CustomerID LIMIT 2")]
c1name = sql("SELECT CustBusName FROM tblCustomer WHERE CustomerID = ?", (c1,))[0][0]
city = sql("SELECT MIN(PullDownStateCityID) FROM tblPullDownStateCities WHERE StateID = ?", (MA,))[0][0]
keep_city = {e: sql("SELECT EmMailStateCityID FROM tblEmployee WHERE EmployeeID = ?", (e,))[0][0] for e in emps}
keep_be = sql("SELECT MAOthersWCReportStates, MAOthersWCReportStateIDs FROM SettingsBE")[0]
keep_ep = [(r[0], r[1]) for r in sql("SELECT EmployeePayrollCoOnSiteID, EmployeePayrollCoOnSiteDefault FROM tblEmployeePayrollCoOnSite WHERE EmployeeID = ?", (e3,))]
made = {"tblTracking": [], "tblPullDownWCC": [], "tblPayrollAdjustments": [], "tblWccRates": [], "tblEmployeePayrollCoOnSite": []}
PK = {"tblTracking": "TrackingID", "tblPullDownWCC": "PullDownWCCID", "tblPayrollAdjustments": "PayrollAdjustmentID", "tblWccRates": "WccRateID",
      "tblEmployeePayrollCoOnSite": "EmployeePayrollCoOnSiteID"}


def insert(table, **vals):
    cur = con.execute(f"INSERT INTO {table} ({', '.join(vals)}) VALUES ({', '.join('?' * len(vals))})", tuple(vals.values()))
    con.commit()
    made[table].append(cur.lastrowid)
    return cur.lastrowid


tpl = dict(sql("SELECT * FROM tblTracking ORDER BY TrackingID LIMIT 1")[0])
tpl.pop("TrackingID")
STAMP = " 00:00:00.000000" if " " in str(tpl["WeekEndingDate"]) else ""   # the column's own storage format
BLANK = dict(RegularHours=0, OvertimeHours=0, PayRate=0, OTPayRate=0, InvoiceAmount=0, EmGrossPayroll=0, ExpenseTypeID=None,
             CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax=None, CoExpParkingPerHr=None, ReferrerEmployeeID=None, EmployeeReferralRatePerHr=None,
             JobApplicationStatusDesc=None, PayrollCoOnSiteID=pco, SiteStateID=MA, WeekEndingDate=W1 + STAMP, WCC="T9001", CustomerID=c1)


def trk(emp, **kw):
    return insert("tblTracking", **{**tpl, **BLANK, "EmployeeID": emp, **kw})


def setup():
    for e in emps:
        sql("UPDATE tblEmployee SET EmMailStateCityID = ? WHERE EmployeeID = ?", (city, e))
    sql("UPDATE SettingsBE SET MAOthersWCReportStates = 'RI, MA', MAOthersWCReportStateIDs = '3,1'")
    w1 = insert("tblPullDownWCC", PullDownWCC="T9001", PullDownWCCDesc="Test Carpentry", PullDownWCCSort=5, PullDownWCCActive=1)
    insert("tblPullDownWCC", PullDownWCC="T9002", PullDownWCCDesc="Test Labor", PullDownWCCSort=6, PullDownWCCActive=1)
    trk(e1, WCC="T9002", RegularHours=10, PayRate=10, InvoiceAmount=200)                       # a second WCC for customer 1 (first, so e1's LAST assignment is T9001)
    trk(e1, RegularHours=40, PayRate=20, OvertimeHours=10, OTPayRate=30, InvoiceAmount=1500)
    trk(e2, RegularHours=8, PayRate=25, InvoiceAmount=400, JobApplicationStatusDesc="SUB", ReferrerEmployeeID=e3, EmployeeReferralRatePerHr=0.5)
    trk(e1, ExpenseTypeID=1, EmGrossPayroll=150, InvoiceAmount=150)
    last3 = trk(e3, WeekEndingDate=W0 + STAMP, CustomerID=c2, WCC="T9002", RegularHours=1, PayRate=1)
    sql("UPDATE tblEmployeePayrollCoOnSite SET EmployeePayrollCoOnSiteDefault = 0 WHERE EmployeeID = ?", (e3,))
    insert("tblEmployeePayrollCoOnSite", EmployeeID=e3, PayrollCoOnSiteID=pco, EmployeePayrollCoOnSiteDefault=1, EmployeePayrollCoOnSiteMaxTrackingID=last3)
    insert("tblPayrollAdjustments", EmployeeID=e1, PayrollAdjustmentPayrollCoOnSiteID=pco, WeekEndingDate=W1, PayrollAdjustmentAmount=247.5,
           PayrollAdjustmentNote="Pay 6 hrs Sick Time at a rate of $41.25 per hour and $0.00 travel")
    if cw is not None:
        insert("tblWccRates", WCCID=w1, WccStateID=MA, WccContractWith_PayrollCoID=cw, WccRateType="Tracking", WccRate=9, WccStateRate=10, WccPenalty=1.25,
               WccMLSCost=12.345, WccRateActive=1, WccRateHide=0)


def teardown():
    for table, ids in made.items():
        for i in ids:
            sql(f"DELETE FROM {table} WHERE {PK[table]} = ?", (i,))
    for e, v in keep_city.items():
        sql("UPDATE tblEmployee SET EmMailStateCityID = ? WHERE EmployeeID = ?", (v, e))
    for i, v in keep_ep:
        sql("UPDATE tblEmployeePayrollCoOnSite SET EmployeePayrollCoOnSiteDefault = ? WHERE EmployeePayrollCoOnSiteID = ?", (v, i))
    sql("UPDATE SettingsBE SET MAOthersWCReportStates = ?, MAOthersWCReportStateIDs = ?", tuple(keep_be))
    try:
        api(f"/api/tracking/views/{HOLD}/View%2002", "DELETE")
    except Exception:  # noqa: BLE001
        pass


try:
    setup()
    # "View 02" for the test: every column visible, so the cost columns can be read on the page
    v1 = api(f"/api/tracking/views/{HOLD}/View%2001")
    api(f"/api/tracking/views/{HOLD}/View%2002", "PUT", {"columns": [{**c, "hidden": c["column"].startswith("txtSpare") or "HoldingID" in c["column"]} for c in v1], "note": None})
except Exception:
    teardown()
    raise

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    win = pg.locator('[role=dialog][aria-label="WCC Payroll / Sales Report By Customer"]')
    ax = lambda n: win.locator(f'[data-ax="{n}"]').first  # noqa: E731

    def msgbox(timeout=20000):
        d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
        d.wait_for(timeout=timeout)
        t, m = d.locator(".axs-dialogtitle").inner_text().strip(), d.locator(".axs-dialogbody").inner_text().strip()
        d.get_by_role("button", name="OK").click(); pg.wait_for_timeout(300)
        return t, m

    def choose(select_label, dialog, ids):
        ax(select_label).click()
        d = pg.locator(f'[role=dialog][aria-label="{dialog}"]')
        d.wait_for(timeout=5000)
        for box in d.locator("input[type=checkbox]").all():
            want = int(box.get_attribute("data-id")) in ids
            if box.is_checked() != want:
                box.click()
        d.get_by_role("button", name="OK").click(); pg.wait_for_timeout(200)

    def refresh():
        with pg.expect_response(lambda r: "wcc-payroll-report/refresh" in r.url, timeout=30000):
            ax("cmdRefresh").click()
        pg.wait_for_timeout(600)

    def grid():
        heads = [h.inner_text().strip() for h in win.locator("thead th[data-col]").all()]
        rows = []
        for tr in win.locator("tbody tr").all():
            cells = {}
            for td in tr.locator("td[data-col]").all():
                inp = td.locator("input")
                cells[td.get_attribute("data-col")] = inp.input_value() if inp.count() else td.inner_text().strip()
            rows.append(cells)
        return heads, rows

    def row(rows, cust, wcc):
        got = [r for r in rows if r.get("txtCustBusName") == cust and r.get("txtWCCDescription", "").startswith(wcc)]
        return got[0] if len(got) == 1 else {}

    try:
        pg.goto(f"{FE}/tracking/week", wait_until="networkidle")
        pg.locator('[data-ax="cmdWCCPayrollSalesReportByCustomer"]').first.click()
        t, m = msgbox()
        check("Open: Form_Load refreshes with no State -> the Access prompt", t == "Refresh" and m.startswith("Please select a value for State, and a Payroll Company (if needed).")
              and m.endswith("And then click the Refresh button.."), (t, m))
        check("Open: title, <State>, <Payroll Co>, <Additional Updates>, Job State pressed, Adjust NY hidden",
              ax("lblTitle").inner_text().strip() == "WCC Payroll / Sales Report By Customer" and ax("txtStateFilter").inner_text().strip() == "<State>"
              and ax("txtPayrollCoOnSiteFilter").inner_text().strip() == "<Payroll Co>" and ax("txtUpdateLogic").inner_text().strip() == "<Additional Updates>"
              and ax("Toggle55").get_attribute("aria-pressed") == "true" and ax("Toggle54").get_attribute("aria-pressed") == "false"
              and (ax("chkAdjustNY").count() == 0 or not ax("chkAdjustNY").is_visible()))
        heads, _ = grid()
        check("Open: the office view 'View 01' columns", heads == ["Customer", "Salesman", "WCC", "Per Diem", "Total Sales", "SUB Sales", "Employee Sales"], heads)

        for n in ("txtStartWeekEndingDate", "txtEndWeekEndingDate"):
            ax(n).fill("3/7/2031"); ax(n).press("Tab")
        check("Dates: report days and payroll check days follow the week ending Friday",
              "March 1, 2031" in ax("txtStartReportDate").inner_text() and "March 13, 2031" in ax("txtEndPayrollDate").inner_text(),
              (ax("txtStartReportDate").inner_text(), ax("txtEndPayrollDate").inner_text()))
        choose("lblStateFilterSelect", "<State>", {MA})
        state_name = next(s["state"] for s in init["states"] if s["id"] == MA)
        check("State list: the chosen state shows in txtStateFilter", ax("txtStateFilter").inner_text().strip() == state_name, ax("txtStateFilter").inner_text())
        refresh()
        _, rows = grid()
        a = row(rows, c1name, "T9001")
        check("Refresh: customer 1 / T9001 with Per Diem $150.00 and no Total Sales (no Additional Update)",
              a.get("txtTotalPerDiem") == "$150.00" and a.get("txtTotalInvoiceAmount") == "" and a.get("txtWCCDescription") == "T9001 Test Carpentry", a)
        check("Refresh: one blank row per customer leads that customer's rows",
              rows and rows[0].get("txtWCCDescription") == "" and rows[0].get("txtCustBusName") == "" and sum(1 for r in rows if r.get("txtWCCDescription") == "") >= 2, rows[:2])

        choose("lblPayrollCoOnSiteFilterSelect", "<Payroll Co>", {pco})
        choose("lblUpdateLogicSelect", "<Additional Updates>", {184, 185})
        check("Additional Updates: both names show", ax("txtUpdateLogic").inner_text().strip() == "Total Sales, Costs", ax("txtUpdateLogic").inner_text())
        refresh()
        _, rows = grid()
        a = row(rows, c1name, "T9001")
        check("Total Sales update: Total $2,050.00, SUB $400.00, Employee $1,500.00",
              (a.get("txtTotalInvoiceAmount"), a.get("txtTotalInvoiceAmountSUB"), a.get("txtTotalInvoiceAmountEmployee")) == ("$2,050.00", "$400.00", "$1,500.00"), a)

        n_all = len(rows)
        ax("Option31").click(); pg.wait_for_timeout(300)
        _, many = grid()
        ax("Option34").click(); pg.wait_for_timeout(300)
        _, one = grid()
        check("Show Customers: with >1 WCC keeps customer 1 (3 rows with its blank row), with 1 WCC drops it",
              sum(1 for r in many if r.get("txtCustBusName") == c1name) == 2 and len(many) < n_all and all(r.get("txtCustBusName") != c1name for r in one)
              and "(Filtered)" in win.locator(".axf-recnav").inner_text(), (len(many), len(one), n_all))
        ax("cmdClearFilters").click(); pg.wait_for_timeout(300)
        check("Clear Filters: back to All", len(grid()[1]) == n_all and ax("Option32").is_checked())

        ax("tglView02").click(); pg.wait_for_timeout(900)
        heads, rows = grid()
        a = row(rows, c1name, "T9001")
        check("View toggle: View 02 shows the payroll columns - Reg $1,000.00, OT $300.00, OT for WC $200.00, Gross $1,300.00, Sick $247.50",
              (a.get("txtTotalRegPayroll"), a.get("txtTotalOTPayroll"), a.get("txtTotalOTPayrollWC"), a.get("txtTotalGrossPayroll"), a.get("txtTotalSick"))
              == ("$1,000.00", "$300.00", "$200.00", "$1,300.00", "$247.50") and a.get("txtTotalPayroll") == "$1,597.50", a)
        if cw is not None:
            check("Costs update: State Rate 10, Penalty 1.25, MLS Cost 12.345; Reg cost $123.45, OT cost $37.04 (rounded up from 37.035)",
                  (a.get("txtWccStateRate"), a.get("txtWccPenalty"), a.get("txtWccMLSCost")) == ("10", "1.25", "12.345")
                  and (a.get("txtTotalRegPayrollCost"), a.get("txtTotalOTPayrollCost"), a.get("txtTotalSickCost")) == ("$123.45", "$37.04", "$30.55"), a)
            ax("cmdChangePenalty").click()
            t, m = msgbox()
            check("Change Penalty: empty -> 'Please enter a value for Change Penalty % to.'", (t, m) == ("Missing Information", "Please enter a value for Change Penalty % to."), (t, m))
            ax("txtChangePenalty").fill("2")
            ax("cmdChangePenalty").click()
            q = pg.locator('[role=alertdialog]').filter(has_text="Change Penalty?")
            q.wait_for(timeout=5000)
            ok_text = "This will change the Penalty % value for all records where State Rate is greater than 0." in q.inner_text()
            q.get_by_role("button", name="Yes").click(); pg.wait_for_timeout(400)
            a = row(grid()[1], c1name, "T9001")
            check("Change Penalty 2: MLS Cost = State Rate * 2 = 20; Reg cost $200.00, OT cost $60.00, Policy Cost $339.50",
                  ok_text and (a.get("txtWccPenalty"), a.get("txtWccMLSCost"), a.get("txtTotalRegPayrollCost"), a.get("txtTotalOTPayrollCost"), a.get("txtPolicyCost"))
                  == ("2", "20", "$200.00", "$60.00", "$339.50"), a)
            cell = win.locator("tbody tr").filter(has_text="T9001 Test Carpentry").locator('td[data-col="txtWccStateRate"] input')
            cell.fill("5"); cell.press("Tab"); pg.wait_for_timeout(400)
            a = row(grid()[1], c1name, "T9001")
            check("State Rate cell (CalcWccMLSCost): 5 * 2 = 10 -> Reg cost $100.00, OT cost $30.00",
                  (a.get("txtWccMLSCost"), a.get("txtTotalRegPayrollCost"), a.get("txtTotalOTPayrollCost")) == ("10", "$100.00", "$30.00"), a)
        win.locator("tbody tr").filter(has_text="T9001 Test Carpentry").locator('td[data-col="txtTotalPerDiem"]').hover(); pg.wait_for_timeout(200)
        check("Tip line: hovering Per Diem shows its ControlTipText", ax("lblControlTipText").inner_text().strip() == "Per Diem", ax("lblControlTipText").inner_text())

        with pg.expect_download(timeout=20000) as dl:
            ax("cmdExportView").click()
        f = dl.value.path()
        import zipfile
        z = zipfile.ZipFile(f)
        sheet = next(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.startswith("xl/worksheets/"))
        shared = z.read("xl/sharedStrings.xml").decode("utf-8", "replace") if "xl/sharedStrings.xml" in z.namelist() else ""
        text = sheet + shared
        check("Export View: the workbook carries the Access title rows and the data",
              "WCC Payroll / Sales Report By Customer, States (Job): " + state_name in text and "From: Saturday, March 1, 2031" in text
              and "WCC Payroll - Sales Report By Customer - " + state_name + " - Work Dates Saturday March 01 2031 - Friday March 07 2031" in text
              and "T9001 Test Carpentry" in text, len(text))

        ax("txtStartWeekEndingDate").fill("9/6/2024"); ax("txtStartWeekEndingDate").press("Tab"); pg.wait_for_timeout(300)
        check("Adjust NY: the check box shows when the range touches 8/9/2024 - 10/18/2024", ax("chkAdjustNY").is_visible())
        ax("tglMAOthersWCReport").click(); pg.wait_for_timeout(300)
        check("MA/Others WC Report: on -> the settings' state list, red caption", ax("txtStateFilter").inner_text().strip() == "RI, MA"
              and ax("tglMAOthersWCReport").evaluate("e => getComputedStyle(e).color") == "rgb(255, 0, 0)", ax("txtStateFilter").inner_text())
        ax("tglMAOthersWCReport").click(); pg.wait_for_timeout(300)
        check("MA/Others WC Report: off -> <State>", ax("txtStateFilter").inner_text().strip() == "<State>")

        ax("cmdZero").click()
        t, m = msgbox()
        check("Zero: everything reset, the State prompt again, the grid empty", t == "Refresh" and ax("txtPayrollCoOnSiteFilter").inner_text().strip() == "<Payroll Co>"
              and len(grid()[1]) == 0 and ax("txtStartWeekEndingDate").input_value() != "9/6/2024", (t, len(grid()[1])))
        ax("cmdCancel").click(); pg.wait_for_timeout(300)
        check("Cancel closes the form", win.count() == 0)
        check("No page errors", not errors, errors[:2])
    finally:
        teardown()
        b.close()

print(f"{sum(RES)}/{len(RES)} passed")
