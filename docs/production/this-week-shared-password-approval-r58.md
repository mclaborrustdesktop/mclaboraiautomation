# This Week - shared-password release: what Ray must approve (round 58)

Original access model kept: link + shared password; `REQUIRE_GATEWAY_IDENTITY` and `REQUIRE_INDIVIDUAL_IDENTITY` stay OFF; `SHARED_FINANCIALS=false`. Nothing pushed or deployed; write-back OFF; schema and the Access files unchanged. This round changed **no application code** (release code = round 57, commit 7f92084): it is the audit and the full re-verification.

## 1. Decisions for Ray
**D1. Which payroll companies may anyone holding the shared password see in the employee / payroll windows?** (`SHARED_PAYROLL_COMPANIES`; empty = those windows stay closed, 403.) I have not assumed the 11 companies:
| ID | Company | Active | Employees on file | Assignments, last 12 months |
|---|---|---|---|---|
| 1 | IPG - Industrial Power Group | yes | 95,028 | 9,476 |
| 2 | XYZ - X and Y and Z | no | 821 | 0 |
| 3 | T&R - T&R Home Care | no | 105 | 0 |
| 4 | MLS - Mc Labor Sources | no | 25 | 421 |
| 5 | XlHR - XcelHR Staffing | no | 2,946 | 0 |
| 6 | GS - GS Staffing | no | 298 | 0 |
| 8 | HDE | no | 45 | 234 |
| 9 | ISG - Industrial Service Group | no | 1,573 | 0 |
| 10 | HSG - Hillside Service Group | yes | 164 | 53 |
| 11 | AMP - Alliant Medical Partners | yes | 1 | 0 |
| 12 | AMJ - AMJ Services | yes | 4 | 106 |
| 13 | AEI - Alt Electrical | no | 0 | 0 |
| 14 | BK | no | 0 | 0 |
Choices: **(a)** `default-user` = the 11 companies the shared session's staff record (RMV) holds in both permission tables (everything above except 13 and 14; in practice the same people as (b), because about 94% of the employees and nearly all assignments are IPG); **(b)** an explicit shorter list, e.g. only the companies with assignments in the last 12 months `1,4,8,10,12` (IPG, MLS, HDE, HSG, AMJ); **(c)** leave empty = employee / payroll windows closed (the main screen and reports below stay as today). Whatever is chosen can never exceed RMV's own permissions.
**D2. The main This Week screen, the older pages and the company-wide reports are NOT limited by D1** (section 3). Choose: accept them as they work today (they are live now), or ask for company filters on them (a further round of work and regression; unchanged for now).
**D3. Document links** (customer documents / contracts, tracking documents, face-sheet check) stay open to the shared password as today; the per-company guard exists but only activates with individual identity. Accept, or close for the shared link.
**D4. Export View is refused on the live site and on this release** (the search-only rule refuses every POST except an allow-list; `/assigned-search/export` is not on it, so Export View, tracking export and e-mail report return 423). Not a regression. Optional: allow-list the export route (read-only, server re-checks every row against the company scope). Not done.
**D5. Separate authorization for the push and the Railway deploy** (sequence in `this-week-shared-password-release-r57.md` section 5: set the variable, fast-forward `main`, redeploy backend then frontend; a push alone does not deploy - no Railway triggers exist).

## 2. What D1 protects (verified on the approved Computer 27 data, shared password only)
Real-data rehearsal with the list set to one company, then `default-user`, then the live code (`r58_shared_audit.py`; 162 GET routes and 126+ write routes called as the shared visitor):
* Employee Quick Search (+ company list, folder, data entry), Employee Work History, Duplicate Mobile Phone, every Assigned Employee Search mode and its actions, Sick Hours, Employees On Site, Employee Hours, Full-Time by Month, Check Weekly Rates, Multiple Jobs, Job Employees: rows only of the allowed companies. An employee of another company answers 404 on every by-id route; the company list of such an employee is empty (no existence oracle); the allowed company opens without error (`r58_export_probe.py` 16/16).
* Exports: the server re-derives the rows from the company scope and refuses foreign keys (403) - covered by the backend tests; in production every export is currently refused earlier (D4).
* Pay / bill / payroll / margin columns of Work History, Sick Hours, Vacation Hours are empty for the shared link (`SHARED_FINANCIALS=false`).
* Closed whatever D1 says: WCC Payroll / Sales Report, Vacation Hours (data not approved), payroll check notes, employee advances, every write.

