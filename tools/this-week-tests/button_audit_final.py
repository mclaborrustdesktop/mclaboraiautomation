"""Round 46: the final per-button classification. Input: button_audit.json (every visible Access button per menu entry with the VBA summary: what it does, whether it writes) + the
evidence files written by the browser suites (tw_pass39 sweep, tw_pass40 assigned-search buttons).  Output: docs/production/this-week-button-audit.md (one row per form x button).
States: VERIFIED (a suite presses the website control and asserts the effect, with the mode(s) it was shown in), PARTIAL (control exists; behaviour not asserted / asserted but limited), BLOCKED (the
entry's data or action is withheld - with the CATEGORY), NOT IMPLEMENTED (no website control, or the website's own page replaces the Access form)."""
import collections
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(r"C:\Users\Comp-27-User\Documents\MC-Labor-AI-Automation")
raw = json.loads((HERE / "button_audit.json").read_text(encoding="utf-8"))
EV = collections.defaultdict(list)
for f in ("button_evidence.json", "button_evidence_p40.json", "button_evidence_p41.json", "button_evidence_p42.json", "button_evidence_p43.json", "button_evidence_p45.json"):
    p = ROOT / "tools/this-week-tests/evidence" / f
    if p.exists():
        for e in json.loads(p.read_text(encoding="utf-8")):
            EV[(e["form"], e["button"])].append(e)

