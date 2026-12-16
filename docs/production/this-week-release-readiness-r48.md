# This Week mirror - release readiness (round 48)

Scope: every local commit after the live commit `9aa13a1` (frontend `c17c79d2`, backend `edb1adc9`) through `0921d8d`, plus the round-48 commit that follows it. **Nothing has been pushed or deployed.** Production write-back stays OFF, the approved schema and permissions are unchanged, and SERVER-1 synchronization is paused.

## What a release would contain
* 101 files changed since the live commit (backend engines and routes, the generated Access form layouts, frontend windows, tests, tools, docs).
* New read-only routes (all `tracking.view`): `invoices-by-week`, `margin-by-week`, `employee-hours`, `full-time-employees-by-month`, `yearly-revenue`, `employee-reviews`, `multiple-jobs`, `project-search/current-jobs`, `project-search/jobs` (round 48), `check-weekly-rates`, `active-customers`, `wcc-on-site`, `assigned-search/deleted-report`. One new write route: `POST check-weekly-rates/salesman` (refused with 423 while the site is search-only).
* Round 48 adds: Project Search modes All Jobs / OCIP / Rate / Shift Differential / Job Employees, the MLS Job App Problems report test, the button re-audit.

## Evidence (round 48)
| Check | Result |
|---|---|
| Backend pytest (full) | 480 passed (re-run after the last performance edits) |
| Frontend | tsc clean, vitest 13/13, production build compiles |
| Browser chain | pass 13, 14, 25, 26, 34-38 all pass; pass 39 (button sweep) 365/365; pass 40 30/30; 41 11/11; 42 31/31; 43 (MLS report from the S Admin tab) 8/8 |
| Database audit | 39/39 |
| Direct Access comparisons (saved queries run in real Access) | 15 comparisons, 0 differences: the 10 of round 47 plus Current Jobs over all 19 weeks (408 rows) and All Jobs 95, OCIP 75, Shift Differential 59, Rate Jobs 55, Job Employees 831 rows |
| Real-data rehearsal (local PostgreSQL mirror, production shape) | no server errors; writes refused; unapproved columns empty on every new route |

Not run in Access (inferred from exported VBA / queries): button handlers, the Job Employees payroll-company restriction (website rule, Access has no such join), Rate Jobs link column (unapproved, empty), report layouts other than via geometry.

## Sensitive-data review
* Secret patterns (keys, private keys, connection strings with passwords) in all added lines since the live commit: none.
* Restricted columns (SSN, DOB, citizenship, bank, health policy) appear in added code only as names that are returned empty or documented as excluded (`EmployeePayrollCoOnSiteHealthInsuranceNotes` is returned `None`); no query reads them.
* The seven Project Search columns that are not approved (A/B/C rate notes, certified-mail numbers, DateNoticeWasSent) and the three Rate Jobs link columns are returned `null`, never zero, and listed in `unavailable`.
* **Payroll-company visibility** (updated round 49, owner-approved): Multiple Jobs per Employee is now limited on the server to the staff member's permitted payroll companies and fails closed (403) for shared-password production sessions - see `this-week-multiple-jobs-security-filter-r49.md`. Check Weekly Rates, Employee Hours, Full-Time by Month, Employees On Site and Job Employees filter by `permitted_pcos` for the signed-in user but do **not yet** apply the fail-closed rule for shared sessions: with the shared passcode they act as `SITE_DEFAULT_USER`. Current Jobs and the other Project Search modes carry no employee data and, like Access, no company join.
* Job Employees lists employee names, city/state and mobile phone for every job; this is approved data (tblEmployee) but the largest personal-contact list the site serves.

## Railway deployment risks
1. **Payload size**: All Jobs 13 MB and Job Employees 41 MB of JSON on the real data (15,806 and 42,459 rows); both are sent gzip-compressed and the datasheet is virtualized, but the first load is still heavy. Timings on the local production-shape mirror after the round-48 SQL optimization: All Jobs 5.4 s, Job Employees 9.5 s, Rate Jobs 1.4 s, OCIP 0.1 s, Shift Differential 0.3 s (before: 7-31 s).
2. **Memory**: Job Employees and All Jobs build their rows in memory (tens of MB); keep the Railway backend instance size in mind. Yearly Revenue (107,881 customers) is the largest existing payload.
3. **Sync code present but inert**: `syncstage.py`, `uploadsync.py`, `sqlexport.py` and the `sync_*` settings are part of the pending commits. The sync routes need `SYNC_API_KEY` (32+ characters); leave it unset and they stay disabled. Do not set it while SERVER-1 work is paused.
4. **Seeded test rows**: browser suites add and remove rows only in isolated `mclabor_testrun_*.db` files; nothing seeds production. `audit_db` 39/39 confirms the isolated database ends clean.
5. **Frontend bundle**: `access-forms.ts` is now ~730 KB of layouts; build passes, first-load impact should be measured on Railway.
6. **Rollback**: all changes are additive routes / windows; rolling back to `9aa13a1` removes them without data changes.

