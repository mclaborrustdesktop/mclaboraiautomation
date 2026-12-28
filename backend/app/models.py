"""ORM models.

These mirror the subset of the MC Labor SQL Server schema (see
docs/schema-notes.md) that the web application needs.  Table and column
names are kept identical to production so the app can later be pointed at
the real database.  Only the columns the UI uses are declared; SQLAlchemy
ignores the extra production columns.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, literal_column, select, table
from sqlalchemy import column as sa_column
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from .config import settings
from .database import Base

# The production schema stores a few values the demo keeps as plain columns somewhere else
# (see docs/schema - checked by `python -m app.production schema`).  In the production shape (SQL Server, or the
# PostgreSQL database built from the same structure) those attributes become SQL expressions over the real tables;
# writes to them are mapped back by derived.py.
_PRODUCTION = settings.production_shape
_tblEmployeeB = table("tblEmployeeB", sa_column("EmployeeBID"), sa_column("EmployeeID"), sa_column("WillTravel"),
                      # the extra cell numbers and their text gateways (the Access Text All #)
                      sa_column("EmMobilePhone2"), sa_column("TextMsgAddress2"),
                      sa_column("EmMobilePhone3"), sa_column("TextMsgAddress3"),
                      sa_column("EmMobilePhone4"), sa_column("TextMsgAddress4"),
                      # the employee's current S2 (cboS2ID_AfterUpdate writes these)
                      sa_column("S2ID"), sa_column("S2IDUserName"), sa_column("S2IDTimestamp"),
                      # placeholder employees (frmEmployeeAssignmentSearch) and the user flags (On Site report)
                      sa_column("Placeholder"), sa_column("EmployeeUserFlag1"), sa_column("EmployeeUserFlag2"),
                      sa_column("EmployeeUserFlag3"), sa_column("EmployeeUserFlag4"))
_tblYearsInTrade = table("tblPullDownYearsInTrade", sa_column("PullDownYearsInTradeID"), sa_column("PullDownYearsInTrade"))
# the leading number of a years-in-trade label ("5 years", "25+ years"), per database engine
_YEARS_FROM_LABEL = (
    "NULLIF(substring(yit.\"PullDownYearsInTrade\" from '^[0-9]+'), '')::int" if settings.is_postgres
    else "TRY_CAST(LEFT(yit.PullDownYearsInTrade, PATINDEX('%[^0-9]%', yit.PullDownYearsInTrade + 'x') - 1) AS int)" if settings.is_sql_server
    else "CAST(yit.PullDownYearsInTrade AS int)"  # SQLite (synthetic production-shape file): CAST reads the leading digits
)


def now() -> datetime:
    return datetime.utcnow()


# --------------------------------------------------------------------------
# Lookup ("PullDown") tables
# --------------------------------------------------------------------------
class PullDownDivision(Base):
    __tablename__ = "tblPullDownDivisions"
    PullDownDivisionID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownDivision: Mapped[str] = mapped_column(String(100))
    PullDownDivisionSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownDivisionActive: Mapped[bool] = mapped_column(Boolean, default=True)


class PullDownTrade(Base):
    __tablename__ = "tblPullDownTrade"
    PullDownTradeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownTrade: Mapped[str] = mapped_column(String(100))
    PullDownTradeSwitch: Mapped[str | None] = mapped_column(String(20))
    PullDownTradeSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownTradeDivisionID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownDivisions.PullDownDivisionID"))


class PullDownState(Base):
    __tablename__ = "tblPullDownStates"
    PullDownStateID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownState: Mapped[str] = mapped_column(String(2))
    PullDownStateName: Mapped[str] = mapped_column(String(50))
    PullDownStateSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownStateWorkHoursFor1SickTimeHour: Mapped[int | None] = mapped_column(Integer)  # sick-time accrual (DoCalculations)
    PullDownStateSalesTaxPercent: Mapped[float | None] = mapped_column(Float)  # qrySalesTaxByProject (invoices)
    PullDownStateValidated = None if _PRODUCTION else mapped_column(Boolean)   # round 17 PENDING: frmCityAndState State list's Valid column   # PENDING approval: not mapped on real data


class PullDownStateCity(Base):
    __tablename__ = "tblPullDownStateCities"
    PullDownStateCityID: Mapped[int] = mapped_column(Integer, primary_key=True)
    StateID: Mapped[int] = mapped_column(ForeignKey("tblPullDownStates.PullDownStateID"))
    City: Mapped[str] = mapped_column(String(100))
    PullDownStateCitySort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownStateCityActive: Mapped[bool] = mapped_column(Boolean, default=True)
    # round 17 (PENDING approval): frmCityAndState's Valid column and Request City Validation
    PullDownStateCityValidated = None if _PRODUCTION else mapped_column(Boolean)   # PENDING approval: not mapped on real data
    PullDownStateCityNotes = None if _PRODUCTION else mapped_column(Text)   # PENDING approval: not mapped on real data
    state: Mapped[PullDownState] = relationship()


class PullDownEmployeeStatus(Base):
    __tablename__ = "tblPullDownEmployeeStatus"
    PullDownEmployeeStatusID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownEmployeeStatus: Mapped[str] = mapped_column(String(50))
    PullDownEmployeeStatusSort: Mapped[int] = mapped_column(Integer, default=0)


class PullDownQualification(Base):
    __tablename__ = "tblPullDownQualifications"
    PullDownQualificationID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownQualification: Mapped[str] = mapped_column(String(100))
    PullDownQualificationSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownQualificationDivisionID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownDivisions.PullDownDivisionID"))


class PullDownExperience(Base):
    __tablename__ = "tblPullDownExperience"
    PullDownExperienceID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownExperience: Mapped[str] = mapped_column(String(50))
    PullDownExperienceSort: Mapped[int] = mapped_column(Integer, default=0)


class PullDownLicenseType(Base):
    __tablename__ = "tblPullDownLicenseTypes"
    PullDownLicenseTypeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownLicenseType: Mapped[str] = mapped_column(String(100))
    PullDownLicenseTypeSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownLicenseTypeActive: Mapped[bool] = mapped_column(Boolean, default=True)


class PullDownCustStatus(Base):
    __tablename__ = "tblPullDownCustStatus"
    PulldownCustStatusID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PulldownCustStatus: Mapped[str] = mapped_column(String(50))
    PulldownCustStatusSort: Mapped[int] = mapped_column(Integer, default=0)


class PullDownCustomerType(Base):
    __tablename__ = "tblPullDownCustomerTypes"
    PullDownCustomerTypeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownCustomerType: Mapped[str] = mapped_column(String(100))
    PullDownCustomerTypeSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownCustomerTypeDivisionID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownDivisions.PullDownDivisionID"))
    PullDownCustomerTypeContractWith_PayrollCoID = None if _PRODUCTION else mapped_column(Integer)   # round 16 PENDING: Allow Contract With default   # PENDING approval: not mapped on real data


class PullDownSalesStatus(Base):
    __tablename__ = "tblPullDownSalesStatus"
    PullDownSalesStatusID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownSalesStatus: Mapped[str] = mapped_column(String(50))
    PullDownSalesStatusSort: Mapped[int] = mapped_column(Integer, default=0)


class PullDownProjStatus(Base):
    __tablename__ = "tblPullDownProjStatus"
    PullDownProjStatusID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownProjStatus: Mapped[str] = mapped_column(String(50))
    PullDownProjStatusSort: Mapped[int] = mapped_column(Integer, default=0)


class PullDownWCC(Base):
    __tablename__ = "tblPullDownWCC"
    PullDownWCCID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownWCC: Mapped[str] = mapped_column(String(20))
    PullDownWCCDesc: Mapped[str] = mapped_column(String(200))
    PullDownWCCSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownWCCActive: Mapped[bool] = mapped_column(Boolean, default=True)
    PullDownWCCDivisionID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownDivisions.PullDownDivisionID"))


class PullDownContractWithPayrollCo(Base):
    __tablename__ = "tblPullDownContractWith_PayrollCo"
    PullDownContractWith_PayrollCoID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownContractWith_PayrollCoName: Mapped[str] = mapped_column(String(100))
    PullDownContractWith_PayrollCoInitials: Mapped[str] = mapped_column(String(10))
    PullDownContractWith_PayrollCoSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownContractWith_PayrollCoColorID: Mapped[int | None] = mapped_column(Integer)
    # the invoice / schedule / timesheet letterhead (rptInvoice, rptManpowerSchedule, rptTimesheet)
    PullDownContractWith_PayrollCoStreet: Mapped[str | None] = mapped_column(String(120))
    PullDownContractWith_PayrollCoCity: Mapped[str | None] = mapped_column(String(60))
    PullDownContractWith_PayrollCoStateID: Mapped[int | None] = mapped_column(Integer)
    PullDownContractWith_PayrollCoZip: Mapped[str | None] = mapped_column(String(12))
    PullDownContractWith_PayrollCoPhone: Mapped[str | None] = mapped_column(String(30))
    PullDownContractWith_PayrollCoFaxNum: Mapped[str | None] = mapped_column(String(30))
    PullDownContractWith_PayrollCoEmail: Mapped[str | None] = mapped_column(String(120))
    PullDownContractWith_PayrollCoCheckPaidTo: Mapped[str | None] = mapped_column(String(120))


class PullDownPayrollCoOnSite(Base):
    __tablename__ = "tblPullDownPayrollCoOnSite"
    PullDownPayrollCoOnSiteID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownPayrollCoOnSiteName: Mapped[str] = mapped_column(String(100))
    PullDownPayrollCoOnSiteInitials: Mapped[str] = mapped_column(String(10))
    PullDownPayrollCoOnSiteSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownPayrollCoOnSiteActive: Mapped[bool] = mapped_column(Boolean, default=True)
    PullDownPayrollCoOnSiteColorID: Mapped[int | None] = mapped_column(Integer)


class PullDownS2(Base):
    __tablename__ = "tblPullDownS2"
    PullDownS2ID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownS2: Mapped[str | None] = mapped_column(String(50))
    PullDownS2Sort: Mapped[int | None] = mapped_column(Integer)
    PullDownS2Active: Mapped[bool | None] = mapped_column(Boolean)


class HelpTopic(Base):
    """tblHelpTopics - frmHelpTopics (OpenHelpTopics): the help topics per screen; HelpTopicText is Access rich text (HTML)."""

    __tablename__ = "tblHelpTopics"
    HelpTopicID: Mapped[int] = mapped_column(Integer, primary_key=True)
    HelpTopicObjectName: Mapped[str | None] = mapped_column(String(255))
    HelpTopicTitle: Mapped[str | None] = mapped_column(String(255))
    HelpTopicText: Mapped[str | None] = mapped_column(Text)
    HelpTopicSort: Mapped[int | None] = mapped_column(Integer)
    HelpTopicStepByStepPath: Mapped[str | None] = mapped_column(Text)
    HelpTopicAdmin: Mapped[bool | None] = mapped_column(Boolean)


class Shortcut(Base):
    """tblShortcuts - the per-screen shortcut list (frmShortcuts, OpenShortcutsForm / OpenShortcut)."""

    __tablename__ = "tblShortcuts"
    ShortcutID: Mapped[int] = mapped_column(Integer, primary_key=True)
    ObjectName: Mapped[str | None] = mapped_column(String(255))
    ShortcutObjectName: Mapped[str | None] = mapped_column(String(255))
    ShortcutObjectTitle: Mapped[str | None] = mapped_column(String(255))
    ShortcutType: Mapped[str | None] = mapped_column(String(255))
    ShortcutViewType: Mapped[int | None] = mapped_column(Integer)
    ShortcutSort: Mapped[int | None] = mapped_column(Integer)


class ConcurrentOfficeStaff(Base):
    """tblConcurrentOfficeStaff - who has which customer / week open (basConcurrentOfficeStaff_Tracking, form name
    'frmTrackingEdit'): the This Week header's "Users: ..." / "No other users" (txtConcurrentOfficeStaff)."""

    __tablename__ = "tblConcurrentOfficeStaff"
    ConcurrentOfficeStaffID: Mapped[int] = mapped_column(Integer, primary_key=True)
    ConcurrentOfficeStaffFormName: Mapped[str | None] = mapped_column(String(255))
    OfficeStaffID: Mapped[int | None] = mapped_column(Integer)
    Initials: Mapped[str | None] = mapped_column(String(255))
    CustomerID: Mapped[int | None] = mapped_column(Integer)
    WeekEndingDate: Mapped[datetime | None] = mapped_column(DateTime)


class PullDownTrackingReport(Base):
    """tblPullDownTrackingReports - the items of the This Week menu combos (MenuID 2 Admin, 3 Job Application, 5 Reports,
    6 Search, 8 Reports 2); PullDownTrackingReportFunction is the expression Access evaluates for items without a Case."""

    __tablename__ = "tblPullDownTrackingReports"
    PullDownTrackingReportID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownTrackingReportMenuID: Mapped[int | None] = mapped_column(Integer)
    PullDownTrackingReport: Mapped[str | None] = mapped_column(String(255))
    PullDownTrackingReportDesc: Mapped[str | None] = mapped_column(String(255))
    PullDownTrackingReportFunction: Mapped[str | None] = mapped_column(String(255))
    PullDownTrackingReportSort: Mapped[int | None] = mapped_column(Integer)
    PullDownTrackingReportActive: Mapped[bool | None] = mapped_column(Boolean)


class PullDownCellCarrier(Base):
    """tblPullDownCellCarriers - the e-mail-to-text gateway per carrier (BuildTextMsgAddress: digits & "@" & address,
    "1" prefix when PullDownCellCarrierUsePrefixOne)."""

    __tablename__ = "tblPullDownCellCarriers"
    PullDownCellCarrierID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownCellCarrier: Mapped[str | None] = mapped_column(String(100))
    PullDownCellCarrierMatch: Mapped[str | None] = mapped_column(String(100))
    PullDownCellCarrierAddress: Mapped[str | None] = mapped_column(String(100))
    PullDownCellCarrierUsePrefixOne: Mapped[bool | None] = mapped_column(Boolean)
    PullDownCellCarrierNotes: Mapped[str | None] = mapped_column(Text)
    PullDownCellCarrierSort: Mapped[int | None] = mapped_column(Integer)


class PullDownReferralAgency(Base):
    __tablename__ = "tblPullDownReferralAgencies"
    PullDownReferralAgencyID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownReferralAgency: Mapped[str | None] = mapped_column(String(120))
    PullDownReferralAgencySort: Mapped[int | None] = mapped_column(Integer)
    PullDownReferralAgencyActive: Mapped[bool | None] = mapped_column(Boolean)
    # the This Week Referral Agencies tab (qryTrackingEditReferralAgencies_Append, Send as Text / Text Directions)
    PullDownReferralAgencyEmail: Mapped[str | None] = mapped_column(String(255))
    PullDownReferralAgencyTextMsgAddress: Mapped[str | None] = mapped_column(String(255))
    # the Referral Agency Invoices Sent screen and rptReferralAgencyInvoice (PullDownReferralAgencyBankName stays excluded)
    PullDownReferralAgencyStreet: Mapped[str | None] = mapped_column(String(255))
    PullDownReferralAgencyCity: Mapped[str | None] = mapped_column(String(255))
    PullDownReferralAgencyStateID: Mapped[int | None] = mapped_column(Integer)
    PullDownReferralAgencyZip: Mapped[str | None] = mapped_column(String(255))
    PullDownReferralAgencyPhone: Mapped[str | None] = mapped_column(String(255))
    PullDownReferralAgencyPrintName: Mapped[str | None] = mapped_column(String(255))
    PullDownReferralAgencyPositionAtCompany: Mapped[str | None] = mapped_column(String(255))
    PullDownReferralAgencyInvoiceNote: Mapped[str | None] = mapped_column(Text)


