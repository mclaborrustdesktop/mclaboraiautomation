# What Ray must approve before this release (round 59)

The login stays **website link + shared password**. Nothing here adds an account, Cloudflare or a login step. Until Ray approves the two company lists below, the main screen, the older pages, the reports and the windows **show no company data to the shared password** (fail closed); nothing was chosen on his behalf.

## A. The two company lists (the main decision)
**A1. Payroll companies on site - which employees and assignments may anyone with the shared password see?** (`SHARED_PAYROLL_COMPANIES`)
| ID | Company | Active | Employees | Assignments, last 12 months |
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
**A2. Contract With companies - which customers (and their jobs and weeks) may be seen?** (`SHARED_CONTRACT_WITH`) - a different list with different ids; the website never infers one from the other:
| ID | Contract With company | Customers | Assignments |
|---|---|---|---|
| 1 | Mc Labor Sources | 5 | 4,305 |
| 2 | XcelHR Staffing | 360 | 103 |
| 3 | GS Staffing | 0 | 0 |
| 4 | Industrial Power Group | 2,469 | 170,970 |
| 5 | T&R Home Care | 1,449 | 226 |
| 6 | Michael G Kenny | 0 | 0 |
| 7 | HDE | 2 | 2,645 |
| 8 | Industrial Service Group | 590 | 3,963 |
| 9 | Hillside Service Group | 11 | 884 |
| 11 | Alliant Medical Partners | 0 | 0 |
| 12 | AMJ Services | 1 | 0 |
| 13 | Alt Electrical | 0 | 0 |
| none | customers with no Contract With | 102,994 | 9,815 |
**Options for each list:** an explicit list (`4,1`); `default-user` = what the shared session's staff record (RMV) holds today - payroll companies 1-6 and 8-12, Contract With 1, 2, 3, 4, 5, 7, 8, 9, 11, 12 - and, as in Access, **employees and customers that have no company are listed** (79,622 employees and 102,994 customers have none); or empty (nothing). An explicit list excludes records without a company unless it contains the word `unassigned`. The shared password can never see more than RMV's own permissions. **Suggestion:** `default-user` for both keeps the working screens as they are today and is the narrowest setting that does; a shorter list narrows them. Not setting either leaves the screens empty.
**A3. Assignments need both:** an assignment is shown only when its payroll company (A1) and its customer's Contract With (A2) are approved.

## B. Financial data (`this-week-financial-field-policy-r59.md`)
Keep `SHARED_FINANCIALS=false` (as instructed): pay / bill / overtime rates, base salary, gross payroll, invoice amounts, revenue, margin, profit, referral money, company expense and benefit costs are withheld everywhere (null, never zero). Approve the **list of fields** in the policy document and the **reports that answer 403** because they are entirely financial: Yearly Revenue, Invoices by Week, Margin by Week, Margin Calculator, WCC Rates Edit, Compare Weeks, Referral Invoices, Check Weekly Rates, the Tracking Report workbook, the Tracking Export. **Of these, WCC Rates Edit, the Margin Calculator, Compare Weeks and the Tracking Report workbook work on the live site today** and would stop for the shared password.

## C. Export View
Approve opening **only** `/api/tracking/assigned-search/export` on the search-only site (read-only; scope re-checked on the server; financial columns dropped). Every other POST stays refused; write-back stays OFF.

## D. Other
* **Documents:** approved customer / tracking documents follow the lists above (outside them: 404). No document type added.
* **Unavailable whatever is approved** (not in the approved schema): restricted personal columns, payroll check notes, employee advances, Vacation Hours, WCC Payroll / Sales Report, `EmployeeAdminOnly`, every write.
* **Not changed:** the shared password, the access list, Cloudflare, write-back, the schema. The shared session still acts as the `RMV` administrator for administrator-only pages (users, devices, unlock log, audit, sync, accounts receivable stay 403 as on the live site); a dedicated limited default record would narrow it and needs a staff-table change - not made.
* **Individual identity** (Cloudflare) stays dormant; its own per-window rules are unchanged.

## E. Authorizations still required (not given)
Push to GitHub `main`, Railway deploy, and the two settings above (`railway variables --set SHARED_PAYROLL_COMPANIES=... SHARED_CONTRACT_WITH=...` before the redeploy; never `REQUIRE_*`). A push alone does not deploy (no Railway triggers).
