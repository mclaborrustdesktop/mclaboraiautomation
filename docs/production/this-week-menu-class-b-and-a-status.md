# This Week launcher menus - class B destinations and class A status (round 36, 2026-12-13)

Class B = visible in Access, reachable from This Week, but the form belongs to another module and this-week-scope.md never listed it. Nothing below is built;
building any of it needs Ray's scope decision first. 'Office tables named by the form' lists only the linked office tables that appear directly in the form's own design / VBA and are NOT in the approved 85-table schema; the queries behind the form read more tables, and their full inventory needs one query-level export per form once Ray decides the scope. It is therefore a MINIMUM, not the full requirement
(local holding / view tables of the Access front end are not counted: they are computed on the website). Complexity is a rough size score (controls, queries, report layouts, lines of VBA), not an estimate in days.

## 1. Class B: 36 entries

| Menu | Entry | Access form | Module group | Office tables named by the form (not approved) | Subform | Queries | Controls | Complexity |
|---|---|---|---|---|---|---|---|---|
| cboAdmin | Employee Hours By Week Report | frmEmployeeHoursByWeekSearch |  | none | frmEmployeeHoursByWeekSearchHolding | 11+ | 27 | Low |
| cboAdmin | Employee Hours By Month Report | frmEmployeeHoursByMonthSearch |  | none | frmEmployeeHoursByMonthSearchHolding | 11+ | 26 | Low |
| cboAdmin | Full-Time Employees by Month | frmFullTimeEmployeesByMonthSearch |  | none | frmFullTimeEmployeesByMonthSearchHolding | 12+ | 26 | Low |
| cboAdmin | Employee Health Ins By Month Report | frmEmployeeHealthInsuranceByMonthSearch | Workers' comp / insurance / certificates / accident reports | none | frmEmployeeHealthInsuranceByMonthSearchHolding | 0+ | 38 | Low |
| cboAdmin | Employee Advance Report | frmEmployeeAdvanceReportSearch | Payroll | none | frmEmployeeAdvanceReportSearchHolding | 6+ | 20 | Low |
| cboAdmin | Insurance Certificate Request Search | frmCustomerInsuranceCertReqsSearch |  | none | frmCustomerInsuranceCertReqsSearchHolding | 2+ | 29 | Low |
| cboAdmin | Employee Research | frmEmployeeResearchSearch | Imports, research, mileage, tools, other | none | frmEmployeeResearchSearchHolding | 3+ | 29 | Low |
| cboAdmin | Yearly Revenue | frmYearlyRevenueSearch |  | none | frmYearlyRevenueSearchHolding | 12+ | 38 | Medium |
| cboJobApplication | Web App MLS | frmWebsiteApplication |  | none | frmWebsiteApplicationData | 0+ | 59 | Low |
| cboJobApplication | Web App HSG | frmWebsiteApplicationHSG |  | none | frmWebsiteApplicationDataHSG, frmWebsiteApplicationEmployeeReferencesHSG | 0+ | 76 | Low |
| cboJobApplication | Datapay App | frmDatapayApplication | Imports, research, mileage, tools, other | none | frmDatapayApplicationData, frmDatapayApplicationPayrollCoOnSite | 0+ | 79 | Low |
| cboReports | Active Customers | frmActiveCustomersSearch | Customers | none | frmActiveCustomersSearchHolding | 2+ | 30 | Low |
| cboReports | Seamus QB | frmQBOpenInvoices | Invoicing / accounts receivable / payments / deposits / QuickBooks | none | - | 8+ | 35 | Low |
| cboReports | Seamus Lien Summary | rptSeamusLienSummaryReport | Jobs / projects | none | - | 0+ | 21 | Low |
| cboReports | Manpower Contact Report | frmManpowerContactSearch |  | none | frmManpowerContactSearchHolding | 3+ | 57 | Low |
| cboReports | Invoices Contact Report | frmInvoicesContactSearch | Invoicing / accounts receivable / payments / deposits / QuickBooks | none | frmInvoicesContactSearchHolding | 2+ | 50 | Low |
| cboReports | Verify Hours Contact Report | frmVerifyHoursContactSearch |  | none | frmVerifyHoursContactSearchHolding | 2+ | 50 | Low |
| cboReports | Check Weekly Rates | frmCheckWeeklyRatesSearch | Payroll | none | frmCheckWeeklyRatesSearchHolding | 12+ | 24 | Low |
| cboReports | Employee Bonus Expense Report | frmAccumulatedReferralSearch | Sales commissions / clusters / referral agencies | none | frmAccumulatedReferralSearchHolding | 8+ | 25 | Low |
| cboReports | Copy to Per Diem | frmCopyToPerDiem | Unclassified | none | - | 8+ | 15 | Low |
| cboReports | Invoices by Week Report | frmInvoicesByWeekSearch | Weekly tracking / assignments / dispatch | none | frmInvoicesByWeekSearchHolding | 1+ | 26 | Low |
| cboReports | Margin by Week Report | frmMarginByWeekSearch | Weekly tracking / assignments / dispatch | none | frmMarginByWeekSearchHolding | 0+ | 22 | Low |
| cboReports | OSHA Link Sent Report | frmOSHALinkSentReportSearch | Reports menu, e-mail/letter templates, mail merge | none | frmOSHALinkSentReportSearchHolding | 2+ | 23 | Low |
| cboReports | Schooling Report | frmSchoolingReportSearch | Reports menu, e-mail/letter templates, mail merge | none | frmSchoolingReportSearchHolding | 6+ | 24 | Low |
| cboReports | Tools Report | frmToolsReportSearch | Reports menu, e-mail/letter templates, mail merge | none | frmToolsReportSearchHolding | 6+ | 24 | Low |
| cboReports | 401(k) Report | frmFour01KReportSearch | Payroll | none | frmFour01KReportSearchHolding | 9+ | 29 | Low |
| cboReports | Insurance Certificate Request Report | frmCustomerInsuranceCertReqsReportSearch |  | none | frmCustomerInsuranceCertReqsReportSearchHolding | 12+ | 54 | Medium |
| cboReports | Employee Review Search | frmEmployeeReviewSearch |  | none | frmEmployeeReviewSearchHolding | 12+ | 25 | Low |
| cboReports | Job Address and WCC Changes | frmProjectSiteAddressAndWCCChangesSearch |  | none | frmProjectSiteAddressAndWCCChangesSearchHolding | 9+ | 36 | Low |
| cboReports | WCC On Site | frmWCCOnSiteSearch |  | none | frmWCCOnSiteSearchHolding | 2+ | 30 | Low |
| cboReports | Directions | frmDirectionsSearch | Weekly tracking / assignments / dispatch | none | frmDirectionsSearchHolding | 6+ | 32 | Low |
| cboReports | Multiple Jobs per Employee | frmMultipleJobsPerEmployeeSearch |  | none | frmMultipleJobsPerEmployeeSearchHolding | 3+ | 38 | Low |
| cboReports2 | Placeholders | frmTrackingReportSearch |  | none | frmTrackingReportSearchHolding | 12+ | 60 | Medium |
| cboReports2 | Referral Agencies | frmTrackingReportSearch |  | none | frmTrackingReportSearchHolding | 12+ | 60 | Medium |
| cboReports2 | Assignments | frmTrackingReportSearch |  | none | frmTrackingReportSearchHolding | 12+ | 60 | Medium |
| cboSearch | Phone Number Search | frmPhoneNumberSearch |  | none | frmPhoneNumberSearchHolding | 0+ | 22 | Low |

