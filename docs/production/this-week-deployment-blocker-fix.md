# This Week - the pending-column deployment blocker, and what remains before a deploy (2026-12-10)

Local work only. Nothing deployed, nothing pushed after commit cd6c717, no SQL permission changed, production write-back OFF.

## The blocker

Commit cd6c717 carried the round-16 / 17 items that Ray has NOT approved inside the schema the production system works from:

- `required_schema.json`, `approved-columns.json` and `_schema_data.py` (the list the office sync requests from SQL Server and the mirror is built from) held
  93 tables / 1060 columns. 8 of those tables (74 columns) and 28 columns on 7 other tables were pending: 102 columns in all.
- The models mapped those columns, so in production every query on tblCustomer, tblEmployee, tblCustomerContacts, tblPullDownCustomerTypes, tblPullDownStates and
  tblPullDownStateCities would have named columns the read-only login may not read.

Deploying that would have made the office sync ask SQL Server for columns it has no permission for, and customer / employee pages could have failed.

## Exactly what was pending in the requested schema

| Item | Table | Columns |
|---|---|---|
| H1-H6 | tblEmployeeImportFields, tblEmployeeImportNewAddressesFields, tblCustomerImportFields, tblCustomerImport2CFields, tblCustomerImport3CFields, tblCustomerImport3CNewFields | all 11 columns of each |
| H7 | tblPullDownHowReferred | all 4 mapped columns |
| H8 | tblPullDownWhereCustomerFound | all 4 mapped columns |
| I2 | tblEmployee | EmMobilePhoneUserName, EmMobilePhoneTimestamp |
| I3 | tblEmployeeB | EmployeeBCreate (and the EmployeeBID key the import model added) |
| I4 | tblCustomer | MailStreet, MailStateCityID, MailCity, MailState, MailZip, Address |
| I5 | tblCustomer | AllowContractWith_PayrollCoID, CustomerUserFlag1, WhereCustomerFoundID, ImportNote, LegalStatusID |
| I6 | tblCustomer | InternetSalesReadyID, InternetSalesReadyUserName, InternetSalesReadyTimestamp, CustomerNoCommunication |
| I8 | tblCustomer | CustomerLinkedInProfile, CustomerUserFlag8, CustomerLicenseIssueDate, CustomerLicenseExpDate |
| I9 | tblCustomerContacts | CustomerContactSort |
| I11 | tblPullDownCustomerTypes | PullDownCustomerTypeContractWith_PayrollCoID |
| J1 | tblPullDownStateCities | PullDownStateCityValidated, PullDownStateCityNotes |
| J2 | tblPullDownStates | PullDownStateValidated |

(The items that need separate authorization - I1, I7, I10, H9 - had already been taken out in round 18.)

## What was corrected

1. One list of pending items in the application: `PENDING_TABLES` and `PENDING_FIELDS` in `backend/app/config.py`, next to the existing list of items that need
   separate authorization. An item leaves the list only when Ray approves it.
2. Models (`backend/app/models.py`): on real data (production table shape) every pending column is not mapped and every pending table has no model. No SQL statement can
   name them. On the local demo database they are all still there.
3. Requested schema and sync: `tools/prod-check/build_required_schema.py` now leaves every pending item out of `required_schema.json`; the sync spec
   (`approved-columns.json`) and the embedded copy (`_schema_data.py`) are regenerated from it. The result is 85 tables / 958 columns, and its spec hash is identical to
   the one from before round 16 - that is, exactly the set Ray had approved.
4. Grant scripts: executable GRANT statements for the 85 approved tables only; the 18 pending items stay as comments, one per item.
5. Features that need pending items, on real data:
   - the six import wizards answer "This import is not available on this site yet: its database items are waiting for approval." (and every write there is refused anyway);
   - the City and State picker lists cities and states without the Valid column, and a validation request is refused;
   - Import Employee Carriers and Import to Update Hunter are unaffected (their tables are approved).
6. Tests: the production-shape test now starts the application in production mode and checks that no pending or unauthorized column appears in the SQL for the six
   affected tables, none is mapped, no pending table is mapped, the six imports are refused, previously approved items are all still mapped, and none of the pending
   names appears in the required schema or the sync spec. The existing production and staging query verifiers ("only approved columns are requested") pass.

## Verification

See the round-21 section of `this-week-blockers-and-dependencies.md` for the test results of this change.

## Previously approved items - unchanged

Everything approved before round 16 is still mapped, still in the schema and still requested: rounds 10-15, including tblEmployeeImportCarriersFields,
tblCustomerImportUpdateFields, the kickback tables, Email Templates tables, CustomerIsSetUp, EmployeeContactCellCarrierID.

## Remaining deployment blockers (not fixed by this change)

1. **SQL grants for what IS approved.** Rounds 11-15 added approved tables and columns. Before the office sync can fetch them, the SQL Server administrator must have
   run the matching GRANT statements for the read-only login. This has not been verified from here (no SQL access). Check with `tools/prod-check/verify-readonly-login.sql`.
2. **Mirror upgrade.** The live mirror was built from an older schema. On start the application adds the newly approved tables and columns (add-only). That path is
   tested locally but has not been rehearsed against a copy of the live mirror.
3. **Sending.** Email Invoice, schedules and the other sends need the mail account and the PDF renderer configured on the server.
4. **Office materials.** The document store is empty and the import and e-mail template files are not on the server, so the Open buttons, Hyperlinks, timesheet
   attachments and Create fall back to their "missing" behavior.
5. **Write-back is OFF.** Every function that changes data is refused on the live site. This is intended, but it means much of This Week is view-only there.
6. **Client acceptance** has not been done, and the shared password does not identify individual staff.
7. **Repository hygiene (pre-existing):** an office infrastructure name in `docs/deploy/accounts-receivable-deployment.md` line 57, already on GitHub.

Deployment itself still needs Ray's explicit instruction.