class PullDownSalesmanSeeOtherSalesman(Base):
    """tblPullDownSalesmanSeeOtherSalesmen - the other salesmen whose customers a salesman also sees (FillOfficeStaffSalesman)."""

    __tablename__ = "tblPullDownSalesmanSeeOtherSalesmen"
    PullDownSalesmanSeeOtherSalesmenID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownSalesmanID: Mapped[int | None] = mapped_column(Integer)
    PullDownSalesmanOtherID: Mapped[int | None] = mapped_column(Integer)
    PullDownSalesmanSeeOtherSalesmenSort: Mapped[int | None] = mapped_column(Integer)
    PullDownSalesmanSeeOtherSalesmenActive: Mapped[bool | None] = mapped_column(Boolean)


class PullDownHealthInsurancePolicy(Base):
    """tblPullDownHealthInsurancePolicies - the company's health-plan price list (no employee data). Read by
    frmHealthInsuranceCalculator (Office Staff Notes, txtHealthN double-click)."""

    __tablename__ = "tblPullDownHealthInsurancePolicies"
    PullDownHealthInsurancePolicyID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownHealthInsurancePolicyContractWith_PayrollCoID: Mapped[int | None] = mapped_column(Integer)
    PullDownHealthInsurancePolicyDesc: Mapped[str | None] = mapped_column(String(255))
    PullDownHealthInsurancePolicyLegalName: Mapped[str | None] = mapped_column(String(255))
    PullDownHealthInsurancePolicyCostFamily: Mapped[float | None] = mapped_column(Numeric(19, 4))
    PullDownHealthInsurancePolicyCostIndividual: Mapped[float | None] = mapped_column(Numeric(19, 4))
    PullDownHealthInsurancePolicyCostIndividualAndSpouse: Mapped[float | None] = mapped_column(Numeric(19, 4))
    PullDownHealthInsurancePolicyCostIndividualAndChild: Mapped[float | None] = mapped_column(Numeric(19, 4))


class EmailTemplate(Base):
    """tblEmailTemplates - the Email/Text/Letter/Postcard templates (frmEmailTemplates, This Week S Admin > Email/Text Templates)."""

    __tablename__ = "tblEmailTemplates"
    EmailTemplateID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmailTemplateType: Mapped[str | None] = mapped_column(String(255))
    EmailTemplateSendType: Mapped[str | None] = mapped_column(String(255))
    EmailTemplate: Mapped[str | None] = mapped_column(String(255))
    EmailTemplateQuery: Mapped[str | None] = mapped_column(String(255))
    EmailTemplateAddresses: Mapped[str | None] = mapped_column(Text)
    EmailTemplateAddressesCc: Mapped[str | None] = mapped_column(Text)
    EmailTemplateAddressesBcc: Mapped[str | None] = mapped_column(Text)
    EmailTemplateSubject: Mapped[str | None] = mapped_column(String(255))
    EmailTemplateBody: Mapped[str | None] = mapped_column(Text)
    EmailTemplateViewEmail: Mapped[bool | None] = mapped_column(Boolean)
    EmailTemplateFutureCallDays: Mapped[int | None] = mapped_column(Integer)
    EmailTemplateSort: Mapped[int | None] = mapped_column(Integer)
    EmailTemplateReportID: Mapped[int | None] = mapped_column(Integer)
    EmailTemplateMonthYear: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImagePath1: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaption1: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaptionLink1: Mapped[str | None] = mapped_column(Text)
    EmailTemplateText1: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImagePath2: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaption2: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaptionLink2: Mapped[str | None] = mapped_column(Text)
    EmailTemplateText2: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImagePath3: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaption3: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaptionLink3: Mapped[str | None] = mapped_column(Text)
    EmailTemplateText3: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImagePath4: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaption4: Mapped[str | None] = mapped_column(Text)
    EmailTemplateImageCaptionLink4: Mapped[str | None] = mapped_column(Text)
    EmailTemplateText4: Mapped[str | None] = mapped_column(Text)
    EmailTemplateSignaturePath: Mapped[str | None] = mapped_column(Text)
    EmailTemplateLogoPath: Mapped[str | None] = mapped_column(Text)
    EmailTemplateCompanyAddress: Mapped[str | None] = mapped_column(Text)


class EmailTemplateReport(Base):
    """tblEmailTemplateReports - the newsletter layouts (the HTML file in the office Email Template Report HTML folder,
    the Build form, image sizes 1-4). Read-only lookup."""

    __tablename__ = "tblEmailTemplateReports"
    EmailTemplateReportID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmailTemplateReport: Mapped[str | None] = mapped_column(String(255))
    EmailTemplateReportHTML: Mapped[str | None] = mapped_column(String(255))
    EmailTemplateReportForm: Mapped[str | None] = mapped_column(String(255))
    EmailTemplateReportImageHeight1: Mapped[float | None] = mapped_column(Float)
    EmailTemplateReportImageWidth1: Mapped[float | None] = mapped_column(Float)
    EmailTemplateReportImageHeight2: Mapped[float | None] = mapped_column(Float)
    EmailTemplateReportImageWidth2: Mapped[float | None] = mapped_column(Float)
    EmailTemplateReportImageHeight3: Mapped[float | None] = mapped_column(Float)
    EmailTemplateReportImageWidth3: Mapped[float | None] = mapped_column(Float)
    EmailTemplateReportImageHeight4: Mapped[float | None] = mapped_column(Float)
    EmailTemplateReportImageWidth4: Mapped[float | None] = mapped_column(Float)


class CustomerImportUpdateField(Base):
    """tblCustomerImportUpdateFields - the Import to Update Hunter field catalogue (frmCustomerImportUpdateProcess): the database
    fields an Excel column can be matched to (MatchField), the default Excel header (DefaultImportField), the holding column
    (FieldName), required fields (ControlRequired -> "Missing <DatabaseFieldDescription>;") and the datasheet columns to hide."""

    __tablename__ = "tblCustomerImportUpdateFields"
    CustomerImportUpdateFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
    DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
    DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
    DefaultImportField: Mapped[str | None] = mapped_column(String(255))
    MatchField: Mapped[bool | None] = mapped_column(Boolean)
    TableName: Mapped[str | None] = mapped_column(String(255))
    FieldName: Mapped[str | None] = mapped_column(String(255))
    ImportField: Mapped[bool | None] = mapped_column(Boolean)
    ControlName: Mapped[str | None] = mapped_column(String(255))
    ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
    ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


class EmployeeImportCarriersField(Base):
    """tblEmployeeImportCarriersFields - the Import Employee Carriers field catalogue (frmEmployeeImportCarriersProcess): same
    structure and role as tblCustomerImportUpdateFields (match list, DefaultImportField, holding column, required, hidden)."""

    __tablename__ = "tblEmployeeImportCarriersFields"
    EmployeeImportCarriersFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
    DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
    DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
    DefaultImportField: Mapped[str | None] = mapped_column(String(255))
    MatchField: Mapped[bool | None] = mapped_column(Boolean)
    TableName: Mapped[str | None] = mapped_column(String(255))
    FieldName: Mapped[str | None] = mapped_column(String(255))
    ImportField: Mapped[bool | None] = mapped_column(Boolean)
    ControlName: Mapped[str | None] = mapped_column(String(255))
    ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
    ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    EmployeeImportField = None
else:
    class EmployeeImportField(Base):
        """tblEmployeeImportFields - the Import Employees field catalogue (frmEmployeeImportProcess): the same structure and role as tblCustomerImportUpdateFields
        (match list, DefaultImportField, holding column, required fields, hidden columns). PENDING approval (round 16)."""

        __tablename__ = "tblEmployeeImportFields"
        EmployeeImportFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
        DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
        DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
        DefaultImportField: Mapped[str | None] = mapped_column(String(255))
        MatchField: Mapped[bool | None] = mapped_column(Boolean)
        TableName: Mapped[str | None] = mapped_column(String(255))
        FieldName: Mapped[str | None] = mapped_column(String(255))
        ImportField: Mapped[bool | None] = mapped_column(Boolean)
        ControlName: Mapped[str | None] = mapped_column(String(255))
        ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
        ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    EmployeeImportNewAddressesField = None
else:
    class EmployeeImportNewAddressesField(Base):
        """tblEmployeeImportNewAddressesFields - the Import Employee New Addresses field catalogue (frmEmployeeImportNewAddressesProcess): the same structure and role as tblCustomerImportUpdateFields
        (match list, DefaultImportField, holding column, required fields, hidden columns). PENDING approval (round 16)."""

        __tablename__ = "tblEmployeeImportNewAddressesFields"
        EmployeeImportNewAddressesFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
        DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
        DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
        DefaultImportField: Mapped[str | None] = mapped_column(String(255))
        MatchField: Mapped[bool | None] = mapped_column(Boolean)
        TableName: Mapped[str | None] = mapped_column(String(255))
        FieldName: Mapped[str | None] = mapped_column(String(255))
        ImportField: Mapped[bool | None] = mapped_column(Boolean)
        ControlName: Mapped[str | None] = mapped_column(String(255))
        ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
        ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    CustomerImportField = None
else:
    class CustomerImportField(Base):
        """tblCustomerImportFields - the Import Customers field catalogue (frmCustomerImportProcess): the same structure and role as tblCustomerImportUpdateFields
        (match list, DefaultImportField, holding column, required fields, hidden columns). PENDING approval (round 16)."""

        __tablename__ = "tblCustomerImportFields"
        CustomerImportFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
        DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
        DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
        DefaultImportField: Mapped[str | None] = mapped_column(String(255))
        MatchField: Mapped[bool | None] = mapped_column(Boolean)
        TableName: Mapped[str | None] = mapped_column(String(255))
        FieldName: Mapped[str | None] = mapped_column(String(255))
        ImportField: Mapped[bool | None] = mapped_column(Boolean)
        ControlName: Mapped[str | None] = mapped_column(String(255))
        ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
        ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    CustomerImport2CField = None
else:
    class CustomerImport2CField(Base):
        """tblCustomerImport2CFields - the Import Customers - 2 Contacts field catalogue (frmCustomerImport2CProcess): the same structure and role as tblCustomerImportUpdateFields
        (match list, DefaultImportField, holding column, required fields, hidden columns). PENDING approval (round 16)."""

        __tablename__ = "tblCustomerImport2CFields"
        CustomerImport2CFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
        DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
        DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
        DefaultImportField: Mapped[str | None] = mapped_column(String(255))
        MatchField: Mapped[bool | None] = mapped_column(Boolean)
        TableName: Mapped[str | None] = mapped_column(String(255))
        FieldName: Mapped[str | None] = mapped_column(String(255))
        ImportField: Mapped[bool | None] = mapped_column(Boolean)
        ControlName: Mapped[str | None] = mapped_column(String(255))
        ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
        ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    CustomerImport3CField = None
else:
    class CustomerImport3CField(Base):
        """tblCustomerImport3CFields - the Import Customers - 3 Contacts field catalogue (frmCustomerImport3CProcess): the same structure and role as tblCustomerImportUpdateFields
        (match list, DefaultImportField, holding column, required fields, hidden columns). PENDING approval (round 16)."""

        __tablename__ = "tblCustomerImport3CFields"
        CustomerImport3CFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
        DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
        DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
        DefaultImportField: Mapped[str | None] = mapped_column(String(255))
        MatchField: Mapped[bool | None] = mapped_column(Boolean)
        TableName: Mapped[str | None] = mapped_column(String(255))
        FieldName: Mapped[str | None] = mapped_column(String(255))
        ImportField: Mapped[bool | None] = mapped_column(Boolean)
        ControlName: Mapped[str | None] = mapped_column(String(255))
        ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
        ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    CustomerImport3CNewField = None
else:
    class CustomerImport3CNewField(Base):
        """tblCustomerImport3CNewFields - the Import Customers - 3 Contacts [NR] field catalogue (frmCustomerImport3CNewProcess): the same structure and role as tblCustomerImportUpdateFields
        (match list, DefaultImportField, holding column, required fields, hidden columns). PENDING approval (round 16)."""

        __tablename__ = "tblCustomerImport3CNewFields"
        CustomerImport3CNewFieldID: Mapped[int] = mapped_column(Integer, primary_key=True)
        DatabaseFieldDescription: Mapped[str | None] = mapped_column(String(255))
        DatabaseFieldSort: Mapped[int | None] = mapped_column(Integer)
        DefaultImportField: Mapped[str | None] = mapped_column(String(255))
        MatchField: Mapped[bool | None] = mapped_column(Boolean)
        TableName: Mapped[str | None] = mapped_column(String(255))
        FieldName: Mapped[str | None] = mapped_column(String(255))
        ImportField: Mapped[bool | None] = mapped_column(Boolean)
        ControlName: Mapped[str | None] = mapped_column(String(255))
        ControlRequired: Mapped[bool | None] = mapped_column(Boolean)
        ControlHidden: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    PullDownHowReferred = None
else:
    class PullDownHowReferred(Base):
        """tblPullDownHowReferred - Import Employees: How Referred by name (4 Other / 5 Employee Referral take the Other Desc/Employee
        text). PENDING approval (round 16)."""

        __tablename__ = "tblPullDownHowReferred"
        PullDownHowReferredID: Mapped[int] = mapped_column(Integer, primary_key=True)
        PullDownHowReferred: Mapped[str | None] = mapped_column(String(255))
        PullDownHowReferredSort: Mapped[int | None] = mapped_column(Integer)
        PullDownHowReferredActive: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    PullDownWhereCustomerFound = None
else:
    class PullDownWhereCustomerFound(Base):
        """tblPullDownWhereCustomerFound - the customer imports' required Where Found list. PENDING approval (round 16)."""

        __tablename__ = "tblPullDownWhereCustomerFound"
        PullDownWhereCustomerFoundID: Mapped[int] = mapped_column(Integer, primary_key=True)
        PullDownWhereCustomerFound: Mapped[str | None] = mapped_column(String(255))
        PullDownWhereCustomerFoundSort: Mapped[int | None] = mapped_column(Integer)
        PullDownWhereCustomerFoundActive: Mapped[bool | None] = mapped_column(Boolean)


if _PRODUCTION:   # round 36: Sick / Vacation Hours usage tables are not approved (config.UNAUTHORIZED_TABLES): never mapped on real data
    EmployeeSickHours = None
    EmployeeVacationHours = None
else:
    class EmployeeSickHours(Base):
        """tblEmployeeSickHours - only the five columns the Sick Hours report reads (docs/production/this-week-sick-vacation-column-approval-request.md)."""

        __tablename__ = "tblEmployeeSickHours"
        EmployeeSickHoursID: Mapped[int] = mapped_column(Integer, primary_key=True)
        EmployeeID: Mapped[int | None] = mapped_column(Integer)
        EmployeeSickHoursPayrollCoOnSiteID: Mapped[int | None] = mapped_column(Integer)
        EmployeeSickHoursAssignYear: Mapped[int | None] = mapped_column(Integer)
        EmployeeSickHoursQuantity: Mapped[float | None] = mapped_column(Float)
        EmployeeSickHoursZeroOut: Mapped[bool | None] = mapped_column(Boolean, default=False)

    class EmployeeVacationHours(Base):
        """tblEmployeeVacationHours - only the four columns the Vacation Hours report reads."""

        __tablename__ = "tblEmployeeVacationHours"
        EmployeeVacationHoursID: Mapped[int] = mapped_column(Integer, primary_key=True)
        EmployeeID: Mapped[int | None] = mapped_column(Integer)
        EmployeeVacationHoursPayrollCoOnSiteID: Mapped[int | None] = mapped_column(Integer)
        EmployeeVacationHoursDate: Mapped[datetime | None] = mapped_column(DateTime)
        EmployeeVacationHoursQuantity: Mapped[float | None] = mapped_column(Float)


if _PRODUCTION:   # needs separate authorization (config.UNAUTHORIZED_TABLES): the table is not mapped on real data
    CustomerPermit = None
