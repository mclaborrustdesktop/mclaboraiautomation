# This Week mirror - re-audit of the blocked buttons (round 48)

Source: `tools/this-week-tests/evidence/button_audit_final.json` (701 Access buttons = every visible button of every menu entry, one row per form x button).

## Taxonomy used from this round

| State | Category | Meaning |
|---|---|---|
| VERIFIED | - | a browser test clicks the website control and asserts the effect |
| PARTIAL | Pending owner approval / Implementation limitation / Disabled write-back | the control exists; part of its behaviour is withheld or limited (exact reason per row) |
| NOT IMPLEMENTED | Unbuilt but technically implementable | needs no restricted column and no write; just not built yet |
| BLOCKED | Pending owner approval | a table / column the website is not approved to read |
| BLOCKED | Unavailable database fields | columns missing from the approved mirror (low sensitivity, derivable ones are derived) |
| BLOCKED | Disabled write-back | the Access action writes; production write-back is OFF |
| BLOCKED | Intentional security restriction | personal / financial / health data the site is deliberately not given |

## Totals

| State | Category | Buttons |
|---|---|---|
| BLOCKED | Disabled write-back | 5 |
| BLOCKED | Intentional security restriction | 110 |
| BLOCKED | Pending owner approval | 256 |
| BLOCKED | Unavailable database fields | 59 |
| NOT IMPLEMENTED | Unbuilt but technically implementable | 8 |
| PARTIAL | Disabled write-back | 1 |
| PARTIAL | Implementation limitation | 3 |
| PARTIAL | Pending owner approval | 16 |
| VERIFIED | - | 243 |

Total: 701

## Genuinely blocked, by form (restricted / write-dependent / unapproved data)

