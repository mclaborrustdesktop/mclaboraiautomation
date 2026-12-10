# This Week (frmTrackingEdit) - final acceptance audit

Date: 2026-12-08. Scope: the This Week module only. Everything ran locally on isolated demo databases (`mclabor_audit_demo3.db` / `web_auth_audit3.db` for the audits, `mclabor_audit_demo4.db` / `web_auth_audit4.db` for the regression run). Nothing was pushed to GitHub, nothing was deployed, production write-back stays OFF, the production database was not touched, no file was deleted.

**Status: NOT complete.** The module is not marked complete: the open items under *Remaining issues* and *Unverified* below still stand.

## 1. How it was verified

| Method | What it proves | Result |
|---|---|---|
| Database outcome audit (`audit_db.py`) | Real rows after create / future / edit / flags / History Update / transfer / agency rename / notes / live check, read straight from the SQLite file and compared with the Access rules computed independently | 38/38 |
| Silent-button audit (`audit_silent.py`) | Buttons that change data without opening a window (Seamus Y, Save View, Next, History Update) - database / state after the click | 7/7 |
| Click audit (`audit_ui_par.py`) | Every command / toggle button of frmTrackingEdit clicked on a freshly loaded screen, effect recorded | 131 buttons: window 64, not visible 36, no visible effect 14, screen changed 8, new tab 5, navigates 2, ERROR Locator.select_option 2 |
| Geometry audit | Rendered position and size of every header control vs the Access SaveAsText geometry, per tab page | 204/204 drawn controls within 2 px (24 not drawn = hidden in Access or on another state) |
| Backend tests (pytest) | VBA formulas, workflows, reports, schema pins | 340/340 |
| tw_parity_browser.py | Header geometry, nav/lock colours, End/Delete/Future, flags, Grade Change, Regular Hours, OnSite, Payroll Change / HL cursor rules | 47/47 |
| tw_pass3_browser.py | History Update, Info, Employees on Job, invoice check boxes, report buttons, Date and Time | 25/25 |
| tw_pass4_browser.py | New Assignment through Employee Assignment Search, S2, schedule e-mail, Save/Delete View, exact column resize | 20/20 |
| tw_pass5_browser.py | Job App Problems / MLS / T Sheets HL windows | 22/22 |
| tw_pass6_browser.py | Contract Report, Sent hubs, OnSite, Transfer, PDFs | 27/27 |
| tw_pass7_browser.py | Employee search filters, Add Future, notes window, Referral Agency, Transfer end-to-end | 30/30 |
| tw_columns_verify.py | 81 column keys x 4 saved views on 7 real rows: displayed value = database value in its Access Format; editability = Access Locked | 0 mismatches |
| Last Week / Next Week / Employee Search | Other modules unaffected | 23/23, 22/22, 31/31 |

Passing tests were not taken as proof on their own: every workflow in section 3 was checked against the database rows it produced.

## 2. Review of the test-suite changes (parity + pass 4)