BLOCKED_, NOTIMPL_ = "BLOCKED", "NOT IMPLEMENTED"
SEC, APPROVAL, FIELDS, WRITE, LIMIT = ("Intentional security restriction", "Pending owner approval", "Unavailable database fields", "Disabled write-back", "Implementation limitation")
# entry -> (category, why, what would unblock it)
BLOCK = {
    "Health Ins": (SEC, "health-insurance records are excluded from the mirror", "not requested"),
    "Employee Health Ins By Month Report": (SEC, "tblEmployee health-insurance columns + tblPullDownHealthInsuranceFlags (health data)", "not requested"),
    "Copy to Per Diem": (SEC, "needs the health-insurance id of the employee's payroll company + denormalized customer columns; the action itself writes (per diem)", "not requested; write-back would also be needed"),
    "ID Drivers License": (SEC, "government ID title / expiry columns of tblEmployee", "not requested"),
    "Interview Questions": (SEC, "tblEmployee.InterviewQuestions(+Notes): personal HR notes", "owner decision (columns exist, sensitivity high)"),
    "Resume or Work History": (SEC, "tblEmployee.ResumeOrWorkHistory(+Notes): personal HR notes", "owner decision"),
    "Datapay App": (SEC, "employee application with bank-account type, ID titles, referral sources (personal and financial data) and it writes", "not requested"),
    "Web App HSG": (SEC, "employee application: race, references, contact titles (personal data) and it writes", "not requested"),
    "Web App MLS": (SEC, "employee application: contact titles, referral sources (personal data) and it writes", "not requested"),
    "Phone Number Search": (SEC, "insurance claims adjusters, accident reports, employee references, project owners (injury / personal contact data)", "not requested"),
    "OSHA Link Sent Report": (SEC, "tblEmployee.OSHANumber(+SentTimestamp/UserName): the employee's OSHA card number", "owner decision (3 columns)"),
    "Employee Advance Report": (APPROVAL, "tblEmployeeAdvances, tblPayrollAdjustments.EmployeeAdvanceID, gross-payroll helper (payroll / financial data)", "owner approval of 2 tables + 1 column"),
    "401(k) Report": (APPROVAL, "tblEmployeeFour01KWeeklyPayments and the 401(k) columns of tblEmployeePayrollCoOnSite (benefit / payroll data)", "owner approval"),
    "Employee Bonus Expense Report": (APPROVAL, "referral bonus data: tblPullDownAccRefStatus, tblEmployee.AccRefStatusID / AccumulatedReferralNotes, tblPayrollAdjustments.EmployeeReferredID", "owner approval"),
    "Schooling Report": (APPROVAL, "tblEmployeeSchooling (employee deductions)", "owner approval of the table"),
    "Tools Report": (APPROVAL, "tblEmployeeTools (employee deductions)", "owner approval of the table"),
    "Employee Research": (APPROVAL, "tblEmployeeResearch + tblPullDownEmployeeResearchTypes (office research notes on employees)", "owner approval of 2 tables"),
    "Insurance Certificate Request Search": (APPROVAL, "tblCustomerInsuranceCertReqs (customer insurance certificate requests)", "owner approval of the table"),
    "Insurance Certificate Request Report": (APPROVAL, "tblCustomerInsuranceCertReqs", "owner approval of the table"),
    "Job Address and WCC Changes": (APPROVAL, "tblProjectSiteAddressNotes, tblProjectWCCNotes (business notes)", "owner approval of 2 tables"),
    "Invoices Contact Report": (APPROVAL, "tblQBOpenInvoices (open QuickBooks invoices) + tblCustomer.CreditTermLimitID + credit-term lookup", "owner approval (see the field-level request)"),
    "Manpower Contact Report": (APPROVAL, "tblQBOpenInvoices + credit-term limits", "owner approval (see the field-level request)"),
    "Verify Hours Contact Report": (APPROVAL, "tblQBOpenInvoices + credit-term limits", "owner approval (see the field-level request)"),
    "Seamus QB": (APPROVAL, "tblQBOpenInvoices, tblPullDownAging, credit terms, tblCustomer.ARInvoiceNotes / QBCustomerID", "owner approval (see the field-level request)"),
    "Seamus Lien Summary": (APPROVAL, "tblQBOpenInvoices, tblProjectOwners, project NOI / NOC document links", "owner approval (field-level request in this-week-approvals-and-permissions-r45.md)"),
    "Directions": (FIELDS, "tblPullDownEmails, tblCustomer.CustomerExcludeFromDirections, tblProject.ProjectExcludeFromDirections (the denormalized site columns are derivable)", "approval of 1 table + 2 flag columns (low sensitivity)"),
    "Assignments": (FIELDS, "tblPullDownEmStateVsSiteStateFilters + tblTracking.EmStateCityID / SiteState", "approval of 1 lookup table + 2 columns (low sensitivity)"),
    "Placeholders": (FIELDS, "same as Assignments", "same"),
    "Referral Agencies": (FIELDS, "same as Assignments", "same"),
}
PAGE_FORMS = {"frmEmployeeDataEntry"}
IMPLEMENTABLE = "Unbuilt but technically implementable"
# frmEmployeeDataEntry buttons that need no restricted column and no write: Previous / Next record, Help, Shortcuts, Copy Full Name, Copy For Mobile App, Search Duplicates, Work History
EDE_READONLY = {"cmdPrevious", "cmdNext", "cmdHelp", "cmdShortcuts", "cmdCopyFullName", "cmdCopyForMobileApp", "cmdSearchDuplicates", "cmdEmployeeWorkHistory"}
PERMISSION = {True: "tracking.edit + production write-back enabled (refused 423 while the site is search-only)", False: "tracking.view; payroll-company permissions where Access joins qryPayrollCoOnSitePermissions"}

U = {}
for x in raw:
    k = (x["form"], x["button"])
    U.setdefault(k, {"form": x["form"], "button": x["button"], "caption": x["caption"], "does": x["does"], "writes": x["writes"], "rows": []})["rows"].append(x)

