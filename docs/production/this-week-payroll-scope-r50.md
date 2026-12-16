# This Week - payroll-company authorization on the server (round 50)

Owner decision: apply the fail-closed payroll-company rule to Check Weekly Rates, Employee Hours, Full-Time Employees by Month, Employees On Site and Job Employees (Multiple Jobs per Employee was done in round 49). Nothing is deployed and production authentication is unchanged.

## The rule
`security.payroll_scope(request, db, user)` runs first in every scoped endpoint. In production / real data it returns the staff member's `tblPayrollCoOnSitePermissions` companies **only when the request is tied to one verified person** (`security.individual_identity`):

| Access mode | Tied to a person when ... |
|---|---|
| `login` (per-user sign-in) / `gateway` | always - the account / gateway identity itself |
| `device` | the session is bound to an **approved** device that an administrator approved for **this** staff member (`web_devices.staff_id` = the session's staff record); revoked, unknown, unassigned or somebody else's device -> not tied |
| `passcode` (the current production mode) | only with a verified gateway identity (Cloudflare Access certificate / e-mail); **the shared password alone is never an identity** |

Otherwise the endpoint answers **403** with `{"detail": ...}` and nothing else - no rows, counts, totals, company lists or years. `SITE_DEFAULT_USER` is never used as a fallback for payroll-company data. A staff member with no permission rows gets an empty (HTTP 200) result: no rows, no counts, no company list. The check is on the server; the frontend filters nothing.

## 1. Affected forms and endpoints
| Form (menu entry) | Read endpoint | Export | Write | What is scoped |
|---|---|---|---|---|
| Check Weekly Rates | `GET /api/tracking/check-weekly-rates` | `POST /assigned-search/export` (`scope`) | `POST /check-weekly-rates/salesman` | rows, company pick-list; the write needs every assignment of that customer week to be in a permitted company |
| Employee Hours By Week / By Month Report | `GET /api/tracking/employee-hours` | none in the form | - | rows, `payroll_cos` list |
| Full-Time Employees by Month | `GET /api/tracking/full-time-employees-by-month` | `POST /assigned-search/export` (`scope`) | - | rows and the per-company counts / totals (they are the rows), `payroll_cos` list |
| Employees On Site | `GET /api/tracking/onsite-search` | `POST /assigned-search/export` (`scope`) | - | rows, the per-week counts, the company list, **and the employee-level totals** (first week assigned, total hours worked) |
| Job Employees (Project Search mode) | `GET /api/tracking/project-search/jobs?mode=Job Employees` | `POST /assigned-search/export` (`scope`) | - | rows (employee names, city / state, mobile phone) |
| Multiple Jobs per Employee (round 49) | `GET /api/tracking/multiple-jobs` | `POST /assigned-search/export` (`scope`) | `POST /multiple-jobs/delete-assignments` (new) | rows, the "more than one job" count |

There is no report, print, PDF or CSV function in these six windows other than the Excel "Export View"; saved views (`/datasheet-views`) store column layouts only, no company data.

### Exports are revalidated on the server
`POST /assigned-search/export` accepts `scope = {form, args, keys}` from the scoped windows. The server (1) re-establishes the caller's scope (403 for a session that is not tied to a person), (2) re-derives the rows that scope may see for that form and arguments, (3) refuses with 403 (generic message, no key echoed) if **any** submitted key is outside them or the number of keys differs from the number of rows. An export whose title names a scoped form but carries no `scope` is refused. The client's keys and rows are never proof of authorization; the unscoped forms' exports are unchanged.

### Writes (kept OFF; prepared)
* Delete Assignments: the old per-id `DELETE /api/tracking/{id}` is no longer used by Multiple Jobs; `POST /api/tracking/multiple-jobs/delete-assignments` establishes the scope, requires **every** record to exist and belong to a permitted company (an unknown id answers exactly like an unauthorized one), then applies the same lock / delete-rights rules. One outside record refuses the whole request, nothing is deleted. While production write-back is disabled the middleware still answers **423** before any of this runs.
* Check Weekly Rates salesman change: same scope + record check before `set_customer_salesman`.

## 2. Intentional differences from the Access queries (website security rules)
1. Only permitted companies' assignments take part - rows, counts, totals, pick-lists. (Access already joins `qryPayrollCoOnSitePermissions` for Check Weekly Rates, Employee Hours, Full-Time by Month and Employees On Site; Multiple Jobs and Job Employees get the same rule on the website although the Access queries have no such join.)
2. Multiple Jobs: the `Count(ProjectID) > 1` is made on permitted rows only.
3. Employees On Site: Access sums an employee's first week assigned / total hours worked over **all** of the employee's assignments; the website sums only the permitted companies' rows, so another company's hours never show through a total.
4. A 403 for sessions that are not tied to one person (Access has no such notion).
For a staff member who may see every company the results equal Access (the 15 saved-query comparisons are unchanged: 0 differences).

## 3. What the current shared passcode will break
Current production access: `ACCESS_MODE=passcode`, one shared password, everyone acts as `SITE_DEFAULT_USER`, no gateway identity. Under the new rule these windows answer **403** (the window shows the refusal message; no data):
* Check Weekly Rates
* Employee Hours By Week Report, Employee Hours By Month Report
* Full-Time Employees by Month
* Employees On Site (Employees On Site Per Week Report)
* Job Employees (Project Search mode, reached by `?projectSearch=Job Employees`)
* Multiple Jobs per Employee

Everything else keeps working with the shared passcode, including Invoices by Week, Margin by Week, Yearly Revenue, Employee Review Search, Active Customers, WCC On Site, Current Jobs and the other Project Search modes, the Assigned Employee Search modes, the invoice / tracking searches and the main This Week screen.

## 4. Other This Week routes with the same weakness (review)
A scan of every route for logic that depends on **who** the signed-in staff member is (not changed in this round; each would also 403 or change if the same rule were applied, so they need your decision):

| Route / form | Weakness with the shared passcode | Suggested handling |
|---|---|---|
| `POST /api/tracking/wcc-payroll-report/refresh` (WCC Payroll / Sales Report by Customer) | the engine limits payroll companies by `tblPayrollCoOnSitePermissions` of the **shared** user (`SITE_DEFAULT_USER`'s companies); its company pick-list uses the older Feature-based model (`Payroll Company On Site`) | apply `payroll_scope`; one-line change, would 403 with the shared passcode |
| `GET /empl-quick-search` (+ `/pcos/{id}`) | hides employees whose companies the shared user may not see (Feature-based model) | same |
| `GET /edit-screen` (the main This Week screen) | the salesman scope ("The logged in user is not set up as a salesman") is the shared user's | the main screen is the core of the site: needs the individual identity itself, not a 403 |
| `GET /feature-permission`, `/help-topics`, `/show-controls` | Access `FeaturePermission` of the shared user | same |
| `POST /search` (AI search) | `user_has_feature` of the shared user | same |
| every write (`audit.record`, `OfficeStaffActivity`, `*UserName` / `Timestamp` columns) | attributed to the shared user's initials | identity fixes attribution as well |
No route accepts a payroll-company id from the client as authorization for the six scoped forms; the scoped routes take no company parameter (the company filter boxes in the windows only narrow a result the server already limited).

## 5. Tests (this round)
Backend, `tests/test_class_b_forms.py`: scoped forms partition by company and never leak (every form, each single company, the union, the empty scope: no rows / counts / company lists; Job Employees against independent SQL); 403 without an individual identity for every endpoint in passcode and device mode with an empty `{"detail"}` body, the export and delete refused too, a gateway identity restores access; device sessions (approved for this staff member / revoked / somebody else's / unassigned / unknown); exports revalidated (permitted rows 200, one foreign record 403 with no key echoed, invented key, key/row mismatch, scoped export without scope, no permission rows); Delete Assignments and the salesman write refuse mixed / unknown records before changing anything; Employees On Site totals count only permitted companies (independent SQL, fails if a leak is introduced).
Browser: `tw_pass42` (Multiple Jobs: scope in the grid and in direct API requests) plus the unchanged sweeps (`tw_pass39`, `tw_pass43`, the rest of the chain).
Access parity: `r45_cmp.py` (15 comparisons) still 0 differences; Multiple Jobs is compared per company.

## 6. Release readiness
The code is ready to release **once individual authentication is approved and enabled** (see `this-week-individual-identity-proposal-r50.md`): without it, the six windows above answer 403 in production. Deploying with the shared passcode is possible but removes those six windows until then.
