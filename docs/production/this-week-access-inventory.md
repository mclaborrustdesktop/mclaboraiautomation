# This Week - complete Access functionality inventory and parity (round 43, 2026-12-14)

Hierarchy: **Main screen (frmTrackingEdit) -> launcher menus / buttons -> destination form -> its controls -> actions / reports**. Local, not pushed, not deployed.
Sources: the Access front end `2026 12-05 MLS 5-46-4` as exported from the private copy on COMPUTER 27 (forms, queries, VBA, menu table), the website code and its tests.

## 1. Status vocabulary (two separate parities)
- **Functional parity**: VERIFIED = built, behavior ported from the Access VBA / queries, covered by a browser suite and a SQL cross-check on isolated data; PARTIAL = built but part of the data / action is unavailable or refused; BLOCKED = needs unapproved or restricted data (exactly named); NOT BUILT = approved data exists, not yet implemented; HIDDEN = not visible in Access, correctly absent.
- **Visual parity**: DESIGN-EXACT = the window is drawn from the form's own SaveAsText geometry (position, size, labels, fonts, colours, hidden controls) and the office's saved views; it has NOT been pixel-compared with a screenshot of Access (the Access window cannot be captured here), so no entry is marked 'pixel-identical'.
- **Compared in Access**: the office's own query logic was executed in a local Access file on the same isolated data and compared row by row. Done so far for: Sick Hours (345/345 rows, 0 differences) and Tracking Search By Week (17/17). Nothing else is claimed as 'compared in Access'.

## 2. Totals and denominators
| Level | Count |
|---|---|
| Controls of the main This Week form (frmTrackingEdit) | 336 (of which 91 hidden in Access, 245 visible) |
| ... buttons / toggle buttons among them | 136 |
| Launcher menu entries (5 combo boxes) | 93 (22 hidden in Access, 71 visible) |
| Distinct destination forms / reports of the visible entries | 40 |
| Visible buttons on those destination forms (from the Access exports; 1 destinations have no export on file: website pages) | 771 |