## Not ready / owner decisions
* Apply the same fail-closed identity rule to the older payroll-scoped forms and to Job Employees (needs the same owner approval; Multiple Jobs is done).
* Approvals that would unlock blocked forms: see `this-week-blocked-reaudit-r48.md` (Tracking Report Search and Directions are closest: one lookup table each).
* Employee Data Entry read-only window: technically implementable for the header and 8 buttons, not built.
* Visual diff of the new Project Search modes against Access: geometry was compared for the shared Project Search form (21/21 controls); modes differ only in data and the Rate Jobs browse button.

## Update - round 50 (payroll-company authorization on all six scoped forms)
Check Weekly Rates, Employee Hours, Full-Time by Month, Employees On Site, Job Employees and Multiple Jobs now answer 403 (no data) unless the request is tied to one verified person; exports are revalidated server-side; Delete Assignments and the salesman write check every record's company (writes stay OFF, 423). With the **current shared passcode those six windows return 403**; the rest keep working. Details, other routes with the same weakness and the recommended individual-identity approach: `this-week-payroll-scope-r50.md`, `this-week-individual-identity-proposal-r50.md`. Release is ready once individual authentication is approved and enabled. Regression: backend 487 passed, browser chain all pass (pass 39 365/365, pass 42 35/35), database audit 39/39, 15 Access comparisons 0 differences, real-data rehearsal without server errors.

## Update - round 51 (Employee Quick Search, WCC report, identity preparation)
Employee Quick Search and the WCC Payroll / Sales Report now enforce both company-permission models (intersection) after the individual-identity rule; the e-mail -> staff mapping is strict (exactly one active record); the main-screen gate `REQUIRE_INDIVIDUAL_IDENTITY` is prepared and OFF. With the shared passcode **eight** windows answer 403 (the six of round 50 plus Employee Quick Search and the WCC report - the latter is closed on real data anyway). **Release stays blocked on**: individual authentication approved and enabled, and the 6 active staff records with a missing / shared e-mail corrected by the office. Regression: backend 494, browser chain all pass, audit_db 39/39, 15 Access comparisons 0 differences, fresh real-data rehearsal without server errors. See `this-week-identity-and-authorization-r51.md` and `this-week-implemented-but-unavailable-r51.md`.

## Update - round 52 (individual authentication proven in isolation)
`this-week-authentication-activation-r52.md`: recommended Cloudflare Access + shared password as second factor (`REQUIRE_GATEWAY_IDENTITY`, `REQUIRE_INDIVIDUAL_IDENTITY`, both off by default), end-to-end proof (7 backend tests + a 49-check browser test with the real password screen), the eight protected windows work per person (two stay closed on real data by data approval), exact release sequence and rollback, additional sensitive-data risks (Assigned Employee Search, Sick / Vacation Hours are not company-scoped). Regression: backend 501, browser chain + pass 44 (49/49), audit_db 39/39, 15 Access comparisons 0 differences, fresh real-data rehearsal clean, frontend tsc / vitest / build.

## Update - round 53
Assigned Employee Search (all modes), Sick / Vacation Hours and the new read-only Employee Data Entry window are authorized per individual identity (403 for the shared passcode); the 15 customer- / project-keyed routes have a prepared per-customer guard (off); the Railway origin cannot bypass the gateway identity (tested). 249 of 701 buttons verified (+6; the 244 -> 243 change is explained in `this-week-button-count-reconciliation-r53.md`). Release remains blocked on the same two prerequisites: individual authentication approved / enabled, and the six staff e-mail records fixed.

Performance note (round 53, local production-shape mirror): Assigned Employee Search - Job App Problems takes about 39 s and MLS 10 s on the real data (7,023 / 492 rows; the engine reads each assignment's employee, job and customer one by one); the other modes take 0.2-5 s. Latest-tracking selection and note counts were moved to SQL this round (57 -> 39 s); a bulk read of the related rows is the remaining improvement if Railway's request timeout is shorter.
