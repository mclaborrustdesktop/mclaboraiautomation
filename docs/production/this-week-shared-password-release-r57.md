# This Week release - the ORIGINAL access model (shared password only) - round 57

Owner decision: keep link + shared password. No Cloudflare Access, no mandatory individual accounts, no extra login step. `REQUIRE_GATEWAY_IDENTITY` and `REQUIRE_INDIVIDUAL_IDENTITY` stay OFF (their code remains in the release, dormant). The shared password is unchanged. Nothing is pushed or deployed. Write-back OFF, schema unchanged.
Supersedes the Cloudflare/individual-login activation in `this-week-release-runbook-r55.md` and `this-week-release-approval-request-r56.md`.

## 1. What changed in the code (on top of 52cacac, local commit only)
52cacac made every payroll-company window answer 403 to the shared password (on real data nothing says whose permissions apply). The live release (9aa13a1) had **no** company check at all, and the shared session acts as `SITE_DEFAULT_USER=RMV`, a web administrator. So the owner now chooses, explicitly, what the shared link may show:
* `SHARED_PAYROLL_COMPANIES` (new, default empty = closed, same 403 as 52cacac):
  * `default-user` - the companies of the `SITE_DEFAULT_USER` record, limited by BOTH permission tables (tblPayrollCoOnSitePermissions and FeaturePermission "Payroll Company On Site");
  * `3,5,9` - exactly these PayrollCoOnSiteIDs, still never more than the default user's own permissions.
  It is never "everything" by default, and an individual (Cloudflare) identity, if ever activated later, is unaffected.
* `SHARED_FINANCIALS` (new, default false): pay / bill / payroll / margin columns of **Employee Work History, Sick Hours and Vacation Hours** are withheld (empty, never zero) from the shared link unless true.
* Startup validation rejects a malformed `SHARED_PAYROLL_COMPANIES`. Files: `backend/app/config.py`, `backend/app/security.py` (`payroll_scope`, `compensation_allowed`), `backend/app/routers/tracking.py`.

## 2. Which new This Week features return 403 for the shared password (requirement 3)
All of these answer 403 with a stated reason until `SHARED_PAYROLL_COMPANIES` is set (verified in the real browser on the approved Computer 27 data: `evidence/r57/r57_closed.json`):
| Group | Windows | Live today (9aa13a1)? |
|---|---|---|
| Employee Quick Search | Empl Quick Search (+ company list, folder), Employee Data Entry opened from it | Quick Search yes (unscoped); Data Entry **new** |
| Assigned Employee Search | Job App Problems, MLS Job App Problems, T Sheets HL, Employee Licenses, Email Addresses, Smart Phone, Face Meeting, OSHA, Attendance, Deleted Employees (+ MLS / deleted reports, export, live check, HL colour, clear HL, auto text, send text, email salesman) | Attendance, Email, Job App, MLS yes; the rest **new** |
| Employee Work History, Duplicate Mobile Phone (Search Duplicates) | both | **new** |
| Reports by payroll company | Employees On Site (OnSite), Check Weekly Rates, Multiple Jobs per Employee (+ delete assignments), Job Employees, Sick Hours Report - All, Vacation Hours Report | yes (unscoped) |
Employee Hours By Week/Month and Full-Time Employees by Month open their search form and refuse the data call.

Still open for the shared password with no decision needed (unchanged): the This Week main screen and its buttons, Project Search / Current Jobs, Active Customers, Yearly Revenue, Employee Review Search, Invoices by Week, WCC On Site, customer / job information.

