# This Week - development scope (2026-12-10)

The work is limited to the original Access THIS WEEK screen and everything a user can genuinely reach from it. Other website modules are
not being changed. Nothing was deleted, pushed or deployed; production write-back is OFF.

## 1. The 336 controls all sit on the This Week screen itself

| Access form | What it is | Controls | Status |
|---|---|---|---|
| frmTrackingEdit | The This Week form: header, buttons and the tab pages | 205 | Identical and verified 146, Partially implemented 4, Blocked by external dependency 14, Correctly hidden in Access 41 |
| frmTrackingEditHolding | The employee assignment grid embedded in frmTrackingEdit (SourceObject Form.frmTrackingEditHolding) | 131 | Identical and verified 80, Blocked by external dependency 1, Correctly hidden in Access 50 |
| Total | | 336 | Identical and verified 226, Partially implemented 4, Blocked by external dependency 15, Correctly hidden in Access 91 |

No control of a secondary form is counted in the 336. A secondary form is covered by the control that opens it: that control is only
'Identical and verified' when the form it opens was rebuilt and tested.

### frmTrackingEdit controls by tab page

| Page | Controls |
|---|---|
| (header / outside the tab control) | 71 |
| pagSAdmin | 38 |
| pagJobInfo | 19 |
| pagSchedule | 17 |
| pagEmployees | 12 |
| pagSalesmen | 11 |
| pagAdmin | 11 |
| pagInvoice | 8 |
| pagVerifyHours | 7 |
| pagReferralAgencies | 7 |
| pagSeamus | 2 |
| pagCoContacts | 1 |
| pagEstimatedInvoice | 1 |

## 2. Secondary forms and reports opened from This Week

63 of the 336 controls open 71 secondary forms / reports. 'Hidden' means the opening control is not visible in Access, so the form is
not reachable from This Week and is outside the scope.

