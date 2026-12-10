# This Week - the import buttons (status 2026-12-10)

Verification: backend 413 passed, 0 failed; browser pass 16 49/49; all 19 earlier browser suites, the column check and the database audit (38/38) passed in one run. Local preview only; nothing pushed or deployed; production write-back OFF.

| Import (S Admin button) | Access form | Status | What is needed to finish |
|---|---|---|---|
| Import to Update Hunter | frmCustomerImportUpdateProcess | Built and verified | The office rows of tblCustomerImportUpdateFields (approved; arrive with the sync) |
| Import Employee Carriers | frmEmployeeImportCarriersProcess | Built, partial | The office rows of tblEmployeeImportCarriersFields (approved; arrive with the sync); the office template file |
| Import Employees | frmEmployeeImportProcess | Built, partial | Approval of H1, H7, I1, I2, I3; then the catalogue's office rows (sync); the office template file; production write-back before it can run on the live site |
| Import Employee New Addresses | frmEmployeeImportNewAddressesProcess | Built, partial | Approval of H2, I1; then the catalogue's office rows (sync); the office template file; production write-back before it can run on the live site |
| Import Customers | frmCustomerImportProcess | Built, partial | Approval of H3, H8, I4, I5, I6, I9, I11; then the catalogue's office rows (sync); the office template file; production write-back before it can run on the live site |
| Import Customers - 2 Contacts | frmCustomerImport2CProcess | Built, partial | Approval of H4, H8, I4, I5, I6, I9, I11; then the catalogue's office rows (sync); the office template file; production write-back before it can run on the live site |
| Import Customers - 3 Contacts | frmCustomerImport3CProcess | Built, partial | Approval of H5, H8, I4, I5, I6, I7, I9, I11; then the catalogue's office rows (sync); the office template file; production write-back before it can run on the live site |
| Import Customers - 3 Contacts [NR] | frmCustomerImport3CNewProcess | Built, partial | Approval of H6, H8, H9, I4, I5, I6, I7, I8, I9, I10, I11; then the catalogue's office rows (sync); the office template file; production write-back before it can run on the live site |

None of the import buttons is blocked any more. Each of the six is 'partial' rather than 'complete' only because of what the table lists;
the wizard, its checks and its database statements are built from the VBA and the saved queries and tested with test-only catalogue rows.

## Safety

- Every import route is a POST under /api/tracking: the read-only middleware answers 423 before any import code runs wherever business writes are not
  enabled (test_imports_are_refused_where_writes_are_not_enabled covers every step of every import).
- Each Import runs in one transaction and is audited; a failure leaves nothing behind (Access has no transaction).
- An upload can only fill the original holding-table columns; other workbook columns are ignored.
- All testing used isolated test databases and generated test workbooks.

## Access behavior kept as found (decide if any should be corrected)

- The mailing address of an employee / the street Address of a customer takes the city and state of the previous row when its own row has none (the VBA
  never clears strCity / strState). In 3 Contacts [NR] the customer Address takes the permit city when the row has one.