## 3. What stays visible to the shared password despite `SHARED_FINANCIALS=false` (existing behaviour of the live site; audit of every route)
The shared session acts as the staff record `RMV` (a web administrator).
| Area | Routes | Visible values |
|---|---|---|
| **Main This Week screen** (all assignment rows of the customers RMV may see, every payroll company) | `/api/tracking/edit-screen` | employee first / middle / last name, cell, city; **pay rate, bill rate, OT bill rate, invoice amount** (963 sampled rows: IPG 903, MLS 32, HDE 16, AMJ 8, HSG 4); company is not limited by D1 |
| Older record pages | `/api/employees`, `/employees/search-screen`, `/employees/{id}`, `/api/projects/{id}`, `/api/tracking`, `/tracking/{id}`, `/history-update`, `/employee-notes`, `/employee-menu`, `/ts-history` | names, phones, addresses, notes; **base salary, pay / bill rates, gross payroll, invoice amount, referral rates**; the one company violation found by the audit is `/api/tracking/{id}` (returns a record of a company outside a one-company list) |
| Company-wide financial reports | `yearly-revenue` (107,881 rows), `invoices-by-week`, `margin-by-week`, `/api/dashboard` (invoice and payroll totals), `margin-calc/health-policies` (insurance costs), `wcc-rates-edit`, `edit-salesman-report`, customers' labor / bill-rate fields | revenue, invoices, margin, rates by customer |
| Customer data | `/api/customers/{id}`, `contract-report`, `active-customers`, customer documents and contracts | contacts, phones, rates, documents |
| Read-only POSTs that answer 200 | `employees/check-duplicates`, `customers/check-duplicates`, `tracking/presence` | matching employee / customer names; edit-presence markers |
Refused to the shared password as on the live site (22 routes, identical before and after): users, devices, unlock log, audit, sync, system status, accounts receivable, write-back, assignment / transfer helpers.

## 4. No unexpected 403 / no lost function
* Same 162 routes called on the live code (9aa13a1) and on this release with `default-user`: **no route that answered 200 on the live code is refused now; all 22 refusals are identical; row counts are identical** (Quick Search, Sick Hours, Assigned Search, Employees On Site, reports). New routes answer 200 (e.g. Work History, Invoices by Week, Yearly Revenue, Multiple Jobs).
* With the list closed (empty) the employee / payroll windows answer 403 with a stated reason and everything else works (round 57 browser run).
* Real browser on the real password screen, production build, approved data: closed / `default-user` / list runs 5/5 each, no page errors; This Week opens with 26 assignments.

## 5. Full regression (this round)
* Backend pytest: 512 passed (round 57; code unchanged since).
* Browser suites, isolated demo database, production frontend build: pass 3-6, 8-20, 25, 26, 34-43, 45, 46, parity matrix, views, audit_silent, last / next week, employee search, pass 7 - **1,363 assertions, 0 failures**, including the older demo suites previously left out (pass 3-12, 15-20, parity, views, last / next week); audit_db 39/39. Pass 44 (individual-identity stack, dormant here) 49/49. Log: `tools/this-week-tests/evidence/r58/r58_regression.log`; runner `tools/this-week-tests/run_demo_regression_r58.sh`.
* Button audit (251 verified, 20 partial, 430 blocked, 0 not implemented) unchanged: no form or button code changed.
