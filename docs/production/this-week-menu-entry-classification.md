# This Week launcher menus - the entries that answer "belongs to another module" (2026-12-13)

Sources: the Access design (private copy of the office front end; design export only, no table rows read), tblPullDownTrackingReports as mirrored
(backend/app/_data/tracking_menus.json), the VBA of frmTrackingEdit (cboSearch_AfterUpdate, cboAdmin_AfterUpdate, cboReports_AfterUpdate,
cboJobApplication_AfterUpdate, cboReports2_Click) and docs/production/this-week-scope.md.

## 1. The count: 76 was too high

The five combo boxes hold 116 rows in tblPullDownTrackingReports: 5 heading rows, 18 separators and 93 entries.
Of the 93 entries, 22 are NOT shown in Access at all (Active = False, or cboSearch's design RowSource excludes them with a Not In list), 13 open a real website page or report, and 58 are visible in Access and answer the message on the website.
The earlier figure of 76 also counted hidden entries (it ignored Active and the Not In list). The correct number is 58.

## 2. Classification

| Class | Meaning | Entries |
|---|---|---|
| A | visible in Access; opens a form that this-week-scope.md lists as in scope (reachable from This Week, required for parity); not built yet | 22 |
| B | visible in Access; opens a form of another module that the scope document never listed (Payroll, Invoicing, Health, Commissions, Jobs ...). Reachable from This Week but outside the agreed list: Ray's decision | 36 |
| C | hidden in the original Access workflow (not in the combo) | 22 |

No entry is counted as verified. All 46 target forms and reports exist in the Access file (840 forms and 142 reports were read by name), so none is a dead link.
B is not a statement that the form is unimportant: the scope document names only the large data-entry modules as a separate decision; these search / report forms were
never listed either way, so they are held here until Ray decides.

## 3. All visible entries that show the message

| Combo | Entry | Opens (Access) | Access module group | Class | Behind it |
|---|---|---|---|---|---|
| cboAdmin | UI Report | frmUnemploymentRequests | Health insurance / benefits / unemployment | A | frmUnemploymentRequestContacts; 2+ queries; 32 controls |
| cboAdmin | Accident Report Search | frmProjectAccidentReportSearch | Jobs / projects | A | frmProjectAccidentReportSearchHolding; 9+ queries; 53 controls |
| cboAdmin | Vacation Hours Report | frmVacationHoursSearch |  | A | frmVacationHoursSearchHolding; 12+ queries; 44 controls |
| cboAdmin | Payroll Exclusions | frmPayrollExclusions | Payroll | A | no subform; 5+ queries; 7 controls |
| cboAdmin | Weekly Customer Margin Report | frmWeeklyCustomerMarginReportSearch |  | A | frmWeeklyCustomerMarginReportSearchHolding; 12+ queries; 42 controls |
| cboAdmin | Newsletter Search | frmNewsletterSearch | Reports menu, e-mail/letter templates, mail merge | A | frmNewsletterSearchHolding; 3+ queries; 37 controls |
| cboAdmin | Email Addresses | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | Employee Licenses | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | Health Ins | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | ID Drivers License | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | Interview Questions | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | OSHA | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | Resume or Work History | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | Smart Phone | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | Face Meeting | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboAdmin | Tracking Search | frmIAndTSearch | Unclassified | A | frmIAndTSearchCustomerContacts, frmIAndTSearchHolding; 5+ queries; 31 controls |
| cboAdmin | Deleted Employees | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboReports | Report Menu | frmReports | Reports menu, e-mail/letter templates, mail merge | A | no subform; 5+ queries; 68 controls |
| cboReports | NOC | frmNoticeOfContractSearch |  | A | frmNoticeOfContractSearchHolding; 1+ queries; 38 controls |
| cboReports | NOI | frmNoticeOfIdentificationSearch |  | A | frmNoticeOfIdentificationSearchHolding, frmNoticeOfIdentificationSearchOfficeStaffActivity, frmNoticeOfIdentificationSearchSalesman; 12+ queries; 120 controls |
| cboReports | Attendance | frmAssignedEmployeeSearch | Employees | A | frmAssignedEmployeeSearchHolding; 12+ queries; 96 controls |
| cboReports | Sick Hours Report - All | frmSickHoursSearch | Weekly tracking / assignments / dispatch | A | frmSickHoursSearchHolding; 12+ queries; 46 controls |
| cboAdmin | Employee Hours By Week Report | frmEmployeeHoursByWeekSearch |  | B | frmEmployeeHoursByWeekSearchHolding; 11+ queries; 27 controls |
| cboAdmin | Employee Hours By Month Report | frmEmployeeHoursByMonthSearch |  | B | frmEmployeeHoursByMonthSearchHolding; 11+ queries; 26 controls |
| cboAdmin | Full-Time Employees by Month | frmFullTimeEmployeesByMonthSearch |  | B | frmFullTimeEmployeesByMonthSearchHolding; 12+ queries; 26 controls |
| cboAdmin | Employee Health Ins By Month Report | frmEmployeeHealthInsuranceByMonthSearch | Workers' comp / insurance / certificates / accident reports | B | frmEmployeeHealthInsuranceByMonthSearchHolding; 0+ queries; 38 controls |
| cboAdmin | Employee Advance Report | frmEmployeeAdvanceReportSearch | Payroll | B | frmEmployeeAdvanceReportSearchHolding; 6+ queries; 20 controls |
| cboAdmin | Insurance Certificate Request Search | frmCustomerInsuranceCertReqsSearch |  | B | frmCustomerInsuranceCertReqsSearchHolding; 2+ queries; 29 controls |
| cboAdmin | Employee Research | frmEmployeeResearchSearch | Imports, research, mileage, tools, other | B | frmEmployeeResearchSearchHolding; 3+ queries; 29 controls |
| cboAdmin | Yearly Revenue | frmYearlyRevenueSearch |  | B | frmYearlyRevenueSearchHolding; 12+ queries; 38 controls |
| cboJobApplication | Web App MLS | frmWebsiteApplication |  | B | frmWebsiteApplicationData; 0+ queries; 59 controls |
| cboJobApplication | Web App HSG | frmWebsiteApplicationHSG |  | B | frmWebsiteApplicationDataHSG, frmWebsiteApplicationEmployeeReferencesHSG; 0+ queries; 76 controls |
| cboJobApplication | Datapay App | frmDatapayApplication | Imports, research, mileage, tools, other | B | frmDatapayApplicationData, frmDatapayApplicationPayrollCoOnSite; 0+ queries; 79 controls |
| cboReports | Active Customers | frmActiveCustomersSearch | Customers | B | frmActiveCustomersSearchHolding; 2+ queries; 30 controls |
| cboReports | Seamus QB | frmQBOpenInvoices | Invoicing / accounts receivable / payments / deposits / QuickBooks | B | no subform; 8+ queries; 35 controls |
| cboReports | Seamus Lien Summary | rptSeamusLienSummaryReport | Jobs / projects | B | no subform; 0+ queries; 21 controls |
| cboReports | Manpower Contact Report | frmManpowerContactSearch |  | B | frmManpowerContactSearchHolding; 3+ queries; 57 controls |
| cboReports | Invoices Contact Report | frmInvoicesContactSearch | Invoicing / accounts receivable / payments / deposits / QuickBooks | B | frmInvoicesContactSearchHolding; 2+ queries; 50 controls |
| cboReports | Verify Hours Contact Report | frmVerifyHoursContactSearch |  | B | frmVerifyHoursContactSearchHolding; 2+ queries; 50 controls |
| cboReports | Check Weekly Rates | frmCheckWeeklyRatesSearch | Payroll | B | frmCheckWeeklyRatesSearchHolding; 12+ queries; 24 controls |
| cboReports | Employee Bonus Expense Report | frmAccumulatedReferralSearch | Sales commissions / clusters / referral agencies | B | frmAccumulatedReferralSearchHolding; 8+ queries; 25 controls |
| cboReports | Copy to Per Diem | frmCopyToPerDiem | Unclassified | B | no subform; 8+ queries; 15 controls |
| cboReports | Invoices by Week Report | frmInvoicesByWeekSearch | Weekly tracking / assignments / dispatch | B | frmInvoicesByWeekSearchHolding; 1+ queries; 26 controls |
| cboReports | Margin by Week Report | frmMarginByWeekSearch | Weekly tracking / assignments / dispatch | B | frmMarginByWeekSearchHolding; 0+ queries; 22 controls |
| cboReports | OSHA Link Sent Report | frmOSHALinkSentReportSearch | Reports menu, e-mail/letter templates, mail merge | B | frmOSHALinkSentReportSearchHolding; 2+ queries; 23 controls |
| cboReports | Schooling Report | frmSchoolingReportSearch | Reports menu, e-mail/letter templates, mail merge | B | frmSchoolingReportSearchHolding; 6+ queries; 24 controls |
| cboReports | Tools Report | frmToolsReportSearch | Reports menu, e-mail/letter templates, mail merge | B | frmToolsReportSearchHolding; 6+ queries; 24 controls |
| cboReports | 401(k) Report | frmFour01KReportSearch | Payroll | B | frmFour01KReportSearchHolding; 9+ queries; 29 controls |
| cboReports | Insurance Certificate Request Report | frmCustomerInsuranceCertReqsReportSearch |  | B | frmCustomerInsuranceCertReqsReportSearchHolding; 12+ queries; 54 controls |
| cboReports | Employee Review Search | frmEmployeeReviewSearch |  | B | frmEmployeeReviewSearchHolding; 12+ queries; 25 controls |
| cboReports | Job Address and WCC Changes | frmProjectSiteAddressAndWCCChangesSearch |  | B | frmProjectSiteAddressAndWCCChangesSearchHolding; 9+ queries; 36 controls |
| cboReports | WCC On Site | frmWCCOnSiteSearch |  | B | frmWCCOnSiteSearchHolding; 2+ queries; 30 controls |
| cboReports | Directions | frmDirectionsSearch | Weekly tracking / assignments / dispatch | B | frmDirectionsSearchHolding; 6+ queries; 32 controls |
| cboReports | Multiple Jobs per Employee | frmMultipleJobsPerEmployeeSearch |  | B | frmMultipleJobsPerEmployeeSearchHolding; 3+ queries; 38 controls |
| cboReports2 | Placeholders | frmTrackingReportSearch |  | B | frmTrackingReportSearchHolding; 12+ queries; 60 controls |
| cboReports2 | Referral Agencies | frmTrackingReportSearch |  | B | frmTrackingReportSearchHolding; 12+ queries; 60 controls |
| cboReports2 | Assignments | frmTrackingReportSearch |  | B | frmTrackingReportSearchHolding; 12+ queries; 60 controls |
| cboSearch | Phone Number Search | frmPhoneNumberSearch |  | B | frmPhoneNumberSearchHolding; 0+ queries; 22 controls |

## 4. Hidden in Access (class C)

| Combo | Entry | Why |
|---|---|---|
| cboAdmin | Payroll Info Sent | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Job Search | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboReports | Seamus NOI Report | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboReports | Salesman Records - Customers | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboAdmin | Weekly Profit and Loss Report | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboReports | Salesman Records - Employees | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboReports | Last Contact | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | [Sub Div 1] Recruit Employee Search | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Health Care Employees | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | PPP Loans | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | D&B | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Hold | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Research | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | [Sub Div 3] Hold Employee Search | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | [Sub Div 2] Research Employee Search | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Deleted | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboReports2 | Available Manpower | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Spare 1 | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Spare 2 | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Spare 3 | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Health Care Customers | tblPullDownTrackingReports.Active = False: the entry is not in the combo's RowSource |
| cboSearch | Permits Search | excluded by the combo's design RowSource (Not In list) |

## 5. Class A: what each needs to become functional

Each class A entry is an Access search / report screen: an unbound form that fills a `...Holding` subform through append / update queries and then opens a report or exports.
A faithful rebuild needs, per form: its layout (design export), the Holding subform and its saved views (tblDatasheetColumnInfo), every query listed below ported to the
website's SQL, the report layouts it opens, approved mirror columns for every table those queries read, and tests. No table or column was approved or added in this pass.

### frmAssignedEmployeeSearch
- Opened by: cboAdmin > Employee Licenses, cboAdmin > Health Ins, cboAdmin > ID Drivers License, cboAdmin > OSHA, cboAdmin > Smart Phone, cboAdmin > Resume or Work History, cboAdmin > Interview Questions, cboAdmin > Face Meeting, cboAdmin > Email Addresses, cboAdmin > Deleted Employees, cboReports > Attendance
- Access function / OpenAForm: OpenAForm("frmAssignedEmployeeSearch",Null,"Employee Licenses",False)
- Subform(s): frmAssignedEmployeeSearchHolding; reports: through the form's own VBA
- RecordSource: unbound (rows come from the Holding subform)
- Queries (12 listed): qryAssignedEmployeeSearchHoldingEmployeeWeekTotalHours_Append, qryAssignedEmployeeSearchHoldingUpdate_AppendEmployeeNotesCount, qryAssignedEmployeeSearchHolding_Append, qryAssignedEmployeeSearchHolding_AppendAttendance, qryAssignedEmployeeSearchHolding_AppendDeletedEmployees, qryAssignedEmployeeSearchHolding_AppendDeletedEmployeesTracking, qryAssignedEmployeeSearchHolding_AppendDirections, qryAssignedEmployeeSearchHolding_AppendEmailAddresses, qryAssignedEmployeeSearchHolding_AppendEmployeeLicenses, qryAssignedEmployeeSearchHolding_AppendEmployeeWorkHistory, qryAssignedEmployeeSearchHolding_AppendEmployeeWorkHistoryWH, qryAssignedEmployeeSearchHolding_AppendEmployeeWorkHistoryWeek
- Size: 96 controls, 9096 lines of exported design / VBA

### frmIAndTSearch
- Opened by: cboAdmin > Tracking Search
- Access function / OpenAForm: OpenAForm("frmIAndTSearch", Null, "Tracking Search", False)
- Subform(s): frmIAndTSearchCustomerContacts, frmIAndTSearchHolding; reports: rptAddressPage, rptInvoice
- RecordSource: unbound (rows come from the Holding subform)
- Queries (5 listed): qryIAndTSearchCustomerContacts_Append, qryIAndTSearchCustomerContacts_Append_Seg, qryIAndTSearchHolding_Append, qryIAndTSearchHolding_AppendByCustomerID, qryIAndTSearchHolding_AppendByWeek
- Size: 31 controls, 3238 lines of exported design / VBA

### frmNewsletterSearch
- Opened by: cboAdmin > Newsletter Search
- Access function / OpenAForm: Private NewsletterSearch()
- Subform(s): frmNewsletterSearchHolding; reports: through the form's own VBA
- RecordSource: unbound (rows come from the Holding subform)
- Queries (3 listed): qryNewsletterContactsImport_Duplicates, qryNewsletterSearchHolding_Append, qryNewsletterSearchHolding_UpdateFullName
- Size: 37 controls, 3700 lines of exported design / VBA

### frmNoticeOfContractSearch
- Opened by: cboReports > NOC
- Access function / OpenAForm: Private NoticeOfContractSearch()
- Subform(s): frmNoticeOfContractSearchHolding; reports: through the form's own VBA
- RecordSource: unbound (rows come from the Holding subform)
- Queries (1 listed): qryNoticeOfContractSearchHolding_Append
- Size: 38 controls, 2381 lines of exported design / VBA

### frmNoticeOfIdentificationSearch
- Opened by: cboReports > NOI
- Access function / OpenAForm: Private NoticeOfIdentificationSearch()
- Subform(s): frmNoticeOfIdentificationSearchHolding, frmNoticeOfIdentificationSearchOfficeStaffActivity, frmNoticeOfIdentificationSearchSalesman; reports: rptNoticeOfIdentificationReport, rptNoticeOfIdentificationSearch_Salesman
- RecordSource: unbound (rows come from the Holding subform)
- Queries (12 listed): qryNoticeOfIdentificationReportQBOpenInvoices_Append, qryNoticeOfIdentificationSearchHoldingUpdate_AppendNOIFlagNotesC, qryNoticeOfIdentificationSearchHolding_Append, qryNoticeOfIdentificationSearchHolding_AppendWithArchive, qryNoticeOfIdentificationSearchHolding_AppendWithArchive_wTerm, qryNoticeOfIdentificationSearchHolding_Append_wTerminated, qryNoticeOfIdentificationSearchHolding_UpdateContractWith, qryNoticeOfIdentificationSearchHolding_UpdateCustomerSinceDays, qryNoticeOfIdentificationSearchHolding_UpdateLegalStatus, qryNoticeOfIdentificationSearchHolding_UpdateMisc, qryNoticeOfIdentificationSearchHolding_UpdateNOIFlagNotesCount, qryNoticeOfIdentificationSearchHolding_UpdateNewArchiveA
- Size: 120 controls, 10169 lines of exported design / VBA

### frmPayrollExclusions
- Opened by: cboAdmin > Payroll Exclusions
- Access function / OpenAForm: Private PayrollExclusions()
- Subform(s): none; reports: through the form's own VBA
- RecordSource: SELECT tblPayrollExclusions.* FROM tblPayrollExclusions ORDER BY tblPa
- Queries (5 listed): qryEmpl, qryEmployeePayrol, qryEmployeePayrollC, qryEmployeePayrollCoOnSite_P, qryEmployeePayrollCoOnSite_PayrollExclusio
- Size: 7 controls, 654 lines of exported design / VBA

### frmProjectAccidentReportSearch
- Opened by: cboAdmin > Accident Report Search
- Access function / OpenAForm: Private AccidentReportSearch()
- Subform(s): frmProjectAccidentReportSearchHolding; reports: rptSafetyMeetingReport
- RecordSource: unbound (rows come from the Holding subform)
- Queries (9 listed): qryProjectAccidentReportContactHistory_MaxNote_Append, qryProjectAccidentReportSearchHolding_Append, qryProjectAccidentReportSearchHolding_UpdateBenefitsStatus, qryProjectAccidentReportSearchHolding_UpdateContactHistoryNote, qryProjectAccidentReportSearchHolding_UpdateNumberAccidents, qryProjectAccidentReportSearchHolding_UpdateRegularOccupation, qryProjectAccidentReportSearchHolding_UpdateWOOWTD_A, qryProjectAccidentReportSearchHolding_UpdateWOOWTD_B, qryProjectAccidentReportSearchNumberAccidents_Append
- Size: 53 controls, 4079 lines of exported design / VBA

### frmReports
- Opened by: cboReports > Report Menu
- Access function / OpenAForm: Private ReportMenu()
- Subform(s): none; reports: through the form's own VBA
- RecordSource: unbound (rows come from the Holding subform)
- Queries (5 listed): qryCommissionReportData_Append, qryCommissionsReportDataSummaryAdjusted, qryEmployeesWithPayRateAndReferralAgency, qryPullDownReferralAgencies_WithState, qryReferralAgencyInvoice
- Size: 68 controls, 5610 lines of exported design / VBA

### frmSickHoursSearch
- Opened by: cboReports > Sick Hours Report - All
- Access function / OpenAForm: OpenAForm("frmSickHoursSearch", Null, "Sick Hours Report - All", False)
- Subform(s): frmSickHoursSearchHolding; reports: through the form's own VBA
- RecordSource: unbound (rows come from the Holding subform)
- Queries (12 listed): qryFirstEmployeeWorkDate_Append_SickHoursStartDate, qryFirstEmployeeWorkDate_Append_SickHoursStartDate_All, qryFirstEmployeeWorkDate_Update, qryPul, qryPullDown, qryPullDownPa, qryPullDownPayrol, qryPullDownPayrollCoOnSit, qryPullDownPayrollCoOnSite_, qryPullDownPayrollCoOnSite_Permis, qryPullDownPayrollCoOnSite_Permissi, qryPullDownPayrollCoOnSite_Permissions
- Size: 46 controls, 4183 lines of exported design / VBA

### frmUnemploymentRequests
- Opened by: cboAdmin > UI Report
- Access function / OpenAForm: Private UnemploymentRequests()
- Subform(s): frmUnemploymentRequestContacts; reports: through the form's own VBA
- RecordSource: SELECT tblUnemploymentRequestsHolding.*, Trim([EmFirstName] & \
- Queries (2 listed): qryUnemploymentRequestContacts_Append, qryUnemploymentRequests
- Size: 32 controls, 2753 lines of exported design / VBA

### frmVacationHoursSearch
- Opened by: cboAdmin > Vacation Hours Report
- Access function / OpenAForm: Private VacationHoursSearch()
- Subform(s): frmVacationHoursSearchHolding; reports: through the form's own VBA
- RecordSource: unbound (rows come from the Holding subform)
- Queries (12 listed): qryFirstEmployeeWorkDate_Append_VacationHoursStartDate, qryFirstEmployeeWorkDate_Append_VacationHoursStartDate_All, qryFirstEmployeeWorkDate_Update, qryPul, qryPullDown, qryPullDownPa, qryPullDownPayrol, qryPullDownPayrollCoOnSit, qryPullDownPayrollCoOnSite_, qryPullDownPayrollCoOnSite_Permis, qryPullDownPayrollCoOnSite_Permissi, qryPullDownPayrollCoOnSite_Permissions
- Size: 44 controls, 3310 lines of exported design / VBA

### frmWeeklyCustomerMarginReportSearch
- Opened by: cboAdmin > Weekly Customer Margin Report
- Access function / OpenAForm: Private WeeklyCustomerMarginReport()
- Subform(s): frmWeeklyCustomerMarginReportSearchHolding; reports: through the form's own VBA
- RecordSource: unbound (rows come from the Holding subform)
- Queries (12 listed): qryWeeklyCustomerMarginReportSearchData_Append, qryWeeklyCustomerMarginReportSearchData_DeleteCustomers, qryWeeklyCustomerMarginReportSearchData_UpdateEmGrossPayroll, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendCustomerS, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendFirstDayO, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendTotalEmp, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendTotalEmpJ, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendTotalEmpW, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendTotalPD, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendTotalPDJ, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendTotalPDW, qryWeeklyCustomerMarginReportSearchHoldingUpdate_AppendTotalSUB
- Size: 42 controls, 3818 lines of exported design / VBA

## 6. Effect on the parity report

The five launcher combo boxes stay Partially implemented: their dispatch is identical to Access and the entries above are the missing destinations.
Nothing was implemented, no placeholder was added and no entry is counted as verified.

## 7. Round 34 update (2026-12-13, LOCAL - not pushed, not deployed)

Built and tested locally (frmAssignedEmployeeSearch modes, backend app/assigned_modes.py, route /api/tracking/assigned-search/mode, AssignedSearch.tsx):
Employee Licenses, Email Addresses, Smart Phone, Attendance, Deleted Employees (Deleted Employees Tracking) - complete; Face Meeting and OSHA - complete except one
note column each that is not approved (FaceMeetingNotes, EmOSHANotes: shown empty and said so in the window title).
Health Ins, ID Drivers License, Interview Questions and Resume or Work History now say exactly which data is excluded / not approved instead of the generic
message; they are NOT built. The other class A destinations (Tracking Search, Report Menu, NOC, NOI, UI Report, Sick Hours, Vacation Hours, Payroll Exclusions,
Weekly Customer Margin, Newsletter Search, Accident Report Search) are not built yet. Status of every entry: docs/production/this-week-menu-class-b-and-a-status.md.
Note: cmdAction (OK) is Visible = False in the Access design of frmAssignedEmployeeSearch, so it is not reachable in any mode.

## 8. Round 35 update (2026-12-13, LOCAL - not pushed, not deployed)

- Sick Hours Report - All (frmSickHoursSearch): built (app/search_forms.py, GET /api/tracking/sick-hours, HoursSearch.tsx). Hours to date, earned sick hours
  (Int(regular / 30)), days worked, first date on the job, the Assign Year / Payroll Co / name filters, the 43 saved views, Save / Delete / Export View.
  NOT available: used, balance, prior-year, zero-out, dollars and open sick hours (need tblEmployeeSickHours, not approved) - returned empty, never as 0.
  EmAddress / EmDOB (selected by the Access holding table) are never read.
- Tracking Search (frmIAndTSearch, OpenArgs "Tracking Search"): built for the By Week mode (customer weeks of the This Week week: total, invoice number, salesman,
  margin, invoice note, sent by / on) with the name search, the 26 saved views and Export View. Not built: the Invoice Search customer / notes modes' customer
  contacts subform, Print / E-mail / Save-to-PDF invoices (rptInvoice, rptAddressPage) and the invoice-payments search.
- Vacation Hours Report (frmVacationHoursSearch): NOT built. Its employee set is tblEmployee WHERE VacationHoursStartDate Is Not Null and its used / balance come from
  tblEmployeeVacationHours; tblEmployee.VacationHoursStartDate / VacationHours / VacationHoursBlock and tblEmployeeVacationHours are not in the approved schema.
- The four remaining Assigned Employee Search modes (Health Ins, ID Drivers License, Interview Questions, Resume or Work History) each need unapproved data; none can be built.

## 9. Round 36 update (2026-12-13, LOCAL - not pushed, not deployed)

- Invoice Search (Search menu): corrected. The website sent this entry to the Accounts Receivable page; in Access it runs InvoiceSearch() = frmIAndTSearch "Invoice Search".
  It now opens frmIAndTSearch with the customer selector, contacts (flagship customer's contacts for a segmented / flagship customer), notes, saved views and
  By Customer / By Week lists. View, Print, E-mail and Save-to-PDF invoices run Access's own checks first ("Please select a Customer ...", "Please select some invoices using
  the Select column.") and then answer that write-back is OFF / the PDF renderer is not enabled. Contact order: the office sorts by CustomerContactSort (not approved) - first / last name is used.
- Vacation Hours Report: frmVacationHoursSearch built and tested on isolated data (employees with a start date, earned = Int(Regular / block), used by year, balance, dollars,
  Clear Filters, IPG default). Closed on real data with a message naming the missing columns.
- Sick Hours: used / balance / prior-year / zero-out / dollars / open sick hours are computed on isolated data; on real data they stay empty.
- The remaining class A entries were analysed at query level; each needs unapproved tables (listed in this-week-menu-class-b-and-a-status.md): Newsletter Search, NOC, NOI, Payroll Exclusions,
  Accident Report Search, Report Menu (tblEmployeeAdjustments), UI Report, Weekly Customer Margin Report (tblCustomer.ExcludeFromMarginReport; tblTracking.SiteStateCityID / SiteName).
  None can be built from approved data; no placeholder pages were added.
