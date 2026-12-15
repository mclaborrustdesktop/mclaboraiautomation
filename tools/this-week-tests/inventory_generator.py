"""Round 43: hierarchical inventory of the Access This Week functionality: Main screen -> launcher / button -> destination form -> controls -> state.
States: VERIFIED (built + browser and SQL tests; 'compared in Access' marked separately), PARTIAL, BLOCKED (unavailable / restricted data), NOT BUILT (data available), HIDDEN (not visible in Access), PLACEHOLDER."""
import collections
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(r"C:\Users\Comp-27-User\Documents\MC-Labor-AI-Automation")
menus = json.load(open(ROOT / "backend/app/_data/tracking_menus.json", encoding="utf-8"))["rows"]
matrix = json.load(open(HERE / "tw-parity-matrix.json", encoding="utf-8"))
classB = json.load(open(HERE / "r42_classB.json", encoding="utf-8"))
depsB = json.load(open(HERE / "r42_classB_deps.json", encoding="utf-8"))
COMBO = {6: "cboSearch", 2: "cboAdmin", 5: "cboReports", 3: "cboJobApplication", 8: "cboReports2"}
SR = ("PPP Loans", "D&B", "Hold", "Research", "Deleted", "Health Care Employees", "[Sub Div 1] Recruit Employee Search", "[Sub Div 3] Hold Employee Search",
      "[Sub Div 2] Research Employee Search", "Spare 1", "Spare 2", "Spare 3", "Health Care Customers", "Permits Search")

# ---- what the website does for each visible entry (by entry name)
WORKING_FORM = {"Employee Licenses", "Email Addresses", "Smart Phone", "Attendance", "Deleted Employees", "Active Customers", "WCC On Site",
                # round 44 (built from the Access fill procedures / saved queries; SQL cross-checks + tw_pass38_browser.py; NOT compared in Access)
                "Multiple Jobs per Employee", "Current Jobs", "Invoices by Week Report", "Margin by Week Report", "Check Weekly Rates", "Employee Hours By Week Report", "Employee Hours By Month Report", "Yearly Revenue", "Employee Review Search"}
WORKING_PAGE = {"All Contacts Search", "Customer Search", "[Main] Employee Search 3", "[Main] Employee Search 3 NEW", "Employees in Tracking", "Compare Tracking Weeks", "Job Orders Report", "Job Orders", "Available Manpower", "Accounts Receivable Report", "New Employee MLS", "New SUB"}
PARTIAL = {"Full-Time Employees by Month": "built and tested on isolated data; closed on real data (removes employees marked Exclude From Reports: tblEmployeeB.EmployeeExcludeFromReports not approved)",
           "Face Meeting": "FaceMeetingNotes not approved (column empty)", "OSHA": "EmOSHANotes not approved (column empty)",
           "Sick Hours Report - All": "used / balance / prior-year / zero-out / dollar columns need tblEmployeeSickHours (isolated data complete; empty on real data)",
           "Vacation Hours Report": "built and tested on isolated data; closed on real data (VacationHours* columns and tblEmployeeVacationHours not approved)",
           "Tracking Search": "By Week built; invoice View / Print work read-only, PDF needs the Chromium image, e-mail refused (write-back OFF)",
           "Invoice Search": "customer / week lists, contacts, notes built; PDF needs the Chromium image, e-mail refused (write-back OFF)"}
BLOCKED_A = {"Seamus Lien Summary": "tblQBOpenInvoices, tblProjectOwners; tblProject NOI / NOC document links; owner / general contractor address columns",
             "Health Ins": "health-insurance records excluded", "ID Drivers License": "tblEmployee ID1-3 TitleID / ExpDate not approved", "Interview Questions": "tblEmployee.InterviewQuestions(+Notes) not approved",
             "Resume or Work History": "tblEmployee.ResumeOrWorkHistory(+Notes) not approved", "Newsletter Search": "tblNewsletterContacts", "NOC": "tblProjectOwners, tblPullDownRegMailResponses, tblPullDownStatusOfNOC",
             "NOI": "tblProjectNOIFlagNotes, tblProjectOwners, tblPullDownCreditTermLimits, tblQBOpenInvoices", "Payroll Exclusions": "tblPayrollExclusions",
             "Accident Report Search": "tblProjectAccidentReports (+4 tables)", "Report Menu": "tblEmployeeAdjustments (payroll reports)", "UI Report": "tblPullDownUnemploymentRequest* tables",
             "Weekly Customer Margin Report": "tblCustomer.ExcludeFromMarginReport; tblTracking.SiteStateCityID / SiteName"}
