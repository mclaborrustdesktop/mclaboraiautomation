# This Week - blocked and partial controls: exact dependencies (2026-12-09)

From the Access export (frmTrackingEdit VBA, bas* modules, saved queries) and the SQL Server column list. MIR = in the website
mirror; SQL = in SQL Server, not mirrored; LOCAL = front-end table only; NF = object not in the export.

## A. Buildable now (mirrored data / exported objects)

| Control(s) | What it needs | Notes |
|---|---|---|
| sfrTrackingEditCustomerNote | tblCustomer.CustomerNote (MIR), the customer itself (not the flagship) | locked text |
| Salesmen list, Select All / Clear All, txtSendAsTextSalesmen + cmdSendAsTextSalesmen | tblPullDownSalesman (MIR incl. TextMsgAddress) | subject `F Last: <customer 7>`; "Text Directions Failed" messages |
| cmdTextDirectionsSalesmen, cmdTextVerifyOnJob | tblProject, tblCustomerForeman, tblPullDownStateCities, tblPullDownStates, tblEmployee.TextMsgAddress (MIR) + SMTP | text bodies documented in the VBA |
| cmdView/Print/SendDirections, cmdEmailDirectionsSalesmen | rptJobDirections layout (exported) - record source `qryJobDirections` **NF**; employee contact history uses tblEmployeeContacts.EmployeeContactTitleID (SQL); customer mailing address columns (SQL) | needs `qryJobDirections` exported for exact fields |
| cmdViewFutureCalls / cmdEmailFutureCalls | rptFutureCallReport layout; tblCustomer.FutureCall / SalesmanID (MIR); `qryFutureCallReport` **NF** | |
| cmdEmailInvoice | as Invoices Sent (built) + "Reason for change"; InvoiceSentTake / Paid / tblCustomerInvoicePayments (SQL) for "Take n" and open balance | |
| cmdEditSalesmanReport | frmEditSalesmanReport (exported), MIR columns; subform `frmEditSalesmanReportHolding` **NF** | |
| cmdTSHistory | tblTracking history (MIR); EmCellCarrierID + tblPullDownCellCarriers (SQL); subform **NF** | |
| cmdOfficeStaffNotes | margin calculators: MIR; notes: tblOfficeStaffNotes (SQL) | |
| cmdOpenContract / W9 / WC / GL | flagship + suffix + 0/2/6 rule (now in the header); the files themselves must be uploaded per customer **and suffix** | |
| cboSearch hidden items, cboAdmin Compare Tracking Weeks / Weekly Customer Margin | tblFeature "Tracking <Search>" permissions (MIR); `qryCompareCompanyTrackingWeeks_*` **NF**; clusters: tblClusters (SQL) | |

## B. Needs schema approval (exact columns)

| Control(s) | Columns / tables | Sensitivity |
|---|---|---|
| Per-user customer list / read-only customers (cboCustomerSelectDropDown, Reset) | tblPullDownSalesman.PullDownSalesmanSeeCustomersID; tblPullDownSalesmanSeeOtherSalesmen (PullDownSalesmanID, PullDownSalesmanOtherID, ...Active); tblContractWithPermissions (OfficeStaffID, ContractWith_PayrollCoID); tblCustomer.CustomerShowInTracking, CustomerProfileTypeID | access control |
| Referral agencies tab (select, send as text, text directions, invoices sent) | tblPullDownReferralAgencies.PullDownReferralAgencyEmail, PullDownReferralAgencyTextMsgAddress; tblReferralAgencyWeeks | third-party contacts |
| lblHealthIns | tblEmployeeHealthInsurance (EmployeeID, EmployeeHealthInsuranceDate), tblEmployee.HealthInsuranceTurnOffAlarm, MaxWeekEndingDate; `qryEmployeeHealthInsurance_EmployeeIDMaxDate` NF | **health** - server-side boolean only, needs explicit approval |
| Menu combos (cboSearch / cboReports / cboReports2 / cboJobApplication / cboAdmin) | tblPullDownTrackingReports (7 columns) | none |
| cmdWCCPayrollSalesReportByCustomer | tblPayrollAdjustments.EmployeeAdjustmentID; tblEmployeeAdjustments; tblEmployee.EmMailStateCityID; tblPayrollCoOnSitePermissions | payroll |
| cmdWccRates | tblWccRates.WccRateHide; SettingsBE.WccRatesNotes; write-back | rates |
| cboAdmin items | Payroll Exclusions (tblPayrollExclusions); Newsletter (tblNewsletterContacts*, tblEmailTemplates); UI Report (tblUnemploymentRequests*); Sick / Vacation Hours (tblEmployeeSickHours, tblEmployeeVacationHours - the query reads **EmDOB**, excluded) | payroll / PII |
| cboReports NOC / NOI / Seamus / Report Menu | tblProjectOwners, tblPullDownRegMailResponses, tblPullDownStatusOfNOC, tblPullDownLegalStatusLocal, tblPullDownEmails; frmReports work tables | legal |
| cmdEmailTemplates | tblEmailTemplates, tblEmailTemplateReports + office image folder | |
| cmdCustomerMenu | tblCustomer.CustomerIsSetUp, tblContractWithPermissions; tblCustomerSetUp (NF in SQL) | |
| cboReports2 Available Manpower | tblEmployee.MaxWeekEndingDate, PostEmployeeAsAvailableUserName/Timestamp, tblEmployeeB.EmployeeCar | |

## C. External (office files, office-only objects, authorization)

| Control(s) | Exactly what is needed |
|---|---|
| cmdRefreshHL | An office-side scan of `<RootFolder>\<CustomerFolder>\00 Sales Contract[ <suffix>]`, `\00 W-9`, `\00 Inc GL[...]`, `\00 Inc WC[...]` (first file / first *.PDF) and write-back of tblCustomer.HLink*<suffix> |
| Contract / W-9 / WC / GL files | Upload per customer and payroll-company suffix (the document store has one slot per kind today) |
| cmdHLinkTimesheetBrowse | `<RootFolder>\00 Time Sheets` files -> a browser upload + a CV document kind; write approval |
| cmdTrackingExportImportHours | `<RootFolder>\00 Reports\Mobile App Reports\Tracking Hours Import.xlsx` (or an upload), the two update queries (NF), write-back |
| 8 import buttons + 3 kickback buttons | Template files `<RootFolder>\00 Templates\<name> Template.xlsx`, LOCAL staging tables, write-back to tblEmployee / tblEmployeeB / tblCustomer (employee PII) |
| txtEmLastName double-click | tblEmployee.EmployeeFolder (SQL) + `<EmployeeFolder>\09 Employee Face Sheet.xlsx` (upload as a face-sheet kind); PII |
| cmdShortcuts / cmdHelp | frmShortcuts / frmHelpTopics not exported; tblShortcuts / tblHelpTopics (SQL); opens arbitrary Access objects (no web equivalent) |
| cmdEmplQuickSearch | frmEmployeeQuickSearch - not in the export (export it from the private copy) |
| cboAdmin Accident Report | tblProjectAccidentReports (56 columns) incl. SSN / DOB / dependants / medical - data-owner authorization |
| Objects to export from the private copy | qryJobDirections, qryFutureCallReport, qryCompareCompanyTrackingWeeks_*, qryEmployeeHealthInsurance_EmployeeIDMaxDate, qryWccRatesHolding_Append, qryTrackingDirectionsRatesHolding_Append, the hours-import update queries, qryTrackingExportEmployees/Customers/Projects/Tracking; forms frmEmployeeTimesheetHistoryTracking, frmEditSalesmanReportHolding, frmEmployeeQuickSearch, frmShortcuts, frmHelpTopics |

## Round 10 status (2026-12-09, later)

Matrix (336): IV 197, IN 0, PA 0, BX 48, HO 91. Implemented this round from section A: Future Calls (view / e-mail), salesman Send as Text,
Text Verify on Job, Text Directions (salesmen), View / Print Directions; plus the Employee Menu, Customer Menu, the 4-sheet TrackingExport
and the Ready to Invoice subform. Objects exported this round from the private copy: qryTrackingExport* (+ tables), qryJobDirections*,
qryFutureCallReport, qryCompareCompanyTrackingWeeks_*, qryWeeklyCustomerMarginReport*, qryWccRatesHolding_*, the hours-import queries,
frmEmployeeMenuSearch(+Holding), frmEmployeeQuickSearch(+Holding), frmEmployeeTimesheetHistoryTracking, frmEditSalesmanReportHolding,
frmShortcuts, frmHelpTopics. tblPullDownTrackingReports turned out to be a linked SQL table, so its rows were not read.

### Every remaining blocked control and exactly what it needs

