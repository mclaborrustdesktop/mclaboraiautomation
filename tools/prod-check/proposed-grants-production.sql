-- PROPOSAL ONLY for the LIVE server. Nothing in this file has been run. Needs: the owner's approval for this exact step, the
-- live database confirmed (docs/production/15), a restore-tested backup, and a sysadmin on the live server. No downtime: it creates one
-- login, one user, one role, 416 column permissions and the explicit refusals; it changes no data, no setting and no existing permission.
-- For whoever administers the McLabor SQL Server (a sysadmin), in SQL Server Management Studio.
--
-- What it does: creates ONE login that can only read approved columns of the McLabor database.
--   41 tables, 416 columns, read access only. It cannot change, add or remove anything,
--   cannot run stored procedures, and cannot see any other table or database.
--   STEP 3b adds explicit DENYs so that no later GRANT or role membership can ever give it a write right.
-- What it does not do: it creates no tables, changes no data, and changes no server setting.
--   This server already allows SQL logins (mixed mode), so no restart is needed.
-- Never readable by this login: tblEmployee: BankAccountActionID, BankAccountNumber, BankAccountTypeID, BankName, BankRoutingNumber, Citizenship, Dependents, EmCountryOfBirth, EmDOB, EmI9Notes, EmRaceID, EmSex, EmW4Notes, I9Complete, SSNum, USCitizen; tblOfficeStaff: OfficeStaffPassword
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
GRANT SELECT ON dbo.[tblCustomer] ([BillRateOTMultiplier], [City], [CollectionsNote], [ContractDate], [ContractOnFile], [CreditLimit], [CustBusName], [CustContractWith_PayrollCoID], [CustEmail], [CustEntryTimestamp], [CustEntryUserName], [CustFaxNum], [CustStatusID], [CustWebSiteHLink], [CustomerDescription], [CustomerID], [CustomerLicenseNumber], [CustomerNote], [CustomerTypeID], [EmployeeSize], [FutureCall], [FutureSales], [GLxDate], [GLxDateAMP], [GLxDateHDE], [GLxDateHSG], [GLxDateIPG], [GLxDateISG], [GLxDateMLS], [GLxDateT_R], [Industry], [InvoiceNote], [LaborRateAFrom], [LaborRateATo], [LaborRateBFrom], [LaborRateBTo], [OnHold], [Phone], [RevenuePerYear], [SalesStatusID], [SalesmanID], [State], [StateCityID], [Street], [WCxDate], [WCxDateAMP], [WCxDateHDE], [WCxDateHSG], [WCxDateIPG], [WCxDateISG], [WCxDateMLS], [WCxDateT_R], [Zip]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerContacts] ([CustomerContactCell], [CustomerContactEmail], [CustomerContactFName], [CustomerContactID], [CustomerContactLName], [CustomerContactNotes], [CustomerContactOfficePhone], [CustomerContactPriority], [CustomerContactTimestamp], [CustomerContactTitleID], [CustomerContactUserName], [CustomerID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblCustomerNotes] ([CustomerID], [CustomerNote], [CustomerNoteActive], [CustomerNoteID], [CustomerNoteTimestamp], [CustomerNoteUserName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployee] ([BaseSalary], [CallNumberID], [EmAdminNotes], [EmApplComplete], [EmCity], [EmContractWith_PayrollCoID], [EmEmail], [EmEmployeeStatusID], [EmEntryTimestamp], [EmEntryUserName], [EmExperienceID], [EmFirstName], [EmHomePhone], [EmHowReferredID], [EmLastName], [EmLicenseDateExpires], [EmLicenseNum], [EmLicensedIn], [EmMiddle], [EmMobilePhone], [EmQualificationID], [EmReferredBy], [EmSalesNotes], [EmState], [EmStateCityID], [EmStreet], [EmTradeID], [EmUseTextA], [EmZip], [EmployeeDuplicate], [EmployeeFutureCall], [EmployeeID], [EmployeeNoCommunication], [InterviewNumberID], [JobApplComplete], [OSHA10], [PostEmployeeAsAvailable], [Recruiter], [ReferrerEmployeeID], [SubTrade1ID], [SubTrade2ID], [TextMsgAddress], [YearsInTradeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeB] ([EmMobilePhone2], [EmMobilePhone3], [EmMobilePhone4], [EmployeeID], [TextMsgAddress2], [TextMsgAddress3], [TextMsgAddress4], [WillTravel]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeContactHistory] ([EmployeeContactHistoryActionTypeID], [EmployeeContactHistoryContactID], [EmployeeContactHistoryFutureCallDays], [EmployeeContactHistoryID], [EmployeeContactHistoryNote], [EmployeeContactHistoryTimestamp], [EmployeeContactHistoryUserName], [EmployeeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeContacts] ([EmployeeContactCell], [EmployeeContactEmail], [EmployeeContactEmergency], [EmployeeContactFName], [EmployeeContactID], [EmployeeContactLName], [EmployeeContactPhone], [EmployeeContactRelationship], [EmployeeContactTextMsgAddress], [EmployeeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeLicenses] ([EmployeeID], [EmployeeLicenseCopyOnFile], [EmployeeLicenseExpDate], [EmployeeLicenseID], [EmployeeLicenseNotes], [EmployeeLicenseNumber], [EmployeeLicenseStateID], [EmployeeLicenseTradeID], [EmployeeLicenseTypeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeeNotes] ([EmployeeID], [EmployeeNote], [EmployeeNoteCustomerID], [EmployeeNoteID], [EmployeeNoteTimestamp], [EmployeeNoteTypeID], [EmployeeNoteUserName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblEmployeePayrollCoOnSite] ([EmployeeID], [EmployeePayrollCoOnSiteHealthInsuranceID], [EmployeePayrollCoOnSiteID], [EmployeePayrollCoOnSiteJobApplicationStatusID], [PayrollCoOnSiteID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblFeature] ([ControlName], [FeatureActive], [FeatureDescription], [FeatureID], [FeatureSort], [FeatureTitle], [ObjectName]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblOfficeStaff] ([Initials], [OfficeStaffActive], [OfficeStaffCanDelete], [OfficeStaffEmail], [OfficeStaffEmployeeResearch], [OfficeStaffFirstName], [OfficeStaffFullName], [OfficeStaffHideHours], [OfficeStaffID], [OfficeStaffLastName], [OfficeStaffTitle], [OfficeStaffTrackingReportEmailReceive], [Profile]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblOfficeStaffActivity] ([OfficeStaffActivityID], [OfficeStaffActivityObjectID], [OfficeStaffActivityObjectName], [OfficeStaffActivityTimestampStart], [OfficeStaffID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblOfficeStaffPermission] ([FeatureID], [OfficeStaffID], [OfficeStaffPermissionID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblProject] ([ARateQty], [BRateQty], [CRateQty], [ContractAmount], [ContractBalanceOwed], [ContractTotalPayments], [CustomerContact], [CustomerEmail], [CustomerID], [CustomerPhone], [EndDate], [GCOnSite], [JobBeingManned], [JobNote], [NumberOfEmployees], [OCIPJob], [ParentProjectID], [ProjNote], [ProjOfficeNote], [ProjStartTime], [ProjStatusID], [ProjectEntryTimestamp], [ProjectEntryUserName], [ProjectID], [ProjectWCCID], [RateJob], [ShiftDifferential], [SiteName], [SiteStateCityID], [SiteStreet], [SiteZip], [StartDate]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCallNumbers] ([PullDownCallNumber], [PullDownCallNumberDesc], [PullDownCallNumberID], [PullDownCallNumberSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownContractWith_PayrollCo] ([PullDownContractWith_PayrollCoID], [PullDownContractWith_PayrollCoInitials], [PullDownContractWith_PayrollCoName], [PullDownContractWith_PayrollCoSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCustStatus] ([PulldownCustStatus], [PulldownCustStatusID], [PulldownCustStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCustomerContactTitles] ([PullDownCustomerContactTitle], [PullDownCustomerContactTitleID], [PullDownCustomerContactTitleSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownCustomerTypes] ([PullDownCustomerType], [PullDownCustomerTypeDivisionID], [PullDownCustomerTypeID], [PullDownCustomerTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownDivisions] ([PullDownDivision], [PullDownDivisionActive], [PullDownDivisionID], [PullDownDivisionSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownEmployeeNoteTypes] ([PullDownEmployeeNoteType], [PullDownEmployeeNoteTypeID], [PullDownEmployeeNoteTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownEmployeeStatus] ([PullDownEmployeeStatus], [PullDownEmployeeStatusID], [PullDownEmployeeStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownExperience] ([PullDownExperience], [PullDownExperienceID], [PullDownExperienceSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownInterviewNumbers] ([PullDownInterviewNumber], [PullDownInterviewNumberDesc], [PullDownInterviewNumberID], [PullDownInterviewNumberSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownJobApplicationStatus] ([PullDownJobApplicationStatus], [PullDownJobApplicationStatusDesc], [PullDownJobApplicationStatusID], [PullDownJobApplicationStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownLicenseTypes] ([PullDownLicenseType], [PullDownLicenseTypeActive], [PullDownLicenseTypeID], [PullDownLicenseTypeSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownPayrollCoOnSite] ([PullDownPayrollCoOnSiteActive], [PullDownPayrollCoOnSiteID], [PullDownPayrollCoOnSiteInitials], [PullDownPayrollCoOnSiteName], [PullDownPayrollCoOnSiteSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownProjStatus] ([PullDownProjStatus], [PullDownProjStatusID], [PullDownProjStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownQualifications] ([PullDownQualification], [PullDownQualificationDivisionID], [PullDownQualificationID], [PullDownQualificationSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownReferralAgencies] ([PullDownReferralAgency], [PullDownReferralAgencyActive], [PullDownReferralAgencyID], [PullDownReferralAgencySort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownS2] ([PullDownS2], [PullDownS2Active], [PullDownS2ID], [PullDownS2Sort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownSalesStatus] ([PullDownSalesStatus], [PullDownSalesStatusID], [PullDownSalesStatusSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownSalesman] ([OfficeStaffID], [PullDownSalesmanActive], [PullDownSalesmanCell], [PullDownSalesmanEmail], [PullDownSalesmanFName], [PullDownSalesmanID], [PullDownSalesmanLName], [PullDownSalesmanSort], [PullDownSalesmanTitle]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownStateCities] ([City], [PullDownStateCityActive], [PullDownStateCityID], [PullDownStateCitySort], [StateID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownStates] ([PullDownState], [PullDownStateID], [PullDownStateName], [PullDownStateSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownStatusFlag] ([PullDownStatusFlag], [PullDownStatusFlagDesc], [PullDownStatusFlagID], [PullDownStatusFlagSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownTrade] ([PullDownTrade], [PullDownTradeDivisionID], [PullDownTradeID], [PullDownTradeSort], [PullDownTradeSwitch]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownWCC] ([PullDownWCC], [PullDownWCCActive], [PullDownWCCDesc], [PullDownWCCDivisionID], [PullDownWCCID], [PullDownWCCSort]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblPullDownYearsInTrade] ([PullDownYearsInTrade], [PullDownYearsInTradeID]) TO [mclabor_web_readonly];
GRANT SELECT ON dbo.[tblTracking] ([AccumulatedReferral], [AccumulatedReferralEmployeeID], [AccumulatedReferralStartDate], [AgencyReferralRatePerHr], [AssignWeek], [AssignYear], [AssignmentTimestamp], [AssignmentUserName], [AutoTextTimestamp1], [AutoTextTimestamp2], [AutoTextUserName1], [AutoTextUserName2], [BillRate], [BillRateOT], [CalcProfitMargin], [CoExpHealthInsPerHr], [CoExpHolidaysPerHr], [CoExpParkingPerHr], [CoExpSchoolingPerHr], [CoExpSpare1PerHr], [CoExpSpare2PerHr], [CoExpToolsPerHr], [CoExpTravelPerHr], [CoExpVacationPerHr], [CostPerHrWithOhWccCode], [CostPerHrWithOhWccTracking], [CustomerID], [DirVerified], [DirectionsSentEmail], [DirectionsSentText], [EmGrossPayroll], [EmployeeID], [EmployeeReferralRatePerHr], [ExpenseType], [FriHours], [FriStatusFlagID], [Grade], [GradeChange], [HealthInsuranceDesc], [HoursNote], [InvoiceAmount], [JobApplicationStatusDesc], [MonHours], [MonStatusFlagID], [OSHA10StatusDesc], [OTPayRate], [OvertimeHours], [PayRate], [PayrollCoOnSiteID], [PayrollInfoSent], [Placeholder], [ProjectID], [ReferralAgencyID], [ReferrerEmployeeID], [RegularHours], [S2ID], [S2IDTimestamp], [S2IDUserName], [SatHours], [SatStatusFlagID], [Semus], [SickTime], [SmartPhone], [SunHours], [SunStatusFlagID], [TextVerified], [ThuHours], [ThuStatusFlagID], [TimeTextSummary], [TimeTextUserDate], [TotalBenAndReferralPerHr], [TotalBenCostsPerWeek], [TotalBenPerHr], [TotalHours], [TotalPayrollWccCode], [TotalPayrollWccTracking], [TotalReferralAndBenCostPerWeek], [TotalReferralCostPaidToAgent], [TrackMargin], [TrackMarginCostPerHr], [TrackingID], [TueHours], [TueStatusFlagID], [VerifySentTimestamp], [VerifySentUserName], [WCC], [WCCDesc], [WccCode], [WccCodeProfit], [WccTracking], [WccTrackingProfit], [WedHours], [WedStatusFlagID], [WeekEndingDate]) TO [mclabor_web_readonly];
GO

-- STEP 3b - explicit refusals. A DENY wins over any GRANT, including rights inherited later through a role, so this
--           role can never insert, update, delete, merge, alter, drop, create or execute anything in this database.
DENY INSERT, UPDATE, DELETE, EXECUTE, ALTER, REFERENCES, CREATE TABLE, CREATE VIEW, CREATE PROCEDURE, CREATE FUNCTION, CREATE SCHEMA, CREATE TYPE, ALTER ANY SCHEMA, ALTER ANY USER, ALTER ANY ROLE, TAKE OWNERSHIP, BACKUP DATABASE, BACKUP LOG ON DATABASE::[McLabor] TO [mclabor_web_readonly];
-- The sensitive columns are refused by name, so that even a future table-wide GRANT SELECT could not expose them:
DENY SELECT ON dbo.[tblEmployee] ([BankAccountActionID], [BankAccountNumber], [BankAccountTypeID], [BankName], [BankRoutingNumber], [Citizenship], [Dependents], [EmCountryOfBirth], [EmDOB], [EmI9Notes], [EmRaceID], [EmSex], [EmW4Notes], [I9Complete], [SSNum], [USCitizen]) TO [mclabor_web_readonly];
DENY SELECT ON dbo.[tblOfficeStaff] ([OfficeStaffPassword]) TO [mclabor_web_readonly];
GO

-- STEP 4 - check the result (read-only queries).
-- Expect 416 SELECT column permissions on 41 tables:
SELECT COUNT(*) AS select_column_permissions, COUNT(DISTINCT major_id) AS tables
FROM sys.database_permissions WHERE grantee_principal_id = DATABASE_PRINCIPAL_ID(N'mclabor_web_readonly') AND class = 1 AND state = 'G' AND permission_name = 'SELECT';
-- Expect 18 database-level DENYs and 17 column DENYs:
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