out = []
for (form, btn), u in U.items():
    entries = sorted({r["entry"] for r in u["rows"]})
    ev = EV.get((form, btn), [])
    ok_modes = sorted({e["mode"] for e in ev if e["ok"]})
    bad_modes = sorted({e["mode"] for e in ev if not e["ok"]})
    states = [r["state"] for r in u["rows"]]
    live = [r for r in u["rows"] if r["state"] != "BLOCKED"]
    cat = ""
    gap = ""
    ovr = {("frmAssignedEmployeeSearch", b): (BLOCKED_, FIELDS, "shown by Access only in the Directions mode (ShowfraViewNameToggles 7, 12), which is blocked", "see Directions") for b in ("tglView07", "tglView08", "tglView09", "tglView10", "tglView11", "tglView12")}
    ovr[("frmAssignedEmployeeSearch", "cmdTextVerifyOnJob")] = (BLOCKED_, FIELDS, "Access shows it in the Attendance mode and texts the employees' text-message addresses; those carrier / text-address columns are not in the approved mirror and the action sends texts", "approval of the text-address columns (personal contact data) and write-back")
    if form == "frmEmployeeDataEntry" and btn in EDE_READONLY and EV.get((form, btn)):      # round 53: the read-only window's buttons (tw_pass45)
        evs = EV[(form, btn)]
        detail = "; ".join(sorted({e["detail"] for e in evs if e.get("detail")}))[:200]
        if any(e.get("limitation") for e in evs):
            ovr[(form, btn)] = ("PARTIAL", LIMIT, f"the button works as Access does up to its target; the target is the website's own employee search, not frmEmployeeSearch3 filtered to the duplicates ({detail})", "the Access duplicate filter of frmEmployeeSearch3 is not mirrored")
        elif any(e.get("blocked") for e in evs):
            ovr[(form, btn)] = (NOTIMPL_, IMPLEMENTABLE, f"the button is present and states that the Access target is not mirrored ({detail})", "build the frmAssignedEmployeeSearch 'Employee Work History' mode from tblTracking (approved data; the Access query has to be exported first)")
        elif all(e["ok"] for e in evs):
            ovr[(form, btn)] = ("VERIFIED", "", f"a browser test clicks the control and asserts the effect: {detail}", "")
    if (form, btn) in ovr:
        state, cat, actual, gap = ovr[(form, btn)]
        out.append({"form": form, "button": btn, "caption": u["caption"], "entries": entries, "expected": u["does"], "writes": u["writes"], "permission": PERMISSION[bool(u["writes"])],
                    "actual": actual, "state": state, "category": cat, "gap": gap, "access_parity": "from the exported VBA / queries; not run in Access"})
        continue
    if False:
        pass
    elif not live:                                                   # every entry that opens this form is blocked
        ent = entries[0]
        cat, why, unblock = BLOCK.get(ent, (APPROVAL, u["rows"][0]["why"], "owner approval"))
        state, actual, gap = "BLOCKED", f"the entry answers with its restriction message; no data: {why}", unblock
    elif form in PAGE_FORMS:
        wr = u["writes"]
        EDE = "the form edits the employee master record; its core fields are restricted or unapproved in the mirror (tblEmployee.SSNum, EmAddress, EmMailStreet / City / State / Zip / StateCityID, FiledJobApplicationID, PostEmployeeAsAvailable*, tblEmployeeB.EmployeeOnUnemployment*)"
        state, cat = ("BLOCKED", WRITE) if wr else ("BLOCKED", SEC)
        if btn in EDE_READONLY:       # navigation / help / copy-to-clipboard of approved fields only: a read-only window is technically implementable
            state, cat = NOTIMPL_, IMPLEMENTABLE
        actual = "the entry opens the website's own employee page; the Access form is not mirrored (and is not counted as implemented)"
        gap = ("writes data: production write-back is disabled; also " if wr else "") + EDE
    elif ok_modes and not bad_modes and any(e.get("blocked") for e in ev):
        be = next(e for e in ev if e.get("blocked"))
        state, cat, actual, gap = "BLOCKED", be.get("category", APPROVAL), f"the website states it: {be['detail']}", "owner approval / write-back"
    elif ok_modes and not bad_modes and any(e.get("limitation") for e in ev):
        state, cat = "PARTIAL", (WRITE if btn == "cmdEmailInvoices" else LIMIT)
        actual = f"asserted in: {', '.join(ok_modes)}; the website states the limitation"
        gap = next(e["detail"] for e in ev if e.get("limitation"))
    elif ok_modes and not bad_modes:
        capped = form == "frmFullTimeEmployeesByMonthSearch" or btn in ("cmdSaveInvoicesToSinglePDF",)
        if capped:
            state, cat = "PARTIAL", ("Pending owner approval" if form == "frmFullTimeEmployeesByMonthSearch" else LIMIT)
            actual = f"asserted in: {', '.join(ok_modes)}"
            gap = ("works on isolated data; closed on real data until tblEmployeeB.EmployeeExcludeFromReports is approved" if form == "frmFullTimeEmployeesByMonthSearch"
                   else "the PDF download works where the server has the Chromium renderer (this test environment); the production image needs it - otherwise the website says so")
        else:
            state, actual = "VERIFIED", f"asserted in: {', '.join(ok_modes)}"
    elif bad_modes:
        state, actual, gap = "PARTIAL", f"asserted but FAILING in: {', '.join(bad_modes)}", "defect"
    elif any(r["website"] != "-" for r in live):
        state, actual = "PARTIAL", "control exists; no suite asserts its effect"
        gap = "needs an assertion (see the per-button list)"
    else:
        state, cat, actual, gap = "NOT IMPLEMENTED", "Implementation limitation", "no website control", "approved data exists"
    out.append({"form": form, "button": btn, "caption": u["caption"], "entries": entries, "expected": u["does"], "writes": u["writes"], "permission": PERMISSION[bool(u["writes"])],
                "actual": actual, "state": state, "category": cat, "gap": gap, "access_parity": "from the exported VBA / queries; not run in Access" if state != "BLOCKED" else "n/a"})