else:
    class CustomerPermit(Base):
        """tblCustomerPermits - Import Customers - 3 Contacts [NR] appends one permit per import row with a Permit Date
        (qryCustomerPermits_AppendCustomerImport3CNew). Written only; the other columns of the table are not mapped. PENDING (round 16)."""

        __tablename__ = "tblCustomerPermits"
        CustomerPermitID: Mapped[int] = mapped_column(Integer, primary_key=True)
        CustomerID: Mapped[int | None] = mapped_column(Integer)
        CustomerPermitStreet: Mapped[str | None] = mapped_column(String(255))
        CustomerPermitStateCityID: Mapped[int | None] = mapped_column(Integer)
        CustomerPermitCity: Mapped[str | None] = mapped_column(String(255))
        CustomerPermitState: Mapped[str | None] = mapped_column(String(255))
        CustomerPermitDate: Mapped[datetime | None] = mapped_column(DateTime)
        CustomerPermitFee: Mapped[float | None] = mapped_column(Numeric(19, 4))
        CustomerPermitValue: Mapped[float | None] = mapped_column(Numeric(19, 4))
        CustomerPermitUserName: Mapped[str | None] = mapped_column(String(255))
        CustomerPermitTimestamp: Mapped[datetime | None] = mapped_column(DateTime)


if _PRODUCTION:   # PENDING approval (config.PENDING_TABLES / PENDING_FIELDS): not mapped on real data
    EmployeeBRow = None
else:
    class EmployeeBRow(Base):
        """tblEmployeeB - Import Employees creates the 1:1 extension row: INSERT (EmployeeID, EmployeeBCreate = True). Only these
        columns are mapped here (the read side of this table is the Core table _tblEmployeeB above). EmployeeBCreate PENDING (round 16)."""

        __tablename__ = "tblEmployeeB"
        EmployeeBID: Mapped[int] = mapped_column(Integer, primary_key=True)
        EmployeeID: Mapped[int | None] = mapped_column(Integer)
        EmployeeBCreate: Mapped[bool | None] = mapped_column(Boolean)
        # round 26 (WCC Payroll / Sales Report by Customer - EmployeeExcludeFromReports_Fill): NOT approved, demo / isolated tests only
        EmployeeExcludeFromReports: Mapped[bool | None] = mapped_column(Boolean, default=False)


class OfficeStaffNote(Base):
    """tblOfficeStaffNotes - notes between office staff (frmOfficeStaffNotes): the note (rich text), from / to, completed."""

    __tablename__ = "tblOfficeStaffNotes"
    OfficeStaffNotesID: Mapped[int] = mapped_column(Integer, primary_key=True)
    OfficeStaffNote: Mapped[str | None] = mapped_column(Text)
    OfficeStaffNoteUserName: Mapped[str | None] = mapped_column(String(255))
    OfficeStaffNoteTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    OfficeStaffNoteTo: Mapped[str | None] = mapped_column(String(255))
    OfficeStaffNoteCompleted: Mapped[bool | None] = mapped_column(Boolean)
    OfficeStaffNoteCompletedUserName: Mapped[str | None] = mapped_column(String(255))
    OfficeStaffNoteCompletedTimestamp: Mapped[datetime | None] = mapped_column(DateTime)


class PayrollCoOnSitePermission(Base):
    """tblPayrollCoOnSitePermissions - which payroll companies on site an office staff member may see (qryPayrollCoOnSitePermissions)."""

    __tablename__ = "tblPayrollCoOnSitePermissions"
    PayrollCoOnSitePermissionID: Mapped[int] = mapped_column(Integer, primary_key=True)
    OfficeStaffID: Mapped[int | None] = mapped_column(Integer)
    PayrollCoOnSiteID: Mapped[int | None] = mapped_column(Integer)


class PullDownEmployeeProfileType(Base):
    """tblPullDownEmployeeProfileTypes - Main, Recruit, Health Care Employees, Hold, Research, Profile 6-10."""

    __tablename__ = "tblPullDownEmployeeProfileTypes"
    PullDownEmployeeProfileTypeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownEmployeeProfileType: Mapped[str | None] = mapped_column(String(255))
    PullDownEmployeeProfileTypeSort: Mapped[int | None] = mapped_column(Integer)
    PullDownEmployeeProfileTypeActive: Mapped[bool | None] = mapped_column(Boolean)


class CustomerInvoicePayment(Base):
    """tblCustomerInvoicePayments - payments received against a customer-week invoice (CalcOpenBalance)."""

    __tablename__ = "tblCustomerInvoicePayments"
    CustomerInvoicePaymentID: Mapped[int] = mapped_column(Integer, primary_key=True)
    CustomerWeekID: Mapped[int | None] = mapped_column(Integer)
    CustomerInvoicePayment: Mapped[float | None] = mapped_column(Numeric(12, 2))


class CustomerContactEmailAddressKickback(Base):
    """tblCustomerContactEmailAddressKickbacks - the shared list of bounced customer contact e-mail addresses (Cust Contact
    Kickbacks): matched contact and the Check status."""

    __tablename__ = "tblCustomerContactEmailAddressKickbacks"
    CustomerContactEmailAddressKickbackID: Mapped[int] = mapped_column(Integer, primary_key=True)
    CustomerID: Mapped[int | None] = mapped_column(Integer)
    CustomerContactID: Mapped[int | None] = mapped_column(Integer)
    CustomerContactEmail: Mapped[str | None] = mapped_column(String(255))
    RemovalStatus: Mapped[str | None] = mapped_column(String(255))


class EmployeeContactEmailAddressKickback(Base):
    """tblEmployeeContactEmailAddressKickbacks - the shared list of bounced employee contact e-mail addresses."""

    __tablename__ = "tblEmployeeContactEmailAddressKickbacks"
    EmployeeContactEmailAddressKickbackID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactID: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactEmail: Mapped[str | None] = mapped_column(String(255))
    RemovalStatus: Mapped[str | None] = mapped_column(String(255))


class EmployeeContactTextMsgAddressKickback(Base):
    """tblEmployeeContactTextMsgAddressKickbacks - the shared list of bounced employee text addresses with the corrected cell /
    carrier / text address (Remove/Fix)."""

    __tablename__ = "tblEmployeeContactTextMsgAddressKickbacks"
    EmployeeContactTextMsgAddressKickbackID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactID: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactCell: Mapped[str | None] = mapped_column(String(255))
    EmployeeContactCellCarrierID: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactTextMsgAddress: Mapped[str | None] = mapped_column(String(255))
    ImportCellCarrierCorrected: Mapped[str | None] = mapped_column(String(255))
    EmployeeContactCellCorrected: Mapped[str | None] = mapped_column(String(255))
    EmployeeContactCellCarrierIDCorrected: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactTextMsgAddressCorrected: Mapped[str | None] = mapped_column(String(255))
    RemovalStatus: Mapped[str | None] = mapped_column(String(255))


class ReferralAgencyWeek(Base):
    """tblReferralAgencyWeeks - one row per referral agency per week ending (frmReferralAgencyInvoicesSent): the invoice
    e-mail, print name, position and note copied from the agency, and who sent the invoice when."""

    __tablename__ = "tblReferralAgencyWeeks"
    ReferralAgencyWeekID: Mapped[int] = mapped_column(Integer, primary_key=True)
    ReferralAgencyID: Mapped[int | None] = mapped_column(Integer)
    WeekEndingDate: Mapped[datetime | None] = mapped_column(DateTime)
    ReferralAgencyInvoiceSentUserName: Mapped[str | None] = mapped_column(String(255))
    ReferralAgencyInvoiceSentTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    ReferralAgencyInvoiceNote: Mapped[str | None] = mapped_column(Text)
    ReferralAgencyInvoiceEmail: Mapped[str | None] = mapped_column(String(255))
    ReferralAgencyInvoicePrintName: Mapped[str | None] = mapped_column(String(255))
    ReferralAgencyInvoicePositionAtCompany: Mapped[str | None] = mapped_column(String(255))


class PullDownJobApplicationStatus(Base):
    __tablename__ = "tblPullDownJobApplicationStatus"
    PullDownJobApplicationStatusID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownJobApplicationStatus: Mapped[str | None] = mapped_column(String(60))
    PullDownJobApplicationStatusDesc: Mapped[str | None] = mapped_column(String(120))
    PullDownJobApplicationStatusSort: Mapped[int | None] = mapped_column(Integer)


class EmployeePayrollCoOnSite(Base):
    """Per employee-per-payroll-co job-application and health-insurance status (the Access Job App
    Problems check reads JobApplicationStatusID Not In (7,15) for the week's assignments)."""

    __tablename__ = "tblEmployeePayrollCoOnSite"
    EmployeePayrollCoOnSiteID: Mapped[int] = mapped_column(Integer, primary_key=True)
    # the Refresh / Refresh Job / Refresh Employee sources (qryTracking_Update*_Refresh)
    EmployeePayrollCoOnSitePayrollInfoSent: Mapped[bool | None] = mapped_column(Boolean)
    EmployeeID: Mapped[int | None] = mapped_column(Integer)
    PayrollCoOnSiteID: Mapped[int | None] = mapped_column(Integer)
    EmployeePayrollCoOnSiteJobApplicationStatusID: Mapped[int | None] = mapped_column(Integer)
    # Employee Quick Search's payroll-company subform (frmEmployeeQuickSearchPayrollCoOnSite); the Max columns are kept by
    # basMcLabor.SetEmployeeMaxFields in the office
    EmployeePayrollCoOnSiteJobApplicationDate: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeePayrollCoOnSiteMaxWeekEndingDate: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeePayrollCoOnSiteMaxTrackingID: Mapped[int | None] = mapped_column(Integer)
    EmployeePayrollCoOnSitePayrollInfoSentUserName: Mapped[str | None] = mapped_column(String(255))
    EmployeePayrollCoOnSitePayrollInfoSentTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeePayrollCoOnSitePayrollInfoSentNotes: Mapped[str | None] = mapped_column(Text)
    if _PRODUCTION:   # health information: restricted (config.RESTRICTED_FIELDS) - not mapped, never requested
        EmployeePayrollCoOnSiteHealthInsuranceID = None
        EmployeePayrollCoOnSiteHealthInsuranceNotes = None
    else:
        EmployeePayrollCoOnSiteHealthInsuranceID: Mapped[int | None] = mapped_column(Integer)
        EmployeePayrollCoOnSiteHealthInsuranceNotes: Mapped[str | None] = mapped_column(Text)   # txtHealthInsuranceNotes_AfterUpdate
    EmployeePayrollCoOnSiteDefault: Mapped[bool | None] = mapped_column(Boolean)
    EmployeePayrollCoOnSiteUserFlag1: Mapped[str | None] = mapped_column(String(50))


class PullDownStatusFlag(Base):
    __tablename__ = "tblPullDownStatusFlag"
    PullDownStatusFlagID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownStatusFlag: Mapped[str] = mapped_column(String(10))
    PullDownStatusFlagDesc: Mapped[str] = mapped_column(String(100))
    PullDownStatusFlagSort: Mapped[int] = mapped_column(Integer, default=0)
    PullDownStatusFlagNotifyText: Mapped[bool | None] = mapped_column(Boolean)  # StatusFlagNotification texts the salesman


class PullDownSalesman(Base):
    __tablename__ = "tblPullDownSalesman"
    PullDownSalesmanID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownSalesmanFName: Mapped[str] = mapped_column(String(50))
    PullDownSalesmanLName: Mapped[str] = mapped_column(String(50))
    PullDownSalesmanTitle: Mapped[str | None] = mapped_column(String(50))
    PullDownSalesmanEmail: Mapped[str | None] = mapped_column(String(120))
    PullDownSalesmanCell: Mapped[str | None] = mapped_column(String(30))
    PullDownSalesmanTextMsgAddress: Mapped[str | None] = mapped_column(String(100))  # the salesman text gateway
    PullDownSalesmanSort: Mapped[int] = mapped_column(Integer, default=0)
    OfficeStaffID: Mapped[int | None] = mapped_column(ForeignKey("tblOfficeStaff.OfficeStaffID"))
    PullDownSalesmanActive: Mapped[bool] = mapped_column(Boolean, default=True)
    # SetPullDownSalesmanSeeCustomersID: 1 own customers only, 2 all (others' read-only), 3 all
    PullDownSalesmanSeeCustomersID: Mapped[int | None] = mapped_column(Integer)


class PullDownCustomerContactTitle(Base):
    __tablename__ = "tblPullDownCustomerContactTitles"
    PullDownCustomerContactTitleID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownCustomerContactTitle: Mapped[str] = mapped_column(String(60))
    PullDownCustomerContactTitleSort: Mapped[int] = mapped_column(Integer, default=0)


class PullDownCustPaymentStatus(Base):
    """tblPullDownCustPaymentStatus (the front end reads its LOCAL copy tblPullDownCustPaymentStatusLocal)."""

    __tablename__ = "tblPullDownCustPaymentStatus"
    PullDownCustPaymentStatusID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownCustPaymentStatus: Mapped[str | None] = mapped_column(String(100))
    PullDownCustPaymentStatusSort: Mapped[int | None] = mapped_column(Integer)


class CustomerCustPaymentStatusNote(Base):
    """tblCustomerCustPaymentStatusNotes - basMcLabor.CustomerCustPaymentStatusNotes_Add (payment status history)."""

    __tablename__ = "tblCustomerCustPaymentStatusNotes"
    CustomerCustPaymentStatusNoteID: Mapped[int] = mapped_column(Integer, primary_key=True)
    CustomerID: Mapped[int | None] = mapped_column(Integer, index=True)
    CustomerCustPaymentStatusID: Mapped[int | None] = mapped_column(Integer)
    CustomerCustPaymentStatusNote: Mapped[str | None] = mapped_column(Text)
    CustomerCustPaymentStatusNoteUserName: Mapped[str | None] = mapped_column(String(50))
    CustomerCustPaymentStatusNoteTimestamp: Mapped[datetime | None] = mapped_column(DateTime)


class PullDownEmployeeReviewType(Base):
    """tblPullDownEmployeeReviewTypes - frmSelectEmployeeReviewType / cboEmployeeNoteReviewTypeID."""

    __tablename__ = "tblPullDownEmployeeReviewTypes"
    PullDownEmployeeReviewTypeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownEmployeeReviewType: Mapped[str | None] = mapped_column(String(100))
    PullDownEmployeeReviewTypeSort: Mapped[int | None] = mapped_column(Integer)
    PullDownEmployeeReviewTypeActive: Mapped[bool | None] = mapped_column(Boolean, default=True)


class PullDownEmployeeNoteType(Base):
    __tablename__ = "tblPullDownEmployeeNoteTypes"
    PullDownEmployeeNoteTypeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownEmployeeNoteType: Mapped[str] = mapped_column(String(60))
    PullDownEmployeeNoteTypeSort: Mapped[int] = mapped_column(Integer, default=0)


# --------------------------------------------------------------------------
# Office staff (application users) + feature permissions
# --------------------------------------------------------------------------
class OfficeStaff(Base):
    __tablename__ = "tblOfficeStaff"
    OfficeStaffID: Mapped[int] = mapped_column(Integer, primary_key=True)
    OfficeStaffFirstName: Mapped[str] = mapped_column(String(50))
    OfficeStaffLastName: Mapped[str] = mapped_column(String(50))
    OfficeStaffFullName: Mapped[str] = mapped_column(String(101))
    if not _PRODUCTION:
        # Demo database only (the column is NOT NULL there). Sign-in never reads it: web passwords are in webauth.py.
        # In production the Access password column is not mapped, so the app cannot request it.
        OfficeStaffPassword: Mapped[str] = mapped_column(String(300), default="web-auth")
    OfficeStaffCanDelete: Mapped[bool] = mapped_column(Boolean, default=False)
    Profile: Mapped[bool] = mapped_column(Boolean, default=False)  # admin profile
    OfficeStaffActive: Mapped[bool] = mapped_column(Boolean, default=True)
    Initials: Mapped[str] = mapped_column(String(5))
    OfficeStaffTitle: Mapped[str | None] = mapped_column(String(80))
    OfficeStaffEmail: Mapped[str | None] = mapped_column(String(120))
    OfficeStaffEmployeeResearch: Mapped[bool] = mapped_column(Boolean, default=False)
    OfficeStaffHideHours: Mapped[bool] = mapped_column(Boolean, default=False)
    OfficeStaffTrackingReportEmailReceive: Mapped[bool] = mapped_column(Boolean, default=False)

    permissions: Mapped[list[OfficeStaffPermission]] = relationship(
        back_populates="staff", cascade="all, delete-orphan"
    )


