# This Week - button-by-button audit of the destination forms (round 45, 2026-12-14)

Every visible command / toggle button of the forms reachable from the 71 visible menu entries, from the Access SaveAsText exports (font-name artefacts excluded). One row per form x button; the state is the best state over the entries that open the form (a form shared by several entries is listed once; BLOCKED entries are blocked by their own data).

**State rules.** VERIFIED = the website control exists AND a suite presses it and asserts the effect (view toggles: the grid shows exactly that saved view's visible columns; Export: a real .xlsx with the grid rows; Save / Delete View: the saved-view list changes; Help: the form's own help topic; refresh buttons: a new data request and rows; ...). PARTIAL = the control exists but no suite asserts its effect, or the entry opens the website's own page instead of the Access form. BLOCKED = the entry's data is restricted / unavailable. NOT IMPLEMENTED = approved data exists but no control. Opening a window is never counted as VERIFIED on its own.

**Totals (unique form x button): 701 - VERIFIED 105, PARTIAL 191, BLOCKED 405, NOT IMPLEMENTED 0.** Per menu entry (a shared form counted once per entry): 1343 rows.

## frmAccumulatedReferralSearch - 16 BLOCKED
entries: Employee Bonus Expense Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdReferralReport | Referral Report | opens frmAccumulatedReferralEmployeeSearch, prompts |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdShortcuts | &Shortcuts | no handler found |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblPullDownAccRefStatus; tblEmployee.AccRefStatusID; tblEmployee.AccumulatedReferralNotes; tblPayrollAdjustmen |

## frmActiveCustomersSearch - 4 PARTIAL, 14 VERIFIED
entries: Active Customers

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | prompts |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdClearFilters | Clear Filters | filters, prompts |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdExportView | Export View | export, filters, prompts | yes | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | page.tsx, WeekSearch.tsx | tw_pass37_browser.py:49, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass37_browser.py:49, tw_pass39_buttons.py (sweep) |
| cmdReportDateChangeNext | Next | no handler found |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdReportDateChangeNow | Now | no handler found |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdReportDateChangePrevious | Previous | no handler found |  | WeekSearch.tsx | tw_pass37_browser.py:57 | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:57 |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdWeekEndingDateRefresh | Refresh | prompts, refreshes |  | WeekSearch.tsx | tw_pass37_browser.py:68, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:68, tw_pass39_buttons.py (sweep) |
| cmdZero | Zero | prompts |  | WeekSearch.tsx | tw_pass37_browser.py:74, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:74, tw_pass39_buttons.py (sweep) |
| tglView01 | Default | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView02 | View 02 | no handler found |  | WeekSearch.tsx | tw_pass37_browser.py:71, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:71, tw_pass39_buttons.py (sweep) |
| tglView03 | View 03 | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView04 | View 04 | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView05 | View 05 | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |

## frmAssignedEmployeeSearch - 13 VERIFIED, 40 PARTIAL
entries: Attendance, Deleted Employees, Email Addresses, Employee Licenses, Face Meeting, Health Ins, ID Drivers License, Interview Questions, OSHA, Resume or Work History, Smart Phone

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| Toggle10 | All Hours Not In | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle11 | All T Sheets Not In | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle20 | Last Week | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle21 | This Week | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle22 | Next Week | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle25 | All T Sheets In | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle26 | All | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle27 | All Hours In | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle38 | All Verify Sent | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle39 | All Verify Not Sent | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle48 | Co Verify Not In | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| Toggle49 | Co Verify In | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdAction | OK | closes, prompts |  | AssignedSearch.tsx | tw_pass34_browser.py:83 | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass34_browser.py:83 |
| cmdCancel | Cancel | closes, prompts |  | AssignedSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdClearHL | Clear HL | queries / writes, prompts | yes | AssignedSearch.tsx, page.tsx | - | PARTIAL | bound in AssignedSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdClearSelect | Clear | queries / writes, prompts, refreshes | yes | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdCurrentWeekVsRefresh | Refresh | prompts, refreshes |  | AssignedSearch.tsx | tw_pass34_browser.py:121 | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass34_browser.py:121 |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | AssignedSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdEmailAllHoursNotIn | Email All Hours Not In | prompts |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdEmailAllTSheetsNotIn | Email All T Sheets Not In | prompts |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdExportView | Export View | export, filters, prompts | yes | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdHLinkTimesheetBrowse | Browse | queries / writes, prompts | yes | AssignedSearch.tsx, page.tsx | - | PARTIAL | bound in AssignedSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdHelp | &Help | no handler found |  | AssignedSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdNoLiveCheck | No Live Check | queries / writes, prompts | yes | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdQuickRefresh | Quick Refresh | queries, prompts, refreshes |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdRefresh | Refresh | queries / writes, prompts, refreshes | yes | AssignedSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdReport | Report | report, filters, closes, prompts |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdSaveView | Save View | prompts, refreshes |  | AssignedSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdSelectAll | All | filters, queries / writes, prompts, refreshes | yes | AssignedSearch.tsx, page.tsx | - | PARTIAL | bound in AssignedSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdSendAsText | Send as Text | prompts |  | AssignedSearch.tsx, page.tsx | - | PARTIAL | bound in AssignedSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdSendLiveCheck | Send Live Check | queries / writes, prompts | yes | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdTSHistory | TS History | opens frmEmployeeTimesheethistory, prompts |  | AssignedSearch.tsx, page.tsx | - | PARTIAL | bound in AssignedSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdTextVerifyOnJob | Text Verify on Job | prompts |  | AssignedSearch.tsx, page.tsx | - | PARTIAL | bound in AssignedSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdWeekEndingDateRefresh | Refresh | prompts, refreshes |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| cmdZero | Zero | prompts |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView01 | Default | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView02 | Hr Notes | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView03 | Text Info | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView04 | V Co Text | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView05 | Hrs | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView06 | 40 Hours | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView07 | Default | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView08 | View 08 | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView09 | View 09 | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView10 | View 10 | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView11 | View 11 | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView12 | View 12 | no handler found |  | AssignedSearch.tsx | - | PARTIAL | bound in AssignedSearch.tsx; no suite asserts the result after clicking it |
| tglView13 | Default | no handler found |  | AssignedSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView14 | View 14 | no handler found |  | AssignedSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView15 | View 15 | no handler found |  | AssignedSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView16 | View 16 | no handler found |  | AssignedSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView17 | View 17 | no handler found |  | AssignedSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView18 | View 18 | no handler found |  | AssignedSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in AssignedSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |

