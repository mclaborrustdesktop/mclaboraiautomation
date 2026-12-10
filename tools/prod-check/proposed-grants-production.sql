-- PROPOSAL ONLY for the LIVE server. Nothing in this file has been run. Needs: the owner's approval for this exact step, the
-- live database confirmed (docs/production/15), a restore-tested backup, and a sysadmin on the live server. No downtime: it creates one
-- login, one user, one role, 959 column permissions and the explicit refusals; it changes no data, no setting and no existing permission.
-- For whoever administers the McLabor SQL Server (a sysadmin), in SQL Server Management Studio.
--
-- What it does: creates ONE login that can only read approved columns of the McLabor database.
--   85 tables, 959 columns, read access only. It cannot change, add or remove anything,
--   cannot run stored procedures, and cannot see any other table or database.
--   STEP 3b adds explicit DENYs so that no later GRANT or role membership can ever give it a write right.
-- What it does not do: it creates no tables, changes no data, and changes no server setting.
--   This server already allows SQL logins (mixed mode), so no restart is needed.
-- Never readable by this login: tblEmployee: BankAccountActionID, BankAccountNumber, BankAccountTypeID, BankName, BankRoutingNumber, Citizenship, Dependents, EmCountryOfBirth, EmDOB, EmI9Notes, EmRaceID, EmSex, EmW4Notes, I9Complete, SSNum, USCitizen; tblEmployeePayrollCoOnSite: EmployeePayrollCoOnSiteHealthInsuranceID, EmployeePayrollCoOnSiteHealthInsuranceNotes; tblOfficeStaff: OfficeStaffPassword
-- Safe to run twice: every step checks whether it was already done.
-- Afterwards, run verify-readonly-login.sql (read-only) to see the effective permissions of the new login.

-- STEP 1 - the login. Replace the password placeholder with a long password (16+ characters) typed here by you.
--          Do not e-mail it or paste it into a chat. You will type it once more when the web app is configured.
USE [master];
-- SAFETY: this copy of the script is for the live database only. It stops on any other server.
-- LIVE-HOST is a placeholder: replace it with the computer name of the live database before running (the office notes have it).
IF CAST(SERVERPROPERTY('ServerName') AS nvarchar(128)) <> N'LIVE-HOST\SQLEXPRESS'
BEGIN
    RAISERROR('Wrong server. This script only runs on LIVE-HOST\SQLEXPRESS (the live database). Nothing was created.', 16, 1);
    SET NOEXEC ON;
END
DECLARE @password nvarchar(128) = N'<<TYPE-A-LONG-PASSWORD-HERE>>';
IF @password LIKE N'%TYPE-A-LONG-PASSWORD%' OR LEN(@password) < 16
BEGIN
    RAISERROR('Replace the password placeholder with your own password of 16 or more characters. Nothing was created.', 16, 1);
    SET NOEXEC ON;  -- skips every remaining step of this script