class Feature(Base):
    __tablename__ = "tblFeature"
    FeatureID: Mapped[int] = mapped_column(Integer, primary_key=True)
    ObjectName: Mapped[str] = mapped_column(String(100))
    ControlName: Mapped[str | None] = mapped_column(String(100))
    FeatureTitle: Mapped[str] = mapped_column(String(100))
    FeatureDescription: Mapped[str | None] = mapped_column(String(400))
    FeatureActive: Mapped[bool] = mapped_column(Boolean, default=True)
    FeatureSort: Mapped[int] = mapped_column(Integer, default=0)


class OfficeStaffPermission(Base):
    __tablename__ = "tblOfficeStaffPermission"
    OfficeStaffPermissionID: Mapped[int] = mapped_column(Integer, primary_key=True)
    OfficeStaffID: Mapped[int] = mapped_column(ForeignKey("tblOfficeStaff.OfficeStaffID", ondelete="CASCADE"))
    FeatureID: Mapped[int] = mapped_column(ForeignKey("tblFeature.FeatureID"))
    staff: Mapped[OfficeStaff] = relationship(back_populates="permissions")
    feature: Mapped[Feature] = relationship()


class OfficeStaffActivity(Base):
    __tablename__ = "tblOfficeStaffActivity"
    OfficeStaffActivityID: Mapped[int] = mapped_column(Integer, primary_key=True)
    OfficeStaffID: Mapped[int] = mapped_column(ForeignKey("tblOfficeStaff.OfficeStaffID"))
    OfficeStaffActivityObjectName: Mapped[str] = mapped_column(String(100))
    OfficeStaffActivityTimestampStart: Mapped[datetime] = mapped_column(DateTime, default=now)
    OfficeStaffActivityObjectID: Mapped[int | None] = mapped_column(Integer)


# --------------------------------------------------------------------------
# Employees
# --------------------------------------------------------------------------
class Employee(Base):
    __tablename__ = "tblEmployee"
    EmployeeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    # the Refresh / Refresh Job / Refresh Employee sources (qryTracking_Update*_Refresh)
    AgencyReferralRatePerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    EmployeeReferralRatePerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpHealthInsPerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    AccumulatedReferral: Mapped[float | None] = mapped_column(Numeric(12, 4))
    AccumulatedReferralStartDate: Mapped[datetime | None] = mapped_column(DateTime)
    AccumulatedReferralEmployeeID: Mapped[int | None] = mapped_column(Integer)
    CoExpTravelPerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpHolidaysPerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpVacationPerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpOther3PerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpSchoolingPerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpToolsPerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpSpare1PerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpSpare2PerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CoExpParkingPerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    FaceMeeting: Mapped[bool | None] = mapped_column(Boolean)
    TextVerifiedUserName: Mapped[str | None] = mapped_column(String(100))
    DoesNotTextUserName: Mapped[str | None] = mapped_column(String(100))
    EmSmartPhone: Mapped[str | None] = mapped_column(String(100))
    EmCellCarrierID: Mapped[int | None] = mapped_column(Integer)   # tblPullDownCellCarriers (TS History, BuildTextMsgAddress)
    EmGradeID: Mapped[int | None] = mapped_column(Integer)
    OSHA10StatusID: Mapped[int | None] = mapped_column(Integer)
    ExcludeWorkersComp: Mapped[bool | None] = mapped_column(Boolean)
    ReferralAgencyID: Mapped[int | None] = mapped_column(Integer)
    EmFirstName: Mapped[str] = mapped_column(String(50))
    EmLastName: Mapped[str] = mapped_column(String(50))
    EmMiddle: Mapped[str | None] = mapped_column(String(50))
    EmStreet: Mapped[str | None] = mapped_column(String(120))
    EmStateCityID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStateCities.PullDownStateCityID"))
    EmCity: Mapped[str | None] = mapped_column(String(100))
    EmState: Mapped[str | None] = mapped_column(String(2))
    EmZip: Mapped[str | None] = mapped_column(String(12))
    EmHomePhone: Mapped[str | None] = mapped_column(String(30))
    EmMobilePhone: Mapped[str | None] = mapped_column(String(30))
    TextMsgAddress: Mapped[str | None] = mapped_column(String(100))  # e-mail-to-text gateway address (the Access Hrs AutoText SMS path)
    EmployeeFutureCall: Mapped[datetime | None] = mapped_column(DateTime)   # the recruiter future-call date
    CallNumberID: Mapped[int | None] = mapped_column(Integer)               # tblPullDownCallNumbers (the Call # Filter | 036)
    InterviewNumberID: Mapped[int | None] = mapped_column(Integer)          # tblPullDownInterviewNumbers
    EmUseTextA: Mapped[bool | None] = mapped_column(Boolean)         # employee allows time text messages
    ExcludeSickTime: Mapped[bool | None] = mapped_column(Boolean)    # DoCalculations: no sick-time accrual
    EmEmail: Mapped[str | None] = mapped_column(String(120))
    EmEmployeeStatusID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownEmployeeStatus.PullDownEmployeeStatusID"))
    EmQualificationID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownQualifications.PullDownQualificationID"))
    EmTradeID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownTrade.PullDownTradeID"))
    SubTrade1ID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownTrade.PullDownTradeID"))
    SubTrade2ID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownTrade.PullDownTradeID"))
    # frmEmployeeAssignmentSearch (qryEmployeeAssignmentSearchHolding_Data) and the holding datasheet notes
    SubTrade3ID: Mapped[int | None] = mapped_column(Integer)
    SubTrade4ID: Mapped[int | None] = mapped_column(Integer)
    EmployeeProfileTypeID: Mapped[int | None] = mapped_column(Integer, default=1)   # 1 = employee profile
    # Employee Quick Search: the latest assignment (SetEmployeeMaxFields) and the office folder (face sheet)
    MaxTrackingID: Mapped[int | None] = mapped_column(Integer)
    MaxWeekEndingDate: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeeFolder: Mapped[str | None] = mapped_column(Text)
    # qryEmployeeHealthInsuranceAlarm: never requested from the office (config.UNAUTHORIZED_FIELDS); demo / isolated tests only
    HealthInsuranceTurnOffAlarm = None if _PRODUCTION else mapped_column(Boolean, default=False)
    # round 36 (Vacation Hours report; NOT approved, config.UNAUTHORIZED_FIELDS): demo / isolated tests only
    VacationHoursStartDate = None if _PRODUCTION else mapped_column(DateTime)
    VacationHours = None if _PRODUCTION else mapped_column(Integer)
    VacationHoursBlock = None if _PRODUCTION else mapped_column(Integer)
    EmMailAddress: Mapped[str | None] = mapped_column(String(255))
    # round 16 (PENDING approval): Import Employees / Import Employee New Addresses
    if _PRODUCTION:   # needs separate authorization (config.UNAUTHORIZED_FIELDS): not mapped, never requested from SQL Server
        EmAddress = None
        EmMailStreet = None
        EmMailStateCityID = None
        EmMailCity = None
        EmMailState = None
        EmMailZip = None
    else:
        EmAddress: Mapped[str | None] = mapped_column(String(255))
        EmMailStreet: Mapped[str | None] = mapped_column(String(255))
        EmMailStateCityID: Mapped[int | None] = mapped_column(Integer)
        EmMailCity: Mapped[str | None] = mapped_column(String(255))
        EmMailState: Mapped[str | None] = mapped_column(String(255))
        EmMailZip: Mapped[str | None] = mapped_column(String(255))
    EmMobilePhoneUserName = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    EmMobilePhoneTimestamp = None if _PRODUCTION else mapped_column(DateTime)   # PENDING approval: not mapped on real data
    EmNote5: Mapped[str | None] = mapped_column(Text)                                 # "App Front Desk Note"
    EmExperienceID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownExperience.PullDownExperienceID"))
    if _PRODUCTION:
        # tblEmployee.YearsInTradeID -> tblPullDownYearsInTrade; the number is the label's leading digits.
        YearsInTradeID: Mapped[int | None] = mapped_column(Integer)
        _yit = _tblYearsInTrade.alias("yit")
        YearsInTrade: Mapped[int | None] = column_property(
            select(literal_column(_YEARS_FROM_LABEL))
            .select_from(_yit).where(_yit.c.PullDownYearsInTradeID == YearsInTradeID).scalar_subquery()
        )
    else:
        YearsInTrade: Mapped[int | None] = mapped_column(Integer)
    EmLicenseNum: Mapped[str | None] = mapped_column(String(50))
    EmLicenseDateExpires: Mapped[date | None] = mapped_column(Date)
    EmLicensedIn: Mapped[str | None] = mapped_column(String(100))
    OSHA10: Mapped[str | None] = mapped_column(String(20))
    BaseSalary: Mapped[float | None] = mapped_column(Numeric(10, 2))
    if _PRODUCTION:
        EmDOB = None  # restricted: not mapped, never requested from SQL Server
    else:
        EmDOB: Mapped[date | None] = mapped_column(Date)
    EmHowReferredID: Mapped[int | None] = mapped_column(Integer)
    EmReferredBy: Mapped[str | None] = mapped_column(String(100))
    ReferrerEmployeeID: Mapped[int | None] = mapped_column(ForeignKey("tblEmployee.EmployeeID"))
    EmContractWith_PayrollCoID: Mapped[int | None] = mapped_column(
        ForeignKey("tblPullDownContractWith_PayrollCo.PullDownContractWith_PayrollCoID")
    )
    if _PRODUCTION:
        USCitizen = None  # restricted: not mapped, never requested from SQL Server
        I9Complete = None
    else:
        USCitizen: Mapped[bool] = mapped_column(Boolean, default=True)
        I9Complete: Mapped[bool] = mapped_column(Boolean, default=False)
    JobApplComplete: Mapped[bool] = mapped_column(Boolean, default=False)
    EmApplComplete: Mapped[bool] = mapped_column(Boolean, default=False)
    Recruiter: Mapped[bool] = mapped_column(Boolean, default=False)
    PostEmployeeAsAvailable: Mapped[bool] = mapped_column(Boolean, default=False)
    EmployeeNoCommunication: Mapped[bool] = mapped_column(Boolean, default=False)
    if _PRODUCTION:
        # lives in the 1:1 extension table tblEmployeeB
        WillTravel: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.WillTravel).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery()
        )
        EmMobilePhone2: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.EmMobilePhone2).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        TextMsgAddress2: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.TextMsgAddress2).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmMobilePhone3: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.EmMobilePhone3).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        TextMsgAddress3: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.TextMsgAddress3).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmMobilePhone4: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.EmMobilePhone4).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        TextMsgAddress4: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.TextMsgAddress4).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmS2ID: Mapped[int | None] = column_property(
            select(_tblEmployeeB.c.S2ID).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmS2IDUserName: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.S2IDUserName).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmS2IDTimestamp: Mapped[datetime | None] = column_property(
            select(_tblEmployeeB.c.S2IDTimestamp).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmPlaceholder: Mapped[bool | None] = column_property(
            select(_tblEmployeeB.c.Placeholder).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmUserFlag1: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.EmployeeUserFlag1).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmUserFlag2: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.EmployeeUserFlag2).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmUserFlag3: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.EmployeeUserFlag3).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
        EmUserFlag4: Mapped[str | None] = column_property(
            select(_tblEmployeeB.c.EmployeeUserFlag4).where(_tblEmployeeB.c.EmployeeID == EmployeeID).limit(1).scalar_subquery())
    else:
        WillTravel: Mapped[str | None] = mapped_column(String(50))
        EmMobilePhone2: Mapped[str | None] = mapped_column(String(30))
        TextMsgAddress2: Mapped[str | None] = mapped_column(String(100))
        EmMobilePhone3: Mapped[str | None] = mapped_column(String(30))
        TextMsgAddress3: Mapped[str | None] = mapped_column(String(100))
        EmMobilePhone4: Mapped[str | None] = mapped_column(String(30))
        TextMsgAddress4: Mapped[str | None] = mapped_column(String(100))
        EmS2ID: Mapped[int | None] = mapped_column(Integer)          # tblEmployeeB.S2ID in production
        EmS2IDUserName: Mapped[str | None] = mapped_column(String(50))
        EmS2IDTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
        EmPlaceholder: Mapped[bool | None] = mapped_column(Boolean, default=False)   # tblEmployeeB.Placeholder in production
        EmUserFlag1: Mapped[str | None] = mapped_column(String(50))                  # tblEmployeeB.EmployeeUserFlag1..4
        EmUserFlag2: Mapped[str | None] = mapped_column(String(50))
        EmUserFlag3: Mapped[str | None] = mapped_column(String(50))
        EmUserFlag4: Mapped[str | None] = mapped_column(String(50))
    EmAdminNotes: Mapped[str | None] = mapped_column(Text)
    EmSalesNotes: Mapped[str | None] = mapped_column(Text)
    EmEntryUserName: Mapped[str | None] = mapped_column(String(50))
    EmEntryTimestamp: Mapped[datetime] = mapped_column(DateTime, default=now)
    EmployeeDuplicate: Mapped[bool] = mapped_column(Boolean, default=False)

    status: Mapped[PullDownEmployeeStatus | None] = relationship()
    trade: Mapped[PullDownTrade | None] = relationship(foreign_keys=[EmTradeID])
    sub_trade1: Mapped[PullDownTrade | None] = relationship(foreign_keys=[SubTrade1ID])
    sub_trade2: Mapped[PullDownTrade | None] = relationship(foreign_keys=[SubTrade2ID])
    qualification: Mapped[PullDownQualification | None] = relationship()
    experience: Mapped[PullDownExperience | None] = relationship()
    payroll_co: Mapped[PullDownContractWithPayrollCo | None] = relationship()
    licenses: Mapped[list[EmployeeLicense]] = relationship(back_populates="employee", cascade="all, delete-orphan")
    notes: Mapped[list[EmployeeNote]] = relationship(
        back_populates="employee", cascade="all, delete-orphan", order_by="desc(EmployeeNote.EmployeeNoteTimestamp)"
    )

    @property
    def full_name(self) -> str:
        return f"{self.EmFirstName} {self.EmLastName}".strip()


class EmployeeLicense(Base):
    __tablename__ = "tblEmployeeLicenses"
    EmployeeLicenseID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int] = mapped_column(ForeignKey("tblEmployee.EmployeeID", ondelete="CASCADE"))
    EmployeeLicenseStateID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStates.PullDownStateID"))
    EmployeeLicenseTradeID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownTrade.PullDownTradeID"))
    EmployeeLicenseTypeID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownLicenseTypes.PullDownLicenseTypeID"))
    EmployeeLicenseNumber: Mapped[str | None] = mapped_column(String(50))
    EmployeeLicenseExpDate: Mapped[date | None] = mapped_column(Date)
    EmployeeLicenseCopyOnFile: Mapped[str | None] = mapped_column(String(20))
    EmployeeLicenseNotes: Mapped[str | None] = mapped_column(Text)
    employee: Mapped[Employee] = relationship(back_populates="licenses")
    state: Mapped[PullDownState | None] = relationship()
    trade: Mapped[PullDownTrade | None] = relationship()
    license_type: Mapped[PullDownLicenseType | None] = relationship()


class EmployeeContact(Base):
    """The employee's contact persons (tblEmployeeContacts) - the Access contact searches
    (txtSearchForContact/Cell/Email/Text) and the emergency-contact views read these."""

    __tablename__ = "tblEmployeeContacts"
    EmployeeContactID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int] = mapped_column(ForeignKey("tblEmployee.EmployeeID", ondelete="CASCADE"))
    EmployeeContactFName: Mapped[str | None] = mapped_column(String(50))
    EmployeeContactLName: Mapped[str | None] = mapped_column(String(50))
    EmployeeContactEmail: Mapped[str | None] = mapped_column(String(120))
    EmployeeContactCell: Mapped[str | None] = mapped_column(String(30))
    EmployeeContactTextMsgAddress: Mapped[str | None] = mapped_column(String(100))
    EmployeeContactPhone: Mapped[str | None] = mapped_column(String(30))
    EmployeeContactRelationship: Mapped[str | None] = mapped_column(String(50))
    EmployeeContactEmergency: Mapped[bool | None] = mapped_column(Boolean)
    # tblPullDownEmployeeContactTitles: 0 = "[SAME PERSON]" (the employee's own contact row - Send Directions' history ContactID)
    EmployeeContactTitleID: Mapped[int | None] = mapped_column(Integer)
    # the This Week kickback processes (Employee Email / Text Kickbacks)
    EmployeeContactCellCarrierID: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactEmailKickbackNotes: Mapped[str | None] = mapped_column(Text)
    EmployeeContactEmailKickbackCount: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactTextMsgAddressKickbackNotes: Mapped[str | None] = mapped_column(Text)
    EmployeeContactTextMsgAddressKickbackCount: Mapped[int | None] = mapped_column(Integer)


