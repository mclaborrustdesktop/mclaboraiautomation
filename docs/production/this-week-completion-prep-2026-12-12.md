# This Week - what is prepared and exactly what is still needed (2026-12-12)

Nothing in this document has been activated, deployed or pushed. Production write-back is OFF; the shared password and the SQL
permissions are unchanged; no backup and no recovery service was deleted.

## 1. Twice-daily office export and sync (prepared, NOT active)

Existing, tested pieces (no new code needed):

| Piece | File | What it does |
|---|---|---|
| Export of the 85 approved tables (958 columns) through the Access links, plus the Health Ins alarm count | tools/access-export/Export-ApprovedTables.ps1 | Reads only the approved columns; writes one gzip file per table and a manifest into an export folder; the newest folder is named in latest.txt. |
| Upload of that folder to the website | tools/access-export/Upload-Export.ps1 | Sends the files with the upload key saved by 0-Save-upload-key.cmd (Windows DPAPI, this PC and account only); the website loads them (about 40 s to export, about 15-30 min to load). |
| Scheduled export | tools/access-export/Register-ExportTask.ps1 | Registers a Windows task "MC Labor export for the website" at 05:30 and 12:00 daily, limited rights, 90-minute limit, one instance, one retry. Not registered: Get-ScheduledTask shows no MC Labor task on this PC. |

Gaps found (do these before activating):

1. The scheduled task only EXPORTS. Something must also UPLOAD the newest export. Either a second action in the same task that runs
   Upload-Export.ps1 (needs a small addition to Register-ExportTask.ps1: a second -Execute step or a wrapper .cmd) or the office agent in tools/sync
   (06:00 / 12:30) that picks the export up from the shared folder. The first is simpler and needs no office server.
2. The PC must be on and the Access file's links must reach the database at the scheduled times. The export refuses data older than 7 days (a copy, not the live database).
3. The Desktop package "MC Labor - export package (85 tables, 2026-12-10)" still holds the OLD exporter (before the empty-table and Health Ins fixes);
   rebuilding it replaces the folder, so it needs Ray's OK. Until then run the exporter from the repository.
4. First run must be watched: a full upload changes about 2.5 million rows; a second upload within a day is incremental.

To activate (needs Ray's explicit authorization of the recurring transfer):
`powershell -ExecutionPolicy Bypass -File tools\access-export\Register-ExportTask.ps1 -AccessFile "<Access file>" -OutDir "<export folder on this PC>" -ExpectServer <host>`
then `Start-ScheduledTask` once and check latest.txt, the export log and the website's last-updated status. Undo: `Register-ExportTask.ps1 -Remove`.

Current live data: last load 2026-12-10 19:57 UTC (85 tables, 2,503,586 rows, newest assignment 2026-12-04). The Health Ins label shows its
no-alarm state until an export that carries the alarm count is uploaded.

## 2. PDF-capable backend image (prepared and tested locally, NOT deployed)

- Files: deploy/railway/backend-pdf.Dockerfile, backend/requirements-pdf.txt, tools/pdf-check/verify_pdf_renderer.py, deploy/railway/PDF-RENDERER.md.
- Local test today (Playwright 1.65.2 + Chromium, the same code the image runs): all 7 This Week report layouts print to PDF with matching page counts
  (rptInvoice 1, rptManpowerSchedule 2, rptManpowerScheduleBlast 2, rptTimesheet 1, rptVerifyWorkHours 1, rptVerifyWorkHours_VerifySent 1,
  rptJobAppProblemsMLS 3), 0.7-1.9 s each.
- Not done: building the image. This PC has no Docker. The build-time check in the Dockerfile (a page printed as the non-root app user) runs when Railway builds it.
- Steps after approval: point backend.railway.json "dockerfilePath" at backend-pdf.Dockerfile; build first on a non-production service; plan about 500 MB of extra memory
  and a 300-400 MB larger image; deploy; then test a report e-mail. PDF and e-mail actions stay refused (423) on the live site while write-back is OFF, so the image matters only once e-mailing is approved.

## 3. WCC Payroll / Sales Report - the five data requirements (for approval)

The report is built and tested on isolated data and stays CLOSED on real data. To open it Ray must approve, for the website's read-only mirror:

| # | Table . column | Used for | Sensitivity |
|---|---|---|---|
| 1 | tblEmployeeAdjustments (EmployeeAdjustmentID, EmployeeID, EmployeeAdjustmentTypeID) - new table | which payroll adjustments are sick / vacation | pay-adjustment type per employee |
| 2 | tblPayrollAdjustments.EmployeeAdjustmentID | links a payroll adjustment to its type | low |
| 3 | tblEmployee.EmMailStateCityID | the state the report groups employees by when "Address state type" is 2 (mailing state) | employee ADDRESS field - needs specific approval |
| 4 | tblEmployeeB.EmployeeExcludeFromReports | Access's employee exclusion | low |
| 5 | SettingsBE.MAOthersWCReportStates / MAOthersWCReportStateIDs | the MA / Others state list | office setting |

After approval: add one table and seven columns to the approved column list, rebuild the schema files, export, then compare one state, one payroll company
and one week against the Access report figure by figure before the button is enabled. No unapproved field was read by the assistant.

## 4. The 10 partial controls (latest matrix: 234 verified, 10 partial, 1 blocked, 91 hidden in Access)

| Control | What differs from Access | What is needed to finish |
|---|---|---|
| cmdImportEmployees, cmdImportEmployeeNewAddresses | the final Import step writes tblEmployee (the first also reads address fields, not approved) | write-back approval; approval of the employee address fields for the address import |
| cmdImportEmployeeCarriers | the Update step writes tblEmployee carrier fields | write-back approval |
| cmdImportCustomers, cmdImportCustomers2C, cmdImportCustomers3C, cmdImportCustomers3CNew | the Import step inserts / updates customers, contacts and permits (permit fee fields not approved) | write-back approval; approval of the permit fields |
| cmdRefreshHL | Access reads the customer folders on the office share and writes the HLink columns of tblCustomer; the website reads its document store (286 documents for 74 customers now) | write-back approval for the link columns; the 13 withheld contracts and 24 W-9 for completeness |
| cmdHLinkTimesheetBrowse | Access stores a path under 00 Time Sheets; the website stores the chosen file in its document store (intentional difference) | none for the website behaviour; real timesheet files for live use |
| cmdEmailTemplates | sending / previewing mail needs a PDF renderer and outbound mail; saving templates writes the office tables | write-back approval; PDF image (section 2); mail approval |

The one blocked control is the WCC report (section 3). No placeholder was created for any of them.

## 5. Signed-in live verification (not done yet)

Needs the shared password entered in a browser by Ray's side. Planned run, in order: This Week layout and Assigned Cust list; customer selection;
Open Contract / WC / GL for the customers of the newest week (expect the file or the Access "file is missing" message, never an error); the 13 withheld
customers' Open Contract; Open W-9 (all "missing"); Employee Face Sheet (the "not available" message); Health Ins label (no-alarm state); the reports, searches,
forms and dialogs; Employees, Customers, Dashboard, Accounts Receivable; a save attempt (423). Results are then written to the release document.