## 3. Classification (requirement 5)
**A. Needs the owner's authorization before the shared link may show it** (set `SHARED_PAYROLL_COMPANIES`): every row of the table in section 2. Recommended: `default-user` (the permissions the shared session already runs under, now enforced against both permission tables; for RMV that is 11 companies: 1-6 and 8-12). It restores everything that works today, minus companies RMV does not hold (7, 13, 14), and adds the new windows. A shorter explicit list is stricter. Not setting it keeps all of section 2 closed.
**B. Compensation columns** (pay, bill, payroll, margin, invoice, adjustments) in Work History, Sick Hours, Vacation Hours: withheld from the shared link; `SHARED_FINANCIALS=true` would show them to everyone with the password. Recommended: leave false.
**C. Must remain unavailable (not approved / not safe):** WCC Payroll / Sales Report (data not approved, closed on real data), Vacation Hours report (tblEmployee vacation columns and tblEmployeeVacationHours not approved: empty with the stated reason), PayrollCheckNote and EmployeeAdvanceAmount (tblPayrollCheckNotes, tblEmployeeAdvances not approved: empty), Duplicate Mobile Phone answers 409 for admin-only employees until `EmployeeAdminOnly` is approved, every write (search-only, 423), HL browse / TS history.
**D. Existing exposures of the shared password that this release does NOT change (owner to know):**
* The shared session is `RMV`, a web administrator: it also sees the main screen's pay / bill rates, financial reports and administrator pages. A dedicated limited "shared" staff record as `SITE_DEFAULT_USER` would narrow this; it needs a staff-table change and is not made.
* Customer, job, tracking-document and employee-face-sheet links are open to the shared session (as today); the per-person document guards are prepared but only activate with individual identity.

## 4. Verification with the shared password only
* Backend pytest **512 passed** (511 + the new shared-profile test); frontend unchanged.
* Real browser on the real password screen, approved Computer 27 data (local PostgreSQL mirror, production build, SITE_MODE=search-only, no Cloudflare / gateway settings at all; `tools/this-week-tests/tw_pass48_shared_password.py`):
  * closed (default): wrong password refused; right password enters; This Week opens (26 assignments); every window of section 2 refuses with the stated reason; no page errors.
  * `default-user`: This Week 26 assignments; Check Weekly Rates 243, Multiple Jobs 32, Sick Hours 831, Employee Licenses 476, Email Addresses 463, Smart Phone 463, Current Jobs 121, Active Customers 82, Yearly Revenue 90, Employee Review Search 46; Vacation Hours refused with the not-approved notice; WCC absent; no page errors.
  * list `1,3`, financials off (API, `r57_shared_profile_probe.py`): Email Addresses 447 rows (only the permitted company), Quick Search 200, Sick Hours 7,905 rows with PayRate / TravelRate empty in all rows, Work History 131 rows with 0 pay or bill values, WCC report 403, Vacation Hours empty with notice, writes 423.
* Unit tests cover: closed by default (blank, spaces), named list, another company's employee answers 404, `default-user`, never wider than the default user's own permissions, strict mode still 403, pay / bill hidden and `SHARED_FINANCIALS`, an individual identity unaffected.
* Earlier rounds' browser suites (750 assertions) ran on the demo database, whose scope code path is unchanged by this round; the button audit stays 251 verified.

## 5. Release sequence (prepared; needs separate authorization)
1. Owner decides `SHARED_PAYROLL_COMPANIES` (recommended `default-user`) and `SHARED_FINANCIALS` (recommended false).
2. GitHub: fast-forward `main` from 9aa13a1 to the round-57 commit (the 52cacac commits + this change). No schema, dependency or Dockerfile change.
3. Railway: `railway variables --service backend --set SHARED_PAYROLL_COMPANIES=<decision>` (do NOT set REQUIRE_GATEWAY_IDENTITY / REQUIRE_INDIVIDUAL_IDENTITY, GATEWAY_PLATFORM or any Cloudflare variable), then `railway redeploy --service backend --from-source -y`, wait for SUCCESS, then the same for `frontend`. Nobody is ever in the 403 gap: the variable is set before the code starts.
4. Check with the shared password: This Week opens; one window of each group opens; Vacation Hours and WCC remain closed.
5. Rollback: unset the variable and redeploy backend = the section 2 windows close (fail closed, never wider); or redeploy the previous deployments (backend `edb1adc9`, frontend `c17c79d2`) = exactly today. No data or schema to undo.