(HERE / "button_audit_final.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
cnt = collections.Counter(x["state"] for x in out)
cat = collections.Counter((x["state"], x["category"]) for x in out if x["state"] != "VERIFIED")
print(len(out), dict(cnt))
for k, v in sorted(cat.items()):
    print("  ", k, v)

L = ["# This Week - button-by-button audit of the destination forms (round 46, 2026-12-15)", "",
     "Every visible command / toggle button of the forms reachable from the 71 visible menu entries, plus the This Week main-screen modes of the Assigned Employee form (T Sheets HL Tracking, Job App Problems). One row per form x button (a form shared by several entries is listed once).", "",
     "**State rules.** VERIFIED = the website control exists AND a browser suite presses it and asserts the effect against the Access VBA / query behaviour (never just 'a window opened'); the modes it was asserted in are listed. PARTIAL = the control exists but its effect is not asserted, or it is limited (stated). BLOCKED = the entry's data or action is withheld, with its CATEGORY. NOT IMPLEMENTED = no website control, or the website's own page replaces the Access form.",
     "**Access parity.** 'from the exported VBA / queries' means the expected behaviour was read from the Access export; the buttons were NOT run in Access. The direct Access comparisons (saved queries executed in real Access, geometry of the real forms) are in this-week-access-inventory.md.", "",
     f"**Totals ({len(out)} form x button): VERIFIED {cnt['VERIFIED']}, PARTIAL {cnt['PARTIAL']}, BLOCKED {cnt['BLOCKED']}, NOT IMPLEMENTED {cnt['NOT IMPLEMENTED']}.**", "",
     "| State | Category | Buttons |", "|---|---|---|"]
for (st, c), n in sorted(cat.items()):
    L.append(f"| {st} | {c or '-'} | {n} |")
L.append(f"| VERIFIED | - | {cnt['VERIFIED']} |")
L += ["", "## Blocked entries: the exact reason and what would unblock them", "", "| Entry | Category | Why | What would unblock it |", "|---|---|---|---|"]
for e, (c, why, unb) in sorted(BLOCK.items(), key=lambda kv: (kv[1][0], kv[0])):
    L.append(f"| {e} | {c} | {why} | {unb} |")
L.append("")
for form in sorted({x["form"] for x in out}):
    items = sorted([x for x in out if x["form"] == form], key=lambda x: x["button"])
    c = collections.Counter(x["state"] for x in items)
    L += [f"## {form} - " + ", ".join(f"{n} {s}" for s, n in c.items()), "entries: " + ", ".join(sorted({e for x in items for e in x["entries"]})), "",
          "| Button | Caption | Expected (Access) | Writes | Permission | Actual (website) | State | Category / gap |", "|---|---|---|---|---|---|---|---|"]
    for x in items:
        L.append(f"| {x['button']} | {x['caption']} | {x['expected']} | {'yes' if x['writes'] else ''} | {x['permission'] if x['state'] != 'VERIFIED' else ''} | {x['actual'][:120]} | {x['state']} | {(x['category'] + ': ' if x['category'] else '') + x['gap'][:140]} |")
    L.append("")
(ROOT / "docs/production/this-week-button-audit.md").write_text("\n".join(L), encoding="utf-8")
print("doc written")