## frmCheckWeeklyRatesSearch - 2 PARTIAL, 10 VERIFIED
entries: Check Weekly Rates

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, WeekSearch.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) |
| cmdClearFilters | Clear Filters | filters, prompts |  | WeekSearch.tsx | tw_pass38_browser.py:130, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass38_browser.py:130, tw_pass39_buttons.py (sweep) |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | page.tsx, WeekSearch.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) |
| cmdReportDateChangeNext | Next | no handler found |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdReportDateChangeNow | Now | no handler found |  | WeekSearch.tsx | tw_pass38_browser.py:99 | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass38_browser.py:99 |
| cmdReportDateChangePrevious | Previous | no handler found |  | WeekSearch.tsx | tw_pass38_browser.py:94 | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass38_browser.py:94 |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdWeekEndingDateRefresh | Refresh | prompts, refreshes |  | WeekSearch.tsx | tw_pass38_browser.py:75, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass38_browser.py:75, tw_pass39_buttons.py (sweep) |
| cmdZero | Zero | prompts |  | WeekSearch.tsx | tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) |

## frmCopyToPerDiem - 3 BLOCKED
entries: Copy to Per Diem

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdCopyToPerDiem | Copy to Per Diem | closes, prompts |  | - | - | BLOCKED | tblPullDownHealthInsurance; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteHealthInsuranceID; tblTracking.C |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsurance; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteHealthInsuranceID; tblTracking.C |
| cmdSelectEmployees | Select Employees | opens frmEmployeeAssignmentSearch, prompts |  | - | - | BLOCKED | tblPullDownHealthInsurance; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteHealthInsuranceID; tblTracking.C |

## frmCustomerInsuranceCertReqsReportSearch - 30 BLOCKED
entries: Insurance Certificate Request Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| Toggle26 | This Week | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| Toggle27 | Last Week | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| Toggle46 | This Year | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| Toggle47 | Last Year | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| Toggle57 | Latest Request | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| Toggle58 | All Requests | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdAction | OK | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdRefreshByCriteria | Refresh | prompts, refreshes |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdReportDateChangeNext | Next | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdReportDateChangeNow | Now | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdReportDateChangePrevious | Previous | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdShortcuts | &Shortcuts | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdUpdateColumn | Update Column | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdWeekEndingDateRefresh | Refresh | prompts, refreshes |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdYearNext | Next | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdYearPrevious | Previous | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglReportDateChangeLockStartEnd |  | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView01 | View 01 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |

## frmCustomerInsuranceCertReqsSearch - 16 BLOCKED
entries: Insurance Certificate Request Search

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdRangeRefresh | Refresh | prompts, refreshes |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |
| tglView06 | View 06 | no handler found |  | - | - | BLOCKED | tblCustomerInsuranceCertReqs |

## frmDatapayApplication - 9 BLOCKED
entries: Datapay App

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAddIPGPayrollCo | Add IPG Payroll Co | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdClear | Clear | prompts |  | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdClose | Close | closes, prompts |  | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdConvert | Convert → | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdDoNotSave | Do NOT Save | prompts |  | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdOnboardingLink | Onboarding Link | prompts |  | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdPaste | Paste | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |
| cmdSave | Check/Save | opens frmDatapayApplicationMatches, frmEmployeeDataEntry, queries, prompts |  | - | - | BLOCKED | tblPullDownBankAccountTypes; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownIDTitles |

