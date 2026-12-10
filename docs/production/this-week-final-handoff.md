# This Week - approval and implementation handoff for Ray (2026-12-10)

Scope: the original Access THIS WEEK screen (frmTrackingEdit and its employee grid) and the windows a user can open from it. Nothing outside that scope
is proposed here. The Access interface is unchanged. Nothing in this document is approved by being listed; every item waits for Ray's explicit yes.

## 0. Latest verified status

| | Controls |
|---|---|
| Identical and verified | 228 |
| Partially implemented | 10 |
| Blocked | 7 |
| Hidden in Access (not reachable) | 91 |
| Total | 336 |

- Backend tests: 419 passed, 0 failed. Browser: 24 suites pass (one older suite has a known single timing failure in the long run and passes alone). Database audit 38/38.
- Local preview only: http://localhost:3000 on an isolated test database. Nothing pushed or deployed. Production write-back OFF. No SQL permission changed.
- Partial (10): the seven imports (Employees, Employee Carriers, Employee New Addresses, Customers, Customers 2 Contacts, 3 Contacts, 3 Contacts [NR]), Email Templates,
  Browse for Timesheet File, Hyperlinks.
- Blocked (7): Open Contract, Open W-9, Open WC, Open GL, the employee face sheet (last-name double-click), WCC Payroll / Sales Report, the health insurance label.

## 1. Pending Round 16 database items

Approving an item lets the read-only SQL login SELECT those columns. Items marked "written" are only ever written if production write-back is enabled later.
Every pending item is a comment in every grant script (tools/prod-check/proposed-grants*.sql), so no script can grant it by being run.

### 1a. Low sensitivity (configuration, lookups, business data)

| # | Table | Columns | What it is |
|---|---|---|---|
| H1 | tblEmployeeImportFields | EmployeeImportFieldID + the 10 catalogue columns* | Import Employees field list |
| H2 | tblEmployeeImportNewAddressesFields | EmployeeImportNewAddressesFieldID + 10* | Import Employee New Addresses field list |
| H3 | tblCustomerImportFields | CustomerImportFieldID + 10* | Import Customers field list |
| H4 | tblCustomerImport2CFields | CustomerImport2CFieldID + 10* | Import Customers - 2 Contacts field list |
| H5 | tblCustomerImport3CFields | CustomerImport3CFieldID + 10* | Import Customers - 3 Contacts field list |
| H6 | tblCustomerImport3CNewFields | CustomerImport3CNewFieldID + 10* | Import Customers - 3 Contacts [NR] field list |
| H7 | tblPullDownHowReferred | PullDownHowReferredID, PullDownHowReferred, PullDownHowReferredSort, PullDownHowReferredActive | How Referred list |
| H8 | tblPullDownWhereCustomerFound | PullDownWhereCustomerFoundID, PullDownWhereCustomerFound, PullDownWhereCustomerFoundSort, PullDownWhereCustomerFoundActive | Where Found list |
| I2 | tblEmployee | EmMobilePhoneUserName, EmMobilePhoneTimestamp | Who entered a cell number, and when (written) |
| I3 | tblEmployeeB | EmployeeBCreate | Flag on a new employee's extension row (written) |
| I4 | tblCustomer | MailStreet, MailStateCityID, MailCity, MailState, MailZip, Address | Company mailing / street address (written) |
| I5 | tblCustomer | AllowContractWith_PayrollCoID, CustomerUserFlag1, WhereCustomerFoundID, ImportNote, LegalStatusID | Import selections and note (written) |
| I6 | tblCustomer | InternetSalesReadyID, InternetSalesReadyUserName, InternetSalesReadyTimestamp, CustomerNoCommunication | Internal sales status (written, last one read) |
| I8 | tblCustomer | CustomerLinkedInProfile, CustomerUserFlag8, CustomerLicenseIssueDate, CustomerLicenseExpDate | Company profile and license dates (written) |
| I9 | tblCustomerContacts | CustomerContactSort | A new contact's position (read and written) |
| I11 | tblPullDownCustomerTypes | PullDownCustomerTypeContractWith_PayrollCoID | Customer Type fills Allow Contract With (read) |
| J1 | tblPullDownStateCities | PullDownStateCityValidated, PullDownStateCityNotes | City and State picker: Valid column, validation request |
| J2 | tblPullDownStates | PullDownStateValidated | City and State picker: Valid column |