ENTRY_FORM = {e["item"]: e["form"] for e in classB["entries"]}
rows = []
for r in menus:
    it, c = r["PullDownTrackingReport"], COMBO.get(r["PullDownTrackingReportMenuID"])
    if c is None or not it.strip("- ") or it.startswith("<"):
        continue
    fn = r["PullDownTrackingReportFunction"] or ""
    mm = re.search(r'OpenAForm\(\s*"([^"]+)"', fn)
    form = mm.group(1) if mm else ENTRY_FORM.get(it, "")
    hidden = (not r["PullDownTrackingReportActive"]) or (c == "cboSearch" and it in SR)
    if hidden:
        state, why = "HIDDEN", "not visible in the Access launcher"
    elif it in WORKING_FORM:
        state, why = "VERIFIED", ""
    elif it in WORKING_PAGE:
        state, why = "VERIFIED (website page)", "opens the website's own page, not the Access form layout"
    elif it in PARTIAL:
        state, why = "PARTIAL", PARTIAL[it]
    elif it in BLOCKED_A:
        state, why = "BLOCKED", BLOCKED_A[it]
    elif form in depsB:
        d = depsB[form]
        DERIVABLE = {"tblTracking.CustomerBusName", "tblTracking.EmFirstName", "tblTracking.EmLastName", "tblTracking.EmMiddle"}   # denormalized copies: the same values come from the customer / employee join
        cols = [c for c in d["unapproved_columns"] if c not in DERIVABLE]
        if d["unapproved_tables"] or cols:
            state, why = "BLOCKED", "; ".join(d["unapproved_tables"][:4] + cols[:3])
        else:
            state, why = "NOT BUILT (approved data available)", "all tables and columns used are approved"
    else:
        state, why = "PLACEHOLDER", "message only; not analysed"
    rows.append({"combo": c, "item": it, "form": form, "state": state, "why": why, "sort": r["PullDownTrackingReportSort"]})
rows.sort(key=lambda x: (x["combo"], x["sort"] or 0))

# ---- buttons of the destination forms (from the Access SaveAsText exports; visible = Visible not 0)
def read(p):
    b = Path(p).read_bytes()
    return b.decode("utf-16", "replace") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else b.decode("utf-8-sig", "replace")


def buttons(form):
    for d in ("r42", "r33", "r35", "tw-export"):
        p = HERE / d / f"{form}.txt"
        if p.exists():
            t = read(p).replace(chr(13) + chr(10), chr(10))
            vis = hid = 0
            for m in re.finditer(r"Begin (CommandButton|ToggleButton)(.*?)\n\s*End\n", t, re.S):
                if re.search(r"\bVisible =0", m.group(2)):
                    hid += 1
                else:
                    vis += 1
            return vis, hid
    return None


forms = sorted({r["form"] for r in rows if r["form"] and r["state"] != "HIDDEN"})
btn = {f: buttons(f) for f in forms}
counts = collections.Counter(r["state"] for r in rows)
visible = [r for r in rows if r["state"] != "HIDDEN"]
main = collections.Counter(x["status"] for x in matrix)
main_btn = [x for x in matrix if x["type"] in ("CommandButton", "ToggleButton")]
main_btn_c = collections.Counter(x["status"] for x in main_btn)
ok_states = ("VERIFIED", "VERIFIED (website page)")
vis_n = len(visible)
func_ok = sum(1 for r in visible if r["state"] in ok_states)
func_partial = sum(1 for r in visible if r["state"] == "PARTIAL")
design_exact = sum(1 for r in visible if r["state"] in ("VERIFIED", "PARTIAL") and r["item"] not in WORKING_PAGE)
tot_btn = sum((v[0] if v else 0) for v in btn.values())
built_forms = {r["form"] for r in visible if r["state"] in ("VERIFIED", "PARTIAL") and r["form"]}
built_btn = sum((btn[f][0] if btn.get(f) else 0) for f in built_forms)