class EmployeeContactHistory(Base):
    """The recruiter contact history (tblEmployeeContactHistory) - the Last Action / Call History
    views and the call-number logic read these; the website also keeps its own web call log."""

    __tablename__ = "tblEmployeeContactHistory"
    EmployeeContactHistoryID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int] = mapped_column(ForeignKey("tblEmployee.EmployeeID", ondelete="CASCADE"))
    EmployeeContactHistoryActionTypeID: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactHistoryUserName: Mapped[str | None] = mapped_column(String(50))
    EmployeeContactHistoryTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeeContactHistoryNote: Mapped[str | None] = mapped_column(Text)
    EmployeeContactHistoryFutureCallDays: Mapped[int | None] = mapped_column(Integer)
    EmployeeContactHistoryContactID: Mapped[int | None] = mapped_column(Integer)


class PullDownColor(Base):
    """tblPullDownColors - the office color list the Access forms paint with (the Weekly Tracking
    band takes the customer's Contract-With payroll company color; sheet rows take the on-site
    payroll company color)."""

    __tablename__ = "tblPullDownColors"
    PullDownColorID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownColorName: Mapped[str | None] = mapped_column(String(50))
    PullDownColorHex: Mapped[str | None] = mapped_column(String(10))
    PullDownColorForeColor: Mapped[int | None] = mapped_column(Integer)
    PullDownColorSort: Mapped[int | None] = mapped_column(Integer)


class Alert(Base):
    """tblAlerts - Alerts_Add (day flag 1 = no-show style alerts, 8 = last day)."""

    __tablename__ = "tblAlerts"
    AlertID: Mapped[int] = mapped_column(Integer, primary_key=True)
    Alert: Mapped[str | None] = mapped_column(Text)
    AlertTypeID: Mapped[int | None] = mapped_column(Integer)
    AlertUserName: Mapped[str | None] = mapped_column(String(50))
    AlertTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    AlertCompletedUserName: Mapped[str | None] = mapped_column(String(50))
    AlertCompletedTimestamp: Mapped[datetime | None] = mapped_column(DateTime)


class CustomerWeek(Base):
    """tblCustomerWeeks - the customer's per-week record: the REAL week lock (WeekLocked), the
    invoice number/sent stamps, the Customer Menu color flag, the schedule/verify sent stamps and
    the per-week bill-rate multipliers Grade Change uses. (Invoice totals/payments stay with AR.)"""

    __tablename__ = "tblCustomerWeeks"
    CustomerWeekID: Mapped[int] = mapped_column(Integer, primary_key=True)
    # the Refresh / Refresh Job / Refresh Employee sources (qryTracking_Update*_Refresh)
    CustomerWeekSalesmanID: Mapped[int | None] = mapped_column(Integer)
    CustomerID: Mapped[int | None] = mapped_column(Integer)
    AssignWeek: Mapped[int | None] = mapped_column(Integer)
    AssignYear: Mapped[int | None] = mapped_column(Integer)
    WeekEndingDate: Mapped[datetime | None] = mapped_column(DateTime)
    ReadyToInvoice: Mapped[bool | None] = mapped_column(Boolean)
    InvoiceSent: Mapped[bool | None] = mapped_column(Boolean)
    InvoiceSentUserName: Mapped[str | None] = mapped_column(String(50))
    # cmdEmailInvoice: the re-send number ("Revised Invoice ... (Take n)") and Paid (InvoiceTotal > 0 and OpenBalance = 0)
    InvoiceSentTake: Mapped[int | None] = mapped_column(Integer)
    Paid: Mapped[bool | None] = mapped_column(Boolean)
    InvoiceSentTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    InvoiceYear: Mapped[int | None] = mapped_column(Integer)
    InvoiceNum: Mapped[str | None] = mapped_column(String(10))
    AllHoursIn: Mapped[bool | None] = mapped_column(Boolean)
    CustColorFlag: Mapped[str | None] = mapped_column(String(20))
    InvoiceNote: Mapped[str | None] = mapped_column(Text)
    WeekLocked: Mapped[bool | None] = mapped_column(Boolean)
    CustomerWeekBillRateOTMultiplier: Mapped[float | None] = mapped_column(Numeric(10, 4))
    CustomerWeekPayRateToBillRateMultiplierX1: Mapped[float | None] = mapped_column(Numeric(10, 4))
    CustomerWeekPayRateToBillRateMultiplierX2: Mapped[float | None] = mapped_column(Numeric(10, 4))
    CustomerWeekPayRateToBillRateMultiplierX3: Mapped[float | None] = mapped_column(Numeric(10, 4))
    ScheduleSentTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    VerifySentUserName1: Mapped[str | None] = mapped_column(String(50))
    VerifySentTimestamp1: Mapped[datetime | None] = mapped_column(DateTime)
    # frmVerifySent: up to three verify sends per customer week; frmInvoicesSent: ready / sent stamps and totals
    VerifySentUserName2: Mapped[str | None] = mapped_column(String(50))
    VerifySentTimestamp2: Mapped[datetime | None] = mapped_column(DateTime)
    VerifySentUserName3: Mapped[str | None] = mapped_column(String(50))
    VerifySentTimestamp3: Mapped[datetime | None] = mapped_column(DateTime)
    ReadyToInvoiceUserName: Mapped[str | None] = mapped_column(String(50))
    ReadyToInvoiceTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    InvoiceTotal: Mapped[float | None] = mapped_column(Numeric(19, 4))
    OpenBalance: Mapped[float | None] = mapped_column(Numeric(19, 4))
    CustomerWeekContractWith_PayrollCoID: Mapped[int | None] = mapped_column(Integer)  # the invoicing company that week
    InvoiceAdjustment: Mapped[float | None] = mapped_column(Numeric(12, 2))
    InvoiceAdjustmentNote: Mapped[str | None] = mapped_column(String(255))


class EmployeeS2Note(Base):
    """tblEmployeeS2Notes - the S2 history (EmployeeS2Notes_Add, frmEmployeeS2NotesEdit)."""

    __tablename__ = "tblEmployeeS2Notes"
    EmployeeS2NoteID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int | None] = mapped_column(Integer)
    EmployeeS2ID: Mapped[int | None] = mapped_column(Integer)
    EmployeeS2Note: Mapped[str | None] = mapped_column(String(255))
    EmployeeS2NoteUserName: Mapped[str | None] = mapped_column(String(50))
    EmployeeS2NoteTimestamp: Mapped[datetime | None] = mapped_column(DateTime)


class PullDownTimeText(Base):
    """tblPullDownTimeTexts - the Hours/Timesheet text templates ([Employee First Name], [Customer], [Job Name], ...)."""

    __tablename__ = "tblPullDownTimeTexts"
    PullDownTimeTextID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownTimeText: Mapped[str | None] = mapped_column(Text)
    PullDownTimeTextDisplay: Mapped[str | None] = mapped_column(String(255))
    PullDownTimeTextSort: Mapped[int | None] = mapped_column(Integer)


class PullDownEmailUser(Base):
    """tblPullDownEmailUsers - the sending mailbox per purpose (GetPullDownEmailUserEmail("Timesheet Text Employee"))."""

    __tablename__ = "tblPullDownEmailUsers"
    PullDownEmailUserID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownEmailUserType: Mapped[str | None] = mapped_column(String(100))
    OfficeStaffID: Mapped[int | None] = mapped_column(Integer)
    PullDownEmailUserEmail: Mapped[str | None] = mapped_column(String(255))
    PullDownEmailUserSort: Mapped[int | None] = mapped_column(Integer)
    PullDownEmailUserActive: Mapped[bool | None] = mapped_column(Boolean)


class PullDownContractWithPayrollCoOnSite(Base):
    """tblPullDownContractWith_PayrollCoOnSite - which on-site payroll companies may work for a customer's
    Contract With company (ComparePayrollCoOnSite, the New Assignment payroll-company check)."""

    __tablename__ = "tblPullDownContractWith_PayrollCoOnSite"
    PullDownContractWith_PayrollCoOnSiteID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownContractWith_PayrollCoID: Mapped[int | None] = mapped_column(Integer)
    PullDownPayrollCoOnSiteID: Mapped[int | None] = mapped_column(Integer)


class PayrollAdjustment(Base):
    """tblPayrollAdjustments - payroll adjustments; frmAssignedEmployeeSearch Send Live Check adds a 'Send Live Check' row."""

    __tablename__ = "tblPayrollAdjustments"
    PayrollAdjustmentID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int | None] = mapped_column(Integer)
    PayrollAdjustmentPayrollCoOnSiteID: Mapped[int | None] = mapped_column(Integer)
    WeekEndingDate: Mapped[date | None] = mapped_column(Date)
    AssignWeek: Mapped[int | None] = mapped_column(Integer)
    AssignYear: Mapped[int | None] = mapped_column(Integer)
    PayrollAdjustmentNote: Mapped[str | None] = mapped_column(String(255))
    PayrollAdjustmentAmount: Mapped[float | None] = mapped_column(Numeric(19, 4))
    PayrollAdjustmentOfficeNote: Mapped[str | None] = mapped_column(String(255))
    PayrollAdjustmentUserName: Mapped[str | None] = mapped_column(String(50))
    PayrollAdjustmentTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeeSickHoursID: Mapped[int | None] = mapped_column(Integer)
    # round 26 (WCC Payroll / Sales Report by Customer): NOT approved (config.UNAUTHORIZED_FIELDS) - demo / isolated tests only
    EmployeeAdjustmentID = None if _PRODUCTION else mapped_column(Integer)


if _PRODUCTION:   # round 26: employee pay adjustments are NOT approved (config.UNAUTHORIZED_TABLES) - never mapped on real data
    EmployeeAdjustment = None
else:
    class EmployeeAdjustment(Base):
        """tblEmployeeAdjustments - only what the WCC Payroll / Sales Report by Customer reads: the adjustment type
        (12 = commission). Demo / isolated tests only."""

        __tablename__ = "tblEmployeeAdjustments"
        EmployeeAdjustmentID: Mapped[int] = mapped_column(Integer, primary_key=True)
        EmployeeID: Mapped[int | None] = mapped_column(Integer)
        EmployeeAdjustmentTypeID: Mapped[int | None] = mapped_column(Integer)


class PullDownGrade(Base):
    __tablename__ = "tblPullDownGrades"
    PullDownGradeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownGrade: Mapped[str | None] = mapped_column(String(10))
    PullDownGradeSort: Mapped[int | None] = mapped_column(Integer)


class PullDownOSHA10Status(Base):
    __tablename__ = "tblPullDownOSHA10Status"
    PullDownOSHA10StatusID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownOSHA10Status: Mapped[str | None] = mapped_column(String(50))
    PullDownOSHA10StatusDesc: Mapped[str | None] = mapped_column(String(100))
    PullDownOSHA10StatusSort: Mapped[int | None] = mapped_column(Integer)


class PullDownExpenseType(Base):
    __tablename__ = "tblPullDownExpenseTypes"
    PullDownExpenseTypeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownExpenseType: Mapped[str | None] = mapped_column(String(50))
    PullDownExpenseTypeSort: Mapped[int | None] = mapped_column(Integer)
    PullDownExpenseTypeActive: Mapped[bool | None] = mapped_column(Boolean)


class PullDownTime(Base):
    """tblPullDownTimes - the time list of frmDateAndTime (Verify Hours / Invoice due time)."""

    __tablename__ = "tblPullDownTimes"
    PullDownTimeID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownTime: Mapped[str | None] = mapped_column(String(20))
    PullDownTimeSort: Mapped[int | None] = mapped_column(Integer)


class CustomerForeman(Base):
    """tblCustomerForeman - the site foreman named on the job-info pop-up and the TrackingExport Jobs sheet."""

    __tablename__ = "tblCustomerForeman"
    CustomerForemanID: Mapped[int] = mapped_column(Integer, primary_key=True)
    CustomerID: Mapped[int | None] = mapped_column(Integer)
    CustomerForeman: Mapped[str | None] = mapped_column(String(100))
    CustomerForemanPhone: Mapped[str | None] = mapped_column(String(30))
    CustomerForemanEmail: Mapped[str | None] = mapped_column(String(120))   # the TrackingExport Jobs sheet


class PullDownGCVerifyMethod(Base):
    __tablename__ = "tblPullDownGCVerifyMethods"
    PullDownGCVerifyMethodID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownGCVerifyMethod: Mapped[str | None] = mapped_column(String(100))
    PullDownGCVerifyMethodSort: Mapped[int | None] = mapped_column(Integer)


class PullDownGeneralContractor(Base):
    __tablename__ = "tblPullDownGeneralContractors"
    PullDownGeneralContractorID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownGeneralContractorName: Mapped[str | None] = mapped_column(String(150))


class ProjectGeneralContractor(Base):
    __tablename__ = "tblProjectGeneralContractors"
    ProjectGeneralContractorID: Mapped[int] = mapped_column(Integer, primary_key=True)
    ProjectID: Mapped[int | None] = mapped_column(Integer)
    GeneralContractorID: Mapped[int | None] = mapped_column(Integer)


class WccRate(Base):
    """tblWccRates - the WCC overhead rates frmHistoryUpdate looks up (qryWccRates_Tracking / _Code)."""

    __tablename__ = "tblWccRates"
    WccRateID: Mapped[int] = mapped_column(Integer, primary_key=True)
    WCCID: Mapped[int | None] = mapped_column(Integer)
    WccRateType: Mapped[str | None] = mapped_column(String(20))
    WccStateID: Mapped[int | None] = mapped_column(Integer)
    WccRate: Mapped[float | None] = mapped_column(Float)
    WccContractWith_PayrollCoID: Mapped[int | None] = mapped_column(Integer)
    WccRateActive: Mapped[bool | None] = mapped_column(Boolean)
    WccCoExpPerDiemPerHr: Mapped[float | None] = mapped_column(Numeric(19, 4))   # UpdateNewPerDiem: the per diem rate per hour
    # frmWccRatesEdit (S Admin Wcc Rates / Office Staff Notes Wcc Tracking): the rate's cost build-up, notes, yearly history, Hide
    WccStateRate: Mapped[float | None] = mapped_column(Float)
    WccPenalty: Mapped[float | None] = mapped_column(Float)
    WccMLSCost: Mapped[float | None] = mapped_column(Float)
    WccMLSMarkup: Mapped[float | None] = mapped_column(Float)
    WccSS: Mapped[float | None] = mapped_column(Float)
    WccMed: Mapped[float | None] = mapped_column(Float)
    WccStateUI: Mapped[float | None] = mapped_column(Float)
    WccEMAC: Mapped[float | None] = mapped_column(Float)
    WccFedUI: Mapped[float | None] = mapped_column(Float)
    WccBaseNumber: Mapped[float | None] = mapped_column(Float)
    WccNotes: Mapped[str | None] = mapped_column(Text)
    WccRate2015: Mapped[float | None] = mapped_column(Float)
    WccRate2016: Mapped[float | None] = mapped_column(Float)
    WccRate2017: Mapped[float | None] = mapped_column(Float)
    WccRate2018: Mapped[float | None] = mapped_column(Float)
    WccRate2019: Mapped[float | None] = mapped_column(Float)
    WccRate2020: Mapped[float | None] = mapped_column(Float)
    WccRate2021: Mapped[float | None] = mapped_column(Float)
    WccRate2022: Mapped[float | None] = mapped_column(Float)
    WccRate2023: Mapped[float | None] = mapped_column(Float)
    WccRate2024: Mapped[float | None] = mapped_column(Float)
    WccRate2025: Mapped[float | None] = mapped_column(Float)
    WccRateHide: Mapped[bool | None] = mapped_column(Boolean)


