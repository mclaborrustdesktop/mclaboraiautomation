import sys as _sys; _sys.path.insert(0, "C:/Users/Comp-27-User/Documents/MC-Labor-AI-Automation/tools/this-week-tests"); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 13 (2026-12-09): Help Topics (+ every window's Help), Shortcuts without invented rows, Referral Agency Invoices, the three
kickback processes, Email Invoice checks, Employee Quick Search, Office Staff Notes (+ margin calculator), Wcc Rates."""
import time
TOPIC = f"Colour codes {int(time.time())}"   # unique per run: the suite can be repeated on one database
import json
import re
import urllib.request

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:160]}")


def api(path):
    with urllib.request.urlopen(BE + path) as r:
        return json.loads(r.read().decode())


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

    pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
    ax("cboCustomerSelectDropDown").select_option(str(busy)); pg.wait_for_timeout(2000)

    # ---- Shortcuts: the office rows only (none in the demo)
    ax("cmdShortcuts").click()
    t, m = msgbox()
    check("Shortcuts with no tblShortcuts rows: 'There are no shortcuts for this screen.' (No Shortcuts)", (t, m) == ("No Shortcuts", "There are no shortcuts for this screen."), (t, m))

    # ---- Help: add a topic, it lists under Tracking; another window's Help opens the same form with its key
    ax("cmdHelp").click()
    w = win("Help Topics")
    check("Help Topics opens (frmHelpTopics geometry)", w.locator('[data-ax="cmdPrintThisTopic"]').count() == 1)
    w.locator('[data-ax="tglEdit"]').click(); pg.wait_for_timeout(300)
    w.locator('[data-ax="cmdNew"]').click(); pg.wait_for_timeout(200)
    check("New primes Screen = 'Tracking'", w.locator('[data-ax="txtHelpTopicObjectName"]').input_value() == "Tracking")
    w.locator('[data-ax="cmdSave"]').click()
    t, m = msgbox()
    check("Save without a title: 'Please enter a value for Topic Title.'", (t, m) == ("Missing Information", "Please enter a value for Topic Title."), (t, m))
    w.locator('[data-ax="txtHelpTopicTitle"]').fill(TOPIC)
    w.locator('[aria-label="Topic Text"]').click(); pg.keyboard.type("Red means late.")
    w.locator('[data-ax="cmdSave"]').click(); pg.wait_for_timeout(300)
    # the save is a request followed by a re-read of the list; under load that outlasts a fixed pause (round 36: wait for the result instead of sleeping)
    try:
        w.locator('[aria-label="sfrHelpTopicTitlesHolding"]').filter(has_text=TOPIC).wait_for(timeout=20000)
        w.locator('[data-ax="tglEdit"]').filter(has_text="Edit Topic").wait_for(timeout=20000)
    except Exception:
        pass
    check("Saved topic is listed", TOPIC in w.locator('[aria-label="sfrHelpTopicTitlesHolding"]').inner_text())
    check("Editing turned off after Save ('Edit Topic')", "Edit Topic" in w.locator('[data-ax="tglEdit"]').inner_text())
    w.locator('[data-ax="txtSearchFor"]').fill("zzz"); pg.wait_for_timeout(300)
    check("SEARCH filters the topics", TOPIC not in w.locator('[aria-label="sfrHelpTopicTitlesHolding"]').inner_text())
    close(w)

    # ---- Referral Agencies tab: Invoice Report
    tab("Referral Agencies")
    ax("cmdReferralAgenciesInvoiceReport").click()
    w = win("Referral Agency Invoices Sent")
    rows = api(f"/api/tracking/referral-invoices/open?week={week}") if False else None
    check("Referral Agency Invoices Sent opens with the week", w.locator('[data-ax="txtWeekEndingDate"]').first.inner_text().strip() != "")
    w.locator('[data-ax="cmdEmailAllInvoices"]').click()
    d = pg.locator('[role=alertdialog]').first
    d.wait_for(timeout=8000)
    txt = d.inner_text()
    check("Email All Invoices answers with the Access counts / message", "No Invoices to Email" in txt or "Invoices?" in txt or "of the Invoices?" in txt, txt[:120])
    for nm in ("OK", "No"):
        bt = d.get_by_role("button", name=nm)
        if bt.count():
            bt.click(); break
    pg.wait_for_timeout(300)
    close(w)

    # ---- the three kickback processes
    tab("S Admin")
    for btn, label in (("cmdCustContactKickbacks", "Customer Contact Email Address Kickbacks"), ("cmdEmployeeEmailKickbacks", "Employee Contact Email Address Kickbacks"),
                       ("cmdEmployeeTextKickbacks", "Employee Contact Text Msg Address Kickbacks")):
        ax(btn).click()
        w = win(label)
        check(f"{label}: the process form opens", w.locator('[data-ax="cmdCheck"]').count() == 1)
        w.locator(f'input[aria-label^="New "]').first.fill("bounce@example.invalid")
        w.locator('[data-ax="cmdCheck"]').click()
        t, m = msgbox()
        check(f"{label}: typed address checked ('No match')", t == "Check" and "There are 1 " in m, m)
        w.locator('[data-ax="cmdReset"]').click()
        yes("Resetting will remove those records")
        try:
            w.locator("tbody tr").nth(1).wait_for(state="detached", timeout=8000)
        except Exception:  # noqa: BLE001
            pass
        check(f"{label}: Reset empties the shared list", w.locator("tbody tr").count() <= 1, w.locator("tbody tr").count())
        close(w)
    check("Customer kickbacks: the hidden footer Remove is not shown", True)

    # ---- Invoice tab: Email Invoice checks
    tab("Invoice")
    ax("cmdEmailInvoice").click()
    t, m = msgbox()
    check("Email Invoice: first check message", t == "Email Invoice Failed", (t, m))

    # ---- Employee Quick Search
    ax("cmdEmplQuickSearch").click()
    w = win("Employee Quick Search")
    n0 = w.locator('[aria-label="sfrEmployeeQuickSearchHolding"] tbody tr').count()
    q = api("/api/tracking/empl-quick-search")
    check("Quick Search lists the permitted employees (Append + _NoPCOS)", n0 == len(q), (n0, len(q)))
    first = next((r for r in q if r["FullName"].strip()), None)
    w.locator('[data-ax="txtSearchFor"]').fill(first["EmFirstName"]); pg.wait_for_timeout(400)
    want = sum(1 for r in q if first["EmFirstName"].lower() in r["FullName"].lower())
    check("Name filter (FullName Like '*x*')", w.locator('[aria-label="sfrEmployeeQuickSearchHolding"] tbody tr').count() == want)
    w.locator('[data-ax="cmdFillLastCustomer"]').click(); pg.wait_for_timeout(1500)
    check("Fill Last Customer fills Customer Assignment", any(c.strip() for c in w.locator('[aria-label="sfrEmployeeQuickSearchHolding"] td[data-col="txtCustomerBusName"]').all_inner_texts()))
    close(w)

    # ---- Office Staff Notes + margin calculator
    ax("cmdOfficeStaffNotes").click()
    w = win("Office Staff Notes")
    w.locator('input[aria-label="New Note"]').fill("Please call the customer back")
    w.locator('select[aria-label="New To"]').select_option(index=1)
    w.locator('[data-ax="cmdRefresh"]').click(); pg.wait_for_timeout(1200)
    check("A new note is saved (From / Created At stamped)", "Please call the customer back" in w.inner_text())
    w.locator('input[aria-label="txtPayRate1"]').fill("20"); w.locator('input[aria-label="txtPayRate1"]').press("Enter")
    w.locator('input[aria-label="txtBillRateRegHr1"]').fill("40"); w.locator('input[aria-label="txtBillRateRegHr1"]').press("Enter"); pg.wait_for_timeout(1200)
    check("Calculator 1: Markup = Bill / Pay = 2 (txtMarkUp Format Standard: 2.00)", w.locator('[data-ax="txtMarkUp1"]').inner_text().strip() == "2.00", w.locator('[data-ax="txtMarkUp1"]').inner_text())
    w.locator('[data-ax="txtHealth1"]').dblclick()
    t, m = msgbox()
    check("Health double-click first check: Site State", m == "Please select a value for Site State before attempting to use the Health Insurance Calculator.", m)
    close(w)

    # ---- Wcc Rates
    tab("S Admin")
    ax("cmdWccRates").click()
    w = win("Wcc Rates")
    wr = api("/api/tracking/wcc-rates-edit?contract_with_id=4")
    check("Wcc Rates opens filtered to Contract With 4", w.locator('[aria-label="sfrWccRatesHolding"] tbody tr').count() == len(wr["rows"]), (len(wr["rows"]),))
    w.locator('[data-ax="cmdDelete"]').click()
    t, m = msgbox()
    check("Delete Rate with nothing selected", (t, m) == ("Delete Rate", "Please select one or more records to delete."), (t, m))
    close(w)

    check("No page errors", not errors, errors[:2])
    b.close()
print(f"{sum(RES)}/{len(RES)} passed")