## frmDirectionsSearch - 18 BLOCKED
entries: Directions

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | prompts |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdClearSelect | Clear | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdSelectAll | All | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdSendEmails | Send Emails | prompts |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdShortcuts | &Shortcuts | no handler found |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| tglView01 | View 01 | no handler found |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblPullDownEmails; tblCustomer.CustomerExcludeFromDirections; tblProject.ProjectExcludeFromDirections; tblTrac |

## frmEmployeeAdvanceReportSearch - 12 BLOCKED
entries: Employee Advance Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| cmdRefresh | Refresh | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |
| tglView06 | View 06 | no handler found |  | - | - | BLOCKED | tblEmployeeAdvances; tblPayrollAdjustments.EmployeeAdvanceID |

## frmEmployeeDataEntry - 46 PARTIAL
entries: New Employee MLS, New SUB

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAddIPGPayrollCo | Add IPG Payroll Co | queries / writes, prompts, refreshes | yes | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdAddNew | Employee | opens frmAddNewEmployee, queries / writes, prompts | yes | EmployeeQuickSearch.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdAddPlaceholder | Placeholder | opens frmAddNewPlaceholder, queries / writes, prompts | yes | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdAddSUB | SUB | opens frmAddNewEmployeeSUB, queries / writes, prompts | yes | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdAvailableManpowerHistory | H | opens frmEmployeePostEmployeeAsAvailableNotesEdit, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdCopyEmFirstLastAddress | G | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdCopyForMobileApp | Copy for Mobile App | 042 | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdCopyFullName | Copy | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdDelete | Delete | prompts, refreshes |  | page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdDeleteLetterHistory | Delete Letter History | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdDeletePostcardHistory | Delete Postcard History | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdDeleteTextHistory | Delete Text History | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdEditEmFullName | Edit | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdEmployeeDuplicate | Is Duplicate? | queries, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdEmployeeWorkHistory | Work History | opens frmAssignedEmployeeSearch, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdFormLetter | Form Letter | opens frmFormLetterEmployee, queries, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdHelp | &Help | no handler found |  | AssignedSearch.tsx, page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdJobApplicationScreen | Job Application Screen | opens frmJobApplication, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdJobApplicationScreenT_R | Job App Screen T&&R | opens frmJobApplicationT_R, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdNext | Next | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdPopulateAll | Populate All | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdPrevious | Previous | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdSave | Save | queries, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdSearchDuplicates | Search Duplicates | opens frmEmployeeSearch3, prompts, refreshes |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdSeeRegularSUB | See Regular / SUB | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdShortcuts | &Shortcuts | no handler found |  | page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdUIHistory | H | opens frmEmployeeOnUnemploymentNotesEdit, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom01 | 11 Sales | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom02 | T&&R | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom03 | 12 Cancel HI | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom04 | 13 Sick Hours | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom05 | 14 Vacation Hours | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom06 | 15 Options | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom07 | 16 Advances | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom08 | 17 Adjustments | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoBottom09 | 18 401(k) Payments | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop01 | 01 Empl Info | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop02 | 02 Contacts | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop03 | 03 Lic / Questions | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop04 | 04 I-9 / W-4 | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop05 | 05 OSHA + DOT | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop06 | 06 DD | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop07 | 07 Health Ins | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop08 | 08 Job App Status | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop09 | 09 Job App Summary | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglEmployeeInfoTop10 | 10 Rates | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |

## frmEmployeeHealthInsuranceByMonthSearch - 24 BLOCKED
entries: Employee Health Ins By Month Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| Toggle10 | Alarms | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| Toggle26 | All | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| Toggle43 | Remove Hide | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| Toggle44 | All | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdAction | Ok | prompts |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdEditHealthInsurance | Edit Health Insurance | opens frmEmployeeHealthInsuranceSearch, prompts |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdRefresh | Refresh | filters, prompts, refreshes |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdRunFilter1 | Refresh | filters, prompts |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdUpdateHealthInsurance | Update Health Insurance | prompts, refreshes |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView01 | View 01 | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView02 | Notes | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView03 |  | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView04 |  | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView05 |  | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView06 |  | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView07 |  | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |
| tglView08 |  | no handler found |  | - | - | BLOCKED | tblPullDownHealthInsuranceFlags |

## frmEmployeeHoursByMonthSearch - 1 PARTIAL, 6 VERIFIED
entries: Employee Hours By Month Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | HoursReport.tsx | - | PARTIAL | bound in HoursReport.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | HoursReport.tsx, page.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx, page.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | HoursReport.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | prompts, refreshes |  | HoursReport.tsx, page.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx, page.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) |
| cmdRunFilter1 | Refresh | filters, prompts |  | HoursReport.tsx | tw_pass38_browser.py:166, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx; asserted in tw_pass38_browser.py:166, tw_pass39_buttons.py (sweep) |
| cmdRunFilter2 | Refresh | filters, prompts |  | HoursReport.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdZero | Zero | prompts |  | HoursReport.tsx | tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx; asserted in tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) |

