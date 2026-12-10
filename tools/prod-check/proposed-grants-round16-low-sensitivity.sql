-- PROPOSAL ONLY - NOT APPROVED - NOTHING IN THIS FILE HAS BEEN RUN.
-- Round 16 / 17 LOW-SENSITIVITY items of docs/production/this-week-approval-list-round16.md, one statement per item so each can be approved on its own.
-- Column-level SELECT only, for the existing read-only login. No INSERT / UPDATE / DELETE is granted anywhere: production write-back is OFF.
-- NOT in this file (they need Ray's separate authorization): I1 employee addresses, I7 PPE loan amount / jobs saved, I10 customer contact carrier /
-- text address / LinkedIn, H9 tblCustomerPermits. The web app does not map those columns on real data.
-- To approve an item: the SQL Server administrator runs ITS line only, after Ray's written approval of that item.

-- H1
-- GRANT SELECT ON dbo.[tblEmployeeImportFields] ([ControlHidden], [ControlName], [ControlRequired], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [EmployeeImportFieldID], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_read];

-- H2
-- GRANT SELECT ON dbo.[tblEmployeeImportNewAddressesFields] ([ControlHidden], [ControlName], [ControlRequired], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [EmployeeImportNewAddressesFieldID], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_read];

-- H3
-- GRANT SELECT ON dbo.[tblCustomerImportFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImportFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_read];

-- H4
-- GRANT SELECT ON dbo.[tblCustomerImport2CFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImport2CFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_read];

-- H5
-- GRANT SELECT ON dbo.[tblCustomerImport3CFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImport3CFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_read];

-- H6
-- GRANT SELECT ON dbo.[tblCustomerImport3CNewFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImport3CNewFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_read];

-- H7
-- GRANT SELECT ON dbo.[tblPullDownHowReferred] ([PullDownHowReferred], [PullDownHowReferredActive], [PullDownHowReferredID], [PullDownHowReferredSort]) TO [mclabor_web_read];

-- H8
-- GRANT SELECT ON dbo.[tblPullDownWhereCustomerFound] ([PullDownWhereCustomerFound], [PullDownWhereCustomerFoundActive], [PullDownWhereCustomerFoundID], [PullDownWhereCustomerFoundSort]) TO [mclabor_web_read];

-- I2
-- GRANT SELECT ON dbo.[tblEmployee] ([EmMobilePhoneUserName], [EmMobilePhoneTimestamp]) TO [mclabor_web_read];

-- I3
-- GRANT SELECT ON dbo.[tblEmployeeB] ([EmployeeBCreate]) TO [mclabor_web_read];

-- I4
-- GRANT SELECT ON dbo.[tblCustomer] ([MailStreet], [MailStateCityID], [MailCity], [MailState], [MailZip], [Address]) TO [mclabor_web_read];

-- I5
-- GRANT SELECT ON dbo.[tblCustomer] ([AllowContractWith_PayrollCoID], [CustomerUserFlag1], [WhereCustomerFoundID], [ImportNote], [LegalStatusID]) TO [mclabor_web_read];

-- I6
-- GRANT SELECT ON dbo.[tblCustomer] ([InternetSalesReadyID], [InternetSalesReadyUserName], [InternetSalesReadyTimestamp], [CustomerNoCommunication]) TO [mclabor_web_read];

-- I8
-- GRANT SELECT ON dbo.[tblCustomer] ([CustomerLinkedInProfile], [CustomerUserFlag8], [CustomerLicenseIssueDate], [CustomerLicenseExpDate]) TO [mclabor_web_read];

-- I9
-- GRANT SELECT ON dbo.[tblCustomerContacts] ([CustomerContactSort]) TO [mclabor_web_read];

-- I11
-- GRANT SELECT ON dbo.[tblPullDownCustomerTypes] ([PullDownCustomerTypeContractWith_PayrollCoID]) TO [mclabor_web_read];

-- J1
-- GRANT SELECT ON dbo.[tblPullDownStateCities] ([PullDownStateCityValidated], [PullDownStateCityNotes]) TO [mclabor_web_read];

-- J2
-- GRANT SELECT ON dbo.[tblPullDownStates] ([PullDownStateValidated]) TO [mclabor_web_read];
