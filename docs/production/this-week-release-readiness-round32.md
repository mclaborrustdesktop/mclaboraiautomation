# This Week - release readiness for the next Railway release (round 32, 2026-12-13)

Live today: commit 011cd1a (backend 26287908-8be9-4e3f-8321-d471aae6766c, frontend 48300ed2-8cd5-4896-b2e9-03d8230e8498).
Everything below is LOCAL and committed only: not pushed, not deployed. Production write-back OFF; the shared password, the approved 85-table / 958-column
schema and every sensitive-data restriction are unchanged. No production setting was changed and no export was started.

## 1. Ready to deploy (verified locally)

| Fix | Where | Evidence |
|---|---|---|
| Source label shows no frozen date (the Railway variable SYNC_SOURCE_LABEL still holds "(snapshot of November 13 ...)"; the code now hides that remark) | backend config.py, syncmirror.py, main.py | unit test; verify_six_fixes.py |
| "Refreshed twice a day" removed; the banner states the real last load and says "automatic refresh is not set up - the office loads a new copy by hand" unless the load history shows a regular refresh | backend syncmirror.py (refresh_pattern), frontend SyncBanner.tsx / AppShell.tsx / types.ts | 5 unit tests of the pattern rule |
| Missing document: the exact Access wording, no developer path | backend tracking.py, menu.py | unit test |
| System status page: approved schema 85 tables / 958 columns; read-only access, write-back disabled and write approval on record shown separately | backend production.py, system.py; frontend system/page.tsx | unit test |
| Employees header: "demo database" only on the demo | frontend employees/page.tsx, auth.tsx | verify_six_fixes.py |
| Address / notes box: `&nbsp;` shown as a space | frontend richtext.ts, tracking/week/page.tsx | 4 vitest tests |
| No write request on customer pick on a search-only site | frontend tracking/week/page.tsx | verify_six_fixes.py (code); to be confirmed on live after deployment |
| Default week unchanged: Access opens on the Friday of the current Sat-Fri week (ThisWeekDayDate(Date, 7)) | none | Access VBA read |

Test results (all local, isolated data):

| Suite | Result |
|---|---|
| Backend (pytest) | 437 passed, 0 failed |
| Frontend: type check, vitest (13), production build | all pass |
| This Week browser suites (pass 3-15, 25, 26, parity, views, last/next week, employee search, columns) | all pass; pass 9 now 31/31 |
| Database audit (audit_db.py) | 39/39 |
| Real-data compatibility on the 85-table copy (local PostgreSQL) | 245 assignments / 83 customers, 101 page routes read with 0 server errors, Face Sheet and WCC closed |
| Six-fix check (tools/this-week-tests/verify_six_fixes.py) | 10/10 |

Intermittent test results found and fixed (assertions made stricter, not weaker):
- audit_db "Transfer ... bill rate" failed when the customer held a bill rate for the employee's grade. Cause: the check compared the new row's BillRate with the customer's
  rate for the EMPLOYEE's grade; Access inserts the Transfer row without GradeChange, and the bill rate comes from the row's own GradeChange (Null -> Null). The check now
  follows that rule and also asserts GradeChange is Null.
- pass 9 ran 28-31 checks depending on data: when the busiest customer was last in the list, the Next / Previous checks were skipped silently. They now step with Previous
  and fail if fewer than two customers exist.

## 2. Unverified features

- The seven fixes have been verified locally, not on Railway; the address text, the System page and the "no semus-reset" change need a signed-in look after deployment.
- Live behaviour of "automatic refresh is not set up" depends on the load history; today's live history (two manual loads on 2026-12-10) gives exactly that.
- PDF: layouts print locally (7 of 7); the Railway image is NOT built (this PC has no Docker) - see deploy/railway/PDF-RENDERER.md.
- Health Ins alarm count: needs a fresh export upload.
- Report e-mail and Report windows of other modules: not testable (see section 4).

## 3. Needs another deployment or an external approval

| Item | What is needed |
|---|---|
| The fixes in section 1 | Ray's approval to push and deploy (backend, then frontend) |
| PDF-capable backend | Ray's approval; a production build setting change (Dockerfile path variable) after a non-production build; rollback documented |
| Fresh data and the Health Ins count | a new export upload; the twice-daily schedule needs Ray's separate authorization (not started) |
| WCC Payroll / Sales Report | approval of the five field groups, then a figure-by-figure comparison with Access |
| 13 contracts with a bank reference page and 24 W-9 forms | office redaction / Ray's decision (still withheld) |

## 4. Parity (336 controls)

229 identical and verified, 15 partial, 1 blocked, 91 hidden in Access. Changed this pass: the five launcher combo boxes (cboSearch, cboAdmin, cboReports,
cboJobApplication, cboReports2) moved from verified to partial, because most of the forms their entries open belong to other modules and answer
"not on the website yet" (Report Menu = frmReports and Margin by Week Report = frmMarginByWeekSearch are such entries; they are reachable from This Week).
Of the 90 entries: 14 open a real website page or report, 76 give that message. They are not counted as completed.

The 10 earlier partial controls (the seven import screens, cmdRefreshHL, cmdHLinkTimesheetBrowse and cmdEmailTemplates; see this-week-completion-prep-2026-12-12.md) are unchanged:
they differ from Access only where Access writes to the office SQL Server or reads the office share. The blocked control is the WCC report.

## 5. Exact commits and files ready for release

See the commit list in the report to Ray (the commits after 011cd1a on this branch).