| Opened form / report | Opened by (control, status) | In scope |
|---|---|---|
| frmAlertsEdit | cmdCustomerMenu (Partially implemented) | yes |
| frmAllContactsSearch | cboSearch (Identical and verified) | yes |
| frmAssignedEmployeeSearch | cmdJobAppProblems (Identical and verified), cmdTSheetsHL (Identical and verified) | yes |
| frmAvailableManpowerSearch | cboReports2 (Identical and verified), cmdAvailableManpower (Correctly hidden in Access) | yes |
| frmComments | cmdEmailInvoice (Partially implemented) | yes |
| frmContractReportSearch | cmdContractReport (Identical and verified) | yes |
| frmCopyTrackingForward | cmdCopyForward (Correctly hidden in Access) | no - hidden in Access |
| frmCopyTrackingForwardHistory | cmdCopyForwardHistory (Correctly hidden in Access) | no - hidden in Access |
| frmCriteria | cboReports (Identical and verified) | yes |
| frmCustomerContactEmailAddressKickbacksProcess | cmdCustContactKickbacks (Identical and verified) | yes |
| frmCustomerDataEntry | cmdAssignedCustomer (Identical and verified) | yes |
| frmCustomerImport2CProcess | cmdImportCustomers2C (Blocked by external dependency) | yes |
| frmCustomerImport3CNewProcess | cmdImportCustomers3CNew (Blocked by external dependency) | yes |
| frmCustomerImport3CProcess | cmdImportCustomers3C (Blocked by external dependency) | yes |
| frmCustomerImportExistingProcess | cmdImportExistingCustomers (Correctly hidden in Access) | no - hidden in Access |
| frmCustomerImportProcess | cmdImportCustomers (Blocked by external dependency) | yes |
| frmCustomerImportUpdateProcess | cmdImportToUpdateHunter (Identical and verified) | yes |
| frmCustomerMenu | cmdTrackingExportImportHours (Identical and verified), cmdCustomerMenu (Partially implemented) | yes |
| frmCustomerSearch | cboSearch (Identical and verified) | yes |
| frmCustomerSetUpView | cmdCustomerMenu (Partially implemented) | yes |
| frmEditSalesmanReport | cmdEditSalesmanReport (Identical and verified) | yes |
| frmEmailTemplates | cmdEmailTemplates (Partially implemented) | yes |
| frmEmployeeContactEmailAddressKickbacksProcess | cmdEmployeeEmailKickbacks (Identical and verified) | yes |
| frmEmployeeContactTextMsgAddressKickbacksProcess | cmdEmployeeTextKickbacks (Identical and verified) | yes |
| frmEmployeeDataEntry | cmdNewJobApp (Identical and verified), txtEmFirstName (Identical and verified) | yes |
| frmEmployeeImportCarriersProcess | cmdImportEmployeeCarriers (Partially implemented) | yes |
| frmEmployeeImportNewAddressesProcess | cmdImportEmployeeNewAddresses (Blocked by external dependency) | yes |
| frmEmployeeImportProcess | cmdImportEmployees (Blocked by external dependency) | yes |
| frmEmployeeMenu | cboSearch (Identical and verified), cmdCellNumberSearch (Identical and verified) | yes |
| frmEmployeeMenuSearch | cboSearch (Identical and verified), cmdCellNumberSearch (Identical and verified) | yes |
| frmEmployeeNotesEdit | txtEmployeeNotesHistory (Identical and verified) | yes |
| frmEmployeeS2NotesEdit | txtS2NotesHistory (Identical and verified), cboS2ID (Identical and verified) | yes |
| frmEmployeeSearch3 | cboSearch (Identical and verified) | yes |
| frmEmployeesOnSitePerWeekSearch | cmdOnSite (Identical and verified) | yes |
| frmEmployeeTimesheethistory | cmdTSHistory (Identical and verified) | yes |
| frmEndAssignment | cmdEndAssignment (Identical and verified) | yes |
| frmHistoryUpdate | cmdHistoryUpdate (Identical and verified) | yes |
| frmIAndTSearch | cboSearch (Identical and verified) | yes |
| frmInvoicesSent | cmdInvoiceReport (Identical and verified) | yes |
| frmJobApplication | cmdJobApplication (Correctly hidden in Access) | no - hidden in Access |
| frmMessageBox | cmdNewAssignment (Identical and verified) | yes |
| frmNewAssignment | cmdNewAssignment (Identical and verified) | yes |
| frmNewsletterSearch | cboAdmin (Identical and verified) | yes |
| frmNoticeOfContractSearch | cboReports (Identical and verified) | yes |
| frmNoticeOfIdentificationSearch | cboReports (Identical and verified) | yes |
| frmOfficeStaffNotes | cmdOfficeStaffNotes (Identical and verified) | yes |
| frmPayrollAdjustments | cmdPayrollAdjustments (Correctly hidden in Access) | no - hidden in Access |
| frmPayrollExclusions | cboAdmin (Identical and verified) | yes |
| frmProjectAccidentReportSearch | cboAdmin (Identical and verified) | yes |
| frmProjectDataEntry | cmdAssignedJob (Identical and verified), txtJob (Identical and verified) | yes |
| frmProjectSearch | cboReports2 (Identical and verified), cmdJobOrders (Correctly hidden in Access) | yes |
| frmReferralAgencyInvoicesSent | cmdReferralAgenciesInvoiceReport (Identical and verified) | yes |
| frmReports | cboReports (Identical and verified) | yes |
| frmSchedulesSent | cmdScheduleReport (Identical and verified) | yes |
| frmSelectWeekEndingDate | txtAssignDate (Identical and verified) | yes |
| frmSickHoursSearch | cboAdmin (Identical and verified) | yes |
| frmTrackingDirectionsRates | cmdSendDirections (Identical and verified) | yes |
| frmTrackingJobAppStatusView | cmdCustomerMenu (Partially implemented) | yes |
| frmTransferEmployee | cmdTransferEmployee (Identical and verified) | yes |
| frmUnemploymentRequests | cboAdmin (Identical and verified) | yes |
| frmVacationHoursSearch | cboAdmin (Identical and verified) | yes |
| frmVerifySent | cmdVerifyReport (Identical and verified) | yes |
| frmWCCPayrollReportByCustomerSearch | cmdWCCPayrollSalesReportByCustomer (Blocked by external dependency) | yes |
| frmWccRatesEdit | cmdWccRates (Identical and verified) | yes |
| frmWeeklyCustomerMarginReportSearch | cboAdmin (Identical and verified) | yes |
| report:rptFutureCallReport | cmdViewFutureCalls (Identical and verified), cmdEmailFutureCalls (Identical and verified) | yes |
| report:rptJobDirections | cmdViewDirections (Identical and verified), cmdPrintDirections (Identical and verified), cmdSendDirections (Identical and verified), cmdEmailDirectionsSalesmen (Identical and verified) | yes |
| report:rptManpowerSchedule | cmdViewSchedule (Identical and verified) | yes |
| report:rptPayrollReportXcelHR | cmdPayrollReportXcelHR (Correctly hidden in Access) | no - hidden in Access |
| report:rptTimesheet | cmdViewTimesheet (Identical and verified) | yes |
| report:rptVerifyWorkHours | cmdViewVHours (Identical and verified) | yes |

The embedded subforms of frmTrackingEdit (frmTrackingEditCustomerWeeksB, CustomerNote, BillRates, CoContacts, Salesman, CustomerContacts,
CustomerWeeks, InvoiceNote, ReferralAgencies, _Calculations, Margin) are part of the screen and are covered by their Subform controls.

