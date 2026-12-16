# Assigned Employee Search, Sick / Vacation Hours, customer-keyed routes - authorization (round 53)

Nothing here is deployed; authentication settings, Railway, Cloudflare, the shared password and staff e-mails are untouched. All rules below need an individual identity (`security.payroll_scope_both`): a session that is not tied to one person gets **403 with `{"detail"}` only**; `SITE_DEFAULT_USER` is never a fallback.

## 1. Assigned Employee Search - the seven modes, one by one
What Access does (read from the exported forms / queries) and what the website now does. In Access only **Job App Problems** joins `qryPayrollCoOnSitePermissions`; the other modes join no company permission (the form only offers the company pick-list from `qryPullDownPayrollCoOnSite_Permissions`). The website applies one rule to all of them: **every row is an assignment; it is kept only when that assignment's payroll company is in the caller's scope (`tblPayrollCoOnSitePermissions` INTERSECT FeaturePermission "Payroll Company On Site")**. A row whose assignment has no company is dropped (never guessed).

| Mode (endpoint) | Access source | A row is | Website scope rule |
|---|---|---|---|
| Job App Problems (`/assigned-search?mode=job_app`) | `AppendJobAppProblems`: employee x payroll-company record, INNER JOIN `qryPayrollCoOnSitePermissions` | an employee / company record with its latest assignment | company of the record |
| MLS Job App Problems (`mode=mls`) | same, Assigned employees only | same | same (an intentional addition: Access has the join only via the shared query) |
| T Sheets HL Tracking (`mode=tsheets`) | tracking rows of the weeks | a tracking assignment | company of the assignment |
| Employee Licenses / Email Addresses / Smart Phone (`/assigned-search/mode`) | `AppendEmployeeLicenses` / `AppendEmailAddresses` / `AppendSmartPhone`: employees with their last tracking record (`qryTracking_EmployeeIDLastCustomerInTracking`), no company join | the employee's last assignment | company of that last assignment |
| Attendance | `AppendAttendance`: the week's tracking rows | a tracking assignment | company of the assignment |
| Deleted Employees Tracking | `AppendDeletedEmployeesTracking`: tracking rows of employees missing this week | a tracking assignment | company of the assignment |
| Face Meeting / OSHA | blocked data (notes / OSHA fields not approved) - same rule for the rows that exist | | |

