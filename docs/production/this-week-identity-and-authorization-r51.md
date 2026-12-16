# This Week - identity and authorization (round 51)

Continues `this-week-payroll-scope-r50.md`. **Nothing here is deployed, no authentication setting is activated, the shared passcode is untouched.**

## 1. Security coverage after this round
| Screen | Endpoints guarded on the server | Rule |
|---|---|---|
| Check Weekly Rates, Employee Hours (week / month), Full-Time by Month, Employees On Site, Job Employees, Multiple Jobs | read, export, the prepared writes | `payroll_scope`: tied to one person, then `tblPayrollCoOnSitePermissions` (round 50) |
| **Employee Quick Search** | `GET /empl-quick-search`, `/empl-quick-search/pcos/{id}`, `/empl-quick-search/folder/{id}`, export | `payroll_scope_both` = tied to one person AND `tblPayrollCoOnSitePermissions` ∩ FeaturePermission "Payroll Company On Site" |
| **WCC Payroll / Sales Report** | `GET /wcc-payroll-report/init`, `POST /refresh`, export | the same intersection; a company outside it in the request is refused (403), never silently dropped |
| Main This Week screen (`edit-screen`, `feature-permission`, `show-controls`, `help-topics`) | prepared gate, **OFF** | `REQUIRE_INDIVIDUAL_IDENTITY=true` makes them 403 for a shared session; default unchanged |

### The two company-permission models (Access design)
* **Model A** `tblPayrollCoOnSitePermissions` (`qryPayrollCoOnSitePermissions`): the DATA joins of Check Weekly Rates, Employee Hours, Full-Time, On Site, and every data query of the WCC report.
* **Model F** `FeaturePermission(GetOfficeStaffID(), "Payroll Company On Site", <company id>)` = `tblOfficeStaffPermission` x `tblFeature` (`qryPullDownPayrollCoOnSite_Permissions`): the PICK-LISTS - Employee Quick Search's rows and the WCC report's company box.
They are separate tables. On the 2026-12 copy (checked on the local real-data mirror, counts only) they grant **identical company sets for all 16 active staff** - but nothing in the database ties them together, so the website never assumes it: wherever Access uses both (WCC report; Quick Search rows + company sub-list) the website enforces both (intersection). If they ever drift, the website shows less than Access, never more. `tools/identity/check_staff_mapping.py` reports any drift.

### Employee Quick Search rules (from `qryEmployeeQuickSearchHolding_Append` / `_Append_NoPCOS`)
* Listed when at least ONE of the employee's companies is permitted (DISTINCT over the permitted join) - an employee in a permitted and a forbidden company is listed; only the permitted company shows in his company sub-list.
* Employees whose companies are ALL outside the scope never appear in the list, the sub-list (it looks like "no records"), the folder lookup (404, like an unknown id) or an export (403, no key echoed).
* Intentional differences from Access: a staff member with **no permitted company sees no employees at all** (Access would still list the employees that have no company record); the two models are intersected; 403 for a session not tied to a person.
* Search suggestions / counts / filters: the window has no separate suggestion or count endpoint - they are computed in the browser from the one list the server returned, and the company pick-list comes from the same scope.

### WCC Payroll / Sales Report
* Access: the company box = Model F (not offering company 8, "IPG + HDE" is company 1); every data query INNER JOINs Model A.
* Website: init offers A∩F; refresh refuses any requested company outside A∩F (403 for the whole request); an empty selection means "all of A∩F"; the engine's data filter is A∩F. Export re-derives the report server-side and refuses keys outside it.
* The report stays **closed on real data** (`wccreport.available()`: its fields are not approved) - the data-approval restriction is untouched; this round only adds the permission layer for when it is opened. No payroll, compensation or employee detail is returned to an unidentified session (init and refresh answer 403 before computing anything).
* Printing / PDF: the window has no print or PDF function other than the Excel export.

