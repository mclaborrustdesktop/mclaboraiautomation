# This Week - release readiness for rounds 25 and 26 (round 27, 2026-12-11)

Status: committed and pushed to GitHub. NOT deployed. No document uploaded. The live site is unchanged (commit 11d9555).
Production write-back is OFF, the website password is unchanged, no SQL permission was changed, the approved schema is
unchanged (85 tables / 958 columns).

## 1. What this release changes on the live site

| Control | After deployment | Needs besides the deployment |
|---|---|---|
| Open Contract, Open W-9, Open WC, Open GL | Open the office file, or give the Access message when there is no link / no file | The document upload (section 3) |
| Health Ins label | Red / bold when the office's alarm count is above zero, otherwise black | The next office export upload (it carries the one count) |
| Employee Face Sheet (double-click on the last name) | CLOSED: the Access message when the employee has no folder, otherwise "not available on this website" | Individual staff sign-in (not proposed) |
| WCC Payroll / Sales Report by Customer | CLOSED: "the report is not available" | Approval of its five field groups, then a comparison with Access |

## 2. Sensitive functions on a site with one shared password

Checked with the release build on the isolated real-data rehearsal mirror (local PostgreSQL, the 85-table export):

- Employee Face Sheet: 229 employees of the week 2026-12-11 asked - 190 answered "not available on this website",
  39 the Access "no folder" message, 0 files served. An upload of a face sheet is refused (403) and nothing is stored
  (0 employee documents). The general document route answers 404 for employee documents.
  The switch needs FACE_SHEET_ENABLED AND an access mode other than the shared password; the switch alone does not open it.
- Health Ins: the health table and the alarm switch column are not mapped on real data. The website receives one whole
  number from the office export and shows a colour. No employee is named.
- WCC report: its unapproved tables / columns are not mapped; both routes are refused; no figure is produced.
- Employee addresses and mailing fields: not mapped.
- Writes: 124 write routes refused (423). The four POST routes that answer are reads or website-only presence
  (check-duplicates for employees and customers, presence, presence/leave).
- Page routes: 101 GET routes read with real ids, 0 server errors.

## 3. The 324 customer documents

Inventory (existence, size, file signature, SHA-256; no content was read or shown):

| Check | Result |
|---|---|
| Files in the list / present on the office share | 324 / 324 |
| Customers | 77 (of the 83 with assignments in the week 2026-12-11, plus their flagship customers) |
| Kinds | contract 109, WC 94, GL 97, W-9 24 |
| Types | PDF 323, JPEG 1; every file signature matches its extension; no HTML or script content |
| Size | 152 MB in total, none over the 10 MB limit |
| Duplicates | no key twice; no file shared between two customers |
| Mapping | every row is the link the export holds for that customer and kind (tblCustomer.HLink...) |
| Local end-to-end test | 324 uploaded to the local mirror; 201 Open buttons return the office file byte for byte, 131 give the Access message, 0 mismatches |

Access restrictions: reading needs the website sign-in (anonymous 401); uploading needs the office upload key (wrong key 401);
kinds are tied to their owner (a face sheet cannot be stored as a customer document). New in this round: stored files leave the
website as passive files only (PDF, images, Office files, text; anything else is a plain download), with no type sniffing,
a sandbox policy, no caching and a cleaned file name.

Backup and recovery:

- The originals stay on the office share; the upload only reads them.
- Before the upload: a manual Railway backup of the Postgres volume.
- The upload replaces a document per customer and kind, so it can be repeated at any time; a failed file is reported by name.
- After the upload: the tool's count must be 324 (or 300) ok, 0 failed; the SHA-256 manifest written by the inventory
  check allows a file-by-file comparison.
- There is no delete route. Removing documents from the website needs a database statement and separate approval.

