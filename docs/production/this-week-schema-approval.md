# This Week rebuild - database access approval request

Approved read set today (committed baseline): **41 tables / 416 columns**. Proposed after the This Week rebuild: **93 tables / 1060 columns** - **52 new tables and 645 new columns** in total.

Nothing here is deployed and production access has not been expanded. Approving this list means the read-only SQL login
is granted SELECT on these tables and columns (tools/prod-check/proposed-grants-production.sql is regenerated from the same file).
Write permissions are a separate decision: production write-back stays OFF.

## Sensitive data

- The 19 sensitive columns (SSN, date of birth, bank account, I-9 / W-4, race, sex, citizenship, office passwords) remain **excluded**; none of them is in the proposed list.
- **Not requested:** tblEmployeeB COVID-19 vaccination status columns (Employees On Site report). They are health data; the website shows those columns blank until you decide.
- **Needs your explicit approval:** tblCustomer.CustPaymentStatusID, tblCustomerCustPaymentStatusNotes.CustomerCustPaymentStatusID, tblCustomerCustPaymentStatusNotes.CustomerCustPaymentStatusNote (health insurance notes / status on the employee-payroll company record, shown in the Job App Problems / T Sheets HL grid).

## Decisions recorded

- 2026-12-09: Ray approved tblCustomer.MailAddress and tblCustomerForeman.CustomerForemanEmail (This Week TrackingExport Customers / Jobs sheets and the job directions report).
- 2026-12-09: Ray approved tblPullDownReferralAgencies.PullDownReferralAgencyEmail, tblPullDownReferralAgencies.PullDownReferralAgencyTextMsgAddress, tblEmployee.EmCellCarrierID and the lookup table tblPullDownCellCarriers (7 columns) (This Week Referral Agencies tab Send as Text / Text Directions, TS History carrier and BuildTextMsgAddress).
- 2026-12-09: Ray approved the six round-12 items: tblPullDownTrackingReports (7 columns), tblConcurrentOfficeStaff (6), tblShortcuts (7), tblCustomer.CustomerProfileTypeID and CustomerShowInTracking (the This Week customer drop-down), tblEmployeeContacts.EmployeeContactTitleID (Send Directions contact history).
- 2026-12-10: Ray approved every item of docs/production/this-week-approval-list-round14.md (sections A-D). Round 13: the 12 tables, and these columns of existing tables - tblPullDownReferralAgencies Street / City / StateID / Zip / Phone / PrintName / PositionAtCompany / InvoiceNote (invoice report; BankName stays excluded); tblCustomerContacts CustomerContactKickback / KickbackTimes; tblEmployeeContacts CellCarrierID / EmailKickbackNotes / EmailKickbackCount / TextMsgAddressKickbackNotes / TextMsgAddressKickbackCount (kickbacks); tblCustomerWeeks InvoiceSentTake / Paid (Email Invoice); tblEmployee MaxTrackingID / MaxWeekEndingDate / EmployeeFolder and tblEmployeePayrollCoOnSite JobApplicationDate / MaxWeekEndingDate / MaxTrackingID / PayrollInfoSentUserName / PayrollInfoSentTimestamp / PayrollInfoSentNotes (Employee Quick Search; the health insurance columns of that table stay excluded); tblWccRates WccStateRate / WccPenalty / WccMLSCost / WccMLSMarkup / WccSS / WccMed / WccStateUI / WccEMAC / WccFedUI / WccBaseNumber / WccNotes / WccRate2015-WccRate2025 / WccRateHide (Wcc Rates).
- 2026-12-10 (same approval), round 14: the 5 tables, and these columns of existing tables - SettingsBE.BCCEmail (SendOutlookMessage Bcc on every Email Invoice / directions send), tblPullDownSalesman.PullDownSalesmanSeeCustomersID (the per-user customer rule 1 / 2 / 3; the salesman pay columns BaseSalary / PercentCommission / Commissionable stay unmapped), tblCustomer.CustomerIsSetUp (Customer Menu Customer Setup popup), tblProject.DoNotShowInTracking (the This Week job drop-down). tblContractWithPermissions is NOT requested: frmLogin rebuilds it from tblFeature 'Contract With' rows at every login, so the website reads the features instead.
- 2026-12-10: Ray approved tblEmployeeImportCarriersFields (11 columns) - the Import Employee Carriers field catalogue (frmEmployeeImportCarriersProcess: match list, default Excel headers, holding column, required fields, hidden columns); read only.
- PENDING (round 16, not approved yet): every item of docs/production/this-week-approval-list-round16.md - the six import field catalogues, tblPullDownHowReferred, tblPullDownWhereCustomerFound, tblCustomerPermits (written only), and the tblEmployee / tblEmployeeB / tblCustomer / tblCustomerContacts / tblPullDownCustomerTypes columns the six This Week imports read and write; and (round 17, section J) tblPullDownStateCities.PullDownStateCityValidated / PullDownStateCityNotes and tblPullDownStates.PullDownStateValidated (City and State validation).
- 2026-12-10 (round 18): the round-16 groups that need Ray's SEPARATE authorization are no longer requested at all - I1 employee addresses, I7 PPE loan amount / jobs saved, I10 customer contact carrier / text address / LinkedIn, H9 tblCustomerPermits (config.UNAUTHORIZED_FIELDS / _TABLES).

## New tables

| Table | Purpose on This Week |
|---|---|
| SettingsBE | S Admin Wcc Rates: ONLY SettingsBEID, WccRatesNotes and WCCRatesFilePath; every other SettingsBE column (logins, passwords) stays unmapped - approved by Ray 2026-12-10 |
| tblAlerts | Alerts written by day flags, End, Transfer and New Assignment (Alerts_Add) |
| tblConcurrentOfficeStaff | This Week header 'Users: ...' (basConcurrentOfficeStaff_Tracking) - office and web users see each other; the website writes its own rows - approved by Ray 2026-12-09 |
| tblCustomerBillRates | Grade Change: the customer's bill rate per grade |
| tblCustomerContactEmailAddressKickbacks | S Admin Cust Contact Kickbacks (frmCustomerContactEmailAddressKickbacksProcess): the shared list of bounced customer contact e-mails - approved by Ray 2026-12-10 |
| tblCustomerCustPaymentStatusNotes | Payment status history: New Assignment adds a row when a customer gets its first assignment |
| tblCustomerForeman | Job Info / MLS report / Status Flag notification: the job's foreman and phone |
| tblCustomerImport2CFields | S Admin Import Customers - 2 Contacts: the field catalogue (read only) - PENDING Ray's approval (round 16) |
| tblCustomerImport3CFields | S Admin Import Customers - 3 Contacts: the field catalogue (read only) - PENDING Ray's approval (round 16) |
| tblCustomerImport3CNewFields | S Admin Import Customers - 3 Contacts [NR]: the field catalogue (read only) - PENDING Ray's approval (round 16) |
| tblCustomerImportFields | S Admin Import Customers: the field catalogue (read only) - PENDING Ray's approval (round 16) |
| tblCustomerImportUpdateFields | Import to Update Hunter (frmCustomerImportUpdateProcess): the field catalogue - default Excel headers, the holding column, required fields (Missing <field>;) and hidden columns (read only) - approved by Ray 2026-12-10 |
| tblCustomerInvoicePayments | Invoice tab Email Invoice: payments per customer week for CalcOpenBalance / Paid (read only) - approved by Ray 2026-12-10 |
| tblCustomerWeeks | The customer's week: invoice number, lock, salesman, ready/sent stamps, verify/schedule stamps |
| tblEmailTemplateReports | S Admin Email/Text Templates Newsletter selection and Build: the newsletter layouts (HTML file name, form, image sizes) (read only) - approved by Ray 2026-12-10 |
| tblEmailTemplates | S Admin Email/Text Templates (frmEmailTemplates): the office's email / text / letter / postcard templates; read, and written when staff save, sort or delete templates - approved by Ray 2026-12-10 |
| tblEmployeeContactEmailAddressKickbacks | S Admin Employee Email Kickbacks: the shared list of bounced employee contact e-mails - approved by Ray 2026-12-10 |
| tblEmployeeContactTextMsgAddressKickbacks | S Admin Employee Text Kickbacks: bounced employee text addresses with the corrected cell / carrier (Remove/Fix) - approved by Ray 2026-12-10 |
| tblEmployeeImportCarriersFields | S Admin Import Employee Carriers (frmEmployeeImportCarriersProcess): the field catalogue - default Excel headers, the holding column, required fields and hidden columns (read only) - approved by Ray 2026-12-10 |
| tblEmployeeImportFields | S Admin Import Employees: the field catalogue (read only) - PENDING Ray's approval (round 16) |
| tblEmployeeImportNewAddressesFields | S Admin Import Employee New Addresses: the field catalogue (read only) - PENDING Ray's approval (round 16) |
| tblEmployeeS2Notes | S2 history (frmEmployeeS2NotesEdit) |
| tblHelpTopics | Help button on every This Week window (frmHelpTopics, OpenHelpTopics): the office help topics; read, and written when staff edit topics - approved by Ray 2026-12-10 |
| tblOfficeStaffNotes | Office Staff Notes (frmOfficeStaffNotes): notes between office staff, from / to / completed - approved by Ray 2026-12-10 |
| tblPayrollAdjustments | Send Live Check / No Live Check (T Sheets HL) |
| tblPayrollCoOnSitePermissions | Employee Quick Search payroll-company subform: which payroll companies on site each office staff member may see (read only) - approved by Ray 2026-12-10 |
| tblProjectGeneralContractors | Job Info: the job's general contractor |
| tblProjectWeeks | Create Project Week (New Assignment, Transfer, Add Future Assignments) |
| tblPullDownCellCarriers | TS History: the carrier list and text-gateway address (BuildTextMsgAddress) - approved by Ray 2026-12-09 |
| tblPullDownColors | Payroll company colors on the grid |
| tblPullDownContractWith_PayrollCoOnSite | New Assignment: which payroll companies may work for a customer (ComparePayrollCoOnSite) |
| tblPullDownCustPaymentStatus | Customer payment status list (the header Payment Status box; New = 3 for a first assignment) |
| tblPullDownEmailUsers | The sending mailbox for timesheet texts, verify and invoice e-mails |
| tblPullDownEmployeeProfileTypes | Employee Quick Search Profile Type column: the 10 profile type names (read only) - approved by Ray 2026-12-10 |
| tblPullDownEmployeeReviewTypes | Employee notes: review types (Request a Review) |
| tblPullDownExpenseTypes | Expense jobs (per diem) on the grid and in T Sheets HL |
| tblPullDownGCVerifyMethods | Job Info: GC verification method |
| tblPullDownGeneralContractors | Job Info: general contractor names |
| tblPullDownGrades | Grade / placeholder grades (New Assignment, Grade Change) |
| tblPullDownHealthInsurancePolicies | Office Staff Notes Health Insurance Calculator (frmHealthInsuranceCalculator): the company's health-plan price list - plan names and monthly costs only, no employee data (read only) - approved by Ray 2026-12-10 |
| tblPullDownHowReferred | S Admin Import Employees: How Referred by name (read only) - PENDING Ray's approval (round 16) |
| tblPullDownOSHA10Status | OSHA 10 status column |
| tblPullDownResearch | S Admin Wcc Rates RE-SEARCH list: research links per screen (read only) - approved by Ray 2026-12-10 |
| tblPullDownSalesmanSeeOtherSalesmen | This Week Assigned Cust / Customer Menu (FillOfficeStaffSalesman): the other salesmen whose customers a salesman also sees (read only) - approved by Ray 2026-12-10 |
| tblPullDownTimeTexts | Hours/Timesheet text templates (Send as Text, HL auto text) |
| tblPullDownTimes | Due time list (Verify / Invoice due date dialog) |
| tblPullDownTrackingReports | This Week menus (cboSearch / cboReports / cboJobApplication / cboAdmin / cboReports2 item lists) - approved by Ray 2026-12-09 |
| tblPullDownWhereCustomerFound | S Admin customer imports: the required Where Found list (read only) - PENDING Ray's approval (round 16) |
| tblReferralAgencyWeeks | Referral Agencies tab Invoice Report (frmReferralAgencyInvoicesSent / ReferralAgencyWeeks_Refresh): per agency per week, invoice e-mail / name / position / note and who sent it - approved by Ray 2026-12-10 |
| tblShortcuts | This Week Shortcuts button (frmShortcuts) - approved by Ray 2026-12-09 |
| tblWccRates | WCC rates: refresh, history update, per diem rate, the New Assignment WCC check |
| tblWccRatesAudit | S Admin Wcc Rates: basAudit copies of every inserted / updated / deleted tblWccRates row (written by the website, never read) - approved by Ray 2026-12-10 |