## frmEmployeeHoursByWeekSearch - 1 PARTIAL, 6 VERIFIED
entries: Employee Hours By Week Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | HoursReport.tsx | - | PARTIAL | bound in HoursReport.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | HoursReport.tsx, page.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx, page.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | HoursReport.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | prompts, refreshes |  | HoursReport.tsx, page.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx, page.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) |
| cmdRunFilter1 | Refresh | filters, prompts |  | HoursReport.tsx | tw_pass38_browser.py:166, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx; asserted in tw_pass38_browser.py:166, tw_pass39_buttons.py (sweep) |
| cmdRunFilter2 | Refresh | filters, prompts |  | HoursReport.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdZero | Zero | prompts |  | HoursReport.tsx | tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) | VERIFIED | bound in HoursReport.tsx; asserted in tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) |

## frmEmployeeResearchSearch - 16 BLOCKED
entries: Employee Research

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdDeleteRecords | Delete Records | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdShortcuts | &Shortcuts | no handler found |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblEmployeeResearch; tblPullDownEmployeeResearchTypes |

## frmEmployeeReviewSearch - 2 PARTIAL, 15 VERIFIED
entries: Employee Review Search

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| Toggle32 | Yes | no handler found |  | EmployeeNotesEdit.tsx | tw_pass38_browser.py:275 | VERIFIED | bound in EmployeeNotesEdit.tsx; asserted in tw_pass38_browser.py:275 |
| Toggle33 | No | no handler found |  | EmployeeNotesEdit.tsx | - | PARTIAL | bound in EmployeeNotesEdit.tsx; no suite asserts the result after clicking it |
| cmdAction | OK | closes, prompts |  | ViewSearch.tsx | - | PARTIAL | bound in ViewSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, ViewSearch.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) |
| cmdClearFilters | Clear Filters | filters, prompts |  | ViewSearch.tsx | tw_pass38_browser.py:130, tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:130, tw_pass39_buttons.py (sweep) |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdExportView | Export View | export, filters, prompts | yes | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdFirstAndLastWeeksAssigned | First and Last Weeks Assigned | queries / writes, prompts, refreshes | yes | ViewSearch.tsx | tw_pass38_browser.py:284 | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:284 |
| cmdHelp | &Help | no handler found |  | EmployeeNotesEdit.tsx, page.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in EmployeeNotesEdit.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | page.tsx, ViewSearch.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdZero | Zero | prompts |  | ViewSearch.tsx | tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) |
| tglView01 | Default | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView02 | View 02 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView03 | View 03 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView04 | View 04 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView05 | View 05 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |

## frmFour01KReportSearch - 19 BLOCKED
entries: 401(k) Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdClearSelect | Clear | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdPaymentsRefresh | Payments Refresh | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdSelectAll | All | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdSendPackage | Send Package | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdShortcuts | &Shortcuts | no handler found |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblEmployeeFour01KWeeklyPayments; tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteFour01KFirstWeek; tblEmplo |

## frmFullTimeEmployeesByMonthSearch - 16 PARTIAL
entries: Full-Time Employees by Month

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | ViewSearch.tsx | - | PARTIAL | bound in ViewSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, ViewSearch.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | PARTIAL | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep); form is |
| cmdClearFilters | Clear Filters | filters, prompts |  | ViewSearch.tsx | tw_pass38_browser.py:130 | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:130; form is PARTIAL: built and tested on isolated d |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested |
| cmdExportView | Export View | export, filters, prompts | yes | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested on isolat |
| cmdHelp | &Help | no handler found |  | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | page.tsx, ViewSearch.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | PARTIAL | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep); form is  |
| cmdRunFilter1 | Refresh | prompts, refreshes |  | ViewSearch.tsx | tw_pass38_browser.py:166, tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:166, tw_pass39_buttons.py (sweep); form is PARTIAL:  |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested |
| cmdZero | Zero | prompts |  | ViewSearch.tsx | tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep); form is PARTIAL:  |
| tglView01 | Default | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested on isolat |
| tglView02 | View 02 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested on isolat |
| tglView03 | View 03 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested on isolat |
| tglView04 | View 04 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested on isolat |
| tglView05 | View 05 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested on isolat |
| tglView06 | View 06 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: built and tested on isolat |

