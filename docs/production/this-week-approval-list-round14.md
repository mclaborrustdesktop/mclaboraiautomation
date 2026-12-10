# This Week - database items awaiting approval (round 14)

## Status 2026-12-10

Ray approved the items of this list (sections A, B, C and D) on 2026-12-10. They are not asked for again. The approval is recorded here and in
this-week-schema-approval.md; the SQL grant itself is still run by the office DBA (tools/prod-check/proposed-grants.sql) - production SQL
permissions were not changed from this side. The text below is the list as it was approved.

### G. Round 15 request - G1 was approved by Ray on 2026-12-10 (not asked again)

| # | Table | Columns requested | Purpose on This Week | Access source | Notes |
|---|---|---|---|---|---|
| G1 | tblEmployeeImportCarriersFields | EmployeeImportCarriersFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden | S Admin Import Employee Carriers: the field catalogue (which Excel column matches which field, required fields, hidden columns) | frmEmployeeImportCarriersProcess (cmdBrowse, cmdAnalyze, BuildImportStatus, HideColumns); frmEmployeeImportCarriersMatchFields | read only; no employee data in this table |

Nothing below is approved yet. Each item is listed separately so you can approve or refuse it on its own; approving one does not
approve the others. Approving an item means the read-only SQL login may SELECT those columns. Production write-back stays OFF either way.

Excluded and never requested: passwords, banking columns, SSNs, dates of birth, I-9 / W-4, race / sex / citizenship, employee health
insurance columns (tblEmployeePayrollCoOnSite HealthInsuranceID / Notes, tblTracking.HealthInsuranceDesc), COVID columns, the accident
injury date and claim number, and the salesman pay columns.

Schema after these items: 84 tables / 947 columns.

## A. The 12 tables proposed in round 13

| # | Table | Columns requested | Purpose on This Week | Access source | Notes |
|---|---|---|---|---|---|
| A1 | SettingsBE | BCCEmail, SettingsBEID, WCCRatesFilePath, WccRatesNotes | Wcc Rates notes / file path (frmWccRatesEdit); round 14 adds BCCEmail (SendOutlookMessage Bcc) | frmWccRatesEdit txtWccRatesNotes / cmdWccRatesFile; basEmailAndText.SendOutlookMessage DLookup("BCCEmail","SettingsBE") | Only these columns. Every other SettingsBE column (logins, passwords, company settings) stays unmapped. |
| A2 | tblCustomerContactEmailAddressKickbacks | CustomerContactEmail, CustomerContactEmailAddressKickbackID, CustomerContactID, CustomerID, RemovalStatus | Cust Contact Kickbacks: bounced customer contact e-mails | frmCustomerContactEmailAddressKickbacksProcess |  |
| A3 | tblCustomerInvoicePayments | CustomerInvoicePayment, CustomerInvoicePaymentID, CustomerWeekID | Email Invoice: payments per customer week (CalcOpenBalance / Paid) | basMcLabor.CalcOpenBalance; cmdEmailInvoice_Click | read only |
| A4 | tblEmployeeContactEmailAddressKickbacks | EmployeeContactEmail, EmployeeContactEmailAddressKickbackID, EmployeeContactID, EmployeeID, RemovalStatus | Employee Email Kickbacks: bounced employee contact e-mails | frmEmployeeContactEmailAddressKickbacksProcess |  |
| A5 | tblEmployeeContactTextMsgAddressKickbacks | EmployeeContactCell, EmployeeContactCellCarrierID, EmployeeContactCellCarrierIDCorrected, EmployeeContactCellCorrected, EmployeeContactID, EmployeeContactTextMsgAddress, EmployeeContactTextMsgAddressCorrected, EmployeeContactTextMsgAddressKickbackID, EmployeeID, ImportCellCarrierCorrected, RemovalStatus | Employee Text Kickbacks: bounced text addresses + corrected cell / carrier | frmEmployeeContactTextMsgAddressKickbacksProcess |  |
| A6 | tblHelpTopics | HelpTopicAdmin, HelpTopicID, HelpTopicObjectName, HelpTopicSort, HelpTopicStepByStepPath, HelpTopicText, HelpTopicTitle | Help button on every This Week window | frmHelpTopics / OpenHelpTopics | read; written when staff edit topics |
| A7 | tblOfficeStaffNotes | OfficeStaffNote, OfficeStaffNoteCompleted, OfficeStaffNoteCompletedTimestamp, OfficeStaffNoteCompletedUserName, OfficeStaffNotesID, OfficeStaffNoteTimestamp, OfficeStaffNoteTo, OfficeStaffNoteUserName | Office Staff Notes | frmOfficeStaffNotes | read and written |
| A8 | tblPayrollCoOnSitePermissions | OfficeStaffID, PayrollCoOnSiteID, PayrollCoOnSitePermissionID | Employee Quick Search payroll-company subform permissions | qryPayrollCoOnSitePermissions | read only |
| A9 | tblPullDownEmployeeProfileTypes | PullDownEmployeeProfileType, PullDownEmployeeProfileTypeActive, PullDownEmployeeProfileTypeID, PullDownEmployeeProfileTypeSort | Employee Quick Search Profile Type column | frmEmployeeQuickSearchHolding | read only |
| A10 | tblPullDownResearch | PullDownResearch, PullDownResearchActive, PullDownResearchAddress, PullDownResearchDescription, PullDownResearchID, PullDownResearchObjectName, PullDownResearchSort | Wcc Rates RE-SEARCH links | frmWccRatesEdit cboResearch | read only |
| A11 | tblReferralAgencyWeeks | ReferralAgencyID, ReferralAgencyInvoiceEmail, ReferralAgencyInvoiceNote, ReferralAgencyInvoicePositionAtCompany, ReferralAgencyInvoicePrintName, ReferralAgencyInvoiceSentTimestamp, ReferralAgencyInvoiceSentUserName, ReferralAgencyWeekID, WeekEndingDate | Referral Agencies Invoice Report | frmReferralAgencyInvoicesSent / ReferralAgencyWeeks_Refresh | read and written |
| A12 | tblWccRatesAudit | AuditTimestamp, AuditType, AuditUserName, WccBaseNumber, WccCoExpPerDiemPerHr, WccContractWith_PayrollCoID, WccEMAC, WccFedUI, WCCID, WccMed, WccMLSCost, WccMLSMarkup, WccNotes, WccPenalty, WccRate, WccRate2015, WccRate2016, WccRate2017, WccRate2018, WccRate2019, WccRate2020, WccRate2021, WccRate2022, WccRate2023, WccRate2024, WccRate2025, WccRateActive, WccRateHide, WccRateID, WccRatesAuditID, WccRateType, WccSS, WccStateID, WccStateRate, WccStateUI | Wcc Rates audit copies | frmWccRatesHolding (basAudit) | written only |

