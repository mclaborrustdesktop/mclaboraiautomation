# This Week - deployment-readiness checklist (2026-12-10)

For a READ-ONLY deployment of commit 3c0b21f: the live site shows This Week from the office data, and every function that changes data stays refused.
Nothing here authorizes a deployment. Deploying still needs Ray's explicit instruction.

Status of the code: 228 of 336 controls verified by automated tests, 10 partial, 7 blocked, 91 hidden in Access. Backend 419 tests pass; browser suites pass;
production build succeeds. Client acceptance has not been done.

## A. Mandatory before a safe read-only deployment

Each of these can break the live site or expose something if skipped.

| # | Item | Why it is mandatory | Who | State |
|---|---|---|---|---|
| A1 | SQL grants in place for everything approved in rounds 11-15 | The office sync will ask SQL Server for those tables and columns. Without the grants the sync fails. | SQL Server administrator, with `verify-readonly-login.sql` | NOT VERIFIED - no SQL access from here |
| A2 | Rehearse the mirror upgrade on a copy of the live mirror | On start the application adds the newly approved tables and columns to the mirror. Tested locally, never run against the real mirror's contents. | Developer, with a mirror backup | NOT DONE |
| A3 | Same-day backup of the live mirror, restore-tested | The only way back if A2 goes wrong on the real thing. | Whoever runs the deployment | NOT DONE |
| A4 | Confirm the office sync agent matches the new spec | The agent on the office PC must request the 85-table / 958-column spec, not an older one, or new tables stay empty. | Office / developer | NOT VERIFIED |
| A5 | Production settings unchanged and checked: writes disabled, write-back queue off, the existing shared password | A wrong variable would turn writing on or change sign-in. | Developer, with the variables check tool | To check at deploy time |
| A6 | Smoke test on the live site straight after deploy: sign in, open This Week, pick a customer, open three secondary windows, confirm a save is refused | Proves the read paths work on real data and writes are still refused. | Developer + someone at the office | To do at deploy time |
| A7 | A rollback step agreed in advance: redeploy the previous build (7 December) | So a bad deploy is minutes, not hours. | Developer | To agree |
| A8 | Ray's explicit go-ahead naming the commit and the date | Standing rule. | Ray | NOT GIVEN |

Already satisfied in the code (no action, listed for confidence):

- No pending or unauthorized round-16 item is mapped, requested or in the sync spec (85 tables / 958 columns; tested in production mode).
- Every write route answers 423 where writes are off; the imports additionally answer "not available" on real data.
- Restricted columns (SSN, date of birth, bank, health, password) are never mapped on real data.
- Pushing to GitHub does not deploy: confirmed again after both pushes on 10 December.

## B. Needed for specific features, not for the deployment itself

The site is safe without these; the named features simply report that something is missing, the way Access does when a file is not there.

| Item | Features that wait for it |
|---|---|
| Mail account on the server | Send on Email Invoice and every other send |
| PDF renderer on the server | Invoice, schedule and report PDFs |
| Customer documents in the document store (needs Ray's approval to store them) | Open Contract / W-9 / WC / GL, Hyperlinks |
| Timesheets in the document store (needs Ray's approval) | Timesheet links, timesheet attachments on Email Invoice |
| Office template workbooks and e-mail template pictures / newsletter files | Create on the imports; Email Templates pictures and Build |
| The office's own rows for help topics, shortcuts, e-mail templates, field lists | Those windows show empty lists until the sync brings the rows |

## C. Can stay disabled until later

| Item | What stays off | What turns it on |
|---|---|---|
| Production write-back | Every function that changes data: assignments, hours, notes, flags, imports, timesheet Browse, Hyperlinks | The write-back preparation in the handoff (limited login, conflict handling, audit, rollback, rehearsal) and Ray's approval |
| Round-16 tier 1 (H1-H8, I2-I6, I8, I9, I11, J1, J2) | The six import wizards; the City and State Valid column | Ray's approval per item, then regenerate the schema |
| Round-16 tier 2 (I1, I7, I10, H9) | Employee addresses in imports, PPE loan figures, contact carrier / text / LinkedIn, permits | Ray's separate authorization |
| Employee face sheet | Last-name double-click | Ray's authorization, the settings row, the files |
| WCC Payroll / Sales Report | The button | Ray's authorization, then a design-only export of its form |
| Health insurance label | Stays in its no-alarm state | Excluded by rule |
| Individual staff sign-in | Per-person audit and per-person restrictions | A decision by Ray; no new login is proposed |
| Client acceptance | Sign-off | An office review of the screen |

## D. The seven blocked controls

Ray wants them implemented. That is not permission to read sensitive employee data, so they stay pending the specific item each one needs:

| Control | What is built | What it still needs |
|---|---|---|
| Open Contract, Open W-9, Open WC, Open GL | The buttons, their Access messages and the link check, serving from the document store | Ray's approval to store customer documents on the website; the office upload |
| Employee face sheet | Nothing beyond the Access message for a missing folder | Authorization (it is a personal record); the settings row naming the file; the files |
| WCC Payroll / Sales Report | Nothing | Authorization for a payroll report; a design-only export of frmWCCPayrollReportByCustomerSearch |
| Health insurance label | Shown in its no-alarm state | Nothing unless the exclusion rule changes |

No sensitive-data integration and no deployment will be started without Ray's separate approval.
