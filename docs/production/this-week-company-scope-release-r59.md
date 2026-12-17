# This Week - company scope on every route, financial policy, documents, Export View (round 59)

Original access model kept: **website link + shared password**. No individual accounts, no Cloudflare Access, no extra login step. `REQUIRE_GATEWAY_IDENTITY` and `REQUIRE_INDIVIDUAL_IDENTITY` stay OFF; `SHARED_FINANCIALS=false`. Nothing pushed or deployed; the shared password, Cloudflare, production write-back (OFF), SERVER-1, the original Access files and the approved 85-table schema are untouched. Local commits only (hash at the end).

## 1. What was wrong (round 58 audit) and what changed
Round 57 scoped only the 22 payroll-company windows. The audit showed the main This Week screen, `GET /api/tracking/{id}`, the Employees / Projects / Customers / Tracking pages, the dashboard, searches, reports and documents ignored the approved list. Writing a filter per route had already missed routes, so the scope is now enforced **once, on the request's database session** (`backend/app/company_scope.py`): when the shared password is resolved the scope is attached, and every ORM query of the request on assignments, employees, customers, jobs and the tables keyed by them is filtered. A route written later is covered automatically. (`text()` SQL is not used on those tables - checked.)

**Two company relationships, never inferred from each other** (the ids differ: Contract With 4 is IPG, payroll company on site 1 is IPG):
| Dimension | Record | Setting | Rule |
|---|---|---|---|
| Payroll company on site | assignment (`tblTracking.PayrollCoOnSiteID`), employee (`tblEmployeePayrollCoOnSite`) | `SHARED_PAYROLL_COMPANIES` | an assignment is shown only for an approved company; an employee when one of their companies is approved; every table keyed by the employee (notes, licenses, hours, adjustments, contacts) follows the employee |
| Contract With | customer (`tblCustomer.CustContractWith_PayrollCoID`), its jobs and weeks | `SHARED_CONTRACT_WITH` (new) | a customer is shown only when its Contract With company is approved; its jobs, weeks, notes, permits follow it; an assignment is shown only when BOTH its payroll company and its customer are approved |
Both settings take: empty (nothing - the default), `default-user` (the permissions of the `SITE_DEFAULT_USER` record, RMV, **with Access's rule** that an employee with no company record / a customer with no Contract With is listed for everyone), or a list such as `4,1` (optionally with the word `unassigned` to include records that have no company). The shared password never gets more than the `SITE_DEFAULT_USER` record's own permissions, and nothing is inferred when a value is missing: **a record whose scope cannot be verified is not shown** (an assignment without a company, an employee or customer without a company unless `default-user` / `unassigned` says so).
The scope also keys the search caches (result ids, counts, facets, suggestion lists) so one configuration's results are never served to another.

## 2. Behaviour per configuration (verified on the approved Computer 27 copy, `r59_scope_matrix.py`, 215 checks)
| Configuration | Main This Week screen | Older pages / dashboard / search | Employee and payroll windows |
|---|---|---|---|
| **Empty** (default) | opens, no customers, no assignments, says why ("The shared password has not been given access to any payroll company yet") | 0 employees / customers / jobs / assignments; every by-id request 404 | 403 with the reason |
| **One company** (payroll 4, Contract With 1) | only the 5 customers and their approved assignments | employees 25, customers 5, jobs 8, assignments 4,305 - exactly the database counts | rows of that company only |
| **Several** (payroll 1,4,8 / CW 4,1,7) | those customers / companies | exact counts again | those companies |
| **`unassigned`** (payroll `1,unassigned` / CW 4) | adds employees without a company | counts include them | include them |
| **`default-user`** | RMV's own permissions (original behaviour) | RMV's own permissions | RMV's own permissions |
Requests **outside** the scope answer exactly like an unknown id (404): `GET /api/tracking/{id}` and `/history-update`, a customer, a job, an employee (data entry, notes, face sheet, work history), a customer / tracking document, a timesheet copy. Counts, dashboard numbers, drop-downs and search suggestions are computed from the scoped data, so they reveal nothing hidden. Friday week-ending logic and every Access calculation are unchanged (section 6).

## 3. Fixed endpoints (all 162 GET routes audited; `docs/production/this-week-route-audit-r59.md`)
* **Main This Week:** `edit-screen` (rows, customer and assigned-customer drop-downs, week totals), `customer-menu`, `employee-menu`, `job-app-status`, `employees-on-job`, `job-info`, `{id}/history-update`, `ts-history`, `employee-notes`, weeks, `onsite-per-week`.
* **Direct records:** `GET /api/tracking/{id}` (the round 58 violation: it returned a company-1 record to a company-4 list), `/api/employees/{id}`, `/api/customers/{id}`, `/api/projects/{id}`.
* **Older pages:** `/api/employees` (+ `search-screen`, its export, notes, `check-duplicates`), `/api/customers` (+ `check-duplicates`), `/api/projects`, `/api/tracking`, `/api/dashboard`, AI search `/api/search`, lookups and suggestion lists.
* **Customer / project searches and reports:** tracking-search, project-search, contract report, active customers, edit-salesman report, employee reviews, the payroll-company windows of round 57.
* **Documents:** customer documents and contracts, tracking documents, timesheet copies, employee face sheet: the owner record is looked up through the scoped session, so a customer or assignment outside the scope answers 404 (no existence oracle) and its files cannot be listed or fetched by id; inside the scope the approved documents open as before. No document type was added.
* Leak detector: every `CustomerID`, `EmployeeID`, `TrackingID` and payroll company in every response of the one-company run was compared with sets computed from the database: **0 outside the scope**.

## 4. Financial data (`docs/production/this-week-financial-field-policy-r59.md`)
`SHARED_FINANCIALS=false` is enforced on every JSON response (one explicit list, null never zero): pay / bill / overtime rates, base salary, gross payroll, invoice amounts, revenue, margin, profit, referral money, company expenses, benefit and workers' compensation costs, and the dashboard's invoice / payroll / margin. Whole financial reports answer 403: Yearly Revenue, Invoices by Week, Margin by Week, Margin Calculator, WCC Rates Edit, Compare Weeks, Referral Invoices, Check Weekly Rates, the Tracking Report workbook, the Tracking Export. The employee search ignores rate filters and rate sorting for the shared password; Export View drops financial columns. Result: **0 financial values in any of the 162 route responses** of the one-company run; the main screen's `pay_rate`, `bill_rate`, `bill_rate_ot`, `invoice_amount` are null.

## 5. Export View
Why it was blocked: the search-only rule refuses every POST except an allow-list (`_READ_ONLY_ALLOWED_POSTS`); Export View is a POST only because it carries the rows to put in the workbook, and was not on the list (live site included), so it answered 423. Now `/api/tracking/assigned-search/export` - and only it - is allowed. It reads no business data: the scoped forms (Quick Search, Assigned Search, Work History, Sick Hours, Employees On Site, Multiple Jobs ...) are re-derived on the server from the caller's scope and an export with a foreign, missing or surplus key is refused (403); a scoped form sent without its scope is refused; financial columns are dropped from every export of the shared password; rows are capped. `tracking-export`, `email-report` and every other POST stay 423. Verified on the real-data copy: the export works (200 .xlsx) without the Pay Rate column, a forged key answers 403, `save`, `tracking-export`, `POST /api/employees` and `POST /api/tracking` answer 423.

## 6. Existing features affected (compared with the live release 9aa13a1, same 162 routes)
* **Main screen / older pages / dashboard / searches / documents:** limited to the approved scope; **with nothing approved (the default) they show no assignments, employees, customers or jobs** - the owner must approve both lists before deployment (section 8). With `default-user` the screens match the live counts except for what RMV does not hold (payroll companies 13, 14; Contract With 6 and 13).
* **Now answering 403 (live: 200):** WCC Rates Edit, Margin Calculator (lists, per-diem, health policies), Compare Weeks, the Tracking Report workbook. New financial reports (Yearly Revenue, Invoices by Week, Margin by Week, Check Weekly Rates) are closed too.
* Dashboard money tiles are hidden (the page now hides them instead of showing $0); employee search ignores rate filters.
* Customers / employees without a company are listed only with `default-user` or `unassigned`.
* No route that worked on the live release is lost except those named above.

## 7. Verification (this round, final code)
| Check | Result |
|---|---|
| Backend pytest (`backend/tests`) | **523 passed, 0 failed** (the 512 of round 57 + 11 new: empty / one / several / `unassigned` / `default-user` scopes, never beyond the default user's own permissions, requests outside the scope, documents, counts and suggestions, financial fields, policy covers every money column, Export View, Access rounding) |
| Frontend | `tsc` clean; vitest 13/13; production `next build` OK |
| Shared-password rehearsal on the approved Computer 27 copy, independent database counts (`r59_scope_matrix.py`) | **215 / 215** in five configurations (empty 39, one company 47, several 47, `unassigned` 47, `default-user` 35) |
| Same copy, real browser, real password screen, only link + password (`tw_pass48`) | 5/5 in empty, one company and `default-user`; This Week opens (0 / 0 / 26 assignments), the empty configuration shows the stated notice, 14 / 3 / 3 windows refuse with a stated reason (financial / unapproved), no page errors |
| Direct API authorization, 162 GET routes + all write routes (`r58_shared_audit.py`) | 0 company violations; leak detector (every customer / employee / assignment id and payroll company in every response vs sets computed from the database) **0 outside the scope**; 0 financial values; writes 423 except the four read-only lookups and Export View |
| Live release (9aa13a1) vs this release, same routes | nothing that worked is lost except the financial reports named in section 6 |
| Browser regression chain on the isolated demo database (`run_demo_regression_r59.sh`: passes 3-46, parity matrix, views, audit_silent, last / next week, employee search) | **1,266 of 1,267 assertions, then 0 failures** - the one failure (pass 17, typing into the datasheet's new-record row) was a real UI race, fixed (below) and re-verified: pass 15-20, 3, 4, 12 all pass on a fresh database (pass 17 16/16; 10 of 11 consecutive runs, the miss being the first run after a rebuild) |
| Database audit `audit_db.py` | 39 / 39 |
| Individual-identity (dormant) browser suite, pass 44 | 49 / 49 |
| Access comparison (real Access running the office's exported saved queries on the test data) | **16 forms, 0 differences** (Yearly Revenue, Employee Review Search, Full-Time by Month, Check Weekly Rates, week numbering, Employee Hours, Invoices / Margin by Week, Multiple Jobs, Current Jobs, five Project Search modes, Employee Work History) |
| Button audit | unchanged (no form code changed); Export View is now allowed on the search-only site |
Response times on the real-data copy with the scope on (shared password): main screen 3.0 s, Quick Search 16 s (unchanged from the live site), Sick Hours 3.0 s, reports 1-5 s.

**Fixes found by the verification itself**
1. *Access parity, Check Weekly Rates (`MarginDollars`):* the website rounded -3.2349999999999994 to -3.23, Access's `Format(x,"#.##")` gives -3.24 (it works on the Double's 15 significant digits). `round_to_larger` now does the same; the Access comparison went from 1 difference to 0; the unit test that held the old Python rounding was corrected.
2. *UI race, new-record row of the import datasheets (Customer Import and the others sharing `ImportProcess.tsx`):* keystrokes typed before focus moved into the new row each created a row (`T`, `yed Co`, `p`); they now continue the row just created, as in Access.
3. *Search caches:* result ids, counts, facets and suggestion lists were cached without the caller's scope; the key now includes it.
4. *Dashboard:* the money tiles are hidden when the figures are withheld instead of showing $0.

## 8. Release sequence (prepared, NOT executed - needs separate authorization)
1. Ray approves A1 / A2 (and B, C) in `this-week-shared-password-approval-r59.md`.
2. `railway variables --service backend --set SHARED_PAYROLL_COMPANIES=<A1> --set SHARED_CONTRACT_WITH=<A2>` - before the redeploy. Do **not** set `SHARED_FINANCIALS`, `REQUIRE_GATEWAY_IDENTITY`, `REQUIRE_INDIVIDUAL_IDENTITY`, `GATEWAY_PLATFORM` or any Cloudflare variable. The shared password is not touched.
3. Push the local commits to GitHub `main` (fast-forward from 9aa13a1; no schema, dependency or Dockerfile change). A push alone does not deploy (no Railway triggers).
4. `railway redeploy --service backend --from-source -y`, then `--service frontend`.
5. Check with the shared password: This Week opens with the approved customers; a closed report answers its stated 403; Export View downloads a workbook without pay columns.
6. Rollback: unset both variables and redeploy the backend = the screens fail closed (empty), never wider; or redeploy the previous deployments (backend `edb1adc9`, frontend `c17c79d2`) = exactly today's site. No data or schema to undo.

## 9. Needs Ray's approval
See `docs/production/this-week-shared-password-approval-r59.md`.