OPEN POINT - the 24 W-9 forms. A W-9 carries a taxpayer number. For a company that is an EIN; for a sole proprietor it
can be a Social Security number. The content of the files was not read, so this cannot be ruled out. Everyone who has the
shared password could open them. Recommendation: upload the 300 other files first and hold the 24 W-9 forms until Ray
confirms that they may be shown behind the shared password. Until then Open W-9 gives the Access "file is missing" message.

## 4. Verification

| Check | Result |
|---|---|
| Backend tests | 432 passed, 0 failed |
| Browser suites (isolated test database) | pass 26 24/24, pass 25 12/12, every earlier suite passed |
| Column check | 81 columns over 4 views, 0 mismatches |
| Database audit | 38/38 |
| Frontend unit tests / production build | 9 passed / build succeeded |
| Real-data rehearsal (section 2) | passed |
| Repository scan | no credential, no personal data, no local database in the commit |

Known from before and unchanged: `docs/deploy/accounts-receivable-deployment.md` line 57 (already on GitHub) names an
office host; the scanner flags it.

## 5. Deployment steps (only after Ray's approval)

1. Manual Railway backup of the Postgres volume.
2. Deploy backend, then frontend, from this commit (`railway up --service backend --detach`, then `frontend`).
   `/api/health` must show build `this-week-controls-2026-12-11`, 85 schema tables, writes false.
3. Do NOT set FACE_SHEET_ENABLED. Do not change ACCESS_MODE or the password.
4. Live check: This Week lists customers; a save is refused (423); Employees, Customers, Dashboard and Accounts
   Receivable answer; the face sheet and the WCC report give their "not available" messages.
5. Upload the documents from this PC with the saved upload key (`tools/office-docs/upload_docs.py --saved-key --apply`).
6. The next office export upload brings the Health Ins count.
7. Rollback: redeploy 11d9555. The database needs no restore (this release adds one small website table and no
   column to the mirror). Uploaded documents stay stored; the 11d9555 build can also serve them.

## 6. Parity

Unchanged: 234 identical and verified, 10 partial, 1 blocked (the WCC report), 91 hidden in Access. Not 100%.

## 7. Release carried out (2026-12-11 / 12) - actual results

- Commit 011cd1a is live. Backend deployment 26287908-8be9-4e3f-8321-d471aae6766c, frontend deployment 48300ed2-8cd5-4896-b2e9-03d8230e8498 (both SUCCESS).
  Live health: build this-week-controls-2026-12-11, 85 schema tables, writes false, passcode mode (password unchanged).
- Backup: the Railway manual backup was refused (plan limit of 10 backups per volume). Ray chose point-in-time recovery; the restore point is
  2026-12-11 10:47 UTC plus the daily backup of 2026-12-10 22:28. Nothing was deleted.
- Documents: 286 customer documents stored (95 contracts, 94 WC, 97 GL) for 74 customers; 24 W-9 and 13 contracts with a bank reference number
  are withheld; one contract uploaded by mistake was removed - see this-week-security-incident-2026-12-12.md and
  this-week-document-reconciliation-2026-12-12.md.
- Live checks without a sign-in passed (all data and document routes 401; upload with a wrong or no key 401; face-sheet upload with the valid key 403;
  pages answer 200 in 0.15-0.25 s). Signed-in live checks of the buttons and screens are NOT done: they need the shared password.
- Office export: the last data load on the live site is 2026-12-10 19:57 UTC (85 tables, 2,503,586 rows, newest assignment 2026-12-04). No export was
  made after the release, so the Health Ins label has no alarm count on live yet (it stays in its no-alarm state until an export carrying the count is uploaded).
- Twice-daily refresh: no scheduled task for the export exists on this PC (the Windows task list holds only system tasks). It is prepared in
  docs only; creating the task needs Ray's go-ahead because it moves office data on a schedule.
- Live image has no PDF renderer (backend.Dockerfile); PDF and e-mail actions are refused (423) on live anyway. Switching to backend-pdf.Dockerfile is a deployment and is not approved.
