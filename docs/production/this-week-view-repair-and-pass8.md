# This Week - saved-view repair and pass 8 (2026-12-08)

LOCAL ONLY. Nothing pushed, nothing deployed, production write-back OFF, no production database / Access file / SQL Server
touched, no file deleted.

## 1. Repair of the local demo store `backend/web_auth.db` (approved by Ray)

| Step | Result |
|---|---|
| Backup before any change | `backend/web_auth.db.backup-2026-12-08-before-view-repair.db` (SQLite backup API, reads the WAL). Integrity OK; all 17 tables identical row-for-row and content-for-content. |
| Missing view | `frmTrackingEditHolding` / "01 Tracking" (removed by the audit's Delete View click). Restored from the Access definitions (`app/_data/datasheet_views.json`): 131 rows. |
| Duplicates | 21 This Week views had every row exactly twice (two seedings, separate id blocks). 1,842 later copies removed; the first copy of each row kept. |
| Test-modified view | Job App Problems window "View 05": 133 rows instead of 109 (the pass-5 test's Export View re-saved it, as Access's cmdExportView does). Reset to the Access definition. |
| Verification | 63/63 office views identical to Access; lists in the Access order; column order identical; integrity OK. Auth records, audit log, week locks, documents, devices, unlock log, presence, write queue: unchanged against the backup (checked inside the repair transaction). Every change ran in one transaction that rolls back on any mismatch. |
| Save / Delete / switching | Tested on a verified copy of the repaired store (so the tests could not change the real one): pass 4 20/20 (Save View, Delete View, exact resize), view switching 23/23 (all 22 views + list order), pass 5 22/22 (View 05). |

### Problems found while testing the views, fixed

- **View names containing "/"** ("Bennafits / H", "Bennafits / W") returned 404: the server decodes `%2F` before routing. The three view routes now take the full name (`{view:path}`); the views open, save and delete.
- **Doubled views** could recur when two processes seed at the same moment. Seeding now removes later copies of any (form, view, column), so collisions heal themselves (`webstore._dedupe_views`).

### Prevention (item 9)

- `/api/health` reports `"web_store": "shared"` or `"isolated"` (a label, no path).
- `tools/this-week-tests/tw_guard.py`: every browser suite and audit script calls `require_isolated()` first and stops unless the backend reports an isolated store on demo data. Verified: a suite refuses to start without one.
- `tools/this-week-tests/start_isolated_backend.py`: starts the backend on a fresh `mclabor_testrun_N.db` + `web_auth_testrun_N.db` (never reused, overwritten or deleted; refuses if :8000 is busy).
- The backend pytest suite was already isolated (`test_web_auth.db`); `tests/test_api.py` now asserts it, `tests/test_datasheet_views.py` covers seeding, collisions, Save/Delete and slash names.

## 2. Pass 8 - remaining This Week functionality

| Control | Access behaviour now mirrored | Verified by |
|---|---|---|
| New Assignment | First assignment of a customer never in tracking: `CustPaymentStatusID = 3` (New) + one `tblCustomerCustPaymentStatusNotes` row (initials, timestamp). | backend test |
| New Assignment / CreateCustomerWeek | Invoice numbers `01`, `02` ... per year, or `SegmentNumber x 53 + 1` for a segmented customer, from the **text** `Max(InvoiceNum)` of `qryCustomerWeeks_LastInvoiceByYear`. | backend tests |
| Payment Status (header) | `txtCustPaymentStatus` shows the office label (10 statuses read from the front end's LOCAL `tblPullDownCustPaymentStatusLocal`). Was "blocked". | backend + pass 8 |
| Flagship customer | Header boxes (salesman, payment status, contract date, WC/GL dates, invoice options) and all four contact lists come from the flagship customer, as `cboCustomerSelectDropDown_AfterUpdate` does. Was using the customer itself. | backend + pass 8 |
| Job combo / customer / week change | `UpdateSemus Null`: Seamus "Y" cleared, "X" kept (SaveData carries it into tblTracking). | backend + pass 8 |
| Seamus All "Y" / Clear "Y" | Rows marked "X" are never overwritten. | silent-button audit |
| cboTimeText / cmdTimeText | The office texts in Sort order; Cannot Text / Missing Information / "Hours/Timesheet Text N Failed" / Text Issues - Continue?; send from the default mailbox; history appended; combo cleared. | backend + pass 8 |
| Send Auto Text / Hrs AutoText | Per-row "X" toggle (holding-only, never saved); text 4 to the marked rows; skipped rows unmarked; sent rows stamped AutoTextTimestamp1 / UserName1; failed sends keep the mark. | backend + pass 8 |
| Send as Text | "Send as Text Failed" messages; text to selected employees with a text address; "Texts were sent."; box cleared. The Employees / Salesmen / Referral Agencies boxes are now separate controls (they shared one value). | backend + pass 8 |
| Message titles | MsgBox titles shown as in Access ("Cannot Text", "Hours/Timesheet Text 4", ...). | pass 8 |

Schema (local mirror): **63 tables / 687 columns** (+ `tblPullDownCustPaymentStatus`, `tblCustomerCustPaymentStatusNotes`,
`tblCustomer.CustPaymentStatusID`, `tblCustomer.SegmentNumber`). Production access is **not** expanded; the approval report
(`this-week-schema-approval.md`) now asks for 22 new tables / 271 new columns and flags for explicit approval:
`tblCustomer.CustPaymentStatusID`, `tblCustomerCustPaymentStatusNotes.CustomerCustPaymentStatusID` / `.CustomerCustPaymentStatusNote`
(customer credit standing) and `EmployeePayrollCoOnSiteHealthInsuranceNotes` (health).

### Access defect kept as-is (decision for Ray)

`InvoiceNum` is text, so Access's "last invoice number" is a text maximum. A **segment-1** customer (numbers from 54) that passes
99 in one year gets "100" again every following week (text "99" > "100"). The website reproduces this exactly. Fixing it would
change invoice numbering compared with the office; it needs your decision.

## 3. Results

| Suite | Result |
|---|---|
| Backend (pytest) | 353 / 353 |
| Parity / pass 3 / pass 4 / pass 5 / pass 6 / pass 7 / pass 8 | 47/47, 25/25, 20/20, 22/22, 27/27, 30/30, 13/13 |
| View switching (22 views) | 23 / 23 |
| 81 columns x 4 views | 0 mismatches |
| Database audit / silent-button audit | 38/38, 7/7 |
| Last Week / Next Week / Employee Search | 23/23, 22/22, 31/31 (Next Week and Employee Search fail only when run in parallel with the other suites; run alone they pass) |

Parity matrix (336 controls): **IV 144** (was 127), **IN 44** (54), **PA 12** (18), MI 0, **BX 45** (46), HO 91.

## 4. Still open (This Week is not marked complete)

- **PA 12:** the four document links (office files), Customer Menu / Employee quick search / employee data entry (other Access
  forms), cboSearch / cboReports / cboReports2 items that need other screens or office report objects, per-user read-only
  customers (SeeCustomer), and the sheet's remaining per-column notes.
- **IN 44:** implemented, not individually verified.
- **BX 45:** office drives, QuickBooks, office-only reports, salesman / referral-agency text addresses (staff and third-party
  contact data not in the mirror), COVID columns.
- Approvals listed above; Chromium in the production image for PDFs.
