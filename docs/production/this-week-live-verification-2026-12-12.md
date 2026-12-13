# This Week - signed-in verification on Railway (2026-12-12)

Live site, commit 011cd1a (build this-week-controls-2026-12-11), tested in a browser signed in with the shared password (entered by Ray's side).
Nothing was changed, uploaded, deleted or deployed during the test. Production write-back OFF.

## Results

| # | Check | Result |
|---|---|---|
| 1 | This Week layout | PASS. The Access frame loads (menu, ribbon, Date / Week 50, Assigned Cust / Assigned Job, Job Info tab, buttons, datasheet). Week ending 2026-12-11 with The Ryan Company: jobs, assignments and employees shown; Contract With, salesman, contract / WC / GL dates filled. |
| 1b | Customer list | PASS. About 1,700 customers listed with payroll company and status. |
| 1c | Default week | NOTE. The screen opens on 12/18/2026 (current Friday), which has no assignments; the newest week with assignments (12/11) must be chosen. With no customer picked, week 12/11 shows "0 assignments" until a customer is selected. |
| 2 | Open Contract / Open WC / Open GL (The Ryan Company) | PASS. Each opened the stored PDF in a new tab. Network: the document routes answered 200. |
| 2b | Open W-9 | PASS (as intended). Access message "Open W-9 Failed: The file is missing or the Hyperlinks button needs to be clicked." |
| 3 | JT&S Energy (removed contract) | PASS. Open Contract answers "Open Contract Failed ... The office file for this link has not been uploaded to the website"; no file is returned. |
| 4a | Employee Face Sheet | PASS (restricted). Double-click on an employee's last name: "Employee Face Sheets are not available on this website ... personal documents". |
| 4b | WCC Payroll / Sales Report | PASS (restricted). The button answers that the report is not available and names the unapproved fields. |
| 5 | Health Ins label | PASS (count-only behaviour, no count yet). Label is black / normal; its tooltip reads "the office has not sent its alarm count yet". A fresh export upload carrying the count is required before it can turn red. |
| 6 | Modules | PASS. Home, Dashboard (179,208 employees, 107,881 customers, 15,806 jobs), Employees (176,428 listed), Customers, Jobs, Accounts Receivable ($1,741,737 owed, 115 customers, 322 invoices), System status all load; the <Search> menu entry "Customer Search" opens Customers. |
| 7 | PDF | NOT AVAILABLE on live (backend image has no renderer; report e-mail actions are refused anyway). Only the stored documents (PDF files) open. Report PDF printing was not triggered. |
| 8 | Write refusal | PASS. Health shows writes:false. Anonymous no-op POSTs to four write routes all answered 423 "This website is search-only". In the signed-in session every automatic write the screen attempts (POST /api/tracking/semus-reset on each customer pick) answered 423; the website-only presence call answers 200 / 409. |

## Failures and corrections needed (none is a security failure)

1. Stale data: the Home banner says the last office update was 2026-12-10 2:57 PM (56 hours old; "updates are expected every 14 hours"). The Customers alerts say the copy is outdated. Needs a fresh export upload and the schedule.
2. Stale label "snapshot of November 13, 2026; not yet refreshed from the live server" (Home banner, 423 message, System page): the SYNC_SOURCE_LABEL setting.
3. The open-document message for a missing file contains developer text ("tools/office-docs"); Access's message is only "The file is missing or the Hyperlinks button needs to be clicked." Remove the second sentence.
4. System status page: "Database structure check ... 83 tables, 940 columns" is out of date (the approved schema is 85 tables / 958 columns); "Mode production: PostgreSQL, read-write" and "Write approval recorded: Yes" are confusing next to "Changes to real data: Disabled" - wording only (writes are off).
5. Employees page header says "skilled-trades workers in the demo database" on real data.
6. The customer address box shows a literal "&nbsp;" (known defect).
7. Every customer pick sends a POST /api/tracking/semus-reset that is refused (423) - harmless but noisy; the screen should not call it while writes are off.
8. The screen opens on an empty current week; Access opens on the newest week with data.

Not tested in this session: report menu and individual report windows, the saved-search list, Weekly Tracking and the secondary windows, PDF report printing,
Health Ins with a count, Open W-9 for a customer with a W-9 on file (none is stored by design).

## Second pass: more read-only workflows (2026-12-12, same signed-in session)

| Check | Result |
|---|---|
| <Reports> > "Report Menu" | By design: a message that it "opens the Access form frmReports, which belongs to another module that is not on the website yet". |
| <Reports> > "Margin by Week Report" | The same by-design message (form frmMarginByWeekSearch belongs to another module). |
| Employee Quick Search window (This Week) | PASS. Opens with its eight views and the saved View 01; a search by last name returned matching employees (name, status, grade, pay, latest week); no address or other restricted column is shown. |
| Customer Menu window | PASS (opens). Its "Refresh from Tracking" button is a write and was not used. |
| Weekly Tracking | PASS. Week ending 12/11: 245 assignments, 229 workers, 83 customers, hours 40, invoice $1,600 (hours are low because the data is as of the 2026-12-10 export). Opens on 12/18, the current Friday, which is empty. |
| <Search> > "Customer Search" | PASS (opens Customers; 107,881 accounts). |
| Home / Dashboard / Employees / Customers / Jobs / Accounts Receivable / System | PASS (previous section). |

Other findings: the footer of Weekly Tracking says the copy is "refreshed twice a day", which is not true until the schedule is activated.
Not tested: the individual Access report windows (they belong to other modules), saved searches beyond the Employee Quick Search views, any e-mail or PDF action (refused on live).

## Default week (item 7 of the local-fix list) - matches Access, no change

Access frmTrackingEdit.Form_Load: `If Left(OpenArgs, 7) <> "frmMenu" Then Me.txtAssignDate = ThisWeekDayDate(Date, 7)` = the Friday of the current work
week, Saturday being the first day (basMcLabor.ThisWeekDayDate). Today (Saturday 2026-12-12) that is Friday 2026-12-18, exactly what the website opens on.
Opened from the Access menu form (OpenArgs "frmMenu...") the date is not set. The website therefore already follows Access; it was not changed to show records.