## 2. The main This Week screen - what individual identities change
Today the screen computes everything from the signed-in staff record (`user_scope`: SetPullDownSalesmanSeeCustomersID, FillOfficeStaffSalesman, qryContractWithPermissions, FeaturePermission). With the shared passcode that record is `SITE_DEFAULT_USER` for everybody; with an individual identity it is the person's own - **the code already does this**; only the identity source changes. Verified by a test that runs the real route as two different staff records (a salesman and a non-salesman) and gets different screens.

| Area | Depends on | Individual result | Difference from Access |
|---|---|---|---|
| Customer visibility (the Assigned Cust drop-down) | the staff member's salesman row: See Customers 1 = own customers only, 2 = all but others read-only, 3 = all; plus "See Other Salesmen" | each person sees his own list; a non-salesman gets Access's refusal "The logged in user is not set up as a salesman and cannot view Tracking records." | none (same functions); with the shared passcode everybody gets the default user's list, which Access never does |
| Payroll-company filter of that list | FeaturePermission "Contract With" per company | per person | none |
| Employee assignments (new assignment, transfer, copy forward ...) | `tracking.edit` feature + write-back | per person; writes OFF in production | the website's edit right is a website feature; Access's per-form rights are the real permission table's form rows |
| Salesman filters (Check Weekly Rates salesman, assigned-search salesman boxes) | the salesman list + company scope | per person | none |
| Navigation / controls | `show-controls` (tblFeature rows of the form) and `feature-permission` | the person's controls are visible | none |
| Search results / reports | company-scoped forms above; the unscoped ones follow Access (no company join) | unchanged | the six scoped forms add the website's fail-closed 403 |
| Help topics | admin topics only with a `frmHelpTopics` feature | per person | none |
| Audit trail / `*UserName` columns | the staff initials | the real person instead of the shared record | an improvement over the shared passcode |

Prepared, not active: `REQUIRE_INDIVIDUAL_IDENTITY` (default false). When true, a session that is not tied to one person gets 403 on the four user-dependent routes instead of the shared record's screen. Test: off = unchanged 200s; on + passcode without identity = 403 with an empty `{"detail"}`; on + verified identity = 200. Recommendation: turn it on in the same release that turns individual authentication on, not before.

## 3. Individual authentication - what is verified in the code
Cloudflare Access (`cloudflare_access.verify`): the `Cf-Access-Jwt-Assertion` header / `CF_Authorization` cookie must be an RS256 token signed by the team's published keys (JWKS of `https://<team>.cloudflareaccess.com`), with the configured audience, issuer, `exp` and `iat` (30 s leeway) and an `email` claim; any failure is "not signed in". **No unverified header is trusted** (the plain `Cf-Access-Authenticated-User-Email` header is ignored; test: a session cannot be moved to another identity - the token's `who` must equal `cloudflare:<verified identity>` on every request).
Mapping to a staff record (new this round, `security.staff_for_identity`): an e-mail matches `tblOfficeStaff.OfficeStaffEmail` only (case- and space-insensitive); a certificate common name matches Initials only; **exactly one ACTIVE record** must match - none or several is a 403 (before, the first match was used, so two staff sharing an e-mail would have been mapped arbitrarily). Inactive duplicates are ignored.
Readiness of the real-data copy (counts only; `tools/identity/check_staff_mapping.py`): 16 active staff; **2 have no e-mail** and **4 share an e-mail with another active record** - those six people would be refused under the strict mapping until the office fixes the e-mail column (the website never edits it). Every active person has company permissions in both models; the two models agree for all 16.
Not activated: `GATEWAY_PLATFORM`, `CLOUDFLARE_ACCESS_TEAM_DOMAIN`, `CLOUDFLARE_ACCESS_AUD`, `REQUIRE_INDIVIDUAL_IDENTITY`, any `ACCESS_MODE` change. The shared passcode stays until you approve and test the new login.

## 4. Authentication requirements before the forms above can be released
1. Individual identity enabled (Cloudflare Access with per-person identities, or per-person approved devices) - see `this-week-individual-identity-proposal-r50.md`.
2. Every active staff member has exactly one active `tblOfficeStaff` record with a unique e-mail (6 people to fix on the 2026-12 copy).
3. Permission rows in both models for every person who should see company data (the check tool lists anyone missing).
4. Staging test with at least two people with different permission sets, then production.