*The 10 catalogue columns: DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden.

### 1b. Personal and financial data - separate authorization, not accessed

On real data the website does not map these columns or this table at all, they are in no grant proposal, and the imports leave them out.

| # | Table | Columns | Kind of data |
|---|---|---|---|
| I1 | tblEmployee | EmAddress, EmMailStreet, EmMailStateCityID, EmMailCity, EmMailState, EmMailZip | PERSONAL - employee home and mailing address |
| I10 | tblCustomerContacts | CustomerContactCellCarrierID, CustomerContactTextMsgAddress, CustomerContactLinkedInProfile | PERSONAL - a customer contact's carrier, text address, LinkedIn |
| I7 | tblCustomer | PPELoanAmount, JobsSaved | FINANCIAL - a company's PPP loan amount and jobs saved |
| H9 | tblCustomerPermits (whole table) | CustomerPermitID, CustomerID, CustomerPermitStreet, CustomerPermitStateCityID, CustomerPermitCity, CustomerPermitState, CustomerPermitDate, CustomerPermitFee, CustomerPermitValue, CustomerPermitUserName, CustomerPermitTimestamp | FINANCIAL - permit fee and value (written only) |

Already approved earlier, but note they are pay / revenue figures the imports write: tblEmployee.BaseSalary (Pay) and tblCustomer.RevenuePerYear.

## 2. What would make each of the seven imports fully verified

Every import also needs three things that are not approvals: (a) the office rows of its field-list table, which arrive with the sync once the table is approved -
until those rows are seen, the real field mappings and required-field flags are verified with test rows only; (b) its office template workbook placed in
backend/import_templates; (c) production write-back, before it can run on the live site at all.

| Import | Approvals needed | Optional / separate |
|---|---|---|
| Import Employees | H1, H7, I2, I3 | I1 for the address columns (without it the import runs and skips them) |
| Import Employee Carriers | none - its field list was approved on 2026-12-10 | - |
| Import Employee New Addresses | H2 and I1 | none; without I1 this import cannot run (it is only addresses) |
| Import Customers | H3, H8, I4, I5, I6, I9, I11 | - |
| Import Customers - 2 Contacts | H4, H8, I4, I5, I6, I9, I11 | - |
| Import Customers - 3 Contacts | H5, H8, I4, I5, I6, I9, I11 | I7 for PPE Loan Amount / Jobs Saved |
| Import Customers - 3 Contacts [NR] | H6, H8, I4, I5, I6, I8, I9, I11 | H9 for the permit row, I10 for the contact carrier / text / LinkedIn, I7 |

J1 / J2 only affect the City and State picker's Valid column and validation request; no import depends on them.

## 3. Document storage plan (contracts, W-9, WC, GL, timesheets)

What exists and is tested locally (no office document has been uploaded):

- Where files live: the website's own store (table web_documents in the web store database), separate from the business database and never in git.
  One current file per customer + kind (contract, w9, wc, gl, each optionally per contract company) or per assignment (timesheet, timesheet CV); a re-upload replaces it.
- Who can read: signed-in staff only, through the website (the existing shared site password; no new login). There is no public link to a file. The Open buttons and the
  HL link serve the stored copy; Email Invoice attaches timesheets from it.
- Who can write: (1) the office upload tool, which proves itself with the staff upload key - wrong keys are logged and the address is locked out after repeated
  failures; (2) a signed-in user through Browse for Timesheet File. Both are refused on the live site while writes are off.
