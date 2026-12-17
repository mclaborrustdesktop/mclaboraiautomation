# Route audit of the shared-password session, round 59 (generated)

Real-data rehearsal copy of Computer 27's approved export, shared password only (no individual identity), `SHARED_FINANCIALS=false`. Columns: HTTP status on the live code (9aa13a1), on this release with the approval set to `default-user` (RMV's own permissions), and with ONE approved payroll company (4 = MLS) and ONE Contract With company (1); rows returned; payroll companies seen in the rows; financial fields that still carry a value (must be none).

GET routes audited: 162. Violations in the one-company run (a payroll company, or a customer / employee / assignment id, outside the visible sets computed from the database): **0**. Write routes called with an empty body: {'403': 14, '423': 125, '200': 4, '422': 6, '404': 2} (200 only for the four read-only lookups named in the release document).

| Route | live | default-user | one company | rows (one) | companies (one) | financial values left |
|---|---|---|---|---|---|---|
| `/api/auth/me` | 200 | 200 | 200 | None |  |  |
| `/api/auth/device/status` | 404 | 404 | 404 |  |  |  |
| `/api/auth/devices` | 403 | 403 | 403 |  |  |  |
| `/api/auth/unlock-log` | 403 | 403 | 403 |  |  |  |
| `/api/users/access-summary` | 403 | 403 | 403 |  |  |  |
| `/api/users` | 403 | 403 | 403 |  |  |  |
| `/api/users/{user_id}` | 403 | 403 | 403 |  |  |  |
| `/api/lookups` | 200 | 200 | 200 | None |  |  |
| `/api/employees` | 200 | 200 | 200 | None |  |  |
| `/api/employees/search-screen` | 200 | 200 | 200 | 25 |  |  |
| `/api/employees/search-screen/export` | 200 | 200 | 200 |  |  |  |
| `/api/employees/{employee_id}` | 200 | 200 | 200 | None |  |  |
| `/api/customers` | 200 | 200 | 200 | None |  |  |
| `/api/customers/{customer_id}` | 200 | 200 | 200 | None |  |  |
| `/api/projects` | 200 | 200 | 200 | None |  |  |
| `/api/projects/{project_id}` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/kickbacks/{kind}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/kickbacks/{kind}/template` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/wcc-rates-edit` | 200 | 403 | 403 |  |  |  |
| `/api/tracking/wcc-payroll-report/init` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/email-templates` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/email-templates/meta/query-fields` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/email-templates/meta/company-addresses` | 200 | 200 | 200 | 12 |  |  |
| `/api/tracking/email-templates/{template_id}` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/email-templates/meta/name-check` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/email-templates/meta/next-sort` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/email-templates/{template_id}/preview` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/email-templates/images/{kind}/{name}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/imports/{kind}/meta` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/imports/{kind}/template` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/imports/city-state/lists` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/weeks` | 200 | 200 | 200 | None |  |  |
| `/api/tracking` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/edit-screen` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/copy-forward/preview` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/onsite-per-week` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/onsite-search` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/{tracking_id}/history-update` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/wcc-rates` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/job-info/{project_id}` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/unassigned-to-available` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/date-time` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/employees-on-job` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/feature-permission` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/show-controls` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/help-topics` | 200 | 200 | 200 | 297 |  |  |
| `/api/tracking/help-topics/report` | 200 | 200 | 200 |  |  |  |
| `/api/tracking/referral-invoices/view` | 404 | 403 | 403 |  |  |  |
| `/api/tracking/empl-quick-search` | 200 | 200 | 200 | 25 |  |  |
| `/api/tracking/empl-quick-search/pcos/{employee_id}` | 200 | 200 | 200 | 1 | 4 |  |
| `/api/tracking/employee-data-entry/{employee_id}` | - | 200 | 200 | None |  |  |
| `/api/tracking/empl-quick-search/folder/{employee_id}` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/office-staff-notes` | 200 | 200 | 200 | 16 |  |  |
| `/api/tracking/margin-calc/lists` | 200 | 403 | 403 |  |  |  |
| `/api/tracking/margin-calc/per-diem` | 200 | 403 | 403 |  |  |  |
| `/api/tracking/margin-calc/health-policies` | 200 | 403 | 403 |  |  |  |
| `/api/tracking/shortcuts` | 200 | 200 | 200 | 12 |  |  |
| `/api/tracking/menus` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/customer-menu/first-day` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/job-app-status` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/customer-menu` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/referral-agencies` | 200 | 200 | 200 | 21 |  |  |
| `/api/tracking/import-hunter/meta` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/import-hunter/template` | 200 | 200 | 200 |  |  |  |
| `/api/tracking/import-carriers/meta` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/import-carriers/template` | 200 | 200 | 200 |  |  |  |
| `/api/tracking/directions` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/compare-weeks` | 200 | 403 | 403 |  |  |  |
| `/api/tracking/edit-salesman-report` | 200 | 200 | 200 | 5 |  |  |
| `/api/tracking/ts-history/{employee_id}` | 200 | 200 | 200 | 7 |  |  |
| `/api/tracking/salesmen` | 200 | 200 | 200 | 22 |  |  |
| `/api/tracking/future-calls` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/employee-face-sheet/{employee_id}` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/customer-document/{kind}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/timesheet-file/{tracking_id}/{field}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/employee-menu` | 200 | 200 | 200 | 8 |  |  |
| `/api/tracking/s2-list` | 200 | 200 | 200 | 2 |  |  |
| `/api/tracking/s2-notes/{employee_id}` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/new-assignment/check` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/assignment-candidates` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/employee-notes/{employee_id}` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/employee-assignment-search` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/future-assignments` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/transfer/candidates` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/transfer/customers` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/transfer/jobs` | 403 | 403 | 403 |  |  |  |
| `/api/tracking/views/{form}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/views/{form}/{view}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/assigned-search` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/duplicate-mobile-phone/{employee_id}` | - | 422 | 422 |  |  |  |
| `/api/tracking/employee-work-history/{employee_id}` | - | 200 | 200 | 419 | 4 |  |
| `/api/tracking/assigned-search/mode` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/sick-hours` | 200 | 200 | 200 | 96 | 4 |  |
| `/api/tracking/tracking-search` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/tracking-search/customers` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/invoice-search/invoices` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/invoices-by-week` | - | 403 | 403 |  |  |  |
| `/api/tracking/margin-by-week` | - | 403 | 403 |  |  |  |
| `/api/tracking/employee-hours` | - | 422 | 422 |  |  |  |
| `/api/tracking/full-time-employees-by-month` | - | 200 | 200 | 0 |  |  |
| `/api/tracking/yearly-revenue` | - | 403 | 403 |  |  |  |
| `/api/tracking/employee-reviews` | - | 200 | 200 | 0 |  |  |
| `/api/tracking/multiple-jobs` | - | 200 | 200 | 0 |  |  |
| `/api/tracking/project-search/current-jobs` | - | 200 | 200 | 0 |  |  |
| `/api/tracking/project-search/jobs` | - | 400 | 400 |  |  |  |
| `/api/tracking/check-weekly-rates` | - | 403 | 403 |  |  |  |
| `/api/tracking/active-customers` | - | 200 | 200 | 0 |  |  |
| `/api/tracking/wcc-on-site` | - | 200 | 200 | 0 |  |  |
| `/api/tracking/vacation-hours` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/contract-report` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/sent/{kind}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/email-drafts/{did}/attachment` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/sent/verify/report` | 200 | 200 | 200 |  |  |  |
| `/api/tracking/assigned-search/mls-report` | 200 | 200 | 200 |  |  |  |
| `/api/tracking/assigned-search/deleted-report` | - | 200 | 200 |  |  |  |
| `/api/tracking/report/{name}` | 404 | 404 | 404 |  |  |  |
| `/api/tracking/{tracking_id}` | 200 | 200 | 200 | None | 4 |  |
| `/api/accounts-receivable` | 403 | 403 | 403 |  |  |  |
| `/api/accounts-receivable/filters` | 403 | 403 | 403 |  |  |  |
| `/api/accounts-receivable/{customer_id}/invoices` | 403 | 403 | 403 |  |  |  |
| `/api/search/status` | 200 | 200 | 200 | None |  |  |
| `/api/dashboard` | 200 | 200 | 200 | None |  |  |
| `/api/system/status` | 403 | 403 | 403 |  |  |  |
| `/api/audit` | 403 | 403 | 403 |  |  |  |
| `/api/audit/{entity}/{record_id}` | 404 | 404 | 404 |  |  |  |
| `/api/sync/runs` | 403 | 403 | 403 |  |  |  |
| `/api/sync/counts` | 404 | 404 | 404 |  |  |  |
| `/api/sync/status` | 200 | 200 | 200 | None |  |  |
| `/api/sync/upload-ping` | 404 | 404 | 404 |  |  |  |
| `/api/sync/upload/{export_id}` | 404 | 404 | 404 |  |  |  |
| `/api/sync/uploads` | 403 | 403 | 403 |  |  |  |
| `/api/sync/writeback` | 404 | 404 | 404 |  |  |  |
| `/api/menu/locks` | 200 | 200 | 200 | None |  |  |
| `/api/menu/content` | 200 | 200 | 200 | None |  |  |
| `/api/menu/maps` | 200 | 200 | 200 | None |  |  |
| `/api/menu/tracking-report` | 200 | 403 | 403 |  |  |  |
| `/api/menu/chromedriver` | 200 | 200 | 200 | None |  |  |
| `/api/menu/writeback` | 403 | 403 | 403 |  |  |  |
| `/api/menu/documents/{entity}/{entity_id}` | 200 | 200 | 200 | None |  |  |
| `/api/menu/documents/{entity}/{entity_id}/{kind}` | 404 | 404 | 404 |  |  |  |
| `/api/menu/searches` | 200 | 200 | 200 | None |  |  |
| `/api/menu/call-log/{employee_id}` | 200 | 200 | 200 | None |  |  |
| `/api/health` | 200 | 200 | 200 | None |  |  |
| `/api/ready` | 200 | 200 | 200 | None |  |  |
| `/api/tracking/assigned-search [mode=job_app]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search [mode=mls]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search [mode=tsheets&start=2026-12-11&end=2026-1]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/project-search/jobs [mode=Job%20Employees]` | 404 | 422 | 422 |  |  |  |
| `/api/tracking/project-search/jobs [mode=All%20Jobs]` | 404 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search/mode [mode=Employee%20Licenses&week=2026-12-11]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search/mode [mode=Email%20Addresses&week=2026-12-11&w]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search/mode [mode=Smart%20Phone&week=2026-12-11&work_]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search/mode [mode=Face%20Meeting&week=2026-12-11&work]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search/mode [mode=OSHA&week=2026-12-11&work_date=2026]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search/mode [mode=Attendance&week=2026-12-11&work_dat]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/assigned-search/mode [mode=Deleted%20Employees%20Tracking&week]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/employee-hours [kind=week&year=2026]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/employee-hours [kind=month&year=2026]` | 422 | 422 | 422 |  |  |  |
| `/api/tracking/vacation-hours [year=2026]` | 200 | 200 | 200 | 0 |  |  |
| `/api/tracking/sick-hours [year=*]` | 200 | 200 | 200 | 96 | 4 |  |
| `/api/tracking/employee-work-history/25926 [adjustments=1]` | - | - | 200 | 419 | 4 |  |
| `/api/tracking/employee-work-history/25926 [adjustments=3]` | - | - | 200 | 419 | 4 |  |

Routes whose response still carries a financial value in the one-company run: **0**.