- State (Database) in the employee datasheets: picking a state whose city already exists leaves StateCityID empty (the VBA only fills it when it adds the city).
- 3 Contacts: PPE Loan Amount is never updated on existing customers (the saved query sets the import table's own column).
- 3 Contacts [NR]: the permit city is never added to the city list (the saved query joins on the wrong column), so an unknown permit city stays unmatched.
- Analyze appends: pressing Analyze twice doubles the rows (all forms except Employee Carriers).
- Employee Carriers: a Database Field matched twice is not caught by the check and fails with error 3063.

## Website differences

- Create downloads a generated workbook with the headers of the office's own last import file, because the template files are on the office share.
- The holding rows live in the browser window, as the local Access tables live in each front end.
- New customers get no CustomerProfileTypeID on the demo database (in SQL Server the column default applies), so the duplicate-name check only sees
  customers whose profile type is 1 or 5, as in Access.

## Office workbook templates (round 17)

- In Access, Create copies <RootFolder>\00 Templates\<name>.xlsx from the office share. Those eight files are not on this computer (Desktop, Documents and
  Downloads were searched) and the website cannot read the office share.
- The website now serves the ORIGINAL file whenever it is present in its template folder (backend/import_templates, or IMPORT_TEMPLATE_DIR): copy the eight
  workbooks there and Create downloads them byte for byte. The folder is not in git. Response header X-Template-Source says 'office' or 'generated'.
- Until then a generated workbook is downloaded. Its header row is the field list of the office's own last import file (the local tbl<X>Data tables), so
  the column names are the real ones. Differences from the originals: no formatting, column widths, sample rows, notes or extra sheets; the unnamed
  columns of the Employee template (F15-F38, 'Date') and of the 3C [NR] template (F42-F48) are left out because nothing imports them.
- File names: Employee Import Template, Employee Import Carriers Template, Employee Import New Addresses Template, Customer Import Template, Customer Import 2C
  Template, Customer Import 3C Template, Customer Import 3C New Template, Customer Import Update Template (.xlsx).
- Remaining difference either way: Access saves the copy where the user chooses and opens it in Excel; the browser downloads it.

## Remaining gaps after round 17

- Approval of the round-16 list (H, I, J); then the office rows of the catalogue tables arrive with the sync. Until both, an import cannot be marked complete:
  the actual office field mappings and required-field flags have not been seen (linked tables are never read), so they are verified only with test rows.
- The office template files (above).
- Production write-back (OFF): no import can write on the live site.
- City and State: the drop-downs show the City / State column only, not the Valid and Active columns beside it.
- The status-bar progress text during Check / Analyze is not shown.
- Quirks kept as in Access: docs/production/this-week-import-quirks.md (two are rated HIGH risk for production data).

## Round 18 (2026-12-10)

Verification: backend 415 passed, 0 failed; browser pass 18 9/9 and all 21 earlier suites, the column check and the database audit (38/38) passed in one run.

- Nothing in the round-16 list is approved. Tier 1 (low sensitivity) is prepared: docs/production/this-week-approval-list-round16.md and
  tools/prod-check/proposed-grants-round16-low-sensitivity.sql (commented-out, column-level, not run).
- Tier 2 (employee addresses, PPE loan / jobs saved, contact carrier / text address / LinkedIn, permits) is not mapped on real data and is skipped by the imports there.
  Effect per import on real data, once writes are ever enabled: Employees - no EmAddress / mailing city columns; New Addresses - refuses to run; 3 Contacts - no PPE Loan
  Amount / Jobs Saved; 3 Contacts [NR] - also no permit row and no contact carrier / text address / LinkedIn.
- Generated workbooks are named '<template name> (website substitute).xlsx' and Create says so in a message. The office file is served unchanged, under its own name,
  once it is placed in backend/import_templates.
- City and State: both drop-downs show their three columns. The status bar (frmStatusBar, exported) shows where the VBA opens one: Employees Check, New Addresses Analyze
  and Check, Employee Carriers Check. It shows the start and the final count, because the server does the work in one request (Access counts row by row).
- Import Safety Check: docs/production/this-week-import-quirks.md.

Still not complete, for every import: the office's real catalogue rows have not been seen, so field mappings and required-field flags are verified with test rows only.

## Round 19 (2026-12-10)

Verification: backend 418 passed, 0 failed; browser pass 19 11/11, pass 18 10/10 and all 21 earlier suites, the column check and the database audit (38/38) passed in one run.

- The Import Safety Check is a hard stop on all seven import wizards, Employee Carriers included (docs/production/this-week-import-quirks.md).
- Nothing in the round-16 list is approved. Every pending item is a comment in every grant script.
- No import is complete: the office's real catalogue rows have not been seen, the template workbooks are not here, production write-back is OFF.
