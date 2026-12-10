# This Week - database items awaiting approval (round 16: the six imports)

Already approved and NOT asked again: every item of this-week-approval-list-round14.md (sections A-D) and G1 tblEmployeeImportCarriersFields (Ray, 2026-12-10).

Nothing below is approved. Each item stands on its own. Approving an item lets the read-only SQL login SELECT those columns; items marked
'written' are only ever written when production write-back is enabled, which stays OFF. No SQL permission was changed from this side.

Still excluded and never requested: passwords, banking columns, SSNs, dates of birth, I-9 / W-4, race / sex / citizenship, employee health columns,
the accident injury date and claim number, the salesman pay columns. None of the six imports reads or writes any of them. An uploaded workbook
can only fill the holding columns of the original Access import table, so an extra sensitive column in a file is dropped.

Schema with these items: 94 tables / 1082 columns including section J (85 / 958 without them).

## Tiers (2026-12-10, after Ray's review) - NOTHING below is approved

**Tier 1 - low sensitivity, prepared for integration (still needs Ray's explicit approval, item by item):** H1, H2, H3, H4, H5, H6, H7, H8, I2, I3, I4, I5, I6, I8, I9, I11, J1, J2.
They are in the required schema and in tools/prod-check/proposed-grants-round16-low-sensitivity.sql: one commented-out, column-level GRANT SELECT per item, not run.

**Tier 2 - needs SEPARATE authorization; not accessed:** I1 (employee addresses), I7 (PPE loan amount and jobs saved), I10 (customer contact cell carrier, text address,
LinkedIn), H9 (tblCustomerPermits: permit fee and value). On real data (staging / production) the web app does not map these columns at all, so no SQL statement can name
them; they are not in the required schema or in any grant proposal; and the imports leave them out (Import Employee New Addresses, which is nothing but employee addresses,
refuses to run). They work only on the local demo database, with made-up data, so the Access logic stays testable.

Schema now requested: 93 tables / 1060 columns (Tier 2 excluded).

Round 21: on real data none of the items below is mapped or requested any more (tier 1 included). The schema actually requested is 85 tables /
958 columns, the set approved before round 16.

## H. New tables

| # | Table | Columns requested | Purpose | Access source | Use | Sensitivity |
|---|---|---|---|---|---|---|
| H1 | tblEmployeeImportFields | EmployeeImportFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden | Import Employees: field catalogue | frmEmployeeImportProcess (cmdBrowse, cmdAnalyze, BuildImportStatus, HideColumns) | read | None - field names and flags only |
| H2 | tblEmployeeImportNewAddressesFields | EmployeeImportNewAddressesFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden | Import Employee New Addresses: field catalogue | frmEmployeeImportNewAddressesProcess | read | None |
| H3 | tblCustomerImportFields | CustomerImportFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden | Import Customers: field catalogue | frmCustomerImportProcess | read | None |
| H4 | tblCustomerImport2CFields | CustomerImport2CFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden | Import Customers - 2 Contacts: field catalogue | frmCustomerImport2CProcess | read | None |
| H5 | tblCustomerImport3CFields | CustomerImport3CFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden | Import Customers - 3 Contacts: field catalogue | frmCustomerImport3CProcess | read | None |
| H6 | tblCustomerImport3CNewFields | CustomerImport3CNewFieldID, DatabaseFieldDescription, DatabaseFieldSort, DefaultImportField, MatchField, TableName, FieldName, ImportField, ControlName, ControlRequired, ControlHidden | Import Customers - 3 Contacts [NR]: field catalogue | frmCustomerImport3CNewProcess | read | None |
| H7 | tblPullDownHowReferred | PullDownHowReferredID, PullDownHowReferred, PullDownHowReferredSort, PullDownHowReferredActive | Import Employees: How Referred by name and its list | frmEmployeeImportProcess cmdAnalyze / cboEmHowReferredID; frmEmployeeImport | read (PullDownHowReferredStateID not requested) | None - lookup list |
| H8 | tblPullDownWhereCustomerFound | PullDownWhereCustomerFoundID, PullDownWhereCustomerFound, PullDownWhereCustomerFoundSort, PullDownWhereCustomerFoundActive | The four customer imports: the required Where Found list | cboWhereCustomerFoundID on the four customer import forms | read | None - lookup list |
| H9 | tblCustomerPermits | CustomerPermitID, CustomerID, CustomerPermitStreet, CustomerPermitStateCityID, CustomerPermitCity, CustomerPermitState, CustomerPermitDate, CustomerPermitFee, CustomerPermitValue, CustomerPermitUserName, CustomerPermitTimestamp | Import Customers - 3 Contacts [NR]: one permit per row with a Permit Date | qryCustomerPermits_AppendCustomerImport3CNew | WRITTEN only (INSERT); the site-visit / status columns of the table are not requested | Business - a customer's permit address, fee and value; no personal data |

## I. New columns on tables already approved

| # | Table | Columns | Purpose | Access source | Use | Sensitivity |
|---|---|---|---|---|---|---|
| I1 | tblEmployee | EmAddress, EmMailStreet, EmMailStateCityID, EmMailCity, EmMailState, EmMailZip | Import Employee New Addresses (all six); Import Employees (EmAddress, EmMailStateCityID, EmMailCity, EmMailState) | qryEmployee_UpdateFromEmployeeImportNewAddresses(_Mail); frmEmployeeImportProcess cmdImport | written by the imports | Personal - employee home / mailing address (same class as the address columns already approved) |
| I2 | tblEmployee | EmMobilePhoneUserName, EmMobilePhoneTimestamp | Import Employees: who entered the cell number and when | frmEmployeeImportProcess cmdImport | written | Low - staff initials and a timestamp |
| I3 | tblEmployeeB | EmployeeBCreate (with EmployeeBID, EmployeeID) | Import Employees: the 1:1 extension row of each new employee | frmEmployeeImportProcess cmdImport (PassThrough_RunSQL) | written (INSERT) | None - a flag |
| I4 | tblCustomer | MailStreet, MailStateCityID, MailCity, MailState, MailZip, Address | All four customer imports: mailing and street address | qryCustomer_AppendCustomerImport*, qryCustomer_UpdateCustomerImport2C / 3C_* | written | Business - company address |
| I5 | tblCustomer | AllowContractWith_PayrollCoID, CustomerUserFlag1, WhereCustomerFoundID, ImportNote, LegalStatusID | All four customer imports: the form's combos, the import note, LegalStatusID = 1 | qryCustomer_AppendCustomerImport* | written | Business - internal flags and a note |
| I6 | tblCustomer | InternetSalesReadyID, InternetSalesReadyUserName, InternetSalesReadyTimestamp, CustomerNoCommunication | All four customer imports: Internet Sales Ready after the contacts are added | qryCustomer_UpdateCustomerImport*_ISR_A / _B; basMcLabor.CreateInternetSalesReadyID | CustomerNoCommunication read; the other three written | Business - internal sales status |
| I7 | tblCustomer | PPELoanAmount, JobsSaved | Import Customers - 3 Contacts and [NR] | qryCustomer_AppendCustomerImport3C / 3CNew, qryCustomer_UpdateCustomerImport3C_* | written. PPELoanAmount is a company's PPP loan amount (business data, not on the excluded list) - confirm | FINANCIAL (business) - PPELoanAmount is a company's PPP loan amount; JobsSaved is its companion figure. NOT assumed approved: needs an explicit yes or no |
| I8 | tblCustomer | CustomerLinkedInProfile, CustomerUserFlag8, CustomerLicenseIssueDate, CustomerLicenseExpDate | Import Customers - 3 Contacts [NR] | qryCustomer_AppendCustomerImport3CNew | written | Business - company LinkedIn page and license dates |
| I9 | tblCustomerContacts | CustomerContactSort | All four customer imports: the new contact's position | qryCustomerContacts_NextCustomerContactSort; the contact append queries | read and written | None - a sort number |
| I10 | tblCustomerContacts | CustomerContactCellCarrierID, CustomerContactTextMsgAddress, CustomerContactLinkedInProfile | Import Customers - 3 Contacts [NR]: the new contacts' cell carrier (17), text address, LinkedIn | qryCustomerContacts_AppendCustomerImport3CNewA / B / C | written | Personal contact - a customer contact's cell carrier, text address and LinkedIn page |
| I11 | tblPullDownCustomerTypes | PullDownCustomerTypeContractWith_PayrollCoID | Customer imports: choosing a Customer Type fills Allow Contract With | cboCustomerTypeID_AfterUpdate on the four forms | read | None - lookup |

## J. City and State validation (built in round 17; its three columns need their own approval)

| # | Table | Columns | Purpose | Access source | Status | Sensitivity |
|---|---|---|---|---|---|---|
| J1 | tblPullDownStateCities | PullDownStateCityValidated, PullDownStateCityNotes | City and State picker: the Valid column and Request City Validation | frmCityAndState | Built in round 17 and tested locally; the columns are PENDING like the rest | None - a flag and an office note |
| J2 | tblPullDownStates | PullDownStateValidated | City and State picker: the State list's Valid column | frmCityAndState cboStateID | Built in round 17 and tested locally; the columns are PENDING like the rest | None - a flag |

## Sensitive or financial data in the six imports

- PPE Loan Amount (I7) is the only new financial figure. It is read from the workbook and written to tblCustomer.PPELoanAmount by Import Customers - 3 Contacts
  (new customers only) and 3 Contacts [NR]. If I7 is refused, those two imports still work without that one column; say so and it will be dropped from them.
- Already-approved columns the imports also write: tblEmployee.BaseSalary (the workbook's Pay column, Import Employees) and tblCustomer.RevenuePerYear
  (Revenue/Yr, all customer imports). They are not new requests, but they are pay / revenue figures - flag them if they should be left out of the imports.
- No import reads or writes a password, bank or routing number, SSN, date of birth, I-9 / W-4, health or injury column.

## Which import needs which item

| Import | Items |
|---|---|
| Import Employees | H1, H7, I1, I2, I3 |
| Import Employee New Addresses | H2, I1 |
| Import Customers | H3, H8, I4, I5, I6, I9, I11 |
| Import Customers - 2 Contacts | H4, H8, I4, I5, I6, I9, I11 |
| Import Customers - 3 Contacts | H5, H8, I4, I5, I6, I7, I9, I11 |
| Import Customers - 3 Contacts [NR] | H6, H8, H9, I4, I5, I6, I7, I8, I9, I10, I11 |

## Not database items

- The office rows of the six catalogue tables come with the sync once approved; the website never invents them.
- The eight template workbooks under <RootFolder>\00 Templates (Create copies them in Access; the website generates a workbook with the same headers).
- To run an import on the live site, production write-back must be approved; until then every import step is refused (423) there.