**Functional parity**
| Measure | Numerator | Denominator | % |
|---|---|---|---|
| Main-screen controls VERIFIED (visible controls) | 229 | 245 | 93.5 % |
| Main-screen controls VERIFIED + PARTIAL counted half | 236.5 | 245 | 96.5 % |
| Visible menu entries VERIFIED (incl. website pages) | 19 | 71 | 26.8 % |
| Visible menu entries VERIFIED or PARTIAL | 25 | 71 | 35.2 % |
| Visible menu entries BLOCKED by unavailable / restricted data | 37 | 71 | 52.1 % |
| Visible menu entries NOT BUILT although approved data exists | 9 | 71 | 12.7 % |
| Visible menu entries still PLACEHOLDER (message only) | 0 | 71 | 0.0 % |
| Destination-form buttons on BUILT forms (VERIFIED / PARTIAL entries) | 145 | 771 | 18.8 % |  (built = the form exists; each button's own test coverage is per suite, not per button)

**Visual parity (design-exact, not pixel-compared)**
| Measure | Numerator | Denominator | % |
|---|---|---|---|
| Main screen: controls positioned from the Access geometry | 245 | 245 | 100.0 % (the form is drawn from its export; fidelity of fonts / colours not pixel-compared) |
| Visible menu entries whose window is DESIGN-EXACT | 13 | 71 | 18.3 % |

### What the numbers do NOT say
The main-screen 'VERIFIED' count was established against the VBA behavior with browser suites and database audits on isolated data, not by running Access side by side; only the two items under 'Compared in Access' were executed in Access. Nothing here is 100 % Access parity.

## 3. Hierarchy
### 3.1 Main screen (frmTrackingEdit)
| Status | Controls | of which buttons |
|---|---|---|
| VERIFIED | 229 | 91 |
| PARTIAL | 15 | 10 |
| BLOCKED | 1 | 1 |
| HIDDEN in Access | 91 | 34 |

The 15 partial and 1 blocked controls are listed in `this-week-parity-report.md` (kept unchanged); the five launcher combo boxes are among the partial ones because the entries behind them are only partly built (section 3.2).

### 3.2 Launcher menus -> entries -> destination forms
#### cboSearch (23 entries)
| Entry | Destination form / report | Visible buttons | State | What is missing / note |
|---|---|---|---|---|
| All Contacts Search | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Customer Search | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| PPP Loans | - | - | HIDDEN | not visible in the Access launcher |
| D&B | - | - | HIDDEN | not visible in the Access launcher |
| Hold | - | - | HIDDEN | not visible in the Access launcher |
| Research | - | - | HIDDEN | not visible in the Access launcher |
| Deleted | - | - | HIDDEN | not visible in the Access launcher |
| Spare 1 | - | - | HIDDEN | not visible in the Access launcher |
| Spare 2 | - | - | HIDDEN | not visible in the Access launcher |
| Spare 3 | - | - | HIDDEN | not visible in the Access launcher |
| Health Care Customers | - | - | HIDDEN | not visible in the Access launcher |
| [Main] Employee Search 3 | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| [Sub Div 1] Recruit Employee Search | frmEmployeeSearch3 | - | HIDDEN | not visible in the Access launcher |
| [Sub Div 2] Research Employee Search | frmEmployeeSearch3 | - | HIDDEN | not visible in the Access launcher |
| [Sub Div 3] Hold Employee Search | frmEmployeeSearch3 | - | HIDDEN | not visible in the Access launcher |
| Health Care Employees | frmEmployeeSearch3 | - | HIDDEN | not visible in the Access launcher |
| [Main] Employee Search 3 NEW | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Permits Search | frmCustomerPermitsSearch | - | HIDDEN | not visible in the Access launcher |
| Employees in Tracking | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Invoice Search | - | - | PARTIAL | customer / week lists, contacts, notes built; PDF needs the Chromium image, e-mail refused (write-back OFF) |
| Current Jobs | frmProjectSearch | 20 | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Job Search | - | - | HIDDEN | not visible in the Access launcher |
| Phone Number Search | frmPhoneNumberSearch | 16 | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |

#### cboAdmin (28 entries)
| Entry | Destination form / report | Visible buttons | State | What is missing / note |
|---|---|---|---|---|
| UI Report | - | - | BLOCKED | tblPullDownUnemploymentRequest* tables |
| Accident Report Search | - | - | BLOCKED | tblProjectAccidentReports (+4 tables) |
| Vacation Hours Report | - | - | PARTIAL | built and tested on isolated data; closed on real data (VacationHours* columns and tblEmployeeVacationHours not approved) |
| Employee Hours By Week Report | frmEmployeeHoursByWeekSearch | 9 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Employee Hours By Month Report | frmEmployeeHoursByMonthSearch | 9 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Full-Time Employees by Month | frmFullTimeEmployeesByMonthSearch | 18 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Employee Health Ins By Month Report | frmEmployeeHealthInsuranceByMonthSearch | 26 | BLOCKED | tblPullDownHealthInsuranceFlags |
| Employee Advance Report | frmEmployeeAdvanceReportSearch | 14 | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| Insurance Certificate Request Search | frmCustomerInsuranceCertReqsSearch | 18 | BLOCKED | tblCustomerInsuranceCertReqs |
| Payroll Exclusions | - | - | BLOCKED | tblPayrollExclusions |
| Weekly Profit and Loss Report | frmWeeklyProfitAndLossReportSearch | - | HIDDEN | not visible in the Access launcher |
| Weekly Customer Margin Report | - | - | BLOCKED | tblCustomer.ExcludeFromMarginReport; tblTracking.SiteStateCityID / SiteName |
| Employee Research | frmEmployeeResearchSearch | 18 | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| Yearly Revenue | frmYearlyRevenueSearch | 18 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Newsletter Search | - | - | BLOCKED | tblNewsletterContacts |
| Email Addresses | frmAssignedEmployeeSearch | 55 | VERIFIED |  |
| Employee Licenses | frmAssignedEmployeeSearch | 55 | VERIFIED |  |
| Payroll Info Sent | frmAssignedEmployeeSearch | 55 | HIDDEN | not visible in the Access launcher |
| Health Ins | frmAssignedEmployeeSearch | 55 | BLOCKED | health-insurance records excluded |
| ID Drivers License | frmAssignedEmployeeSearch | 55 | BLOCKED | tblEmployee ID1-3 TitleID / ExpDate not approved |
| Interview Questions | frmAssignedEmployeeSearch | 55 | BLOCKED | tblEmployee.InterviewQuestions(+Notes) not approved |
| OSHA | frmAssignedEmployeeSearch | 55 | PARTIAL | EmOSHANotes not approved (column empty) |
| Resume or Work History | frmAssignedEmployeeSearch | 55 | BLOCKED | tblEmployee.ResumeOrWorkHistory(+Notes) not approved |
| Smart Phone | frmAssignedEmployeeSearch | 55 | VERIFIED |  |
| Face Meeting | frmAssignedEmployeeSearch | 55 | PARTIAL | FaceMeetingNotes not approved (column empty) |
| Tracking Search | frmIAndTSearch | 15 | PARTIAL | By Week built; invoice View / Print work read-only, PDF needs the Chromium image, e-mail refused (write-back OFF) |
| Compare Tracking Weeks | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Deleted Employees | frmAssignedEmployeeSearch | 55 | VERIFIED |  |

#### cboReports (32 entries)
| Entry | Destination form / report | Visible buttons | State | What is missing / note |
|---|---|---|---|---|
| Report Menu | - | - | BLOCKED | tblEmployeeAdjustments (payroll reports) |
| Accounts Receivable Report | frmAccountsReceivableSearch | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Active Customers | frmActiveCustomersSearch | 20 | VERIFIED |  |
| Seamus QB | frmQBOpenInvoices | 6 | BLOCKED | tblPullDownAging; tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Seamus Lien Summary | rptSeamusLienSummaryReport | 0 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Seamus NOI Report | - | - | HIDDEN | not visible in the Access launcher |
| Manpower Contact Report | frmManpowerContactSearch | 36 | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Invoices Contact Report | frmInvoicesContactSearch | 31 | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Verify Hours Contact Report | frmVerifyHoursContactSearch | 31 | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| NOC | - | - | BLOCKED | tblProjectOwners, tblPullDownRegMailResponses, tblPullDownStatusOfNOC |
| NOI | - | - | BLOCKED | tblProjectNOIFlagNotes, tblProjectOwners, tblPullDownCreditTermLimits, tblQBOpenInvoices |
| Check Weekly Rates | frmCheckWeeklyRatesSearch | 13 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Employee Bonus Expense Report | frmAccumulatedReferralSearch | 18 | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustments.EmployeeReferredID |
| Attendance | frmAssignedEmployeeSearch | 55 | VERIFIED |  |
| Sick Hours Report - All | frmSickHoursSearch | 35 | PARTIAL | used / balance / prior-year / zero-out / dollar columns need tblEmployeeSickHours (isolated data complete; empty on real data) |
| Job Orders Report | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Copy to Per Diem | frmCopyToPerDiem | 5 | BLOCKED | tblPullDownHealthInsurance; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteHealthInsuranceID; tblTracking.CustCity; tblTracking.CustEmail |
| Invoices by Week Report | frmInvoicesByWeekSearch | 14 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Margin by Week Report | frmMarginByWeekSearch | 11 | NOT BUILT (approved data available) | all tables and columns used are approved |
| OSHA Link Sent Report | frmOSHALinkSentReportSearch | 16 | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| Schooling Report | frmSchoolingReportSearch | 17 | BLOCKED | tblEmployeeSchooling |
| Tools Report | frmToolsReportSearch | 17 | BLOCKED | tblEmployeeTools |
| 401(k) Report | frmFour01KReportSearch | 21 | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KReceivedPackage; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KWeeklyPayment |
| Salesman Records - Customers | frmSalesmanRecordsCustomersSearch | - | HIDDEN | not visible in the Access launcher |
| Salesman Records - Employees | frmSalesmanRecordsEmployeesSearch | - | HIDDEN | not visible in the Access launcher |
| Last Contact | frmLastContactSearch | - | HIDDEN | not visible in the Access launcher |
| Insurance Certificate Request Report | frmCustomerInsuranceCertReqsReportSearch | 32 | BLOCKED | tblCustomerInsuranceCertReqs |
| Employee Review Search | frmEmployeeReviewSearch | 19 | NOT BUILT (approved data available) | all tables and columns used are approved |
| Job Address and WCC Changes | frmProjectSiteAddressAndWCCChangesSearch | 21 | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| WCC On Site | frmWCCOnSiteSearch | 20 | VERIFIED |  |
| Directions | frmDirectionsSearch | 20 | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTracking.SiteCity |
| Multiple Jobs per Employee | frmMultipleJobsPerEmployeeSearch | 25 | BLOCKED | tblTracking.SiteName |

#### cboJobApplication (5 entries)
| Entry | Destination form / report | Visible buttons | State | What is missing / note |
|---|---|---|---|---|
| Web App MLS | frmWebsiteApplication | 7 | BLOCKED | tblPullDownEmployeeContactTitles; tblPullDownHowReferred |
| New Employee MLS | frmEmployeeDataEntry | 48 | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| New SUB | frmEmployeeDataEntry | 48 | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Web App HSG | frmWebsiteApplicationHSG | 7 | BLOCKED | tblEmployeeReferences; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownRaces |
| Datapay App | frmDatapayApplication | 10 | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |

#### cboReports2 (5 entries)
| Entry | Destination form / report | Visible buttons | State | What is missing / note |
|---|---|---|---|---|
| Job Orders | - | - | VERIFIED (website page) | opens the website's own page, not the Access form layout |
| Available Manpower | - | - | HIDDEN | not visible in the Access launcher |
| Placeholders | frmTrackingReportSearch | 35 | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| Referral Agencies | frmTrackingReportSearch | 35 | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| Assignments | frmTrackingReportSearch | 35 | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |

### 3.3 Secondary forms of the built destinations (controls -> actions)
Each built window is generated from its SaveAsText export; its buttons are wired in the component named below and exercised by the named browser suite. Buttons that Access hides (Visible = False) stay hidden.
| Destination | Component | Suite | Actions available |
|---|---|---|---|
| frmAssignedEmployeeSearch (7 modes) | AssignedSearch.tsx | tw_pass34_browser.py | filter combos, work date / Current Week vs, views, export, refresh, edit hours / notes where Access allows |
| frmSickHoursSearch / frmVacationHoursSearch | HoursSearch.tsx | tw_pass35_browser.py | year / payroll co / name filters, Days Worked and First Date on Job fills, views, export; Vacation closed on real data |
| frmIAndTSearch (Tracking Search / Invoice Search) | HoursSearch.tsx | tw_pass35 / tw_pass36 | week and customer lists, contacts, view / print invoices (read-only), PDF (needs Chromium), e-mail refused |
| frmActiveCustomersSearch / frmWCCOnSiteSearch (new) | WeekSearch.tsx | tw_pass37_browser.py | ReportDateWE block (Previous / Now / Next / Refresh), five views, Clear Filters, Zero, Export View |
| Date fields (This Week and the Access-geometry forms) | AxDatePicker.tsx | tw_pass36_browser.py | mini calendar, keyboard entry, Friday snap |

## 4. Class A and Class B: where they stand
- Class A (frmAssignedEmployeeSearch modes and the eight other in-scope forms): built 11, blocked by data 12 (named above).
- Class B (outside the original This Week scope list, reachable from its menus): 36 visible/hidden entries over 34 forms; built now: 2; blocked by data: 25; not built although data is approved: 9.

## 4b. The partial and blocked controls of the main screen (kept, not hidden)
| Control | Page | Type | Status | Why |
|---|---|---|---|---|
| cmdRefreshHL | pagJobInfo | CommandButton | PARTIAL | cmdRefreshHL_Click: 'Please select an Assigned Customer before clicking Hyperlinks.' / 'This customer does not have a Customer Folder yet. ...' (Refresh of Hyperlinks Failed); RefreshCustomerHLAll for the eight contract companies (HLinkSalesContract / HLinkW9  |
| cmdImportEmployees | pagSAdmin | CommandButton | PARTIAL | frmEmployeeImportProcess + frmEmployeeImportMatchFields + frmEmployeeImport: Create (generated template), Browse (Reset? prompt, first worksheet, DefaultImportField matches), Match, Analyze (the two match checks, rows appended, blank rows deleted, BlankToNull, |
| cmdImportEmployeeCarriers | pagSAdmin | CommandButton | PARTIAL | frmEmployeeImportCarriersProcess (its geometry) + frmEmployeeImportCarriersMatchFields + frmEmployeeImportCarriers: Create (template), Browse (Reset? prompt, first worksheet, DefaultImportField matches), Analyze (holding rows emptied first, Row = Excel row, bl |
| cmdImportEmployeeNewAddresses | pagSAdmin | CommandButton | PARTIAL | frmEmployeeImportNewAddressesProcess + its two subforms: Create (generated template), Browse (Reset? prompt, first worksheet, DefaultImportField matches), Match, Analyze (the two match checks, rows appended, blank rows deleted, BlankToNull, the form's own anal |
| cmdImportCustomers3CNew | pagSAdmin | CommandButton | PARTIAL | frmCustomerImport3CNewProcess + its two subforms: Create (generated template), Browse (Reset? prompt, first worksheet, DefaultImportField matches), Match, Analyze (the two match checks, rows appended, blank rows deleted, BlankToNull, the form's own analysis, H |
| cmdImportCustomers | pagSAdmin | CommandButton | PARTIAL | frmCustomerImportProcess + its two subforms: Create (generated template), Browse (Reset? prompt, first worksheet, DefaultImportField matches), Match, Analyze (the two match checks, rows appended, blank rows deleted, BlankToNull, the form's own analysis, HideCo |
| cmdImportCustomers2C | pagSAdmin | CommandButton | PARTIAL | frmCustomerImport2CProcess + its two subforms: Create (generated template), Browse (Reset? prompt, first worksheet, DefaultImportField matches), Match, Analyze (the two match checks, rows appended, blank rows deleted, BlankToNull, the form's own analysis, Hide |
| cmdImportCustomers3C | pagSAdmin | CommandButton | PARTIAL | frmCustomerImport3CProcess + its two subforms: Create (generated template), Browse (Reset? prompt, first worksheet, DefaultImportField matches), Match, Analyze (the two match checks, rows appended, blank rows deleted, BlankToNull, the form's own analysis, Hide |
| cmdEmailTemplates | pagSAdmin | CommandButton | PARTIAL | frmEmailTemplates (its geometry) + frmEmailTemplatesList + frmQueryFieldNames + frmEmailTemplatesPreview: Type / Send Type / name filters, Up / Down / Delete with the selection rules, messages and renumbering (CANNOT Delete when a contact history uses the temp |
| cmdHLinkTimesheetBrowse |  | CommandButton | PARTIAL | cmdHLinkTimesheetBrowse_Click: no current employee row -> nothing; cursor not on HL / HL CV -> 'Please place your cursor on the HL or HL CV field that you would like to select a file for.' (Browse for Timesheet File); then a file dialog. Access stores the path |
| cboSearch |  | ComboBox | PARTIAL | PARTIAL (round 39 counts). The launcher itself is identical to Access (list from tblPullDownTrackingReports, Active = True, heading row, separators, Select Case items, Eval of the stored function, the failure message). Of its 23 entries 15 are hidden in Access |
| cboReports |  | ComboBox | PARTIAL | PARTIAL (round 39 counts). The launcher itself is identical to Access (list from tblPullDownTrackingReports, Active = True, heading row, separators, Select Case items, Eval of the stored function, the failure message). Of its 32 entries 4 are hidden in Access  |
| cboJobApplication |  | ComboBox | PARTIAL | PARTIAL (round 39 counts). The launcher itself is identical to Access (list from tblPullDownTrackingReports, Active = True, heading row, separators, Select Case items, Eval of the stored function, the failure message). Of its 5 entries 0 are hidden in Access ( |
| cboAdmin |  | ComboBox | PARTIAL | PARTIAL (round 39 counts). The launcher itself is identical to Access (list from tblPullDownTrackingReports, Active = True, heading row, separators, Select Case items, Eval of the stored function, the failure message). Of its 28 entries 2 are hidden in Access  |
| cmdWCCPayrollSalesReportByCustomer |  | CommandButton | BLOCKED | Round 26: BUILT AND TESTED ON ISOLATED DATA, CLOSED ON REAL DATA. The button opens frmWCCPayrollReportByCustomerSearch (SetStateID Null, SetAddressStateType 2, SetPayrollCoOnSiteID Null, Start = End = txtAssignDate) drawn from the Access geometry with the offi |
| cboReports2 |  | ComboBox | PARTIAL | PARTIAL (round 39 counts). The launcher itself is identical to Access (list from tblPullDownTrackingReports, Active = True, heading row, separators, Select Case items, Eval of the stored function, the failure message). Of its 5 entries 1 are hidden in Access ( |

## 5. Next implementation batches (data is approved; Access query logic read)
- Employee Hours By Week Report (frmEmployeeHoursByWeekSearch)
- Employee Hours By Month Report (frmEmployeeHoursByMonthSearch)
- Full-Time Employees by Month (frmFullTimeEmployeesByMonthSearch)
- Yearly Revenue (frmYearlyRevenueSearch)
- Seamus Lien Summary (rptSeamusLienSummaryReport)
- Check Weekly Rates (frmCheckWeeklyRatesSearch)
- Invoices by Week Report (frmInvoicesByWeekSearch)
- Margin by Week Report (frmMarginByWeekSearch)
- Employee Review Search (frmEmployeeReviewSearch)
