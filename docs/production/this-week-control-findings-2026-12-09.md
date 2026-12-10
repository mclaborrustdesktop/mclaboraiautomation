# This Week - per-control findings against the Access VBA (2026-12-09)

Source: a line-by-line reading of `frmTrackingEdit` / `frmTrackingEditHolding` VBA, the `bas*` modules and the saved queries
against the website code (three independent read-only reviews), then fixes. Status: **FIXED** (code + test), **OPEN** (to do,
resources available), **SCHEMA** (needs columns/tables approved), **EXTERNAL** (office files / office-only objects / authorization).

## Correction of an earlier change

`basTracking.FillTrackingEditHolding` inserts a **blank first row**, so after a load the current record is blank
(txtEmLastName Null): History Update, Payroll Change, HL colours, Clear HL and Refresh Employee do nothing until a row is
clicked. Pass 8 had made the first assignment current - wrong; reverted (FIXED), tests corrected. Job header rows can now be
current (Refresh Job from a header, as in Access).

## Header / navigation

| Control | Finding | Status |
|---|---|---|
| txtHLinkSalesContract / W9 / WCxDate / GLxDate (HLink) | Show the raw `tblCustomer.HLink*{suffix}` text of the customer or its flagship; Null for contract-with 0/2/6; no unsuffixed fallback. Was a '#' from the document store. HDE link columns added. | FIXED |
| txtWCxDate / txtGLxDate | Same rule; General Date `m/d/yyyy` (was ISO). | FIXED |
| lblMissingWC / ExpiredWC / MissingGL / ExpiredGL | `ShowContractProblems`: payroll company 4 only, its customers joined to the week's tblCustomerWeeks; Missing = HLink Null; Expired = date < office-local today. Was every customer, date-based. | FIXED |
| cmdPrevCustomerID / cmdNextCustomerID / cmdCustomerID | `SetCustomerID` moves mvarCustomerID + caption only; cmdCustomerID loads it; no move at the ends / when not found. Was loading immediately. | FIXED |
| cmdResetCustomerSelectDropDown | Combos Null + sheet emptied; header, colour, presence and caption stay. Customer list rebuild needs CustomerShowInTracking / CustomerProfileTypeID / tblContractWithPermissions. | FIXED (rebuild: SCHEMA) |
| txtConcurrentOfficeStaff | "Users: " + initials (ORDER BY Initials, no DISTINCT) / "No other users"; visible only with FeaturePermission(frmTrackingEdit, txtConcurrentOfficeStaff). Office Access users are in tblConcurrentOfficeStaff (not mirrored) - web and office users do not see each other. | FIXED (cross-app: SCHEMA) |
| cmdClearHL | Current row only, only that field (colour kept), silent when empty, confirm "Clear HL?", prompt title "Clear Hyperlink". | FIXED |
| SetHLinkTimesheetColor / SetPayrollChangeColor | Silent on the blank row; prompt titles. | FIXED |
| cmdRefresh / RefreshJob / RefreshEmployee | Titles ("Cannot Refresh ...", "Refresh?", result title); beyond-latest-week check before the confirm; pass-code InputBox ("Enter the pass code:", "Requires Pass Code", "The pass code entered was not correct."). The office code is not copied: `REFRESH_PASS_CODE` setting (demo: `demo`). | FIXED |
| cmdRefresh employee scope | `qryTracking_UpdateEmployee_Refresh*` also writes HealthInsuranceDesc, Placeholder, S2 fields, PayrollCoOnSite initials/colour (INNER JOIN tblEmployeeB). | OPEN |
| cmdCellNumberSearch / cmdEmplQuickSearch | Access opens frmEmployeeMenuSearch (cell field focused) / frmEmployeeQuickSearch (not exported). | OPEN / EXTERNAL (export) |
| cmdAssignedCustomer, cmdAssignedJob, cmdNewJobApp | Match. | VERIFIED |

## Tab pages