## frmIAndTSearch - 14 PARTIAL
entries: Tracking Search

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | HoursSearch.tsx | - | PARTIAL | bound in HoursSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | HoursSearch.tsx, page.tsx | tw_pass36_browser.py:137 | PARTIAL | bound in HoursSearch.tsx, page.tsx; asserted in tw_pass36_browser.py:137; form is PARTIAL: By Week built; invo |
| cmdClearSelect | Clear | queries / writes, prompts, refreshes | yes | HoursSearch.tsx | - | PARTIAL | bound in HoursSearch.tsx; no suite asserts the result after clicking it |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | HoursSearch.tsx, page.tsx | - | PARTIAL | bound in HoursSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdEmailInvoices | Email Invoices | report, closes, prompts |  | HoursSearch.tsx | tw_pass35_browser.py:160 | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass35_browser.py:160; form is PARTIAL: By Week built; invoice View / |
| cmdExportView | Export View | export, filters, prompts | yes | HoursSearch.tsx | - | PARTIAL | bound in HoursSearch.tsx; no suite asserts the result after clicking it |
| cmdHelp | &Help | no handler found |  | HoursSearch.tsx, page.tsx | - | PARTIAL | bound in HoursSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdInvoicePaymentsSearch | Invoice Payments Search | opens frmCustomerInvoicePaymentsSearch, prompts |  | HoursSearch.tsx | - | PARTIAL | bound in HoursSearch.tsx; no suite asserts the result after clicking it |
| cmdPrintInvoices | Print Invoices | report, print, queries / writes, closes, prompts | yes | HoursSearch.tsx | tw_pass35_browser.py:142 | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass35_browser.py:142; form is PARTIAL: By Week built; invoice View / |
| cmdRefresh | Refresh | queries / writes, prompts, refreshes | yes | HoursSearch.tsx, page.tsx | - | PARTIAL | bound in HoursSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdSaveInvoicesToSinglePDF | Save Invoices to Single PDF | report, closes, prompts |  | HoursSearch.tsx | - | PARTIAL | bound in HoursSearch.tsx; no suite asserts the result after clicking it |
| cmdSaveView | Save View | prompts, refreshes |  | HoursSearch.tsx, page.tsx | - | PARTIAL | bound in HoursSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdSelectAll | All | queries / writes, prompts, refreshes | yes | HoursSearch.tsx, page.tsx | - | PARTIAL | bound in HoursSearch.tsx, page.tsx; no suite asserts the result after clicking it |
| cmdViewInvoices | View Invoices | report, closes, prompts |  | HoursSearch.tsx | tw_pass35_browser.py:150 | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass35_browser.py:150; form is PARTIAL: By Week built; invoice View / |

## frmInvoicesByWeekSearch - 5 PARTIAL, 7 VERIFIED
entries: Invoices by Week Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | ReportSearch.tsx | - | PARTIAL | bound in ReportSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, ReportSearch.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ReportSearch.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx, ReportSearch.tsx | - | PARTIAL | bound in page.tsx, ReportSearch.tsx; no suite asserts the result after clicking it |
| cmdExportView | Export View | export, filters, prompts | yes | ReportSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ReportSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | page.tsx, ReportSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ReportSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | prompts, refreshes |  | page.tsx, ReportSearch.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ReportSearch.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) |
| cmdReportDateChangeNext | Next | no handler found |  | ReportSearch.tsx | - | PARTIAL | bound in ReportSearch.tsx; no suite asserts the result after clicking it |
| cmdReportDateChangeNow | Now | no handler found |  | ReportSearch.tsx | tw_pass38_browser.py:99 | VERIFIED | bound in ReportSearch.tsx; asserted in tw_pass38_browser.py:99 |
| cmdReportDateChangePrevious | Previous | no handler found |  | ReportSearch.tsx | tw_pass38_browser.py:94 | VERIFIED | bound in ReportSearch.tsx; asserted in tw_pass38_browser.py:94 |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx, ReportSearch.tsx | - | PARTIAL | bound in page.tsx, ReportSearch.tsx; no suite asserts the result after clicking it |
| cmdWeekEndingDateRefresh | Refresh | refreshes |  | ReportSearch.tsx | tw_pass38_browser.py:75, tw_pass39_buttons.py (sweep) | VERIFIED | bound in ReportSearch.tsx; asserted in tw_pass38_browser.py:75, tw_pass39_buttons.py (sweep) |
| tglReportDateChangeLockStartEnd |  | no handler found |  | ReportSearch.tsx | - | PARTIAL | bound in ReportSearch.tsx; no suite asserts the result after clicking it |

## frmInvoicesContactSearch - 29 BLOCKED
entries: Invoices Contact Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| Toggle10 | AR Report | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle11 | Up to Term | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle12 | Over Term | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle13 | Over 60 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle14 | Over 90 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle15 | Over 120 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle16 | 01 Invoice | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle19 | All Accounts | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle22 | Up to 30 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle23 | Over 30 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdAction | Ok | prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdQBRefresh | Open Invoice Refresh | prompts, refreshes |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView02 | Contact Info | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView06 | View 06 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView07 | View 07 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView08 | View 08 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView09 | View 09 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView10 | View 10 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView11 |  | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView12 |  | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |

## frmManpowerContactSearch - 34 BLOCKED
entries: Manpower Contact Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| Toggle10 | AR Report | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle11 | Up to 30 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle12 | Over 30 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle13 | Over 60 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle14 | Over 90 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle15 | Over 120 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle16 | 01 Invoice | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle19 | All Accounts | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle26 | All Contacts | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle27 | One Contact per Customer | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle28 | Up to Term | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle29 | Over Term | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdAction | Ok | prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdQBRefresh | Open Invoice Refresh | prompts, refreshes |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView02 | Contact Info | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView06 | View 06 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView07 | View 07 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView08 | View 08 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView09 | View 09 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView10 | View 10 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView11 |  | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView12 |  | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |

