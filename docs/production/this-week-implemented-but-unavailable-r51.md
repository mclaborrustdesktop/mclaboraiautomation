# This Week mirror - implemented but unavailable (separate list, round 51)

Functionality that is **built and tested** but cannot be used in production today. Kept apart from the unbuilt / blocked-by-data list (`this-week-blocked-reaudit-r48.md`) so it is clear what is waiting on a decision rather than on development.

## A. Waiting for individual authentication (payroll-company / identity authorization)
Built, tested, answer **403 under the current shared passcode** (they work as soon as the request is tied to one verified person: per-user login, Cloudflare Access identity, or a device approved for that person):

| Form | Authorization |
|---|---|
| Check Weekly Rates | `tblPayrollCoOnSitePermissions` |
| Employee Hours By Week / By Month | `tblPayrollCoOnSitePermissions` |
| Full-Time Employees by Month | `tblPayrollCoOnSitePermissions` (and closed on real data, see C) |
| Employees On Site | `tblPayrollCoOnSitePermissions` |
| Job Employees (Project Search mode) | `tblPayrollCoOnSitePermissions` |
| Multiple Jobs per Employee | `tblPayrollCoOnSitePermissions` |
| Employee Quick Search (list, company sub-list, folder lookup, export) | `tblPayrollCoOnSitePermissions` INTERSECT FeaturePermission "Payroll Company On Site" |
| WCC Payroll / Sales Report (init, refresh, export) | the same intersection (and closed on real data, see C) |

Prepared but **not active** (flag `REQUIRE_INDIVIDUAL_IDENTITY`, default OFF - production behaviour unchanged): the main This Week screen's user-dependent routes (`edit-screen`, `feature-permission`, `show-controls`, `help-topics`).

## B. Waiting for write-back (production writes are OFF; they answer 423 before any code runs)
Built and tested on isolated databases, with record-level company checks prepared:
* Multiple Jobs: Delete Assignments (`POST /multiple-jobs/delete-assignments`)
* Check Weekly Rates: the salesman drop-down (`POST /check-weekly-rates/salesman`)
* Tracking edit / delete, copy forward, new assignments, notes, live check, texts and e-mails of the main screen and the assigned-search windows (the round-33..42 work)
* Invoices: **E-mail Invoices** (`cmdEmailInvoices`) - partial
* Project Search: **Post a Job** - stated as a write on the website (HidePost / PostType are also not approved)

## C. Waiting for data approval (columns / tables not in the approved schema)
* Full-Time Employees by Month (16 partial buttons): `tblEmployeeB.EmployeeExcludeFromReports` - works on isolated data, closed on real data.
* WCC Payroll / Sales Report: the report's fields are not approved on real data (`wccreport.available()` is False there) - closed on real data regardless of permissions.
* Project Search modes and Current Jobs: the A / B / C rate notes, certified-mail numbers and `DateNoticeWasSent` columns come back empty; Rate Jobs also lacks `HLinkRateReport*` (its browse button states this).
* Tracking Report Search / Directions Search / Employee Data Entry (read-only subset): see the round-48 re-audit.

## D. Waiting for infrastructure
* Save Invoices to Single PDF (`cmdSaveInvoicesToSinglePDF`): needs the Chromium renderer in the production image (verified in the PDF Docker image; not in the plain backend image).
* HL Browse / TS History (`cmdHLinkTimesheetBrowse`, `cmdTSHistory`): browse the office's file drives, which the website cannot reach.

## E. Not built (for completeness)
Employee Data Entry read-only window (8 buttons technically implementable) and the other items of the round-48 re-audit.