| Form | Buttons | Category | Exact dependency |
|---|---:|---|---|
| frmEmployeeDataEntry | 34 | Intentional security restriction | the form edits the employee master record; its core fields are restricted or unapproved in the mirror (tblEmployee.SSNum, EmAddress, EmMailStreet / City / State / Zip / StateCityID, FiledJobApplicationID, PostEmployeeAsAvailable*, |
| frmManpowerContactSearch | 34 | Pending owner approval | tblQBOpenInvoices + credit-term limits |
| frmTrackingReportSearch | 33 | Unavailable database fields | tblPullDownEmStateVsSiteStateFilters + tblTracking.EmStateCityID / SiteState |
| frmCustomerInsuranceCertReqsReportSearch | 30 | Pending owner approval | tblCustomerInsuranceCertReqs |
| frmInvoicesContactSearch | 29 | Pending owner approval | tblQBOpenInvoices (open QuickBooks invoices) + tblCustomer.CreditTermLimitID + credit-term lookup |
| frmVerifyHoursContactSearch | 29 | Pending owner approval | tblQBOpenInvoices + credit-term limits |
| frmEmployeeHealthInsuranceByMonthSearch | 24 | Intentional security restriction | tblEmployee health-insurance columns + tblPullDownHealthInsuranceFlags (health data) |
| frmFour01KReportSearch | 19 | Pending owner approval | tblEmployeeFour01KWeeklyPayments and the 401(k) columns of tblEmployeePayrollCoOnSite (benefit / payroll data) |
| frmProjectSiteAddressAndWCCChangesSearch | 19 | Pending owner approval | tblProjectSiteAddressNotes, tblProjectWCCNotes (business notes) |
| frmDirectionsSearch | 18 | Unavailable database fields | tblPullDownEmails, tblCustomer.CustomerExcludeFromDirections, tblProject.ProjectExcludeFromDirections (the denormalized site columns are derivable) |
| frmCustomerInsuranceCertReqsSearch | 16 | Pending owner approval | tblCustomerInsuranceCertReqs (customer insurance certificate requests) |
| frmEmployeeResearchSearch | 16 | Pending owner approval | tblEmployeeResearch + tblPullDownEmployeeResearchTypes (office research notes on employees) |
| frmAccumulatedReferralSearch | 16 | Pending owner approval | referral bonus data: tblPullDownAccRefStatus, tblEmployee.AccRefStatusID / AccumulatedReferralNotes, tblPayrollAdjustments.EmployeeReferredID |
| frmSchoolingReportSearch | 15 | Pending owner approval | tblEmployeeSchooling (employee deductions) |
| frmToolsReportSearch | 15 | Pending owner approval | tblEmployeeTools (employee deductions) |
| frmOSHALinkSentReportSearch | 14 | Intentional security restriction | tblEmployee.OSHANumber(+SentTimestamp/UserName): the employee's OSHA card number |
| frmPhoneNumberSearch | 14 | Intentional security restriction | insurance claims adjusters, accident reports, employee references, project owners (injury / personal contact data) |
| frmEmployeeAdvanceReportSearch | 12 | Pending owner approval | tblEmployeeAdvances, tblPayrollAdjustments.EmployeeAdvanceID, gross-payroll helper (payroll / financial data) |
| frmDatapayApplication | 9 | Intentional security restriction | employee application with bank-account type, ID titles, referral sources (personal and financial data) and it writes |
| frmAssignedEmployeeSearch | 7 | Unavailable database fields | see Directions |
| frmWebsiteApplication | 6 | Intentional security restriction | employee application: contact titles, referral sources (personal data) and it writes |
| frmWebsiteApplicationHSG | 6 | Intentional security restriction | employee application: race, references, contact titles (personal data) and it writes |
| frmQBOpenInvoices | 5 | Pending owner approval | tblQBOpenInvoices, tblPullDownAging, credit terms, tblCustomer.ARInvoiceNotes / QBCustomerID |
| frmEmployeeDataEntry | 4 | Disabled write-back | writes data: production write-back is disabled; also the form edits the employee master record; its core fields are restricted or unapproved in the mirror (tblEmployee.SSNum, EmAddress, EmMailStreet / City / State / Zip / StateCit |
| frmCopyToPerDiem | 3 | Intentional security restriction | needs the health-insurance id of the employee's payroll company + denormalized customer columns; the action itself writes (per diem) |
| frmIAndTSearch | 1 | Pending owner approval | owner approval / write-back |
| frmProjectSearch | 1 | Disabled write-back | owner approval / write-back |
| frmProjectSearch | 1 | Unavailable database fields | owner approval / write-back |

## Is anything in the blocked list buildable from data that is already approved?

Checked form by form against the approved SQL schema (`backend/app/_schema_data.py`) and each form's exported saved queries:

* **No** blocked form can be completed from approved data alone. Every one needs a table or column that is not in the approved schema (or is health / SSN / bank / payroll data, or writes).
* Closest to unblocking (low sensitivity, one approval each): **Tracking Report Search** (33 buttons) needs only `tblPullDownEmStateVsSiteStateFilters` - the two tblTracking columns it names are derivable from approved `tblEmployee.EmStateCityID` / `tblProject.SiteStateCityID`; **Directions Search** (18) needs `tblPullDownEmails` + the two `*ExcludeFromDirections` flags - the denormalized site columns are derivable.
* **Employee Data Entry** (46 buttons): 8 read-only buttons (Previous / Next, Help, Shortcuts, Copy Full Name, Copy for Mobile App, Search Duplicates, Work History) need no restricted column - classified *Unbuilt but technically implementable*. Not built this round: the Access form's information lives in the `sfrOtherEmployeeInfo` subform and its ten toggle pages (Contacts, Lic / Questions, I-9 / W-4, OSHA + DOT, DD, Health Ins, Job App ...), most of which hold SSN / ID / health / bank data, so a faithful window would be a header plus mostly-empty pages. The other 38 are restricted (SSN, EmAddress / EmMail* address columns, FiledJobApplicationID, unemployment / post-as-available columns) or write.