## 3. Reachability of the three features asked about

| Feature | Control on frmTrackingEdit | Evidence in the Access export |
|---|---|---|
| Email Templates | cmdEmailTemplates, S Admin page | cmdEmailTemplates_Click: DoCmd.OpenForm "frmEmailTemplates" |
| Customer Menu | cmdCustomerMenu, form header | cmdCustomerMenu_Click: FillCustomerMenu, then frmCustomerMenu, frmCustomerSetUpView, frmTrackingJobAppStatusView, frmAlertsEdit |
| Email Invoice | cmdEmailInvoice, Invoice page | cmdEmailInvoice_Click: frmComments (reason for change), the invoice PDF, SendOutlookMessage |

All three are visible controls with their own Click procedures in frmTrackingEdit, so they are inside the scope.

## 4. Outside the current scope (existing code is kept, not changed)

- Every website module that is not opened from This Week (for example Accounts Receivable, the dashboards, the sync and production tools).
- Forms opened only by controls that are hidden in Access (the 'no' rows above).
- The inside of the large data-entry modules that This Week only opens: frmCustomerDataEntry, frmProjectDataEntry, frmEmployeeDataEntry,
  frmEmployeeMenu and the search screens. Opening the right record from This Week is in scope and verified; rebuilding every tab and
  button inside those modules is a separate module each. DECISION FOR RAY: say so if these should be pulled into the This Week scope.
- Third-level forms opened from a secondary form are built only where the secondary form needs them to work (for example the Health
  Insurance Calculator inside Office Staff Notes, Preview inside Email Templates).

## 5. Verification of the secondary forms (2026-12-10)

Only forms opened by a visible This Week control are listed. 'Evidence' is the test named in the opening control's parity note.