36 entries open 34 distinct forms/reports. Several entries share one form (for example frmTrackingReportSearch is opened with a different title for each).

## 2. Class A: status after round 36

| Menu | Entry | Access form | Status | What is missing |
|---|---|---|---|---|
| cboReports | Attendance | frmAssignedEmployeeSearch | Built and tested | - |
| cboAdmin | Deleted Employees | frmAssignedEmployeeSearch | Built and tested | - |
| cboAdmin | Email Addresses | frmAssignedEmployeeSearch | Built and tested | - |
| cboAdmin | Employee Licenses | frmAssignedEmployeeSearch | Built and tested | - |
| cboAdmin | Face Meeting | frmAssignedEmployeeSearch | Built, partly | FaceMeetingNotes not approved (column shown empty) |
| cboAdmin | Health Ins | frmAssignedEmployeeSearch | Blocked: needs approval | health-insurance records (tblPullDownHealthInsurance + employee insurance data): excluded from the website |
| cboAdmin | ID Drivers License | frmAssignedEmployeeSearch | Blocked: needs approval | tblEmployee ID1/ID2/ID3 TitleID + ExpDate: not approved (identity documents) |
| cboAdmin | Interview Questions | frmAssignedEmployeeSearch | Blocked: needs approval | tblEmployee.InterviewQuestions + InterviewQuestionsNotes: not approved |
| cboAdmin | OSHA | frmAssignedEmployeeSearch | Built, partly | EmOSHANotes not approved (column shown empty) |
| cboAdmin | Resume or Work History | frmAssignedEmployeeSearch | Blocked: needs approval | tblEmployee.ResumeOrWorkHistory + ResumeOrWorkHistoryNotes: not approved |
| cboAdmin | Smart Phone | frmAssignedEmployeeSearch | Built and tested | - |
| cboAdmin | Tracking Search | frmIAndTSearch | Built, partly | By Week mode built; the Invoice Search modes are built (see Invoice Search); print / e-mail / PDF are refused while write-back is OFF |
| cboAdmin | Newsletter Search | frmNewsletterSearch | Blocked: needs approval | tblNewsletterContacts is not approved |
| cboReports | NOC | frmNoticeOfContractSearch | Blocked: needs approval | tblProjectOwners, tblPullDownRegMailResponses, tblPullDownStatusOfNOC are not approved |
| cboReports | NOI | frmNoticeOfIdentificationSearch | Blocked: needs approval | tblProjectNOIFlagNotes, tblProjectOwners, tblPullDownCreditTermLimits, tblQBOpenInvoices (QuickBooks) are not approved |
| cboAdmin | Payroll Exclusions | frmPayrollExclusions | Blocked: needs approval | tblPayrollExclusions is not approved |
| cboAdmin | Accident Report Search | frmProjectAccidentReportSearch | Blocked: needs approval | tblProjectAccidentReports, tblProjectAccidentReportContactHistory, tblPullDownProjectAccidentReportHistoryStatus, tblInsuranceCompanies, tblInsuranceCompanyClaimsAdjusters are not approved (accident / injury records) |
| cboReports | Report Menu | frmReports | Blocked: needs approval | its payroll reports read tblEmployeeAdjustments (not approved); the other reports of the menu are separate modules |
| cboReports | Sick Hours Report - All | frmSickHoursSearch | Built, partly | complete on isolated data; on real data the used / balance / prior-year / zero-out / dollar columns need tblEmployeeSickHours (not approved) and are shown empty |
| cboAdmin | UI Report | frmUnemploymentRequests | Blocked: needs approval | tblPullDownUnemploymentRequestContacts, tblPullDownUnemploymentRequestReasons, tblPullDownUnemploymentRequestReasonCont... are not approved |
| cboAdmin | Vacation Hours Report | frmVacationHoursSearch | Blocked: needs approval | built and tested on isolated data (frmVacationHoursSearch); closed on real data: tblEmployee.VacationHoursStartDate / VacationHours / VacationHoursBlock and tblEmployeeVacationHours are not approved (docs/production/this-week-sick-vacation-column-approval-request.md) |
| cboAdmin | Weekly Customer Margin Report | frmWeeklyCustomerMarginReportSearch | Blocked: needs approval | tblCustomer.ExcludeFromMarginReport (customers excluded from the report) and tblTracking.SiteStateCityID / SiteName are not approved; without the exclusion flag the figures would not match Access |

'Built and tested' = opens through its menu entry, loads its Access append query over the website data, its filter combo, sort, default saved view and refresh behave as in the VBA, and a browser suite
(tools/this-week-tests/tw_pass34_browser.py) plus a SQL cross-check (backend/tests/test_assigned_modes_r34.py) pass on isolated data. Not built yet / blocked entries still show a message;
they are NOT counted as working.