## frmMarginByWeekSearch - 3 PARTIAL, 6 VERIFIED
entries: Margin by Week Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | ReportSearch.tsx | - | PARTIAL | bound in ReportSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, ReportSearch.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ReportSearch.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | page.tsx, ReportSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ReportSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | prompts, refreshes |  | page.tsx, ReportSearch.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ReportSearch.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) |
| cmdReportDateChangeNext | Next | no handler found |  | ReportSearch.tsx | - | PARTIAL | bound in ReportSearch.tsx; no suite asserts the result after clicking it |
| cmdReportDateChangeNow | Now | no handler found |  | ReportSearch.tsx | tw_pass38_browser.py:99 | VERIFIED | bound in ReportSearch.tsx; asserted in tw_pass38_browser.py:99 |
| cmdReportDateChangePrevious | Previous | no handler found |  | ReportSearch.tsx | tw_pass38_browser.py:94 | VERIFIED | bound in ReportSearch.tsx; asserted in tw_pass38_browser.py:94 |
| cmdWeekEndingDateRefresh | Refresh | refreshes |  | ReportSearch.tsx | tw_pass38_browser.py:75, tw_pass39_buttons.py (sweep) | VERIFIED | bound in ReportSearch.tsx; asserted in tw_pass38_browser.py:75, tw_pass39_buttons.py (sweep) |
| tglReportDateChangeLockStartEnd |  | no handler found |  | ReportSearch.tsx | - | PARTIAL | bound in ReportSearch.tsx; no suite asserts the result after clicking it |

## frmMultipleJobsPerEmployeeSearch - 23 BLOCKED
entries: Multiple Jobs per Employee

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdAddSpacers | Add Spacers | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblTracking.SiteName |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdClearSelect | Clear | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblTracking.SiteName |
| cmdDelete | Delete Assignments | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblTracking.SiteName |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblTracking.SiteName |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblTracking.SiteName |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblTracking.SiteName |
| cmdRefreshWeekEndingDate | Refresh | prompts, refreshes |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdReportDateChangeNext | Next | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdReportDateChangeNow | Now | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdReportDateChangePrevious | Previous | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdSearch | Search | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| cmdSelectAll | All | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblTracking.SiteName |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblTracking.SiteName |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblTracking.SiteName |

## frmOSHALinkSentReportSearch - 14 BLOCKED
entries: OSHA Link Sent Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblEmployee.OSHANumber; tblEmployee.OSHANumberSentTimestamp; tblEmployee.OSHANumberSentUserName |

## frmPhoneNumberSearch - 14 BLOCKED
entries: Phone Number Search

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | prompts |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdSearch | Search | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| tglView 01 | View01 | no handler found |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblEmployeeReferences; tblInsuranceCompanies; tblInsuranceCompanyClaimsAdjusters; tblProjectAccidentReports |

## frmProjectSearch - 18 PARTIAL
entries: Current Jobs

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdCancel | Cancel | closes, prompts |  | page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdDeletePost | Remove / Delete Post | queries / writes, prompts, refreshes | yes | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdHLinkRateReportBrowse | Browse for Rate Report | queries / writes, prompts | yes | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdHelp | &Help | no handler found |  | page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdPostAJob | Post a Job | opens frmPostAJob, prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| cmdZero | Zero | prompts |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglView01 | Default | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglView02 | Foreman's Name | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglView03 | Start Time | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglView04 | Job Instructions | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglView05 | Office Note | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |
| tglView06 |  | no handler found |  | - | - | PARTIAL | the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1 |

## frmProjectSiteAddressAndWCCChangesSearch - 19 BLOCKED
entries: Job Address and WCC Changes

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | prompts |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdReportDateChangeNext | Next | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdReportDateChangeNow | Now | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdReportDateChangePrevious | Previous | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdWeekEndingDateRefresh | Refresh | prompts, refreshes |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| tglReportDateChangeLockStartEnd |  | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblProjectSiteAddressNotes; tblProjectWCCNotes |

## frmQBOpenInvoices - 5 BLOCKED
entries: Seamus QB

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownAging; tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdInvoiceNotesHistory | Invoice Notes History | prompts, refreshes |  | - | - | BLOCKED | tblPullDownAging; tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdRefresh | Refresh | filters, prompts, refreshes |  | - | - | BLOCKED | tblPullDownAging; tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdRefreshNotes | Refresh Notes | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownAging; tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdReport | Report | report, closes, prompts |  | - | - | BLOCKED | tblPullDownAging; tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |

## frmSchoolingReportSearch - 15 BLOCKED
entries: Schooling Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblEmployeeSchooling |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblEmployeeSchooling |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblEmployeeSchooling |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeSchooling |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblEmployeeSchooling |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployeeSchooling |
| cmdRefresh | Refresh | print, filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeSchooling |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeSchooling |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblEmployeeSchooling |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblEmployeeSchooling |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblEmployeeSchooling |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblEmployeeSchooling |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblEmployeeSchooling |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblEmployeeSchooling |
| tglView06 | View 06 | no handler found |  | - | - | BLOCKED | tblEmployeeSchooling |