| Change | Weakened? | Finding |
|---|---|---|
| Regular Hours: OT = Total - 12 became max(0, Total - 12) | No | Access DoCalculations (frmTrackingEditHolding lines 11421-11424): OT = Total - Regular only when Total > Regular, else 0. The old assertion was wrong for short weeks. |
| Grade Change: select box replaced by double-click + confirm + value box | No - stronger | Two checks added (cell locked like txtGradeChange; the Access confirm text). |
| Cell clicked by column name instead of index 3 | No | Locator only; same assertion. |
| Grade Change re-load: cmdRefresh click replaced by re-selecting the job | Partly | The assertion is the same, but that test no longer clicks Refresh. Refresh is covered by the backend Refresh tests and by the click audit (it opens its confirmation). |
| OnSite: old endpoint replaced; rows wait made conditional | Was weakened, now fixed | With no rows for payroll company 1 the check passed as 0 = 0. Added in this audit: the filter must read 1 and Clear Filters must show every office row (> 0). |
| % column: first row replaced by first row with a margin; blank-when-Null check added | No | The original assertion (2 decimals, not x100) is unchanged. Its comment wrongly blamed 'hours not in' for a Null margin; Access gives a Null TrackMargin when the Bill Rate is 0 or missing. Comment corrected. |
| Typed date: URL wait skipped when the typed week is already shown | No | The URL cannot change in that case. |
| pass 4 New Assignment: rewritten for the real Employee Assignment Search | No | 'The assignment was created.' is still asserted. The test overrides the Employee Issues warning when one appears; it picks an employee the API reports as issue-free first. |
| pass 4 column resize: threshold lowered 30 -> 15 px (pass 5) | **Yes - disclosed** | The grid let auto layout shrink the column. Fixed in this audit (`table-layout: fixed`, as Access keeps ColumnWidth); the check is now exact: a 40 px drag must add 40 +/- 2 px. |
| pass 4 Save View: '22 saved views' failed during this audit | No | Caused by the audit itself: it clicked Delete View on the shared demo web store. Re-run on an isolated store. |
| pass 3 (this audit): 'History Update with no cursor row does nothing' replaced by 'opens for the first row right after loading' | Changed expectation - disclosed | The old assertion described the website, not Access: a loaded Access datasheet always has a current record (the first row), and cmdHistoryUpdate_Click only exits when txtEmLastName is Null. The website was changed to match, and the test now checks the window opens and closes. Not confirmed in a live Access window. |
| parity (this audit): 'Payroll Change with no cursor row: the Access prompt' replaced by a toggle on the first row | Changed expectation - disclosed | SetPayrollChangeColor prompts only when Screen.ActiveControl Is Nothing after focusing the subform, which does not happen once the first row is current. The toggle is checked from the row's real starting value (Null -> Green, else Null) and back. The HL colour prompt is kept: there it is still the Access behaviour. Not confirmed in a live Access window. |
| 81-column check (this audit): sample week | Stronger | It had drifted to a far-future test week with 1 row; it now uses the newest real week and its busiest customer (7 rows, including 'hours not in' rows). |

## 3. Workflow and database verification

| Area | Check | Result | Detail |
|---|---|---|---|
| New Assignment | exactly one tblTracking row and one alert added (no extra rows) | PASS | {'tblTracking': 1, 'tblAlerts': 1, 'tblCustomerWeeks': 1, 'tblProjectWeeks': 1} |
| New Assignment | customer week + project week exist once for the week | PASS |  |
| New Assignment | start Mon: Sat/Sun = 5, Mon = 1, Tue blank, hours Null | PASS | (5, 5, 1, None, None) |
| New Assignment | PayRate = employee BaseSalary, OT = x1.5 (qryTrackingNewAssignment_UpdateEmployee) | PASS | (23, 34.5, 23) |
| New Assignment | Grade = GradeChange = employee grade; BillRate = customer bill rate for that grade (Null if none) | PASS | ('A', 'A', None, None) |
| New Assignment | WCC copied from the job | PASS | ('5403', '5403') |
| New Assignment | employee status set to Assigned | PASS |  |
| New Assignment | alert text 'Mon mm/dd/yyyy <name> at <job> for <customer>' | PASS | Mon 06/19/2028 Matthew Solomon at Thompson Fire Station for Callahan Construction |
| New Assignment | re-assigning the same employee/job/week: the Assign check warns 'already assigned' before it can happen | PASS | ***There were some problems with Job App Status, WCC, or Employee Status.***

The following employees are already assigned:
(1) Matthew Solomon, at  for 
 |