END
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'mclabor_web_read')
BEGIN
    DECLARE @sql nvarchar(max) = N'CREATE LOGIN [mclabor_web_read] WITH PASSWORD = ' + QUOTENAME(@password, '''')
        + N', CHECK_POLICY = ON, CHECK_EXPIRATION = OFF, DEFAULT_DATABASE = [McLabor]';
    EXEC (@sql);
END
-- The login may not list or enter other databases (its default database is McLabor; CONNECT to others is never granted).
DENY VIEW ANY DATABASE TO [mclabor_web_read];
GO
-- (Alternative instead of STEP 1, no password to manage: a dedicated local Windows account that runs the web app.
--  CREATE LOGIN [DEV-PC\mclabor_web] FROM WINDOWS WITH DEFAULT_DATABASE = [McLabor];
--  then use [DEV-PC\mclabor_web] in place of the login name in STEP 2. That Windows account must be created first.)

-- STEP 2 - a database user for that login, and a role that holds the read permissions.
USE [McLabor];
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'mclabor_web_read')
    CREATE USER [mclabor_web_read] FOR LOGIN [mclabor_web_read];
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'mclabor_web_readonly' AND type = 'R')
    CREATE ROLE [mclabor_web_readonly];
IF IS_ROLEMEMBER(N'mclabor_web_readonly', N'mclabor_web_read') = 0
    ALTER ROLE [mclabor_web_readonly] ADD MEMBER [mclabor_web_read];
GO
-- Do NOT add this user to db_datareader, db_datawriter or db_owner.

-- STEP 3 - read access, column by column.
GRANT SELECT ON dbo.[SettingsBE] ([BCCEmail], [SettingsBEID], [WCCRatesFilePath], [WccRatesNotes]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblAlerts] ([Alert], [AlertCompletedTimestamp], [AlertCompletedUserName], [AlertID], [AlertTimestamp], [AlertTypeID], [AlertUserName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblConcurrentOfficeStaff] ([ConcurrentOfficeStaffFormName], [ConcurrentOfficeStaffID], [CustomerID], [Initials], [OfficeStaffID], [WeekEndingDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomer] ([BillRateOTMultiplier], [City], [CollectionsNote], [ContractDate], [ContractLocation], [ContractOnFile], [ContractReportNote], [ContractSalesmanID], [CreditLimit], [CustBusName], [CustContractWith_PayrollCoID], [CustEmail], [CustEntryTimestamp], [CustEntryUserName], [CustFaxNum], [CustInsuranceNote], [CustPaymentStatusID], [CustStatusID], [CustWebSiteHLink], [CustomerDescription], [CustomerFolder], [CustomerID], [CustomerIsSetUp], [CustomerLicenseNumber], [CustomerNote], [CustomerProfileTypeID], [CustomerShowInTracking], [CustomerTypeID], [EmployeeSize], [FlagshipCustomerID], [FutureCall], [FutureSales], [GLxDate], [GLxDateAMP], [GLxDateHDE], [GLxDateHSG], [GLxDateIPG], [GLxDateISG], [GLxDateMLS], [GLxDateT_R], [HLinkGLxDate], [HLinkGLxDateAMP], [HLinkGLxDateHDE], [HLinkGLxDateHSG], [HLinkGLxDateIPG], [HLinkGLxDateISG], [HLinkGLxDateMLS], [HLinkGLxDateT_R], [HLinkSalesContract], [HLinkSalesContractAMP], [HLinkSalesContractHDE], [HLinkSalesContractHSG], [HLinkSalesContractIPG], [HLinkSalesContractISG], [HLinkSalesContractMLS], [HLinkSalesContractT_R], [HLinkW9], [HLinkW9AMP], [HLinkW9HDE], [HLinkW9HSG], [HLinkW9IPG], [HLinkW9ISG], [HLinkW9MLS], [HLinkW9T_R], [HLinkWCxDate], [HLinkWCxDateAMP], [HLinkWCxDateHDE], [HLinkWCxDateHSG], [HLinkWCxDateIPG], [HLinkWCxDateISG], [HLinkWCxDateMLS], [HLinkWCxDateT_R], [HunterID], [Industry], [InvoiceNote], [LaborRateAFrom], [LaborRateATo], [LaborRateBFrom], [LaborRateBTo], [MailAddress], [OnHold], [PayRateToBillRateMultiplierX1], [PayRateToBillRateMultiplierX2], [PayRateToBillRateMultiplierX3], [Phone], [RevenuePerYear], [SalesStatusID], [SalesmanID], [SegmentNumber], [SendTimesheetsWithInvoice], [SendTimesheetsWithVerify], [State], [StateCityID], [Street], [TotalByJobInvoice], [UseTextA], [WCxDate], [WCxDateAMP], [WCxDateHDE], [WCxDateHSG], [WCxDateIPG], [WCxDateISG], [WCxDateMLS], [WCxDateT_R], [Zip]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerBillRates] ([BillRate], [BillRateActive], [BillRateGrade], [BillRateNote], [BillRateSort], [BillRateTimestamp], [BillRateUserName], [CustomerBillRateID], [CustomerID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerContactEmailAddressKickbacks] ([CustomerContactEmail], [CustomerContactEmailAddressKickbackID], [CustomerContactID], [CustomerID], [RemovalStatus]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerContacts] ([CustomerContactCell], [CustomerContactEmail], [CustomerContactFName], [CustomerContactID], [CustomerContactKickback], [CustomerContactKickbackTimes], [CustomerContactLName], [CustomerContactNotes], [CustomerContactOfficePhone], [CustomerContactPriority], [CustomerContactTimestamp], [CustomerContactTitleID], [CustomerContactUserName], [CustomerID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerCustPaymentStatusNotes] ([CustomerCustPaymentStatusID], [CustomerCustPaymentStatusNote], [CustomerCustPaymentStatusNoteID], [CustomerCustPaymentStatusNoteTimestamp], [CustomerCustPaymentStatusNoteUserName], [CustomerID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerForeman] ([CustomerForeman], [CustomerForemanEmail], [CustomerForemanID], [CustomerForemanPhone], [CustomerID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerImportUpdateFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImportUpdateFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerInvoicePayments] ([CustomerInvoicePayment], [CustomerInvoicePaymentID], [CustomerWeekID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerNotes] ([CustomerID], [CustomerNote], [CustomerNoteActive], [CustomerNoteID], [CustomerNoteTimestamp], [CustomerNoteUserName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerWeeks] ([AllHoursIn], [AssignWeek], [AssignYear], [CustColorFlag], [CustomerID], [CustomerWeekBillRateOTMultiplier], [CustomerWeekContractWith_PayrollCoID], [CustomerWeekID], [CustomerWeekPayRateToBillRateMultiplierX1], [CustomerWeekPayRateToBillRateMultiplierX2], [CustomerWeekPayRateToBillRateMultiplierX3], [CustomerWeekSalesmanID], [InvoiceAdjustment], [InvoiceAdjustmentNote], [InvoiceNote], [InvoiceNum], [InvoiceSent], [InvoiceSentTake], [InvoiceSentTimestamp], [InvoiceSentUserName], [InvoiceTotal], [InvoiceYear], [OpenBalance], [Paid], [ReadyToInvoice], [ReadyToInvoiceTimestamp], [ReadyToInvoiceUserName], [ScheduleSentTimestamp], [VerifySentTimestamp1], [VerifySentTimestamp2], [VerifySentTimestamp3], [VerifySentUserName1], [VerifySentUserName2], [VerifySentUserName3], [WeekEndingDate], [WeekLocked]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmailTemplateReports] ([EmailTemplateReport], [EmailTemplateReportForm], [EmailTemplateReportHTML], [EmailTemplateReportID], [EmailTemplateReportImageHeight1], [EmailTemplateReportImageHeight2], [EmailTemplateReportImageHeight3], [EmailTemplateReportImageHeight4], [EmailTemplateReportImageWidth1], [EmailTemplateReportImageWidth2], [EmailTemplateReportImageWidth3], [EmailTemplateReportImageWidth4]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmailTemplates] ([EmailTemplate], [EmailTemplateAddresses], [EmailTemplateAddressesBcc], [EmailTemplateAddressesCc], [EmailTemplateBody], [EmailTemplateCompanyAddress], [EmailTemplateFutureCallDays], [EmailTemplateID], [EmailTemplateImageCaption1], [EmailTemplateImageCaption2], [EmailTemplateImageCaption3], [EmailTemplateImageCaption4], [EmailTemplateImageCaptionLink1], [EmailTemplateImageCaptionLink2], [EmailTemplateImageCaptionLink3], [EmailTemplateImageCaptionLink4], [EmailTemplateImagePath1], [EmailTemplateImagePath2], [EmailTemplateImagePath3], [EmailTemplateImagePath4], [EmailTemplateLogoPath], [EmailTemplateMonthYear], [EmailTemplateQuery], [EmailTemplateReportID], [EmailTemplateSendType], [EmailTemplateSignaturePath], [EmailTemplateSort], [EmailTemplateSubject], [EmailTemplateText1], [EmailTemplateText2], [EmailTemplateText3], [EmailTemplateText4], [EmailTemplateType], [EmailTemplateViewEmail]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployee] ([AccumulatedReferral], [AccumulatedReferralEmployeeID], [AccumulatedReferralStartDate], [AgencyReferralRatePerHr], [BaseSalary], [CallNumberID], [CoExpHealthInsPerHr], [CoExpHolidaysPerHr], [CoExpOther3PerHr], [CoExpParkingPerHr], [CoExpSchoolingPerHr], [CoExpSpare1PerHr], [CoExpSpare2PerHr], [CoExpToolsPerHr], [CoExpTravelPerHr], [CoExpVacationPerHr], [DoesNotTextUserName], [EmAdminNotes], [EmApplComplete], [EmCellCarrierID], [EmCity], [EmContractWith_PayrollCoID], [EmEmail], [EmEmployeeStatusID], [EmEntryTimestamp], [EmEntryUserName], [EmExperienceID], [EmFirstName], [EmGradeID], [EmHomePhone], [EmHowReferredID], [EmLastName], [EmLicenseDateExpires], [EmLicenseNum], [EmLicensedIn], [EmMailAddress], [EmMiddle], [EmMobilePhone], [EmNote5], [EmQualificationID], [EmReferredBy], [EmSalesNotes], [EmSmartPhone], [EmState], [EmStateCityID], [EmStreet], [EmTradeID], [EmUseTextA], [EmZip], [EmployeeDuplicate], [EmployeeFolder], [EmployeeFutureCall], [EmployeeID], [EmployeeNoCommunication], [EmployeeProfileTypeID], [EmployeeReferralRatePerHr], [ExcludeSickTime], [ExcludeWorkersComp], [FaceMeeting], [InterviewNumberID], [JobApplComplete], [MaxTrackingID], [MaxWeekEndingDate], [OSHA10], [OSHA10StatusID], [PostEmployeeAsAvailable], [Recruiter], [ReferralAgencyID], [ReferrerEmployeeID], [SubTrade1ID], [SubTrade2ID], [SubTrade3ID], [SubTrade4ID], [TextMsgAddress], [TextVerifiedUserName], [YearsInTradeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeB] ([EmMobilePhone2], [EmMobilePhone3], [EmMobilePhone4], [EmployeeBID], [EmployeeID], [EmployeeUserFlag1], [EmployeeUserFlag2], [EmployeeUserFlag3], [EmployeeUserFlag4], [Placeholder], [S2ID], [S2IDTimestamp], [S2IDUserName], [TextMsgAddress2], [TextMsgAddress3], [TextMsgAddress4], [WillTravel]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeContactEmailAddressKickbacks] ([EmployeeContactEmail], [EmployeeContactEmailAddressKickbackID], [EmployeeContactID], [EmployeeID], [RemovalStatus]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeContactHistory] ([EmployeeContactHistoryActionTypeID], [EmployeeContactHistoryContactID], [EmployeeContactHistoryFutureCallDays], [EmployeeContactHistoryID], [EmployeeContactHistoryNote], [EmployeeContactHistoryTimestamp], [EmployeeContactHistoryUserName], [EmployeeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeContactTextMsgAddressKickbacks] ([EmployeeContactCell], [EmployeeContactCellCarrierID], [EmployeeContactCellCarrierIDCorrected], [EmployeeContactCellCorrected], [EmployeeContactID], [EmployeeContactTextMsgAddress], [EmployeeContactTextMsgAddressCorrected], [EmployeeContactTextMsgAddressKickbackID], [EmployeeID], [ImportCellCarrierCorrected], [RemovalStatus]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeContacts] ([EmployeeContactCell], [EmployeeContactCellCarrierID], [EmployeeContactEmail], [EmployeeContactEmailKickbackCount], [EmployeeContactEmailKickbackNotes], [EmployeeContactEmergency], [EmployeeContactFName], [EmployeeContactID], [EmployeeContactLName], [EmployeeContactPhone], [EmployeeContactRelationship], [EmployeeContactTextMsgAddress], [EmployeeContactTextMsgAddressKickbackCount], [EmployeeContactTextMsgAddressKickbackNotes], [EmployeeContactTitleID], [EmployeeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeImportCarriersFields] ([ControlHidden], [ControlName], [ControlRequired], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [EmployeeImportCarriersFieldID], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeLicenses] ([EmployeeID], [EmployeeLicenseCopyOnFile], [EmployeeLicenseExpDate], [EmployeeLicenseID], [EmployeeLicenseNotes], [EmployeeLicenseNumber], [EmployeeLicenseStateID], [EmployeeLicenseTradeID], [EmployeeLicenseTypeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeNotes] ([EmployeeID], [EmployeeNote], [EmployeeNoteAssignmentDate], [EmployeeNoteCustomerID], [EmployeeNoteID], [EmployeeNoteReviewCompleteDate], [EmployeeNoteReviewRequestDate], [EmployeeNoteReviewScheduleDate], [EmployeeNoteReviewTypeID], [EmployeeNoteTimestamp], [EmployeeNoteTypeID], [EmployeeNoteUserName], [EmployeeNoteWeekEndingDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeePayrollCoOnSite] ([EmployeeID], [EmployeePayrollCoOnSiteDefault], [EmployeePayrollCoOnSiteID], [EmployeePayrollCoOnSiteJobApplicationDate], [EmployeePayrollCoOnSiteJobApplicationStatusID], [EmployeePayrollCoOnSiteMaxTrackingID], [EmployeePayrollCoOnSiteMaxWeekEndingDate], [EmployeePayrollCoOnSitePayrollInfoSent], [EmployeePayrollCoOnSitePayrollInfoSentNotes], [EmployeePayrollCoOnSitePayrollInfoSentTimestamp], [EmployeePayrollCoOnSitePayrollInfoSentUserName], [EmployeePayrollCoOnSiteUserFlag1], [PayrollCoOnSiteID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeS2Notes] ([EmployeeID], [EmployeeS2ID], [EmployeeS2Note], [EmployeeS2NoteID], [EmployeeS2NoteTimestamp], [EmployeeS2NoteUserName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblFeature] ([ControlName], [FeatureActive], [FeatureDescription], [FeatureID], [FeatureSort], [FeatureTitle], [ObjectName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblHelpTopics] ([HelpTopicAdmin], [HelpTopicID], [HelpTopicObjectName], [HelpTopicSort], [HelpTopicStepByStepPath], [HelpTopicText], [HelpTopicTitle]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblOfficeStaff] ([Initials], [OfficeStaffActive], [OfficeStaffCanDelete], [OfficeStaffEmail], [OfficeStaffEmployeeResearch], [OfficeStaffFirstName], [OfficeStaffFullName], [OfficeStaffHideHours], [OfficeStaffID], [OfficeStaffLastName], [OfficeStaffTitle], [OfficeStaffTrackingReportEmailReceive], [Profile]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblOfficeStaffActivity] ([OfficeStaffActivityID], [OfficeStaffActivityObjectID], [OfficeStaffActivityObjectName], [OfficeStaffActivityTimestampStart], [OfficeStaffID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblOfficeStaffNotes] ([OfficeStaffNote], [OfficeStaffNoteCompleted], [OfficeStaffNoteCompletedTimestamp], [OfficeStaffNoteCompletedUserName], [OfficeStaffNoteTimestamp], [OfficeStaffNoteTo], [OfficeStaffNoteUserName], [OfficeStaffNotesID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblOfficeStaffPermission] ([FeatureID], [OfficeStaffID], [OfficeStaffPermissionID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPayrollAdjustments] ([AssignWeek], [AssignYear], [EmployeeID], [EmployeeSickHoursID], [PayrollAdjustmentAmount], [PayrollAdjustmentID], [PayrollAdjustmentNote], [PayrollAdjustmentOfficeNote], [PayrollAdjustmentPayrollCoOnSiteID], [PayrollAdjustmentTimestamp], [PayrollAdjustmentUserName], [WeekEndingDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPayrollCoOnSitePermissions] ([OfficeStaffID], [PayrollCoOnSiteID], [PayrollCoOnSitePermissionID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblProject] ([ARateQty], [BRateQty], [CRateQty], [ContractAmount], [ContractBalanceOwed], [ContractTotalPayments], [CustomerContact], [CustomerEmail], [CustomerID], [CustomerPhone], [DoNotShowInTracking], [DoNotShowOnInvoice], [EndDate], [ExcludeSalesTax], [ExpenseBillRate], [ExpensePayRate], [ExpenseTypeID], [GCOnSite], [GCVerifyMethodID], [GCVerifyTimestamp], [GCVerifyUserName], [IgnoreAutoWCCPerDiemRate], [JobBeingManned], [JobNote], [NumberOfEmployees], [OCIPJob], [ParentProjectID], [ProjNote], [ProjOfficeNote], [ProjStartTime], [ProjStatusID], [ProjectEntryTimestamp], [ProjectEntryUserName], [ProjectGeneralContractorID], [ProjectID], [ProjectSort], [ProjectWCCID], [RateJob], [ShiftDifferential], [SiteForemanID], [SiteName], [SiteStateCityID], [SiteStreet], [SiteZip], [StartDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblProjectGeneralContractors] ([GeneralContractorID], [ProjectGeneralContractorID], [ProjectID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblProjectWeeks] ([AssignWeek], [AssignYear], [ProjectID], [ProjectWeekID], [WeekEndingDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCallNumbers] ([PullDownCallNumber], [PullDownCallNumberDesc], [PullDownCallNumberID], [PullDownCallNumberSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCellCarriers] ([PullDownCellCarrier], [PullDownCellCarrierAddress], [PullDownCellCarrierID], [PullDownCellCarrierMatch], [PullDownCellCarrierNotes], [PullDownCellCarrierSort], [PullDownCellCarrierUsePrefixOne]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownColors] ([PullDownColorForeColor], [PullDownColorHex], [PullDownColorID], [PullDownColorName], [PullDownColorSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownContractWith_PayrollCo] ([PullDownContractWith_PayrollCoCheckPaidTo], [PullDownContractWith_PayrollCoCity], [PullDownContractWith_PayrollCoColorID], [PullDownContractWith_PayrollCoEmail], [PullDownContractWith_PayrollCoFaxNum], [PullDownContractWith_PayrollCoID], [PullDownContractWith_PayrollCoInitials], [PullDownContractWith_PayrollCoName], [PullDownContractWith_PayrollCoPhone], [PullDownContractWith_PayrollCoSort], [PullDownContractWith_PayrollCoStateID], [PullDownContractWith_PayrollCoStreet], [PullDownContractWith_PayrollCoZip]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownContractWith_PayrollCoOnSite] ([PullDownContractWith_PayrollCoID], [PullDownContractWith_PayrollCoOnSiteID], [PullDownPayrollCoOnSiteID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCustPaymentStatus] ([PullDownCustPaymentStatus], [PullDownCustPaymentStatusID], [PullDownCustPaymentStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCustStatus] ([PulldownCustStatus], [PulldownCustStatusID], [PulldownCustStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCustomerContactTitles] ([PullDownCustomerContactTitle], [PullDownCustomerContactTitleID], [PullDownCustomerContactTitleSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCustomerTypes] ([PullDownCustomerType], [PullDownCustomerTypeDivisionID], [PullDownCustomerTypeID], [PullDownCustomerTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownDivisions] ([PullDownDivision], [PullDownDivisionActive], [PullDownDivisionID], [PullDownDivisionSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownEmailUsers] ([OfficeStaffID], [PullDownEmailUserActive], [PullDownEmailUserEmail], [PullDownEmailUserID], [PullDownEmailUserSort], [PullDownEmailUserType]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownEmployeeNoteTypes] ([PullDownEmployeeNoteType], [PullDownEmployeeNoteTypeID], [PullDownEmployeeNoteTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownEmployeeProfileTypes] ([PullDownEmployeeProfileType], [PullDownEmployeeProfileTypeActive], [PullDownEmployeeProfileTypeID], [PullDownEmployeeProfileTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownEmployeeReviewTypes] ([PullDownEmployeeReviewType], [PullDownEmployeeReviewTypeActive], [PullDownEmployeeReviewTypeID], [PullDownEmployeeReviewTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownEmployeeStatus] ([PullDownEmployeeStatus], [PullDownEmployeeStatusID], [PullDownEmployeeStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownExpenseTypes] ([PullDownExpenseType], [PullDownExpenseTypeActive], [PullDownExpenseTypeID], [PullDownExpenseTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownExperience] ([PullDownExperience], [PullDownExperienceID], [PullDownExperienceSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownGCVerifyMethods] ([PullDownGCVerifyMethod], [PullDownGCVerifyMethodID], [PullDownGCVerifyMethodSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownGeneralContractors] ([PullDownGeneralContractorID], [PullDownGeneralContractorName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownGrades] ([PullDownGrade], [PullDownGradeID], [PullDownGradeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownHealthInsurancePolicies] ([PullDownHealthInsurancePolicyContractWith_PayrollCoID], [PullDownHealthInsurancePolicyCostFamily], [PullDownHealthInsurancePolicyCostIndividual], [PullDownHealthInsurancePolicyCostIndividualAndChild], [PullDownHealthInsurancePolicyCostIndividualAndSpouse], [PullDownHealthInsurancePolicyDesc], [PullDownHealthInsurancePolicyID], [PullDownHealthInsurancePolicyLegalName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownInterviewNumbers] ([PullDownInterviewNumber], [PullDownInterviewNumberDesc], [PullDownInterviewNumberID], [PullDownInterviewNumberSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownJobApplicationStatus] ([PullDownJobApplicationStatus], [PullDownJobApplicationStatusDesc], [PullDownJobApplicationStatusID], [PullDownJobApplicationStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownLicenseTypes] ([PullDownLicenseType], [PullDownLicenseTypeActive], [PullDownLicenseTypeID], [PullDownLicenseTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownOSHA10Status] ([PullDownOSHA10Status], [PullDownOSHA10StatusDesc], [PullDownOSHA10StatusID], [PullDownOSHA10StatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownPayrollCoOnSite] ([PullDownPayrollCoOnSiteActive], [PullDownPayrollCoOnSiteColorID], [PullDownPayrollCoOnSiteID], [PullDownPayrollCoOnSiteInitials], [PullDownPayrollCoOnSiteName], [PullDownPayrollCoOnSiteSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownProjStatus] ([PullDownProjStatus], [PullDownProjStatusID], [PullDownProjStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownQualifications] ([PullDownQualification], [PullDownQualificationDivisionID], [PullDownQualificationID], [PullDownQualificationSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownReferralAgencies] ([PullDownReferralAgency], [PullDownReferralAgencyActive], [PullDownReferralAgencyCity], [PullDownReferralAgencyEmail], [PullDownReferralAgencyID], [PullDownReferralAgencyInvoiceNote], [PullDownReferralAgencyPhone], [PullDownReferralAgencyPositionAtCompany], [PullDownReferralAgencyPrintName], [PullDownReferralAgencySort], [PullDownReferralAgencyStateID], [PullDownReferralAgencyStreet], [PullDownReferralAgencyTextMsgAddress], [PullDownReferralAgencyZip]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownResearch] ([PullDownResearch], [PullDownResearchActive], [PullDownResearchAddress], [PullDownResearchDescription], [PullDownResearchID], [PullDownResearchObjectName], [PullDownResearchSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownS2] ([PullDownS2], [PullDownS2Active], [PullDownS2ID], [PullDownS2Sort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownSalesStatus] ([PullDownSalesStatus], [PullDownSalesStatusID], [PullDownSalesStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownSalesman] ([OfficeStaffID], [PullDownSalesmanActive], [PullDownSalesmanCell], [PullDownSalesmanEmail], [PullDownSalesmanFName], [PullDownSalesmanID], [PullDownSalesmanLName], [PullDownSalesmanSeeCustomersID], [PullDownSalesmanSort], [PullDownSalesmanTextMsgAddress], [PullDownSalesmanTitle]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownSalesmanSeeOtherSalesmen] ([PullDownSalesmanID], [PullDownSalesmanOtherID], [PullDownSalesmanSeeOtherSalesmenActive], [PullDownSalesmanSeeOtherSalesmenID], [PullDownSalesmanSeeOtherSalesmenSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownStateCities] ([City], [PullDownStateCityActive], [PullDownStateCityID], [PullDownStateCitySort], [StateID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownStates] ([PullDownState], [PullDownStateID], [PullDownStateName], [PullDownStateSalesTaxPercent], [PullDownStateSort], [PullDownStateWorkHoursFor1SickTimeHour]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownStatusFlag] ([PullDownStatusFlag], [PullDownStatusFlagDesc], [PullDownStatusFlagID], [PullDownStatusFlagNotifyText], [PullDownStatusFlagSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownTimeTexts] ([PullDownTimeText], [PullDownTimeTextDisplay], [PullDownTimeTextID], [PullDownTimeTextSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownTimes] ([PullDownTime], [PullDownTimeID], [PullDownTimeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownTrackingReports] ([PullDownTrackingReport], [PullDownTrackingReportActive], [PullDownTrackingReportDesc], [PullDownTrackingReportFunction], [PullDownTrackingReportID], [PullDownTrackingReportMenuID], [PullDownTrackingReportSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownTrade] ([PullDownTrade], [PullDownTradeDivisionID], [PullDownTradeID], [PullDownTradeSort], [PullDownTradeSwitch]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownWCC] ([PullDownWCC], [PullDownWCCActive], [PullDownWCCDesc], [PullDownWCCDivisionID], [PullDownWCCID], [PullDownWCCSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownYearsInTrade] ([PullDownYearsInTrade], [PullDownYearsInTradeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblReferralAgencyWeeks] ([ReferralAgencyID], [ReferralAgencyInvoiceEmail], [ReferralAgencyInvoiceNote], [ReferralAgencyInvoicePositionAtCompany], [ReferralAgencyInvoicePrintName], [ReferralAgencyInvoiceSentTimestamp], [ReferralAgencyInvoiceSentUserName], [ReferralAgencyWeekID], [WeekEndingDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblShortcuts] ([ObjectName], [ShortcutID], [ShortcutObjectName], [ShortcutObjectTitle], [ShortcutSort], [ShortcutType], [ShortcutViewType]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblTracking] ([AccumulatedReferral], [AccumulatedReferralEmployeeID], [AccumulatedReferralStartDate], [AgencyReferralRatePerHr], [AssignWeek], [AssignYear], [AssignmentTimestamp], [AssignmentUserName], [AutoTextTimestamp1], [AutoTextTimestamp2], [AutoTextUserName1], [AutoTextUserName2], [BillRate], [BillRateOT], [CalcProfitMargin], [CoExpHealthInsPerHr], [CoExpHolidaysPerHr], [CoExpOther3PerHr], [CoExpParkingPerHr], [CoExpSchoolingPerHr], [CoExpSpare1PerHr], [CoExpSpare2PerHr], [CoExpToolsPerHr], [CoExpTravelPerHr], [CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax], [CoExpVacationPerHr], [CostPerHrWithOhWccCode], [CostPerHrWithOhWccTracking], [CustPhone], [CustomerID], [DirVerified], [DirectionsSentEmail], [DirectionsSentText], [EmGrossPayroll], [EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax], [EmployeeID], [EmployeeReferralRatePerHr], [ExpenseType], [ExpenseTypeID], [FaceMeeting], [FriHours], [FriStatusFlagID], [Grade], [GradeChange], [HLinkTimesheet], [HLinkTimesheetCV], [HLinkTimesheetColor], [HLinkTimesheetColorCV], [HealthInsuranceDesc], [HoursNote], [InvoiceAmount], [JobApplicationStatusDesc], [JobBeingManned], [MonHours], [MonStatusFlagID], [OSHA10StatusDesc], [OTPayRate], [OvertimeHours], [PayRate], [PayrollChangeColor], [PayrollCoOnSiteColorID], [PayrollCoOnSiteID], [PayrollInfoSent], [Placeholder], [ProjectID], [ReferralAgencyID], [ReferrerEmployeeID], [RegularHours], [S2ID], [S2IDTimestamp], [S2IDUserName], [SatHours], [SatStatusFlagID], [Semus], [SendLiveCheckColor], [SickTime], [SiteStateID], [SmartPhone], [SunHours], [SunStatusFlagID], [TextVerified], [ThuHours], [ThuStatusFlagID], [TimeTextSummary], [TimeTextUserDate], [TotalBenAndReferralPerHr], [TotalBenCostsPerWeek], [TotalBenPerHr], [TotalHours], [TotalPayrollWccCode], [TotalPayrollWccTracking], [TotalReferralAndBenCostPerWeek], [TotalReferralCostPaidToAgent], [TrackMargin], [TrackMarginCostPerHr], [TrackingID], [TueHours], [TueStatusFlagID], [VerifySentTimestamp], [VerifySentUserName], [WCC], [WCCDesc], [WccCode], [WccCodeProfit], [WccCode_WccTracking], [WccTracking], [WccTrackingProfit], [WedHours], [WedStatusFlagID], [WeekEndingDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblWccRates] ([WCCID], [WccBaseNumber], [WccCoExpPerDiemPerHr], [WccContractWith_PayrollCoID], [WccEMAC], [WccFedUI], [WccMLSCost], [WccMLSMarkup], [WccMed], [WccNotes], [WccPenalty], [WccRate], [WccRate2015], [WccRate2016], [WccRate2017], [WccRate2018], [WccRate2019], [WccRate2020], [WccRate2021], [WccRate2022], [WccRate2023], [WccRate2024], [WccRate2025], [WccRateActive], [WccRateHide], [WccRateID], [WccRateType], [WccSS], [WccStateID], [WccStateRate], [WccStateUI]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblWccRatesAudit] ([AuditTimestamp], [AuditType], [AuditUserName], [WCCID], [WccBaseNumber], [WccCoExpPerDiemPerHr], [WccContractWith_PayrollCoID], [WccEMAC], [WccFedUI], [WccMLSCost], [WccMLSMarkup], [WccMed], [WccNotes], [WccPenalty], [WccRate], [WccRate2015], [WccRate2016], [WccRate2017], [WccRate2018], [WccRate2019], [WccRate2020], [WccRate2021], [WccRate2022], [WccRate2023], [WccRate2024], [WccRate2025], [WccRateActive], [WccRateHide], [WccRateID], [WccRateType], [WccRatesAuditID], [WccSS], [WccStateID], [WccStateRate], [WccStateUI]) TO [mclabor_web_readonly];
-- PENDING ITEMS - NOT AUTHORIZED. These lines are comments on purpose: nothing below can run. An item becomes a real statement
-- only after the owner's explicit approval of THAT item (docs/production/this-week-approval-list-round16.md).
-- [H1] GRANT SELECT ON dbo.[tblEmployeeImportFields] ([ControlHidden], [ControlName], [ControlRequired], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [EmployeeImportFieldID], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
-- [H2] GRANT SELECT ON dbo.[tblEmployeeImportNewAddressesFields] ([ControlHidden], [ControlName], [ControlRequired], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [EmployeeImportNewAddressesFieldID], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
-- [H3] GRANT SELECT ON dbo.[tblCustomerImportFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImportFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
-- [H4] GRANT SELECT ON dbo.[tblCustomerImport2CFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImport2CFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
-- [H5] GRANT SELECT ON dbo.[tblCustomerImport3CFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImport3CFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
-- [H6] GRANT SELECT ON dbo.[tblCustomerImport3CNewFields] ([ControlHidden], [ControlName], [ControlRequired], [CustomerImport3CNewFieldID], [DatabaseFieldDescription], [DatabaseFieldSort], [DefaultImportField], [FieldName], [ImportField], [MatchField], [TableName]) TO [mclabor_web_readonly];
-- [H7] GRANT SELECT ON dbo.[tblPullDownHowReferred] ([PullDownHowReferred], [PullDownHowReferredActive], [PullDownHowReferredID], [PullDownHowReferredSort]) TO [mclabor_web_readonly];
-- [H8] GRANT SELECT ON dbo.[tblPullDownWhereCustomerFound] ([PullDownWhereCustomerFound], [PullDownWhereCustomerFoundActive], [PullDownWhereCustomerFoundID], [PullDownWhereCustomerFoundSort]) TO [mclabor_web_readonly];
-- [I2] GRANT SELECT ON dbo.[tblEmployee] ([EmMobilePhoneTimestamp], [EmMobilePhoneUserName]) TO [mclabor_web_readonly];
-- [I3] GRANT SELECT ON dbo.[tblEmployeeB] ([EmployeeBCreate]) TO [mclabor_web_readonly];
-- [I4] GRANT SELECT ON dbo.[tblCustomer] ([Address], [MailCity], [MailState], [MailStateCityID], [MailStreet], [MailZip]) TO [mclabor_web_readonly];
-- [I5] GRANT SELECT ON dbo.[tblCustomer] ([AllowContractWith_PayrollCoID], [CustomerUserFlag1], [ImportNote], [LegalStatusID], [WhereCustomerFoundID]) TO [mclabor_web_readonly];
-- [I6] GRANT SELECT ON dbo.[tblCustomer] ([CustomerNoCommunication], [InternetSalesReadyID], [InternetSalesReadyTimestamp], [InternetSalesReadyUserName]) TO [mclabor_web_readonly];
-- [I8] GRANT SELECT ON dbo.[tblCustomer] ([CustomerLicenseExpDate], [CustomerLicenseIssueDate], [CustomerLinkedInProfile], [CustomerUserFlag8]) TO [mclabor_web_readonly];
-- [I9] GRANT SELECT ON dbo.[tblCustomerContacts] ([CustomerContactSort]) TO [mclabor_web_readonly];
-- [I11] GRANT SELECT ON dbo.[tblPullDownCustomerTypes] ([PullDownCustomerTypeContractWith_PayrollCoID]) TO [mclabor_web_readonly];
-- [J1] GRANT SELECT ON dbo.[tblPullDownStateCities] ([PullDownStateCityNotes], [PullDownStateCityValidated]) TO [mclabor_web_readonly];
-- [J2] GRANT SELECT ON dbo.[tblPullDownStates] ([PullDownStateValidated]) TO [mclabor_web_readonly];
GO

-- STEP 3b - explicit refusals. A DENY wins over any GRANT, including rights inherited later through a role, so this
--           role can never insert, update, delete, merge, alter, drop, create or execute anything in this database.
DENY INSERT, UPDATE, DELETE, EXECUTE, ALTER, REFERENCES, CREATE TABLE, CREATE VIEW, CREATE PROCEDURE, CREATE FUNCTION, CREATE SCHEMA, CREATE TYPE, ALTER ANY SCHEMA, ALTER ANY USER, ALTER ANY ROLE, TAKE OWNERSHIP, BACKUP DATABASE, BACKUP LOG ON DATABASE::[McLabor] TO [mclabor_web_readonly];
-- The sensitive columns are refused by name, so that even a future table-wide GRANT SELECT could not expose them:
DENY SELECT ON dbo.[tblEmployee] ([BankAccountActionID], [BankAccountNumber], [BankAccountTypeID], [BankName], [BankRoutingNumber], [Citizenship], [Dependents], [EmCountryOfBirth], [EmDOB], [EmI9Notes], [EmRaceID], [EmSex], [EmW4Notes], [I9Complete], [SSNum], [USCitizen]) TO [mclabor_web_readonly];
DENY SELECT ON dbo.[tblEmployeePayrollCoOnSite] ([EmployeePayrollCoOnSiteHealthInsuranceID], [EmployeePayrollCoOnSiteHealthInsuranceNotes]) TO [mclabor_web_readonly];
DENY SELECT ON dbo.[tblOfficeStaff] ([OfficeStaffPassword]) TO [mclabor_web_readonly];
GO

-- STEP 4 - check the result (read-only queries).
-- Expect 959 SELECT column permissions on 85 tables:
SELECT COUNT(*) AS select_column_permissions, COUNT(DISTINCT major_id) AS tables
FROM sys.database_permissions WHERE grantee_principal_id = DATABASE_PRINCIPAL_ID(N'mclabor_web_readonly') AND class = 1 AND state = 'G' AND permission_name = 'SELECT';
-- Expect 18 database-level DENYs and 19 column DENYs:
SELECT SUM(CASE WHEN class = 0 THEN 1 ELSE 0 END) AS database_denies, SUM(CASE WHEN class = 1 THEN 1 ELSE 0 END) AS column_denies
FROM sys.database_permissions WHERE grantee_principal_id = DATABASE_PRINCIPAL_ID(N'mclabor_web_readonly') AND state = 'D';
-- Expect 0 rows (the user must not be in any built-in role):
SELECT r.name AS unexpected_role FROM sys.database_role_members rm JOIN sys.database_principals r ON r.principal_id = rm.role_principal_id
WHERE rm.member_principal_id = DATABASE_PRINCIPAL_ID(N'mclabor_web_read') AND r.name <> N'mclabor_web_readonly';
GO

SET NOEXEC OFF;
GO

-- TO UNDO EVERYTHING:
-- USE [McLabor]; DROP USER [mclabor_web_read]; DROP ROLE [mclabor_web_readonly];
-- USE [master];  DROP LOGIN [mclabor_web_read];
