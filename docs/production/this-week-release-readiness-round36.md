# This Week - release preparation for Rounds 33-36 (2026-12-13)

NOT PUSHED, NOT DEPLOYED. Live Railway = commit 14aeec9. Production write-back OFF, shared password unchanged, approved schema unchanged (85 tables / 958 columns:
tools/prod-check/required_schema.json and backend/app/_schema_data.py are byte-identical to 14aeec9).

## 1. What would be released (local commits after 14aeec9)
| Commit | Content |
|---|---|
| 730fca1 | docs |
| e8e79e6 | Round 34: seven Assigned Employee Search modes (Employee Licenses, Email Addresses, Smart Phone, Face Meeting, OSHA, Attendance, Deleted Employees) |
| dd8c268 | Round 35: Sick Hours Report - All, Tracking Search (By Week) |
| next commit | Round 36: Vacation Hours (closed on real data), Sick Hours usage columns (isolated data only), Invoice Search = frmIAndTSearch, demo-only models, approval request, docs, tests |

## 2. Checks made
- **Secrets**: pattern scan (passwords / keys / tokens / connection strings / SSN-like numbers) over every changed file - nothing found. Scratch patch scripts (`_patch_*`), `docs_local_real.py` and `test_zz_diag.py` stay untracked and are excluded.
- **Sensitive records**: no row data is committed. The only data files changed are `datasheet_views.json` (column order / width of saved views: no employee or customer data) and `access-forms.ts` (form geometry).
  EmAddress / EmDOB are never read; FaceMeetingNotes / EmOSHANotes stay unmapped; health, ID, interview and resume data stay excluded.
- **Unauthorized schema changes**: none for real data. The new demo-only models (`tblEmployeeSickHours`, `tblEmployeeVacationHours`, `tblEmployee.VacationHoursStartDate/VacationHours/VacationHoursBlock`)
  are registered in `config.UNAUTHORIZED_TABLES / UNAUTHORIZED_FIELDS`; `test_this_week_round16` (real-data mode) proves they are not mapped and never appear in SQL, and the real-data rehearsal shows
  `sick_unavailable_cols = 8`, `sick_usage_all_none = true`, `vacation_blocked = true`, `vacation_rows = 0`.
- **Regressions against the live version**: all earlier browser suites, backend suites and the database audit pass on the new code (section 4). Behavior differences from live, all intended:
  1. Search > Invoice Search now opens the Invoice Search window (frmIAndTSearch) instead of redirecting to the Accounts Receivable page (Access runs frmIAndTSearch; the redirect was a mismatch). The Accounts Receivable page itself is unchanged and is reachable from the window's "Invoice Payments Search" button.
  2. Eight launcher entries that said "belongs to another module" now open real windows or name the missing data (Admin: seven modes, Sick Hours, Tracking Search, Vacation Hours; Reports: Attendance, Sick Hours).
  3. Four former "another module" messages now name the excluded data (Health Ins, ID Drivers License, Interview Questions, Resume or Work History).
- **Writes**: no new write route. Invoice buttons (View / Print / E-mail / PDF) are refused with a message; the existing 423 behavior of the write routes is unchanged (rehearsal: 124 x 423).

## 3. Ready for Railway when Ray approves the release (no new approval of data needed)
- Seven Assigned Employee Search modes (Face Meeting and OSHA show their note column empty and say so).
- Sick Hours Report - All (hours to date, earned hours, days worked, first date on the job, filters, 43 saved views, Export View); used / balance / dollar columns empty on real data.
- Tracking Search (By Week) and Invoice Search (By Week, By Customer, contacts, notes, saved views, Export View).
- Vacation Hours Report as a CLOSED window that names the missing columns (no data shown).
- Class A / B inventory documents, parity report, approval request document.

## 4. Test results (local, isolated data)
See the final report of this round; commands: backend `pytest`, `vitest run`, `next build`, the browser chain `run_r35_suites.sh`, `tw_pass34_browser.py`, `tw_pass35_browser.py`, `audit_db.py`, real-data rehearsal `release_real_r27.py`.

## 5. Needs Ray's specific approval (nothing below was done)
1. Push to GitHub and deploy to Railway (separate approval).
2. Column approvals (this-week-sick-vacation-column-approval-request.md): tblEmployeeSickHours (5 columns), tblEmployeeVacationHours (4), tblEmployee.VacationHoursStartDate / VacationHours / VacationHoursBlock (3). Until approved, Sick Hours is partial and Vacation Hours is closed on real data.
3. Tables for the remaining class A forms (Newsletter, NOC, NOI, Payroll Exclusions, Accident Reports, Report Menu payroll reports, UI Report, Weekly Customer Margin): see this-week-menu-class-b-and-a-status.md.
4. Enabling invoice View / Print / E-mail / Save-to-PDF: needs write-back (invoice sent marks) and the PDF-capable image.
5. Employee e-mail address visibility (Email Addresses list) - confirm it should stay visible under the shared password.
6. Scope of the 36 class B entries, the five WCC field groups, the export schedule and a fresh export (stale since 2026-12-10).