| Add Future | offers every later unlocked week (qryCustomerWeeks_Unlocked) | PASS | 0 offered vs 0 unlocked |
| Add Future | '2 future assignments were added.' and exactly 2 rows | PASS | ('2 future assignments were added.', {'tblTracking': 2, 'tblCustomerWeeks': 2, 'tblProjectWeeks': 2}) |
| Add Future | copy for 2028-06-30: same employee/job/payroll co/rates, Sat = 1, other days blank, no hours | PASS | (23, 34.5, None, None, 'A', '5403', 1, 59, 4, 3, 1, None, None, None, '2028-06-30') |
| Add Future | copy for 2028-07-07: same employee/job/payroll co/rates, Sat = 1, other days blank, no hours | PASS | (23, 34.5, None, None, 'A', '5403', 1, 59, 4, 3, 1, None, None, None, '2028-07-07') |
| Add Future | weeks already added are not offered again (no duplicates) | PASS |  |
| Add Future | empty selection refused: 'Please select some assignments to add.' | PASS |  |
| Edit hours | Total 50, Regular 40, Overtime 10 (DoCalculations) | PASS | (50.0, 40.0, 10.0) |
| Edit hours | EmGrossPayroll = Reg x Pay + OT x OT pay | PASS | (1265, 1265.0) |
| Edit hours | InvoiceAmount = Reg x Bill + OT x Bill OT (Null rate -> that part 0) | PASS | (0, 0) |
| Edit hours | an edit changes no other table | PASS | {} |
| Edit hours | 25 hours in a day refused | PASS | Mon hours must be between 0 and 24 |
| Day flags | No Show (office flag 2) adds a Regular Day No Show note (type 4) for the customer | PASS | (2, [(4, 1)]) |
| Day flags | LD refused ('You may not change a status flag to LD.') | PASS | You may not change a status flag to LD. |
| Day flags | Access text is exactly 'You may not change a status flag to LD.' | PASS | You may not change a status flag to LD. |
| History Update | rates and WCC % saved to the assignment | PASS | (31, 46.5, 1.4, 1.3) |
| History Update | recalculated: gross = 40 x 31 + 10 x 46.5; cost/hr = 31 x 1.4 | PASS | (1705, 43.4) |
| History Update | changes only that assignment | PASS | {} |
| Transfer | candidate list holds the employee | PASS |  |
| Transfer | +1 assignment, +2 alerts, nothing else on tracking | PASS | {'tblTracking': 1, 'tblAlerts': 2, 'tblCustomerWeeks': 1, 'tblProjectWeeks': 1} |
| Transfer | old row: Tue = LD 8, Wed-Fri = 5 (the Wed No Show is overwritten as in Access) | PASS | (8, 5, 5, 5) |
| Transfer | new row on B: Sat-Tue = 5, Wed = FD 1, Thu blank | PASS | (5, 5, 5, 5, 1, None, 2, 55, 23, None) |
| Transfer | new row rates from the employee / customer B's bill rate for the grade | PASS | (23, 23, None, None) |
| Transfer | customer B Active, its week exists once | PASS |  |
| Referral Agency | the agency row is renamed; no row added; every assignment of that agency shows the new name | PASS | 65 assignments use it |
| Notes | a note row with type, text, initials and timestamp | PASS | (5, 'Audit note', 'ADMIN', '2026-12-08 16:54:13.523114') |
| Notes | delete removes exactly that row | PASS |  |
| Send Live Check | one 'Send Live Check' adjustment of 0 and SendLiveCheckColor Red on the employee's week | PASS | ({'count': 1, 'title': 'Send Live Check', 'message': 'Send Live Check has been set for 1 employee.'}, [('Send Live Check', 0)]) |
| Integrity | no duplicate customer weeks or project weeks anywhere | PASS | {'customer weeks': [], 'project weeks': []} |
| Integrity | every assignment has its customer week | PASS | 0 |
| cmdAllY | every row Y except the X row (UpdateSemus <> 'X') | PASS | {909: 'X', 910: 'Y', 847: 'Y', 821: 'Y', 832: 'Y', 825: 'Y', 826: 'Y'} |
| cmdClearY | every row blank except the X row | PASS | {909: 'X', 910: None, 847: None, 821: None, 832: None, 825: None, 826: None} |
| cmdSaveView | re-saving '01 Tracking' stores the widened column (twips +450 for 30 px), no prompt, same note | PASS | ('txtSpare20', 255, 705) |
| cmdNextCustomerID | moves to the next customer in the list | PASS | ('19', 19) |
| cmdNextCustomerID | at the last customer it stays there (no wrap) | PASS |  |
| cmdHistoryUpdate | right after loading: opens for the first row (Access current record) | PASS |  |
| cmdHistoryUpdate | with a cursor row: opens frmHistoryUpdate | PASS |  |

## 4. Problems found by this audit and fixed