Multi-company employees: the employee-level modes show him through his **last assignment's company only**. An employee whose last assignment is in a company the caller may not see does not appear at all - not his name, phone, e-mail, licenses or notes count - even if he also has a record in a permitted company. A company-1 user therefore never learns where a company-2 assignment is. (Access would list him.)
Applied consistently to: the rows, the company pick-list and the salesman pick-list (both built from the scoped rows), counts and filters (computed in the browser from the scoped rows), the Excel export (re-derived on the server; keys outside the scope or a different row count = 403), the MLS and Deleted Employees reports (re-derived; the client's keys can only narrow), the salesman e-mail report (rows and employee notes), and the writes of the window (Live Check, HL colour / clear, auto text, send text, App Front Desk note): each needs the scope and every record's company, otherwise 403 / 404 - while production write-back is OFF the 423 still answers first.
Known residue (documented, not changed): `LastWeekEndingDate` on a Deleted Employees row is the employee-level `MaxWeekEndingDate` Access maintains across all his companies.

## 2. Sick Hours and Vacation Hours reports
* **Access**: the append queries (`qrySickHoursSearchHolding_Append` / `_All`, `qryVacationHoursSearchHolding_Append`, `qryFirstEmployeeWorkDate_Append_VacationHoursStartDate`) join `qryPayrollCoOnSitePermissions`; the company pick-list is `qryPullDownPayrollCoOnSite_Permissions`. Both permission models therefore apply (data A, pick-list F).
* **Additional role / feature permissions?** None exist for the two search forms: `tblFeature` holds no row for them (checked on the real-data copy and the demo). Only control-level features exist in other screens (`frmEmployeeDataEntry_SickHours.cmdDeleteRowSickHours`, `..._VacationHours.cmdDeleteRowVacationHours`, the Rates tab) - they gate deletions, not the reports. Company permission alone is what Access uses.
* **Association with a company**: every leave row is employee x payroll company x year (the hours are summed per `PayrollCoOnSiteID`, the used hours per `EmployeeSickHoursPayrollCoOnSiteID` / `EmployeeVacationHoursPayrollCoOnSiteID`), so a row, its total and its balance belong to exactly one company. Rows of a company outside the scope are never produced; a requested `payroll_co_id` outside it is refused (403); exports are re-derived.
* **Compensation**: pay rate, travel rate, vacation rate per hour and the dollar columns (`PayRate`, `TravelRate`, `TotalDollars`, `CoExpVacationPerHr`) are payroll / compensation data. Access has no gate, but the website now withholds them (None, listed in `unavailable_columns`) unless the staff member holds the `financials.view` permission (the existing financial feature). Intentional difference.
* **Data approval unchanged**: the unapproved columns stay excluded (`tblEmployeeSickHours` columns on real data; `SickHoursUsed / Balance / PY / ZeroOut / TotalDollars / OpenSickHours` empty). **Vacation Hours stays closed on real data** (`blocked`: `VacationHoursStartDate`, `VacationHours`, `VacationHoursBlock` and `tblEmployeeVacationHours` are not approved); the scope check runs first, so a shared session gets 403, an individual one gets the closed message.

## 3. The 16 customer- / project-keyed routes
Access reaches these only through the main screen after a customer is chosen in one of two drop-downs: the customer list (own customers / all, by the person's See Customers value and Contract With companies) and this week's assigned customers (Contract With company only). The routes themselves were never guarded, so **anyone signed in can read any customer's or job's data by id**.

| Route | Returns | Risk (no scope) |
|---|---|---|
| `GET /api/tracking` (list_tracking) | tracking summaries, optional customer / project filter | all customers' assignments, employee names |
| `GET /edit-screen` | the main screen: customers, sheet header, employees | already gated by the person's lists (see round 51/52); the id gate added in round 52 |
| `GET /job-info/{project_id}`, `/employees-on-job`, `/directions` | job notes, employee names / phones, site address | another customer's job and its crew |
| `GET /customer-document/{kind}`, `POST /customer-hyperlinks/{customer_id}` | links to contract / W-9 / WC / GL documents | another customer's contract documents |
| `GET /new-assignment/check`, `/transfer/candidates`, `/transfer/jobs` | assignment eligibility, employees on a customer's jobs | employee names / jobs of another customer |
| `GET /tracking-search`, `/sent/verify/report`, `/report/{name}` | customer weeks, verify-hours and invoice-style reports | invoices, hours, employee names of another customer |
| `PUT /edit-salesman-report/{customer_id}`, `PUT /contract-report/{customer_id}/note`, `POST /presence` | writes / presence | write-back OFF (423); presence reveals who is editing which customer |

**Fix (prepared, OFF by default so production behaviour is unchanged): `customer_scope_guard`**, a dependency on the 15 routes above (path or query `customer_id` / `project_id`). With `REQUIRE_INDIVIDUAL_IDENTITY=true` it requires (1) an individual identity, (2) a salesman record ("The logged in user is not set up as a salesman"), (3) the customer's Contract With company in the person's `FeaturePermission "Contract With"` set - exactly the Access rules behind the two drop-downs, now enforced on the server for the direct request as well. Tested with a non-salesman (403), a salesman with company 1 only (own company 200, another company 403).
Not changed: the unfiltered `GET /api/tracking` list (no customer id: Access's Tracking Search is unscoped); the generic employee / customer pages; `employee-notes` (used by the main screen for every employee on the sheet, unscoped in Access). They remain the website's widest read paths: with individual identities the office should decide whether to scope them.

## 4. The Railway origin cannot bypass the Cloudflare identity
Tested end to end (`test_the_origin_cannot_be_used_to_bypass_the_gateway_identity`, 8 tests in `test_individual_auth_e2e.py`, and the 49-check browser test): with `REQUIRE_GATEWAY_IDENTITY` the origin answers an unlock with no gateway token with 403 even with the right password; plain identity headers (`Cf-Access-Authenticated-User-Email`, `X-Auth-Request-Email`, gateway-secret headers, `X-MS-CLIENT-PRINCIPAL-*`) are ignored; unsigned (`alg=none`), HS256-signed, wrong-key and wrong-audience tokens are refused in the header and in the `CF_Authorization` cookie; a genuine token in the cookie is accepted; the user-name sign-in is closed; a stolen session token is useless without the same person's gateway token.

## 5. Functions that return 403 under the existing shared passcode (production, no gateway identity)
Check Weekly Rates; Employee Hours By Week / By Month; Full-Time Employees by Month; Employees On Site; Job Employees; Multiple Jobs per Employee; Employee Quick Search; WCC Payroll / Sales Report; **Assigned Employee Search - Job App Problems, MLS Job App Problems, T Sheets HL Tracking, Employee Licenses, Email Addresses, Smart Phone, Attendance, Deleted Employees (and Face Meeting / OSHA)**; **Sick Hours Report; Vacation Hours Report**; the **Employee Data Entry** read-only window (new). Everything else keeps working (the main screen, the unscoped reports and searches, Project Search, Yearly Revenue, ...). With `REQUIRE_INDIVIDUAL_IDENTITY` (not active) the 15 customer-keyed routes and the main-screen routes would join this list.

## 6. Intentional differences from Access (security)
1. Assigned Employee Search: the company scope on every mode (Access: Job App Problems only); employee-level modes show an employee only through his last assignment's company.
2. Sick / Vacation Hours: company scope on rows, totals, balances, exports; compensation columns need `financials.view`.
3. Employee Quick Search / WCC / Assigned Search / leave reports: both permission models intersected; no permitted company = no rows.
4. 403 for any session not tied to one person.
5. Exports and reports re-derived server-side; a client's keys can only narrow, never widen.