class WccRatesAudit(Base):
    """tblWccRatesAudit - basAudit AuditAppend / AuditExecute rows for tblWccRates (Insert / Update / Delete by frmWccRatesEdit):
    the stamp, the type, the user and a copy of the tblWccRates row."""

    __tablename__ = "tblWccRatesAudit"
    WccRatesAuditID: Mapped[int] = mapped_column(Integer, primary_key=True)
    AuditTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    AuditType: Mapped[str | None] = mapped_column(String(6))
    AuditUserName: Mapped[str | None] = mapped_column(String(30))
    WccRateID: Mapped[int | None] = mapped_column(Integer)
    WCCID: Mapped[int | None] = mapped_column(Integer)
    WccRateType: Mapped[str | None] = mapped_column(String(255))
    WccStateID: Mapped[int | None] = mapped_column(Integer)
    WccRate: Mapped[float | None] = mapped_column(Float)
    WccContractWith_PayrollCoID: Mapped[int | None] = mapped_column(Integer)
    WccRateActive: Mapped[bool | None] = mapped_column(Boolean)
    WccCoExpPerDiemPerHr: Mapped[float | None] = mapped_column(Numeric(19, 4))
    WccStateRate: Mapped[float | None] = mapped_column(Float)
    WccPenalty: Mapped[float | None] = mapped_column(Float)
    WccMLSCost: Mapped[float | None] = mapped_column(Float)
    WccMLSMarkup: Mapped[int | None] = mapped_column(Integer)   # int in tblWccRatesAudit (float in tblWccRates)
    WccSS: Mapped[float | None] = mapped_column(Float)
    WccMed: Mapped[float | None] = mapped_column(Float)
    WccStateUI: Mapped[float | None] = mapped_column(Float)
    WccEMAC: Mapped[float | None] = mapped_column(Float)
    WccFedUI: Mapped[float | None] = mapped_column(Float)
    WccBaseNumber: Mapped[float | None] = mapped_column(Float)
    WccNotes: Mapped[str | None] = mapped_column(Text)
    WccRate2015: Mapped[float | None] = mapped_column(Float)
    WccRate2016: Mapped[float | None] = mapped_column(Float)
    WccRate2017: Mapped[float | None] = mapped_column(Float)
    WccRate2018: Mapped[float | None] = mapped_column(Float)
    WccRate2019: Mapped[float | None] = mapped_column(Float)
    WccRate2020: Mapped[float | None] = mapped_column(Float)
    WccRate2021: Mapped[float | None] = mapped_column(Float)
    WccRate2022: Mapped[float | None] = mapped_column(Float)
    WccRate2023: Mapped[float | None] = mapped_column(Float)
    WccRate2024: Mapped[float | None] = mapped_column(Float)
    WccRate2025: Mapped[float | None] = mapped_column(Float)
    WccRateHide: Mapped[bool | None] = mapped_column(Boolean)


class PullDownResearch(Base):
    """tblPullDownResearch - the RE-SEARCH links per screen (frmWccRatesEdit lstResearch)."""

    __tablename__ = "tblPullDownResearch"
    PullDownResearchID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownResearchObjectName: Mapped[str | None] = mapped_column(String(255))
    PullDownResearch: Mapped[str | None] = mapped_column(String(255))
    PullDownResearchDescription: Mapped[str | None] = mapped_column(String(255))
    PullDownResearchAddress: Mapped[str | None] = mapped_column(String(255))
    PullDownResearchSort: Mapped[int | None] = mapped_column(Integer)
    PullDownResearchActive: Mapped[bool | None] = mapped_column(Boolean)


class SettingsBE(Base):
    """SettingsBE - ONLY the two Wcc Rates texts (Notes and the rates file path). The table's other columns (passwords, logins
    and the rest) are deliberately not mapped and never read."""

    __tablename__ = "SettingsBE"
    SettingsBEID: Mapped[int] = mapped_column(Integer, primary_key=True)
    WccRatesNotes: Mapped[str | None] = mapped_column(Text)
    WCCRatesFilePath: Mapped[str | None] = mapped_column(Text)
    BCCEmail: Mapped[str | None] = mapped_column(String(255))   # SendOutlookMessage: every Outlook send is BCC'd here
    # round 26 (the report's MA / Others WC toggle - GetMAOthersWCReportStates / StateIDs): NOT approved, demo / isolated tests only
    MAOthersWCReportStates = None if _PRODUCTION else mapped_column(String(255))
    MAOthersWCReportStateIDs = None if _PRODUCTION else mapped_column(String(255))


class CustomerBillRate(Base):
    """tblCustomerBillRates - the customer's grade/bill-rate list (the Access Bill Rates mini-sheet,
    and the Grade Change double-click re-derives Bill Rate from it)."""

    __tablename__ = "tblCustomerBillRates"
    CustomerBillRateID: Mapped[int] = mapped_column(Integer, primary_key=True)
    CustomerID: Mapped[int | None] = mapped_column(Integer)
    BillRateGrade: Mapped[str | None] = mapped_column(String(20))
    BillRate: Mapped[float | None] = mapped_column(Numeric(10, 2))
    BillRateNote: Mapped[str | None] = mapped_column(Text)
    BillRateUserName: Mapped[str | None] = mapped_column(String(50))
    BillRateTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    BillRateSort: Mapped[int | None] = mapped_column(Integer)
    BillRateActive: Mapped[bool | None] = mapped_column(Boolean)


class QBOpenInvoice(Base):
    """tblQBOpenInvoices - the QuickBooks open-invoice list the office imports (approved in round 72, five columns only): the
    This Week header reads it exactly as cboCustomerSelectDropDown_AfterUpdate does - Oldest Invoice = DMax("Aging") of the
    customer, Total Owed = the OpenBalance of the customer's summary row (TotalDesc not Null and not 'TOTAL'). Access deletes
    and re-imports the whole list (new ids each time): a rebuild table for the synchronization (syncagent.REBUILD_TABLES)."""

    __tablename__ = "tblQBOpenInvoices"
    QBOpenInvoicesID: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    CustomerID: Mapped[int | None] = mapped_column(Integer, index=True)
    TotalDesc: Mapped[str | None] = mapped_column(String(255))
    Aging: Mapped[int | None] = mapped_column(Integer)
    OpenBalance: Mapped[float | None] = mapped_column(Numeric(19, 4))


class ProjectWeek(Base):
    """tblProjectWeeks - DeleteProjectWeek removes a project's week when its last assignment goes."""

    __tablename__ = "tblProjectWeeks"
    ProjectWeekID: Mapped[int] = mapped_column(Integer, primary_key=True)
    ProjectID: Mapped[int | None] = mapped_column(Integer)
    AssignWeek: Mapped[int | None] = mapped_column(Integer)
    AssignYear: Mapped[int | None] = mapped_column(Integer)
    WeekEndingDate: Mapped[datetime | None] = mapped_column(DateTime)


class PullDownCallNumber(Base):
    __tablename__ = "tblPullDownCallNumbers"
    PullDownCallNumberID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownCallNumber: Mapped[str | None] = mapped_column(String(50))
    PullDownCallNumberDesc: Mapped[str | None] = mapped_column(String(255))
    PullDownCallNumberSort: Mapped[int | None] = mapped_column(Integer)


class PullDownInterviewNumber(Base):
    __tablename__ = "tblPullDownInterviewNumbers"
    PullDownInterviewNumberID: Mapped[int] = mapped_column(Integer, primary_key=True)
    PullDownInterviewNumber: Mapped[str | None] = mapped_column(String(50))
    PullDownInterviewNumberDesc: Mapped[str | None] = mapped_column(String(255))
    PullDownInterviewNumberSort: Mapped[int | None] = mapped_column(Integer)


class EmployeeNote(Base):
    __tablename__ = "tblEmployeeNotes"
    EmployeeNoteID: Mapped[int] = mapped_column(Integer, primary_key=True)
    EmployeeID: Mapped[int] = mapped_column(ForeignKey("tblEmployee.EmployeeID", ondelete="CASCADE"))
    EmployeeNote: Mapped[str | None] = mapped_column(Text)            # Null allowed: review notes may carry only dates
    EmployeeNoteUserName: Mapped[str | None] = mapped_column(String(50))
    EmployeeNoteTimestamp: Mapped[datetime] = mapped_column(DateTime, default=now)
    EmployeeNoteTypeID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownEmployeeNoteTypes.PullDownEmployeeNoteTypeID"))
    EmployeeNoteCustomerID: Mapped[int | None] = mapped_column(ForeignKey("tblCustomer.CustomerID"))
    EmployeeNoteWeekEndingDate: Mapped[datetime | None] = mapped_column(DateTime)  # EmployeeNotes_Add from a day flag
    EmployeeNoteAssignmentDate: Mapped[datetime | None] = mapped_column(DateTime)
    # frmEmployeeNotesEdit reviews (note type 7): requested / scheduled / completed, and the review type
    EmployeeNoteReviewTypeID: Mapped[int | None] = mapped_column(Integer)
    EmployeeNoteReviewRequestDate: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeeNoteReviewScheduleDate: Mapped[datetime | None] = mapped_column(DateTime)
    EmployeeNoteReviewCompleteDate: Mapped[datetime | None] = mapped_column(DateTime)
    employee: Mapped[Employee] = relationship(back_populates="notes")
    note_type: Mapped[PullDownEmployeeNoteType | None] = relationship()


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------
class Customer(Base):
    __tablename__ = "tblCustomer"
    CustomerID: Mapped[int] = mapped_column(Integer, primary_key=True)
    # the Refresh / Refresh Job / Refresh Employee sources (qryTracking_Update*_Refresh)
    PayRateToBillRateMultiplierX1: Mapped[float | None] = mapped_column(Float)
    PayRateToBillRateMultiplierX2: Mapped[float | None] = mapped_column(Float)
    PayRateToBillRateMultiplierX3: Mapped[float | None] = mapped_column(Float)
    TotalByJobInvoice: Mapped[bool | None] = mapped_column(Boolean, default=False)        # chkTotalByJobInvoice
    SendTimesheetsWithInvoice: Mapped[bool | None] = mapped_column(Boolean, default=False)  # chkSendTimesheetsWithInvoice
    UseTextA: Mapped[bool | None] = mapped_column(Boolean, default=True)    # the customer allows hours/timesheet texts
    SendTimesheetsWithVerify: Mapped[bool | None] = mapped_column(Boolean, default=False)   # frmVerifySent: attach timesheets
    FlagshipCustomerID: Mapped[int | None] = mapped_column(Integer)          # contacts of the flagship customer also receive
    # the HDE payroll company's document links (header txtHLink* with suffix HDE)
    HLinkSalesContractHDE: Mapped[str | None] = mapped_column(Text)
    HLinkW9HDE: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDateHDE: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDateHDE: Mapped[str | None] = mapped_column(Text)
    # This Week header txtCustPaymentStatus (via tblPullDownCustPaymentStatusLocal) and frmNewAssignment: a customer's
    # first ever assignment sets CustPaymentStatusID = 3 (New) with a tblCustomerCustPaymentStatusNotes history row
    CustPaymentStatusID: Mapped[int | None] = mapped_column(Integer)
    # basMcLabor.CreateCustomerWeek: 0 = invoice numbers 01, 02 ... per year; N > 0 = numbers start at N * 53 + 1
    SegmentNumber: Mapped[int | None] = mapped_column(Integer, default=0)
    # frmContractReportSearch (qryContractReportSearchHolding_Append / Update*Alarm): the contract, W9, WC and GL
    # document links per payroll company (GS = no suffix) and the contract report fields
    ContractLocation: Mapped[str | None] = mapped_column(String(255))
    ContractReportNote: Mapped[str | None] = mapped_column(Text)
    ContractSalesmanID: Mapped[int | None] = mapped_column(Integer)
    CustInsuranceNote: Mapped[str | None] = mapped_column(Text)
    CustomerFolder: Mapped[str | None] = mapped_column(String(255))
    HunterID: Mapped[int | None] = mapped_column(Integer)
    HLinkSalesContract: Mapped[str | None] = mapped_column(Text)
    HLinkSalesContractAMP: Mapped[str | None] = mapped_column(Text)
    HLinkSalesContractHSG: Mapped[str | None] = mapped_column(Text)
    HLinkSalesContractIPG: Mapped[str | None] = mapped_column(Text)
    HLinkSalesContractISG: Mapped[str | None] = mapped_column(Text)
    HLinkSalesContractMLS: Mapped[str | None] = mapped_column(Text)
    HLinkSalesContractT_R: Mapped[str | None] = mapped_column(Text)
    HLinkW9: Mapped[str | None] = mapped_column(Text)
    HLinkW9AMP: Mapped[str | None] = mapped_column(Text)
    HLinkW9HSG: Mapped[str | None] = mapped_column(Text)
    HLinkW9IPG: Mapped[str | None] = mapped_column(Text)
    HLinkW9ISG: Mapped[str | None] = mapped_column(Text)
    HLinkW9MLS: Mapped[str | None] = mapped_column(Text)
    HLinkW9T_R: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDate: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDateAMP: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDateHSG: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDateIPG: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDateISG: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDateMLS: Mapped[str | None] = mapped_column(Text)
    HLinkWCxDateT_R: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDate: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDateAMP: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDateHSG: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDateIPG: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDateISG: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDateMLS: Mapped[str | None] = mapped_column(Text)
    HLinkGLxDateT_R: Mapped[str | None] = mapped_column(Text)
    CustBusName: Mapped[str] = mapped_column(String(150))
    Street: Mapped[str | None] = mapped_column(String(120))
    StateCityID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStateCities.PullDownStateCityID"))
    City: Mapped[str | None] = mapped_column(String(100))
    State: Mapped[str | None] = mapped_column(String(2))
    Zip: Mapped[str | None] = mapped_column(String(12))
    MailAddress: Mapped[str | None] = mapped_column(Text)   # the TrackingExport Customers sheet / job directions
    # round 16 (PENDING approval): the four customer imports
    if _PRODUCTION:   # needs separate authorization (config.UNAUTHORIZED_FIELDS): not mapped, never requested from SQL Server
        PPELoanAmount = None
        JobsSaved = None
    else:
        PPELoanAmount: Mapped[float | None] = mapped_column(Numeric(19, 4))
        JobsSaved: Mapped[int | None] = mapped_column(Integer)
    MailStreet = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    MailStateCityID = None if _PRODUCTION else mapped_column(Integer)   # PENDING approval: not mapped on real data
    MailCity = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    MailState = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    MailZip = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    Address = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    AllowContractWith_PayrollCoID = None if _PRODUCTION else mapped_column(Integer)   # PENDING approval: not mapped on real data
    CustomerUserFlag1 = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    CustomerUserFlag8 = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    WhereCustomerFoundID = None if _PRODUCTION else mapped_column(Integer)   # PENDING approval: not mapped on real data
    ImportNote = None if _PRODUCTION else mapped_column(Text)   # PENDING approval: not mapped on real data
    LegalStatusID = None if _PRODUCTION else mapped_column(Integer)   # PENDING approval: not mapped on real data
    InternetSalesReadyID = None if _PRODUCTION else mapped_column(Integer)   # PENDING approval: not mapped on real data
    InternetSalesReadyUserName = None if _PRODUCTION else mapped_column(String(255))   # PENDING approval: not mapped on real data
    InternetSalesReadyTimestamp = None if _PRODUCTION else mapped_column(DateTime)   # PENDING approval: not mapped on real data
    CustomerNoCommunication = None if _PRODUCTION else mapped_column(Boolean)   # PENDING approval: not mapped on real data
    CustomerLinkedInProfile = None if _PRODUCTION else mapped_column(Text)   # PENDING approval: not mapped on real data
    CustomerLicenseIssueDate = None if _PRODUCTION else mapped_column(DateTime)   # PENDING approval: not mapped on real data
    CustomerLicenseExpDate = None if _PRODUCTION else mapped_column(DateTime)   # PENDING approval: not mapped on real data
    # This Week's customer drop-down (qryTrackingEditCustomerSelectDropDown_Append: ProfileType 1 and Show In Tracking)
    CustomerProfileTypeID: Mapped[int | None] = mapped_column(Integer)   # not set by the website: the office default applies
    CustomerShowInTracking: Mapped[bool | None] = mapped_column(Boolean)
    CustomerIsSetUp: Mapped[bool | None] = mapped_column(Boolean)   # Customer Menu's Customer Setup popup (AR / Invoices / Verify Hours contacts)
    Phone: Mapped[str | None] = mapped_column(String(30))
    CustEmail: Mapped[str | None] = mapped_column(String(120))
    CustFaxNum: Mapped[str | None] = mapped_column(String(30))
    CustWebSiteHLink: Mapped[str | None] = mapped_column(String(200))
    CustStatusID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownCustStatus.PulldownCustStatusID"))
    CustomerTypeID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownCustomerTypes.PullDownCustomerTypeID"))
    SalesmanID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownSalesman.PullDownSalesmanID"))
    SalesStatusID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownSalesStatus.PullDownSalesStatusID"))
    CustContractWith_PayrollCoID: Mapped[int | None] = mapped_column(
        ForeignKey("tblPullDownContractWith_PayrollCo.PullDownContractWith_PayrollCoID")
    )
    ContractOnFile: Mapped[bool] = mapped_column(Boolean, default=False)
    ContractDate: Mapped[date | None] = mapped_column(Date)
    # Workers-comp / general-liability certificate expiry dates, one set per contract-with payroll
    # company (the Access Missing/Expired WC/GL checks; approved for the mirror 2026-12).
    WCxDate: Mapped[date | None] = mapped_column(Date)
    GLxDate: Mapped[date | None] = mapped_column(Date)
    WCxDateHDE: Mapped[date | None] = mapped_column(Date)
    GLxDateHDE: Mapped[date | None] = mapped_column(Date)
    WCxDateIPG: Mapped[date | None] = mapped_column(Date)
    GLxDateIPG: Mapped[date | None] = mapped_column(Date)
    WCxDateISG: Mapped[date | None] = mapped_column(Date)
    GLxDateISG: Mapped[date | None] = mapped_column(Date)
    WCxDateMLS: Mapped[date | None] = mapped_column(Date)
    GLxDateMLS: Mapped[date | None] = mapped_column(Date)
    WCxDateT_R: Mapped[date | None] = mapped_column(Date)
    GLxDateT_R: Mapped[date | None] = mapped_column(Date)
    WCxDateHSG: Mapped[date | None] = mapped_column(Date)
    GLxDateHSG: Mapped[date | None] = mapped_column(Date)
    WCxDateAMP: Mapped[date | None] = mapped_column(Date)
    GLxDateAMP: Mapped[date | None] = mapped_column(Date)
    CreditLimit: Mapped[float | None] = mapped_column(Numeric(12, 2))
    RevenuePerYear: Mapped[float | None] = mapped_column(Numeric(14, 2))
    LaborRateAFrom: Mapped[float | None] = mapped_column(Numeric(10, 2))
    LaborRateATo: Mapped[float | None] = mapped_column(Numeric(10, 2))
    LaborRateBFrom: Mapped[float | None] = mapped_column(Numeric(10, 2))
    LaborRateBTo: Mapped[float | None] = mapped_column(Numeric(10, 2))
    BillRateOTMultiplier: Mapped[float | None] = mapped_column(Float, default=1.5)
    Industry: Mapped[str | None] = mapped_column(String(100))
    EmployeeSize: Mapped[str | None] = mapped_column(String(50))
    CustomerDescription: Mapped[str | None] = mapped_column(Text)
    CustomerNote: Mapped[str | None] = mapped_column(Text)
    InvoiceNote: Mapped[str | None] = mapped_column(Text)
    CollectionsNote: Mapped[str | None] = mapped_column(Text)
    OnHold: Mapped[bool] = mapped_column(Boolean, default=False)
    FutureSales: Mapped[bool] = mapped_column(Boolean, default=False)
    FutureCall: Mapped[date | None] = mapped_column(Date)
    CustomerLicenseNumber: Mapped[str | None] = mapped_column(String(50))
    CustEntryUserName: Mapped[str | None] = mapped_column(String(50))
    CustEntryTimestamp: Mapped[datetime] = mapped_column(DateTime, default=now)

    status: Mapped[PullDownCustStatus | None] = relationship()
    customer_type: Mapped[PullDownCustomerType | None] = relationship()
    salesman: Mapped[PullDownSalesman | None] = relationship()
    sales_status: Mapped[PullDownSalesStatus | None] = relationship()
    payroll_co: Mapped[PullDownContractWithPayrollCo | None] = relationship()
    contacts: Mapped[list[CustomerContact]] = relationship(back_populates="customer", cascade="all, delete-orphan")
    notes: Mapped[list[CustomerNote]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", order_by="desc(CustomerNote.CustomerNoteTimestamp)"
    )
    projects: Mapped[list[Project]] = relationship(back_populates="customer")