| Control | Page | What is still needed |
|---|---|---|
| cmdRefreshHL | pagJobInfo | Hyperlinks refresh - office drive paths |
| cmdOpenContract | pagJobInfo | Exact messages ('Open Contract Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdOpenW9 | pagJobInfo | Exact messages ('Open W-9 Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdOpenWC | pagJobInfo | Exact messages ('Open WC Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdOpenGL | pagJobInfo | Exact messages ('Open GL Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdSendDirections | pagEmployees | Needs the office 'Important Notice' file stitched into each e-mail (gstrImportantNoticePath), tblEmployeeContacts.EmployeeContactTitleID for the contact-history row, and frmTrackingDirectionsRates; report body is built |
| cmdEmailDirectionsSalesmen | pagSalesmen | Same report as View Directions (built); each e-mail also stitches the office 'Important Notice' file (gstrImportantNoticePath) - that file is needed |
| cmdWccRates | pagSAdmin | frmWccRatesEdit / frmEmailTemplates / frmEditSalesmanReport over office tables |
| cmdImportEmployees | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportEmployeeCarriers | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportEmployeeNewAddresses | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers3CNew | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers2C | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers3C | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportToUpdateHunter | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdEmailTemplates | pagSAdmin | frmWccRatesEdit / frmEmailTemplates / frmEditSalesmanReport over office tables |
| cmdEditSalesmanReport | pagSAdmin | frmWccRatesEdit / frmEmailTemplates / frmEditSalesmanReport over office tables |
| cmdCustContactKickbacks | pagSAdmin | Kickback processing reads the office mailbox bounce lists |
| cmdEmployeeEmailKickbacks | pagSAdmin | Kickback processing reads the office mailbox bounce lists |
| cmdEmployeeTextKickbacks | pagSAdmin | Kickback processing reads the office mailbox bounce lists |
| cmdTrackingExportImportHours | pagAdmin | Import Hours from office Excel timesheets |
| cmdEmailInvoice | pagInvoice | QuickBooks invoice files + SMTP |
| cmdReferralAgenciesInvoiceReport | pagReferralAgencies | frmReferralAgencyInvoicesSent over tblReferralAgencyWeeks (not mirrored - schema approval) |
| cmdTextDirectionsReferralAgencies | pagReferralAgencies | Job directions report + map files on the office drives (and SMTP for sending) |
| txtSendAsTextReferralAgencies | pagReferralAgencies | Referral-agency contact list + text addresses - office tables |
| cmdSendAsTextReferralAgencies | pagReferralAgencies | Referral-agency contact list + text addresses - office tables |
| sfrTrackingEditReferralAgencies | pagReferralAgencies | Agency list from tblPullDownReferralAgencies with text addresses (PullDownReferralAgencyEmail / TextMsgAddress not mirrored - schema approval) |
| cmdSelectAllReferralAgencies | pagReferralAgencies | Referral-agency contact list + text addresses - office tables |
| cmdClearAllReferralAgencies | pagReferralAgencies | Referral-agency contact list + text addresses - office tables |
| cboCustomerSelectDropDown |  | Filters the sheet; flagship header; per-user list and read-only customers need tblContractWithPermissions, PullDownSalesmanSeeCustomersID, tblPullDownSalesmanSeeOtherSalesmen, tblCustomer.CustomerShowInTracking / CustomerProfileTypeID (schema approval) |
| cmdHLinkTimesheetBrowse |  | Picks a file path on the office drives; timesheets reach the website via tools/office-docs uploads |
| cmdCustomerMenu |  | frmCustomerMenu built and verified (six-across grid, CustColorFlag colours, Percent margin, All Hours In X, payroll initials, placeholders, All Placeholders, counts for Contract With 4/8, Refresh from Tracking, Reset Customer Colors with pass code, click = OpenTracking) - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the per-user filters need tblContractWithPermissions, tblPullDownSalesman.PullDownSalesmanSeeCustomersID, tblPullDownSalesmanSeeOtherSalesmen; the Customer Setup popup needs tblCustomer.CustomerIsSetUp + the qryCustomerSetUp* queries; Job App Status subform not exported |
| cmdOfficeStaffNotes |  | frmOfficeStaffNotes - office staff notes table not in the approved sync |
| cboSearch |  | 'Employees in Tracking' now opens the Employee Menu (verified); the item list is table data in tblPullDownTrackingReports (linked SQL table, not mirrored) + tblFeature 'Tracking <Search>' permissions; Deleted needs its pass code (item not listed) |
| cboReports |  | Job Orders Report opens the website report; NOC / NOI / Report Menu / Seamus need office report objects and tblPullDownTrackingReports (linked SQL, not mirrored) |
| cboJobApplication |  | Compare Tracking Weeks - office tables |
| cmdTSHistory |  | frmEmployeeTimesheethistory - office timesheet files/history tables |
| lblHealthIns |  | qryEmployeeHealthInsuranceAlarm needs tblEmployeeHealthInsurance (not approved) - shown in its no-alarm state |
| cboAdmin |  | All 8 items (Accident Report, Compare Tracking Weeks, Newsletter, Payroll Exclusions, Sick/Vacation/UI reports, Weekly Customer Margin) need office tables not in the mirror |
| cmdEmplQuickSearch |  | frmEmployeeQuickSearch exported this round; it needs tblEmployee.MaxTrackingID, tblEmployee.MaxWeekEndingDate, tblPayrollCoOnSitePermissions (qryPullDownPayrollCoOnSite_Permissions) and tblPullDownEmployeeProfileTypes (schema approval) |
| cmdShortcuts |  | Office help topics / shortcuts form |
| cmdHelp |  | Office help topics / shortcuts form |
| cmdResetCustomerSelectDropDown |  | Combos Null, sheet emptied, header kept (pass-9); the list rebuild needs the same permission tables / CustomerShowInTracking / CustomerProfileTypeID (schema approval) |
| txtConcurrentOfficeStaff |  | 'Users: ' / 'No other users' with FeaturePermission (pass-9); office Access users are in tblConcurrentOfficeStaff (not mirrored) - web and office users cannot see each other until it is approved |
| cmdWCCPayrollSalesReportByCustomer |  | frmWCCPayrollReportByCustomerSearch over payroll tables not in the mirror |
| cboReports2 |  | '<Reports 2>' placeholder, PassCode before Available Manpower / Job Orders with the exact two MsgBoxes - pass-10 browser (tw_pass10_browser.py); the list itself is tblPullDownTrackingReports data (not mirrored) |
| txtEmLastName |  | Double-click opens the employee FACE SHEET from the office employee folder (EmployeeFolder path) |

New columns added locally this round (pending approval, in this-week-schema-approval.md): tblCustomer.MailAddress,
tblCustomerForeman.CustomerForemanEmail. Health data stays excluded: Refresh does not write tblTracking.HealthInsuranceDesc.

## Round 11 status (2026-12-09)

Matrix (336): IV 205, IN 0, PA 0, BX 40, HO 91. Built this round: Compare Tracking Weeks (cboAdmin item), Edit Salesman Report,
the Referral Agencies tab (list, Select All / Clear All, Send as Text, Text Directions) and TS History.
Columns added locally and PENDING Ray's approval: tblPullDownReferralAgencies.PullDownReferralAgencyEmail,
PullDownReferralAgencyTextMsgAddress; tblEmployee.EmCellCarrierID; the table tblPullDownCellCarriers (7 columns). Schema now 64 / 701.
Important: these must be approved (granted) before any deployment, otherwise the production read of those tables fails.

### The 40 remaining blocked controls

| Control | Page | What is still needed |
|---|---|---|
| cmdRefreshHL | pagJobInfo | Hyperlinks refresh - office drive paths |
| cmdOpenContract | pagJobInfo | Exact messages ('Open Contract Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdOpenW9 | pagJobInfo | Exact messages ('Open W-9 Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdOpenWC | pagJobInfo | Exact messages ('Open WC Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdOpenGL | pagJobInfo | Exact messages ('Open GL Failed' titles, 'The file is missing or the Hyperlinks button needs to be clicked.'), header-link check, the flagship + payroll-company-suffix key - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the office files themselves must be uploaded per customer and suffix (tools/office-docs kinds w9-IPG, contract-T_R ...) |
| cmdSendDirections | pagEmployees | Needs the office 'Important Notice' file stitched into each e-mail (gstrImportantNoticePath), tblEmployeeContacts.EmployeeContactTitleID for the contact-history row, and frmTrackingDirectionsRates; report body is built |
| cmdEmailDirectionsSalesmen | pagSalesmen | Same report as View Directions (built); each e-mail also stitches the office 'Important Notice' file (gstrImportantNoticePath) - that file is needed |
| cmdWccRates | pagSAdmin | frmWccRatesEdit / frmEmailTemplates / frmEditSalesmanReport over office tables |
| cmdImportEmployees | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportEmployeeCarriers | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportEmployeeNewAddresses | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers3CNew | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers2C | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportCustomers3C | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdImportToUpdateHunter | pagSAdmin | Excel import processes over office files (frm*ImportProcess) - need an upload+import design |
| cmdEmailTemplates | pagSAdmin | frmWccRatesEdit / frmEmailTemplates / frmEditSalesmanReport over office tables |
| cmdCustContactKickbacks | pagSAdmin | Kickback processing reads the office mailbox bounce lists |
| cmdEmployeeEmailKickbacks | pagSAdmin | Kickback processing reads the office mailbox bounce lists |
| cmdEmployeeTextKickbacks | pagSAdmin | Kickback processing reads the office mailbox bounce lists |
| cmdTrackingExportImportHours | pagAdmin | Import Hours from office Excel timesheets |
| cmdEmailInvoice | pagInvoice | QuickBooks invoice files + SMTP |
| cmdReferralAgenciesInvoiceReport | pagReferralAgencies | frmReferralAgencyInvoicesSent over tblReferralAgencyWeeks (not mirrored - schema approval) |
| cboCustomerSelectDropDown |  | Filters the sheet; flagship header; per-user list and read-only customers need tblContractWithPermissions, PullDownSalesmanSeeCustomersID, tblPullDownSalesmanSeeOtherSalesmen, tblCustomer.CustomerShowInTracking / CustomerProfileTypeID (schema approval) |
| cmdHLinkTimesheetBrowse |  | Picks a file path on the office drives; timesheets reach the website via tools/office-docs uploads |
| cmdCustomerMenu |  | frmCustomerMenu built and verified (six-across grid, CustColorFlag colours, Percent margin, All Hours In X, payroll initials, placeholders, All Placeholders, counts for Contract With 4/8, Refresh from Tracking, Reset Customer Colors with pass code, click = OpenTracking) - backend test_this_week_round10*.py - pass-10 browser (tw_pass10_browser.py). Blocked: the per-user filters need tblContractWithPermissions, tblPullDownSalesman.PullDownSalesmanSeeCustomersID, tblPullDownSalesmanSeeOtherSalesmen; the Customer Setup popup needs tblCustomer.CustomerIsSetUp + the qryCustomerSetUp* queries; Job App Status subform not exported |
| cmdOfficeStaffNotes |  | frmOfficeStaffNotes - office staff notes table not in the approved sync |
| cboSearch |  | 'Employees in Tracking' now opens the Employee Menu (verified); the item list is table data in tblPullDownTrackingReports (linked SQL table, not mirrored) + tblFeature 'Tracking <Search>' permissions; Deleted needs its pass code (item not listed) |
| cboReports |  | Job Orders Report opens the website report; NOC / NOI / Report Menu / Seamus need office report objects and tblPullDownTrackingReports (linked SQL, not mirrored) |
| cboJobApplication |  | Compare Tracking Weeks - office tables |
| lblHealthIns |  | qryEmployeeHealthInsuranceAlarm needs tblEmployeeHealthInsurance (not approved) - shown in its no-alarm state |
| cboAdmin |  | 'Compare Tracking Weeks' = FillCompareCompanyTrackingWeeks + rptCompareCompanyTrackingWeeks (verified - backend test_this_week_round11.py - pass-11 browser (tw_pass11_browser.py)); Accident Report (SSN / DOB / medical - data-owner authorization), Newsletter, Payroll Exclusions, Sick / Vacation (reads EmDOB), UI Report and Weekly Customer Margin (tblClusters) need office tables; the list itself is tblPullDownTrackingReports |
| cmdEmplQuickSearch |  | frmEmployeeQuickSearch exported this round; it needs tblEmployee.MaxTrackingID, tblEmployee.MaxWeekEndingDate, tblPayrollCoOnSitePermissions (qryPullDownPayrollCoOnSite_Permissions) and tblPullDownEmployeeProfileTypes (schema approval) |
| cmdShortcuts |  | Office help topics / shortcuts form |
| cmdHelp |  | Office help topics / shortcuts form |
| cmdResetCustomerSelectDropDown |  | Combos Null, sheet emptied, header kept (pass-9); the list rebuild needs the same permission tables / CustomerShowInTracking / CustomerProfileTypeID (schema approval) |
| txtConcurrentOfficeStaff |  | 'Users: ' / 'No other users' with FeaturePermission (pass-9); office Access users are in tblConcurrentOfficeStaff (not mirrored) - web and office users cannot see each other until it is approved |
| cmdWCCPayrollSalesReportByCustomer |  | frmWCCPayrollReportByCustomerSearch over payroll tables not in the mirror |
| cboReports2 |  | '<Reports 2>' placeholder, PassCode before Available Manpower / Job Orders with the exact two MsgBoxes - pass-10 browser (tw_pass10_browser.py); the list itself is tblPullDownTrackingReports data (not mirrored) |
| txtEmLastName |  | Double-click opens the employee FACE SHEET from the office employee folder (EmployeeFolder path) |

## Round 12 status (2026-12-09)

Matrix (336): IV 217, PA 1, IN 0, BX 27, HO 91. Schema 67 tables / 724 columns.
PENDING Ray's approval (local only, must be approved before any deployment): tblPullDownTrackingReports (7 columns),
tblConcurrentOfficeStaff (6), tblShortcuts (7), tblCustomer.CustomerProfileTypeID, tblCustomer.CustomerShowInTracking,
tblEmployeeContacts.EmployeeContactTitleID.

### Partial (1)

| Control | Gap |
|---|---|
| cmdImportToUpdateHunter | The 'Missing <field>' required list is in the linked table tblCustomerImportUpdateFields (rows not read); rebuilt with Customer ID required. |

### The 27 remaining blocked controls

A. Can be built next once Ray approves the tables / columns (no office files needed):

| Control | Needs |
|---|---|
| cmdHelp | tblHelpTopics (7 columns). Step by Step documents are office files (optional); rptHelpTopics / frmHelpTopicTitlesHolding exports |
| cmdReferralAgenciesInvoiceReport | tblReferralAgencyWeeks (9) + 8 tblPullDownReferralAgencies address / print-name columns (PullDownReferralAgencyBankName stays excluded); rptReferralAgencyInvoice is now exported. Opening the screen writes tblReferralAgencyWeeks (write-back) |
| cmdCustContactKickbacks | tblCustomerContactEmailAddressKickbacks + CustomerContactKickback, CustomerContactKickbackTimes; the bounce list is an uploaded Excel file |
| cmdEmployeeEmailKickbacks | tblEmployeeContactEmailAddressKickbacks + EmployeeContactEmailKickbackNotes / Count (+ EmployeeContactTitleID, pending) |
| cmdEmployeeTextKickbacks | tblEmployeeContactTextMsgAddressKickbacks (11) + EmployeeContactCellCarrierID, TextMsg kickback notes / count |
| cmdEmailInvoice | tblCustomerWeeks.InvoiceSentTake, Paid; tblCustomerInvoicePayments; timesheet attachments are office files (already reported as missing, like Access) |
| cmdEmplQuickSearch | tblEmployee.MaxTrackingID, MaxWeekEndingDate, EmployeeFolder; tblEmployeePayrollCoOnSite max / payroll-info columns; tblPayrollCoOnSitePermissions, tblPullDownEmployeeProfileTypes. Per-user payroll-company filters cannot apply under the one shared login |
| cmdOfficeStaffNotes | tblOfficeStaffNotes (8). Its Health Insurance Calculator dialog reads tblPullDownHealthInsurancePolicies (company plan prices, no employee data) - Ray's decision whether that health-plan table may be used |
| cmdEmailTemplates | tblEmailTemplates (34), tblEmailTemplateReports (12); qryEmailTemplates_* and 3 subform exports; signature / logo images are office files |
| cmdWccRates | tblWccRates +23 columns, tblWccRatesAudit (35), tblPullDownResearch, SettingsBE.WccRatesNotes / WCCRatesFilePath; frmWccRatesHolding + qryWccRatesHolding_Append exports; edits are write-back |

B. Need office files (the function is built or buildable; the files themselves must be uploaded):

| Control | Office files |
|---|---|
| cmdOpenContract, cmdOpenW9, cmdOpenWC, cmdOpenGL | Built and verified (round 10); the contract / W-9 / WC / GL documents per customer and payroll-company suffix must be uploaded (tools/office-docs) |
| cmdRefreshHL, cmdHLinkTimesheetBrowse | The timesheet files on the office drive (HLinkTimesheet paths) |
| cmdImportEmployeeCarriers | 2 tblEmployeeContacts columns (carrier, title) + the template headers; the linked tblEmployeeImportCarriersFields rows for exact required-field messages |
| cmdImportEmployeeNewAddresses | 6 tblEmployee mailing-address columns; linked tblEmployeeImportNewAddressesFields rows |
| cmdImportEmployees | 6 tblEmployee columns, tblEmployeeB as a full model, 2 contact columns, tblPullDownHowReferred; linked tblEmployeeImportFields rows |
| cmdImportCustomers | ~17 tblCustomer columns, CustomerContactSort, tblPullDownWhereCustomerFound; the missing query qryCustomerContacts_NextCustomerContactSort; linked tblCustomerImportFields rows |
| cmdImportCustomers2C, cmdImportCustomers3C, cmdImportCustomers3CNew | The linked tblCustomerImport2C/3C/3CNewFields rows or the office template files (the Excel column names are not known); 3C [NR] also tblCustomerPermits |
| txtEmLastName | The employee FACE SHEET in the office employee folder (EmployeeFolder) - may contain sensitive data; needs Ray's authorization |
| cmdWCCPayrollSalesReportByCustomer | Payroll tables (tblEmployeeAdjustments, payroll adjustment links), the local tblUpdateLogic / tblUpdateLogicControls rows and several subform / module exports - pay data, needs Ray's authorization |

C. Decided by Ray's rules (not implementable as asked):

| Control | Reason |
|---|---|
| lblHealthIns | qryEmployeeHealthInsuranceAlarm reads employee health insurance - excluded (shown in its no-alarm state) |
| cmdCustomerMenu | Built and verified except the per-user filters (tblContractWithPermissions, SeeCustomers) - the one shared login cannot carry per-user rules, and no new login is allowed; also the Customer Setup popup needs CustomerIsSetUp + queries |

Menu items that open forms of OTHER modules (outside This Week; the combo says so): Search - Current Jobs (website Jobs page),
Phone Number Search; Reports - Accounts Receivable (website page), Active Customers, Seamus QB, Manpower / Invoices / Verify Hours
Contact, NOC, NOI, Report Menu, Seamus Lien Summary, Check Weekly Rates, Employee Bonus Expense, Attendance, Sick Hours, Copy to Per
Diem, Invoices / Margin by Week, OSHA Link Sent, Schooling, Tools, 401(k), Insurance Certificate Request, Employee Review, Job Address
and WCC Changes, WCC On Site, Directions, Multiple Jobs per Employee; Job Application - Web App MLS / HSG, Datapay App (New Employee MLS
and New SUB open the website's new employee); Admin - every item except Compare Tracking Weeks (Accident Report and the Health Ins
items hold excluded data); Reports 2 - Placeholders / Referral Agencies / Assignments (frmTrackingReportSearch).

## Round 13 status (2026-12-09)

Matrix (336): IV 224, PA 3, IN 0, BX 18, HO 91. Schema 79 tables / 873 columns; the 19 sensitive columns stay excluded.

### New database items - source and purpose (PENDING Ray's approval; all exist in the office SQL database)

| Item | Office source (Access) | Used by |
|---|---|---|
| tblHelpTopics (7) | frmHelpTopics / frmHelpTopicTitlesHolding | Help on every This Week window (read; written when staff edit topics) |
| tblReferralAgencyWeeks (9) + tblPullDownReferralAgencies Street / City / StateID / Zip / Phone / PrintName / PositionAtCompany / InvoiceNote | frmReferralAgencyInvoicesSent, ReferralAgencyWeeks_Refresh, rptReferralAgencyInvoice | Referral Agencies tab Invoice Report (BankName stays excluded) |
| tblCustomerContactEmailAddressKickbacks (5) + tblCustomerContacts.CustomerContactKickback / KickbackTimes | frmCustomerContactEmailAddressKickbacksProcess | Cust Contact Kickbacks |
| tblEmployeeContactEmailAddressKickbacks (5) + tblEmployeeContacts EmailKickbackNotes / EmailKickbackCount | frmEmployeeContactEmailAddressKickbacksProcess | Employee Email Kickbacks |
| tblEmployeeContactTextMsgAddressKickbacks (11) + tblEmployeeContacts CellCarrierID / TextMsgAddressKickbackNotes / Count | frmEmployeeContactTextMsgAddressKickbacksProcess | Employee Text Kickbacks |
| tblCustomerInvoicePayments (3) + tblCustomerWeeks InvoiceSentTake / Paid | cmdEmailInvoice, CalcOpenBalance | Email Invoice |
| tblPayrollCoOnSitePermissions (3), tblPullDownEmployeeProfileTypes (4), tblEmployee MaxTrackingID / MaxWeekEndingDate / EmployeeFolder, tblEmployeePayrollCoOnSite JobApplicationDate / MaxWeekEndingDate / MaxTrackingID / PayrollInfoSent UserName / Timestamp / Notes | frmEmployeeQuickSearch (+ subforms) | Employee Quick Search (the health-insurance columns of tblEmployeePayrollCoOnSite stay excluded) |
| tblOfficeStaffNotes (8) | frmOfficeStaffNotes | Office Staff Notes |
| tblWccRates 23 columns, tblWccRatesAudit (35), tblPullDownResearch (7), SettingsBE (ONLY SettingsBEID, WccRatesNotes, WCCRatesFilePath) | frmWccRatesEdit, frmWccRatesHolding, basAudit | Wcc Rates (the other SettingsBE columns - logins, passwords - stay unmapped) |

### Needs Ray's authorization

| Item | Why |
|---|---|
| Read the office rows of tblShortcuts, tblHelpTopics and the 8 import field tables (tblCustomerImportUpdateFields, tblEmployeeImportFields, tblEmployeeImportCarriersFields, tblEmployeeImportNewAddressesFields, tblCustomerImportFields, tblCustomerImport2CFields, tblCustomerImport3CFields, tblCustomerImport3CNewFields) | They are linked SQL tables (not in the Access front end). Without new SQL read access the real shortcut list, the help topics and the import required-field lists (Import to Update Hunter's actual requirements) cannot be read. Non-sensitive configuration rows. |
| tblPullDownHealthInsurancePolicies (company plan prices, no employee data) | Office Staff Notes' Health Insurance Calculator dialog |
| The employee face sheet (txtEmLastName double-click; Quick Search last-name double-click) | Office folder file that may hold sensitive data |
| WCC Payroll / Sales Report by Customer | Pay data and payroll tables |

### Partial (3)

| Control | Gap |
|---|---|
| cmdImportToUpdateHunter | the required-field list is in tblCustomerImportUpdateFields (authorization above) |
| cmdEmailInvoice | Access displays each Outlook message for review before it is sent; the website sends directly. Timesheet attachments are office files |
| cmdOfficeStaffNotes | the Health Insurance Calculator dialog (decision above); the rest is built |

### The 18 remaining blocked controls

| Control | What it needs |
|---|---|
| cmdEmailTemplates | Buildable next: tblEmailTemplates (34 columns) and tblEmailTemplateReports (12) approval; the qryEmailTemplates_* queries are exported, frmEmailTemplatesList / frmQueryFieldNames are exported; Preview / Build need frmEmailTemplatesPreview and the newsletter forms; signature / logo images and newsletter HTML are office files |
| cmdOpenContract, cmdOpenW9, cmdOpenWC, cmdOpenGL | Built (round 10); the documents must be uploaded per customer |
| cmdRefreshHL, cmdHLinkTimesheetBrowse | Office timesheet files |
| cmdImportEmployees, cmdImportEmployeeCarriers, cmdImportEmployeeNewAddresses, cmdImportCustomers, cmdImportCustomers2C, cmdImportCustomers3C, cmdImportCustomers3CNew | The linked import field-table rows (authorization above) or the office template files, plus their columns (see round 12) |
| txtEmLastName | Face sheet in the office folder (authorization) |
| cmdWCCPayrollSalesReportByCustomer | Payroll tables + exports (authorization) |
| lblHealthIns | Employee health insurance - excluded by Ray's rule |
| cmdCustomerMenu | Per-user filters need per-user login (shared password kept); Customer Setup popup needs CustomerIsSetUp + queries |

Known gap: website (demo) assignment writes do not run SetEmployeeMaxFields, so the stored Max fields are only as current as the office keeps them.

## Round 14 status (2026-12-09)

Matrix (336): IV 226, PA 3, IN 0, BX 16, HO 91. Schema 84 tables / 947 columns; the 19 sensitive columns stay excluded.
Verification: backend 404 passed, 0 failed (9 new tests in test_this_week_round14.py, the round-12 Hunter test on test-only field rows, updated pins); browser pass 14 35/35; pass 13 29/29, pass 12 33/33, parity 45/45, pass 3 25/25, pass 4 20/20, pass 5 22/22, pass 6 27/27, pass 7 30/30, pass 8 13/13, pass 9 30/30, pass 10 37/37, pass 11 13/13, views 23/23, audit_silent 8/8, Last Week 24/24, Next Week 24/24, Employee Search 31/31, columns 81 keys 0 mismatches, audit_db 38/38 (pass 5, 10 and 11 each had one timing failure in the long sequential run and pass when rerun alone). Nothing pushed or deployed; production write-back OFF; production SQL permissions unchanged.

### Done this round

| Item | What now works |
|---|---|
| Email Invoice | SendOutlookMessage DisplayMessage:=True: each message opens for review (To / Cc / Subject / body editable, invoice attached, Bcc SettingsBE.BCCEmail) and is sent only with Send; closing it sends nothing. The customer week is stamped at once, as in the VBA. |
| Office Staff Notes | The Health Insurance Calculator (frmHealthInsuranceCalculator): the four checks, the copied locked values, 160 hours, CalculateQuote with RoundToLarger, exclusive Select boxes, Transfer Costs and its messages, CalculateMarginN. It reads only the company plan price list. |
| Import to Update Hunter | Every field rule comes from tblCustomerImportUpdateFields, as in the VBA; nothing assumed. With no rows it behaves as Access with an empty table. |
| Email Templates | The editor, list, field picker, Insert buttons, pictures (uploaded office images), company address, Save / Valid / PlainText, Copy / Rename / New, Up / Down / Delete, Cancel, Preview. No templates are invented. |
| Per-user customers | Assigned Cust (rules 1 / 2 / 3 / other, read-only customers, not-a-salesman message), Contract With features (frmLogin rebuilds tblContractWithPermissions from them), arrows (Contract With only), job drop-down (DoNotShowInTracking), Customer Menu (case 1 without the both-Null clause, payroll-filtered placeholder total). |
| Customer Menu popups | Customer Setup (stored CustomerIsSetUp, contact flags from own or flagship contacts, yellow gaps, Fill First Day in Tracking) and Tracking Job App Status ('RTG - EP'), in the Access order and gated by their Show Screen features. |
| Latest-assignment fields | basMcLabor.SetEmployeeMaxFields on New Assignment, Add Future Assignments (the New Assignment's pairs), Transfer, Delete and Delete Future Assignments (per row, dialog order), and Copy Forward; verified in the isolated test database. |

### Partially implemented (3)

| Control | Remaining gap |
|---|---|
| cmdEmailTemplates | Gaps: Build (the newsletter editor needs the office newsletter HTML files and images), [Employee Bio] (qryEmployeeBio not exported), the Accident data sources (injury records, excluded), the unexported per-person senders |
| cmdEmailInvoice | Gap: the timesheet attachments (SendTimesheetsWithInvoice) are office files |
| cmdCustomerMenu | Gaps: qryCustomerContacts_AccountsReceivable SQL not exported (title 7 assumed from CustomerIsSetUp); SettingsFE.ShowAlerts is per browser |

### Blocked (16) - exact dependency and approval needed

| Control | Needs |
|---|---|
| cmdRefreshHL | The office timesheet files (HLinkTimesheet paths) uploaded to the document store. |
| cmdOpenContract | The customer documents (contract, W-9, WC, GL) uploaded per customer to the website document store; the buttons are built. |
| cmdOpenW9 | As cmdOpenContract. |
| cmdOpenWC | As cmdOpenContract. |
| cmdOpenGL | As cmdOpenContract. |
| cmdImportEmployees | Columns tblEmployee EmAddress / EmMailCity / EmMailState / EmMailStateCityID / EmMobilePhoneUserName / EmMobilePhoneTimestamp, tblEmployeeB.EmployeeBCreate, table tblPullDownHowReferred, the tblEmployeeImportFields rows, the office template file. |
| cmdImportEmployeeCarriers | The tblEmployeeImportCarriersFields rows, and tblEmployeeContacts.EmployeeContactCellCarrierID (pending, approval list B3); EmployeeContactTitleID is already approved. |
| cmdImportEmployeeNewAddresses | Columns tblEmployee EmAddress / EmMailStreet / EmMailStateCityID / EmMailCity / EmMailState / EmMailZip and the tblEmployeeImportNewAddressesFields rows. |
| cmdImportCustomers3CNew | As 3C, plus tblCustomerPermits and the tblCustomerImport3CNewFields rows. |
| cmdImportCustomers | The customer columns listed in spec_r12_imports.md 5.6, the query qryCustomerContacts_NextCustomerContactSort (not exported) and the tblCustomerImportFields rows. |
| cmdImportCustomers2C | As Import Customers, plus the tblCustomerImport2CFields rows or the 'Customer Import 2C Template.xlsx' file. |
| cmdImportCustomers3C | As 2C, plus PPELoanAmount / JobsSaved and the tblCustomerImport3CFields rows. |
| cmdHLinkTimesheetBrowse | A file on the office drives; the website equivalent is an upload to the document store. |
| lblHealthIns | Employee health insurance - excluded by Ray's rule (not to be built). |
| cmdWCCPayrollSalesReportByCustomer | Payroll tables and their exports - Ray's authorization. |
| txtEmLastName | The employee face sheet is an office-folder file that may hold sensitive data - Ray's authorization. |

### Decisions for Ray (round 14)

- Approve or refuse each item in docs/production/this-week-approval-list-round14.md (12 round-13 tables, round-13 columns, 5 round-14 tables, 4 round-14 columns). Nothing is assumed approved.
- Read-only customers outside the user's list: the website keeps Access's behaviour (a customer loaded from the arrows / Customer Menu that is not in the user's list is editable). Recommended: make them read-only.
- A server-side write block for read-only customers (Access hides the buttons only).
- Website-only endpoints that change assignment keys (single add / edit / delete, bulk assign, Delete Week, Refresh) do not run SetEmployeeMaxFields, matching Access where it has no such call; decide whether to add it.
- Email Templates: whether existing templates' Accident tokens (injury date, claim number) render blank or block the send; the EmployeeContact Relationship / Emergency fields are not offered.
- Newsletter Search sending: an SMTP account or Microsoft Graph in place of Outlook.

### Still needed from the office (exports / files)

- qryCustomerContacts_AccountsReceivable (Customer Setup assumes title 7), qryEmployeeBio, the contact-history action forms and their queries (spec_r14_email_templates.md section 8).
- Office files: signature / logo pictures, newsletter HTML and images, timesheet files, customer documents.
- SettingsFE.ShowAlerts is per PC in Access; the website keeps it per browser (on by default).

## Round 15 status (2026-12-10)

Matrix (336): IV 226, PA 4, IN 0, BX 15, HO 91. Scope: docs/production/this-week-scope.md.
Verification: backend 405 passed, 0 failed; browser pass 15 24/24; all 18 earlier browser suites, the column check and the database audit (38/38) passed in one run. Nothing pushed or deployed; production write-back OFF; production SQL permissions unchanged.

- Ray approved the round-13 and round-14 database items (approval list sections A-D) on 2026-12-10; they are no longer listed as decisions.
- Import Employee Carriers is built from frmEmployeeImportCarriersProcess and its two subforms (Blocked -> Partial). Its only database need is the
  field catalogue tblEmployeeImportCarriersFields (approval list G1, new, not approved yet); both columns it writes are already approved.

### Partially implemented (4)

| Control | Remaining gap |
|---|---|
| cmdImportEmployeeCarriers | Gaps: the field catalogue tblEmployeeImportCarriersFields is PENDING Ray's approval (round 15) and its office rows come with it - until then nothing can be matched, as in Access with an empty table; the office template file; Import Status double-click zoom (OpenEditText) and ShowControls features for this form are not built |
| cmdEmailTemplates | Gaps: Build (the newsletter editor needs the office newsletter HTML files and images), [Employee Bio] (qryEmployeeBio not exported), the Accident data sources (injury records, excluded), the unexported per-person senders |
| cmdEmailInvoice | Gap: the timesheet attachments (SendTimesheetsWithInvoice) are office files |
| cmdCustomerMenu | Gaps: qryCustomerContacts_AccountsReceivable SQL not exported (title 7 assumed from CustomerIsSetUp); SettingsFE.ShowAlerts is per browser |

### Blocked (15)

Unchanged from the round-14 table above, without cmdImportEmployeeCarriers: cmdRefreshHL, cmdOpenContract, cmdOpenW9, cmdOpenWC, cmdOpenGL, cmdImportEmployees, cmdImportEmployeeNewAddresses, cmdImportCustomers3CNew, cmdImportCustomers, cmdImportCustomers2C, cmdImportCustomers3C, cmdHLinkTimesheetBrowse, lblHealthIns, cmdWCCPayrollSalesReportByCustomer, txtEmLastName.

### Still open for Ray

- G1 tblEmployeeImportCarriersFields (new).
- The six other imports each need columns that were never on an approved list (round-14 blocked table above); say which to prepare next.
- Whether the inside of the Customer / Job / Employee data-entry modules belongs to the This Week scope (scope document, section 4).
- Round-14 decisions still open: read-only for customers outside the user's list; a server write block for read-only customers; Newsletter Search sending (SMTP or Graph).

## Round 16 status (2026-12-10)

Matrix (336): IV 226, PA 10, IN 0, BX 9, HO 91. Schema 94 tables / 1079 columns (round-16 items PENDING).
Verification: backend 413 passed, 0 failed; browser pass 16 49/49; all 19 earlier browser suites, the column check and the database audit (38/38) passed in one run. Nothing pushed or deployed; production write-back OFF; production SQL permissions unchanged.

- The six remaining imports are built (Blocked -> Partial): docs/production/this-week-imports-status.md.
- New approval list: docs/production/this-week-approval-list-round16.md (9 tables, 11 column groups, 2 optional). G1 is approved.

### Blocked (9)

| Control | Needs |
|---|---|
| cmdRefreshHL | The office timesheet files |
| cmdOpenContract | The customer documents (contract, W-9, WC, GL) uploaded per customer |
| cmdOpenW9 | As cmdOpenContract |
| cmdOpenWC | As cmdOpenContract |
| cmdOpenGL | As cmdOpenContract |
| cmdHLinkTimesheetBrowse | A file on the office drives (upload instead) |
| lblHealthIns | Employee health insurance - excluded by Ray's rule |
| cmdWCCPayrollSalesReportByCustomer | Payroll tables - Ray's authorization |
| txtEmLastName | The employee face sheet file - Ray's authorization |

### Partially implemented (10)

cmdImportEmployees, cmdImportEmployeeCarriers, cmdImportEmployeeNewAddresses, cmdImportCustomers3CNew, cmdImportCustomers, cmdImportCustomers2C, cmdImportCustomers3C, cmdEmailTemplates, cmdEmailInvoice, cmdCustomerMenu.

## Round 17 status (2026-12-10)

Matrix (336): IV 226, PA 10, IN 0, BX 9, HO 91. Schema 94 tables / 1082 columns (round-16 / 17 items PENDING).
Verification: backend 414 passed, 0 failed; browser pass 17 16/16, pass 16 49/49, pass 15 24/24 and all 18 earlier suites, the column check and the database audit (38/38) pass; pass 15 and 16 first failed on row counts that did not expect the new-record row and pass after their locators were updated. Nothing pushed or deployed; production write-back OFF; production SQL permissions unchanged.

### Blocked (9) - the exact file, table or authorization

| Control | Needs |
|---|---|
| cmdRefreshHL | RefreshCustomerHLAll re-reads the customer's folder on the office share (tblCustomer.CustomerFolder under <RootFolder>\00 Companies) and rewrites the hyperlink columns. Needed: an office-side upload of each customer folder's documents; the website cannot read the share. |
| cmdOpenContract | tblCustomer.HLinkSalesContract points at the contract file in the customer's folder (<RootFolder>\00 Companies\<customer folder>). Needed: that file uploaded to the website document store for each customer. The button and its messages are built. |
| cmdOpenW9 | As Contract, for the W-9 file (the customer's HLink W-9 path). |
| cmdOpenWC | As Contract, for the Workers' Comp certificate file. |
| cmdOpenGL | As Contract, for the General Liability certificate file. |
| cmdHLinkTimesheetBrowse | A Windows file dialog on <RootFolder>\00 Time Sheets that stores the chosen path in the HL / HL CV field. Needed: the timesheet files uploaded (tools/office-docs); a path on the office share means nothing to the website. |
| lblHealthIns | qryEmployeeHealthInsuranceAlarm over tblEmployeeHealthInsurance - employee health data, excluded by Ray's rule. Shown in its no-alarm state; will not be built. |
| cmdWCCPayrollSalesReportByCustomer | Opens frmWCCPayrollReportByCustomerSearch, which reads tblPayrollAdjustments and tblTracking pay data into its local report tables. Needed: Ray's authorization for the payroll report and the form's export. |
| txtEmLastName | Double-click opens the Employee Face Sheet: the file named by tblPopulateFile ('Employee Face Sheet', PopulateFilePath) inside the employee's folder (<RootFolder>\00 Employees). Needed: Ray's authorization (the sheet may hold excluded personal data), tblPopulateFile, and the files. |

Grouped: (a) office FILES - cmdOpenContract / W9 / WC / GL, cmdRefreshHL, cmdHLinkTimesheetBrowse; (b) Ray's AUTHORIZATION - txtEmLastName (face sheet),
cmdWCCPayrollSalesReportByCustomer; (c) EXCLUDED by rule - lblHealthIns.

## Round 18 status (2026-12-10)

Matrix (336): IV 226, PA 10, IN 0, BX 9, HO 91. NOT complete. Schema requested 93 tables / 1060 columns.
Verification: backend 415 passed, 0 failed; browser pass 18 9/9 and all 21 earlier suites, the column check and the database audit (38/38) passed in one run. Nothing pushed or deployed; production write-back OFF; production SQL permissions unchanged.

### Office resources behind the 9 blocked controls

Found by reading the exported form code and constants only. No office file, folder or linked table row was opened.

| Control(s) | What Access uses | Where it lives | What the website would need | Who decides |
|---|---|---|---|---|
| cmdOpenContract, cmdOpenW9, cmdOpenWC, cmdOpenGL | The hyperlink stored on the customer, shown in txtHLinkSalesContract, txtHLinkW9, txtHLinkWCxDate, txtHLinkGLxDate (FollowHyperlink) | Files inside the customer's folder under <RootFolder>\00 Companies (tblCustomer.CustomerFolder) | The four documents per customer uploaded to the website document store (tools/office-docs), keyed by customer; nothing else. The buttons, messages and the link check are built | Office: run the upload. Ray: confirm customer contracts / W-9s may be stored on the website |
| cmdRefreshHL | RefreshCustomerHLAll: scans that customer folder and rewrites the four hyperlink columns | The same folder | The upload above replaces it: after an upload the website knows which documents exist. The button would then re-read the document store | Same as above |
| cmdHLinkTimesheetBrowse | A Windows file dialog starting at <RootFolder>\00 Time Sheets; stores the chosen path in tblTracking HLinkTimesheet / HLinkTimesheetCV | The office share | An upload button in its place (choose a file on the user's PC, store it, link it to the assignment). Needs the document store to accept timesheets and write-back for the link | Ray: approve an upload instead of a path; write-back |
| txtEmLastName (double-click) | OpenEmployeeFaceSheet: the file named by tblPopulateFile where PopulateFileTitle = 'Employee Face Sheet', inside tblEmployee.EmployeeFolder | <RootFolder>\00 Employees\<employee folder> | the tblPopulateFile row (its PopulateFileTitle and PopulateFilePath columns) and the face-sheet files uploaded | Ray: authorization - a face sheet is a personal record and may hold excluded data (not opened, contents unknown) |
| cmdWCCPayrollSalesReportByCustomer | frmWCCPayrollReportByCustomerSearch, which fills local report tables from tblTracking pay columns and tblPayrollAdjustments | SQL Server tables already mirrored, plus that form's design | Ray's authorization for a payroll report, then the form's export (design only) to rebuild it | Ray |
| lblHealthIns | qryEmployeeHealthInsuranceAlarm over tblEmployeeHealthInsurance | SQL Server | Nothing: excluded by Ray's rule; shown in its no-alarm state | Closed unless Ray changes the rule |

### Still blocked (9)

cmdRefreshHL, cmdOpenContract, cmdOpenW9, cmdOpenWC, cmdOpenGL, cmdHLinkTimesheetBrowse, lblHealthIns, cmdWCCPayrollSalesReportByCustomer, txtEmLastName.

## Round 19 status (2026-12-10)

Matrix (336): IV 227, PA 11, IN 0, BX 7, HO 91. NOT complete. Schema requested 93 tables / 1060 columns; the grant scripts hold executable statements for approved items only (85 tables / 959 columns) - every pending item is a comment.
Verification: backend 418 passed, 0 failed; browser pass 19 11/11, pass 18 10/10 and all 21 earlier suites, the column check and the database audit (38/38) passed in one run. Nothing pushed or deployed; production write-back OFF; production SQL permissions unchanged.

### What would let each remaining control become fully verified

| Control | Now | Approval or office resource needed |
|---|---|---|
| cmdImportEmployees | Partial | Approve H1, H7, I2, I3 (and I1 for the address columns); the office rows of tblEmployeeImportFields (sync); the office template workbook; production write-back |
| cmdImportEmployeeNewAddresses | Partial | Approve H2 and authorize I1 (employee addresses - without I1 this import cannot run at all); the catalogue rows; the template; write-back |
| cmdImportEmployeeCarriers | Partial | The office rows of tblEmployeeImportCarriersFields (approved; arrive with the sync); the template; write-back |
| cmdImportCustomers | Partial | Approve H3, H8, I4, I5, I6, I9, I11; the catalogue rows; the template; write-back |
| cmdImportCustomers2C | Partial | Approve H4, H8, I4, I5, I6, I9, I11; the catalogue rows; the template; write-back |
| cmdImportCustomers3C | Partial | Approve H5, H8, I4, I5, I6, I9, I11 (I7 only if the PPE Loan Amount / Jobs Saved columns are wanted); the catalogue rows; the template; write-back |
| cmdImportCustomers3CNew | Partial | Approve H6, H8, I4, I5, I6, I8, I9, I11; authorize H9 (permits), I10 (contact carrier / text address / LinkedIn) and I7 if wanted; the catalogue rows; the template; write-back |
| cmdEmailInvoice | Partial | Timesheet attachments: timesheet files in the document store (the Browse upload, once approved) and the code to attach them; a mail account for Send |
| cmdEmailTemplates | Partial | The office newsletter HTML files and images (Build); approval of tblEmployeeBios and tblEmployeeBioTemplates ([Employee Bio]); a decision on the Accident templates (injury records are excluded); exports of the contact-history sender forms |
| cmdHLinkTimesheetBrowse | Partial | Ray's approval to keep uploaded timesheets on the website in place of an office path; production write-back |
| cmdRefreshHL | Partial | The customers' contract / W-9 / WC / GL files uploaded to the document store by the office; production write-back |
| cmdOpenContract / cmdOpenW9 / cmdOpenWC / cmdOpenGL | Blocked | Ray's approval to store customer documents on the website, then the office uploads each customer's four documents (tools/office-docs). The buttons are built |
| txtEmLastName (face sheet) | Blocked | Ray's authorization for employee face sheets; the tblPopulateFile row; the face-sheet files |
| cmdWCCPayrollSalesReportByCustomer | Blocked | Ray's authorization for the payroll report; then the design export of frmWCCPayrollReportByCustomerSearch |
| lblHealthIns | Blocked | Nothing - excluded by Ray's rule; stays in its no-alarm state |

### Restricted, pending specific authorization (not accessed)

Employee addresses (I1), PPE loan amount and jobs saved (I7), customer contact carrier / text address / LinkedIn (I10), customer permits (H9), employee face sheets,
payroll reports, employee health data. On real data the web app does not map the I1 / I7 / I10 columns or the H9 table.

### Grant scripts

- tools/prod-check/proposed-grants.sql and proposed-grants-production.sql: executable GRANT statements exist only for items Ray has approved. Every pending item
  (H1-H8, I2-I6, I8, I9, I11, J1, J2) is written as a comment tagged with its item number, so running a script cannot grant anything pending.
- tools/prod-check/proposed-grants-round16-low-sensitivity.sql: the same pending items, comments only.
- Both scripts still stop themselves unless the administrator edits in a password and the server name (as before). Nothing has been run.

### Local document access and timesheet upload (round 19)

- Documents live in the website's own store (not the business database, not git) and are served only to signed-in staff. No office document was uploaded;
  the tests use small generated test files and put the shared demo store back.
- Browse for Timesheet File and Hyperlinks write to tblTracking / tblCustomer, so the read-only middleware refuses them (423) wherever writes are off.

## Round 20 status (2026-12-10)

Matrix (336): IV 228, PA 10, IN 0, BX 7, HO 91. NOT complete.
Verification: backend 419 passed, 0 failed; browser pass 20 9/9 and all 23 earlier suites, the column check and the database audit (38/38) pass; pass 10 had its one known timing failure in the long run and passed 37/37 alone. Nothing pushed or deployed; production write-back OFF; production SQL permissions unchanged.

- Email Invoice now attaches the timesheet files (Partial -> Verified). The same loop feeds Email All Ready Invoices and the verify e-mails.
- The round-16 H / I / J items remain pending; every pending grant is still a comment.
- Partial (10): cmdRefreshHL, cmdImportEmployees, cmdImportEmployeeCarriers, cmdImportEmployeeNewAddresses, cmdImportCustomers3CNew, cmdImportCustomers, cmdImportCustomers2C, cmdImportCustomers3C, cmdEmailTemplates, cmdHLinkTimesheetBrowse.
- Blocked (7): cmdOpenContract, cmdOpenW9, cmdOpenWC, cmdOpenGL, lblHealthIns, cmdWCCPayrollSalesReportByCustomer, txtEmLastName.
- What each needs is unchanged from the round-19 table above, without the Email Invoice row.

## Round 21 status (2026-12-10) - the pending-column deployment blocker

Matrix unchanged: IV 228, PA 10, BX 7, HO 91. Detail: docs/production/this-week-deployment-blocker-fix.md.

- Fixed: the unapproved round-16 / 17 items (H1-H8, I2-I6, I8, I9, I11, J1, J2) are no longer mapped on real data and are out of the required schema and the
  sync spec, which is back to 85 tables / 958 columns - the same spec hash as before round 16. They remain fully available on the local demo database.
- Verification: production build succeeded; backend 419 passed, 0 failed (includes the production-mode start-up probe, the production and staging
  'only approved columns' verifiers and the sync tests); browser: all 24 suites, the column check and the database audit (38/38) passed in one run.
- Not pushed. Nothing deployed. No SQL permission changed. Production write-back OFF.
- Remaining deployment blockers: SQL grants for the items approved in rounds 11-15 not verified; the mirror upgrade not rehearsed on a copy of the live mirror;
  mail account and PDF renderer on the server; office documents and templates not on the server; write-back OFF; client acceptance; shared password.

## Round 25 status (2026-12-10) - six of the seven blocked controls

Matrix (336): IV 234, PA 10, IN 0, BX 1, HO 91. NOT complete.
Verification: backend 425 passed, 0 failed; browser pass 25 12/12 (twice); all earlier suites pass; columns check 0 mismatches; audit_db 38/38; vitest 9 passed. Round 25 is local: not pushed, not deployed; production write-back OFF; SQL permissions unchanged.

- Open Contract / W-9 / WC / GL: Blocked -> Verified. Office workflow complete (build_docs_csv.py + upload_docs.py); tested locally with the real export and the
  real office files (324 uploaded; 201 buttons opened the byte-identical file, 131 gave the Access message, no mismatch). The live site still needs the upload run.
- Employee face sheet (txtEmLastName double-click): Blocked -> Verified, with a website-only guard: never stored or served on real data without
  FACE_SHEET_ENABLED and individual staff sign-in. With the shared password it stays closed on Railway.
- Health Ins label: Blocked -> Verified. Only the office-side count of qryEmployeeHealthInsuranceAlarm travels (one number); no health record is synchronized.
- WCC Payroll / Sales Report by Customer: STILL BLOCKED - see the parity report; it needs fields outside the approved set and a round of its own.
- Partial (10): cmdRefreshHL, cmdImportEmployees, cmdImportEmployeeCarriers, cmdImportEmployeeNewAddresses, cmdImportCustomers3CNew, cmdImportCustomers, cmdImportCustomers2C, cmdImportCustomers3C, cmdEmailTemplates, cmdHLinkTimesheetBrowse.
- Blocked (1): cmdWCCPayrollSalesReportByCustomer.

## Round 26 status (2026-12-10) - the WCC Payroll / Sales Report by Customer

Matrix (336): IV 234, PA 10, IN 0, BX 1, HO 91. NOT complete.
Verification: backend 430 passed; browser pass 26 24/24, pass 25 12/12, all earlier suites pass, columns 0 mismatches, audit_db 38/38. Round 26 is local: not pushed, not deployed; production write-back OFF; SQL permissions unchanged.

- The report is ported (backend app/wccreport.py + routers/tracking_wccreport.py, frontend WccPayrollReport.tsx) and tested on isolated data
  against hand-worked figures. It is CLOSED on real data: its routes answer 403 there and the button says it is not available.
- To open it on the live site Ray must approve, for the website's read-only mirror: tblEmployeeAdjustments (EmployeeAdjustmentID,
  EmployeeAdjustmentTypeID), tblPayrollAdjustments.EmployeeAdjustmentID, tblEmployee.EmMailStateCityID (employee mailing state),
  tblEmployeeB.EmployeeExcludeFromReports, SettingsBE.MAOthersWCReportStates and MAOthersWCReportStateIDs.
- After approval: add the fields to the schema (one more table and seven columns), export, and compare one state / payroll company / week
  with the Access report figure by figure before the button is enabled.
- Open differences: Excel sums / column widths from tblExcelExportColumnFormats; free column filter and sort in the datasheet.
- Blocked (1): cmdWCCPayrollSalesReportByCustomer.

## Round 28 status (2026-12-12) - release carried out, one incident contained

- Live: 011cd1a. 286 documents stored; 24 W-9 + 13 bank-number contracts withheld; 1 mistaken upload removed (incident report).
- Signed-in live verification (This Week screen, document buttons, modules) waits for the shared password to be entered in a browser by Ray's side.
- The 10 partial controls: 8 import screens and cmdRefreshHL / cmdHLinkTimesheetBrowse / cmdEmailTemplates differ from Access only where Access writes to
  the office SQL Server (business writes are refused while write-back is OFF) or reads the office share; nothing more can be completed without write-back approval.
  cmdRefreshHL now has documents behind it for 74 customers but writes customer link columns, so it stays partial.
- WCC Payroll / Sales Report: unchanged - still closed on real data; needs the five field groups approved (tblEmployeeAdjustments, tblPayrollAdjustments.EmployeeAdjustmentID,
  tblEmployee.EmMailStateCityID, tblEmployeeB.EmployeeExcludeFromReports, SettingsBE.MAOthersWCReportStates / StateIDs), then a figure-by-figure Access comparison.
- Needs approval: a new office export upload (Health Ins count, fresher data) and a twice-daily schedule; PDF-capable backend image; any push or deployment.

## Round 32 status (2026-12-13) - launcher menus and what is behind them

Matrix (336): IV 229, PA 15, BX 1, HO 91. NOT complete. Verification: backend 436+ passed; browser all suites pass.

- cboSearch: 7 entries open a real website page or report, 13 answer the 'another module, not on the website yet' message.
- cboAdmin: 1 entries open a real website page or report, 27 answer the 'another module, not on the website yet' message.
- cboReports: 2 entries open a real website page or report, 30 answer the 'another module, not on the website yet' message.
- cboJobApplication: 2 entries open a real website page or report, 3 answer the 'another module, not on the website yet' message.
- cboReports2: 2 entries open a real website page or report, 3 answer the 'another module, not on the website yet' message.

Reachability: the five combo boxes are visible controls of This Week, so every entry is reachable from it (this-week-scope.md section 2 counts a form as in scope when its
opening control is visible). Report Menu (frmReports) and Margin by Week Report (frmMarginByWeekSearch) are such entries: today each gives the placeholder message.
What a finished entry needs: its Access form rebuilt with its queries and report layouts (each is a module of its own), approved fields for the tables it reads, and tests.
No entry is counted as completed because it shows a message.

## Round 33 status (2026-12-13) - menu entries classified

Matrix (336): IV 229, PA 15, BX 1, HO 91. Release 14aeec9 is live. The launcher menus hold 93 entries: 22 hidden in Access, 13 real, 58 messages (the figure 76 included hidden entries). See this-week-menu-entry-classification.md for the class A / B / C list and the exact Access forms, queries and reports behind class A.

## Round 34 status (2026-12-13) - seven menu modes built

Matrix (336): IV 229, PA 15, BX 1, HO 91. Release 14aeec9 is live; round 34 is local. The launcher menus hold 93 entries: 22 hidden in Access, 13 real, 58 messages (the figure 76 included hidden entries). See this-week-menu-entry-classification.md for the class A / B / C list and the exact Access forms, queries and reports behind class A.

## Round 35 status (2026-12-13) - Sick Hours, Tracking Search built; Vacation Hours blocked

| Item | State | Actual dependency |
|---|---|---|
| Sick Hours Report - All | Partial (built) | tblEmployeeSickHours approval for Used / Balance / PY / Zero-Out / Total Dollars / Open Sick Hours |
| Vacation Hours Report | Blocked | tblEmployee.VacationHoursStartDate, VacationHours, VacationHoursBlock and tblEmployeeVacationHours approvals |
| Tracking Search (By Week) | Built | none; the Invoice Search customer modes and print / e-mail / PDF actions are separate work (writes and PDF image) |
| Health Ins, ID Drivers License, Interview Questions, Resume or Work History | Blocked | health records excluded; ID1-3 TitleID/ExpDate, InterviewQuestions(+Notes), ResumeOrWorkHistory(+Notes) not approved |
| FaceMeetingNotes, EmOSHANotes | Excluded | stay excluded until separately approved |
| Employee e-mail addresses (Email Addresses list, EmEmail) | Decision for Ray | already visible to everyone with the shared password; visibility not expanded - confirm whether it should stay |

Production write-back stays OFF; nothing was pushed or deployed; no SQL permission changed; Access was read only through the private copy.

## Round 36 status (2026-12-13)

| Item | State | Actual dependency |
|---|---|---|
| Sick Hours (real data) | Partial | tblEmployeeSickHours (5 columns) - request prepared: this-week-sick-vacation-column-approval-request.md |
| Vacation Hours (real data) | Closed | tblEmployee.VacationHoursStartDate / VacationHours / VacationHoursBlock and tblEmployeeVacationHours (4 columns) - same request |
| Sick / Vacation Hours (isolated data) | Built, tested | none |
| Invoice Search | Built (replaces the Accounts Receivable redirect) | View / Print / E-mail / PDF need write-back and the PDF image (not approved) |
| Newsletter Search | Blocked | tblNewsletterContacts |
| NOC / NOI | Blocked | tblProjectOwners, tblPullDownRegMailResponses, tblPullDownStatusOfNOC / tblProjectNOIFlagNotes, tblPullDownCreditTermLimits, tblQBOpenInvoices |
| Payroll Exclusions | Blocked | tblPayrollExclusions |
| Accident Report Search | Blocked | tblProjectAccidentReports (+ ContactHistory, HistoryStatus, tblInsuranceCompanies, tblInsuranceCompanyClaimsAdjusters) |
| Report Menu | Blocked (payroll reports) | tblEmployeeAdjustments |
| UI Report | Blocked | tblPullDownUnemploymentRequestContacts, ...Reasons, ...ReasonCont* |
| Weekly Customer Margin Report | Blocked | tblCustomer.ExcludeFromMarginReport; tblTracking.SiteStateCityID, SiteName |

## Round 38 status (2026-12-14) - operational preparation, nothing activated

| Item | State |
|---|---|
| Twice-daily export + Railway sync | Prepared for approval (this-week-twice-daily-sync-approval-package.md); no task registered, no upload made; count reconciliation added for the upload path (needs the next release) |
| Sick / Vacation Hours columns | Authorization sheet ready (this-week-sick-vacation-approval-sheet.md), 12 columns, NOT approved |
| PDF-capable backend | Real Railway build verified after a libatomic1 fix (deploy/railway/PDF-RENDERER.md); NOT deployed; production still uses the existing image |
| Unchanged and still open | 15 partial controls, blocked WCC Payroll / Sales report (five field groups), 49 message menu entries, 8 blocked class A forms (unapproved tables), 36 class B entries |

## Round 39 status (2026-12-14) - synchronization safety

| Item | State |
|---|---|
| Staging and validation of uploads (pre-flight, one-transaction load, post-load reconciliation, rollback) | Built and tested locally; NOT released |
| Authorized current source | BLOCKER: the live pin is COMP-27 (this PC's November snapshot); the live server identity and the Railway variables must be set by you / the office |
| Benchmark | Synthetic 85-table benchmark done (first load 22.6 min, daily 53 s locally); the real staff-PC export and the Railway load are not measured |
| PDF-capable backend | Memory and rendering measured on a real Railway build; NOT deployed |
| Sick / Vacation Hours columns | still pending your explicit approval |
| Unchanged | 15 partial controls, blocked WCC report, 49 message menu entries, 8 blocked class A forms, 36 class B entries |

## Round 40 status (2026-12-14) - source verification and sync hardening (local, not released)

| Item | State |
|---|---|
| Source of the website's data | VERIFIED: a copy on COMP-27 (restored 2026-12-06 11:52 from a SERVER-1 backup taken 2026-12-06 11:00); not the live server; 8 days behind. See this-week-sync-source-verification-2026-12-14.md |
| Live source (SERVER-1) and the staff PC whose Access links point to it | NOT inspected: not reachable / not identified from this PC. BLOCKER for a current mirror |
| Railway pins (SYNC_EXPECTED_SOURCE / SYNC_EXPECTED_SERVER) | NOT changed; to be set only after the live source is verified and you authorize it |
| Overrides | Tightened: duplicate keys and integrity violations are never overridable; exceptions need export id + who + reason and are logged |
| Last known good mirror / no partial data | Verified on PostgreSQL 16 (tests/test_staged_load_postgres.py) |
| Benchmark | Real 85-table export measured on this PC (125 s, 122.7 MB; pre-flight 24 s; first load 30.5 min; unchanged run 96 s); HTTPS upload and staff-PC export NOT measured |
| Schedule | NOT activated |
| PDF-capable backend | prepared and measured; NOT deployed |
| Unchanged | 15 partial controls, blocked WCC report, 49 message menu entries, 8 blocked class A forms, 36 class B entries; Sick / Vacation columns pending your approval |

## Round 41 status (2026-12-14) - live source preparation (nothing changed or activated)

| Item | State |
|---|---|
| Live database | SERVER-1 = 10.1.10.32 (reverse DNS, backup origin, office host list); only reachability on port 1433 tested; NO login, NO export, NO upload |
| Staff PC that links to SERVER-1 with the current front end | NOT identified (needs Ray / the office administrator); this PC's current front end links to the COMP-27 copy; its older May / January front ends link to SERVER-1 but lack newer columns |
| 85 tables readable on SERVER-1 | NOT verified |
| Staff package for the live source | Prepared in the scratchpad (VERDICT line, timings record, failure alerts); a COMP-27-linked file is refused by it (tested) |
| Railway pins | Script prepared (dry run by default); NOT applied |
| Real-data exports | Inventoried, excluded from Git, NOT deleted (see this-week-temporary-real-data-inventory-2026-12-14.md) |
| Plan / sequence | this-week-live-source-plan-2026-12-14.md |

## Round 42 status (2026-12-14) - Computer 27 as the export workstation

| Item | State |
|---|---|
| Existing authorized path from COMP-27 to SERVER-1 | NONE found that is acceptable: only the shared sysadmin `mclabor` login stored inside older Access front ends (declined by the owner for automation); no DSN, no stored Windows credential, no read-only login on SERVER-1 (the one-time setup was never run there) |
| Login attempts on SERVER-1 | none made |
| Needs Ray / administrator | administrator: run the prepared one-time setup on SERVER-1 (recommended), or Ray: explicit decision on the shared login (not recommended) |
| Prepared on COMP-27's side | direct read-only exporter (app/sqlexport.py, tested end to end on synthetic data), Probe-LiveSource.ps1 (read-only identity / rights / freshness / 85-table check), the staging gates; nothing activated |
| Details | this-week-computer27-live-access-2026-12-14.md |

## Round 43 status (2026-12-14) - priority change: complete Access functionality on the website (data of COMPUTER 27's copy only)

| Item | State |
|---|---|
| Hierarchical inventory (main screen -> menus -> destination forms -> controls -> state) with separate functional and visual parity | docs/production/this-week-access-inventory.md |
| Built this round | Active Customers and WCC On Site (Reports menu; WeekSearch.tsx; tw_pass37_browser.py; SQL cross-checks) |
| Next buildable with approved data | 9 entries (listed at the end of the inventory) |
| Blocked by unapproved / restricted data | 37 visible entries (each names its tables / columns) |
| Not done this round | live SERVER-1 connectivity, synchronization, pins, schedules (set aside by Ray's instruction); no write function was enabled |

## Round 44 status (2026-12-14) - the nine approved-data forms (local commits, nothing pushed or deployed)

Built from the Access fill procedures and saved queries (not approximated), over the approved tables / columns only; every one has a SQL cross-check test (`backend/tests/test_class_b_forms.py`) and a browser suite (`tools/this-week-tests/tw_pass38_browser.py`). **Not compared side by side in Access** (labelled "based on exported VBA, queries, SQL and browser tests").

| Form (menu) | State | Notes |
|---|---|---|
| Invoices by Week Report (Reports) | VERIFIED on isolated data | 14 week columns, Start / End lock, Previous / Now / Next, views, export titles |
| Margin by Week Report (Reports) | VERIFIED on isolated data | rows with a Null week-1 margin dropped (the VBA's own rule) |
| Check Weekly Rates (Reports) | VERIFIED on isolated data | seven queries ported; salesman combo is a WRITE: works on isolated DBs, refused (423) while the site is search-only; double-click to customer / employee / week |
| Employee Hours By Week (Admin) | VERIFIED on isolated data | 53 week columns, Run Filter 1 / 2, quarter / date / hours type / work hours, Show Dates, single-week column |
| Employee Hours By Month (Admin) | VERIFIED on isolated data | 12 month columns, same filters |
| Yearly Revenue (Admin) | VERIFIED on isolated data | customer x year crosstab, 15-year window, YTD caption, Years of No Business, Use Button / Search |
| Employee Review Search (Reports) | VERIFIED on isolated data | health-insurance notes column is restricted and never read; Notes / review-request links open the existing notes screen (not the filtered `_All` variants) |
| Full-Time Employees by Month (Admin) | PARTIAL: closed on real data | needs `tblEmployeeB.EmployeeExcludeFromReports` (EmployeeExcludeFromReports_Fill removes excluded employees); without it the counts would differ from Access, so the screen says so instead of showing numbers. Approval request: that single column (read-only). |
| Seamus Lien Summary (Reports) | BLOCKED | needs tblQBOpenInvoices (unpaid balance), tblProjectOwners (+ owner and general-contractor address columns) and the tblProject NOI / NOC document-link columns; none of them is approved. The earlier "buildable" estimate was wrong; the exact dependencies are in the Access queries qrySeamusLienSummaryReport_*. |

Known limits (not blocked, not fixed): the payroll-company permission join (qryPayrollCoOnSitePermissions) is not applied (shared website access); demo data has a single year, so multi-year behaviour of Yearly Revenue / Hours By Week is covered by the SQL tests, not by browser data; Hours By Week / Month use the default payroll company 0 (`SettingsBE.DefaultPayrollCoOnSiteID` is not approved).

## Round 45 status (2026-12-14) - complete functional verification (local commits, nothing pushed or deployed)

- **Button audit** (`this-week-button-audit.md`, regenerated by `button_audit.py`): 701 visible buttons on the destination forms (the round-43 figure of 771 also counted 70 font-definition blocks of the Access export). VERIFIED 105 (website control exists AND a suite presses it and asserts the effect), PARTIAL 191, BLOCKED 405, NOT IMPLEMENTED 0. The PARTIAL buttons are almost all on four large shared forms (Assigned Employee Search 51, Employee Data Entry 46, Sick Hours 33 view toggles of which the saved views not office-defined, Project Search 18) that earlier suites exercise but that have no per-button assertion yet, plus Tracking Search / Invoice Search (PDF needs the Chromium image, e-mail refused while write-back is off).
- **Sweep suite** `tw_pass39_buttons.py` (167 checks): presses every visible button of 14 forms and asserts the effect. It found and fixed three real defects: unsaved views left the Assigned Employee grid with 0 columns and made Save View a no-op; the modal notes window opened underneath the Review Search; Invoices by Week passed the wrong help key.
- **Review Search links**: Notes = all of the employee's notes (OpenArgs `..._All`); double-click on Review Requests = review notes only (note type 7) - the frmEmployeeNotesEdit Form_Load rule.
- **Direct Access comparisons** (`tools/access-compare`, details in the inventory): 0 differences on Yearly Revenue, Employee Review Search, Full-Time Employees by Month, Check Weekly Rates, Employee Hours By Week, Invoices / Margin by Week and on Access's week / month / quarter numbering (2015-2030). The VBA code itself is not run in Access; the saved queries are, in the VBA's order.
- **Visual**: the real Access forms opened in Form view: every control Access shows, on 10 forms (321 controls), matches the website within 1 px (position and size); screenshots of both in `visual-r45/`. Fonts, colours and pixel rendering were NOT compared pixel by pixel; the Access window size is the MDI window, not a design size, so window size is not compared.
- **Permissions**: the payroll-company permission join is now applied to 5 forms (see `this-week-approvals-and-permissions-r45.md`); remaining exposure = the shared-password identity.
- **Real-data rehearsal** (approved Computer 27 copy mirrored in local PostgreSQL, production shape 85 tables, search-only): all new routes 200, no server error, only permitted payroll companies, restricted columns unmapped, the salesman write answers 423, Full-Time Employees by Month closed with its message; Yearly Revenue (107,881 customers) answers in 3.7 s and the datasheet is virtualized.
