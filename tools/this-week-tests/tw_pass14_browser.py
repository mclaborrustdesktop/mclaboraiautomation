import sys as _sys; _sys.path.insert(0, "C:/Users/Comp-27-User/Documents/MC-Labor-AI-Automation/tools/this-week-tests"); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 14 (2026-12-09): Email Invoice opens each Outlook message for review (Send / close), Import to Update Hunter with the
office field table (empty in the demo), the per-user customer rules + Customer Menu popups, Office Staff Notes Health Insurance
Calculator, the Email Templates editor, and SetEmployeeMaxFields after New Assignment.   python tw_pass14_browser.py <isolated db>"""
import time
TEMPLATE = f"Browser welcome {int(time.time())}"   # unique per run: the suite can be repeated on one database, assertions unchanged
import json
import os
import re
import sqlite3
import sys
import tempfile
import urllib.request

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
DB = sys.argv[1]
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:160]}")


def api(path, body=None):
    req = urllib.request.Request(BE + path, data=None if body is None else json.dumps(body).encode(), method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


def sql(q, args=()):
    c = sqlite3.connect(DB)
    try:
        cur = c.execute(q, args)
        c.commit()
        return cur.fetchall()
    finally:
        c.close()


scr = api("/api/tracking/edit-screen")
week = scr["week_ending"]
busy = scr["assigned_customers"][0]["CustomerID"]

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    ax = lambda n: pg.locator(f'[data-ax="{n}"]').first  # noqa: E731

    def tab(cap):
        pg.locator(".axh-tab").filter(has_text=re.compile(rf"^\s*{re.escape(cap)}\s*$")).first.click(); pg.wait_for_timeout(400)

    def msgbox(timeout=10000):
        d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
        d.wait_for(timeout=timeout)
        t, m = d.locator(".axs-dialogtitle").inner_text().strip(), d.locator(".axs-dialogbody").inner_text().strip()
        d.get_by_role("button", name="OK").click(); pg.wait_for_timeout(250)
        return t, m

    def yes(text):
        d = pg.locator('[role=alertdialog]').filter(has_text=text).first
        d.wait_for(timeout=8000); d.get_by_role("button", name="Yes").click(); pg.wait_for_timeout(400)

    def win(label):
        w = pg.locator(f'[role=dialog][aria-label="{label}"]')
        w.wait_for(timeout=10000); pg.wait_for_timeout(800)
        return w

    def close(w):
        w.locator('button[aria-label="Close"]').first.click(); pg.wait_for_timeout(400)

    def pick(cid):   # select a customer and wait for its edit-screen load (a selection made before hydration is lost: retry once)
        for _ in range(2):
            try:
                with pg.expect_response(lambda r: "edit-screen" in r.url and f"customer_id={cid}" in r.url, timeout=8000):
                    ax("cboCustomerSelectDropDown").select_option(str(cid))
                pg.wait_for_timeout(1200)
                return
            except Exception:  # noqa: BLE001
                ax("cboCustomerSelectDropDown").select_option(""); pg.wait_for_timeout(500)

    def load(cid):
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        pick(cid)

    # ---- Email Invoice: each message opens for review; nothing is sent until Send
    aw = sql("SELECT AssignWeek, AssignYear FROM tblTracking WHERE WeekEndingDate = ? LIMIT 1", (week,))[0]
    sql("UPDATE tblCustomerWeeks SET ReadyToInvoice = 1, InvoiceSentUserName = NULL WHERE CustomerID = ? AND AssignWeek = ? AND AssignYear = ?", (busy, aw[0], aw[1]))
    sql("UPDATE tblCustomer SET SendTimesheetsWithInvoice = 0 WHERE CustomerID = ?", (busy,))
    if not sql("SELECT 1 FROM tblCustomerContacts WHERE CustomerID = ? AND CustomerContactEmail IS NOT NULL", (busy,)):
        sql("INSERT INTO tblCustomerContacts (CustomerID, CustomerContactFName, CustomerContactLName, CustomerContactEmail, CustomerContactPriority) VALUES (?, 'Pat', 'Payables', 'ap@example.invalid', 1)", (busy,))
    load(busy)
    tab("Invoice")
    emails = [r[0] for r in sql("SELECT CustomerContactEmail FROM tblCustomerContacts WHERE CustomerID = ? ORDER BY CustomerContactPriority, CustomerContactID", (busy,))]
    idx = next(i for i, e in enumerate(emails) if e)
    pg.locator(f'[aria-label="Select contact {idx + 1}"]').first.click(); pg.wait_for_timeout(300)
    ax("cmdEmailInvoice").click()
    dt = pg.locator('[role=dialog]').filter(has=pg.locator('[data-ax="cboTimeID"]')).first
    dt.wait_for(timeout=10000)
    dt.locator('[data-ax="cmdOK"]').click(); pg.wait_for_timeout(800)
    cm = pg.locator('[role=dialog]').filter(has=pg.locator('textarea[aria-label="txtComments"]'))
    if cm.count():
        cm.first.locator('[data-ax="cmdOK"]').click(); pg.wait_for_timeout(800)
    t, m = msgbox(20000)
    check("Email Invoice finishes with the Access message", (t, m) == ("Email Invoice", "Emails were sent."), (t, m))
    drafts = pg.locator('[role=dialog][aria-label$="- Message (HTML)"]')
    check("One Outlook message per selected contact is open for review", drafts.count() == 1, drafts.count())
    d0 = drafts.first
    check("The message is addressed to the contact", d0.locator('input[aria-label="To"]').input_value() == emails[idx], d0.locator('input[aria-label="To"]').input_value())
    check("The subject is the Access subject", "Invoice for Week Ending" in d0.locator('input[aria-label="Subject"]').input_value())
    check("The invoice is attached", d0.locator('[aria-label="Attachment"]').count() == 1)
    stamped = sql("SELECT InvoiceSent, ReadyToInvoice FROM tblCustomerWeeks WHERE CustomerID = ? AND AssignWeek = ? AND AssignYear = ?", (busy, aw[0], aw[1]))[0]
    check("The customer week is stamped at once (as the VBA does)", tuple(stamped) == (1, 0), stamped)
    d0.locator('input[aria-label="Subject"]').fill(d0.locator('input[aria-label="Subject"]').input_value() + " (reviewed)")
    d0.get_by_role("button", name="Send").click(); pg.wait_for_timeout(1500)
    # the demo has no mail account: Send reports it and the message stays open (nothing is lost); closing it sends nothing
    t, m = msgbox()
    check("Send without a mail account: the configuration message, the message stays open", m.startswith("E-mail is not configured")
          and pg.locator('[role=dialog][aria-label$="- Message (HTML)"]').count() == 1, (t, m))
    pg.locator('[role=dialog][aria-label$="- Message (HTML)"]').first.locator('button[aria-label="Close"]').click(); pg.wait_for_timeout(600)
    check("Closing the message discards it", pg.locator('[role=dialog][aria-label$="- Message (HTML)"]').count() == 0)

    # ---- Import to Update Hunter: the rules come from tblCustomerImportUpdateFields (no rows in the demo)
    tab("S Admin")
    ax("cmdImportToUpdateHunter").click()
    hw = win("Import to Update Hunter")
    sys.path.insert(0, "C:/Users/Comp-27-User/Documents/MC-Labor-AI-Automation/backend")
    from app.xlsx_writer import workbook  # noqa: E402
    hf = os.path.join(tempfile.gettempdir(), "tw14_hunter.xlsx")
    open(hf, "wb").write(workbook("Sheet1", ["Customer ID", "Company Name"], [[busy, "A"]]))
    with pg.expect_file_chooser() as fc:
        hw.locator('[data-ax="cmdBrowse"]').click()
    fc.value.set_files(hf)
    t, m = msgbox()
    check("Browse: 'The data file has been retrieved'", (t, m) == ("Browse", "The data file has been retrieved"), (t, m))
    hw.locator('[data-ax="cmdAnalyze"]').click()
    t, m = msgbox()
    check("Analyze with no field catalogue rows: nothing is matched (as Access with an empty table)",
          (t, m) == ("Cannot Analyze", "Please match some Import Fields with Database Fields before attempting to Analyze."), (t, m))
    hw.locator('[data-ax="cmdClose"]').click()
    yes("not been completely imported")

    # ---- Office Staff Notes: Health Insurance Calculator (test-only company plan)
    pc = sql("SELECT PullDownContractWith_PayrollCoID FROM tblPullDownContractWith_PayrollCo ORDER BY PullDownContractWith_PayrollCoID LIMIT 1")[0][0]
    sql("INSERT INTO tblPullDownHealthInsurancePolicies (PullDownHealthInsurancePolicyContractWith_PayrollCoID, PullDownHealthInsurancePolicyDesc, "
        "PullDownHealthInsurancePolicyLegalName, PullDownHealthInsurancePolicyCostFamily, PullDownHealthInsurancePolicyCostIndividual) VALUES (?, 'Browser plan', 'BP', 1000, 320)", (pc,))
    ax("cmdOfficeStaffNotes").click()
    w = win("Office Staff Notes")
    lists = api("/api/tracking/margin-calc/lists")
    st = lists["states"][0]["id"]
    w.locator('[data-ax="cboSiteStateID1"]').select_option(str(st)); pg.wait_for_timeout(800)
    cw_opts = w.locator('[data-ax="cboContractWith_PayrollCoID1"] option').all()
    w.locator('[data-ax="cboContractWith_PayrollCoID1"]').select_option(cw_opts[1].get_attribute("value")); pg.wait_for_timeout(800)
    wcc_opts = w.locator('[data-ax="cboWccDesc1"] option').all()
    w.locator('[data-ax="cboWccDesc1"]').select_option(wcc_opts[1].get_attribute("value")); pg.wait_for_timeout(800)
    w.locator('[data-ax="txtHealth1"]').dblclick()
    t, m = msgbox()
    check("Health double-click without Pay Rate: the fourth check", m == "Please enter a value for Pay Rate before attempting to use the Health Insurance Calculator.", m)
    w.locator('input[aria-label="txtPayRate1"]').fill("20"); w.locator('input[aria-label="txtPayRate1"]').press("Enter"); pg.wait_for_timeout(800)
    w.locator('[data-ax="txtHealth1"]').dblclick()
    hc = win("Health Insurance Calculator")
    check("Calculator: Pay Rate copied ($20.00), Average Hrs 160.00", hc.locator('[data-ax="txtPayRateBeforeHealthIns"]').inner_text().strip() == "$20.00"
          and hc.locator('[data-ax="txtAverageHoursPerMonth"]').inner_text().strip() == "160.00")
    hc.locator('[data-ax="cmdTransferCosts"]').click()
    t, m = msgbox()
    check("Transfer Costs without a type", (t, m) == ("Cannot Transfer Costs", "Please select the type of policy before attempting to transfer costs."), (t, m))
    opt = [o for o in hc.locator('[data-ax="cboHealthInsurancePolicyID"] option').all() if "Browser plan" in o.inner_text()][0]
    hc.locator('[data-ax="cboHealthInsurancePolicyID"]').select_option(opt.get_attribute("value")); pg.wait_for_timeout(1000)
    check("Family company cost / hour = 1000 / 160 = $6.25", hc.locator('[data-ax="txtCompanyCostPerHrFamily"]').inner_text().strip() == "$6.25",
          hc.locator('[data-ax="txtCompanyCostPerHrFamily"]').inner_text())
    check("Individual 320 / 160 = $2.00", hc.locator('[data-ax="txtCompanyCostPerHrIndividual"]').inner_text().strip() == "$2.00")
    hc.locator('[data-ax="chkPolicySelectedIndividual"]').check(); pg.wait_for_timeout(200)
    hc.locator('[data-ax="chkPolicySelectedFamily"]').check(); pg.wait_for_timeout(200)
    check("The Select boxes are exclusive", not hc.locator('[data-ax="chkPolicySelectedIndividual"]').is_checked())
    hc.locator('[data-ax="cmdTransferCosts"]').click()
    yes("This will overwrite any existing value for Health on the Margin Calculator 1.")
    pg.wait_for_timeout(1200)
    check("Transfer writes Health = $6.25 and closes the calculator", pg.locator('[role=dialog][aria-label="Health Insurance Calculator"]').count() == 0
          and w.locator('input[aria-label="txtHealth1"]').input_value() == "6.25", w.locator('input[aria-label="txtHealth1"]').input_value())
    close(w)
    sql("DELETE FROM tblPullDownHealthInsurancePolicies WHERE PullDownHealthInsurancePolicyDesc = 'Browser plan'")   # the test-only plan

    # ---- Email Templates editor
    ax("cmdEmailTemplates").click()
    et = win("Email/Text/Letter/Postcard Templates")
    et.locator('[data-ax="cmdNew"]').click()
    ib = pg.locator('[role=dialog][aria-label="New Template"]'); ib.wait_for(timeout=5000)
    ib.locator('input[aria-label="InputBox"]').fill(TEMPLATE); ib.get_by_role("button", name="OK").click(); pg.wait_for_timeout(400)
    check("New: the name is set", et.locator('[data-ax="txtEmailTemplate"]').inner_text().strip() == TEMPLATE)
    et.locator('[data-ax="cmdSave"]').click()
    t, m = msgbox()
    check("Save without a type: 'Please enter a value for Email Type.'", (t, m) == ("Missing Information", "Please enter a value for Email Type."), (t, m))
    et.locator('[data-ax="cboEmailTemplateType"]').select_option("Customer"); pg.wait_for_timeout(600)
    check("Type sets Send Type = Email", et.locator('[data-ax="cboEmailTemplateSendType"]').input_value() == "Email")
    et.locator('[data-ax="cboEmailTemplateQuery"]').select_option("qryEmailTemplates_Customer"); pg.wait_for_timeout(600)
    flist = et.locator('[aria-label="sfrQueryFieldNames"]')
    check("The field picker lists the query's fields A-Z", "CustBusName" in flist.inner_text())
    et.locator('input[aria-label="EmailTemplateSubject"]').fill("Hello ")
    et.locator('[data-ax="cmdInsertIntoSubject"]').click()
    t, m = msgbox()
    check("Insert with no field selected", (t, m) == ("Insert", "Please select a Query Field Name before using Insert."), (t, m))
    flist.get_by_text("CustBusName", exact=True).click(); pg.wait_for_timeout(200)
    et.locator('input[aria-label="EmailTemplateSubject"]').click(); pg.keyboard.press("End")
    et.locator('[data-ax="cmdInsertIntoSubject"]').click(); pg.wait_for_timeout(200)
    check("Insert puts [CustBusName] at the caret", et.locator('input[aria-label="EmailTemplateSubject"]').input_value() == "Hello [CustBusName]",
          et.locator('input[aria-label="EmailTemplateSubject"]').input_value())
    et.locator('[aria-label="EmailTemplateBody"]').click(); pg.keyboard.type("Dear customer, ")
    et.locator('[data-ax="cmdInsertSignatureIntoBody"]').click(); pg.wait_for_timeout(200)
    check("Insert [Signature] into the Body", "[Signature]" in et.locator('[aria-label="EmailTemplateBody"]').inner_text())
    et.locator('[data-ax="cmdSave"]').click(); pg.wait_for_timeout(1200)
    check("Saved and listed under Customer", TEMPLATE in et.locator('[aria-label="sfrEmailTemplatesList"]').inner_text())
    et.locator('[data-ax="cboEmailTemplateSendType"]').select_option("Text"); pg.wait_for_timeout(300)
    check("Text: Subject and pictures disabled", et.locator('input[aria-label="EmailTemplateSubject"]').is_disabled()
          and et.locator('[data-ax="cmdGetSignature"]').is_disabled())
    et.locator('[data-ax="cmdCancel"]').click()
    yes("You will lose any changes")
    check("Cancel retrieves the saved template (Email again)", et.locator('[data-ax="cboEmailTemplateSendType"]').input_value() == "Email")
    et.locator('[data-ax="cmdPreview"]').click()
    t, m = msgbox()
    check("Preview: the office default customer is not in the demo -> 'There is no qryEmailTemplates_Customer query.'",
          (t, m) == ("Replacements Failed", "There is no qryEmailTemplates_Customer query."), (t, m))
    pv = win("Preview Email")
    check("Preview shows the tokens literally (Access behaviour)", "[CustBusName]" in pv.inner_text())
    pv.locator('[data-ax="cmdOK"]').click(); pg.wait_for_timeout(300)
    et.locator(f'[aria-label="select {TEMPLATE}"]').click()
    et.locator('[data-ax="cmdDelete"]').click()
    yes("Are you sure that you want to delete the selected records?")
    pg.wait_for_timeout(1000)
    blocked = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]').filter(has_text="CANNOT")
    if blocked.count():
        msgbox()
    close(et)

    # ---- Customer Menu: the per-user popups (Customer Setup, then Job App Status)
    pg.reload(wait_until="networkidle"); ax("cboCustomerSelectDropDown").select_option(str(busy)); pg.wait_for_timeout(1500)
    menu = api(f"/api/tracking/customer-menu?week={week}")
    ax("cmdCustomerMenu").click()
    win("Customer Menu")
    if menu["setup"]:
        cs = win("Customer Setup")
        check("Customer Setup lists the customers that are not set up", cs.locator('[aria-label="sfrCustomerSetUp"] tbody tr').count() == len(menu["setup"]))
        cs.locator('[data-ax="cmdFillFirstDayInTracking"]').click(); pg.wait_for_timeout(2500)
        check("Fill First Day in Tracking: 'n of total'", f"{len(menu['setup'])} of {len(menu['setup'])}" in cs.inner_text())
        close(cs)
    ja = win("Tracking Job App Status")
    check("Job App Status opens after Customer Setup (even when empty)", ja.locator('[aria-label="frmTrackingJobAppStatus"]').count() == 1)
    close(ja)

    # ---- the per-user rule: a see-customers 2 user sees other salesmen's customers read-only
    me = sql("SELECT OfficeStaffID FROM tblOfficeStaff WHERE Initials = 'ADMIN'")[0][0]
    sm = sql("SELECT PullDownSalesmanID, PullDownSalesmanSeeCustomersID FROM tblPullDownSalesman WHERE OfficeStaffID = ? ORDER BY PullDownSalesmanID LIMIT 1", (me,))[0]
    other = sql("SELECT CustomerID FROM tblCustomer WHERE CustomerProfileTypeID = 1 AND CustomerShowInTracking = 1 AND (SalesmanID IS NOT NULL AND SalesmanID <> ?) "
                "AND (ContractSalesmanID IS NULL OR ContractSalesmanID <> ?) LIMIT 1", (sm[0], sm[0]))[0][0]
    sql("UPDATE tblPullDownSalesman SET PullDownSalesmanSeeCustomersID = 2 WHERE PullDownSalesmanID = ?", (sm[0],))
    try:
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        pick(other)
        check("Another salesman's customer opens read-only (Delete / New Assignment hidden)",
              not ax("cmdNewAssignment").is_visible() and not ax("cmdDelete").is_visible())
        sql("UPDATE tblPullDownSalesman SET PullDownSalesmanSeeCustomersID = NULL WHERE PullDownSalesmanID = ?", (sm[0],))
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        t, m = msgbox()
        check("Not a salesman: 'The logged in user is not set up as a salesman ...' (Assign Cust)",
              (t, m) == ("Assign Cust", "The logged in user is not set up as a salesman and cannot view Tracking records."), (t, m))
    finally:
        sql("UPDATE tblPullDownSalesman SET PullDownSalesmanSeeCustomersID = ? WHERE PullDownSalesmanID = ?", (sm[1], sm[0]))

    check("No page errors", not errors, errors[:2])
    b.close()
print(f"{sum(RES)}/{len(RES)} passed")