class CustomerContact(Base):
    __tablename__ = "tblCustomerContacts"
    CustomerContactID: Mapped[int] = mapped_column(Integer, primary_key=True)
    CustomerID: Mapped[int] = mapped_column(ForeignKey("tblCustomer.CustomerID", ondelete="CASCADE"))
    CustomerContactPriority: Mapped[int] = mapped_column(Integer, default=1)
    CustomerContactFName: Mapped[str | None] = mapped_column(String(50))
    CustomerContactLName: Mapped[str | None] = mapped_column(String(50))   # Null in Access for Info / B2B contacts
    CustomerContactTitleID: Mapped[int | None] = mapped_column(
        ForeignKey("tblPullDownCustomerContactTitles.PullDownCustomerContactTitleID")
    )
    CustomerContactEmail: Mapped[str | None] = mapped_column(String(120))
    CustomerContactCell: Mapped[str | None] = mapped_column(String(30))
    CustomerContactOfficePhone: Mapped[str | None] = mapped_column(String(30))
    CustomerContactNotes: Mapped[str | None] = mapped_column(Text)
    # round 16 (PENDING approval): the customer imports
    if _PRODUCTION:   # needs separate authorization (config.UNAUTHORIZED_FIELDS): not mapped, never requested from SQL Server
        CustomerContactCellCarrierID = None
        CustomerContactTextMsgAddress = None
        CustomerContactLinkedInProfile = None
    else:
        CustomerContactCellCarrierID: Mapped[int | None] = mapped_column(Integer)
        CustomerContactTextMsgAddress: Mapped[str | None] = mapped_column(String(255))
        CustomerContactLinkedInProfile: Mapped[str | None] = mapped_column(Text)
    CustomerContactSort: Mapped[int | None] = mapped_column(Integer)   # approved in round 71 (item I9): the Co Contacts Sort field and the Access contact order
    # the This Week Cust Contact Kickbacks process (Set to Kickback)
    CustomerContactKickback: Mapped[bool | None] = mapped_column(Boolean)
    CustomerContactKickbackTimes: Mapped[int | None] = mapped_column(Integer)
    CustomerContactUserName: Mapped[str | None] = mapped_column(String(50))
    CustomerContactTimestamp: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer: Mapped[Customer] = relationship(back_populates="contacts")
    title: Mapped[PullDownCustomerContactTitle | None] = relationship()


class CustomerNote(Base):
    __tablename__ = "tblCustomerNotes"
    CustomerNoteID: Mapped[int] = mapped_column(Integer, primary_key=True)
    CustomerID: Mapped[int] = mapped_column(ForeignKey("tblCustomer.CustomerID", ondelete="CASCADE"))
    CustomerNote: Mapped[str] = mapped_column(Text)
    CustomerNoteUserName: Mapped[str | None] = mapped_column(String(50))
    CustomerNoteTimestamp: Mapped[datetime] = mapped_column(DateTime, default=now)
    CustomerNoteActive: Mapped[bool] = mapped_column(Boolean, default=True)
    customer: Mapped[Customer] = relationship(back_populates="notes")


# --------------------------------------------------------------------------
# Projects (jobs)
# --------------------------------------------------------------------------
class Project(Base):
    __tablename__ = "tblProject"
    ProjectID: Mapped[int] = mapped_column(Integer, primary_key=True)
    # the Refresh / Refresh Job / Refresh Employee sources (qryTracking_Update*_Refresh)
    ExpenseTypeID: Mapped[int | None] = mapped_column(Integer)
    ExpensePayRate: Mapped[float | None] = mapped_column(Numeric(12, 4))
    ExpenseBillRate: Mapped[float | None] = mapped_column(Numeric(12, 4))
    CustomerID: Mapped[int] = mapped_column(ForeignKey("tblCustomer.CustomerID"))
    SiteName: Mapped[str] = mapped_column(String(150))
    SiteStreet: Mapped[str | None] = mapped_column(String(120))
    SiteStateCityID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStateCities.PullDownStateCityID"))
    if _PRODUCTION:
        # production derives the site city/state from SiteStateCityID
        SiteCity: Mapped[str | None] = column_property(
            select(PullDownStateCity.City).where(PullDownStateCity.PullDownStateCityID == SiteStateCityID).scalar_subquery()
        )
        SiteState: Mapped[str | None] = column_property(
            select(PullDownState.PullDownState)
            .join(PullDownStateCity, PullDownStateCity.StateID == PullDownState.PullDownStateID)
            .where(PullDownStateCity.PullDownStateCityID == SiteStateCityID).scalar_subquery()
        )
    else:
        SiteCity: Mapped[str | None] = mapped_column(String(100))
        SiteState: Mapped[str | None] = mapped_column(String(2))
    SiteZip: Mapped[str | None] = mapped_column(String(12))
    StartDate: Mapped[date | None] = mapped_column(Date)
    EndDate: Mapped[date | None] = mapped_column(Date)
    ProjStatusID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownProjStatus.PullDownProjStatusID"))
    ProjectWCCID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownWCC.PullDownWCCID"))
    ProjNote: Mapped[str | None] = mapped_column(Text)
    ProjOfficeNote: Mapped[str | None] = mapped_column(Text)
    JobNote: Mapped[str | None] = mapped_column(Text)
    ProjStartTime: Mapped[str | None] = mapped_column(String(20))
    # invoice ordering / exclusions and the job-info pop-up (txtSpare20_Click)
    ProjectSort: Mapped[int | None] = mapped_column(Integer)
    DoNotShowOnInvoice: Mapped[bool | None] = mapped_column(Boolean, default=False)
    DoNotShowInTracking: Mapped[bool | None] = mapped_column(Boolean)   # cboProjectSelectDropDown hides it without "All Jobs in Tracking"
    ExcludeSalesTax: Mapped[bool | None] = mapped_column(Boolean, default=False)
    SiteForemanID: Mapped[int | None] = mapped_column(Integer)
    ProjectGeneralContractorID: Mapped[int | None] = mapped_column(Integer)
    GCVerifyMethodID: Mapped[int | None] = mapped_column(Integer)
    GCVerifyUserName: Mapped[str | None] = mapped_column(String(50))
    GCVerifyTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    OCIPJob: Mapped[bool] = mapped_column(Boolean, default=False)
    RateJob: Mapped[bool] = mapped_column(Boolean, default=False)
    ShiftDifferential: Mapped[bool] = mapped_column(Boolean, default=False)
    JobBeingManned: Mapped[bool] = mapped_column(Boolean, default=False)
    IgnoreAutoWCCPerDiemRate: Mapped[bool | None] = mapped_column(Boolean, default=False)   # frmTransferEmployee per diem test
    GCOnSite: Mapped[bool] = mapped_column(Boolean, default=False)
    ARateQty: Mapped[int] = mapped_column(Integer, default=0)
    BRateQty: Mapped[int] = mapped_column(Integer, default=0)
    CRateQty: Mapped[int] = mapped_column(Integer, default=0)
    NumberOfEmployees: Mapped[int] = mapped_column(Integer, default=0)
    ContractAmount: Mapped[float | None] = mapped_column(Numeric(14, 2))
    ContractTotalPayments: Mapped[float | None] = mapped_column(Numeric(14, 2))
    ContractBalanceOwed: Mapped[float | None] = mapped_column(Numeric(14, 2))
    CustomerContact: Mapped[str | None] = mapped_column(String(100))
    CustomerPhone: Mapped[str | None] = mapped_column(String(30))
    CustomerEmail: Mapped[str | None] = mapped_column(String(120))
    ParentProjectID: Mapped[int | None] = mapped_column(ForeignKey("tblProject.ProjectID"))
    ProjectEntryUserName: Mapped[str | None] = mapped_column(String(50))
    ProjectEntryTimestamp: Mapped[datetime] = mapped_column(DateTime, default=now)

    customer: Mapped[Customer] = relationship(back_populates="projects")
    status: Mapped[PullDownProjStatus | None] = relationship()
    wcc: Mapped[PullDownWCC | None] = relationship()
    tracking: Mapped[list[Tracking]] = relationship(back_populates="project")


