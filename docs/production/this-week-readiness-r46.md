# This Week - production-readiness report (round 46, 2026-12-15)

Release candidate: local commits only (nothing pushed, nothing deployed). Original Access database, SERVER-1, synchronization, the approved schema (85 tables / 958 columns), payroll-company permissions and production configuration are unchanged; write-back stays OFF.

## 1. Evidence (all re-run after the last change)
| Check | Result |
|---|---|
| Backend pytest (whole suite) | 475 passed, 0 failed |
| Frontend: tsc, vitest, production build | clean, 13/13, compiled |
| Browser chain pass 13, 14, 25, 26, 34-37 | 29, 35, 12, 24, 17, 21, 25, 12 - all pass |
| pass 38 (nine new forms) | 75/75 |
| pass 39 (button sweep, 17 forms / modes) | 244/244 |
| pass 40 (Assigned Employee, T Sheets + Job App Problems) | 30/30 |
| pass 41 (Invoice Search buttons) | 11/11 |
| audit_db.py | 39/39 |
| Real-data rehearsal (approved Computer 27 copy, PostgreSQL mirror, production shape) | all new routes 200, no server error, only permitted payroll companies, restricted columns unmapped, write route 423 |
| Direct Access comparisons (saved queries run in real Access; see inventory) | 0 differences on 7 forms + week / month / quarter numbering |
| Real Access forms vs website geometry | 13 forms: 0 mismatches (Sick Hours 51/51, Assigned Employee 71 shown controls, Tracking Search 17 - the rest are mode-specific) |

## 2. Button audit (this-week-button-audit.md, 701 form x button)
VERIFIED 203 (a suite presses the website control and asserts the effect; was 105) - PARTIAL 21 - BLOCKED 398 - NOT IMPLEMENTED 79.
Blocked by category: pending owner approval 255, intentional security restriction 76, unavailable database fields 58, disabled write-back 9. Not implemented: 79 (the Employee Data Entry / Project Search pages replace the Access forms; Multiple Jobs per Employee; the Report button in two modes).
Remaining PARTIAL: Full-Time Employees by Month (16: works, closed on real data until EmployeeExcludeFromReports is approved); HL Browse and TS History (the action needs the office drives), Invoice Payments Search (opens the Accounts Receivable report, not a customer-specific payments form), E-mail Invoices (write-back), Save to Single PDF (needs the Chromium image on the server).

## 3. Defects found and fixed by the assertions this round
- MsgBox titles were always "Microsoft Access" on the Assigned Employee and Invoice Search messages (Send Live Check, No Live Check, Send as Text Failed, Email Salesperson, Text Verify on Job Failed, Clear Hyperlink, View Invoices Failed, Save Invoices to Single PDF Failed): titles now as in the VBA.
- Controls nested two levels deep inside a hidden option frame (the Yes / No labels) were drawn over the Next Week toggle of Job App Problems: a control is now hidden when any ancestor is hidden.
- Unsaved views left the Assigned Employee grid with 0 columns and made Save View a no-op; the modal Notes window opened under the Review Search; Invoices by Week used the wrong help key (earlier in this round).
- Send as Text with an empty message now validates like cmdSendAsText (Send as Text Failed).
- Test isolation: tests no longer depend on far-future rows created by other test modules, and the permission test restores its rows in finally.

## 4. Misclassification corrected
Multiple Jobs per Employee was blocked: its only unapproved columns are tblTracking.CustomerBusName / SiteName (copies, derivable by join). It is buildable (read path); the delete also recalculates tblPerDiemEmployees (unapproved), so that write stays isolated-only. Not built yet (NOT IMPLEMENTED, 23 buttons). The other blocked forms were re-scanned: each has at least one real unapproved table or column.

## 5. Limitations that need the owner (nothing here was bypassed)
1. tblEmployeeB.EmployeeExcludeFromReports (opens Full-Time Employees by Month).
2. Seamus Lien Summary and the QuickBooks-based reports: field-level request in this-week-approvals-and-permissions-r45.md.
3. Shared-password identity decides the payroll companies everyone can see (SITE_DEFAULT_USER): choose a least-privilege staff record or individual sign-in.
4. The 76 security-restricted buttons (health, ID, applications, claims) stay blocked; the other 255 await individual approvals.
5. Chromium image for PDF output on the production server; write-back for e-mail / send actions.

## 6. What was NOT verified
Buttons were not run in Access (expected behaviour from the exported VBA and queries); pixel-level appearance (fonts, colours) was not compared; the VBA code itself was not executed in Access (macros are disabled in the private copy).