## Every new column

Access source = the This Week forms, queries, reports and modules whose exported text references the column.

| Table | Column | Type | Access source | Sensitivity |
|---|---|---|---|---|
| SettingsBE | BCCEmail | text | basEmailAndText, basMcLabor, fields_SettingsBE | personal contact data (already in the approved set for other columns) |
| SettingsBE | SettingsBEID | int | fields_SettingsBE | business data |
| SettingsBE | WCCRatesFilePath | text | frmWccRatesEdit, fields_SettingsBE | business data |
| SettingsBE | WccRatesNotes | text | frmWccRatesEdit, fields_SettingsBE | personal contact data (already in the approved set for other columns) |
| tblAlerts | Alert | text | frmTrackingEdit, frmTransferEmployee, basMcLabor | business data |
| tblAlerts | AlertCompletedTimestamp | datetime | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblAlerts | AlertCompletedUserName | text | frmAlertsEdit | personal contact data (already in the approved set for other columns) |
| tblAlerts | AlertID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblAlerts | AlertTimestamp | datetime | frmAlertsEdit, basMcLabor | business data |
| tblAlerts | AlertTypeID | int | frmAlertsEdit, basMcLabor | business data |
| tblAlerts | AlertUserName | text | basMcLabor | personal contact data (already in the approved set for other columns) |
| tblConcurrentOfficeStaff | ConcurrentOfficeStaffFormName | text | basConcurrentOfficeStaff_AccountsReceivableSearch, basConcurrentOfficeStaff_Tracking | personal contact data (already in the approved set for other columns) |
| tblConcurrentOfficeStaff | ConcurrentOfficeStaffID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblConcurrentOfficeStaff | CustomerID | int | frmTrackingEdit, frmTrackingEditCustomerNote, frmTrackingEditHolding, frmTrackingEditInvoiceNote (+168 more) | business data |
| tblConcurrentOfficeStaff | Initials | text | frmAssignedEmployeeSearch, frmCustomerImport3CNewProcess, frmCustomerSearch, frmEmployeesOnSitePerWeekSearch (+16 more) | business data |
| tblConcurrentOfficeStaff | OfficeStaffID | int | frmTrackingEdit, frmContractReportSearchHolding, frmCustomerDataEntry, frmCustomerSearch (+20 more) | business data |
| tblConcurrentOfficeStaff | WeekEndingDate | datetime | frmTrackingEdit, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmContractReportSearchHolding (+101 more) | business data |
| tblCustomer | Address | text | frmTrackingEdit, frmAllContactsSearch, frmAssignedEmployeeSearch, frmContractReportSearch (+59 more) | personal contact data (already in the approved set for other columns) |
| tblCustomer | AllowContractWith_PayrollCoID | int | frmCustomerDataEntry, frmCustomerSearch, _queries, basSegments (+1 more) | business data |
| tblCustomer | ContractLocation | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, _queries | business data |
| tblCustomer | ContractReportNote | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, _queries | personal contact data (already in the approved set for other columns) |
| tblCustomer | ContractSalesmanID | int | frmTrackingEdit, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateContractSalesman, qryEditSalesmanReportHolding_Append (+6 more) | business data |
| tblCustomer | CustInsuranceNote | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, _queries | personal contact data (already in the approved set for other columns) |
| tblCustomer | CustPaymentStatusID | int | frmTrackingEdit, frmCustomerDataEntry, frmNewAssignment, frmNoticeOfIdentificationSearch (+3 more) | customer credit standing - needs explicit approval |
| tblCustomer | CustomerFolder | text | frmTrackingEdit, frmContractReportSearchHolding, frmCustomerDataEntry, frmProjectDataEntry (+7 more) | business data |
| tblCustomer | CustomerIsSetUp | bool | frmCustomerSearch, _queries, aaa  Module1, basCustomerMenu (+2 more) | business data |
| tblCustomer | CustomerLicenseExpDate | datetime | frmCustomerDataEntry, frmCustomerImport3CNew, _queries, r16-queries (+1 more) | business data |
| tblCustomer | CustomerLicenseIssueDate | datetime | frmCustomerDataEntry, frmCustomerImport3CNew, _queries, r16-queries (+1 more) | business data |
| tblCustomer | CustomerLinkedInProfile | text | frmCustomerImport3CNew, _queries, r16-queries, r16-tables | business data |
| tblCustomer | CustomerNoCommunication | bool | frmCustomerDataEntry, frmCustomerSearch, _queries, aaa  Module1 (+4 more) | business data |
| tblCustomer | CustomerProfileTypeID | int | frmAllContactsSearch, frmCustomerDataEntry, frmCustomerImport2CProcess, frmCustomerImport3CProcess (+7 more) | business data |
| tblCustomer | CustomerShowInTracking | bool | _queries, basMcLabor, basSegments | business data |
| tblCustomer | CustomerUserFlag1 | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+4 more) | business data |
| tblCustomer | CustomerUserFlag8 | text | frmCustomerImport3CNewProcess, frmCustomerSearch, _queries, r16-queries | business data |
| tblCustomer | FlagshipCustomerID | int | frmTrackingEdit, frmCustomerDataEntry, frmCustomerSearch, frmIAndTSearch (+6 more) | business data |
| tblCustomer | HLinkGLxDate | text | frmTrackingEdit, frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateGSAlarm (+2 more) | business data |
| tblCustomer | HLinkGLxDateAMP | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateAMPAlarm, _queries | business data |
| tblCustomer | HLinkGLxDateHDE | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblCustomer | HLinkGLxDateHSG | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateHSGAlarm, _queries | business data |
| tblCustomer | HLinkGLxDateIPG | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateIPGAlarm, _queries (+1 more) | business data |
| tblCustomer | HLinkGLxDateISG | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateISGAlarm, _queries | business data |
| tblCustomer | HLinkGLxDateMLS | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateMLSAlarm, _queries | business data |
| tblCustomer | HLinkGLxDateT_R | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateT_RAlarm, _queries | business data |
| tblCustomer | HLinkSalesContract | text | frmTrackingEdit, frmContractReportSearch, frmContractReportSearchHolding, frmProjectDataEntry (+6 more) | business data |
| tblCustomer | HLinkSalesContractAMP | text | frmContractReportSearch, frmContractReportSearchHolding, frmProjectDataEntry, qryContractReportSearchHolding_Append (+2 more) | business data |
| tblCustomer | HLinkSalesContractHDE | text | frmProjectDataEntry | business data |
| tblCustomer | HLinkSalesContractHSG | text | frmContractReportSearch, frmContractReportSearchHolding, frmProjectDataEntry, qryContractReportSearchHolding_Append (+2 more) | business data |
| tblCustomer | HLinkSalesContractIPG | text | frmContractReportSearch, frmContractReportSearchHolding, frmProjectDataEntry, qryContractReportSearchHolding_Append (+2 more) | business data |
| tblCustomer | HLinkSalesContractISG | text | frmContractReportSearch, frmContractReportSearchHolding, frmProjectDataEntry, qryContractReportSearchHolding_Append (+2 more) | business data |
| tblCustomer | HLinkSalesContractMLS | text | frmContractReportSearch, frmContractReportSearchHolding, frmProjectDataEntry, qryContractReportSearchHolding_Append (+2 more) | business data |
| tblCustomer | HLinkSalesContractT_R | text | frmContractReportSearch, frmContractReportSearchHolding, frmProjectDataEntry, qryContractReportSearchHolding_Append (+2 more) | business data |
| tblCustomer | HLinkW9 | text | frmTrackingEdit, frmContractReportSearchHolding, qryContractReportSearchHolding_Append, _queries (+1 more) | business data |
| tblCustomer | HLinkW9AMP | text | qryContractReportSearchHolding_Append, _queries | business data |
| tblCustomer | HLinkW9HDE | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblCustomer | HLinkW9HSG | text | qryContractReportSearchHolding_Append, _queries | business data |
| tblCustomer | HLinkW9IPG | text | qryContractReportSearchHolding_Append, _queries | business data |
| tblCustomer | HLinkW9ISG | text | qryContractReportSearchHolding_Append, _queries | business data |
| tblCustomer | HLinkW9MLS | text | qryContractReportSearchHolding_Append, _queries | business data |
| tblCustomer | HLinkW9T_R | text | qryContractReportSearchHolding_Append, _queries | business data |
| tblCustomer | HLinkWCxDate | text | frmTrackingEdit, frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateGSAlarm (+2 more) | business data |
| tblCustomer | HLinkWCxDateAMP | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateAMPAlarm, _queries | business data |
| tblCustomer | HLinkWCxDateHDE | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblCustomer | HLinkWCxDateHSG | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateHSGAlarm, _queries | business data |
| tblCustomer | HLinkWCxDateIPG | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateIPGAlarm, _queries | business data |
| tblCustomer | HLinkWCxDateISG | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateISGAlarm, _queries | business data |
| tblCustomer | HLinkWCxDateMLS | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateMLSAlarm, _queries | business data |
| tblCustomer | HLinkWCxDateT_R | text | frmContractReportSearchHolding, qryContractReportSearchHolding_Append, qryContractReportSearchHolding_UpdateT_RAlarm, _queries | business data |
| tblCustomer | HunterID | int | frmContractReportSearchHolding, frmCustomerDataEntry, qryContractReportSearchHolding_Append, qryCustomer_UpdateCustomerImportUpdate (+4 more) | business data |
| tblCustomer | ImportNote | text | frmCustomerDataEntry, frmCustomerImport, frmCustomerImport2C, frmCustomerImport3C (+5 more) | personal contact data (already in the approved set for other columns) |
| tblCustomer | InternetSalesReadyID | int | frmCustomerContactEmailAddressKickbacksProcess, frmCustomerDataEntry, frmCustomerSearch, _queries (+3 more) | business data |
| tblCustomer | InternetSalesReadyTimestamp | datetime | frmCustomerContactEmailAddressKickbacksProcess, frmCustomerDataEntry, frmCustomerSearch, _queries (+2 more) | business data |
| tblCustomer | InternetSalesReadyUserName | text | frmCustomerDataEntry, frmCustomerSearch, _queries, aaa  Module1 (+1 more) | personal contact data (already in the approved set for other columns) |
| tblCustomer | LegalStatusID | int | frmCustomerDataEntry, frmNoticeOfIdentificationSearch, _queries, aaa  Module1 (+3 more) | business data |
| tblCustomer | MailAddress | text | frmCustomerImport, frmCustomerImport2C, frmCustomerImport2CProcess, frmCustomerImport3C (+17 more) | personal contact data (already in the approved set for other columns) |
| tblCustomer | MailCity | text | frmCustomerImport, frmCustomerImport2C, frmCustomerImport2CProcess, frmCustomerImport3C (+9 more) | business data |
| tblCustomer | MailState | text | frmCustomerImport, frmCustomerImport2C, frmCustomerImport2CProcess, frmCustomerImport3C (+8 more) | business data |
| tblCustomer | MailStateCityID | int | frmCustomerImport, frmCustomerImport2C, frmCustomerImport2CProcess, frmCustomerImport3C (+10 more) | business data |
| tblCustomer | MailStreet | text | frmCustomerImport, frmCustomerImport2C, frmCustomerImport2CProcess, frmCustomerImport3C (+9 more) | personal contact data (already in the approved set for other columns) |
| tblCustomer | MailZip | text | frmCustomerImport, frmCustomerImport2C, frmCustomerImport2CProcess, frmCustomerImport3C (+9 more) | personal contact data (already in the approved set for other columns) |
| tblCustomer | PayRateToBillRateMultiplierX1 | number | _queries, basMcLabor, basSegments | business data |
| tblCustomer | PayRateToBillRateMultiplierX2 | number | _queries, basMcLabor, basSegments | business data |
| tblCustomer | PayRateToBillRateMultiplierX3 | number | _queries, basMcLabor, basSegments | business data |
| tblCustomer | SegmentNumber | int | frmCustomerDataEntry, basMcLabor, basSegments | business data |
| tblCustomer | SendTimesheetsWithInvoice | bool | frmTrackingEdit, frmInvoicesSent, basSegments | business data |
| tblCustomer | SendTimesheetsWithVerify | bool | frmVerifySent, qryVerifySent_Append, _queries, basSegments | business data |
| tblCustomer | TotalByJobInvoice | bool | frmTrackingEdit, frmInvoicesSent, basSegments | business data |
| tblCustomer | UseTextA | bool | frmTrackingEdit, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmCustomerDataEntry (+2 more) | business data |
| tblCustomer | WhereCustomerFoundID | int | frmCustomerDataEntry, _queries, basSegments, r16-queries | business data |
| tblCustomerBillRates | BillRate | number | frmTrackingEdit, frmTrackingEditBillRates, frmTrackingEditCustomerWeeks, frmTrackingEditHolding (+28 more) | business data |
| tblCustomerBillRates | BillRateActive | bool | frmTrackingEditBillRates, basSegments | business data |
| tblCustomerBillRates | BillRateGrade | text | frmTrackingEditBillRates, frmTrackingEditHolding, frmHistoryUpdate, _queries (+2 more) | business data |
| tblCustomerBillRates | BillRateNote | text | frmTrackingEditBillRates, basSegments | personal contact data (already in the approved set for other columns) |
| tblCustomerBillRates | BillRateSort | int | frmTrackingEditBillRates, aaa  Module1, basSegments | business data |
| tblCustomerBillRates | BillRateTimestamp | datetime | frmTrackingEditBillRates, basSegments | business data |
| tblCustomerBillRates | BillRateUserName | text | frmTrackingEditBillRates, basSegments | personal contact data (already in the approved set for other columns) |
| tblCustomerBillRates | CustomerBillRateID | int | basSegments | business data |
| tblCustomerBillRates | CustomerID | int | frmTrackingEdit, frmTrackingEditCustomerNote, frmTrackingEditHolding, frmTrackingEditInvoiceNote (+171 more) | business data |
| tblCustomerContactEmailAddressKickbacks | CustomerContactEmail | text | frmTrackingEdit, frmTrackingEditCoContacts, frmTrackingEditCustomerContacts, frmAllContactsSearch (+20 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerContactEmailAddressKickbacks | CustomerContactEmailAddressKickbackID | int | frmCustomerContactEmailAddressKickbacks, frmCustomerContactEmailAddressKickbacksProcess | personal contact data (already in the approved set for other columns) |
| tblCustomerContactEmailAddressKickbacks | CustomerContactID | int | frmAllContactsSearch, frmCustomerContactEmailAddressKickbacks, frmCustomerContactEmailAddressKickbacksProcess, frmCustomerImport2CProcess (+8 more) | business data |
| tblCustomerContactEmailAddressKickbacks | CustomerID | int | frmTrackingEdit, frmTrackingEditCustomerNote, frmTrackingEditHolding, frmTrackingEditInvoiceNote (+169 more) | business data |
| tblCustomerContactEmailAddressKickbacks | RemovalStatus | text | frmCustomerContactEmailAddressKickbacks, frmCustomerContactEmailAddressKickbacksProcess, frmEmployeeContactEmailAddressKickbacks, frmEmployeeContactEmailAddressKickbacksProcess (+2 more) | business data |
| tblCustomerContacts | CustomerContactKickback | bool | frmCustomerContactEmailAddressKickbacksProcess, frmCustomerSearch, _queries, basCustomerRestore (+1 more) | business data |
| tblCustomerContacts | CustomerContactKickbackTimes | int | frmCustomerContactEmailAddressKickbacksProcess, frmCustomerSearch, _queries, basCustomerRestore (+1 more) | business data |
| tblCustomerContacts | CustomerContactSort | int | frmTrackingEditCoContacts, frmCustomerDataEntry, frmCustomerSearch, frmProjectDataEntry (+6 more) | business data |
| tblCustomerCustPaymentStatusNotes | CustomerCustPaymentStatusID | int | basMcLabor | customer credit standing - needs explicit approval |
| tblCustomerCustPaymentStatusNotes | CustomerCustPaymentStatusNote | text | basMcLabor | customer credit standing - needs explicit approval |
| tblCustomerCustPaymentStatusNotes | CustomerCustPaymentStatusNoteID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblCustomerCustPaymentStatusNotes | CustomerCustPaymentStatusNoteTimestamp | datetime | basMcLabor | business data |
| tblCustomerCustPaymentStatusNotes | CustomerCustPaymentStatusNoteUserName | text | basMcLabor | personal contact data (already in the approved set for other columns) |
| tblCustomerCustPaymentStatusNotes | CustomerID | int | frmTrackingEdit, frmTrackingEditCustomerNote, frmTrackingEditHolding, frmTrackingEditInvoiceNote (+168 more) | business data |
| tblCustomerForeman | CustomerForeman | text | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmProjectDataEntry (+12 more) | business data |
| tblCustomerForeman | CustomerForemanEmail | text | qryTrackingExportProjects, basTrackingExport | personal contact data (already in the approved set for other columns) |
| tblCustomerForeman | CustomerForemanID | int | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmProjectDataEntry (+11 more) | business data |
| tblCustomerForeman | CustomerForemanPhone | text | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmEmployeeSearch3 (+13 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerForeman | CustomerID | int | frmTrackingEdit, frmTrackingEditCustomerNote, frmTrackingEditHolding, frmTrackingEditInvoiceNote (+170 more) | business data |
| tblCustomerImport2CFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport2CFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport2CFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport2CFields | CustomerImport2CFieldID | int | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, r16-tables | business data |
| tblCustomerImport2CFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImport2CFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+3 more) | business data |
| tblCustomerImport2CFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport2CFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport2CFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImport2CFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+5 more) | business data |
| tblCustomerImport2CFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport3CFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport3CFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport3CFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport3CFields | CustomerImport3CFieldID | int | frmCustomerImport3CMatchFields, frmCustomerImport3CProcess, r16-tables | business data |
| tblCustomerImport3CFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImport3CFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+3 more) | business data |
| tblCustomerImport3CFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport3CFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport3CFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImport3CFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+5 more) | business data |
| tblCustomerImport3CFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport3CNewFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport3CNewFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport3CNewFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport3CNewFields | CustomerImport3CNewFieldID | int | frmCustomerImport3CNewMatchFields, frmCustomerImport3CNewProcess, r16-tables | business data |
| tblCustomerImport3CNewFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImport3CNewFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+3 more) | business data |
| tblCustomerImport3CNewFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImport3CNewFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImport3CNewFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImport3CNewFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+5 more) | business data |
| tblCustomerImport3CNewFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImportFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImportFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImportFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImportFields | CustomerImportFieldID | int | frmCustomerImportMatchFields, frmCustomerImportProcess, r16-queries, r16-tables | business data |
| tblCustomerImportFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+15 more) | business data |
| tblCustomerImportFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+4 more) | business data |
| tblCustomerImportFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImportFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImportFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImportFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+6 more) | business data |
| tblCustomerImportFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImportUpdateFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImportUpdateFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImportUpdateFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImportUpdateFields | CustomerImportUpdateFieldID | int | frmCustomerImportUpdateMatchFields, frmCustomerImportUpdateProcess, qryCustomerImportUpdateMatchFields_Repeats, r16-tables | business data |
| tblCustomerImportUpdateFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImportUpdateFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+3 more) | business data |
| tblCustomerImportUpdateFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblCustomerImportUpdateFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerImportUpdateFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblCustomerImportUpdateFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+5 more) | business data |
| tblCustomerImportUpdateFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerInvoicePayments | CustomerInvoicePayment | number | qryCustomerInvoicePaymentsSearchHolding_Append, qryCustomerInvoicePaymentsSearchHolding_Append_Customer, basAccountsReceivable, basInvoices | business data |
| tblCustomerInvoicePayments | CustomerInvoicePaymentID | int | qryCustomerInvoicePaymentsSearchHolding_Append, qryCustomerInvoicePaymentsSearchHolding_Append_Customer | business data |
| tblCustomerInvoicePayments | CustomerWeekID | int | frmTrackingEdit, frmTrackingDeleteFutureAssignments, qryCustomerInvoicePaymentsSearchData, qryCustomerInvoicePaymentsSearchData_Customer (+5 more) | business data |
| tblCustomerWeeks | AllHoursIn | bool | frmTrackingEditCustomerWeeksB, basCustomerMenu | business data |
| tblCustomerWeeks | AssignWeek | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditCustomerWeeksB, frmTrackingEditHolding (+79 more) | business data |
| tblCustomerWeeks | AssignYear | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditCustomerWeeksB, frmTrackingEditHolding (+88 more) | business data |
| tblCustomerWeeks | CustColorFlag | text | frmTrackingEdit, frmCustomerMenu, frmVerifySent, qryCustomerWeeks_UpdateCustColorFlag_TrackingExportImportHours (+4 more) | business data |
| tblCustomerWeeks | CustomerID | int | frmTrackingEdit, frmTrackingEditCustomerNote, frmTrackingEditHolding, frmTrackingEditInvoiceNote (+172 more) | business data |
| tblCustomerWeeks | CustomerWeekBillRateOTMultiplier | number | frmTrackingEditHolding, frmHistoryUpdate, _queries, basMcLabor (+1 more) | business data |
| tblCustomerWeeks | CustomerWeekContractWith_PayrollCoID | int | frmTrackingEdit, frmCustomerMenu, frmHistoryUpdate, frmInvoicesSent (+17 more) | business data |
| tblCustomerWeeks | CustomerWeekID | int | frmTrackingEdit, frmTrackingDeleteFutureAssignments, qryCustomerInvoicePaymentsSearchData, qryCustomerInvoicePaymentsSearchData_Customer (+5 more) | business data |
| tblCustomerWeeks | CustomerWeekPayRateToBillRateMultiplierX1 | number | _queries, basMcLabor | business data |
| tblCustomerWeeks | CustomerWeekPayRateToBillRateMultiplierX2 | number | _queries, basMcLabor | business data |
| tblCustomerWeeks | CustomerWeekPayRateToBillRateMultiplierX3 | number | _queries, basMcLabor | business data |
| tblCustomerWeeks | CustomerWeekSalesmanID | int | qryAssignedEmployeeSearchHolding_AppendJobAppProblems, qryEmployeesOnSitePerWeekSearchHolding_Append, qryJobDirections, qryJobDirectionsDirections (+10 more) | business data |
| tblCustomerWeeks | InvoiceAdjustment | number | qryCustomerInvoicePaymentsSearchHolding_Append, qryCustomerInvoicePaymentsSearchHolding_Append_Customer, basInvoices, rptInvoice (+3 more) | business data |
| tblCustomerWeeks | InvoiceAdjustmentNote | text | qryCustomerInvoicePaymentsSearchData, qryCustomerInvoicePaymentsSearchData_Customer, qryCustomerInvoicePaymentsSearchHolding_Append, qryCustomerInvoicePaymentsSearchHolding_Append_Customer (+4 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerWeeks | InvoiceNote | text | frmTrackingEditInvoiceNote, frmCustomerDataEntry, frmEditText, frmInvoicesSent (+5 more) | personal contact data (already in the approved set for other columns) |
| tblCustomerWeeks | InvoiceNum | text | frmTrackingEdit, frmReferralAgencyInvoicesSent, frmReports, frmSchedulesSent (+26 more) | business data |
| tblCustomerWeeks | InvoiceSent | bool | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmInvoicesSent, qryCustomerWeeks_UpdateReadyToInvoiceTrue (+1 more) | business data |
| tblCustomerWeeks | InvoiceSentTake | int | frmTrackingEdit | business data |
| tblCustomerWeeks | InvoiceSentTimestamp | datetime | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmInvoicesSent, _queries | business data |
| tblCustomerWeeks | InvoiceSentUserName | text | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmInvoicesSent, _queries | personal contact data (already in the approved set for other columns) |
| tblCustomerWeeks | InvoiceTotal | number | frmTrackingEdit, frmInvoicesSent, qryCustomerInvoicePaymentsSearchData, qryCustomerInvoicePaymentsSearchData_Customer (+5 more) | business data |
| tblCustomerWeeks | InvoiceYear | int | frmReferralAgencyInvoicesSent, frmReports, frmSchedulesSent, qryCustomerInvoicePaymentsSearchData (+17 more) | business data |
| tblCustomerWeeks | OpenBalance | number | frmTrackingEdit, frmInvoicesSent, frmNoticeOfIdentificationSearch, _queries (+5 more) | business data |
| tblCustomerWeeks | Paid | bool | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmProjectAccidentReportSearch (+6 more) | business data |
| tblCustomerWeeks | ReadyToInvoice | bool | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmInvoicesSent, qryCustomerWeeks_UpdateReadyToInvoiceTrue (+1 more) | business data |
| tblCustomerWeeks | ReadyToInvoiceTimestamp | datetime | frmTrackingEditCustomerWeeks, frmInvoicesSent, qryCustomerWeeks_UpdateReadyToInvoiceTrue, _queries | business data |
| tblCustomerWeeks | ReadyToInvoiceUserName | text | frmTrackingEditCustomerWeeks, frmInvoicesSent, qryCustomerWeeks_UpdateReadyToInvoiceTrue, _queries | personal contact data (already in the approved set for other columns) |
| tblCustomerWeeks | ScheduleSentTimestamp | datetime | frmTrackingEdit, frmSchedulesSent, qrySchedulesSentHolding_Append, _queries | business data |
| tblCustomerWeeks | VerifySentTimestamp1 | datetime | frmVerifySent, qryVerifySent_Append, _queries | business data |
| tblCustomerWeeks | VerifySentTimestamp2 | datetime | frmVerifySent, qryVerifySent_Append, _queries | business data |
| tblCustomerWeeks | VerifySentTimestamp3 | datetime | frmVerifySent, qryVerifySent_Append, _queries | business data |
| tblCustomerWeeks | VerifySentUserName1 | text | frmVerifySent, qryVerifySent_Append, _queries | business data |
| tblCustomerWeeks | VerifySentUserName2 | text | frmVerifySent, qryVerifySent_Append, _queries | business data |
| tblCustomerWeeks | VerifySentUserName3 | text | frmVerifySent, qryVerifySent_Append, _queries | business data |
| tblCustomerWeeks | WeekEndingDate | datetime | frmTrackingEdit, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmContractReportSearchHolding (+105 more) | business data |
| tblCustomerWeeks | WeekLocked | bool | frmTrackingEdit, qryCustomerWeeks_Unlocked, basMcLabor | business data |
| tblEmailTemplateReports | EmailTemplateReport | text | frmEmailTemplateReport01, frmEmailTemplates, qryEmailTemplateReports_Newsletter, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportForm | text | frmEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportHTML | text | frmNewsletterSearch, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportID | int | frmEmailTemplateReport01, frmEmailTemplates, frmNewsletterSearch, qryEmailTemplateReports_Newsletter (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageHeight1 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageHeight2 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageHeight3 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageHeight4 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageWidth1 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageWidth2 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageWidth3 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplateReports | EmailTemplateReportImageWidth4 | number | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplate | text | frmEmailTemplateReport01, frmEmailTemplates, frmEmailTemplatesList, frmNewsletterSearch (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateAddresses | text | frmEmailTemplates, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateAddressesBcc | text | frmEmailTemplates, frmNewsletterSearch, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateAddressesCc | text | frmEmailTemplates, frmNewsletterSearch, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateBody | text | frmEmailTemplates, frmEmailTemplatesPreview, frmNewsletterSearch, aaa  Module1 (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateCompanyAddress | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateFutureCallDays | int | frmEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateID | int | frmEmailTemplateReport01, frmEmailTemplates, frmEmailTemplatesList, frmEmailTemplatesPreview (+10 more) | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaption1 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaption2 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaption3 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaption4 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaptionLink1 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaptionLink2 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaptionLink3 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImageCaptionLink4 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImagePath1 | text | frmEmailTemplateReport01, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImagePath2 | text | frmEmailTemplateReport01, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImagePath3 | text | frmEmailTemplateReport01, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateImagePath4 | text | frmEmailTemplateReport01, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateLogoPath | text | frmEmailTemplates, frmNewsletterSearch | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateMonthYear | text | frmEmailTemplateReport01, frmEmailTemplates, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateQuery | text | frmEmailTemplates, frmEmailTemplatesPreview, frmNewsletterSearch, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateReportID | int | frmEmailTemplateReport01, frmEmailTemplates, frmNewsletterSearch, qryEmailTemplateReports_Newsletter (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateSendType | text | frmEmailTemplates, frmEmailTemplatesList, frmEmailTemplatesPreview, frmEmployeeDataEntry (+3 more) | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateSignaturePath | text | frmEmailTemplates, frmNewsletterSearch | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateSort | int | frmEmailTemplates, frmEmailTemplatesList, frmNewsletterSearch | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateSubject | text | frmEmailTemplates, frmEmailTemplatesPreview, frmNewsletterSearch, aaa  Module1 (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateText1 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateText2 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateText3 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateText4 | text | basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateType | text | frmEmailTemplates, frmEmailTemplatesList, frmNewsletterSearch | personal contact data (already in the approved set for other columns) |
| tblEmailTemplates | EmailTemplateViewEmail | bool | frmEmailTemplates, basEmailTemplates | personal contact data (already in the approved set for other columns) |
| tblEmployee | AccumulatedReferral | number | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmEmployeeMenuSearch (+8 more) | business data |
| tblEmployee | AccumulatedReferralEmployeeID | int | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateExpense_TransferEmployee_1 (+5 more) | business data |
| tblEmployee | AccumulatedReferralStartDate | datetime | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmTrackingReportSearchHolding (+6 more) | business data |
| tblEmployee | AgencyReferralRatePerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate, frmReferralAgencyInvoicesSent (+9 more) | business data |
| tblEmployee | CoExpHealthInsPerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate, frmTrackingReportSearchHolding (+11 more) | business data |
| tblEmployee | CoExpHolidaysPerHr | number | frmTrackingEditHolding, frmTrackingReportSearchHolding, qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateExpense_TransferEmployee_1 (+5 more) | business data |
| tblEmployee | CoExpOther3PerHr | number | qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateExpense_TransferEmployee_1, qryTracking_UpdateFromTrackingHolding, _queries (+1 more) | business data |
| tblEmployee | CoExpParkingPerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate, frmTrackingDirectionsRatesHolding (+14 more) | business data |
| tblEmployee | CoExpSchoolingPerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate, frmTrackingReportSearchHolding (+7 more) | business data |
| tblEmployee | CoExpSpare1PerHr | number | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate (+8 more) | business data |
| tblEmployee | CoExpSpare2PerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate, frmTrackingReportSearchHolding (+7 more) | business data |
| tblEmployee | CoExpToolsPerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate, frmTrackingReportSearchHolding (+7 more) | business data |
| tblEmployee | CoExpTravelPerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmHistoryUpdate, frmTrackingDirectionsRatesHolding (+13 more) | business data |
| tblEmployee | CoExpVacationPerHr | number | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmTrackingReportSearchHolding, qryTracking_UpdateEmployee_TransferEmployee_1 (+7 more) | business data |
| tblEmployee | DoesNotTextUserName | text | qryTracking_UpdateEmployee_TransferEmployee_1, _queries, r16-tables | personal contact data (already in the approved set for other columns) |
| tblEmployee | EmCellCarrierID | int | frmEmployeeContactTextMsgAddressKickbacksProcess, frmEmployeeImportCarriers, frmEmployeeImportCarriersProcess, frmEmployeeImportProcess (+8 more) | personal contact data (already in the approved set for other columns) |
| tblEmployee | EmGradeID | int | frmEmployeeAssignmentSearch, frmEmployeeDataEntry, frmEmployeeImportProcess, frmEmployeeQuickSearchHolding (+10 more) | business data |
| tblEmployee | EmMailAddress | text | frmEmployeeAssignmentSearch, frmEmployeeAssignmentSearchHolding, frmEmployeeDataEntry, frmEmployeeImport (+11 more) | personal contact data (already in the approved set for other columns) |
| tblEmployee | EmMobilePhoneTimestamp | datetime | frmEmployeeImportProcess, frmEmployeeSearch3, _queries, basEmptyDatabase (+3 more) | personal contact data (already in the approved set for other columns) |
| tblEmployee | EmMobilePhoneUserName | text | frmEmployeeImportProcess, frmEmployeeSearch3, _queries, basEmptyDatabase (+3 more) | personal contact data (already in the approved set for other columns) |
| tblEmployee | EmNote5 | text | frmAssignedEmployeeSearchHolding, qryAssignedEmployeeSearchHolding_AppendJobAppProblems, _queries, r16-tables | personal contact data (already in the approved set for other columns) |
| tblEmployee | EmSmartPhone | text | frmEmployeeTimesheethistory, frmJobApplication, qryTracking_UpdateEmployee_TransferEmployee_1, _queries (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmployee | EmployeeFolder | text | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmEmployeeAssignmentSearchHolding, frmEmployeeQuickSearchHolding (+8 more) | business data |
| tblEmployee | EmployeeProfileTypeID | int | frmEmployeeDataEntry, frmEmployeeSearch3, qryEmployeeAssignmentSearchHolding_Data, qryEmployeeQuickSearchHolding_Append (+4 more) | business data |
| tblEmployee | EmployeeReferralRatePerHr | number | frmTrackingEditHolding, frmCriteria, frmHistoryUpdate, frmTrackingReportSearchHolding (+10 more) | business data |
| tblEmployee | ExcludeSickTime | bool | frmTrackingEditHolding, basMcLabor, r16-tables, teh | business data |
| tblEmployee | ExcludeWorkersComp | bool | frmProjectDataEntry, qryTracking_UpdateWCCRates_TransferEmployeeA_1, _queries, r16-tables | business data |
| tblEmployee | FaceMeeting | bool | frmTrackingEditHolding, qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateFromTrackingHolding, _queries (+2 more) | business data |
| tblEmployee | MaxTrackingID | int | frmTrackingEdit, frmCopyTrackingForward, frmCopyTrackingForwardHistory, frmEmployeeAssignmentSearch (+14 more) | business data |
| tblEmployee | MaxWeekEndingDate | datetime | frmTrackingEdit, frmCopyTrackingForward, frmCopyTrackingForwardHistory, frmEmployeeAssignmentSearch (+12 more) | business data |
| tblEmployee | OSHA10StatusID | int | qryTracking_UpdateEmployee_TransferEmployee_1, _queries, r16-tables | business data |
| tblEmployee | ReferralAgencyID | int | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmEmployeeMenuSearch, frmReferralAgencyInvoicesSent (+9 more) | business data |
| tblEmployee | SubTrade3ID | int | frmEmployeeAssignmentSearch, frmEmployeeSearch3, qryEmployeeAssignmentSearchHolding_Data, _queries (+3 more) | business data |
| tblEmployee | SubTrade4ID | int | frmEmployeeAssignmentSearch, frmEmployeeSearch3, qryEmployeeAssignmentSearchHolding_Data, _queries (+3 more) | business data |
| tblEmployee | TextVerifiedUserName | text | qryTracking_UpdateEmployee_TransferEmployee_1, _queries, r16-tables | personal contact data (already in the approved set for other columns) |
| tblEmployeeB | EmployeeBCreate | bool | frmEmployeeImportProcess, frmJobApplication, basSUBEmployee, r16-tables | business data |
| tblEmployeeB | EmployeeBID | int | r16-tables | business data |
| tblEmployeeB | EmployeeUserFlag1 | text | frmEmployeeSearch3, frmEmployeesOnSitePerWeekSearchHolding, qryEmployeesOnSitePerWeekSearchHolding_Append, _queries (+1 more) | business data |
| tblEmployeeB | EmployeeUserFlag2 | text | frmEmployeeSearch3, frmEmployeesOnSitePerWeekSearchHolding, qryEmployeesOnSitePerWeekSearchHolding_Append, _queries (+1 more) | business data |
| tblEmployeeB | EmployeeUserFlag3 | text | frmEmployeeSearch3, frmEmployeesOnSitePerWeekSearchHolding, qryEmployeesOnSitePerWeekSearchHolding_Append, _queries (+1 more) | business data |
| tblEmployeeB | EmployeeUserFlag4 | text | frmEmployeeSearch3, frmEmployeesOnSitePerWeekSearchHolding, qryEmployeesOnSitePerWeekSearchHolding_Append, _queries (+1 more) | business data |
| tblEmployeeB | Placeholder | bool | frmTrackingEdit, frmEmployeeAssignmentSearch, frmEmployeeAssignmentSearchHolding, frmEmployeeDataEntry (+18 more) | business data |
| tblEmployeeB | S2ID | int | frmTrackingEditHolding, qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateFromTrackingHolding, _queries (+3 more) | business data |
| tblEmployeeB | S2IDTimestamp | datetime | frmTrackingEditHolding, qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateFromTrackingHolding, _queries (+2 more) | business data |
| tblEmployeeB | S2IDUserName | text | frmTrackingEditHolding, qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateFromTrackingHolding, _queries (+2 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactEmailAddressKickbacks | EmployeeContactEmail | text | frmEmployeeContactEmailAddressKickbacks, frmEmployeeContactEmailAddressKickbacksProcess, frmEmployeeSearch3, frmJobApplication (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactEmailAddressKickbacks | EmployeeContactEmailAddressKickbackID | int | frmEmployeeContactEmailAddressKickbacks, frmEmployeeContactEmailAddressKickbacksProcess | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactEmailAddressKickbacks | EmployeeContactID | int | frmTrackingEdit, frmEmployeeContactEmailAddressKickbacks, frmEmployeeContactEmailAddressKickbacksProcess, frmEmployeeContactTextMsgAddressKickbacks (+5 more) | business data |
| tblEmployeeContactEmailAddressKickbacks | EmployeeID | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditHolding, frmAssignedEmployeeSearch (+112 more) | business data |
| tblEmployeeContactEmailAddressKickbacks | RemovalStatus | text | frmCustomerContactEmailAddressKickbacks, frmCustomerContactEmailAddressKickbacksProcess, frmEmployeeContactEmailAddressKickbacks, frmEmployeeContactEmailAddressKickbacksProcess (+2 more) | business data |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactCell | text | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess, frmEmployeeSearch3, frmJobApplication (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactCellCarrierID | int | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess, frmEmployeeImportCarriersProcess, frmJobApplication (+1 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactCellCarrierIDCorrected | int | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactCellCorrected | text | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactID | int | frmTrackingEdit, frmEmployeeContactEmailAddressKickbacks, frmEmployeeContactEmailAddressKickbacksProcess, frmEmployeeContactTextMsgAddressKickbacks (+5 more) | business data |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactTextMsgAddress | text | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess, frmEmployeeImportCarriersProcess, frmEmployeeSearch3 (+2 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactTextMsgAddressCorrected | text | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactTextMsgAddressKickbackID | int | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | EmployeeID | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditHolding, frmAssignedEmployeeSearch (+112 more) | business data |
| tblEmployeeContactTextMsgAddressKickbacks | ImportCellCarrierCorrected | text | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess | personal contact data (already in the approved set for other columns) |
| tblEmployeeContactTextMsgAddressKickbacks | RemovalStatus | text | frmCustomerContactEmailAddressKickbacks, frmCustomerContactEmailAddressKickbacksProcess, frmEmployeeContactEmailAddressKickbacks, frmEmployeeContactEmailAddressKickbacksProcess (+2 more) | business data |
| tblEmployeeContacts | EmployeeContactCellCarrierID | int | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess, frmEmployeeImportCarriersProcess, frmJobApplication (+3 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeContacts | EmployeeContactEmailKickbackCount | int | frmEmployeeContactEmailAddressKickbacksProcess, basSUBEmployee | personal contact data (already in the approved set for other columns) |
| tblEmployeeContacts | EmployeeContactEmailKickbackNotes | text | frmEmployeeContactEmailAddressKickbacksProcess, basSUBEmployee | personal contact data (already in the approved set for other columns) |
| tblEmployeeContacts | EmployeeContactTextMsgAddressKickbackCount | int | frmEmployeeContactTextMsgAddressKickbacksProcess, basSUBEmployee | personal contact data (already in the approved set for other columns) |
| tblEmployeeContacts | EmployeeContactTextMsgAddressKickbackNotes | text | frmEmployeeContactTextMsgAddressKickbacksProcess, basSUBEmployee | personal contact data (already in the approved set for other columns) |
| tblEmployeeContacts | EmployeeContactTitleID | int | frmTrackingEdit, frmEmployeeContactEmailAddressKickbacksProcess, frmEmployeeContactTextMsgAddressKickbacksProcess, frmEmployeeDataEntry (+6 more) | business data |
| tblEmployeeImportCarriersFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportCarriersFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportCarriersFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportCarriersFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+15 more) | business data |
| tblEmployeeImportCarriersFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+4 more) | business data |
| tblEmployeeImportCarriersFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportCarriersFields | EmployeeImportCarriersFieldID | int | frmEmployeeImportCarriersMatchFields, frmEmployeeImportCarriersProcess, _queries, r16-queries (+1 more) | business data |
| tblEmployeeImportCarriersFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportCarriersFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblEmployeeImportCarriersFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+6 more) | business data |
| tblEmployeeImportCarriersFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+15 more) | business data |
| tblEmployeeImportFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+4 more) | business data |
| tblEmployeeImportFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportFields | EmployeeImportFieldID | int | frmEmployeeImportMatchFields, frmEmployeeImportProcess, r16-queries, r16-tables | business data |
| tblEmployeeImportFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblEmployeeImportFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+6 more) | business data |
| tblEmployeeImportFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportNewAddressesFields | ControlHidden | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportNewAddressesFields | ControlName | text | frmTrackingEdit, frmAllContactsSearch, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess (+13 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportNewAddressesFields | ControlRequired | bool | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportNewAddressesFields | DatabaseFieldDescription | text | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblEmployeeImportNewAddressesFields | DatabaseFieldSort | int | frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields, frmCustomerImportUpdateMatchFields, frmEmployeeImportCarriersMatchFields (+3 more) | business data |
| tblEmployeeImportNewAddressesFields | DefaultImportField | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+6 more) | business data |
| tblEmployeeImportNewAddressesFields | EmployeeImportNewAddressesFieldID | int | frmEmployeeImportNewAddressesMatchFields, frmEmployeeImportNewAddressesProcess, r16-tables | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportNewAddressesFields | FieldName | text | frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess, frmCustomerImportExistingProcess (+25 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeImportNewAddressesFields | ImportField | bool | frmCustomerImport2CMatchFields, frmCustomerImport2CProcess, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields (+14 more) | business data |
| tblEmployeeImportNewAddressesFields | MatchField | bool | frmCustomerImport2CMatchFields, frmCustomerImport3CMatchFields, frmCustomerImport3CNewMatchFields, frmCustomerImportMatchFields (+5 more) | business data |
| tblEmployeeImportNewAddressesFields | TableName | text | basAccountsReceivable, basAlterTableFields, basAssignedEmployeeResponse, basAudit (+21 more) | personal contact data (already in the approved set for other columns) |
| tblEmployeeNotes | EmployeeNoteAssignmentDate | datetime | frmEmployeeNotes, basMcLabor | business data |
| tblEmployeeNotes | EmployeeNoteReviewCompleteDate | datetime | frmEmployeeNotes, frmEmployeeNotesEdit, basMcLabor | business data |
| tblEmployeeNotes | EmployeeNoteReviewRequestDate | datetime | frmEmployeeNotes, basMcLabor | business data |
| tblEmployeeNotes | EmployeeNoteReviewScheduleDate | datetime | frmEmployeeNotes, frmEmployeeNotesEdit, basMcLabor | business data |
| tblEmployeeNotes | EmployeeNoteReviewTypeID | int | frmEmployeeNotes, basMcLabor | business data |
| tblEmployeeNotes | EmployeeNoteWeekEndingDate | datetime | frmEmployeeNotes, aaa  Module1, basMcLabor, rptAllHoursNotIn (+1 more) | business data |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSiteDefault | bool | frmEmployeeAssignmentSearch, frmEmployeeAssignmentSearchHolding, frmEmployeeDataEntry, frmEmployeeQuickSearchPayrollCoOnSite (+6 more) | business data |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSiteJobApplicationDate | datetime | frmEmployeeQuickSearchPayrollCoOnSite, frmEmployeeSearch3, aaa  Module1, basSUBEmployee | business data |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSiteMaxTrackingID | int | frmEmployeeAssignmentSearch, qryEmployeeAssignmentSearchHolding_Data, _queries, aaa  Module1 (+2 more) | business data |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSiteMaxWeekEndingDate | datetime | frmEmployeeQuickSearchPayrollCoOnSite, qryAssignedEmployeeSearchHolding_AppendJobAppProblems, _queries, aaa  Module1 (+1 more) | business data |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSitePayrollInfoSent | bool | frmEmployeeQuickSearchPayrollCoOnSite, qryTracking_UpdateEmployee_TransferEmployee_1, _queries | business data |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSitePayrollInfoSentNotes | text | frmEmployeeQuickSearchPayrollCoOnSite | personal contact data (already in the approved set for other columns) |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSitePayrollInfoSentTimestamp | datetime | frmEmployeeQuickSearchPayrollCoOnSite | business data |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSitePayrollInfoSentUserName | text | frmEmployeeQuickSearchPayrollCoOnSite | personal contact data (already in the approved set for other columns) |
| tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSiteUserFlag1 | text | frmEmployeeAssignmentSearch, qryEmployeeAssignmentSearchHolding_Data, aaa  Module1, eas | business data |
| tblEmployeeS2Notes | EmployeeID | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditHolding, frmAssignedEmployeeSearch (+111 more) | business data |
| tblEmployeeS2Notes | EmployeeS2ID | int | frmEmployeeS2Notes, basMcLabor | business data |
| tblEmployeeS2Notes | EmployeeS2Note | text | frmEmployeeS2Notes, basMcLabor | personal contact data (already in the approved set for other columns) |
| tblEmployeeS2Notes | EmployeeS2NoteID | int | frmEmployeeS2Notes, frmEmployeeS2NotesEdit, basTracking | business data |
| tblEmployeeS2Notes | EmployeeS2NoteTimestamp | datetime | frmEmployeeS2Notes, basMcLabor | business data |
| tblEmployeeS2Notes | EmployeeS2NoteUserName | text | frmEmployeeS2Notes, basMcLabor | personal contact data (already in the approved set for other columns) |
| tblHelpTopics | HelpTopicAdmin | bool | frmHelpTopicTitlesHolding, frmHelpTopics | business data |
| tblHelpTopics | HelpTopicID | int | frmHelpTopicTitlesHolding, frmHelpTopics, basHelpTopics | business data |
| tblHelpTopics | HelpTopicObjectName | text | frmHelpTopicTitlesHolding, frmHelpTopics, rptHelpTopics | personal contact data (already in the approved set for other columns) |
| tblHelpTopics | HelpTopicSort | int | frmHelpTopicTitlesHolding, frmHelpTopics, rptHelpTopics | business data |
| tblHelpTopics | HelpTopicStepByStepPath | text | frmHelpTopics | business data |
| tblHelpTopics | HelpTopicText | text | frmHelpTopicTitlesHolding, frmHelpTopics, rptHelpTopics | business data |
| tblHelpTopics | HelpTopicTitle | text | frmHelpTopicTitlesHolding, frmHelpTopics, rptHelpTopics | business data |
| tblOfficeStaffNotes | OfficeStaffNote | text | frmOfficeStaffNotes | personal contact data (already in the approved set for other columns) |
| tblOfficeStaffNotes | OfficeStaffNoteCompleted | bool | frmOfficeStaffNotes | business data |
| tblOfficeStaffNotes | OfficeStaffNoteCompletedTimestamp | datetime | frmOfficeStaffNotes | business data |
| tblOfficeStaffNotes | OfficeStaffNoteCompletedUserName | text | frmOfficeStaffNotes | personal contact data (already in the approved set for other columns) |
| tblOfficeStaffNotes | OfficeStaffNoteTimestamp | datetime | frmOfficeStaffNotes | business data |
| tblOfficeStaffNotes | OfficeStaffNoteTo | text | frmOfficeStaffNotes | business data |
| tblOfficeStaffNotes | OfficeStaffNoteUserName | text | frmOfficeStaffNotes | personal contact data (already in the approved set for other columns) |
| tblOfficeStaffNotes | OfficeStaffNotesID | int | frmOfficeStaffNotes | business data |
| tblPayrollAdjustments | AssignWeek | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditCustomerWeeksB, frmTrackingEditHolding (+77 more) | business data |
| tblPayrollAdjustments | AssignYear | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditCustomerWeeksB, frmTrackingEditHolding (+85 more) | business data |
| tblPayrollAdjustments | EmployeeID | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditHolding, frmAssignedEmployeeSearch (+113 more) | business data |
| tblPayrollAdjustments | EmployeeSickHoursID | int | frmEmployeeDataEntry, frmPayrollAdjustments, basGlobal | business data |
| tblPayrollAdjustments | PayrollAdjustmentAmount | number | frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmPayrollAdjustments, frmWCCPayrollReportByCustomerSearch (+4 more) | business data |
| tblPayrollAdjustments | PayrollAdjustmentID | int | frmEmployeeDataEntry, frmPayrollAdjustments, frmWCCPayrollReportByCustomerSearch, _queries (+2 more) | business data |
| tblPayrollAdjustments | PayrollAdjustmentNote | text | frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmPayrollAdjustments, frmWCCPayrollReportByCustomerSearch (+5 more) | personal contact data (already in the approved set for other columns) |
| tblPayrollAdjustments | PayrollAdjustmentOfficeNote | text | frmAssignedEmployeeSearchHolding, frmPayrollAdjustments, _queries | personal contact data (already in the approved set for other columns) |
| tblPayrollAdjustments | PayrollAdjustmentPayrollCoOnSiteID | int | frmPayrollAdjustments, frmWCCPayrollReportByCustomerSearch, _queries, aaa  Module1 (+2 more) | business data |
| tblPayrollAdjustments | PayrollAdjustmentTimestamp | datetime | frmAssignedEmployeeSearch, frmPayrollAdjustments | business data |
| tblPayrollAdjustments | PayrollAdjustmentUserName | text | frmAssignedEmployeeSearch, frmPayrollAdjustments | personal contact data (already in the approved set for other columns) |
| tblPayrollAdjustments | WeekEndingDate | date | frmTrackingEdit, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmContractReportSearchHolding (+103 more) | business data |
| tblPayrollCoOnSitePermissions | OfficeStaffID | int | frmTrackingEdit, frmContractReportSearchHolding, frmCustomerDataEntry, frmCustomerSearch (+21 more) | business data |
| tblPayrollCoOnSitePermissions | PayrollCoOnSiteID | int | frmTrackingEdit, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmCopyTrackingForward (+32 more) | business data |
| tblPayrollCoOnSitePermissions | PayrollCoOnSitePermissionID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblProject | DoNotShowInTracking | bool | frmTrackingEdit, frmProjectDataEntry | business data |
| tblProject | DoNotShowOnInvoice | bool | frmProjectDataEntry, qrySalesTaxByProject, basInvoices, rptInvoice (+3 more) | business data |
| tblProject | ExcludeSalesTax | bool | frmProjectDataEntry, qrySalesTaxByProject, basInvoices, rptInvoice (+3 more) | business data |
| tblProject | ExpenseBillRate | number | frmProjectDataEntry, qryTracking_UpdateExpense_TransferEmployee_1, _queries | business data |
| tblProject | ExpensePayRate | number | frmProjectDataEntry, qryTracking_UpdateExpense_TransferEmployee_1, _queries | business data |
| tblProject | ExpenseTypeID | int | frmTrackingEdit, frmAssignedEmployeeSearch, frmEmployeeDataEntry, frmEndAssignment (+26 more) | business data |
| tblProject | GCVerifyMethodID | int | frmTrackingEditHolding, frmProjectDataEntry, _queries, teh | business data |
| tblProject | GCVerifyTimestamp | datetime | frmTrackingEditHolding, frmProjectDataEntry, teh | business data |
| tblProject | GCVerifyUserName | text | frmTrackingEditHolding, frmProjectDataEntry, teh | personal contact data (already in the approved set for other columns) |
| tblProject | IgnoreAutoWCCPerDiemRate | bool | frmTrackingEdit, frmEndAssignment, frmNewAssignment, frmProjectDataEntry (+1 more) | business data |
| tblProject | ProjectGeneralContractorID | int | frmTrackingEditHolding, frmProjectDataEntry, _queries, teh | business data |
| tblProject | ProjectSort | int | frmProjectDataEntry, frmReferralAgencyInvoicesSent, frmReports, _queries (+7 more) | business data |
| tblProject | SiteForemanID | int | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmProjectDataEntry (+10 more) | business data |
| tblProjectGeneralContractors | GeneralContractorID | int | frmTrackingEditHolding, frmProjectDataEntry, _queries, teh | business data |
| tblProjectGeneralContractors | ProjectGeneralContractorID | int | frmTrackingEditHolding, frmProjectDataEntry, _queries, teh | business data |
| tblProjectGeneralContractors | ProjectID | int | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmCopyTrackingForward (+60 more) | business data |
| tblProjectWeeks | AssignWeek | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditCustomerWeeksB, frmTrackingEditHolding (+76 more) | business data |
| tblProjectWeeks | AssignYear | int | frmTrackingEdit, frmTrackingEditCustomerWeeks, frmTrackingEditCustomerWeeksB, frmTrackingEditHolding (+84 more) | business data |
| tblProjectWeeks | ProjectID | int | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmCopyTrackingForward (+59 more) | business data |
| tblProjectWeeks | ProjectWeekID | int | basMcLabor | business data |
| tblProjectWeeks | WeekEndingDate | datetime | frmTrackingEdit, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmContractReportSearchHolding (+102 more) | business data |
| tblPullDownCellCarriers | PullDownCellCarrier | text | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeImportCarriers, frmEmployeeImportCarriersProcess, frmEmployeeTimesheethistory (+3 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownCellCarriers | PullDownCellCarrierAddress | text | frmEditSalesmanReportHolding, frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeImportCarriers, frmEmployeeImportCarriersProcess (+4 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownCellCarriers | PullDownCellCarrierID | int | frmCustomerDataEntry, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess (+12 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownCellCarriers | PullDownCellCarrierMatch | text | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeContactTextMsgAddressKickbacksProcess, frmEmployeeImportCarriersProcess, r16-queries | personal contact data (already in the approved set for other columns) |
| tblPullDownCellCarriers | PullDownCellCarrierNotes | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | personal contact data (already in the approved set for other columns) |
| tblPullDownCellCarriers | PullDownCellCarrierSort | int | frmEmployeeContactTextMsgAddressKickbacks, frmEmployeeImportCarriers, frmEmployeeTimesheethistory, frmJobApplication (+1 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownCellCarriers | PullDownCellCarrierUsePrefixOne | bool | frmEmployeeImportCarriersProcess, basMcLabor | personal contact data (already in the approved set for other columns) |
| tblPullDownColors | PullDownColorForeColor | int | frmCustomerMenu, basColor, basConditionalFormatting | business data |
| tblPullDownColors | PullDownColorHex | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownColors | PullDownColorID | int | frmCustomerMenu, basColor, basConditionalFormatting | business data |
| tblPullDownColors | PullDownColorName | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | personal contact data (already in the approved set for other columns) |
| tblPullDownColors | PullDownColorSort | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoCheckPaidTo | text | _queries, rptInvoice, rptInvoice.rpt, rptInvoiceByJob (+1 more) | business data |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoCity | text | frmSchedulesSent, qryJobOrdersReport, _queries, rptInvoice (+6 more) | business data |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoColorID | int | frmCustomerMenu, _queries, basConditionalFormatting, basCustomerMenu | business data |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoEmail | text | _queries, rptTimesheet, rptTimesheet.rpt | personal contact data (already in the approved set for other columns) |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoFaxNum | text | frmEmailTemplates, frmSchedulesSent, qryJobOrdersReport, _queries (+6 more) | business data |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoPhone | text | frmTrackingEdit, frmInvoicesSent, frmReferralAgencyInvoicesSent, frmSchedulesSent (+13 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoStateID | int | frmSchedulesSent, qryJobOrdersReport, _queries, rptInvoice (+6 more) | business data |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoStreet | text | frmEmailTemplates, frmSchedulesSent, qryJobOrdersReport, _queries (+5 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownContractWith_PayrollCo | PullDownContractWith_PayrollCoZip | text | frmEmailTemplates, frmSchedulesSent, qryJobOrdersReport, _queries (+7 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownContractWith_PayrollCoOnSite | PullDownContractWith_PayrollCoID | int | frmTrackingEdit, frmContractReportSearch, frmCriteria, frmCustomerDataEntry (+29 more) | business data |
| tblPullDownContractWith_PayrollCoOnSite | PullDownContractWith_PayrollCoOnSiteID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownContractWith_PayrollCoOnSite | PullDownPayrollCoOnSiteID | int | frmAssignedEmployeeSearch, frmCriteria, frmEmployeeQuickSearchPayrollCoOnSite, frmEmployeesOnSitePerWeekSearch (+12 more) | business data |
| tblPullDownCustPaymentStatus | PullDownCustPaymentStatus | text | frmTrackingEdit, frmCustomerDataEntry, frmNoticeOfIdentificationSearch | business data |
| tblPullDownCustPaymentStatus | PullDownCustPaymentStatusID | int | frmTrackingEdit, frmCustomerDataEntry, frmNoticeOfIdentificationSearch | business data |
| tblPullDownCustPaymentStatus | PullDownCustPaymentStatusSort | int | frmNoticeOfIdentificationSearch | business data |
| tblPullDownCustomerTypes | PullDownCustomerTypeContractWith_PayrollCoID | int | r16-queries, r16-tables | business data |
| tblPullDownEmailUsers | OfficeStaffID | int | frmTrackingEdit, frmContractReportSearchHolding, frmCustomerDataEntry, frmCustomerSearch (+20 more) | business data |
| tblPullDownEmailUsers | PullDownEmailUserActive | bool | basEmailUsers | personal contact data (already in the approved set for other columns) |
| tblPullDownEmailUsers | PullDownEmailUserEmail | text | basEmailUsers | personal contact data (already in the approved set for other columns) |
| tblPullDownEmailUsers | PullDownEmailUserID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | personal contact data (already in the approved set for other columns) |
| tblPullDownEmailUsers | PullDownEmailUserSort | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | personal contact data (already in the approved set for other columns) |
| tblPullDownEmailUsers | PullDownEmailUserType | text | basEmailUsers | personal contact data (already in the approved set for other columns) |
| tblPullDownEmployeeProfileTypes | PullDownEmployeeProfileType | text | frmEmployeeDataEntry, frmEmployeeSearch3, qryEmployeeQuickSearchHolding_UpdateEmployeeProfileType, _queries | business data |
| tblPullDownEmployeeProfileTypes | PullDownEmployeeProfileTypeActive | bool | frmEmployeeSearch3 | business data |
| tblPullDownEmployeeProfileTypes | PullDownEmployeeProfileTypeID | int | frmEmployeeDataEntry, frmEmployeeSearch3, qryEmployeeQuickSearchHolding_UpdateEmployeeProfileType, _queries | business data |
| tblPullDownEmployeeProfileTypes | PullDownEmployeeProfileTypeSort | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownEmployeeReviewTypes | PullDownEmployeeReviewType | text | frmEmployeeNotes | business data |
| tblPullDownEmployeeReviewTypes | PullDownEmployeeReviewTypeActive | bool | frmEmployeeNotes | business data |
| tblPullDownEmployeeReviewTypes | PullDownEmployeeReviewTypeID | int | frmEmployeeNotes | business data |
| tblPullDownEmployeeReviewTypes | PullDownEmployeeReviewTypeSort | int | frmEmployeeNotes | business data |
| tblPullDownExpenseTypes | PullDownExpenseType | text | frmProjectDataEntry, qryTracking_UpdateExpense_TransferEmployee_1, _queries | business data |
| tblPullDownExpenseTypes | PullDownExpenseTypeActive | bool | frmProjectDataEntry | business data |
| tblPullDownExpenseTypes | PullDownExpenseTypeID | int | frmProjectDataEntry, qryTracking_UpdateExpense_TransferEmployee_1, _queries | business data |
| tblPullDownExpenseTypes | PullDownExpenseTypeSort | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownGCVerifyMethods | PullDownGCVerifyMethod | text | frmTrackingEditHolding, frmProjectDataEntry, teh | business data |
| tblPullDownGCVerifyMethods | PullDownGCVerifyMethodID | int | frmTrackingEditHolding, frmProjectDataEntry, teh | business data |
| tblPullDownGCVerifyMethods | PullDownGCVerifyMethodSort | int | frmProjectDataEntry | business data |
| tblPullDownGeneralContractors | PullDownGeneralContractorID | int | frmTrackingEditHolding, frmProjectDataEntry, _queries, teh | business data |
| tblPullDownGeneralContractors | PullDownGeneralContractorName | text | frmTrackingEditHolding, frmProjectDataEntry, _queries, teh | personal contact data (already in the approved set for other columns) |
| tblPullDownGrades | PullDownGrade | text | frmEmployeeAssignmentSearch, frmEmployeeDataEntry, frmEmployeeImportProcess, frmJobApplication (+6 more) | business data |
| tblPullDownGrades | PullDownGradeID | int | frmEmployeeAssignmentSearch, frmEmployeeDataEntry, frmEmployeeImportProcess, frmJobApplication (+6 more) | business data |
| tblPullDownGrades | PullDownGradeSort | int | frmEmployeeAssignmentSearch, frmEmployeeDataEntry, frmEmployeeImportProcess, frmJobApplication (+3 more) | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyContractWith_PayrollCoID | int | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyCostFamily | number | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyCostIndividual | number | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyCostIndividualAndChild | number | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyCostIndividualAndSpouse | number | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyDesc | text | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyID | int | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | business data |
| tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyLegalName | text | frmHealthInsuranceCalculator, frmPullDownHealthInsurancePolicies | personal contact data (already in the approved set for other columns) |
| tblPullDownHowReferred | PullDownHowReferred | text | frmEmployeeImport, frmEmployeeImportProcess, frmEmployeeSearch3, frmJobApplication (+4 more) | business data |
| tblPullDownHowReferred | PullDownHowReferredActive | bool | frmEmployeeImport, frmEmployeeImportProcess, frmEmployeeSearch3, r16-queries (+1 more) | business data |
| tblPullDownHowReferred | PullDownHowReferredID | int | frmEmployeeImport, frmEmployeeImportProcess, frmEmployeeSearch3, frmJobApplication (+5 more) | business data |
| tblPullDownHowReferred | PullDownHowReferredSort | int | frmEmployeeImport, frmEmployeeImportProcess, frmEmployeeSearch3, r16-queries (+1 more) | business data |
| tblPullDownOSHA10Status | PullDownOSHA10Status | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownOSHA10Status | PullDownOSHA10StatusDesc | text | qryTracking_UpdateEmployee_TransferEmployee_1, _queries | business data |
| tblPullDownOSHA10Status | PullDownOSHA10StatusID | int | qryTracking_UpdateEmployee_TransferEmployee_1, _queries | business data |
| tblPullDownOSHA10Status | PullDownOSHA10StatusSort | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownPayrollCoOnSite | PullDownPayrollCoOnSiteColorID | int | frmEmployeeQuickSearchPayrollCoOnSite, frmPayrollAdjustments, qryEmployeeAssignmentSearchHolding_Data, qryTracking_UpdateEmployee_TransferEmployee_1 (+4 more) | business data |
| tblPullDownReferralAgencies | PullDownReferralAgencyCity | text | frmReferralAgencyInvoicesSent, frmReports, _queries | business data |
| tblPullDownReferralAgencies | PullDownReferralAgencyEmail | text | frmReferralAgencyInvoicesSent, _queries | personal contact data (already in the approved set for other columns) |
| tblPullDownReferralAgencies | PullDownReferralAgencyInvoiceNote | text | frmReferralAgencyInvoicesSent | personal contact data (already in the approved set for other columns) |
| tblPullDownReferralAgencies | PullDownReferralAgencyPhone | text | frmReferralAgencyInvoicesSent, frmReports, _queries, rptReferralAgencyInvoice | personal contact data (already in the approved set for other columns) |
| tblPullDownReferralAgencies | PullDownReferralAgencyPositionAtCompany | text | frmReferralAgencyInvoicesSent, frmReports, _queries, rptReferralAgencyInvoice | business data |
| tblPullDownReferralAgencies | PullDownReferralAgencyPrintName | text | frmReferralAgencyInvoicesSent, frmReports, _queries, rptReferralAgencyInvoice | personal contact data (already in the approved set for other columns) |
| tblPullDownReferralAgencies | PullDownReferralAgencyStateID | int | _queries | business data |
| tblPullDownReferralAgencies | PullDownReferralAgencyStreet | text | frmReferralAgencyInvoicesSent, frmReports, _queries | personal contact data (already in the approved set for other columns) |
| tblPullDownReferralAgencies | PullDownReferralAgencyTextMsgAddress | text | frmTrackingEdit, _queries | personal contact data (already in the approved set for other columns) |
| tblPullDownReferralAgencies | PullDownReferralAgencyZip | text | frmReferralAgencyInvoicesSent, frmReports, _queries | personal contact data (already in the approved set for other columns) |
| tblPullDownResearch | PullDownResearch | text | frmCustomerDataEntry, frmWccRatesEdit, basSearchTerms | business data |
| tblPullDownResearch | PullDownResearchActive | bool | frmCustomerDataEntry, frmWccRatesEdit | business data |
| tblPullDownResearch | PullDownResearchAddress | text | frmCustomerDataEntry, frmWccRatesEdit, basSearchTerms | personal contact data (already in the approved set for other columns) |
| tblPullDownResearch | PullDownResearchDescription | text | frmCustomerDataEntry, frmWccRatesEdit | business data |
| tblPullDownResearch | PullDownResearchID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownResearch | PullDownResearchObjectName | text | frmCustomerDataEntry, frmWccRatesEdit, basSearchTerms | personal contact data (already in the approved set for other columns) |
| tblPullDownResearch | PullDownResearchSort | int | frmCustomerDataEntry, frmWccRatesEdit | business data |
| tblPullDownSalesman | PullDownSalesmanSeeCustomersID | int | basGlobal | business data |
| tblPullDownSalesman | PullDownSalesmanTextMsgAddress | text | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmProjectDataEntry (+2 more) | personal contact data (already in the approved set for other columns) |
| tblPullDownSalesmanSeeOtherSalesmen | PullDownSalesmanID | int | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding (+40 more) | business data |
| tblPullDownSalesmanSeeOtherSalesmen | PullDownSalesmanOtherID | int | qryPullDownSalesmanScheduleReportOther_ForOfficeStaffID, _queries, basOfficeStaff | business data |
| tblPullDownSalesmanSeeOtherSalesmen | PullDownSalesmanSeeOtherSalesmenActive | bool | basOfficeStaff | business data |
| tblPullDownSalesmanSeeOtherSalesmen | PullDownSalesmanSeeOtherSalesmenID | int | _queries | business data |
| tblPullDownSalesmanSeeOtherSalesmen | PullDownSalesmanSeeOtherSalesmenSort | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownStateCities | PullDownStateCityNotes | text | frmCityAndState, r16-tables | personal contact data (already in the approved set for other columns) |
| tblPullDownStateCities | PullDownStateCityValidated | bool | frmCityAndState, basStateCitiesMasterList, r16-tables, r16b-queries | business data |
| tblPullDownStates | PullDownStateSalesTaxPercent | number | qrySalesTaxByProject, basInvoices, rptInvoice, rptInvoice.rpt (+2 more) | business data |
| tblPullDownStates | PullDownStateValidated | bool | frmCityAndState, frmCriteria, r16-queries, r16b-queries | business data |
| tblPullDownStates | PullDownStateWorkHoursFor1SickTimeHour | int | frmTrackingEditHolding, frmOfficeStaffNotes, basMcLabor, teh | business data |
| tblPullDownStatusFlag | PullDownStatusFlagNotifyText | bool | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, teh | business data |
| tblPullDownTimeTexts | PullDownTimeText | text | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearch, teh | business data |
| tblPullDownTimeTexts | PullDownTimeTextDisplay | text | frmTrackingEdit, frmAssignedEmployeeSearch | business data |
| tblPullDownTimeTexts | PullDownTimeTextID | int | frmTrackingEdit, frmAssignedEmployeeSearch | business data |
| tblPullDownTimeTexts | PullDownTimeTextSort | int | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearch, teh | business data |
| tblPullDownTimes | PullDownTime | text | frmDateAndTime | business data |
| tblPullDownTimes | PullDownTimeID | int | frmDateAndTime | business data |
| tblPullDownTimes | PullDownTimeSort | int | frmDateAndTime | business data |
| tblPullDownTrackingReports | PullDownTrackingReport | text | frmTrackingEdit, frmCriteria, frmCustomerSearch | business data |
| tblPullDownTrackingReports | PullDownTrackingReportActive | bool | frmTrackingEdit, frmCustomerSearch | business data |
| tblPullDownTrackingReports | PullDownTrackingReportDesc | text | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownTrackingReports | PullDownTrackingReportFunction | text | frmTrackingEdit, frmCriteria | business data |
| tblPullDownTrackingReports | PullDownTrackingReportID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblPullDownTrackingReports | PullDownTrackingReportMenuID | int | frmTrackingEdit, frmCustomerSearch | business data |
| tblPullDownTrackingReports | PullDownTrackingReportSort | int | frmTrackingEdit, frmCriteria, frmCustomerSearch | business data |
| tblPullDownWhereCustomerFound | PullDownWhereCustomerFound | text | frmCustomerDataEntry, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess (+3 more) | business data |
| tblPullDownWhereCustomerFound | PullDownWhereCustomerFoundActive | bool | frmCustomerDataEntry, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess (+3 more) | business data |
| tblPullDownWhereCustomerFound | PullDownWhereCustomerFoundID | int | frmCustomerDataEntry, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess (+3 more) | business data |
| tblPullDownWhereCustomerFound | PullDownWhereCustomerFoundSort | int | frmCustomerDataEntry, frmCustomerImport2CProcess, frmCustomerImport3CNewProcess, frmCustomerImport3CProcess (+3 more) | business data |
| tblReferralAgencyWeeks | ReferralAgencyID | int | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmEmployeeMenuSearch, frmReferralAgencyInvoicesSent (+6 more) | business data |
| tblReferralAgencyWeeks | ReferralAgencyInvoiceEmail | text | frmReferralAgencyInvoicesSent | personal contact data (already in the approved set for other columns) |
| tblReferralAgencyWeeks | ReferralAgencyInvoiceNote | text | frmReferralAgencyInvoicesSent | personal contact data (already in the approved set for other columns) |
| tblReferralAgencyWeeks | ReferralAgencyInvoicePositionAtCompany | text | frmReferralAgencyInvoicesSent | business data |
| tblReferralAgencyWeeks | ReferralAgencyInvoicePrintName | text | frmReferralAgencyInvoicesSent | personal contact data (already in the approved set for other columns) |
| tblReferralAgencyWeeks | ReferralAgencyInvoiceSentTimestamp | datetime | frmReferralAgencyInvoicesSent | business data |
| tblReferralAgencyWeeks | ReferralAgencyInvoiceSentUserName | text | frmReferralAgencyInvoicesSent | personal contact data (already in the approved set for other columns) |
| tblReferralAgencyWeeks | ReferralAgencyWeekID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblReferralAgencyWeeks | WeekEndingDate | datetime | frmTrackingEdit, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmContractReportSearchHolding (+101 more) | business data |
| tblShortcuts | ObjectName | text | frmTrackingEdit, frmCustomerSearch, frmHelpTopics, frmShortcuts (+7 more) | personal contact data (already in the approved set for other columns) |
| tblShortcuts | ShortcutID | int | frmShortcuts | business data |
| tblShortcuts | ShortcutObjectName | text | frmShortcuts, basShortcuts | personal contact data (already in the approved set for other columns) |
| tblShortcuts | ShortcutObjectTitle | text | frmShortcuts | business data |
| tblShortcuts | ShortcutSort | int | frmShortcuts | business data |
| tblShortcuts | ShortcutType | text | frmShortcuts, basShortcuts | business data |
| tblShortcuts | ShortcutViewType | int | frmShortcuts, basShortcuts | business data |
| tblTracking | CoExpOther3PerHr | number | qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateExpense_TransferEmployee_1, qryTracking_UpdateFromTrackingHolding, _queries (+1 more) | business data |
| tblTracking | CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax | number | frmTrackingEditHolding, frmTrackingReportSearchHolding, frmWCCPayrollReportByCustomerSearch, qryTracking_UpdateFromTrackingHolding (+3 more) | business data |
| tblTracking | CustPhone | text | frmReferralAgencyInvoicesSent, frmReports, frmSchedulesSent, frmTrackingReportSearchHolding (+16 more) | personal contact data (already in the approved set for other columns) |
| tblTracking | EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax | number | frmTrackingEditHolding, frmTrackingReportSearchHolding, qryTracking_UpdateFromTrackingHolding, _queries (+2 more) | business data |
| tblTracking | ExpenseTypeID | int | frmTrackingEdit, frmAssignedEmployeeSearch, frmEmployeeDataEntry, frmEndAssignment (+26 more) | business data |
| tblTracking | FaceMeeting | bool | frmTrackingEditHolding, qryTracking_UpdateEmployee_TransferEmployee_1, qryTracking_UpdateFromTrackingHolding, _queries (+2 more) | business data |
| tblTracking | HLinkTimesheet | text | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmInvoicesSent (+7 more) | business data |
| tblTracking | HLinkTimesheetCV | text | frmTrackingEditHolding, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding, frmEmployeeTimesheetHistoryTracking (+5 more) | business data |
| tblTracking | HLinkTimesheetColor | text | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding (+5 more) | business data |
| tblTracking | HLinkTimesheetColorCV | text | frmTrackingEdit, frmTrackingEditHolding, frmAssignedEmployeeSearch, frmAssignedEmployeeSearchHolding (+6 more) | business data |
| tblTracking | JobBeingManned | bool | frmProjectDataEntry, frmProjectSearch, qryTracking_UpdateFromTrackingHolding, _queries | business data |
| tblTracking | PayrollChangeColor | text | frmTrackingEdit, frmTrackingEditHolding, frmTrackingReportSearchHolding, qryTracking_UpdateFromTrackingHolding (+5 more) | business data |
| tblTracking | PayrollCoOnSiteColorID | int | frmTrackingEditHolding, frmAssignedEmployeeSearchHolding, frmEmployeeAssignmentSearchHolding, frmEmployeesOnSitePerWeekSearchHolding (+10 more) | business data |
| tblTracking | SendLiveCheckColor | text | frmAssignedEmployeeSearch, frmPayrollAdjustments, qryTracking_UpdateFromTrackingHolding, _queries (+3 more) | business data |
| tblTracking | SiteStateID | int | frmTrackingEditHolding, frmHistoryUpdate, frmProjectDataEntry, frmWCCPayrollReportByCustomerSearch (+7 more) | business data |
| tblTracking | WccCode_WccTracking | number | frmTrackingEditHolding, frmTrackingReportSearchHolding, qryTracking_UpdateFromTrackingHolding, _queries (+2 more) | business data |
| tblWccRates | WCCID | int | frmTrackingEdit, frmCustomerDataEntry, frmHealthInsuranceCalculator, frmHistoryUpdate (+15 more) | business data |
| tblWccRates | WccBaseNumber | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccCoExpPerDiemPerHr | number | frmTrackingEdit, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries (+1 more) | business data |
| tblWccRates | WccContractWith_PayrollCoID | int | frmTrackingEdit, frmHistoryUpdate, frmNewAssignment, frmOfficeStaffNotes (+11 more) | business data |
| tblWccRates | WccEMAC | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccFedUI | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccMLSCost | number | frmWCCPayrollReportByCustomerSearch, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccMLSMarkup | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccMed | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccNotes | text | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | personal contact data (already in the approved set for other columns) |
| tblWccRates | WccPenalty | number | frmWCCPayrollReportByCustomerSearch, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate | number | frmHealthInsuranceCalculator, frmHistoryUpdate, frmOfficeStaffNotes, frmProjectDataEntry (+6 more) | business data |
| tblWccRates | WccRate2015 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2016 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2017 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2018 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2019 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2020 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2021 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2022 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2023 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2024 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRate2025 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccRateActive | bool | frmHealthInsuranceCalculator, frmOfficeStaffNotes, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateCode (+3 more) | business data |
| tblWccRates | WccRateHide | bool | frmWccRatesEdit, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateCode, qryWccRatesHolding_UpdateWccRateTracking (+1 more) | business data |
| tblWccRates | WccRateID | int | frmProjectDataEntry, frmWccRatesEdit, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateCode (+2 more) | business data |
| tblWccRates | WccRateType | text | frmTrackingEdit, frmHealthInsuranceCalculator, frmNewAssignment, frmOfficeStaffNotes (+8 more) | business data |
| tblWccRates | WccSS | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRates | WccStateID | int | frmTrackingEdit, frmHealthInsuranceCalculator, frmHistoryUpdate, frmNewAssignment (+13 more) | business data |
| tblWccRates | WccStateRate | number | frmWCCPayrollReportByCustomerSearch, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries (+2 more) | business data |
| tblWccRates | WccStateUI | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, _queries | business data |
| tblWccRatesAudit | AuditTimestamp | datetime | basAudit | business data |
| tblWccRatesAudit | AuditType | text | basAudit | business data |
| tblWccRatesAudit | AuditUserName | text | basAudit | personal contact data (already in the approved set for other columns) |
| tblWccRatesAudit | WCCID | int | frmTrackingEdit, frmCustomerDataEntry, frmHealthInsuranceCalculator, frmHistoryUpdate (+14 more) | business data |
| tblWccRatesAudit | WccBaseNumber | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccCoExpPerDiemPerHr | number | frmTrackingEdit, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, basMcLabor | business data |
| tblWccRatesAudit | WccContractWith_PayrollCoID | int | frmTrackingEdit, frmHistoryUpdate, frmNewAssignment, frmOfficeStaffNotes (+10 more) | business data |
| tblWccRatesAudit | WccEMAC | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccFedUI | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccMLSCost | number | frmWCCPayrollReportByCustomerSearch, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccMLSMarkup | int | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccMed | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccNotes | text | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | personal contact data (already in the approved set for other columns) |
| tblWccRatesAudit | WccPenalty | number | frmWCCPayrollReportByCustomerSearch, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate | number | frmHealthInsuranceCalculator, frmHistoryUpdate, frmOfficeStaffNotes, frmProjectDataEntry (+5 more) | business data |
| tblWccRatesAudit | WccRate2015 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2016 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2017 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2018 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2019 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2020 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2021 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2022 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2023 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2024 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRate2025 | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRateActive | bool | frmHealthInsuranceCalculator, frmOfficeStaffNotes, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateCode (+2 more) | business data |
| tblWccRatesAudit | WccRateHide | bool | frmWccRatesEdit, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateCode, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccRateID | int | frmProjectDataEntry, frmWccRatesEdit, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateCode (+1 more) | business data |
| tblWccRatesAudit | WccRateType | text | frmTrackingEdit, frmHealthInsuranceCalculator, frmNewAssignment, frmOfficeStaffNotes (+7 more) | business data |
| tblWccRatesAudit | WccRatesAuditID | int | key / sort / display column of the table - needed to mirror the table and order or label its rows | business data |
| tblWccRatesAudit | WccSS | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |
| tblWccRatesAudit | WccStateID | int | frmTrackingEdit, frmHealthInsuranceCalculator, frmHistoryUpdate, frmNewAssignment (+12 more) | business data |
| tblWccRatesAudit | WccStateRate | number | frmWCCPayrollReportByCustomerSearch, frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking, basUpdateLogic_WCCPayrollReportByCustomerSearchHolding (+1 more) | business data |
| tblWccRatesAudit | WccStateUI | number | frmWccRatesHolding, qryWccRatesHolding_UpdateWccRateTracking | business data |

Permission for every row: SELECT on the read-only mirror login. The same list is in this-week-schema-approval.csv.