# --------------------------------------------------------------------------
# Tracking - a weekly assignment of an employee to a customer project
# --------------------------------------------------------------------------
class Tracking(Base):
    __tablename__ = "tblTracking"
    TrackingID: Mapped[int] = mapped_column(Integer, primary_key=True)
    # the Refresh / Refresh Job / Refresh Employee sources (qryTracking_Update*_Refresh)
    CoExpOther3PerHr: Mapped[float | None] = mapped_column(Numeric(12, 4))
    FaceMeeting: Mapped[bool | None] = mapped_column(Boolean)
    ExpenseTypeID: Mapped[int | None] = mapped_column(Integer)
    JobBeingManned: Mapped[bool | None] = mapped_column(Boolean)
    CustomerID: Mapped[int] = mapped_column(ForeignKey("tblCustomer.CustomerID"))
    EmployeeID: Mapped[int] = mapped_column(ForeignKey("tblEmployee.EmployeeID"))
    ProjectID: Mapped[int] = mapped_column(ForeignKey("tblProject.ProjectID"))
    AssignWeek: Mapped[int] = mapped_column(Integer)
    AssignYear: Mapped[int] = mapped_column(Integer)
    WeekEndingDate: Mapped[date] = mapped_column(Date)
    PayrollCoOnSiteID: Mapped[int | None] = mapped_column(
        ForeignKey("tblPullDownPayrollCoOnSite.PullDownPayrollCoOnSiteID")
    )
    PayrollCoOnSiteColorID: Mapped[int | None] = mapped_column(Integer)  # the row's payroll-co color (tblPullDownColors)
    SiteStateID: Mapped[int | None] = mapped_column(Integer)  # the job site state (sick-time accrual rate)
    CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax: Mapped[float | None] = mapped_column(Numeric(12, 4))
    EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax: Mapped[float | None] = mapped_column(Numeric(12, 4))
    WccCode_WccTracking: Mapped[float | None] = mapped_column(Numeric(12, 4))
    HLinkTimesheet: Mapped[str | None] = mapped_column(String(255))        # office timesheet file link (HL)
    HLinkTimesheetColor: Mapped[str | None] = mapped_column(String(20))    # SetHLinkTimesheetColor
    HLinkTimesheetCV: Mapped[str | None] = mapped_column(String(255))      # the CV timesheet link (HL CV)
    HLinkTimesheetColorCV: Mapped[str | None] = mapped_column(String(20))
    SendLiveCheckColor: Mapped[str | None] = mapped_column(String(20))     # cmdSendLiveCheck: 'Red'
    CustPhone: Mapped[str | None] = mapped_column(String(30))              # the customer phone copied onto the assignment
    PayrollChangeColor: Mapped[str | None] = mapped_column(String(20))     # SetPayrollChangeColor("Green")
    PayRate: Mapped[float | None] = mapped_column(Numeric(10, 2), default=0)  # Null allowed: the office Refresh queries write Null
    OTPayRate: Mapped[float | None] = mapped_column(Numeric(10, 2), default=0)  # Null allowed: the office Refresh queries write Null
    BillRate: Mapped[float | None] = mapped_column(Numeric(10, 2), default=0)  # Null allowed: the office Refresh queries write Null
    BillRateOT: Mapped[float | None] = mapped_column(Numeric(10, 2), default=0)  # Null allowed: the office Refresh queries write Null
    SatHours: Mapped[float | None] = mapped_column(Float)   # Null until hours are in (All Hours Not In)
    SunHours: Mapped[float | None] = mapped_column(Float)   # Null until hours are in (All Hours Not In)
    MonHours: Mapped[float | None] = mapped_column(Float)   # Null until hours are in (All Hours Not In)
    TueHours: Mapped[float | None] = mapped_column(Float)   # Null until hours are in (All Hours Not In)
    WedHours: Mapped[float | None] = mapped_column(Float)   # Null until hours are in (All Hours Not In)
    ThuHours: Mapped[float | None] = mapped_column(Float)   # Null until hours are in (All Hours Not In)
    FriHours: Mapped[float | None] = mapped_column(Float)   # Null until hours are in (All Hours Not In)
    # The seven per-day status flags of the Access tracking grid (tblPullDownStatusFlag); all exist
    # in the office SQL tblTracking and are approved for the mirror (required_schema.json).
    SatStatusFlagID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStatusFlag.PullDownStatusFlagID"))
    SunStatusFlagID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStatusFlag.PullDownStatusFlagID"))
    MonStatusFlagID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStatusFlag.PullDownStatusFlagID"))
    TueStatusFlagID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStatusFlag.PullDownStatusFlagID"))
    WedStatusFlagID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStatusFlag.PullDownStatusFlagID"))
    ThuStatusFlagID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStatusFlag.PullDownStatusFlagID"))
    FriStatusFlagID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownStatusFlag.PullDownStatusFlagID"))
    TotalHours: Mapped[float | None] = mapped_column(Float, default=0)   # Null allowed: the office has assignments with no Total Hours (shown blank)
    RegularHours: Mapped[float] = mapped_column(Float, default=0)
    OvertimeHours: Mapped[float] = mapped_column(Float, default=0)
    InvoiceAmount: Mapped[float | None] = mapped_column(Numeric(19, 4), default=0)   # money; nullable as on the office server (round 72: an empty amount is a blank cell)
    EmGrossPayroll: Mapped[float] = mapped_column(Numeric(19, 4), default=0)  # money
    CalcProfitMargin: Mapped[float | None] = mapped_column(Float)
    WCC: Mapped[str | None] = mapped_column(String(20))
    Grade: Mapped[str | None] = mapped_column(String(5))
    HoursNote: Mapped[str | None] = mapped_column(Text)
    DirectionsSentEmail: Mapped[bool] = mapped_column(Boolean, default=False)
    DirectionsSentText: Mapped[bool] = mapped_column(Boolean, default=False)
    DirVerified: Mapped[bool] = mapped_column(Boolean, default=False)
    PayrollInfoSent: Mapped[bool | None] = mapped_column(Boolean, default=False)
    # Round 67 (approved 2026-12-22): the values the office saved ON the assignment. Access's This Week shows and sorts by
    # these (tblTracking.*), not by the current employee / job record. Nullable: a mirror row stays NULL until the next
    # synchronization fills it, and the page then falls back to the current record.
    EmFirstName: Mapped[str | None] = mapped_column(String(255))
    EmLastName: Mapped[str | None] = mapped_column(String(255))
    EmMiddle: Mapped[str | None] = mapped_column(String(255))
    SiteName: Mapped[str | None] = mapped_column(String(255))
    SiteState: Mapped[str | None] = mapped_column(String(255))
    PayrollCoOnSiteInitials: Mapped[str | None] = mapped_column(String(255))
    GradePrefix: Mapped[str | None] = mapped_column(String(255))
    GradeSuffix: Mapped[str | None] = mapped_column(String(255))
    OCIPJob: Mapped[bool | None] = mapped_column(Boolean)
    RateJob: Mapped[bool | None] = mapped_column(Boolean)
    ShiftDifferential: Mapped[bool | None] = mapped_column(Boolean)
    # Round 72 (approved 2026-12-28): the city and mobile number saved ON the assignment - the City and Cell # columns of This Week
    EmCity: Mapped[str | None] = mapped_column(String(255))
    EmMobilePhone: Mapped[str | None] = mapped_column(String(255))
    Placeholder: Mapped[bool] = mapped_column(Boolean, default=False)
    AssignmentUserName: Mapped[str | None] = mapped_column(String(50))
    AssignmentTimestamp: Mapped[datetime] = mapped_column(DateTime, default=now)
    # --- the remaining Access tracking-grid columns, approved for the mirror 2026-12 (all nullable;
    # the office system fills them, the website displays them; see required_schema.json) ---
    JobApplicationStatusDesc: Mapped[str | None] = mapped_column(String(60))
    OSHA10StatusDesc: Mapped[str | None] = mapped_column(String(60))
    HealthInsuranceDesc: Mapped[str | None] = mapped_column(String(60))
    WCCDesc: Mapped[str | None] = mapped_column(String(100))
    ExpenseType: Mapped[str | None] = mapped_column(String(60))
    GradeChange: Mapped[str | None] = mapped_column(String(20))
    Semus: Mapped[str | None] = mapped_column(String(5))
    TimeTextSummary: Mapped[str | None] = mapped_column(Text)
    TimeTextUserDate: Mapped[str | None] = mapped_column(Text)
    TextVerified: Mapped[str | None] = mapped_column(String(10))   # nvarchar on the office server (shows as the TV mark)
    SmartPhone: Mapped[str | None] = mapped_column(String(10))      # nvarchar on the office server (shows as the S P mark)
    TrackMargin: Mapped[float | None] = mapped_column(Float)
    TrackMarginCostPerHr: Mapped[float | None] = mapped_column(Float)
    WccCode: Mapped[float | None] = mapped_column(Float)
    WccTracking: Mapped[float | None] = mapped_column(Float)
    CoExpHealthInsPerHr: Mapped[float | None] = mapped_column(Float)
    CoExpTravelPerHr: Mapped[float | None] = mapped_column(Float)
    CoExpVacationPerHr: Mapped[float | None] = mapped_column(Float)
    CoExpHolidaysPerHr: Mapped[float | None] = mapped_column(Float)
    CoExpSchoolingPerHr: Mapped[float | None] = mapped_column(Float)
    CoExpToolsPerHr: Mapped[float | None] = mapped_column(Float)
    CoExpParkingPerHr: Mapped[float | None] = mapped_column(Float)
    CoExpSpare1PerHr: Mapped[float | None] = mapped_column(Float)
    CoExpSpare2PerHr: Mapped[float | None] = mapped_column(Float)
    SickTime: Mapped[float | None] = mapped_column(Float)
    AccumulatedReferral: Mapped[float | None] = mapped_column(Float)
    AgencyReferralRatePerHr: Mapped[float | None] = mapped_column(Float)
    EmployeeReferralRatePerHr: Mapped[float | None] = mapped_column(Float)
    CostPerHrWithOhWccCode: Mapped[float | None] = mapped_column(Float)
    CostPerHrWithOhWccTracking: Mapped[float | None] = mapped_column(Float)
    TotalPayrollWccCode: Mapped[float | None] = mapped_column(Float)
    TotalPayrollWccTracking: Mapped[float | None] = mapped_column(Float)
    TotalBenPerHr: Mapped[float | None] = mapped_column(Float)
    TotalBenAndReferralPerHr: Mapped[float | None] = mapped_column(Float)
    TotalBenCostsPerWeek: Mapped[float | None] = mapped_column(Float)
    TotalReferralAndBenCostPerWeek: Mapped[float | None] = mapped_column(Float)
    TotalReferralCostPaidToAgent: Mapped[float | None] = mapped_column(Float)
    WccCodeProfit: Mapped[float | None] = mapped_column(Float)
    WccTrackingProfit: Mapped[float | None] = mapped_column(Float)
    S2ID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownS2.PullDownS2ID"))
    ReferralAgencyID: Mapped[int | None] = mapped_column(ForeignKey("tblPullDownReferralAgencies.PullDownReferralAgencyID"))
    ReferrerEmployeeID: Mapped[int | None] = mapped_column(Integer)
    AccumulatedReferralEmployeeID: Mapped[int | None] = mapped_column(Integer)
    AccumulatedReferralStartDate: Mapped[date | None] = mapped_column(Date)
    VerifySentUserName: Mapped[str | None] = mapped_column(String(50))
    VerifySentTimestamp: Mapped[datetime | None] = mapped_column(DateTime)
    AutoTextUserName1: Mapped[str | None] = mapped_column(String(50))
    AutoTextTimestamp1: Mapped[datetime | None] = mapped_column(DateTime)
    AutoTextUserName2: Mapped[str | None] = mapped_column(String(50))
    AutoTextTimestamp2: Mapped[datetime | None] = mapped_column(DateTime)
    S2IDUserName: Mapped[str | None] = mapped_column(String(50))
    S2IDTimestamp: Mapped[datetime | None] = mapped_column(DateTime)

    s2: Mapped[PullDownS2 | None] = relationship()
    referral_agency: Mapped[PullDownReferralAgency | None] = relationship()

    customer: Mapped[Customer] = relationship()
    employee: Mapped[Employee] = relationship()
    project: Mapped[Project] = relationship(back_populates="tracking")
    payroll_co_on_site: Mapped[PullDownPayrollCoOnSite | None] = relationship()

    def recompute(self, *, sick_rate_hours: int | None = None, exclude_sick: bool = False,
                  regular_override: float | None = None) -> None:
        """The Access frmTrackingEditHolding.DoCalculations, line for line.

        sick_rate_hours = tblPullDownStates.PullDownStateWorkHoursFor1SickTimeHour of the site state,
        exclude_sick = tblEmployee.ExcludeSickTime, regular_override = the double-click Regular Hours
        override (DoCalculations then starts at StartRegularHours). Null semantics follow VBA: a Null
        multiplier makes its product Null; Nz() turns Nulls into 0 only where the VBA uses Nz."""
        def f(v):
            return None if v is None else float(v)

        def nz(v):
            return 0.0 if v is None else float(v)

        def mul(*xs):
            out = 1.0
            for x in xs:
                if x is None:
                    return None
                out *= float(x)
            return out

        def round_larger(v, places=2):
            # basRoundToLarger: Excel-style round half away from zero (not banker's rounding)
            if v is None:
                return None
            from decimal import ROUND_HALF_UP, Decimal

            return float(Decimal(str(v)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))

        total = sum(nz(x) for x in (self.SatHours, self.SunHours, self.MonHours, self.TueHours,
                                    self.WedHours, self.ThuHours, self.FriHours))
        self.TotalHours = round(total, 2)
        if regular_override is not None:
            self.RegularHours = float(regular_override)
        else:
            self.RegularHours = 40.0 if total > 40 else total
        reg = nz(self.RegularHours)
        self.OvertimeHours = round_larger(total - reg, 2) if total > reg else 0.0
        ot = nz(self.OvertimeHours)

        pay, ot_pay = f(self.PayRate), f(self.OTPayRate)
        bill, ot_bill = f(self.BillRate), f(self.BillRateOT)
        wcc_code, wcc_track = f(self.WccCode), f(self.WccTracking)

        self.CostPerHrWithOhWccCode = mul(pay, wcc_code)
        self.CostPerHrWithOhWccTracking = mul(pay, wcc_track)
        cc, ct = self.CostPerHrWithOhWccCode, self.CostPerHrWithOhWccTracking
        self.TotalPayrollWccCode = nz(mul(reg, cc)) + nz(mul(ot, cc, 1.5))
        self.TotalPayrollWccTracking = nz(mul(reg, ct)) + nz(mul(ot, ct, 1.5))
        self.EmGrossPayroll = round(nz(mul(reg, pay)) + nz(mul(ot, ot_pay)), 4)   # Access: unrounded into a money column (4 dp)
        self.InvoiceAmount = round(nz(mul(reg, bill)) + nz(mul(ot, ot_bill)), 4)    # Access: unrounded into a money column (4 dp)

        partial = sum(nz(getattr(self, k, None)) for k in (
            "AgencyReferralRatePerHr", "CoExpHealthInsPerHr", "EmployeeReferralRatePerHr", "AccumulatedReferral",
            "CoExpTravelPerHr", "CoExpHolidaysPerHr", "CoExpVacationPerHr", "CoExpSchoolingPerHr",
            "CoExpToolsPerHr", "CoExpSpare1PerHr", "CoExpSpare2PerHr", "CoExpParkingPerHr"))
        if getattr(self, "ExpenseType", None) is not None or exclude_sick:
            sick = None
        elif not sick_rate_hours:
            sick = 0.0
        else:
            base = mul(pay, wcc_track)
            sick = None if base is None else (base + partial + 1) / float(sick_rate_hours)
        self.SickTime = sick
        self.TotalBenAndReferralPerHr = partial + nz(sick)
        ben = (partial - nz(getattr(self, "AgencyReferralRatePerHr", None))) + nz(sick)
        self.TotalBenPerHr = ben
        self.TotalBenCostsPerWeek = nz(mul(reg, ben)) + nz(mul(ot, ben, 1.5))
        agency = f(getattr(self, "AgencyReferralRatePerHr", None))
        self.TotalReferralCostPaidToAgent = nz(mul(reg, agency)) + nz(mul(ot, agency, 1.5))
        travel = f(getattr(self, "CoExpTravelPerHr", None))
        self.CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax = nz(mul(reg, travel)) + nz(mul(ot, travel, 1.5))
        emref = f(getattr(self, "EmployeeReferralRatePerHr", None))
        self.EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax = nz(mul(reg, emref)) + nz(mul(ot, emref, 1.5))
        self.TotalReferralAndBenCostPerWeek = nz(self.TotalBenCostsPerWeek) + nz(self.TotalReferralCostPaidToAgent)
        self.WccCodeProfit = nz(self.InvoiceAmount) - nz(self.TotalPayrollWccCode) - nz(self.TotalReferralAndBenCostPerWeek)
        self.WccTrackingProfit = nz(self.InvoiceAmount) - nz(self.TotalPayrollWccTracking) - nz(self.TotalReferralAndBenCostPerWeek)
        self.TrackMarginCostPerHr = nz(bill) - nz(ct) - nz(self.TotalBenAndReferralPerHr)
        if nz(bill) > 0:
            base = mul(pay, wcc_track)
            self.TrackMargin = None if base is None else (100 * (bill - (base + self.TotalBenAndReferralPerHr))) / bill
        else:
            self.TrackMargin = None
        self.WccCode_WccTracking = nz(self.WccCodeProfit) - nz(self.WccTrackingProfit)
        # the website's own sheet-level margin (kept for the CPM strip)
        if self.InvoiceAmount:
            self.CalcProfitMargin = round((self.InvoiceAmount - self.EmGrossPayroll) / self.InvoiceAmount, 4)
        else:
            self.CalcProfitMargin = None


if _PRODUCTION:   # health data: never mapped on real data (config.UNAUTHORIZED_TABLES); the office sends one count instead
    EmployeeHealthInsurance = None
else:
    class EmployeeHealthInsurance(Base):
        """tblEmployeeHealthInsurance - only the three columns qryEmployeeHealthInsurance_EmployeeIDMaxDate reads. It exists
        on the demo / isolated test database so the Health Ins alarm rule can be tested exactly; real data never has it."""

        __tablename__ = "tblEmployeeHealthInsurance"
        EmployeeHealthInsuranceID: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
        EmployeeID: Mapped[int | None] = mapped_column(Integer, index=True)
        EmployeeHealthInsuranceDate: Mapped[datetime | None] = mapped_column(DateTime)
        EmployeeHealthInsuranceCost: Mapped[float | None] = mapped_column(Numeric(19, 4))
        EmployeeHealthInsuranceCostEmployee: Mapped[float | None] = mapped_column(Numeric(19, 4))