## frmSickHoursSearch - 33 PARTIAL
entries: Sick Hours Report - All

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | HoursSearch.tsx | - | PARTIAL | bound in HoursSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | HoursSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance  |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | HoursSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance  |
| cmdExportView | Export View | export, filters, prompts | yes | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| cmdHelp | &Help | no handler found |  | HoursSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance  |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | HoursSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance  |
| cmdRunFilter1 | Refresh | prompts, refreshes |  | HoursSearch.tsx | tw_pass35_browser.py:99, tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass35_browser.py:99, tw_pass39_buttons.py (sweep); form is PARTIAL:  |
| cmdRunFilter2 | Fill | queries / writes, prompts, refreshes | yes | HoursSearch.tsx | tw_pass35_browser.py:91 | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass35_browser.py:91; form is PARTIAL: used / balance / prior-year /  |
| cmdSaveView | Save View | prompts, refreshes |  | HoursSearch.tsx, page.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx, page.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance  |
| tglView01 | Default | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView02 | View 02 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView03 | View 03 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView04 | View 04 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView05 | View 05 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView06 | View 06 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView07 | View 07 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView08 | View 08 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView09 | View 09 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView10 | View 10 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView11 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView12 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView13 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView14 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView15 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView16 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView17 | View 17 | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView18 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView19 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView20 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView21 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView22 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView23 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |
| tglView24 |  | no handler found |  | HoursSearch.tsx | tw_pass39_buttons.py (sweep) | PARTIAL | bound in HoursSearch.tsx; asserted in tw_pass39_buttons.py (sweep); form is PARTIAL: used / balance / prior-ye |

## frmToolsReportSearch - 15 BLOCKED
entries: Tools Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | closes, prompts |  | - | - | BLOCKED | tblEmployeeTools |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblEmployeeTools |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblEmployeeTools |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeTools |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblEmployeeTools |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployeeTools |
| cmdRefresh | Refresh | print, filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeTools |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblEmployeeTools |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblEmployeeTools |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblEmployeeTools |
| tglView02 | View 02 | no handler found |  | - | - | BLOCKED | tblEmployeeTools |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblEmployeeTools |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblEmployeeTools |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblEmployeeTools |
| tglView06 | View 06 | no handler found |  | - | - | BLOCKED | tblEmployeeTools |

## frmTrackingReportSearch - 33 BLOCKED
entries: Assignments, Placeholders, Referral Agencies

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdAddSpacers | Add Spacers | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdClearFilters | Clear Filters | filters, prompts |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdClearSpacers | Clear Spacers | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdExportView | Export View | export, filters, prompts | yes | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdReportDateChangeNext | Next | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdReportDateChangeNow | Now | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdReportDateChangePrevious | Previous | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdRunPreviousAssignment | Run Previous Assignment | 024 | prompts |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdRunPreviousAvManP | Run Previous Av Man P | 025 | prompts |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdWeekEndingDateRefresh | Refresh | prompts, refreshes |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| cmdZero | Zero | prompts |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglReportDateChangeLockStartEnd |  | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView02 | P && L | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView03 | Place Holder | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView04 | P && L Detailed | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView05 | Referral Agency | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView06 | Assignments | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView07 | View 07 | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView08 | View 08 | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView09 | View 09 | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView10 | View 10 | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView11 | Email Report | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView12 |  | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView13 |  | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView14 |  | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |
| tglView15 | Av Man P History | no handler found |  | - | - | BLOCKED | tblPullDownEmStateVsSiteStateFilters; tblTracking.EmStateCityID; tblTracking.SiteState |

## frmVerifyHoursContactSearch - 29 BLOCKED
entries: Verify Hours Contact Report

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| Toggle10 | AR Report | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle11 | Up to 30 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle12 | Over 30 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle13 | Over 60 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle14 | Over 90 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle15 | Over 120 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle16 | 01 Invoice | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle19 | All Accounts | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle22 | Up to Term | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| Toggle23 | Over Term | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdAction | Ok | prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdCancel | Cancel | closes, prompts |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdQBRefresh | Open Invoice Refresh | prompts, refreshes |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| cmdSaveView | Save View | prompts, refreshes |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView01 | Default | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView02 | Contact Info | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView03 | View 03 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView04 | View 04 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView05 | View 05 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView06 | View 06 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView07 | View 07 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView08 | View 08 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView09 | View 09 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView10 | View 10 | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView11 |  | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |
| tglView12 |  | no handler found |  | - | - | BLOCKED | tblPullDownCreditTermLimits; tblQBOpenInvoices; tblCustomer.CreditTermLimitID |