## B. Columns on tables already approved (round 13)

| # | Table | Columns | Purpose | Access source | Notes |
|---|---|---|---|---|---|
| B1 | tblPullDownReferralAgencies | PullDownReferralAgencyStreet, City, StateID, Zip, Phone, PrintName, PositionAtCompany, InvoiceNote | Referral Agency Invoice Report | rptReferralAgencyInvoice | BankName stays excluded |
| B2 | tblCustomerContacts | CustomerContactKickback, CustomerContactKickbackTimes | Cust Contact Kickbacks | frmCustomerContactEmailAddressKickbacksProcess |  |
| B3 | tblEmployeeContacts | EmployeeContactCellCarrierID, EmailKickbackNotes, EmailKickbackCount, TextMsgAddressKickbackNotes, TextMsgAddressKickbackCount | Employee kickbacks | the two employee kickback process forms |  |
| B4 | tblCustomerWeeks | InvoiceSentTake, Paid | Email Invoice | cmdEmailInvoice_Click |  |
| B5 | tblEmployee | MaxTrackingID, MaxWeekEndingDate, EmployeeFolder | Employee Quick Search; the latest-assignment fields (SetEmployeeMaxFields) | frmEmployeeQuickSearch; basMcLabor.SetEmployeeMaxFields |  |
| B6 | tblEmployeePayrollCoOnSite | EmployeePayrollCoOnSiteJobApplicationDate, MaxWeekEndingDate, MaxTrackingID, PayrollInfoSentUserName, PayrollInfoSentTimestamp, PayrollInfoSentNotes | Employee Quick Search; SetEmployeeMaxFields | frmEmployeeQuickSearch; basMcLabor.SetEmployeeMaxFields | the HealthInsuranceID / Notes columns stay excluded |
| B7 | tblWccRates | WccStateRate, WccPenalty, WccMLSCost, WccMLSMarkup, WccSS, WccMed, WccStateUI, WccEMAC, WccFedUI, WccBaseNumber, WccNotes, WccRate2015-WccRate2025, WccRateHide | Wcc Rates | frmWccRatesHolding |  |

## C. New in round 14: tables