L = []
A = L.append
A("# This Week - complete Access functionality inventory and parity (round 44, 2026-12-14)")
A("")
A("Hierarchy: **Main screen (frmTrackingEdit) -> launcher menus / buttons -> destination form -> its controls -> actions / reports**. Local, not pushed, not deployed.")
A("Sources: the Access front end `2026 12-05 MLS 5-46-4` as exported from the private copy on COMPUTER 27 (forms, queries, VBA, menu table), the website code and its tests.")
A("")
A("## 1. Status vocabulary (two separate parities)")
A("- **Functional parity**: VERIFIED = built, behavior ported from the Access VBA / queries, covered by a browser suite and a SQL cross-check on isolated data; PARTIAL = built but part of the data / action is unavailable or refused; BLOCKED = needs unapproved or restricted data (exactly named); NOT BUILT = approved data exists, not yet implemented; HIDDEN = not visible in Access, correctly absent.")
A("- **Visual parity**: DESIGN-EXACT = the window is drawn from the form's own SaveAsText geometry (position, size, labels, fonts, colours, hidden controls) and the office's saved views; it has NOT been pixel-compared with a screenshot of Access (the Access window cannot be captured here), so no entry is marked 'pixel-identical'.")
A("- **Compared in Access**: the office's own query logic was executed in a local Access file on the same isolated data and compared row by row. Done so far for: Sick Hours (345/345 rows, 0 differences), Tracking Search By Week (17/17) and, in round 45 (the saved queries run in real Access, VBA replayed by the script; see tools/access-compare): Yearly Revenue (27/27), Employee Review Search (34/34, all 19 queries), Full-Time Employees by Month (12/12; hours table built by independent SQL), Check Weekly Rates (70/70), Employee Hours By Week (338 employee-company rows; day / week-number data chain), Invoices by Week (27/27) and Margin by Week (17/17) - 0 differences each - plus Access's week / month / quarter numbering over 2015-2030 (5,844 dates, 0 differences). The VBA itself is not executed in Access (macros are disabled in the private copy). Window geometry: the REAL Access forms were opened in Form view and every control's position and size compared (10 forms, 100 % of the controls Access shows within 1 px). Nothing else is claimed as 'compared in Access'.")
A("")
A("## 2. Totals and denominators")
A(f"| Level | Count |\n|---|---|")
A(f"| Controls of the main This Week form (frmTrackingEdit) | {len(matrix)} (of which {main['HO']} hidden in Access, {len(matrix) - main['HO']} visible) |")
A(f"| ... buttons / toggle buttons among them | {len(main_btn)} |")
A(f"| Launcher menu entries (5 combo boxes) | {len(rows)} ({len(rows) - len(visible)} hidden in Access, {vis_n} visible) |")
A(f"| Distinct destination forms / reports of the visible entries | {len(forms)} |")
A(f"| Visible buttons on those destination forms (from the Access exports; {sum(1 for f in forms if btn[f] is None)} destinations have no export on file: website pages) | {tot_btn} |")
A("")
A("**Functional parity**")
A("| Measure | Numerator | Denominator | % |")
A("|---|---|---|---|")
vis_main = len(matrix) - main['HO']
A(f"| Main-screen controls VERIFIED (visible controls) | {main['IV']} | {vis_main} | {100 * main['IV'] / vis_main:.1f} % |")
A(f"| Main-screen controls VERIFIED + PARTIAL counted half | {main['IV'] + main['PA'] / 2:g} | {vis_main} | {100 * (main['IV'] + main['PA'] / 2) / vis_main:.1f} % |")
A(f"| Visible menu entries VERIFIED (incl. website pages) | {func_ok} | {vis_n} | {100 * func_ok / vis_n:.1f} % |")
A(f"| Visible menu entries VERIFIED or PARTIAL | {func_ok + func_partial} | {vis_n} | {100 * (func_ok + func_partial) / vis_n:.1f} % |")
A(f"| Visible menu entries BLOCKED by unavailable / restricted data | {counts['BLOCKED']} | {vis_n} | {100 * counts['BLOCKED'] / vis_n:.1f} % |")
A(f"| Visible menu entries NOT BUILT although approved data exists | {counts['NOT BUILT (approved data available)']} | {vis_n} | {100 * counts['NOT BUILT (approved data available)'] / vis_n:.1f} % |")
A(f"| Visible menu entries still PLACEHOLDER (message only) | {counts['PLACEHOLDER']} | {vis_n} | {100 * counts['PLACEHOLDER'] / vis_n:.1f} % |")
A(f"| Destination-form buttons on BUILT forms (VERIFIED / PARTIAL entries) | {built_btn} | {tot_btn} | {100 * built_btn / tot_btn:.1f} % |  (built = the form exists; each button's own test coverage is per suite, not per button)")
A("")
A("**Visual parity (design-exact, not pixel-compared)**")
A("| Measure | Numerator | Denominator | % |")
A("|---|---|---|---|")
A(f"| Main screen: controls positioned from the Access geometry | {len(matrix) - main['HO']} | {vis_main} | 100.0 % (the form is drawn from its export; fidelity of fonts / colours not pixel-compared) |")
A(f"| Visible menu entries whose window is DESIGN-EXACT | {design_exact} | {vis_n} | {100 * design_exact / vis_n:.1f} % |")
A("")
A("### What the numbers do NOT say")
A("The main-screen 'VERIFIED' count was established against the VBA behavior with browser suites and database audits on isolated data, not by running Access side by side; only the two items under 'Compared in Access' were executed in Access. Nothing here is 100 % Access parity.")
A("")
A("## 3. Hierarchy")
A("### 3.1 Main screen (frmTrackingEdit)")
A("| Status | Controls | of which buttons |\n|---|---|---|")
for k, lab in (("IV", "VERIFIED"), ("PA", "PARTIAL"), ("BX", "BLOCKED"), ("HO", "HIDDEN in Access")):
    A(f"| {lab} | {main[k]} | {main_btn_c[k]} |")