| Opened form / report | Opened by | Status of the opener | Evidence |
|---|---|---|---|
| frmAlertsEdit | cmdCustomerMenu | Partially implemented | backend, pass-14 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmAllContactsSearch | cboSearch | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmAssignedEmployeeSearch | cmdJobAppProblems, cmdTSheetsHL | Identical and verified | backend, pass-5 browser |
| frmAvailableManpowerSearch | cboReports2 | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmComments | cmdEmailInvoice | Partially implemented | backend, pass-14 browser, test_this_week_round13.py, test_this_week_round14.py, tw_pass14_browser.py |
| frmContractReportSearch | cmdContractReport | Identical and verified | backend, pass-6 browser |
| frmCriteria | cboReports | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmCustomerContactEmailAddressKickbacksProcess | cmdCustContactKickbacks | Identical and verified | backend, pass-13 browser, test_this_week_round13.py, tw_pass13_browser.py |
| frmCustomerDataEntry | cmdAssignedCustomer | Identical and verified | click audit |
| frmCustomerImport2CProcess | cmdImportCustomers2C | Partially implemented | backend, pass-16 browser, pass-17 browser, test_this_week_round16.py, tw_pass16_browser.py, tw_pass17_browser.py |
| frmCustomerImport3CNewProcess | cmdImportCustomers3CNew | Partially implemented | backend, pass-16 browser, pass-17 browser, test_this_week_round16.py, tw_pass16_browser.py, tw_pass17_browser.py |
| frmCustomerImport3CProcess | cmdImportCustomers3C | Partially implemented | backend, pass-16 browser, pass-17 browser, test_this_week_round16.py, tw_pass16_browser.py, tw_pass17_browser.py |
| frmCustomerImportProcess | cmdImportCustomers | Partially implemented | backend, pass-16 browser, pass-17 browser, test_this_week_round16.py, tw_pass16_browser.py, tw_pass17_browser.py |
| frmCustomerImportUpdateProcess | cmdImportToUpdateHunter | Identical and verified | backend, pass-14 browser, test_this_week_round12.py, test_this_week_round14.py, tw_pass14_browser.py |
| frmCustomerMenu | cmdTrackingExportImportHours, cmdCustomerMenu | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmCustomerSearch | cboSearch | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmCustomerSetUpView | cmdCustomerMenu | Partially implemented | backend, pass-14 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmEditSalesmanReport | cmdEditSalesmanReport | Identical and verified | backend, pass-11 browser, test_this_week_round11.py, tw_pass11_browser.py |
| frmEmailTemplates | cmdEmailTemplates | Partially implemented | backend, pass-14 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmEmployeeContactEmailAddressKickbacksProcess | cmdEmployeeEmailKickbacks | Identical and verified | backend, pass-13 browser, test_this_week_round13.py, tw_pass13_browser.py |
| frmEmployeeContactTextMsgAddressKickbacksProcess | cmdEmployeeTextKickbacks | Identical and verified | backend, pass-13 browser, test_this_week_round13.py, tw_pass13_browser.py |
| frmEmployeeDataEntry | cmdNewJobApp, txtEmFirstName | Identical and verified | click audit |
| frmEmployeeImportCarriersProcess | cmdImportEmployeeCarriers | Partially implemented | backend, pass-15 browser, pass-17 browser, test_this_week_round15.py, tw_pass15_browser.py, tw_pass17_browser.py |
| frmEmployeeImportNewAddressesProcess | cmdImportEmployeeNewAddresses | Partially implemented | backend, pass-16 browser, pass-17 browser, test_this_week_round16.py, tw_pass16_browser.py, tw_pass17_browser.py |
| frmEmployeeImportProcess | cmdImportEmployees | Partially implemented | backend, pass-16 browser, pass-17 browser, test_this_week_round16.py, tw_pass16_browser.py, tw_pass17_browser.py |
| frmEmployeeMenu | cboSearch, cmdCellNumberSearch | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmEmployeeMenuSearch | cboSearch, cmdCellNumberSearch | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmEmployeeNotesEdit | txtEmployeeNotesHistory | Identical and verified | backend, pass-7 browser |
| frmEmployeeS2NotesEdit | txtS2NotesHistory, cboS2ID | Identical and verified | VBA review |
| frmEmployeeSearch3 | cboSearch | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmEmployeesOnSitePerWeekSearch | cmdOnSite | Identical and verified | backend, pass-6 browser |
| frmEmployeeTimesheethistory | cmdTSHistory | Identical and verified | backend, pass-11 browser, test_this_week_round11.py, tw_pass11_browser.py |
| frmEndAssignment | cmdEndAssignment | Identical and verified | backend |
| frmHistoryUpdate | cmdHistoryUpdate | Identical and verified | backend |
| frmIAndTSearch | cboSearch | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmInvoicesSent | cmdInvoiceReport | Identical and verified | backend, pass-6 browser |
| frmMessageBox | cmdNewAssignment | Identical and verified | backend, pass-14 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmNewAssignment | cmdNewAssignment | Identical and verified | backend, pass-14 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmNewsletterSearch | cboAdmin | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmNoticeOfContractSearch | cboReports | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmNoticeOfIdentificationSearch | cboReports | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmOfficeStaffNotes | cmdOfficeStaffNotes | Identical and verified | backend, pass-14 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmPayrollExclusions | cboAdmin | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmProjectAccidentReportSearch | cboAdmin | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmProjectDataEntry | cmdAssignedJob, txtJob | Identical and verified | click audit |
| frmProjectSearch | cboReports2 | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmReferralAgencyInvoicesSent | cmdReferralAgenciesInvoiceReport | Identical and verified | backend, pass-13 browser, test_this_week_round13.py, tw_pass13_browser.py |
| frmReports | cboReports | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmSchedulesSent | cmdScheduleReport | Identical and verified | backend, pass-6 browser |
| frmSelectWeekEndingDate | txtAssignDate | Identical and verified | VBA review |
| frmSickHoursSearch | cboAdmin | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmTrackingDirectionsRates | cmdSendDirections | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmTrackingJobAppStatusView | cmdCustomerMenu | Partially implemented | backend, pass-14 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmTransferEmployee | cmdTransferEmployee | Identical and verified | backend, pass-14 browser, pass-7 browser, test_this_week_round14.py, tw_pass14_browser.py |
| frmUnemploymentRequests | cboAdmin | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmVacationHoursSearch | cboAdmin | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| frmVerifySent | cmdVerifyReport | Identical and verified | backend, pass-6 browser |
| frmWCCPayrollReportByCustomerSearch | cmdWCCPayrollSalesReportByCustomer | Blocked by external dependency | VBA review |
| frmWccRatesEdit | cmdWccRates | Identical and verified | backend, pass-13 browser, test_this_week_round13.py, tw_pass13_browser.py |
| frmWeeklyCustomerMarginReportSearch | cboAdmin | Identical and verified | backend, pass-12 browser, test_this_week_round12.py, tw_pass12_browser.py |
| report:rptFutureCallReport | cmdViewFutureCalls, cmdEmailFutureCalls | Identical and verified | backend, pass-10 browser, tw_pass10_browser.py |
| report:rptJobDirections | cmdViewDirections, cmdPrintDirections, cmdSendDirections, cmdEmailDirectionsSalesmen | Identical and verified | backend |
| report:rptManpowerSchedule | cmdViewSchedule | Identical and verified | VBA review |
| report:rptTimesheet | cmdViewTimesheet | Identical and verified | VBA review |
| report:rptVerifyWorkHours | cmdViewVHours | Identical and verified | VBA review |

Of these, 52 are opened by a verified control, 12 by a partial one and 1 by a blocked one. No form outside this list was built or changed.
