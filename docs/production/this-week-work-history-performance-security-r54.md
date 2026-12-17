# Round 54 - Employee Work History, Duplicate Mobile Phone, performance, document-link guard

Local only. Nothing pushed or deployed; write-back OFF; schema, SERVER-1, Cloudflare, shared password and the original Access files untouched.

## 1. Employee Work History (frmAssignedEmployeeSearch, Employee Work History mode)
* Opened by `cmdEmployeeWorkHistory` of Employee Data Entry (SetEmployeeID, OpenAForm "frmAssignedEmployeeSearch", "Employee Work History").
* Engine `assigned_modes.work_history`, route `GET /api/tracking/employee-work-history/{id}`, export scope "Employee Work History" (rows re-derived on the server; foreign key or count mismatch = 403).
* fraAdjustments: 1 With Adjustments, 2 Just Work Hours, 3 By Week (option 3 has no date range, as in the Access query). Start / End week ending, cboStartYear (<ALL>), cboPayrollCoOnSiteIDFilter, Export View (Access title rows), Refresh with the "Cannot Refresh" prompt, default view "View 07", sort WeekEndingDate / CustomerBusName / SiteName.
* Security: individual identity required (403 otherwise); only payroll companies in both permission models; an employee outside the scope answers 404; compensation columns (pay, bill, payroll, margin, invoice, adjustments) need `financials.view`.
* Unapproved data stays empty (never zero): `PayrollCheckNote` (tblPayrollCheckNotes) and `EmployeeAdvanceAmount` (tblEmployeeAdvances).
* Access comparison (saved queries run in real Access on a copy filled from the isolated database): 34 rows in Access, 34 on the website, 0 differences (option 1 over all weeks and one range, option 2, option 3). Script `tools/access-compare/r45_cmp.py`.

## 2. Search Duplicates (frmEmployeeSearch3, "Duplicate Mobile Phone")
Reproduces `qryEmployeeSearch3Holding_AppendEmMobilePhone`: the employees whose mobile phone equals the current employee's, sorted EmMobilePhone, EmFirstName, EmLastName, EmMiddle. Access leaves admin-only employees out unless the person holds FeaturePermission("Employee Screens", "Include Admin-Only Records") (`..._NoAdmin` query). `tblEmployeeB.EmployeeAdminOnly` is not approved, so the website cannot exclude them: without that permission it answers 409 with the reason, with it the list opens. Companies outside the caller's scope are dropped; EmNote1-3 are empty. Not mirrored: the other columns of the full frmEmployeeSearch3 layout (compact datasheet).

## 3. Performance (real-data mirror pg_real_1, approved Computer 27 data)
Bulk reads of the employees, jobs, customers and customer weeks of the winning tracking rows (500-id chunks, SQL Server safe) replace per-row lazy loads; calculations are unchanged (same row counts, 17 related tests and the Access comparisons pass).

| Mode | Rows | Before | After |
|---|---|---|---|
| Job App Problems | 7,023 | ~39 s | 4.9 s |
| MLS Job App Problems | 492 | ~10 s | 3.6 s |
| Email Addresses / Smart Phone | 463 | - | 1.3 / 1.4 s |
| Employee Licenses | 6,676 | - | 2.4 s |
| Attendance | 240 | - | 0.2 s |
| Deleted Employees | 4,134 | - | 4.7 s |

All are well inside a normal production timeout.

## 4. Security review of the document links
Found: `/api/menu/documents/{customer|tracking}/...`, `/api/tracking/timesheet-file/{tracking_id}/{field}` and `/api/tracking/employee-face-sheet/{id}` were reachable with any id. Added (PREPARED, OFF by default with `REQUIRE_INDIVIDUAL_IDENTITY`, like the 15 route guards): `document_scope` - individual identity, salesman record and Contract With company for the customer, and for tracking documents the record's payroll company in `tblPayrollCoOnSitePermissions` (404 otherwise); the face sheet also needs the Employee Quick Search visibility. Exports were already revalidated on the server (rounds 50-53). No alternate route remains that skips the guards; tests cover customer documents, tracking documents and timesheet files.
Under the shared passcode the Work History and Duplicate Mobile Phone windows answer 403 (like the other scoped windows) until individual authentication is active.

## 5. Results
* Backend pytest: 511 passed. Frontend: tsc clean, vitest 13/13.
* Browser suites: pass13 29, 14 35, 25 12, 26 24, 34 17, 35 21, 36 25, 37 12, 38 75, 39 365, 40 30, 41 11, 42 35, 43 8, 45 21, **46 (Work History) 30**, pass44 individual auth on the Cloudflare-style stack 49 - all passed; audit_db 39/39.
* Real-data rehearsal: no server errors.
* Button audit: 701 form x button - **VERIFIED 251** (was 249: `cmdSearchDuplicates`, `cmdEmployeeWorkHistory`), PARTIAL 20, BLOCKED 430, NOT IMPLEMENTED 0.

## 6. Remaining blockers
* Individual authentication must be approved and activated before the scoped windows (now ten) work for staff.
* EmployeeAdminOnly, tblPayrollCheckNotes and tblEmployeeAdvances approval would complete Duplicate Mobile Phone / Work History columns.
* Write-back, WCC report and Vacation Hours on real data, HL browse / TS history: unchanged.