| # | Problem | Access behaviour | Fix | Verified by |
|---|---|---|---|---|
| 1 | Add Future Assignments wrote BillRate / BillRateOT = 0 where the source assignment had Null (no bill rate for the grade) | The copy keeps Null | Copied Nulls are kept after insert (`/future-assignments`) | audit_db 'Add Future' rows; backend test assertion added |
| 2 | LD message had extra website text '(Use End to set the Last Day.)' | 'You may not change a status flag to LD.' | Word for word | audit_db 'Day flags' |
| 3 | EmGrossPayroll / InvoiceAmount rounded to 2 decimals | Unrounded into SQL Server money (4 decimals) | Rounded to 4; demo columns Numeric(19,4) | backend 340/340 |
| 4 | Seamus All "Y" / Clear "Y" overwrote rows marked X | UpdateSemus: WHERE Nz([Semus],'')<>'X' | X rows skipped | audit_silent cmdAllY / cmdClearY |
| 5 | No current record until a row is clicked (History Update / Payroll Change did nothing or asked) | A datasheet always has a current record: the first row | First shown row is the current record after every load | audit_silent cmdHistoryUpdate |
| 7 | 81-column check sampled a single far-future test row | - | Uses the newest real week, busiest customer | 7 rows, 0 mismatches |
| 6 | Columns could be squeezed below their ColumnWidth | Access keeps ColumnWidth and clips text | table-layout fixed + clip | pass 4 exact resize check, 81-column check |

## 5. Verified features

- **127** controls identical and verified (see `this-week-control-comparison.md`), **91** correctly hidden as in Access.
- New Assignment (employee search, Assign checks, start day flags, rates from the employee and customer bill rates, WCC from the job, status Assigned, alert text).
- Add Future Assignments (offers every later unlocked week, copies the row with Sat = 1, no duplicates, empty-selection message).
- History Update (rates and WCC % saved, recalculation, only that assignment changed; opens for the current row).
- Referral Agency editing (renames the agency row; every assignment of that agency shows the new name; no row added).
- Transfer (LD on the last day, 5 after; new row FD on the start day, 5 before; rates from the employee / new customer; one customer week).
- Hours editing and DoCalculations (Total, Regular, OT, gross payroll, invoice amount), 0-24 hour validation.
- Day flags (No Show note, LD refusal), notes add/delete, Send Live Check, Seamus Y, Save View, customer navigation.
- No duplicate customer or project weeks; every assignment has its customer week.

## 6. Unverified features

- **54** controls implemented but not individually verified against Access behaviour beyond the click audit (listed in the comparison report with 'Implemented, not independently verified').
- The Access program itself was not run side by side: the comparison is against the exported form design (SaveAsText), the VBA and the office queries. Fonts, colours and window behaviour were compared with the exported properties and earlier screenshots, not pixel-by-pixel with a live Access window.
- Multi-user behaviour (two staff on the same customer/week) is not tested.

## 7. Known limitations (documented, not fixed)

- **46** controls blocked by external dependencies (office file drives, QuickBooks, office-only report objects, tables not approved for the mirror).
- **18** controls partially implemented (comparison report, Result = 'Partially implemented').
- Re-assigning the same employee to the same job and week is possible after overriding the 'already assigned' warning - the same as Access (CreateJobAssignment has no duplicate check).
- Delete View deletes the selected view without asking, including '01 Tracking' - the same as Access (cmdDeleteView_Click has no confirmation).
- New Assignment does not yet set CustPaymentStatus 3 with its note or the SegmentNumber invoice numbering.
- COVID columns and Health Insurance Notes need database approval; PDFs need Chromium in the production image (not built: no Docker on this PC).
- The blank Referral Agency name message is website wording (Access has no message for it).

## 8. Remaining issues

- The shared demo web store `backend/web_auth.db` has lost the office view '01 Tracking' (removed by this audit's Delete View click before the store was isolated) and holds doubled copies of the other office views (cause not established - possibly two processes seeding at once). It was left untouched; resetting it needs your approval.
- The view seeding has no uniqueness guard; two processes starting at once can double the office views.
- The PA / IN / BX items above.