| Control | Finding | Status |
|---|---|---|
| ActionSelect column + cmdSelect / cmdSelectTrackingExport / cmdSelectEmployeesSchedule / cmdSelectVHours | Access has a separate 'X' ActionSelect column (exports, Verify, schedule sends); the four buttons switch to the "Select Employee" view and clear the X marks (cmdSelectVHours also shows cmdSelectAll). Website selected every row. | FIXED (the e-mail sends still use the row selectors: OPEN) |
| sfrTrackingEditSalesman (+ Select All / Clear All, Send as Text to salesmen, Text Directions) | All active salesmen (Sort, FName, LName) with an X Select column; salesman text addresses are mirrored. | FIXED (list, Select All / Clear All); sends OPEN |
| Exports (All / Customer / Selected) | Access TrackingExport: 4 sheets Employees / Customers / Jobs / Assignments, placeholder + expense rows excluded, file `yyyy-mm-dd Tracking Export[ - Customer].xlsx`, exact messages. Needs the 4 `qryTrackingExport*` queries exported for exact headers. | OPEN |
| chkShowRates / chkShowCell / chkShowHoursTimesheet, fraCustomersSalesmen | Report logic matches; all three default False and reset (and the frame to Customers) on entering the Schedule tab; cmdSelectEmployeesSchedule hidden for Salesmen. | FIXED |
| Contact subforms (Schedule / Verify / Invoice) | Columns Cust Contact / Title / Email / Notes / Select (X), reset on tab entry; Invoice tab must load them. Sort by CustomerContactSort (not mirrored). | FIXED (sort column: SCHEMA) |
| sfrTrackingEditCustomerWeeks | Ready to Invoice (+ user / timestamp), Invoice Sent (locked); Missing Bill Rate check. | OPEN |
| sfrTrackingEditInvoiceNote / sfrTrackingEditCustomerNote | tblCustomer.InvoiceNote / CustomerNote of the customer itself (website used the week's note / showed nothing). | FIXED |
| cmdEmailVHours | Date-and-time dialog, "Verify Work Hours Customer" mailbox, one PDF e-mail per contact (subject "Please verify hours asap"), salesman CC with notes, both stamps, exact messages. | OPEN |
| cmdReferralAgenciesInvoiceReport | frmReferralAgencyInvoicesSent over tblReferralAgencyWeeks. | SCHEMA |
| sfrTrackingEditReferralAgencies (+ send / text / select) | Agency list with text addresses. | SCHEMA (PullDownReferralAgencyEmail / TextMsgAddress) |

## Blocked controls - precise dependencies

See `this-week-blockers-and-dependencies.md`.

## Results after this round

Matrix (336): IV 178, IN 0, PA 23, BX 44, HO 91. Backend 354/354; browser: parity 45, pass 3 25, pass 4 20, pass 5 22, pass 6 27, pass 7 30, pass 8 13, pass 9 30, views 23, 81 columns 0 mismatches, database audit 38/38, silent audit 8/8; Last Week 23, Next Week 22, Employee Search 31 - all passing also when run in parallel (fixed sleeps replaced by waits).

## Round 10 (2026-12-09, later) - the 23 partial controls and the reachable blocked ones

Source: the VBA of each control plus objects exported this round from the private copy (qryTrackingExport* and their
tables, qryJobDirections*, qryFutureCallReport, frmEmployeeMenuSearch / Holding, frmEmployeeQuickSearch, ...).

| Control(s) | What changed (Access behaviour now reproduced) | Status |
|---|---|---|
| Sheet with no Assigned Customer | Empty datasheet and blank TIA / profit / CPM (FillTrackingEditHolding runs only for a customer). Next Week test now asserts this. | FIXED |
| cmdExportAll / Customer / SelectedTrackingExport | basTrackingExport ported: 4 sheets Employees / Customers / Jobs / Assignments with the qryTrackingExport* columns, fills' DISTINCT / ORDER BY / joins, placeholders and expense rows excluded, SUB ".." removed, Customer = X on every holding row then reset, Selected = the X rows, exact messages and file names. The office writes the file to its reports folder and opens Excel; the website downloads the same workbook. | FIXED |
| cmdEmailVHours | ActionSelect rows, contacts with e-mail, frmDateAndTime, one PDF + HTML e-mail per contact, CC salesman only with notes, mailbox, stamps, messages. | FIXED |
| sfrTrackingEditCustomerWeeks | Ready to Invoice + stamps (also on uncheck), Missing Bill Rate check, Invoice Sent locked. | FIXED |
| cmdRefresh / Job / Employee | Employee update now also writes payroll-co colour, Placeholder and S2 fields (INNER JOIN tblPullDownPayrollCoOnSite and tblEmployeeB). HealthInsuranceDesc is not written - health information stays excluded by decision. | FIXED (health excluded) |
| cmdCellNumberSearch, cboSearch "Employees in Tracking" | frmEmployeeMenuSearch "Employee Menu" built from its layout: week's tracking employees, office views 01-05, Customer / Employee / Cell # filters (ModifyPhoneNumber), Use Button, Search, Clear Filters, Zero, Refresh, Export View, double-click Assigned Customer opens it in This Week. | FIXED |
| txtEmFirstName / txtEmLastName | Double-click (not single click) opens the employee; bold; grade A red / B blue; payroll-change green moved to First name. Last-name double-click (employee face sheet) needs tblEmployee.EmployeeFolder + the office file. | FIXED / EXTERNAL |
| cmdOpenContract / W9 / WC / GL | Exact titles and messages, the header link checked first, the document keyed by flagship + payroll-company suffix. The files themselves must be uploaded. | FIXED (files: EXTERNAL) |
| cmdCustomerMenu | frmCustomerMenu built: six-across grid, colour flags, margin %, All Hours In, payroll initials, placeholders, header counts, Refresh, Reset Customer Colors (pass code + confirm), click opens the customer. Per-user filters and the Setup popup need schema approval. | FIXED (filters: SCHEMA) |
| cboReports2 | "<Reports 2>" placeholder; PassCode before Available Manpower / Job Orders with both MsgBoxes; Job Orders opens the job search. | FIXED (list: SCHEMA) |
| Sends (schedule / timesheet employees, Time Text, Send as Text, View V Hours, HL colours) | Use the ActionSelect X column like the VBA; HL colour follows SetHLinkTimesheetColor's multi-row rule and message and then runs AutoText2 per row. | FIXED |
| cmdViewFutureCalls / cmdEmailFutureCalls | rptFutureCallReport over qryFutureCallReport; per-salesman e-mails; exact messages. | FIXED |
| txtSendAsTextSalesmen / cmdSendAsTextSalesmen, cmdTextVerifyOnJob, cmdTextDirectionsSalesmen | Ported with exact bodies, subjects and messages. | FIXED |
| cmdViewDirections / cmdPrintDirections | rptJobDirections over qryJobDirections for the right employee(s). | FIXED |
| cmdSendDirections / cmdEmailDirectionsSalesmen | Need the office Important Notice file (gstrImportantNoticePath) and, for Send, tblEmployeeContacts.EmployeeContactTitleID. | EXTERNAL / SCHEMA |
| cmdEmplQuickSearch | frmEmployeeQuickSearch exported; needs tblEmployee.MaxTrackingID / MaxWeekEndingDate, tblPayrollCoOnSitePermissions, tblPullDownEmployeeProfileTypes. | SCHEMA |
| cboSearch / cboReports item lists | tblPullDownTrackingReports is a linked SQL table (not read); needs schema approval. | SCHEMA |
| MsgBox text | Double spaces after periods are now kept (white-space: pre-wrap), as Access shows them. | FIXED |

New pending-approval columns (local only, listed in this-week-schema-approval.md): tblCustomer.MailAddress and
tblCustomerForeman.CustomerForemanEmail (TrackingExport Customers / Jobs sheets and the directions report).

### Round 10 results

Matrix (336): IV 197, IN 0, PA 0, BX 48, HO 91. Backend 371/371. Browser: parity 46, pass 3 24, pass 4 20, pass 5 22, pass 6 27,
pass 7 30, pass 8 13, pass 9 30, pass 10 37, views 23, 81 columns 0 mismatches, database audit 38/38, silent audit 8/8; Last Week 24,
Next Week 24, Employee Search 31. Pass 4 / 6 / 9 timed out once while the backend suite ran at the same time and passed when re-run.
Test changes (Access behaviour, not weaker assertions): Next / Last Week and parity now assert the empty sheet with no customer and then
check a customer's rows; pass 3 selects with the ActionSelect X column for View V Hours (the VBA reads ActionSelect).

## Round 11 (2026-12-09) - blocked controls made buildable

Ray approved tblCustomer.MailAddress and tblCustomerForeman.CustomerForemanEmail (recorded in this-week-schema-approval.md).

| Control(s) | What was built (Access behaviour) | Status |
|---|---|---|
| cboAdmin "Compare Tracking Weeks" | FillCompareCompanyTrackingWeeks (last week's customers, updated with this week, then this-week-only customers) + rptCompareCompanyTrackingWeeks. | FIXED |
| cmdEditSalesmanReport | frmEditSalesmanReport: every customer, Contract Salesman, the Salesman (Master Control) combo writing tblCustomer.SalesmanID, Search in Customer, Refresh, views; Select column hidden as in the design. | FIXED |
| Referral Agencies tab (list, Select All / Clear All, Send as Text, Text Directions) | qryTrackingEditReferralAgencies_Append and both sends with exact subjects and prompts. Needs tblPullDownReferralAgencies.PullDownReferralAgencyEmail / PullDownReferralAgencyTextMsgAddress - added locally, PENDING approval. | FIXED (columns pending) |
| cmdTSHistory | frmEmployeeTimesheethistory + history subform: blank row = nothing, Edit + pass code for the mobile phone, carrier / smart phone, BuildTextMsgAddress, Last 8 / All Weeks, Hours Note rule. Needs tblEmployee.EmCellCarrierID and tblPullDownCellCarriers - added locally, PENDING approval. | FIXED (columns pending) |
| cmdOfficeStaffNotes | Not built: the form includes a health-insurance cost calculator (OpenHealthInsuranceCalculator) and needs tblOfficeStaffNotes and the WCC rates holding queries. | EXTERNAL / SCHEMA |

## Round 12 (2026-12-09) - Ray approved the four round-11 items; remaining blockers investigated

Approval recorded in this-week-schema-approval.md (Decisions recorded): tblPullDownReferralAgencies.PullDownReferralAgencyEmail,
PullDownReferralAgencyTextMsgAddress, tblEmployee.EmCellCarrierID, tblPullDownCellCarriers.

Investigated: every remaining form, its VBA, the table definitions (local vs linked) and the front end's LOCAL tables. Found:
tblPullDownTrackingReportsLocal (177 rows, the front end's local copy of the menu table - read; menus 2/3/5/6/8 only, the
accounting menus with account names were not copied), tblPullDownWCCLocal (65 rows). SettingsFE holds a saved SQL password field:
its rows were NOT read. The "Important Notice" in the directions e-mails is a public internet image (basGlobal
gstrImportantNoticePath), not an office file. frmHealthInsuranceCalculator reads only the company's plan price list
(tblPullDownHealthInsurancePolicies) - no employee data - but it is health-plan data, so it needs Ray's decision.

| Control | Original Access behaviour | Result |
|---|---|---|
| cboSearch / cboReports / cboJobApplication / cboAdmin / cboReports2 | Item lists from tblPullDownTrackingReports (MenuID, Active, Sort); Select Case items, Case Else = Eval(function). The website lists were guesses (Job Application and Admin were wrong). | FIXED (table pending approval) |
| cboCustomerSelectDropDown | FillCustomerSelectDropDown lists every customer with ProfileType 1 and Show In Tracking, with Customer / Payroll Company / Status columns. The website listed only customers with assignments this week, single column. | FIXED (2 columns pending approval) |
| cmdResetCustomerSelectDropDown | Rebuilds that list, empties combos and sheet. | FIXED |
| txtConcurrentOfficeStaff | tblConcurrentOfficeStaff register / list / delete. The website endpoint failed on every call (no database session) so the box never showed; it also used a web-only table. | FIXED (table pending approval) |
| cmdSendDirections | Checks, frmTrackingDirectionsRates, e-mail + text per X employee, sent flags, contact history row. | BUILT (EmployeeContactTitleID pending approval) |
| cmdEmailDirectionsSalesmen | First sheet employee's directions to each X salesman with an e-mail. | BUILT |
| cmdTrackingExportImportHours | Import of 'Tracking Hours Import.xlsx': lock check, problems query, Import?, hours + colour flag, recalculation. | BUILT (upload replaces the office path) |
| cmdImportToUpdateHunter | Import wizard updating tblCustomer.HunterID. | BUILT - partial: the required-field list lives in a linked table not read |
| cmdShortcuts | frmShortcuts from tblShortcuts. | BUILT (table pending approval; office rows not read) |

Tests: backend 383/383 (8 new in test_this_week_round12.py); browser pass 12 35/35; all earlier suites pass. Two earlier
checks (pass 9 and audit_silent, Next customer) were corrected: Access's SetCustomerID steps through this week's
tracking customers, which is no longer the same list as the drop-down. test_tracking_screen now takes a customer with rows
from the assigned list for the same reason.

## Round 13 (2026-12-09) - Ray approved the six round-12 items; Help, Referral Invoices, kickbacks, Email Invoice, Quick Search, Office Staff Notes, Wcc Rates

Approval recorded (Decisions recorded): tblPullDownTrackingReports, tblConcurrentOfficeStaff, tblShortcuts, tblCustomer.CustomerProfileTypeID,
CustomerShowInTracking, tblEmployeeContacts.EmployeeContactTitleID. The demo no longer invents shortcuts (Ray: no sample shortcuts); the
invented help texts of every sub-window were replaced by =OpenHelpTopics("<the form's key>") as in Access.

| Control | Result |
|---|---|
| cmdHelp (+ every window's Help) | BUILT - frmHelpTopics with search, edit, save, up / down / delete, print, admin filter |
| cmdShortcuts | FIXED - no invented rows; "There are no shortcuts for this screen." until the office rows are read |
| cmdReferralAgenciesInvoiceReport | BUILT - refresh on open, View Invoice (rptReferralAgencyInvoice), Email All Invoices |
| cmdCustContactKickbacks / cmdEmployeeEmailKickbacks / cmdEmployeeTextKickbacks | BUILT - Create / Browse / Check / apply / Reset / Close as in the VBA |
| cmdEmailInvoice | BUILT, partial - Access shows each Outlook message before sending; timesheet attachments are office files |
| cmdEmplQuickSearch | BUILT - both per-user permission mechanisms, Fill Last Customer, views |
| cmdOfficeStaffNotes | BUILT, partial - the Health Insurance Calculator dialog needs Ray's decision on the health-plan price table |
| cmdWccRates | BUILT - grid save with the audit, Hide propagation, Auto Fill, Delete Rate, notes, views |
| cmdImportToUpdateHunter | unchanged partial - the real required-field list needs the linked tblCustomerImportUpdateFields rows (authorization) |
| cmdEmailTemplates | not built this round (see the blockers document) |

Tests: backend 395 (12 new in test_this_week_round13.py; test_lookups now counts 16 features, the kickback tests use their own employees);
browser pass 13 29/29 and every earlier suite (pass 12 and the parity suite updated: the shortcuts are no longer invented and Office Staff
Notes now opens). Schema 79 tables / 873 columns.

## Round 14 (2026-12-09) - partial controls, Email Templates, per-user customers, latest-assignment fields

No approval was assumed: every new table and column is listed separately in this-week-approval-list-round14.md.

| Control | Result |
|---|---|
| cmdEmailInvoice | FIXED - each Outlook message opens for review and is sent only with Send (DisplayMessage:=True); still partial: timesheet attachments are office files |
| cmdOfficeStaffNotes | BUILT - the Health Insurance Calculator (company plan prices only; no employee health data) |
| cmdImportToUpdateHunter | FIXED - the field rules come from tblCustomerImportUpdateFields (no assumed fields) |
| cmdEmailTemplates | BUILT, partial - editor, list, field picker, inserts, pictures, address, preview; newsletter Build needs the office HTML files |
| cboCustomerSelectDropDown / cmdCustomerMenu | BUILT - the per-user rules and the Customer Setup / Job App Status popups |
| cboProjectSelectDropDown | FIXED - DoNotShowInTracking jobs need the 'All Jobs in Tracking' feature |
| cmdNewAssignment / cmdTransferEmployee / cmdDelete (+ Add / Delete Future, Copy Forward) | FIXED - SetEmployeeMaxFields as in basMcLabor |

Corrections to the round-14 specs found while building: tblTracking's name snapshot columns (EmFirstName, CustomerBusName, SiteName,
EmMiddle) are not on the website, so Job App Status reads the names from tblEmployee / tblCustomer / tblProject; tblContractWithPermissions
is rebuilt by frmLogin from tblFeature, so it is not requested.

Tests: backend 404 passed, 0 failed (9 new tests in test_this_week_round14.py, the round-12 Hunter test on test-only field rows, updated pins); browser pass 14 35/35; pass 13 29/29, pass 12 33/33, parity 45/45, pass 3 25/25, pass 4 20/20, pass 5 22/22, pass 6 27/27, pass 7 30/30, pass 8 13/13, pass 9 30/30, pass 10 37/37, pass 11 13/13, views 23/23, audit_silent 8/8, Last Week 24/24, Next Week 24/24, Employee Search 31/31, columns 81 keys 0 mismatches, audit_db 38/38 (pass 5, 10 and 11 each had one timing failure in the long sequential run and pass when rerun alone). Schema 84 tables / 947 columns.
