"""Round 70: This Week (frmTrackingEdit) compared with the Access copy, same customer, same week, same action. Read-only on both sides.

Access side: the kept Access copy (linked to the LOCAL SQL Server, opened read-only through DAO, no VBA / macros) runs the SELECT
part of each Access query or VBA statement, with the form references replaced by the week / customer under test
(tools: scratchpad r70/ref/access_ref.ps1; its output goes to this process only, never to disk).
Web side: the real-data staging stack (shared password, SHARED_FINANCIALS=false, search-only) - the API the page uses and the page itself.

Prints PASS / FAIL lines that name the Access control; never prints names, contact data or amounts (ids and counts only).

usage: backend/.venv/Scripts/python.exe tools/this-week-tests/r70_access_compare.py <key dir> <access copy> <ref runner .ps1> <contract-with ids> [weeks m/d/yyyy,...]
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

KEYS, COPY, RUNNER = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
CW = [int(x) for x in sys.argv[4].split(",") if x.strip().isdigit()]
WEEKS = (sys.argv[5] if len(sys.argv) > 5 else "12/11/2026,12/4/2026").split(",")
PW = (KEYS / "settings.txt").read_text(encoding="utf-8").split()[0]
FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
fails, passes = [], []


def check(ok, msg, detail=""):
    (passes if ok else fails).append(msg)
    print(("PASS " if ok else "FAIL ") + msg + (f"  [{detail}]" if detail and not ok else ""), flush=True)


def access(queries: dict) -> dict:
    """Run {name: SELECT} on the Access copy; returns {name: [dict rows]}."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(queries, f)
        qf = f.name
    try:
        p = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", RUNNER, "-Copy", COPY, "-QueryFile", qf],
                           capture_output=True, timeout=1800)
    finally:
        os.unlink(qf)
    if p.returncode:
        raise SystemExit("Access reference failed: " + p.stderr.decode("utf-8", "ignore")[-800:])
    raw = json.loads(p.stdout.decode("utf-8-sig"))
    out = {}
    for k, rows in raw.items():
        if rows and rows[0] and rows[0][0] == "__error__":
            raise SystemExit(f"Access query {k} failed: {rows[0][1][:300]}")
        if rows and not isinstance(rows[0], list):       # ConvertTo-Json flattens a single row
            rows = [rows]
        head = rows[0] if rows else []
        out[k] = [dict(zip(head, r if isinstance(r, list) else [r])) for r in rows[1:]]
    return out


def access_week_year(d: date):
    """DatePart("ww", d, 7, 1) and DatePart("yyyy", d): weeks start on Saturday, week 1 holds Jan 1."""
    jan1 = date(d.year, 1, 1)
    start = jan1 - __import__("datetime").timedelta(days=(jan1.weekday() - 5) % 7)       # the Saturday on / before Jan 1
    return (d - start).days // 7 + 1, d.year


def nz(v):
    return "" if v is None else str(v).strip()


def d10(v):
    """A date (Access 'yyyy-mm-ddT..' / web 'yyyy-mm-dd...') -> 'yyyy-mm-dd' or ''."""
    return "" if not v else str(v)[:10]


def ids(seq, key):
    return [r[key] for r in seq]


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f"position {i}"
    return f"lengths {len(a)} / {len(b)}" if len(a) != len(b) else ""


CWL = ",".join(str(x) for x in CW) or "-1"


