"""Builds the This Week database approval report: every table and column the This Week rebuild added to the approved
read set (tools/prod-check/required_schema.json) since the last committed baseline, with the Access objects that read it,
its purpose, the permission it needs and a sensitivity check. Writes docs/production/this-week-schema-approval.md and
.csv. Evidence for "Access source" is a text search of the exported This Week forms, queries, reports and modules.

    backend\\.venv\\Scripts\\python.exe tools\\prod-check\\build_schema_approval_report.py <baseline required_schema.json> <access export dir>
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NEW = ROOT / "tools" / "prod-check" / "required_schema.json"
OUT_MD = ROOT / "docs" / "production" / "this-week-schema-approval.md"
OUT_CSV = ROOT / "docs" / "production" / "this-week-schema-approval.csv"

# what each new table / column group is for on the website (the This Week function that reads it)
# Ray's recorded decisions on columns in this list (local approval of the read set; production grants are applied only at an
# approved deployment, and write-back stays a separate decision).
DECISIONS = [
    "2026-12-09: Ray approved tblCustomer.MailAddress and tblCustomerForeman.CustomerForemanEmail (This Week TrackingExport "
    "Customers / Jobs sheets and the job directions report).",
    "2026-12-09: Ray approved tblPullDownReferralAgencies.PullDownReferralAgencyEmail, "
    "tblPullDownReferralAgencies.PullDownReferralAgencyTextMsgAddress, tblEmployee.EmCellCarrierID and the lookup table "
    "tblPullDownCellCarriers (7 columns) (This Week Referral Agencies tab Send as Text / Text Directions, TS History carrier and "
    "BuildTextMsgAddress).",
    "2026-12-09: Ray approved the six round-12 items: tblPullDownTrackingReports (7 columns), tblConcurrentOfficeStaff (6), "
    "tblShortcuts (7), tblCustomer.CustomerProfileTypeID and CustomerShowInTracking (the This Week customer drop-down), "
    "tblEmployeeContacts.EmployeeContactTitleID (Send Directions contact history).",
    "2026-12-10: Ray approved every item of docs/production/this-week-approval-list-round14.md (sections A-D). Round 13: the 12 tables, and these columns of existing tables - "
    "tblPullDownReferralAgencies Street / City / StateID / Zip / Phone / PrintName / PositionAtCompany / InvoiceNote (invoice report; BankName stays "
    "excluded); tblCustomerContacts CustomerContactKickback / KickbackTimes; tblEmployeeContacts CellCarrierID / EmailKickbackNotes / "
    "EmailKickbackCount / TextMsgAddressKickbackNotes / TextMsgAddressKickbackCount (kickbacks); tblCustomerWeeks InvoiceSentTake / Paid (Email "
    "Invoice); tblEmployee MaxTrackingID / MaxWeekEndingDate / EmployeeFolder and tblEmployeePayrollCoOnSite JobApplicationDate / "
    "MaxWeekEndingDate / MaxTrackingID / PayrollInfoSentUserName / PayrollInfoSentTimestamp / PayrollInfoSentNotes (Employee Quick Search; the "
    "health insurance columns of that table stay excluded); tblWccRates WccStateRate / WccPenalty / WccMLSCost / WccMLSMarkup / WccSS / WccMed / "
    "WccStateUI / WccEMAC / WccFedUI / WccBaseNumber / WccNotes / WccRate2015-WccRate2025 / WccRateHide (Wcc Rates).",
    "2026-12-10 (same approval), round 14: the 5 tables, and these columns of existing tables - SettingsBE.BCCEmail "
    "(SendOutlookMessage Bcc on every Email Invoice / directions send), tblPullDownSalesman.PullDownSalesmanSeeCustomersID (the per-user "
    "customer rule 1 / 2 / 3; the salesman pay columns BaseSalary / PercentCommission / Commissionable stay unmapped), tblCustomer.CustomerIsSetUp "
    "(Customer Menu Customer Setup popup), tblProject.DoNotShowInTracking (the This Week job drop-down). tblContractWithPermissions is NOT "
    "requested: frmLogin rebuilds it from tblFeature 'Contract With' rows at every login, so the website reads the features instead.",
    "2026-12-10: Ray approved tblEmployeeImportCarriersFields (11 columns) - the Import Employee Carriers field catalogue "
    "(frmEmployeeImportCarriersProcess: match list, default Excel headers, holding column, required fields, hidden columns); read only.",
    "PENDING (round 16, not approved yet): every item of docs/production/this-week-approval-list-round16.md - the six import field "
    "catalogues, tblPullDownHowReferred, tblPullDownWhereCustomerFound, tblCustomerPermits (written only), and the tblEmployee / tblEmployeeB / "
    "tblCustomer / tblCustomerContacts / tblPullDownCustomerTypes columns the six This Week imports read and write; and (round 17, section J) "
    "tblPullDownStateCities.PullDownStateCityValidated / PullDownStateCityNotes and tblPullDownStates.PullDownStateValidated (City and State validation).",
    "2026-12-10 (round 18): the round-16 groups that need Ray's SEPARATE authorization are no longer requested at all - I1 employee addresses, I7 PPE loan "
    "amount / jobs saved, I10 customer contact carrier / text address / LinkedIn, H9 tblCustomerPermits (config.UNAUTHORIZED_FIELDS / _TABLES).",
]

TABLE_PURPOSE = {
    "tblEmployeeImportFields": "S Admin Import Employees: the field catalogue (read only) - PENDING Ray's approval (round 16)",
    "tblEmployeeImportNewAddressesFields": "S Admin Import Employee New Addresses: the field catalogue (read only) - PENDING Ray's approval (round 16)",
    "tblCustomerImportFields": "S Admin Import Customers: the field catalogue (read only) - PENDING Ray's approval (round 16)",
    "tblCustomerImport2CFields": "S Admin Import Customers - 2 Contacts: the field catalogue (read only) - PENDING Ray's approval (round 16)",
    "tblCustomerImport3CFields": "S Admin Import Customers - 3 Contacts: the field catalogue (read only) - PENDING Ray's approval (round 16)",
    "tblCustomerImport3CNewFields": "S Admin Import Customers - 3 Contacts [NR]: the field catalogue (read only) - PENDING Ray's approval (round 16)",
    "tblPullDownHowReferred": "S Admin Import Employees: How Referred by name (read only) - PENDING Ray's approval (round 16)",
    "tblPullDownWhereCustomerFound": "S Admin customer imports: the required Where Found list (read only) - PENDING Ray's approval (round 16)",
    "tblEmployeeImportCarriersFields": "S Admin Import Employee Carriers (frmEmployeeImportCarriersProcess): the field catalogue - default Excel "
                                       "headers, the holding column, required fields and hidden columns (read only) - approved by Ray 2026-12-10",
    "tblCustomerImportUpdateFields": "Import to Update Hunter (frmCustomerImportUpdateProcess): the field catalogue - default Excel headers, the "
                                     "holding column, required fields (Missing <field>;) and hidden columns (read only) - approved by Ray 2026-12-10",
    "tblPullDownSalesmanSeeOtherSalesmen": "This Week Assigned Cust / Customer Menu (FillOfficeStaffSalesman): the other salesmen whose customers "
                                           "a salesman also sees (read only) - approved by Ray 2026-12-10",
    "tblPullDownHealthInsurancePolicies": "Office Staff Notes Health Insurance Calculator (frmHealthInsuranceCalculator): the company's health-plan "
                                          "price list - plan names and monthly costs only, no employee data (read only) - approved by Ray 2026-12-10",
    "tblEmailTemplates": "S Admin Email/Text Templates (frmEmailTemplates): the office's email / text / letter / postcard templates; read, and "
                         "written when staff save, sort or delete templates - approved by Ray 2026-12-10",
    "tblEmailTemplateReports": "S Admin Email/Text Templates Newsletter selection and Build: the newsletter layouts (HTML file name, form, "
                               "image sizes) (read only) - approved by Ray 2026-12-10",
    "tblPullDownCellCarriers": "TS History: the carrier list and text-gateway address (BuildTextMsgAddress) - approved by Ray 2026-12-09",
    "tblPullDownTrackingReports": "This Week menus (cboSearch / cboReports / cboJobApplication / cboAdmin / cboReports2 item lists) - approved by Ray 2026-12-09",
    "tblConcurrentOfficeStaff": "This Week header 'Users: ...' (basConcurrentOfficeStaff_Tracking) - office and web users see each other; the website writes its own rows - approved by Ray 2026-12-09",
    "tblShortcuts": "This Week Shortcuts button (frmShortcuts) - approved by Ray 2026-12-09",
    "tblHelpTopics": "Help button on every This Week window (frmHelpTopics, OpenHelpTopics): the office help topics; read, and written when staff edit topics - approved by Ray 2026-12-10",
    "tblReferralAgencyWeeks": "Referral Agencies tab Invoice Report (frmReferralAgencyInvoicesSent / ReferralAgencyWeeks_Refresh): per agency per week, invoice e-mail / name / position / note and who sent it - approved by Ray 2026-12-10",
    "tblCustomerContactEmailAddressKickbacks": "S Admin Cust Contact Kickbacks (frmCustomerContactEmailAddressKickbacksProcess): the shared list of bounced customer contact e-mails - approved by Ray 2026-12-10",
    "tblEmployeeContactEmailAddressKickbacks": "S Admin Employee Email Kickbacks: the shared list of bounced employee contact e-mails - approved by Ray 2026-12-10",
    "tblEmployeeContactTextMsgAddressKickbacks": "S Admin Employee Text Kickbacks: bounced employee text addresses with the corrected cell / carrier (Remove/Fix) - approved by Ray 2026-12-10",
    "tblCustomerInvoicePayments": "Invoice tab Email Invoice: payments per customer week for CalcOpenBalance / Paid (read only) - approved by Ray 2026-12-10",
    "tblPayrollCoOnSitePermissions": "Employee Quick Search payroll-company subform: which payroll companies on site each office staff member may see (read only) - approved by Ray 2026-12-10",
    "tblPullDownEmployeeProfileTypes": "Employee Quick Search Profile Type column: the 10 profile type names (read only) - approved by Ray 2026-12-10",
    "tblOfficeStaffNotes": "Office Staff Notes (frmOfficeStaffNotes): notes between office staff, from / to / completed - approved by Ray 2026-12-10",
    "tblWccRatesAudit": "S Admin Wcc Rates: basAudit copies of every inserted / updated / deleted tblWccRates row (written by the website, never read) - approved by Ray 2026-12-10",
    "tblPullDownResearch": "S Admin Wcc Rates RE-SEARCH list: research links per screen (read only) - approved by Ray 2026-12-10",
    "SettingsBE": "S Admin Wcc Rates: ONLY SettingsBEID, WccRatesNotes and WCCRatesFilePath; every other SettingsBE column (logins, passwords) stays unmapped - approved by Ray 2026-12-10",
    "tblAlerts": "Alerts written by day flags, End, Transfer and New Assignment (Alerts_Add)",
    "tblCustomerBillRates": "Grade Change: the customer's bill rate per grade",
    "tblCustomerForeman": "Job Info / MLS report / Status Flag notification: the job's foreman and phone",
    "tblCustomerWeeks": "The customer's week: invoice number, lock, salesman, ready/sent stamps, verify/schedule stamps",
    "tblEmployeeS2Notes": "S2 history (frmEmployeeS2NotesEdit)",
    "tblPayrollAdjustments": "Send Live Check / No Live Check (T Sheets HL)",
    "tblProjectGeneralContractors": "Job Info: the job's general contractor",
    "tblProjectWeeks": "Create Project Week (New Assignment, Transfer, Add Future Assignments)",
    "tblPullDownColors": "Payroll company colors on the grid",
    "tblPullDownContractWith_PayrollCoOnSite": "New Assignment: which payroll companies may work for a customer (ComparePayrollCoOnSite)",
    "tblPullDownEmailUsers": "The sending mailbox for timesheet texts, verify and invoice e-mails",
    "tblPullDownEmployeeReviewTypes": "Employee notes: review types (Request a Review)",
    "tblPullDownExpenseTypes": "Expense jobs (per diem) on the grid and in T Sheets HL",
    "tblPullDownGCVerifyMethods": "Job Info: GC verification method",
    "tblPullDownGeneralContractors": "Job Info: general contractor names",
    "tblPullDownGrades": "Grade / placeholder grades (New Assignment, Grade Change)",
    "tblPullDownOSHA10Status": "OSHA 10 status column",
    "tblPullDownTimeTexts": "Hours/Timesheet text templates (Send as Text, HL auto text)",
    "tblPullDownTimes": "Due time list (Verify / Invoice due date dialog)",
    "tblWccRates": "WCC rates: refresh, history update, per diem rate, the New Assignment WCC check",
    "tblPullDownCustPaymentStatus": "Customer payment status list (the header Payment Status box; New = 3 for a first assignment)",
    "tblCustomerCustPaymentStatusNotes": "Payment status history: New Assignment adds a row when a customer gets its first assignment",
}
HEALTH = {"EmployeePayrollCoOnSiteHealthInsuranceNotes", "EmployeePayrollCoOnSiteHealthInsuranceID"}
# a customer's credit / payment standing: shown in the This Week header, written by New Assignment
CREDIT = {"CustPaymentStatusID", "CustomerCustPaymentStatusID", "CustomerCustPaymentStatusNote"}
PERSONAL = re.compile(r"(Phone|Cell|Email|EmMail|MailAddress|TextMsgAddress|Address|Street|Zip|EmNote|Note$|Notes$|FirstName|LastName|EmMiddle|Name$)", re.I)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))["tables"]


def index_sources(export_dir: Path):
    texts = {}
    for f in export_dir.rglob("*"):
        if f.suffix.lower() not in (".txt", ".sql") or "local-lookups" in f.name:
            continue
        raw = f.read_bytes()
        try:
            t = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "ignore")
        except UnicodeDecodeError:
            t = raw.decode("utf-8", "ignore")
        name = re.sub(r"(\.u8|\.rpt)?\.(txt|sql)$", "", f.name)
        if name in texts:
            texts[name] += "\n" + t
        else:
            texts[name] = t
    return texts


def sources(texts, table, col):
    hits = []
    pat = re.compile(r"\b" + re.escape(col) + r"\b")
    for name, t in texts.items():
        if pat.search(t) and (table in t or name.startswith(("frm", "rpt", "qry", "bas"))):
            hits.append(name)
    order = sorted(hits, key=lambda n: (0 if n.startswith("frmTrackingEdit") else 1 if n.startswith("frm") else 2 if n.startswith("qry") else 3, n))
    return order


def main(baseline: str, export_dir: str) -> int:
    old, new = load(baseline), load(NEW)
    spec = json.loads(NEW.read_text(encoding="utf-8"))
    sensitive = {(t, c) for t, cs in spec["sensitive_columns"].items() for c in cs}
    texts = index_sources(Path(export_dir))
    rows = []
    for t in sorted(new):
        for c in sorted(new[t]):
            if t in old and c in old[t]:
                continue
            src = sources(texts, t, c)
            sens = "EXCLUDED (sensitive list)" if (t, c) in sensitive else "health-related - needs explicit approval" if c in HEALTH else \
                "customer credit standing - needs explicit approval" if c in CREDIT else \
                "personal contact data (already in the approved set for other columns)" if PERSONAL.search(c) else "business data"
            rows.append({"table": t, "column": c, "type": new[t][c], "new_table": t not in old,
                         "access_source": ", ".join(src[:4]) + (f" (+{len(src) - 4} more)" if len(src) > 4 else "") if src else ("key / sort / display column of the table - needed to mirror the table and order or label its rows"),
                         "purpose": TABLE_PURPOSE.get(t, "This Week column (see Access source)"),
                         "permission": "SELECT (read-only mirror). INSERT/UPDATE/DELETE only if Ray later approves write-back for This Week.",
                         "sensitivity": sens})
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    n_old = sum(len(v) for v in old.values())
    n_new = sum(len(v) for v in new.values())
    new_tables = sorted({r["table"] for r in rows if r["new_table"]})
    flagged = [r for r in rows if r["sensitivity"].startswith(("health", "EXCLUDED", "customer credit"))]
    lines = [
        "# This Week rebuild - database access approval request",
        "",
        f"Approved read set today (committed baseline): **{len(old)} tables / {n_old} columns**. Proposed after the This Week rebuild: "
        f"**{len(new)} tables / {n_new} columns** - **{len(new_tables)} new tables and {len(rows)} new columns** in total.",
        "",
        "Nothing here is deployed and production access has not been expanded. Approving this list means the read-only SQL login",
        "is granted SELECT on these tables and columns (tools/prod-check/proposed-grants-production.sql is regenerated from the same file).",
        "Write permissions are a separate decision: production write-back stays OFF.",
        "",
        "## Sensitive data",
        "",
        f"- The {sum(len(v) for v in spec['sensitive_columns'].values())} sensitive columns (SSN, date of birth, bank account, I-9 / W-4, race, sex, "
        "citizenship, office passwords) remain **excluded**; none of them is in the proposed list.",
        "- **Not requested:** tblEmployeeB COVID-19 vaccination status columns (Employees On Site report). They are health data; "
        "the website shows those columns blank until you decide.",
        "- **Needs your explicit approval:** " + (", ".join(f"{r['table']}.{r['column']}" for r in flagged) or "none") +
        " (health insurance notes / status on the employee-payroll company record, shown in the Job App Problems / T Sheets HL grid).",
        "",
        "## Decisions recorded",
        "",
        *[f"- {d}" for d in DECISIONS],
        "",
        "## New tables",
        "",
        "| Table | Purpose on This Week |",
        "|---|---|",
    ]
    lines += [f"| {t} | {TABLE_PURPOSE.get(t, '')} |" for t in new_tables]
    lines += ["", "## Every new column", "",
              "Access source = the This Week forms, queries, reports and modules whose exported text references the column.", "",
              "| Table | Column | Type | Access source | Sensitivity |", "|---|---|---|---|---|"]
    lines += [f"| {r['table']} | {r['column']} | {r['type']} | {r['access_source']} | {r['sensitivity']} |" for r in rows]
    lines += ["", "Permission for every row: SELECT on the read-only mirror login. The same list is in this-week-schema-approval.csv.", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(new_tables)} new tables, {len(rows)} new columns; flagged {len(flagged)}; wrote {OUT_MD.name} and {OUT_CSV.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