A("")
A("The 15 partial and 1 blocked controls are listed in `this-week-parity-report.md` (kept unchanged); the five launcher combo boxes are among the partial ones because the entries behind them are only partly built (section 3.2).")
A("")
A("### 3.2 Launcher menus -> entries -> destination forms")
by = collections.defaultdict(list)
for r in rows:
    by[r["combo"]].append(r)
for combo in ("cboSearch", "cboAdmin", "cboReports", "cboJobApplication", "cboReports2"):
    A(f"#### {combo} ({len(by[combo])} entries)")
    A("| Entry | Destination form / report | Visible buttons | State | What is missing / note |\n|---|---|---|---|---|")
    for r in by[combo]:
        b = btn.get(r["form"])
        A(f"| {r['item']} | {r['form'] or '-'} | {('%d' % b[0]) if b else '-'} | {r['state']} | {r['why']} |")
    A("")
A("### 3.3 Secondary forms of the built destinations (controls -> actions)")
A("Each built window is generated from its SaveAsText export; its buttons are wired in the component named below and exercised by the named browser suite. Buttons that Access hides (Visible = False) stay hidden.")
A("| Destination | Component | Suite | Actions available |\n|---|---|---|---|")
for a in (("frmAssignedEmployeeSearch (7 modes)", "AssignedSearch.tsx", "tw_pass34_browser.py", "filter combos, work date / Current Week vs, views, export, refresh, edit hours / notes where Access allows"),
          ("frmSickHoursSearch / frmVacationHoursSearch", "HoursSearch.tsx", "tw_pass35_browser.py", "year / payroll co / name filters, Days Worked and First Date on Job fills, views, export; Vacation closed on real data"),
          ("frmIAndTSearch (Tracking Search / Invoice Search)", "HoursSearch.tsx", "tw_pass35 / tw_pass36", "week and customer lists, contacts, view / print invoices (read-only), PDF (needs Chromium), e-mail refused"),
          ("frmActiveCustomersSearch / frmWCCOnSiteSearch (new)", "WeekSearch.tsx", "tw_pass37_browser.py", "ReportDateWE block (Previous / Now / Next / Refresh), five views, Clear Filters, Zero, Export View"),
          ("Date fields (This Week and the Access-geometry forms)", "AxDatePicker.tsx", "tw_pass36_browser.py", "mini calendar, keyboard entry, Friday snap")):
    A("| " + " | ".join(a) + " |")
A("")
A("## 4. Class A and Class B: where they stand")
A(f"- Class A (frmAssignedEmployeeSearch modes and the eight other in-scope forms): built {sum(1 for r in rows if r['item'] in ('Employee Licenses','Email Addresses','Smart Phone','Attendance','Deleted Employees','Face Meeting','OSHA','Sick Hours Report - All','Vacation Hours Report','Tracking Search','Invoice Search'))}, blocked by data {sum(1 for r in rows if r['item'] in BLOCKED_A)} (named above).")
b_rows = [r for r in rows if r["form"] in depsB]
A(f"- Class B (outside the original This Week scope list, reachable from its menus): {len(b_rows)} visible/hidden entries over {len({r['form'] for r in b_rows})} forms; built now: {sum(1 for r in b_rows if r['state'] == 'VERIFIED')}; blocked by data: {sum(1 for r in b_rows if r['state'] == 'BLOCKED')}; not built although data is approved: {sum(1 for r in b_rows if r['state'].startswith('NOT BUILT'))}.")
A("")
A("## 4b. The partial and blocked controls of the main screen (kept, not hidden)")
A("| Control | Page | Type | Status | Why |")
A("|---|---|---|---|---|")
for x in matrix:
    if x["status"] in ("PA", "BX"):
        A(f"| {x['name']} | {x.get('page') or ''} | {x.get('type') or ''} | {'PARTIAL' if x['status'] == 'PA' else 'BLOCKED'} | {(x.get('website') or '').replace('|', '/')[:260]} |")
A("")
A("## 5. Next implementation batches (data is approved; Access query logic read)")
nb = [r for r in rows if r["state"].startswith("NOT BUILT")]
for r in nb:
    A(f"- {r['item']} ({r['form']})")
(ROOT / "docs/production/this-week-access-inventory.md").write_text("\n".join(L) + "\n", encoding="utf-8")
json.dump({"entries": rows, "buttons": {k: v for k, v in btn.items()}, "counts": counts, "main": main}, open(HERE / "inventory_r43.json", "w"), indent=1, default=dict)
print(dict(counts), vis_n, tot_btn, built_btn, func_ok, func_partial, design_exact)