| # | Table | Columns requested | Purpose on This Week | Access source | Notes |
|---|---|---|---|---|---|
| C1 | tblCustomerImportUpdateFields | ControlHidden, ControlName, ControlRequired, CustomerImportUpdateFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, FieldName, ImportField, MatchField, TableName | Import to Update Hunter: the field catalogue, required fields ("Missing <field>;") and hidden columns | frmCustomerImportUpdateProcess (cboImportFieldN, HideColumns, cmdCheck) | read only. The current required fields come from these rows; nothing is assumed. |
| C2 | tblPullDownSalesmanSeeOtherSalesmen | PullDownSalesmanID, PullDownSalesmanOtherID, PullDownSalesmanSeeOtherSalesmenActive, PullDownSalesmanSeeOtherSalesmenID, PullDownSalesmanSeeOtherSalesmenSort | Per-user customer list: the other salesmen whose customers a salesman also sees | basOfficeStaff.FillOfficeStaffSalesman (run at login by frmLogin) | read only |
| C3 | tblPullDownHealthInsurancePolicies | PullDownHealthInsurancePolicyContractWith_PayrollCoID, PullDownHealthInsurancePolicyCostFamily, PullDownHealthInsurancePolicyCostIndividual, PullDownHealthInsurancePolicyCostIndividualAndChild, PullDownHealthInsurancePolicyCostIndividualAndSpouse, PullDownHealthInsurancePolicyDesc, PullDownHealthInsurancePolicyID, PullDownHealthInsurancePolicyLegalName | Office Staff Notes Health Insurance Calculator: the company's plan price list | frmHealthInsuranceCalculator cboHealthInsurancePolicyID | read only. Plan names and monthly costs only; no employee data. HLink not requested. |
| C4 | tblEmailTemplates | EmailTemplate, EmailTemplateAddresses, EmailTemplateAddressesBcc, EmailTemplateAddressesCc, EmailTemplateBody, EmailTemplateCompanyAddress, EmailTemplateFutureCallDays, EmailTemplateID, EmailTemplateImageCaption1, EmailTemplateImageCaption2, EmailTemplateImageCaption3, EmailTemplateImageCaption4, EmailTemplateImageCaptionLink1, EmailTemplateImageCaptionLink2, EmailTemplateImageCaptionLink3, EmailTemplateImageCaptionLink4, EmailTemplateImagePath1, EmailTemplateImagePath2, EmailTemplateImagePath3, EmailTemplateImagePath4, EmailTemplateLogoPath, EmailTemplateMonthYear, EmailTemplateQuery, EmailTemplateReportID, EmailTemplateSendType, EmailTemplateSignaturePath, EmailTemplateSort, EmailTemplateSubject, EmailTemplateText1, EmailTemplateText2, EmailTemplateText3, EmailTemplateText4, EmailTemplateType, EmailTemplateViewEmail | Email/Text Templates editor | frmEmailTemplates / frmEmailTemplatesList / frmEmailTemplatesPreview | read and written (Save, Up/Down, Delete) |
| C5 | tblEmailTemplateReports | EmailTemplateReport, EmailTemplateReportForm, EmailTemplateReportHTML, EmailTemplateReportID, EmailTemplateReportImageHeight1, EmailTemplateReportImageHeight2, EmailTemplateReportImageHeight3, EmailTemplateReportImageHeight4, EmailTemplateReportImageWidth1, EmailTemplateReportImageWidth2, EmailTemplateReportImageWidth3, EmailTemplateReportImageWidth4 | Email/Text Templates Newsletter selection and Build | frmEmailTemplates cboEmailTemplateReportID / cmdBuild | read only |

## D. New in round 14: columns on existing tables

| # | Table | Column | Purpose | Access source | Notes |
|---|---|---|---|---|---|
| D1 | SettingsBE | BCCEmail | Every Outlook send is BCC'd to the office address (Email Invoice, directions) | basEmailAndText.SendOutlookMessage |  |
| D2 | tblPullDownSalesman | PullDownSalesmanSeeCustomersID | Per-user customer rule (1 own customers, 2 all with others read-only, 3 all) | basGlobal.SetPullDownSalesmanSeeCustomersID (login) | BaseSalary, PercentCommission, Commissionable stay unmapped |
| D3 | tblCustomer | CustomerIsSetUp | Customer Menu: the Customer Setup popup list | basCustomerMenu.FillCustomerMenu |  |
| D4 | tblProject | DoNotShowInTracking | This Week job drop-down hides these jobs without the 'All Jobs in Tracking' feature | frmTrackingEdit cboProjectSelectDropDown RowSource | optional |

## E. Dropped from earlier proposals

- tblContractWithPermissions: not needed. frmLogin rebuilds it at every login from the user's tblFeature 'Contract With' rows
  (FeaturePermission(me, 'Contract With', <payroll company id>)); the website reads tblFeature / tblOfficeStaffPermission, already approved.

## F. Not database items, but still needed for full parity

- Office files: the signature / logo pictures named in tblEmailTemplates (Signatures\ and Logos\ under 00 Templates\Email Template Report Images),
  the newsletter HTML files under 00 Templates\Email Template Report HTML, and the newsletter images.
- The rows of the office tables above (shortcuts, help topics, import field catalogues, email templates) come over with the sync once approved;
  the website shows them as they are and never invents rows.
- A sending decision for Newsletter Search (SMTP account or Microsoft Graph in place of Outlook).
- Access exports still missing: qryEmployeeBio, qryCustomerContacts_AccountsReceivable, the contact-history action forms
  (frmContactHistoryAction, frmSalesHistoryAction, frmProjectAccidentReportContactHistoryAction, frmOutsideSystemContactHistoryAction).