- File validation: 10 MB limit; Browse accepts PDF, JPG, PNG, TIFF, Word and Excel only; the stored name is the file name without any folder path; every upload is audited.
- How the office uploads: on the office PC, next to the files, run tools/office-docs/upload_docs.py with a CSV (entity, id, kind, path). It is a dry run by default and
  lists what it would send; --apply uploads. The CSV can be produced from the customers' HLink columns.

To be added before real documents go in (small, no approval needed to build, but they should exist first):

1. Content check on every upload path (file signature must match the extension), and the same type list for the office tool as for Browse.
2. A download log (who opened which document, when).
3. Per-document delete / replace history, so a wrong upload can be undone.
4. Confirmation of where the web store database is hosted and that its backups are encrypted, because these are customer tax and insurance documents.

Decisions needed from Ray: may customer contracts, W-9s and insurance certificates be stored on the website; may timesheets; who in the office runs the upload.
The four Open buttons and Hyperlinks become verifiable the day real documents are in the store.

## 4. Email Templates - exactly what is missing

Built and tested: the editor, list, field picker, inserts, pictures, company address, Save, Copy / Rename / New, Up / Down / Delete, Preview, and its two tables
(approved). Missing:

| Missing | Exact items | Needs |
|---|---|---|
| Office files | Every file named in tblEmailTemplates.EmailTemplateSignaturePath / LogoPath / ImagePath1-4; the folders 00 Templates\Email Template Report Images\Signatures and \Logos; the newsletter HTML skeletons 00 Templates\Email Template Report HTML\<file> named in tblEmailTemplateReports | Office upload |
| [Employee Bio] | Tables tblEmployeeBios (EmployeeID, EmployeeBioTemplateID) and tblEmployeeBioTemplates (text, sort, active). qryEmployeeBio is now exported and holds no excluded column | Approval of the two tables |
| Preview data for Employee templates | tblPullDownEmployeeContactTitles | Approval |
| Preview data for Newsletter templates; Newsletter Search (opened from the This Week Admin menu) | tblNewsletterContacts (ID, source, first name, last name, e-mail, no-communication flag) - PERSONAL contact data | Separate authorization; a sending account (SMTP or Microsoft Graph) in place of Outlook |
| Accident templates | tblProjectAccidentReports (holds injury date and claim number), tblInsuranceCompanies, tblInsuranceCompanyClaimsAdjusters | Excluded under the health / injury rule unless Ray decides otherwise; the two tokens are not offered |
| Customer preview details | tblPullDownCustomerTypes AKA1 / AKA2; tblCustomerContacts.CustomerContactLinkedInProfile (item I10) | Approval |
| Delete check | The tblTableRelationships rows for tblEmailTemplates (local data); tblCustomerSalesHistory and tblProjectAccidentReportContactHistory counts | Design export; approval of the history tables |

Not in the This Week scope: actually sending a template to one employee / customer happens from the contact-history screens of the Employee and Customer modules
(frmContactHistoryAction, frmSalesHistoryAction, frmProjectAccidentReportContactHistoryAction and their queries and reports). They are not opened from This Week, so they
are not requested here. If Ray wants them, they are a separate module.

## 5. Sensitive items, kept separate

### Employee face sheet (double-click on the last name)
- Access opens the file named by tblPopulateFile (the row titled 'Employee Face Sheet') inside the employee's folder under 00 Employees (tblEmployee.EmployeeFolder).
- Needs: Ray's authorization; read access to that one tblPopulateFile row; the face-sheet files uploaded to the document store.
- Risk: a face sheet is a personal record and may contain data on the excluded list (SSN, date of birth, I-9 details). It has not been opened, so its contents are unknown.
  Recommended condition: view-only, administrators only, every opening logged.

### WCC Payroll / Sales Report By Customer
- Access opens frmWCCPayrollReportByCustomerSearch, which builds its report from tblTracking pay columns and tblPayrollAdjustments (both already mirrored) into local report tables.
- Needs: Ray's authorization for a payroll report on the website; a design-only export of that form and its report; a decision on who may open it.
- No new table is known to be needed, but that is confirmed only after the export.