## frmWCCOnSiteSearch - 4 PARTIAL, 14 VERIFIED
entries: WCC On Site

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | OK | prompts |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdClearFilters | Clear Filters | filters, prompts |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdExportView | Export View | export, filters, prompts | yes | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | page.tsx, WeekSearch.tsx | tw_pass37_browser.py:49, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass37_browser.py:49, tw_pass39_buttons.py (sweep) |
| cmdReportDateChangeNext | Next | no handler found |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdReportDateChangeNow | Now | no handler found |  | WeekSearch.tsx | - | PARTIAL | bound in WeekSearch.tsx; no suite asserts the result after clicking it |
| cmdReportDateChangePrevious | Previous | no handler found |  | WeekSearch.tsx | tw_pass37_browser.py:57 | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:57 |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx, WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdWeekEndingDateRefresh | Refresh | prompts, refreshes |  | WeekSearch.tsx | tw_pass37_browser.py:68, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:68, tw_pass39_buttons.py (sweep) |
| cmdZero | Zero | prompts |  | WeekSearch.tsx | tw_pass37_browser.py:74, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:74, tw_pass39_buttons.py (sweep) |
| tglView01 | Default | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView02 | View 02 | no handler found |  | WeekSearch.tsx | tw_pass37_browser.py:71, tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass37_browser.py:71, tw_pass39_buttons.py (sweep) |
| tglView03 | View 03 | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView04 | View 04 | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView05 | View 05 | no handler found |  | WeekSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in WeekSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |

## frmWebsiteApplication - 6 BLOCKED
entries: Web App MLS

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdClear | Clear | prompts |  | - | - | BLOCKED | tblPullDownEmployeeContactTitles; tblPullDownHowReferred |
| cmdClose | Close | closes, prompts |  | - | - | BLOCKED | tblPullDownEmployeeContactTitles; tblPullDownHowReferred |
| cmdConvert | Convert → | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblPullDownEmployeeContactTitles; tblPullDownHowReferred |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblPullDownEmployeeContactTitles; tblPullDownHowReferred |
| cmdPaste | Paste | queries / writes, prompts | yes | - | - | BLOCKED | tblPullDownEmployeeContactTitles; tblPullDownHowReferred |
| cmdSave | Save | opens frmEmployeeDataEntry, queries / writes, prompts | yes | - | - | BLOCKED | tblPullDownEmployeeContactTitles; tblPullDownHowReferred |

## frmWebsiteApplicationHSG - 6 BLOCKED
entries: Web App HSG

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdClear | Clear | prompts |  | - | - | BLOCKED | tblEmployeeReferences; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownRaces |
| cmdClose | Close | closes, prompts |  | - | - | BLOCKED | tblEmployeeReferences; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownRaces |
| cmdConvert | Convert → | queries / writes, prompts, refreshes | yes | - | - | BLOCKED | tblEmployeeReferences; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownRaces |
| cmdHelp | &Help | no handler found |  | - | - | BLOCKED | tblEmployeeReferences; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownRaces |
| cmdPaste | Paste | queries / writes, prompts | yes | - | - | BLOCKED | tblEmployeeReferences; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownRaces |
| cmdSave | Save | opens frmEmployeeDataEntry, queries / writes, prompts | yes | - | - | BLOCKED | tblEmployeeReferences; tblPullDownEmployeeContactTitles; tblPullDownHowReferred; tblPullDownRaces |

## frmYearlyRevenueSearch - 2 PARTIAL, 14 VERIFIED
entries: Yearly Revenue

| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |
|---|---|---|---|---|---|---|---|
| cmdAction | Ok | prompts |  | ViewSearch.tsx | - | PARTIAL | bound in ViewSearch.tsx; no suite asserts the result after clicking it |
| cmdCancel | Cancel | closes, prompts |  | page.tsx, ViewSearch.tsx | tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass38_browser.py:240, tw_pass39_buttons.py (sweep) |
| cmdClearFilters | Clear Filters | filters, prompts |  | ViewSearch.tsx | tw_pass38_browser.py:130, tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:130, tw_pass39_buttons.py (sweep) |
| cmdDeleteView | Delete View | queries / writes, prompts, refreshes | yes | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdExportView | Export View | export, filters, prompts | yes | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdHelp | &Help | no handler found |  | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdRefresh | Refresh | filters, queries / writes, prompts, refreshes | yes | page.tsx, ViewSearch.tsx | tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass38_browser.py:65, tw_pass39_buttons.py (sweep) |
| cmdSaveView | Save View | prompts, refreshes |  | page.tsx, ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in page.tsx, ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| cmdSearch | Search | no handler found |  | ViewSearch.tsx | - | PARTIAL | bound in ViewSearch.tsx; no suite asserts the result after clicking it |
| cmdZero | Zero | prompts |  | ViewSearch.tsx | tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass38_browser.py:201, tw_pass39_buttons.py (sweep) |
| tglView01 | Default | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView02 | View 02 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView03 | View 03 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView04 | View 04 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView05 | View 05 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
| tglView06 | View 06 | no handler found |  | ViewSearch.tsx | tw_pass39_buttons.py (sweep) | VERIFIED | bound in ViewSearch.tsx; asserted in tw_pass39_buttons.py (sweep) |