def main():
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        ctx = br.new_context(viewport={"width": 1920, "height": 1080})
        pg = ctx.new_page()
        pg.goto(f"{FE}/login", wait_until="networkidle")
        pg.locator("#site-password").fill(PW)
        pg.get_by_role("button", name="Enter").click()
        pg.wait_for_timeout(3000)
        tok = pg.evaluate("() => window.localStorage.getItem('mclabor.token')")
        H = {"Authorization": f"Bearer {tok}"}

        def api(path):
            r = ctx.request.get(BE + path, headers=H, timeout=120000)
            assert r.ok, (path.split("?")[0], r.status)
            return r.json()

        perm_all_jobs = api("/api/tracking/feature-permission?object_name=All%20Jobs%20in%20Tracking&control_name=All%20Jobs%20in%20Tracking").get("ok")

        for wk in WEEKS:
            d = datetime.strptime(wk, "%m/%d/%Y").date()
            W, Y = access_week_year(d)
            tag = f"week {d.isoformat()}"
            es = api(f"/api/tracking/edit-screen?week={d.isoformat()}")

            # ---------------- Access queries for this week
            q = {
                # cboCustomerSelectDropDown: qryTrackingEditCustomerSelectDropDown_Append + SeePayrollCo (the shared Contract-With list) + _UpdatePayrollCo / _UpdateCustStatus, row source ORDER BY CustBusName
                "cust": "SELECT DISTINCT tblCustomer.CustomerID, tblCustomer.CustBusName, tblPullDownContractWith_PayrollCoLocal.PullDownContractWith_PayrollCoName AS PC, "
                        "tblPullDownCustStatusLocal.PullDownCustStatus AS ST FROM (tblCustomer LEFT JOIN tblPullDownContractWith_PayrollCoLocal ON tblCustomer.CustContractWith_PayrollCoID = "
                        "tblPullDownContractWith_PayrollCoLocal.PullDownContractWith_PayrollCoID) LEFT JOIN tblPullDownCustStatusLocal ON tblCustomer.CustStatusID = tblPullDownCustStatusLocal.PulldownCustStatusID "
                        f"WHERE tblCustomer.CustomerProfileTypeID=1 AND tblCustomer.CustomerShowInTracking=True AND (tblCustomer.CustContractWith_PayrollCoID Is Null OR tblCustomer.CustContractWith_PayrollCoID In ({CWL})) "
                        "ORDER BY tblCustomer.CustBusName",
                # SetCustomerID (Prev / Next): the week's customers ORDER BY tblTracking.CustomerBusName
                "nav": "SELECT DISTINCT tblTracking.CustomerID, tblTracking.CustomerBusName FROM tblTracking INNER JOIN tblCustomer ON tblTracking.CustomerID = tblCustomer.CustomerID "
                       f"WHERE tblTracking.AssignWeek={W} AND tblTracking.AssignYear={Y} AND (tblCustomer.CustContractWith_PayrollCoID Is Null OR tblCustomer.CustContractWith_PayrollCoID In ({CWL})) "
                       "ORDER BY tblTracking.CustomerBusName",
                # tblCustomerWeeks (sfrTrackingEditCustomerWeeks / WeeksB): Invoice Sent, Ready To Invoice, All Hours In
                "cw": f"SELECT CustomerID, InvoiceSent, InvoiceSentUserName, InvoiceSentTimestamp, ReadyToInvoice, ReadyToInvoiceUserName, ReadyToInvoiceTimestamp, AllHoursIn, InvoiceNum FROM tblCustomerWeeks WHERE AssignWeek={W} AND AssignYear={Y}",
                # the sheet rows: tblTracking.* copied into tblTrackingEditHolding
                "rows": "SELECT tblTracking.TrackingID, tblTracking.CustomerID, tblTracking.ProjectID, tblTracking.EmployeeID, tblTracking.EmFirstName, tblTracking.EmLastName, tblTracking.EmMiddle, "
                        "tblTracking.SiteName, tblTracking.JobApplicationStatusDesc, tblTracking.HLinkTimesheet, tblTracking.SatStatusFlagID, tblTracking.SunStatusFlagID, tblTracking.MonStatusFlagID, "
                        "tblTracking.TueStatusFlagID, tblTracking.WedStatusFlagID, tblTracking.ThuStatusFlagID, tblTracking.FriStatusFlagID, tblTracking.PayrollCoOnSiteInitials "
                        f"FROM tblTracking WHERE tblTracking.AssignWeek={W} AND tblTracking.AssignYear={Y}",
            }
            A = access(q)

            # ---- Assigned Customer drop-down: the same customers, in the same order, with the same Payroll Company / Status columns
            web_c = es["customers"]
            a_ids, w_ids = ids(A["cust"], "CustomerID"), ids(web_c, "CustomerID")
            check(set(a_ids) == set(w_ids), f"cboCustomerSelectDropDown ({tag}): the same {len(a_ids)} customers as Access", f"access {len(a_ids)} web {len(w_ids)}, only access {len(set(a_ids) - set(w_ids))}, only web {len(set(w_ids) - set(a_ids))}")
            common = [c for c in a_ids if c in set(w_ids)]
            check(common == [c for c in w_ids if c in set(a_ids)], f"cboCustomerSelectDropDown ({tag}): the same order (ORDER BY CustBusName, Access text order)", first_diff(common, [c for c in w_ids if c in set(a_ids)]))
            aw = {r["CustomerID"]: r for r in A["cust"]}
            bad = [c["CustomerID"] for c in web_c if c["CustomerID"] in aw and (nz(c.get("payroll_co")) != nz(aw[c["CustomerID"]]["PC"]) or nz(c.get("status")) != nz(aw[c["CustomerID"]]["ST"]))]
            check(not bad, f"cboCustomerSelectDropDown ({tag}): the Payroll Company and Status columns", f"{len(bad)} differ, e.g. id {bad[:3]}")

            # ---- Prev / Next customer (SetCustomerID): the same sequence
            a_nav = ids(A["nav"], "CustomerID")
            w_nav = ids(es["assigned_customers"], "CustomerID")
            check(a_nav == w_nav, f"cmdPrevCustomerID / cmdNextCustomerID ({tag}): the same {len(a_nav)} customers in the same order (ORDER BY tblTracking.CustomerBusName)", first_diff(a_nav, w_nav))
            dup = len(a_nav) - len(set(a_nav))
            check(dup == 0 or len(w_nav) == len(a_nav), f"cmdCustomerID ({tag}): a customer saved under two names appears {'twice' if dup else 'once'} as in Access", f"access duplicates {dup}")

            # ---- per customer: header, job list, customer week, sheet rows
            acw = {r["CustomerID"]: r for r in A["cw"]}
            arows = {}
            for r in A["rows"]:
                arows.setdefault(r["CustomerID"], []).append(r)
            custs = list(dict.fromkeys(w_nav))
            # header: the tblCustomer fields the AfterUpdate reads (the flagship customer when FlagshipCustomerID is set)
            hdr_ids = sorted(set(custs))
            H1 = access({"c": "SELECT tblCustomer.CustomerID, tblCustomer.FlagshipCustomerID, tblCustomer.CustContractWith_PayrollCoID AS CW, tblCustomer.CustBusName FROM tblCustomer "
                               f"WHERE tblCustomer.CustomerID In ({','.join(map(str, hdr_ids)) or '-1'})"})["c"]
            flag = {r["CustomerID"]: r["FlagshipCustomerID"] for r in H1}
            cwof = {r["CustomerID"]: r["CW"] for r in H1}
            src_ids = sorted(set(hdr_ids) | {f for f in flag.values() if f})
            H2 = access({
                "c": f"SELECT tblCustomer.* FROM tblCustomer WHERE tblCustomer.CustomerID In ({','.join(map(str, src_ids)) or '-1'})",
                "pc": "SELECT PullDownContractWith_PayrollCoID AS id, PullDownContractWith_PayrollCoInitials AS ini, PullDownContractWith_PayrollCoName AS nm FROM tblPullDownContractWith_PayrollCoLocal",
                "sm": "SELECT PullDownSalesmanID AS id, PullDownSalesmanFName & ' ' & PullDownSalesmanLName AS nm FROM tblPullDownSalesmanLocal",
                "ps": "SELECT PullDownCustPaymentStatusID AS id, PullDownCustPaymentStatus AS nm FROM tblPullDownCustPaymentStatusLocal",
                "cc": "SELECT tblCustomerContacts.CustomerID, tblCustomerContacts.CustomerContactID, tblCustomerContacts.CustomerContactFName, tblCustomerContacts.CustomerContactLName, "
                      "tblCustomerContacts.CustomerContactEmail, tblCustomerContacts.CustomerContactCell, tblCustomerContacts.CustomerContactOfficePhone, tblCustomerContacts.CustomerContactNotes, "
                      "tblCustomerContacts.CustomerContactSort, tblPullDownCustomerContactTitles.PullDownCustomerContactTitle FROM tblCustomerContacts LEFT JOIN tblPullDownCustomerContactTitles "
                      "ON tblCustomerContacts.CustomerContactTitleID = tblPullDownCustomerContactTitles.PullDownCustomerContactTitleID "
                      f"WHERE tblCustomerContacts.CustomerID In ({','.join(map(str, src_ids)) or '-1'}) ORDER BY tblCustomerContacts.CustomerID, tblCustomerContacts.CustomerContactSort, "
                      "tblCustomerContacts.CustomerContactFName, tblCustomerContacts.CustomerContactLName",
            })
            ac = {r["CustomerID"]: r for r in H2["c"]}
            pcs = {r["id"]: r for r in H2["pc"]}
            sms = {r["id"]: r["nm"] for r in H2["sm"]}
            pss = {r["id"]: r["nm"] for r in H2["ps"]}
            acc_contacts = {}
            for r in H2["cc"]:
                acc_contacts.setdefault(r["CustomerID"], []).append(r)
            # the job list (cboProjectSelectDropDown row source, DISTINCT, no ORDER BY): run per customer exactly as the combo does
            jq = {f"j{c}": "SELECT DISTINCT tblTracking.ProjectID, tblTracking.CustomerID, tblTracking.AssignWeek, tblTracking.AssignYear, tblTracking.SiteName, "
                           f"IIf({'True' if perm_all_jobs else 'False'}=False And [DoNotShowInTracking]=True,False,True) AS Show FROM tblProject INNER JOIN tblTracking ON tblProject.ProjectID = tblTracking.ProjectID "
                           f"WHERE tblTracking.CustomerID={c} AND tblTracking.AssignWeek={W} AND tblTracking.AssignYear={Y} AND "
                           f"IIf({'True' if perm_all_jobs else 'False'}=False And [DoNotShowInTracking]=True,False,True)=True" for c in custs}
            AJ = access(jq) if jq else {}

            n = {"jobs_set": 0, "jobs_order": 0, "jobs_name": 0, "wc": 0, "gl": 0, "contract": 0, "salesman": 0, "pay": 0, "cwname": 0, "hl": 0, "chk": 0, "flagship": 0,
                 "invsent": 0, "ready": 0, "allin": 0, "detail_error": 0, "chk_tbj": 0, "contact_sort": 0, "rows": 0, "names": 0, "job": 0, "jas": 0, "hlts": 0, "flags": 0, "contacts": 0, "contacts_order": 0, "contact_fields": 0}
            bad = {k: [] for k in n}
            for c in custs:
                one = api(f"/api/tracking/edit-screen?week={d.isoformat()}&customer_id={c}")
                info = one.get("customer_info") or {}
                # ---- job list
                aj = AJ.get(f"j{c}", [])
                wj = one.get("projects") or []
                n["jobs_set"] += 1
                if set(ids(aj, "ProjectID")) != set(ids(wj, "ProjectID")):
                    bad["jobs_set"].append(c)
                n["jobs_order"] += 1
                if ids(aj, "ProjectID") != ids(wj, "ProjectID"):
                    bad["jobs_order"].append(c)
                n["jobs_name"] += 1
                if {r["ProjectID"]: nz(r["SiteName"]) for r in aj} != {r["ProjectID"]: nz(r["SiteName"]) for r in wj}:
                    bad["jobs_name"].append(c)
                # ---- header (cboCustomerSelectDropDown_AfterUpdate)
                f = flag.get(c) or None
                src = ac.get(f or c) or {}
                own = ac.get(c) or {}
                n["flagship"] += 1
                if (info.get("flagship_customer_id") or None) != f:
                    bad["flagship"].append(c)
                pcid = cwof.get(c)
                ini = nz((pcs.get(pcid) or {}).get("ini"))
                sfx = "" if ini in ("", "GS") else ini.replace("&", "_")
                shown = (pcid or 0) not in (0, 2, 6)
                wcx = d10(src.get("WCxDate" + sfx)) if shown else ""
                glx = d10(src.get("GLxDate" + sfx)) if shown else ""
                n["wc"] += 1
                if wcx != d10(info.get("wcx_date")):
                    bad["wc"].append(c)
                n["gl"] += 1
                if glx != d10(info.get("glx_date")):
                    bad["gl"].append(c)
                n["contract"] += 1
                if d10(src.get("ContractDate")) != d10(info.get("contract_date")):
                    bad["contract"].append(c)
                n["salesman"] += 1
                if nz(sms.get(src.get("SalesmanID"))) != nz(info.get("salesman")):
                    bad["salesman"].append(c)
                n["pay"] += 1
                if nz(pss.get(src.get("CustPaymentStatusID"))) != nz(info.get("payment_status")):
                    bad["pay"].append(c)
                n["cwname"] += 1
                if nz((pcs.get(pcid) or {}).get("nm")) != nz(info.get("contract_with")):
                    bad["cwname"].append(c)
                n["hl"] += 1
                hl_a = [bool(nz(src.get(k + sfx))) and shown for k in ("HLinkSalesContract", "HLinkW9", "HLinkWCxDate", "HLinkGLxDate")]
                hl_w = [bool(nz(info.get(k))) for k in ("hl_sales_contract", "hl_w9", "hl_wcx", "hl_glx")]
                if hl_a != hl_w:
                    bad["hl"].append(c)
                n["chk"] += 1
                if [bool(src.get(k)) for k in ("SendTimesheetsWithInvoice", "UseTextA")] != [bool(info.get(k)) for k in ("send_timesheets_with_invoice", "use_text_a")]:
                    bad["chk"].append(c)
                n["chk_tbj"] += 1                               # withheld for the shared password when the key reads as financial
                if info.get("total_by_job_invoice") is None:
                    bad["chk_tbj"].append(f"{c}:withheld")
                elif bool(src.get("TotalByJobInvoice")) != bool(info.get("total_by_job_invoice")):
                    bad["chk_tbj"].append(c)
                # ---- customer week
                a = acw.get(c) or {}
                w = one.get("customer_week") or {}
                n["invsent"] += 1
                if (bool(a.get("InvoiceSent")), nz(a.get("InvoiceSentUserName")), d10(a.get("InvoiceSentTimestamp"))) != (bool(w.get("invoice_sent")), nz(w.get("sent_user")), d10(w.get("sent_ts"))):
                    bad["invsent"].append(c)
                n["ready"] += 1
                if (bool(a.get("ReadyToInvoice")), nz(a.get("ReadyToInvoiceUserName")), d10(a.get("ReadyToInvoiceTimestamp"))) != (bool(w.get("ready_to_invoice")), nz(w.get("ready_user")), d10(w.get("ready_ts"))):
                    bad["ready"].append(c)
                n["allin"] += 1
                if bool(a.get("AllHoursIn")) != bool(w.get("all_hours_in")):
                    bad["allin"].append(c)
                # ---- sheet rows
                ar = {r["TrackingID"]: r for r in arows.get(c, [])}
                wr = {r["tracking_id"]: r for r in one.get("rows") or [] if r.get("tracking_id")}
                n["rows"] += 1
                if set(ar) != set(wr):
                    bad["rows"].append(c)
                for t in set(ar) & set(wr):
                    x, y = ar[t], wr[t]
                    n["names"] += 1
                    if (nz(x["EmFirstName"]), nz(x["EmLastName"]), nz(x["EmMiddle"])) != (nz(y.get("first")), nz(y.get("last")), nz(y.get("middle"))):
                        bad["names"].append(t)
                    n["job"] += 1
                    if nz(x["SiteName"]) != nz(y.get("job")):
                        bad["job"].append(t)
                    n["jas"] += 1
                    if nz(x["JobApplicationStatusDesc"]) != nz((y.get("extra") or {}).get("JobApplicationStatusDesc")):
                        bad["jas"].append(t)
                    n["hlts"] += 1
                    wts = (y.get("extra") or {}).get("HLinkTimesheet", y.get("hl_timesheet"))
                    if wts is not None and nz(x["HLinkTimesheet"]) != nz(wts):
                        bad["hlts"].append(t)
                    elif wts is None and bool(nz(x["HLinkTimesheet"])) != bool(y.get("hl")):
                        bad["hlts"].append(t)
                    n["flags"] += 1
                    af = [x[k + "StatusFlagID"] for k in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri")]
                    wf = y.get("day_flags")
                    if isinstance(wf, dict):
                        wf = [wf.get(k) for k in ("sat", "sun", "mon", "tue", "wed", "thu", "fri")]
                    if [a0 or None for a0 in af] != [(v or None) if not isinstance(v, dict) else (v.get("id") or None) for v in (wf or [None] * 7)]:
                        bad["flags"].append(t)
                # ---- Co Contacts (follow the flagship customer)
                if one.get("customer_info") is not None:
                    rr = ctx.request.get(BE + f"/api/customers/{f or c}", headers=H, timeout=120000)
                    if not rr.ok:                              # the page then shows no contacts at all (setCustDetail({contacts: []}))
                        n["detail_error"] += 1
                        bad["detail_error"].append(f"{f or c}:HTTP {rr.status}")
                        n["contacts"] += 1
                        if acc_contacts.get(f or c):
                            bad["contacts"].append(c)
                        continue
                    n["detail_error"] += 1
                    cd = rr.json()
                    wc = cd.get("contacts") or []
                    acs = acc_contacts.get(f or c, [])
                    n["contacts"] += 1
                    if sorted(r["CustomerContactID"] for r in acs) != sorted(r.get("CustomerContactID") for r in wc):
                        bad["contacts"].append(c)
                    n["contacts_order"] += 1
                    if ids(acs, "CustomerContactID") != [r.get("CustomerContactID") for r in wc]:
                        bad["contacts_order"].append(c)
                    wmap = {r.get("CustomerContactID"): r for r in wc}
                    for r in acs:
                        y = wmap.get(r["CustomerContactID"])
                        if not y:
                            continue
                        n["contact_fields"] += 1
                        same = all(nz(r[k]) == nz(y.get(k)) for k in ("CustomerContactFName", "CustomerContactLName", "CustomerContactEmail", "CustomerContactNotes", "CustomerContactCell", "CustomerContactOfficePhone")) \
                            and nz(r["PullDownCustomerContactTitle"]) == nz(y.get("title_name"))
                        n["contact_sort"] += 1
                        if "CustomerContactSort" not in y or nz(r["CustomerContactSort"]) != nz(y.get("CustomerContactSort")):
                            bad["contact_sort"].append(f"{r['CustomerContactID']}:{'not sent' if 'CustomerContactSort' not in y else 'differs'}")
                        if not same:
                            bad["contact_fields"].append(r["CustomerContactID"])
            label = {"jobs_set": "cboProjectSelectDropDown: the same jobs", "jobs_order": "cboProjectSelectDropDown: the same order (DISTINCT, no ORDER BY)",
                     "jobs_name": "cboProjectSelectDropDown: the same job names (tblTracking.SiteName)", "flagship": "txtFlagshipCustomerID: the same flagship customer",
                     "wc": "txtWCxDate: the WC date (suffix by Contract-With initials, blank for Contract With 0 / 2 / 6)", "gl": "txtGLxDate: the GL date (same rule)",
                     "contract": "txtContractDate: the contract date", "salesman": "txtSalesman: the salesman name", "pay": "txtCustPaymentStatus: the payment status",
                     "cwname": "txtCustContractWith_PayrollCo: the Contract With name", "hl": "txtHLinkSalesContract / txtHLinkW9 / txtHLinkWCxDate / txtHLinkGLxDate: a link where Access has one",
                     "chk": "chkSendTimesheetsWithInvoice / chkUseTextA", "chk_tbj": "chkTotalByJobInvoice",
                     "contact_sort": "txtCustomerContactSort: the Sort value (tblCustomerContacts.CustomerContactSort)", "invsent": "chkInvoiceSent + txtInvoiceSentUserName / Timestamp",
                     "ready": "chkReadyToInvoice + txtReadyToInvoiceUserName / Timestamp", "allin": "chkAllHoursIn (frmTrackingEditCustomerWeeksB)",
                     "rows": "sfrTrackingEditHolding: the same assignments", "names": "txtEmFirstName / txtEmLastName / txtEmMiddle: the saved names",
                     "job": "txtJob: the saved job name", "jas": "txtJobApplicationStatusDesc: the Job App Status", "hlts": "txtHLinkTimesheet: the timesheet link",
                     "flags": "cboSatStatusFlagID .. cboFriStatusFlagID: the day status flags", "contacts": "sfrfrmTrackingEditCoContacts: the same contacts (flagship rule)",
                     "contacts_order": "sfrfrmTrackingEditCoContacts: ORDER BY CustomerContactSort, first, last",
                     "detail_error": "sfrfrmTrackingEditCoContacts / sfrTrackingEditBillRates: the customer record loads (GET /api/customers/{id})",
                     "contact_fields": "txtCustomerContactFName / LName / Email / Cell / OfficePhone / Notes / Title (the data the API sends)"}
            for k in n:
                if n[k]:
                    check(not bad[k], f"{label[k]} ({tag}, {n[k]} compared)", f"{len(bad[k])} differ, e.g. id {bad[k][:4]}")

        # ---------------- the page itself (one week, the first customers): the drop-down, the header boxes, Prev / Next, Reset, the Open buttons
        d = datetime.strptime(WEEKS[0], "%m/%d/%Y").date()
        es = api(f"/api/tracking/edit-screen?week={d.isoformat()}")
        pg.goto(f"{FE}/tracking/week?week={d.isoformat()}", wait_until="networkidle")
        pg.wait_for_timeout(3000)
        if pg.locator("[role=alertdialog]").count():
            pg.locator("[role=alertdialog] button").first.click(); pg.wait_for_timeout(300)

        def msgbox():
            dlg = pg.locator("[role=alertdialog]")
            dlg.first.wait_for(timeout=8000)
            t = dlg.first.inner_text()
            dlg.locator("button").first.click()
            pg.wait_for_timeout(300)
            return " ".join(t.split())

        def val(ax):
            el = pg.locator(f'[data-ax="{ax}"]').first
            if not el.count():
                return None
            return el.evaluate("e => (e.value !== undefined && e.tagName !== 'BUTTON' && e.tagName !== 'DIV' && e.tagName !== 'SPAN') ? e.value : e.innerText").strip()

        opts = pg.locator('select[data-ax="cboCustomerSelectDropDown"] option').evaluate_all("os => os.map(o => o.value).filter(v => v)")
        check([int(x) for x in opts] == [c["CustomerID"] for c in es["customers"]], "cboCustomerSelectDropDown: the page lists the drop-down rows in the API (= Access) order", first_diff([int(x) for x in opts], [c["CustomerID"] for c in es["customers"]]))
        for name, cap, title in (("cmdOpenWC", "Please select an Assigned Customer before trying to open a WCxDate file.", "Open WC Failed"),
                                 ("cmdOpenGL", "Please select an Assigned Customer before trying to open a GLxDate file.", "Open GL Failed"),
                                 ("cmdOpenContract", "Please select an Assigned Customer before trying to open a contract file.", "Open Contract Failed"),
                                 ("cmdOpenW9", "Please select an Assigned Customer before trying to open a W-9f file.", "Open W-9 Failed")):
            pg.locator(f'[data-ax="{name}"]').first.click()
            m = msgbox()
            check(cap in m and title in m, f"{name}: with no customer, Access's message '{title}'", m[:90])
        nav = es["assigned_customers"]
        prev_cap = val("cmdCustomerID")
        pg.locator('[data-ax="cmdNextCustomerID"]').first.click(); pg.wait_for_timeout(400)
        check(val("cmdCustomerID") == prev_cap == "", "cmdNextCustomerID: with no customer chosen nothing moves (IsNull(mvarCustomerID))", "")
        # choose the first assigned customer, then walk Next / Prev
        if nav:
            first = nav[0]["CustomerID"]
            pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(first)); pg.wait_for_timeout(5000)
            one = api(f"/api/tracking/edit-screen?week={d.isoformat()}&customer_id={first}")
            info = one["customer_info"]
            # the header boxes show the API values (compared with Access above), in the Access format (m/d/yyyy for dates)
            fmt = lambda v: "" if not v else f"{int(v[5:7])}/{int(v[8:10])}/{v[:4]}"
            for ax, v in (("txtWCxDate", fmt(info.get("wcx_date"))), ("txtGLxDate", fmt(info.get("glx_date"))), ("txtContractDate", fmt(info.get("contract_date"))),
                          ("txtSalesman", nz(info.get("salesman"))), ("txtCustPaymentStatus", nz(info.get("payment_status"))), ("txtCustContractWith_PayrollCo", nz(info.get("contract_with")))):
                got = val(ax)
                check(got is not None and got == v, f"{ax}: the header box shows the Access value", "differs" if got is not None else "not on the page")
            check(val("cmdCustomerID") == nz(nav[0]["name"]).replace("&&", "&"), "cmdCustomerID: the caption is the chosen customer", "")
            seq = [first]
            for _ in range(min(4, len(nav) - 1)):
                pg.locator('[data-ax="cmdNextCustomerID"]').first.click(); pg.wait_for_timeout(300)
                cap = val("cmdCustomerID")
                seq.append(next((c["CustomerID"] for c in nav if nz(c["name"]) == cap), None))
            check(seq == [c["CustomerID"] for c in nav[:len(seq)]], f"cmdNextCustomerID: {len(seq) - 1} steps follow the Access order", first_diff(seq, [c["CustomerID"] for c in nav[:len(seq)]]))
            pg.locator('[data-ax="cmdPrevCustomerID"]').first.click(); pg.wait_for_timeout(300)
            check(val("cmdCustomerID") == nz(nav[len(seq) - 2]["name"]) if len(seq) > 1 else True, "cmdPrevCustomerID: one step back", "")
            sheet_before = one.get("rows") and pg.locator("tr.wk-datarow").count()
            pg.locator('[data-ax="cmdCustomerID"]').first.click(); pg.wait_for_timeout(5000)
            now = pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.input_value()
            check(now == str(nav[len(seq) - 2]["CustomerID"]) if len(seq) > 1 else True, "cmdCustomerID: a click opens the customer shown on the button (cboCustomerSelectDropDown = mvarCustomerID)", "")
            for _ in range(len(nav) + 1):
                pg.locator('[data-ax="cmdNextCustomerID"]').first.click()
            pg.wait_for_timeout(400)
            check(val("cmdCustomerID") == nz(nav[-1]["name"]), "cmdNextCustomerID: stops at the last customer (.EOF -> no move)", "")
            # Reset: the customer and job drop-downs are emptied and the sheet is cleared
            pg.locator('[data-ax="cmdResetCustomerSelectDropDown"]').first.click(); pg.wait_for_timeout(2500)
            check(pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.input_value() == "" and pg.locator("tr.wk-datarow").count() == 0,
                  "cmdResetCustomerSelectDropDown: the customer is cleared and the sheet is empty (DELETE * FROM tblTrackingEditHolding)", f"rows before {sheet_before}")
            jsel = pg.locator('select[data-ax="cboProjectSelectDropDown"]').first
            check(jsel.count() == 0 or jsel.input_value() == "", "cmdResetCustomerSelectDropDown: the job is cleared (cboProjectSelectDropDown = Null)", "")
            # a customer with a WC link missing -> Access's second message
            miss = next((c for c in nav if not nz(api(f"/api/tracking/edit-screen?week={d.isoformat()}&customer_id={c['CustomerID']}")["customer_info"].get("hl_wcx"))), None)
            if miss:
                pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(miss["CustomerID"])); pg.wait_for_timeout(5000)
                pg.locator('[data-ax="cmdOpenWC"]').first.click()
                m = msgbox()
                check("The file is missing or the Hyperlinks button needs to be clicked." in m and "Open WC Failed" in m, "cmdOpenWC: no WC link -> 'The file is missing or the Hyperlinks button needs to be clicked.'", m[:90])
            # the job drop-down on the page = the API (= Access) list
            pg.locator('select[data-ax="cboCustomerSelectDropDown"]').first.select_option(value=str(first)); pg.wait_for_timeout(5000)
            jo = pg.locator('select[data-ax="cboProjectSelectDropDown"] option').evaluate_all("os => os.map(o => o.value).filter(v => v)")
            check([int(x) for x in jo] == [p["ProjectID"] for p in one.get("projects") or []], "cboProjectSelectDropDown: the page lists the API (= Access) jobs in that order", first_diff([int(x) for x in jo], [p["ProjectID"] for p in one.get("projects") or []]))
            if jo:
                rows_all = pg.locator("tr.wk-datarow").count()
                pg.locator('select[data-ax="cboProjectSelectDropDown"]').first.select_option(value=jo[0]); pg.wait_for_timeout(4000)
                want = sum(1 for r in one["rows"] if r.get("tracking_id") and r.get("project_id") == int(jo[0]))
                check(pg.locator("tr.wk-datarow").count() == want, "cboProjectSelectDropDown_AfterUpdate: the sheet shows only that job's assignments (ProjectID Like job & '*')", f"{pg.locator('tr.wk-datarow').count()} / {want} of {rows_all}")
            # the week box: a date in the week moves to the week ending; the customer / job are cleared (txtAssignDate_AfterUpdate)
            box = pg.locator('input[data-ax="txtAssignDate"]').first
            check(box.input_value() in (f"{d.month}/{d.day}/{d.year}", d.isoformat()), "txtAssignDate: shows the week-ending date", "")
            wk = pg.locator('[data-ax="txtAssignWeek"]').first
            if wk.count():
                aw_, ay_ = access_week_year(d)
                check(val("txtAssignWeek") == str(aw_), f"txtAssignWeek: DatePart('ww', date, 7, 1) = {aw_}", "")
        br.close()
    print(f"{len(passes)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