### Health insurance label
- Excluded by Ray's rule (employee health data). It stays in its no-alarm state. Nothing is requested.

## 6. Before production write-back can be authorized

Today the website never writes the office database: on the live site every change is refused. The safe path, in order:

1. Scope. Decide which This Week functions may write (for example hours and notes first; imports last). Each is switched on separately.
2. Write login. A second SQL login limited to INSERT / UPDATE on the approved columns of the approved tables, no DELETE on master tables, none of the restricted
   columns. The read-only login stays in use for everything else. The script exists as a proposal only and is not run.
3. Synchronization direction. Either (a) the office applier - the website queues a change, a tool on the office PC applies it to SQL Server and the next sync brings it
   back (already built for tblTracking, dry-run by default, writes a backup of each row first); or (b) direct writes with the write login. (a) keeps the office in control
   and is the recommended start.
4. Conflict handling. Access and the website edit the same rows. A save must be refused when the row changed after the user opened it ("changed by X at Y, reload");
   the comparison uses the row's own change stamp. Queued changes must be re-checked against the current row when they are applied.
5. Audit. Every write records who, when, table, record, and old and new values (restricted columns never logged), in a log the office can read, in addition to the
   per-column "changed by / on" stamps Access shows.
6. Rollback. A restore-tested backup from the same day; the applier's per-row backups; a one-line switch that turns writes off again; and a rehearsed procedure to
   reverse a batch (for imports: the list of created record IDs is kept so a batch can be removed).
7. Rehearsal on the restored copy, never first on the live database: every writing function exercised, the results compared in Access, the conflict and refusal cases
   tried, row counts and checksums compared before and after, then the copy restored.
8. Go live one function at a time, lowest risk first, with a daily review of the change log for the first two weeks, and Ray's written approval naming the scope and date.

Specific to This Week: the Import Safety Check stays a hard stop; imports should be the last functions enabled, and only after their field-list rows have been verified.

## 7. Decision checklist for Ray

Approve / refuse (database):
- [ ] H1 - H6 the six import field lists
- [ ] H7 How Referred list, H8 Where Found list
- [ ] I2, I3 (employee import stamps)
- [ ] I4, I5, I6, I8, I9, I11 (customer import columns)
- [ ] J1, J2 (City and State validation)
- [ ] I1 employee addresses - PERSONAL
- [ ] I10 customer contact carrier / text address / LinkedIn - PERSONAL
- [ ] I7 PPE loan amount and jobs saved - FINANCIAL
- [ ] H9 customer permits - FINANCIAL
- [ ] Keep Pay and Revenue/Yr in the imports? (already approved columns)
- [ ] Email Templates: tblEmployeeBios, tblEmployeeBioTemplates, tblPullDownEmployeeContactTitles, customer type AKA1 / AKA2
- [ ] Email Templates: tblNewsletterContacts (personal) and a sending account for Newsletter Search
- [ ] Accident templates: stay excluded?

Authorize / refuse (sensitive):
- [ ] Employee face sheets on the website, and under what conditions
- [ ] WCC Payroll / Sales Report on the website

Decide (documents):
- [ ] Customer contracts, W-9, WC and GL certificates may be stored on the website
- [ ] Timesheets may be stored on the website (Browse uploads instead of an office path)
- [ ] Who runs the office upload

Provide (office):
- [ ] The eight import template workbooks from 00 Templates
- [ ] The e-mail template pictures and newsletter HTML files
- [ ] The customer documents and timesheets, through the upload tool, once approved
- [ ] A design-only export of frmWCCPayrollReportByCustomerSearch, if the report is authorized

Decide (write-back):
- [ ] Whether to start the write-back preparation in section 6, and with which functions

Already decided and recorded: all earlier approvals stand; the Import Safety Check is a hard stop; the health insurance label stays excluded.
