"""Synthetic demonstration data.

Everything here is generated with a fixed random seed so the demo database
is reproducible.  No real MC Labor data is used.
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from faker import Faker
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .config import settings
from .security import hash_password

SEED = 20251119
fake = Faker("en_US")

DIVISIONS = ["Electrical", "Plumbing / HVAC", "General Construction", "Finishing"]
TRADES = [
    ("Electrician", "Electrical"), ("Plumber", "Plumbing / HVAC"), ("HVAC Technician", "Plumbing / HVAC"),
    ("Pipefitter", "Plumbing / HVAC"), ("Sprinkler Fitter", "Plumbing / HVAC"), ("Sheet Metal Worker", "Plumbing / HVAC"),
    ("Carpenter", "General Construction"), ("Laborer", "General Construction"), ("Mason", "General Construction"),
    ("Ironworker", "General Construction"), ("Equipment Operator", "General Construction"), ("Welder", "General Construction"),
    ("Roofer", "General Construction"), ("Painter", "Finishing"), ("Drywall Installer", "Finishing"),
]
STATES = [("MA", "Massachusetts"), ("CT", "Connecticut"), ("RI", "Rhode Island"), ("NH", "New Hampshire"),
          ("NY", "New York"), ("ME", "Maine"), ("VT", "Vermont")]
CITIES = {
    "MA": ["Boston", "Worcester", "Springfield", "Cambridge", "Lowell", "Quincy", "Framingham", "Waltham", "Brockton",
           "Newton", "Somerville", "Marlborough", "Plymouth", "Woburn", "Peabody"],
    "CT": ["Hartford", "New Haven", "Stamford", "Bridgeport", "Waterbury", "Danbury", "Norwalk"],
    "RI": ["Providence", "Warwick", "Cranston", "Pawtucket", "Newport"],
    "NH": ["Manchester", "Nashua", "Concord", "Portsmouth", "Salem"],
    "NY": ["Albany", "Yonkers", "White Plains", "Poughkeepsie"],
    "ME": ["Portland", "Lewiston", "Bangor"],
    "VT": ["Burlington", "Rutland"],
}
EMPLOYEE_STATUSES = ["Active", "Available", "On Assignment", "Inactive", "Applicant", "Do Not Use"]
QUALIFICATIONS = ["Master", "Journeyman", "Apprentice", "Helper", "Foreman"]
EXPERIENCE = ["Entry (0-2 yrs)", "Intermediate (3-5 yrs)", "Experienced (6-10 yrs)", "Senior (10+ yrs)"]
LICENSE_TYPES = ["Journeyman Electrician", "Master Electrician", "Journeyman Plumber", "Master Plumber",
                 "HVAC / Refrigeration", "Hoisting Engineer", "Construction Supervisor (CSL)", "Sprinkler Fitter",
                 "Sheet Metal Journeyperson", "Welding Certification"]
CUST_STATUSES = ["Active", "Prospect", "Inactive", "Collections", "Do Not Use"]
CUST_TYPES = ["Electrical Contractor", "Plumbing Contractor", "General Contractor", "HVAC Contractor",
              "Mechanical Contractor", "Property Manager", "Developer"]
SALES_STATUSES = ["New Lead", "Contacted", "Quoted", "Active Account", "Dormant", "Lost"]
PROJ_STATUSES = ["Pending", "Active", "On Hold", "Completed", "Cancelled"]
WCC = [("5190", "Electrical Wiring - Within Buildings"), ("5183", "Plumbing NOC"), ("5537", "HVAC Installation & Service"),
       ("5645", "Carpentry - Detached Dwellings"), ("5403", "Carpentry NOC"), ("5474", "Painting NOC"),
       ("5022", "Masonry NOC"), ("5551", "Roofing - All Kinds"), ("5538", "Sheet Metal Work - Installation"),
       ("5213", "Concrete Construction NOC"), ("6217", "Excavation & Drivers"), ("5057", "Iron or Steel Erection")]
PAYROLL_COS = [("MC Labor Services LLC", "MLS"), ("Hub Staffing Group", "HSG"), ("Interstate Personnel Group", "IPG")]
STATUS_FLAGS = [("W", "Worked"), ("N", "No Show"), ("S", "Sick"), ("H", "Holiday"), ("R", "Rain-out"), ("O", "Off")]
CONTACT_TITLES = ["Owner", "President", "Project Manager", "Superintendent", "Foreman", "Estimator", "Office Manager",
                  "Accounts Payable", "Safety Director",
                  # the office title IDs the send hubs select on: 8 Manpower (here Accounts Payable), 17 Invoices, 18 Verify Hours
                  "Payroll", "Purchasing", "Controller", "Engineer", "Assistant", "Dispatcher", "Other", "Invoices", "Verify Hours"]
# the office note types, IDs 1-7 (tblPullDownEmployeeNoteTypes): 3 / 4 are written by the day flags, 7 is Review
NOTE_TYPES = ["Customer Comment", "Salesman Comment", "First Day No Show", "Regular Day No Show", "Main Note", "Quick Note", "Review"]
INDUSTRIES = ["Commercial Construction", "Residential Construction", "Healthcare Facilities", "Education",
              "Industrial / Manufacturing", "Multi-family Housing", "Retail Build-out", "Public Works",
              "Data Centers", "Hospitality"]
FEATURES = [
    ("employees.view", "View Employees", "Open the employee list and employee records"),
    ("employees.edit", "Add / Edit Employees", "Create new employees and edit existing records"),
    ("customers.view", "View Customers", "Open the customer list and customer records"),
    ("customers.edit", "Add / Edit Customers", "Create new customers and edit existing records"),
    ("projects.view", "View Jobs / Projects", "Open the job list and job records"),
    ("projects.edit", "Add / Edit Jobs / Projects", "Create and edit jobs"),
    ("tracking.view", "View Weekly Tracking", "See weekly assignments and hours"),
    ("tracking.edit", "Edit Weekly Tracking", "Create assignments and enter hours"),
    ("payroll.view", "View Pay / Bill Rates", "See pay rates, bill rates and margins"),
    ("reports.view", "View Reports & Dashboard", "Dashboard metrics and reports"),
    ("ai.search", "AI Search", "Use natural-language AI search"),
    ("users.manage", "Manage Users", "Create users and assign permissions"),
]
ROLE_FEATURES = {
    "Administrator": [f[0] for f in FEATURES],
    "Office Manager": [f[0] for f in FEATURES if f[0] != "users.manage"],
    "Recruiter": ["employees.view", "employees.edit", "projects.view", "tracking.view", "ai.search", "reports.view"],
    "Sales Representative": ["customers.view", "customers.edit", "projects.view", "projects.edit", "employees.view", "ai.search", "reports.view"],
    "Dispatcher": ["employees.view", "customers.view", "projects.view", "projects.edit", "tracking.view", "tracking.edit", "ai.search"],
    "Payroll Specialist": ["employees.view", "tracking.view", "tracking.edit", "payroll.view", "reports.view"],
    "Accounting": ["customers.view", "tracking.view", "payroll.view", "reports.view"],
    "Safety Coordinator": ["employees.view", "projects.view", "ai.search"],
}

COMPANY_SUFFIXES = ["Electric", "Electrical Contractors", "Plumbing & Heating", "Mechanical", "Construction",
                    "Builders", "Development", "Contracting", "HVAC", "Properties", "Group", "Services"]


def week_ending(d: date) -> date:
    """MC Labor weeks run Saturday-Friday; the week-ending date is the Friday."""
    return d + timedelta(days=(4 - d.weekday()) % 7)


def access_week_year(d: date) -> tuple[int, int]:
    """The Access week number: DatePart("ww", d, 7, 1) - weeks start SATURDAY, week 1 is the week
    containing January 1 - and DatePart("yyyy") (the plain calendar year). NOT the ISO numbering:
    e.g. Friday 1/1/2027 is Access week 1 of 2027 but ISO week 53 of 2026."""
    jan1 = date(d.year, 1, 1)
    start = jan1 - timedelta(days=(jan1.weekday() + 2) % 7)  # Saturday on-or-before Jan 1
    return (d - start).days // 7 + 1, d.year


def _phone() -> str:
    return f"({random.randint(201, 989)}) {random.randint(200, 999)}-{random.randint(1000, 9999)}"


def _seed_hours_usage(db: Session) -> None:
    """Round 36 (isolated test data only; the real tables are not approved): sick hours used (incl. one zero-out) per employee / payroll company / year,
    prior-year usage, and vacation settings + usage for a third of the employees. Own random generator: the rest of the seed is unchanged."""
    if m.EmployeeSickHours is None:
        return
    rnd = random.Random(36)
    pairs = db.execute(select(m.Tracking.EmployeeID, m.Tracking.PayrollCoOnSiteID, m.Tracking.AssignYear).distinct()).all()
    for eid, pid, ay in pairs:
        if eid is None or pid is None or ay is None or rnd.random() > 0.45:
            continue
        db.add(m.EmployeeSickHours(EmployeeID=eid, EmployeeSickHoursPayrollCoOnSiteID=pid, EmployeeSickHoursAssignYear=ay, EmployeeSickHoursQuantity=float(rnd.choice([2, 4, 8, 8, 16])),
                                   EmployeeSickHoursZeroOut=False))
        if rnd.random() < 0.15:
            db.add(m.EmployeeSickHours(EmployeeID=eid, EmployeeSickHoursPayrollCoOnSiteID=pid, EmployeeSickHoursAssignYear=ay, EmployeeSickHoursQuantity=float(rnd.choice([4, 8])),
                                       EmployeeSickHoursZeroOut=True))
    emps = [e for (e,) in db.execute(select(m.Employee.EmployeeID).order_by(m.Employee.EmployeeID)).all()]
    for eid in emps[::3]:
        e = db.get(m.Employee, eid)
        e.VacationHoursStartDate = datetime(2026, 1, 1) + timedelta(days=rnd.choice([0, 0, 14, 28, 60]))
        e.VacationHours = rnd.choice([40, 80])
        e.VacationHoursBlock = rnd.choice([25, 30, 40])
        for pid, in db.execute(select(m.Tracking.PayrollCoOnSiteID).where(m.Tracking.EmployeeID == eid).distinct()).all():
            if pid is not None and rnd.random() < 0.6:
                db.add(m.EmployeeVacationHours(EmployeeID=eid, EmployeeVacationHoursPayrollCoOnSiteID=pid, EmployeeVacationHoursQuantity=float(rnd.choice([8, 16, 24])),
                                               EmployeeVacationHoursDate=datetime(2026, rnd.randint(2, 11), rnd.randint(1, 27))))


def database_is_seeded(db: Session) -> bool:
    return db.execute(select(m.OfficeStaff.OfficeStaffID).limit(1)).first() is not None


def seed(db: Session) -> dict[str, int]:
    if database_is_seeded(db):
        return {}
    random.seed(SEED)
    _textrng = random.Random(SEED + 77)
    Faker.seed(SEED)

    # ---- lookups ------------------------------------------------------
    divisions = {name: m.PullDownDivision(PullDownDivision=name, PullDownDivisionSort=i) for i, name in enumerate(DIVISIONS, 1)}
    db.add_all(divisions.values())
    db.flush()
    trades = {}
    for i, (name, div) in enumerate(TRADES, 1):
        t = m.PullDownTrade(PullDownTrade=name, PullDownTradeSort=i, PullDownTradeDivisionID=divisions[div].PullDownDivisionID)
        db.add(t)
        trades[name] = t
    states = {}
    for i, (code, name) in enumerate(STATES, 1):
        s = m.PullDownState(PullDownState=code, PullDownStateName=name, PullDownStateSort=i,
                            PullDownStateWorkHoursFor1SickTimeHour={"MA": 30, "CT": 40, "RI": 35, "NY": 30, "NJ": 30,
                                                                    "VT": 52, "ME": 40}.get(code))
        db.add(s)
        states[code] = s
    db.flush()
    cities: dict[tuple[str, str], m.PullDownStateCity] = {}
    for code, names in CITIES.items():
        for i, c in enumerate(names, 1):
            sc = m.PullDownStateCity(StateID=states[code].PullDownStateID, City=c, PullDownStateCitySort=i)
            db.add(sc)
            cities[(code, c)] = sc
    emp_status = {n: m.PullDownEmployeeStatus(PullDownEmployeeStatus=n, PullDownEmployeeStatusSort=i) for i, n in enumerate(EMPLOYEE_STATUSES, 1)}
    quals = {n: m.PullDownQualification(PullDownQualification=n, PullDownQualificationSort=i) for i, n in enumerate(QUALIFICATIONS, 1)}
    exp = {n: m.PullDownExperience(PullDownExperience=n, PullDownExperienceSort=i) for i, n in enumerate(EXPERIENCE, 1)}
    lic_types = {n: m.PullDownLicenseType(PullDownLicenseType=n, PullDownLicenseTypeSort=i) for i, n in enumerate(LICENSE_TYPES, 1)}
    cust_status = {n: m.PullDownCustStatus(PulldownCustStatus=n, PulldownCustStatusSort=i) for i, n in enumerate(CUST_STATUSES, 1)}
    # round 16: the two lookups the This Week imports read, with the office's own rows (the front end's local copies
    # tblPullDownHowReferredLocal / tblPullDownWhereCustomerFoundLocal) - not invented values
    db.add_all([m.PullDownHowReferred(PullDownHowReferredID=i, PullDownHowReferred=n, PullDownHowReferredSort=s, PullDownHowReferredActive=True)
                for i, n, s in [(1, "Craigslist", 1), (2, "Website", 2), (3, "Recruiter Call", 3), (4, "Other", 9), (5, "Employee Referral", 4), (6, "Indeed", 5),
                                (7, "ZipRecruiter", 6), (8, "GetHired", 7), (9, "Facebook", 8), (10, "ME Board", 10), (11, "MA Board", 11), (12, "Glassdoor", 12),
                                (13, "LinkedIn", 13), (14, "Monster", 14), (15, "Careerbuilder", 15), (16, "NH Board", 16), (17, "CT Board", 17),
                                (18, "Porter & Chester", 18), (19, "Ray Lic Ck 9-13-22", 19), (20, "Subcontractor", 20)]])
    db.add_all([m.PullDownWhereCustomerFound(PullDownWhereCustomerFoundID=i, PullDownWhereCustomerFound=n, PullDownWhereCustomerFoundSort=s,
                                             PullDownWhereCustomerFoundActive=a)
                for i, n, s, a in [(1, "Existing", 9, False), (2, "Online", 2, True), (3, "Import", 8, True), (4, "Lic Board", 1, True), (5, "Info USA", 3, True),
                                   (6, "Branch off of existing customer", 6, True), (7, "PPP Loans", 4, True), (8, "D & B", 5, True), (9, "Chewy", 10, True),
                                   (10, "Subcontractor", 11, True), (11, "Nick/Road", 12, True), (12, "Permitts", 13, True), (13, "Trade Show", None, True)]])
    cust_types = {n: m.PullDownCustomerType(PullDownCustomerType=n, PullDownCustomerTypeSort=i) for i, n in enumerate(CUST_TYPES, 1)}
    sales_status = {n: m.PullDownSalesStatus(PullDownSalesStatus=n, PullDownSalesStatusSort=i) for i, n in enumerate(SALES_STATUSES, 1)}
    proj_status = {n: m.PullDownProjStatus(PullDownProjStatus=n, PullDownProjStatusSort=i) for i, n in enumerate(PROJ_STATUSES, 1)}
    wccs = {c: m.PullDownWCC(PullDownWCC=c, PullDownWCCDesc=d, PullDownWCCSort=i) for i, (c, d) in enumerate(WCC, 1)}
    # the office color list (tblPullDownColors) - the Weekly Tracking band and row colors.
    # MLS = the orange the original screen is known for; each payroll co gets its own color.
    color_rows = {ini: m.PullDownColor(PullDownColorName=name, PullDownColorHex=hx,
                                       PullDownColorForeColor=fg, PullDownColorSort=i)
                  for i, (ini, name, hx, fg) in enumerate([
                      ("MLS", "Orange", "#FFA500", 0),
                      ("HSG", "Light Blue", "#9DC3E6", 0),
                      ("IPG", "Light Green", "#A9D18E", 0)], 1)}
    for v in color_rows.values():
        db.add(v)
    db.flush()
    payroll = {ini: m.PullDownContractWithPayrollCo(PullDownContractWith_PayrollCoName=n, PullDownContractWith_PayrollCoInitials=ini, PullDownContractWith_PayrollCoSort=i,
                                                    PullDownContractWith_PayrollCoColorID=color_rows[ini].PullDownColorID) for i, (n, ini) in enumerate(PAYROLL_COS, 1)}
    on_site = {ini: m.PullDownPayrollCoOnSite(PullDownPayrollCoOnSiteName=n, PullDownPayrollCoOnSiteInitials=ini, PullDownPayrollCoOnSiteSort=i,
                                              PullDownPayrollCoOnSiteColorID=color_rows[ini].PullDownColorID) for i, (n, ini) in enumerate(PAYROLL_COS, 1)}
    flags = {f: m.PullDownStatusFlag(PullDownStatusFlag=f, PullDownStatusFlagDesc=d, PullDownStatusFlagSort=i) for i, (f, d) in enumerate(STATUS_FLAGS, 1)}
    office_flags = [m.PullDownStatusFlag(PullDownStatusFlagID=8, PullDownStatusFlag="LD", PullDownStatusFlagDesc="Last Day",
                                         PullDownStatusFlagSort=8, PullDownStatusFlagNotifyText=True),
                    m.PullDownStatusFlag(PullDownStatusFlagID=9, PullDownStatusFlag="FD", PullDownStatusFlagDesc="First Day Not on Site",
                                         PullDownStatusFlagSort=9, PullDownStatusFlagNotifyText=True)]
    titles = {n: m.PullDownCustomerContactTitle(PullDownCustomerContactTitle=n, PullDownCustomerContactTitleSort=i) for i, n in enumerate(CONTACT_TITLES, 1)}
    s2s = [m.PullDownS2(PullDownS2=v, PullDownS2Sort=i, PullDownS2Active=True) for i, v in enumerate(["S2-A", "S2-B", "S2-C"], 1)]
    # the office's Hours/Timesheet text templates (app/_data/time_texts.json, from the front end's tblPullDownTimeTextsLocal);
    # sort 8 is the HL auto text (AutoText2)
    import json as _json
    from pathlib import Path as _Path
    _tt = _json.loads((_Path(__file__).parent / "_data" / "time_texts.json").read_text(encoding="utf-8"))["rows"]
    db.add_all([m.PullDownTimeText(**r) for r in _tt])
    # tblPullDownEmployeeReviewTypes: the office's four review types
    db.add_all([m.PullDownEmployeeReviewType(PullDownEmployeeReviewTypeID=i, PullDownEmployeeReviewType=n, PullDownEmployeeReviewTypeSort=i,
                                             PullDownEmployeeReviewTypeActive=True)
                for i, n in enumerate(["Health Ins", "Vacation", "Pay Raise", "Talk"], 1)])
    # tblPullDownEmailUsers: the office's four sending purposes (demo mailbox addresses)
    db.add_all([m.PullDownEmailUser(PullDownEmailUserType=t, PullDownEmailUserEmail="office@example.invalid", PullDownEmailUserSort=n,
                                    PullDownEmailUserActive=True, OfficeStaffID=1)
                for n, t in enumerate(["AR Report Customer", "Verify Work Hours Customer", "Timesheet Text Employee", "Invoice Customer"], 1)])
    # the This Week menus (app/_data/tracking_menus.json, from the front end's local copy tblPullDownTrackingReportsLocal)
    _mn = _json.loads((_Path(__file__).parent / "_data" / "tracking_menus.json").read_text(encoding="utf-8"))["rows"]
    db.add_all([m.PullDownTrackingReport(**r) for r in _mn])
    # tblShortcuts / tblHelpTopics: the office rows live only in the linked SQL tables (not read) - no invented rows in the demo
    db.add(m.SettingsBE(SettingsBEID=1))   # the Wcc Rates notes / file path start empty
    carriers = [m.PullDownCellCarrier(PullDownCellCarrierID=i, PullDownCellCarrier=n, PullDownCellCarrierMatch=n, PullDownCellCarrierAddress=a,
                                      PullDownCellCarrierUsePrefixOne=False, PullDownCellCarrierSort=i)
                for i, (n, a) in enumerate([("AT&T", "txt.att.net"), ("T-Mobile", "tmomail.net"), ("Verizon", "vtext.com"),
                                            ("Other", None)], 1)]
    db.add_all(carriers)
    ref_agencies = [m.PullDownReferralAgency(PullDownReferralAgency=v, PullDownReferralAgencySort=i, PullDownReferralAgencyActive=True,
                                             PullDownReferralAgencyEmail=e, PullDownReferralAgencyTextMsgAddress=t)
                    for i, (v, e, t) in enumerate([("Brightline Staffing", "office@brightline.example.invalid", "5550101010@txt.example.invalid"),
                                                   ("Harbor Referrals", None, "5550202020@txt.example.invalid"),
                                                   ("SUB", None, None)], 1)]
    # the invoice contact of the first demo agency (the other two stay without one: "cannot be emailed")
    ref_agencies[0].PullDownReferralAgencyPrintName, ref_agencies[0].PullDownReferralAgencyPositionAtCompany = "Dana Reyes", "Branch Manager"
    ref_agencies[0].PullDownReferralAgencyStreet, ref_agencies[0].PullDownReferralAgencyCity = "12 Harbor Way", "Boston"
    ref_agencies[0].PullDownReferralAgencyZip, ref_agencies[0].PullDownReferralAgencyPhone = "02110", "(617) 555-0100"
    call_numbers = {n: m.PullDownCallNumber(PullDownCallNumber=n, PullDownCallNumberDesc=d, PullDownCallNumberSort=i)
                    for i, (n, d) in enumerate([("None", "No call status"), ("Available for Work", "Said available for work"),
                                                ("Schedule an Interview", "Wants an interview"), ("Do Not Call", "Asked not to be called")], 1)}
    for v in call_numbers.values():
        db.add(v)
    interview_numbers = {n: m.PullDownInterviewNumber(PullDownInterviewNumber=n, PullDownInterviewNumberDesc=d, PullDownInterviewNumberSort=i)
                         for i, (n, d) in enumerate([("1", "First interview"), ("2", "Second interview"), ("Done", "Interview complete")], 1)}
    for v in interview_numbers.values():
        db.add(v)
        japp_statuses = [m.PullDownJobApplicationStatus(PullDownJobApplicationStatusID=i, PullDownJobApplicationStatus=v,
                                                    PullDownJobApplicationStatusDesc=d, PullDownJobApplicationStatusSort=i)
                     for i, (v, d) in enumerate([("Sent", "Application sent"), ("Received", "Application received"),
                                                 ("Incomplete", "Missing pages"), ("Expired", "Needs renewal"),
                                                 ("N/A", "Not required"), ("Pending", "Waiting on employee"),
                                                 ("OK", "Complete and on file"), ("Review", "Under review")], 1)]
    # make 7 the "complete" status and 15 the second compliant one, like the office list (Not In (7,15) = problem)
    japp_statuses.append(m.PullDownJobApplicationStatus(PullDownJobApplicationStatusID=15, PullDownJobApplicationStatus="Grandfathered",
                                                        PullDownJobApplicationStatusDesc="Compliant - legacy", PullDownJobApplicationStatusSort=15))
    note_types = {n: m.PullDownEmployeeNoteType(PullDownEmployeeNoteType=n, PullDownEmployeeNoteTypeSort=i) for i, n in enumerate(NOTE_TYPES, 1)}
    features = {}
    for i, (obj, title, desc) in enumerate(FEATURES, 1):
        f = m.Feature(ObjectName=obj, FeatureTitle=title, FeatureDescription=desc, FeatureSort=i)
        db.add(f)
        features[obj] = f
    for group in (emp_status, quals, exp, lic_types, cust_status, cust_types, sales_status, proj_status, wccs, payroll,
                  on_site, flags, titles, note_types):
        db.add_all(group.values())
    db.add_all(s2s)
    db.add_all(office_flags)
    db.add_all(ref_agencies)
    db.add_all(japp_statuses)
    db.flush()
    # the office title IDs the customer imports write and CreateInternetSalesReadyID reads (names as in the Access code and messages)
    db.add_all([m.PullDownCustomerContactTitle(PullDownCustomerContactTitleID=i, PullDownCustomerContactTitle=n, PullDownCustomerContactTitleSort=i)
                for i, n in ((22, "Info"), (26, "B2B"), (31, "Kickback"), (32, "NRA"), (34, "Key Principle"))])
    db.flush()
    # tblPullDownContractWith_PayrollCoOnSite: each Contract With company pays through the on-site company of the same initials
    db.add_all([m.PullDownContractWithPayrollCoOnSite(PullDownContractWith_PayrollCoID=payroll[ini].PullDownContractWith_PayrollCoID,
                                                     PullDownPayrollCoOnSiteID=on_site[ini].PullDownPayrollCoOnSiteID) for ini in payroll if ini in on_site])

    # ---- office staff (application users) -----------------------------
    pw = hash_password(settings.demo_password)
    staff: list[m.OfficeStaff] = []
    admin = m.OfficeStaff(
        OfficeStaffFirstName="Demo", OfficeStaffLastName="Administrator", OfficeStaffFullName="Demo Administrator",
        OfficeStaffPassword=pw, OfficeStaffCanDelete=True, Profile=True, OfficeStaffActive=True, Initials="ADMIN",
        OfficeStaffTitle="Administrator", OfficeStaffEmail="admin@mclabor.demo", OfficeStaffEmployeeResearch=True,
        OfficeStaffTrackingReportEmailReceive=True,
    )
    db.add(admin)
    staff.append(admin)
    roles = ["Office Manager"] * 2 + ["Recruiter"] * 7 + ["Sales Representative"] * 7 + ["Dispatcher"] * 5 + \
            ["Payroll Specialist"] * 4 + ["Accounting"] * 3 + ["Safety Coordinator"] * 2 + ["Administrator"] * 1
    used_initials = {"ADMIN"}
    for role in roles:
        first, last = fake.first_name(), fake.last_name()
        ini = (first[0] + last[0]).upper()
        n = 2
        base = ini
        while ini in used_initials:
            ini = f"{base}{n}"
            n += 1
        used_initials.add(ini)
        s = m.OfficeStaff(
            OfficeStaffFirstName=first, OfficeStaffLastName=last, OfficeStaffFullName=f"{first} {last}",
            OfficeStaffPassword=pw, OfficeStaffCanDelete=role in ("Administrator", "Office Manager"),
            Profile=role == "Administrator", OfficeStaffActive=random.random() > 0.08, Initials=ini,
            OfficeStaffTitle=role, OfficeStaffEmail=f"{first.lower()}.{last.lower()}@mclabor.demo",
            OfficeStaffEmployeeResearch=role in ("Recruiter", "Office Manager"),
            OfficeStaffHideHours=role in ("Safety Coordinator",),
            OfficeStaffTrackingReportEmailReceive=role in ("Office Manager", "Dispatcher", "Administrator"),
        )
        db.add(s)
        staff.append(s)
    db.flush()
    for s in staff:
        role = s.OfficeStaffTitle
        for obj in ROLE_FEATURES.get(role, []):
            db.add(m.OfficeStaffPermission(OfficeStaffID=s.OfficeStaffID, FeatureID=features[obj].FeatureID))
    # the office's control-level feature (FeaturePermission(..., "frmTrackingEdit", "txtConcurrentOfficeStaff"))
    cos = m.Feature(ObjectName="frmTrackingEdit", ControlName="txtConcurrentOfficeStaff", FeatureTitle="Concurrent Office Staff",
                    FeatureDescription="Show the other office staff on the same customer and week", FeatureSort=900)
    db.add(cos)
    db.flush()
    for s in staff:
        if s.OfficeStaffTitle in ("Administrator", "Office Manager"):
            db.add(m.OfficeStaffPermission(OfficeStaffID=s.OfficeStaffID, FeatureID=cos.FeatureID))

    # salesmen = sales reps + office managers
    salesmen: list[m.PullDownSalesman] = []
    for i, s in enumerate([x for x in staff if x.OfficeStaffTitle in ("Sales Representative", "Office Manager")], 1):
        sm = m.PullDownSalesman(
            PullDownSalesmanFName=s.OfficeStaffFirstName, PullDownSalesmanLName=s.OfficeStaffLastName,
            PullDownSalesmanTitle=s.OfficeStaffTitle, PullDownSalesmanEmail=s.OfficeStaffEmail, PullDownSalesmanCell=_phone(),
            PullDownSalesmanSort=i, OfficeStaffID=s.OfficeStaffID, PullDownSalesmanActive=s.OfficeStaffActive,
        )
        db.add(sm)
        salesmen.append(sm)
    db.flush()

    # the per-user permissions (demo values): sales representatives see their own customers (1), office managers all (3); the
    # administrator account the website signs in with gets an inactive salesman row that sees all (Access does not check Active
    # here); every staff member has the 'Contract With' feature of every payroll company (frmLogin -> tblContractWithPermissions)
    for sm in salesmen:
        sm.PullDownSalesmanSeeCustomersID = 1 if sm.PullDownSalesmanTitle == "Sales Representative" else 3
    for s in staff:
        if s.OfficeStaffTitle == "Administrator" and not any(x.OfficeStaffID == s.OfficeStaffID for x in salesmen):
            db.add(m.PullDownSalesman(PullDownSalesmanFName=s.OfficeStaffFirstName, PullDownSalesmanLName=s.OfficeStaffLastName,
                                      PullDownSalesmanTitle=s.OfficeStaffTitle, PullDownSalesmanSort=900 + s.OfficeStaffID, OfficeStaffID=s.OfficeStaffID,
                                      PullDownSalesmanActive=False, PullDownSalesmanSeeCustomersID=3))
    pc_ids = [p.PullDownContractWith_PayrollCoID for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()]
    cwf = [m.Feature(ObjectName="Contract With", ControlName=str(p), FeatureTitle=f"Contract With {p}",
                     FeatureDescription="See this Contract With payroll company", FeatureSort=980 + p) for p in pc_ids]
    db.add_all(cwf)
    db.flush()
    db.add_all([m.OfficeStaffPermission(OfficeStaffID=s.OfficeStaffID, FeatureID=f.FeatureID) for s in staff for f in cwf])
    # the Customer Menu popups' "Show Screen" features (Feature 1002 / 1477 in the office), demo: administrators and office managers
    pop = [m.Feature(ObjectName=o, ControlName="Show Screen", FeatureTitle=t, FeatureDescription="Show the screen after the Customer Menu opens",
                     FeatureSort=990 + i) for i, (o, t) in enumerate((("frmCustomerSetupView", "Customer Setup"),
                                                                      ("frmTrackingJobAppStatusView", "Tracking Job App Status")))]
    db.add_all(pop)
    db.flush()
    db.add_all([m.OfficeStaffPermission(OfficeStaffID=s.OfficeStaffID, FeatureID=f.FeatureID) for s in staff
                if s.OfficeStaffTitle in ("Administrator", "Office Manager") for f in pop])
    db.flush()

    staff_initials = [s.Initials for s in staff if s.OfficeStaffActive]

    # ---- employees ----------------------------------------------------
    employees: list[m.Employee] = []
    trade_names = [t[0] for t in TRADES]
    trade_weights = [18, 12, 8, 4, 3, 3, 12, 14, 4, 3, 3, 3, 3, 5, 5]
    for i in range(170):
        state = random.choices(["MA", "CT", "RI", "NH", "NY", "ME", "VT"], weights=[55, 12, 10, 10, 6, 4, 3])[0]
        city = random.choice(CITIES[state])
        trade = random.choices(trade_names, weights=trade_weights)[0]
        years = random.choices([0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25], weights=[6, 8, 9, 9, 8, 8, 8, 8, 8, 7, 6, 4, 2])[0]
        exp_name = EXPERIENCE[0] if years <= 2 else EXPERIENCE[1] if years <= 5 else EXPERIENCE[2] if years <= 10 else EXPERIENCE[3]
        qual = ("Helper" if years < 1 else "Apprentice" if years < 4 else random.choices(["Journeyman", "Master", "Foreman"], weights=[6, 2, 1])[0])
        status = random.choices(EMPLOYEE_STATUSES, weights=[20, 25, 35, 10, 8, 2])[0]
        licensed = trade in ("Electrician", "Plumber", "HVAC Technician", "Sprinkler Fitter", "Equipment Operator") and years >= 4 and random.random() < 0.8
        first, last = fake.first_name(), fake.last_name()
        base_rate = {"Helper": 19, "Apprentice": 24, "Journeyman": 34, "Master": 44, "Foreman": 42}[qual] + random.randint(-3, 6)
        e = m.Employee(
            EmFirstName=first, EmLastName=last, EmMiddle=random.choice([None, None, fake.first_name()[0]]),
            EmStreet=fake.street_address(), EmStateCityID=cities[(state, city)].PullDownStateCityID, EmCity=city,
            EmState=state, EmZip=fake.postcode(), EmHomePhone=_phone() if random.random() < 0.4 else None,
            EmMobilePhone=_phone(), EmEmail=f"{first.lower()}.{last.lower()}{random.randint(1, 99)}@example.com",
            # drawn from a separate RNG so the long-standing main sequence (and the records the
            # search tests look for) stays exactly as before these fields existed
            TextMsgAddress=f"{_textrng.randint(2000000000, 9999999999)}@txt.example.net" if _textrng.random() < 0.85 else None,
            EmUseTextA=_textrng.random() < 0.9,
            EmployeeFutureCall=datetime.now() + timedelta(days=_textrng.randint(1, 45)) if _textrng.random() < 0.3 else None,
            CallNumberID=_textrng.choice([None, 1, 2, 3, 4]),
            InterviewNumberID=_textrng.choice([None, None, 1, 2, 3]),
            EmEmployeeStatusID=emp_status[status].PullDownEmployeeStatusID,
            EmQualificationID=quals[qual].PullDownQualificationID, EmTradeID=trades[trade].PullDownTradeID,
            SubTrade1ID=trades[random.choice(trade_names)].PullDownTradeID if random.random() < 0.35 else None,
            EmExperienceID=exp[exp_name].PullDownExperienceID, YearsInTrade=years,
            EmLicenseNum=f"{random.choice(['JE', 'ME', 'JP', 'MP', 'RF', 'HE'])}-{random.randint(10000, 99999)}" if licensed else None,
            EmLicenseDateExpires=date.today() + timedelta(days=random.randint(-60, 900)) if licensed else None,
            EmLicensedIn=state if licensed else None,
            OSHA10=random.choice(["OSHA 10", "OSHA 30"]) if random.random() < 0.7 else None,
            BaseSalary=base_rate, EmDOB=fake.date_of_birth(minimum_age=19, maximum_age=62),
            EmReferredBy=random.choice([None, "Indeed", "Craigslist", "Walk-in", "Employee referral", "Union hall", "Trade school"]),
            EmContractWith_PayrollCoID=random.choice(list(payroll.values())).PullDownContractWith_PayrollCoID,
            USCitizen=random.random() < 0.9, I9Complete=random.random() < 0.85, JobApplComplete=random.random() < 0.9,
            EmApplComplete=random.random() < 0.9, Recruiter=False,
            PostEmployeeAsAvailable=status == "Available" or (status == "Active" and random.random() < 0.3),
            EmployeeNoCommunication=random.random() < 0.05,
            WillTravel=random.choice(["Yes", "Yes", "No", "Within 50 miles", "Statewide", None]),
            EmAdminNotes=random.choice([None, None, "Reliable, always on time.", "Needs reminder for timesheets.",
                                        "Prefers commercial work.", "Has own truck and tools.", "Available for night shift.",
                                        "Bilingual English/Spanish.", "Strong references from last two jobs.",
                                        "Requested no out-of-state work."]),
            EmEntryUserName=random.choice(staff_initials),
            EmEntryTimestamp=datetime.now() - timedelta(days=random.randint(5, 1500)),
        )
        db.add(e)
        employees.append(e)
    db.flush()
    for e in employees:
        if e.EmLicenseNum:
            trade_name = e.trade.PullDownTrade if e.trade else "Electrician"
            lt = {"Electrician": ["Journeyman Electrician", "Master Electrician"], "Plumber": ["Journeyman Plumber", "Master Plumber"],
                  "HVAC Technician": ["HVAC / Refrigeration"], "Sprinkler Fitter": ["Sprinkler Fitter"],
                  "Equipment Operator": ["Hoisting Engineer"]}.get(trade_name, ["Construction Supervisor (CSL)"])
            db.add(m.EmployeeLicense(
                EmployeeID=e.EmployeeID, EmployeeLicenseStateID=states[e.EmState].PullDownStateID,
                EmployeeLicenseTradeID=e.EmTradeID, EmployeeLicenseTypeID=lic_types[random.choice(lt)].PullDownLicenseTypeID,
                EmployeeLicenseNumber=e.EmLicenseNum, EmployeeLicenseExpDate=e.EmLicenseDateExpires,
                EmployeeLicenseCopyOnFile=random.choice(["Yes", "Yes", "No"]),
            ))
            if random.random() < 0.25:
                db.add(m.EmployeeLicense(
                    EmployeeID=e.EmployeeID, EmployeeLicenseStateID=states[random.choice(["MA", "CT", "RI", "NH"])].PullDownStateID,
                    EmployeeLicenseTradeID=e.EmTradeID, EmployeeLicenseTypeID=lic_types["Construction Supervisor (CSL)"].PullDownLicenseTypeID,
                    EmployeeLicenseNumber=f"CS-{random.randint(100000, 999999)}",
                    EmployeeLicenseExpDate=date.today() + timedelta(days=random.randint(30, 700)),
                    EmployeeLicenseCopyOnFile="Yes",
                ))
        for _ in range(random.randint(0, 3)):
            db.add(m.EmployeeNote(
                EmployeeID=e.EmployeeID,
                EmployeeNote=random.choice([
                    "Called to confirm availability for next week.", "Completed onboarding paperwork.",
                    "Customer reported excellent work quality.", "Late twice this month - discussed.",
                    "Renewed OSHA card.", "Asked for a raise review after 90 days.", "Left voicemail re: new assignment.",
                    "Reference check completed - positive.", "Prefers jobs south of Boston.", "Updated mobile number.",
                ]),
                EmployeeNoteUserName=random.choice(staff_initials),
                EmployeeNoteTimestamp=datetime.now() - timedelta(days=random.randint(0, 400), hours=random.randint(0, 23)),
                EmployeeNoteTypeID=random.choice(list(note_types.values())).PullDownEmployeeNoteTypeID,
            ))

    # ---- customers ----------------------------------------------------
    customers: list[m.Customer] = []
    used_names: set[str] = set()
    for i in range(64):
        state = random.choices(["MA", "CT", "RI", "NH", "NY", "ME", "VT"], weights=[60, 12, 10, 8, 5, 3, 2])[0]
        city = random.choice(CITIES[state])
        ctype = random.choices(CUST_TYPES, weights=[25, 15, 25, 10, 8, 9, 8])[0]
        suffix = {"Electrical Contractor": ["Electric", "Electrical Contractors"], "Plumbing Contractor": ["Plumbing & Heating", "Plumbing"],
                  "General Contractor": ["Construction", "Builders", "Contracting"], "HVAC Contractor": ["HVAC", "Mechanical"],
                  "Mechanical Contractor": ["Mechanical", "Mechanical Systems"], "Property Manager": ["Properties", "Property Management"],
                  "Developer": ["Development", "Group"]}[ctype]
        name = f"{fake.last_name()} {random.choice(suffix)}"
        while name in used_names:
            name = f"{fake.last_name()} {random.choice(suffix)}"
        used_names.add(name)
        status = random.choices(CUST_STATUSES, weights=[55, 20, 15, 7, 3])[0]
        domain = name.lower().replace(" & ", "").replace(" ", "").replace("-", "")[:18]
        c = m.Customer(
            CustBusName=name, Street=fake.street_address(), StateCityID=cities[(state, city)].PullDownStateCityID,
            City=city, State=state, Zip=fake.postcode(), Phone=_phone(), CustEmail=f"office@{domain}.example.com",
            CustFaxNum=_phone() if random.random() < 0.3 else None, CustWebSiteHLink=f"https://www.{domain}.example.com",
            CustStatusID=cust_status[status].PulldownCustStatusID, CustomerTypeID=cust_types[ctype].PullDownCustomerTypeID,
            SalesmanID=random.choice(salesmen).PullDownSalesmanID,
            SalesStatusID=sales_status[random.choice(SALES_STATUSES) if status != "Active" else "Active Account"].PullDownSalesStatusID,
            CustContractWith_PayrollCoID=random.choice(list(payroll.values())).PullDownContractWith_PayrollCoID,
            ContractOnFile=status == "Active" and random.random() < 0.85 or random.random() < 0.2,
            ContractDate=date.today() - timedelta(days=random.randint(30, 2000)) if status != "Prospect" else None,
            CreditLimit=random.choice([5000, 10000, 15000, 25000, 50000, 100000]),
            RevenuePerYear=random.choice([0, 12000, 35000, 60000, 90000, 150000, 240000, 400000, 750000]) if status != "Prospect" else 0,
            LaborRateAFrom=52, LaborRateATo=68, LaborRateBFrom=40, LaborRateBTo=52, BillRateOTMultiplier=1.5,
            Industry=random.choice(INDUSTRIES), EmployeeSize=random.choice(["1-10", "11-50", "51-200", "200+"]),
            CustomerDescription=fake.catch_phrase(),
            CustomerNote=random.choice([None, "Pays net 30, always on time.", "Prefers e-mailed timesheets.",
                                        "Requires OSHA 30 for foremen.", "Large hospital project starting next spring.",
                                        "Call before sending new workers - gate check-in required.", "Ask for PM, not office."]),
            InvoiceNote=random.choice([None, "PO number required on invoice.", "Weekly invoicing.", "Bill to corporate office."]),
            CollectionsNote="Two invoices over 60 days - follow up weekly." if status == "Collections" else None,
            OnHold=status in ("Collections", "Do Not Use") or random.random() < 0.04,
            FutureSales=status == "Prospect" or random.random() < 0.2,
            FutureCall=date.today() + timedelta(days=random.randint(1, 60)) if random.random() < 0.4 else None,
            CustomerLicenseNumber=f"{random.choice(['A', 'B', 'CS'])}-{random.randint(10000, 99999)}" if random.random() < 0.6 else None,
            CustEntryUserName=random.choice(staff_initials),
            CustEntryTimestamp=datetime.now() - timedelta(days=random.randint(10, 2500)),
        )
        # workers-comp / general-liability certificate dates (some missing, some expired - the WC/GL checks)
        if status == "Active" and random.random() < 0.85:
            c.WCxDate = date.today() + timedelta(days=random.randint(-90, 400))
        if status == "Active" and random.random() < 0.8:
            c.GLxDate = date.today() + timedelta(days=random.randint(-90, 400))
        # demo document links (the contract report alarms on missing links and expired WC/GL dates per payroll company)
        for sfx in ("", "AMP", "HSG", "IPG", "ISG", "MLS", "T_R"):
            if sfx:
                setattr(c, f"WCxDate{sfx}", date.today() + timedelta(days=random.randint(-60, 400)) if random.random() < 0.8 else None)
                setattr(c, f"GLxDate{sfx}", date.today() + timedelta(days=random.randint(-60, 400)) if random.random() < 0.8 else None)
            for kind in ("SalesContract", "W9", "WCxDate", "GLxDate"):
                if random.random() < 0.85:
                    setattr(c, f"HLink{kind}{sfx}", f"{kind} {sfx or 'GS'}#https://docs.example.invalid/{kind.lower()}/{sfx or 'gs'}/{i}.pdf#")
        c.ContractLocation = random.choice([None, "Office file cabinet", "Customer folder"])
        c.MailAddress = f"{c.Street}, {c.City}, {c.State} {c.Zip}" if c.Street else None   # deterministic (no extra random draws)
        db.add(c)
        customers.append(c)
    db.flush()
    for c in customers:
        for pri in range(1, random.randint(2, 4)):
            first, last = fake.first_name(), fake.last_name()
            db.add(m.CustomerContact(
                CustomerID=c.CustomerID, CustomerContactPriority=pri, CustomerContactFName=first, CustomerContactLName=last,
                CustomerContactTitleID=random.choice(list(titles.values())).PullDownCustomerContactTitleID,
                CustomerContactEmail=f"{first[0].lower()}{last.lower()}@{c.CustEmail.split('@')[1]}",
                CustomerContactCell=_phone(), CustomerContactOfficePhone=c.Phone if pri == 1 else None,
                CustomerContactUserName=random.choice(staff_initials),
            ))
        for _ in range(random.randint(0, 3)):
            db.add(m.CustomerNote(
                CustomerID=c.CustomerID,
                CustomerNote=random.choice(["Quoted 3 electricians for spring project.", "Sent updated rate sheet.",
                                            "Requested certificate of insurance.", "Met PM on site - happy with crew.",
                                            "Needs two laborers starting Monday.", "Invoice dispute resolved.",
                                            "Left message about renewal of contract."]),
                CustomerNoteUserName=random.choice(staff_initials),
                CustomerNoteTimestamp=datetime.now() - timedelta(days=random.randint(0, 300)),
            ))

    # ---- projects -----------------------------------------------------
    projects: list[m.Project] = []
    site_words = ["Medical Center", "Elementary School", "Apartments", "Office Park", "Distribution Center", "Mixed-Use Building",
                  "Parking Garage", "Hotel", "Lab Building", "Town Hall", "Retail Plaza", "Senior Living", "Fire Station",
                  "Water Treatment Plant", "Condominiums", "High School Addition", "Warehouse", "Data Center", "Library", "Bridge Rehab"]
    type_wcc = {"Electrical Contractor": "5190", "Plumbing Contractor": "5183", "HVAC Contractor": "5537", "Mechanical Contractor": "5537",
                "General Contractor": "5403", "Property Manager": "5474", "Developer": "5213"}
    for i in range(95):
        c = random.choice([x for x in customers if x.status.PulldownCustStatus in ("Active", "Inactive", "Collections")] or customers)
        state = c.State if random.random() < 0.8 else random.choice(["MA", "CT", "RI", "NH"])
        city = random.choice(CITIES[state])
        status = random.choices(PROJ_STATUSES, weights=[12, 45, 8, 30, 5])[0]
        start = date.today() + timedelta(days=random.randint(-400, 10)) if status != "Pending" else date.today() + timedelta(days=random.randint(3, 75))
        length = random.randint(14, 300)
        end = start + timedelta(days=length)
        if status == "Completed":
            end = min(end, date.today() - timedelta(days=random.randint(1, 60)))
        headcount = random.randint(1, 8)
        p = m.Project(
            CustomerID=c.CustomerID, SiteName=f"{fake.last_name()} {random.choice(site_words)}",
            SiteStreet=fake.street_address(), SiteStateCityID=cities[(state, city)].PullDownStateCityID, SiteCity=city,
            SiteState=state, SiteZip=fake.postcode(), StartDate=start, EndDate=end,
            ProjStatusID=proj_status[status].PullDownProjStatusID,
            ProjectWCCID=wccs[type_wcc.get(c.customer_type.PullDownCustomerType, "5403")].PullDownWCCID,
            ProjNote=random.choice([None, "Hard hats and vests required.", "Check in with superintendent trailer.",
                                    "Night shift 7pm-3am.", "Prevailing wage job.", "Parking off-site - shuttle provided.",
                                    "Badging required - bring ID.", "Union site - non-union workers OK in trades listed."]),
            JobNote=random.choice([None, "Need rough-in crew first two weeks.", "Finish work only.", "Service calls, various sites."]),
            ProjStartTime=random.choice(["6:00 AM", "6:30 AM", "7:00 AM", "7:30 AM", "7:00 PM"]),
            OCIPJob=random.random() < 0.15, RateJob=random.random() < 0.2, ShiftDifferential=random.random() < 0.1,
            JobBeingManned=status == "Active" and random.random() < 0.8, GCOnSite=random.random() < 0.5,
            ARateQty=random.randint(0, 3), BRateQty=random.randint(0, 4), CRateQty=random.randint(0, 3),
            NumberOfEmployees=headcount, ContractAmount=random.choice([None, 25000, 60000, 120000, 250000, 480000]),
            CustomerContact=f"{fake.first_name()} {fake.last_name()}", CustomerPhone=_phone(),
            ProjectEntryUserName=random.choice(staff_initials),
            ProjectEntryTimestamp=datetime.combine(start, datetime.min.time()) - timedelta(days=random.randint(3, 40)),
        )
        db.add(p)
        projects.append(p)
    db.flush()

    # contact persons, extra cell numbers (tblEmployeeB) and recruiter contact history
    relationships = ["Wife", "Husband", "Mother", "Father", "Brother", "Sister", "Friend"]
    for e in employees:
        if _textrng.random() < 0.6:
            first, last = fake.first_name(), e.EmLastName or fake.last_name()
            db.add(m.EmployeeContact(
                EmployeeID=e.EmployeeID, EmployeeContactFName=first, EmployeeContactLName=last,
                EmployeeContactEmail=f"{first.lower()}.{last.lower()}@contact.example.com" if _textrng.random() < 0.7 else None,
                EmployeeContactCell=_phone(),
                EmployeeContactTextMsgAddress=f"{_textrng.randint(2000000000, 9999999999)}@txt.example.net" if _textrng.random() < 0.5 else None,
                EmployeeContactPhone=_phone() if _textrng.random() < 0.3 else None,
                EmployeeContactRelationship=_textrng.choice(relationships),
                EmployeeContactEmergency=_textrng.random() < 0.6))
        if _textrng.random() < 0.25:
            # a second cell + its gateway (tblEmployeeB in production; demo convenience columns here)
            e.EmMobilePhone2 = f"({_textrng.randint(201, 989)}) {_textrng.randint(200, 999)}-{_textrng.randint(1000, 9999)}"
            e.TextMsgAddress2 = f"{_textrng.randint(2000000000, 9999999999)}@txt.example.net"
        for _ in range(_textrng.randint(0, 3)):
            db.add(m.EmployeeContactHistory(
                EmployeeID=e.EmployeeID, EmployeeContactHistoryActionTypeID=_textrng.randint(1, 5),
                EmployeeContactHistoryUserName=_textrng.choice(["MC", "MS", "JH", "BH"]),
                EmployeeContactHistoryTimestamp=datetime.now() - timedelta(days=_textrng.randint(1, 240)),
                EmployeeContactHistoryNote=_textrng.choice(["Called about work", "Left voicemail", "Updated availability",
                                                            "Asked about licenses", "Interview scheduled"]),
                EmployeeContactHistoryFutureCallDays=_textrng.choice([None, 7, 14, 30])))
    db.flush()

    # ---- tracking (weekly assignments, last 14 weeks + next) -------------
    this_we = week_ending(date.today())
    cities_by_id = {c.PullDownStateCityID: c for c in cities.values()}
    sick_by_state = {st.PullDownStateID: st.PullDownStateWorkHoursFor1SickTimeHour for st in states.values()}
    active_projects = [p for p in projects if p.status.PullDownProjStatus in ("Active", "Completed")]
    workers = [e for e in employees if e.status.PullDownEmployeeStatus in ("Active", "On Assignment", "Available")]
    count = 0
    for wk in range(-14, 2):
        we = this_we + timedelta(weeks=wk)
        aw, ay = access_week_year(we)
        pool = random.sample(workers, k=min(len(workers), random.randint(45, 70)))
        for e in pool:
            cands = [p for p in active_projects if p.StartDate and p.StartDate <= we and (p.EndDate is None or p.EndDate >= we - timedelta(days=6))]
            if not cands:
                continue
            p = random.choice(cands)
            pay = float(e.BaseSalary or 25)
            bill = round(pay * random.choice([1.45, 1.5, 1.55, 1.6]), 2)
            t = m.Tracking(
                CustomerID=p.CustomerID, EmployeeID=e.EmployeeID, ProjectID=p.ProjectID,
                AssignWeek=aw, AssignYear=ay, WeekEndingDate=we,
                PayrollCoOnSiteID=random.choice(list(on_site.values())).PullDownPayrollCoOnSiteID,
                PayRate=pay, OTPayRate=round(pay * 1.5, 2), BillRate=bill, BillRateOT=round(bill * 1.5, 2),
                WCC=p.wcc.PullDownWCC if p.wcc else None, Grade=random.choice(["A", "B", "C"]),
                DirectionsSentEmail=random.random() < 0.8, DirectionsSentText=random.random() < 0.6, DirVerified=random.random() < 0.7,
                PayrollInfoSent=wk < 0, Placeholder=False, AssignmentUserName=random.choice(staff_initials),
                AssignmentTimestamp=datetime.combine(we - timedelta(days=random.randint(5, 9)), datetime.min.time()),
            )
            # the row's payroll-co color, derived (no random draw: the seed sequence stays identical)
            t.PayrollCoOnSiteColorID = next((o.PullDownPayrollCoOnSiteColorID for o in on_site.values()
                                             if o.PullDownPayrollCoOnSiteID == t.PayrollCoOnSiteID), None)
            if wk < 1:
                for day in ("MonHours", "TueHours", "WedHours", "ThuHours", "FriHours"):
                    setattr(t, day, random.choices([8, 8, 8, 10, 0, 6, 9], weights=[40, 20, 10, 10, 8, 6, 6])[0])
                if random.random() < 0.15:
                    t.SatHours = random.choice([4, 6, 8])
                # the Access grid's per-day status flags: a worked day gets a flag, like the office sets them
                flag_ids = [f.PullDownStatusFlagID for f in flags.values()]
                for day in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
                    if getattr(t, f"{day}Hours") or 0:
                        setattr(t, f"{day}StatusFlagID",
                                flags["W"].PullDownStatusFlagID if random.random() < 0.8 else random.choice(flag_ids))
                # this week: some employees have not sent in their hours yet (Null hours = T Sheets "All Hours Not In").
                # Chosen without a random draw, so the rest of the seed sequence is unchanged.
                if wk == 0 and t.EmployeeID is not None and t.EmployeeID % 7 == 3:
                    for day in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"):
                        setattr(t, f"{day}Hours", None)
                        setattr(t, f"{day}StatusFlagID", None)
            # the remaining Access grid columns (the office denormalizes these onto tblTracking)
            t.JobApplicationStatusDesc = random.choices(["OK", "Incomplete", "Pending", None], weights=[70, 8, 8, 14])[0]
            t.OSHA10StatusDesc = random.choices(["OSHA 10", "OSHA 30", "Needed", None], weights=[50, 15, 8, 27])[0]
            t.HealthInsuranceDesc = random.choices(["Enrolled", "Waived", "Pending", None], weights=[40, 35, 8, 17])[0]
            t.WCCDesc = f"{t.WCC} - {random.choice(['Carpentry', 'Electrical', 'Plumbing', 'Laborer', 'Roofing'])}" if t.WCC else None
            t.ExpenseType = random.choices([None, "Per Diem", "Travel"], weights=[80, 14, 6])[0]
            t.Semus = random.choices([None, "Y"], weights=[85, 15])[0]
            t.SmartPhone = "SP" if random.random() < 0.8 else None
            t.TextVerified = "TV" if random.random() < 0.5 else None
            _ = random.uniform(0.18, 0.42)          # (formerly a random TrackMargin - now computed by DoCalculations)
            t.WccTracking = round(random.uniform(1.25, 1.55), 2)
            t.WccCode = round(_textrng.uniform(1.2, 1.5), 2)
            t.CoExpHealthInsPerHr = round(random.uniform(0.6, 2.4), 2)
            t.CoExpTravelPerHr = round(random.uniform(0, 1.5), 2)
            t.CoExpVacationPerHr = round(random.uniform(0.4, 1.2), 2)
            t.CoExpParkingPerHr = round(random.uniform(0, 0.8), 2)
            _ = random.choice([0, 0, 0, 4, 8])      # (formerly a random SickTime - now computed)
            if random.random() < 0.25:
                ag = random.choice(ref_agencies)
                t.ReferralAgencyID = ag.PullDownReferralAgencyID
                t.AgencyReferralRatePerHr = round(random.uniform(0.5, 2.0), 2)
            if random.random() < 0.3:
                t.S2ID = random.choice(s2s).PullDownS2ID
                t.S2IDUserName = random.choice(staff_initials)
                t.S2IDTimestamp = datetime.now() - timedelta(days=random.randint(1, 30))
            if wk < 0 and random.random() < 0.6:
                t.VerifySentUserName = random.choice(staff_initials)
                t.VerifySentTimestamp = datetime.combine(we - timedelta(days=random.randint(0, 3)), datetime.min.time())
            if p.SiteStateCityID:
                t.SiteStateID = cities_by_id[p.SiteStateCityID].StateID if p.SiteStateCityID in cities_by_id else None
            t.recompute(sick_rate_hours=sick_by_state.get(t.SiteStateID))
            db.add(t)
            count += 1
    db.flush()
    # tblCustomerWeeks + tblCustomerBillRates, derived deterministically (no random draws): one
    # customer-week per customer per week with assignments, invoice numbers 01.. per customer-year,
    # All Hours In / Invoice Sent for past weeks, the office's per-week rate multipliers; and a
    # small grade/bill-rate list per customer.
    pairs = sorted({(t.CustomerID, t.AssignYear, t.AssignWeek, t.WeekEndingDate)
                    for t in db.query(m.Tracking).all()})
    seq: dict[tuple[int, int], int] = {}
    for cid, ay, aw, wed in pairs:
        n = seq.get((cid, ay), 0) + 1
        seq[(cid, ay)] = n
        past = wed < this_we
        db.add(m.CustomerWeek(CustomerID=cid, AssignWeek=aw, AssignYear=ay,
                              WeekEndingDate=datetime.combine(wed, datetime.min.time()),
                              InvoiceYear=ay, InvoiceNum=f"{n:02d}", AllHoursIn=past, InvoiceSent=wed < this_we - timedelta(days=7),
                              ReadyToInvoice=past, CustomerWeekBillRateOTMultiplier=1.5,
                              CustomerWeekPayRateToBillRateMultiplierX1=1.6, CustomerWeekPayRateToBillRateMultiplierX2=1.75))
    for c in customers:
        base = 38 + (c.CustomerID % 7) * 2
        for i, (grade, delta) in enumerate((("A1", 12), ("A2", 8), ("B1", 4), ("B2", 0), ("C", -4)), 1):
            db.add(m.CustomerBillRate(CustomerID=c.CustomerID, BillRateGrade=grade, BillRate=base + delta,
                                      BillRateSort=i, BillRateActive=True, BillRateUserName="RMV",
                                      BillRateTimestamp=datetime(2026, 1, 5, 9, 0)))
    db.flush()
    # report letterheads, invoicing company per customer-week, sales tax, the job-info pop-up
    # sources and WCC rates - all derived deterministically (no random draws, so the sample is stable)
    letter = {"MLS": ("100 Main Street", "Boston", "MA", "02108", "(617) 555-0100", "(617) 555-0101", "MC Labor Services LLC"),
              "HSG": ("22 Elm Street", "Worcester", "MA", "01608", "(508) 555-0122", "(508) 555-0123", "Hub Staffing Group"),
              "IPG": ("9 Bridge Road", "Providence", "RI", "02903", "(401) 555-0109", "(401) 555-0110", "Interstate Personnel Group")}
    for ini, pc in payroll.items():
        st_, city_, stc, zip_, ph, fax, paid = letter[ini]
        pc.PullDownContractWith_PayrollCoStreet, pc.PullDownContractWith_PayrollCoCity = st_, city_
        pc.PullDownContractWith_PayrollCoStateID = states[stc].PullDownStateID if stc in states else None
        pc.PullDownContractWith_PayrollCoZip, pc.PullDownContractWith_PayrollCoPhone = zip_, ph
        pc.PullDownContractWith_PayrollCoFaxNum, pc.PullDownContractWith_PayrollCoCheckPaidTo = fax, paid
        pc.PullDownContractWith_PayrollCoEmail = f"payroll@{ini.lower()}.example"
    for code, pct in {"MA": 6.25, "CT": 6.35, "RI": 7.0, "NY": 4.0, "NJ": 6.625, "VT": 6.0, "ME": 5.5}.items():
        if code in states:
            states[code].PullDownStateSalesTaxPercent = pct
    cust_by_id = {c.CustomerID: c for c in customers}
    for cw_ in db.query(m.CustomerWeek).all():
        c_ = cust_by_id.get(cw_.CustomerID)
        cw_.CustomerWeekContractWith_PayrollCoID = c_.CustContractWith_PayrollCoID if c_ else None
        if cw_.CustomerID % 9 == 0 and cw_.InvoiceNum == "02":
            cw_.InvoiceAdjustment, cw_.InvoiceAdjustmentNote = -25.0, "Credit: short week"
    for c_ in customers:
        c_.TotalByJobInvoice = c_.CustomerID % 4 == 0
        c_.SendTimesheetsWithInvoice = c_.CustomerID % 3 == 0
    for i_ in range(25):   # 6:00 AM .. 6:00 PM every half hour
        h_, mi_ = 6 + i_ // 2, 30 * (i_ % 2)
        db.add(m.PullDownTime(PullDownTime=f"{(h_ - 1) % 12 + 1}:{mi_:02d} {'AM' if h_ < 12 else 'PM'}", PullDownTimeSort=i_ + 1))
    methods = [m.PullDownGCVerifyMethod(PullDownGCVerifyMethod=n_, PullDownGCVerifyMethodSort=i_)
               for i_, n_ in enumerate(("Phone", "E-mail", "Site Visit"), 1)]
    gcs = [m.PullDownGeneralContractor(PullDownGeneralContractorName=n_)
           for n_ in ("Shawmut Design and Construction", "Suffolk Construction", "Gilbane Building Company", "Consigli Construction")]
    db.add_all(methods + gcs)
    db.flush()
    foreman_names = ["Mike Doyle", "Steve Ruiz", "Paul Kelly", "Dan Murphy", "Rick Santos", "Tom Walsh"]
    projects_all = db.query(m.Project).order_by(m.Project.ProjectID).all()
    by_cust: dict[int, int] = {}
    for c_ in customers:
        fm = m.CustomerForeman(CustomerID=c_.CustomerID, CustomerForeman=foreman_names[c_.CustomerID % len(foreman_names)],
                               CustomerForemanPhone=f"(617) 555-{1000 + c_.CustomerID % 9000:04d}",
                               CustomerForemanEmail=f"foreman{c_.CustomerID}@example.invalid")
        db.add(fm)
        db.flush()
        by_cust[c_.CustomerID] = fm.CustomerForemanID
    for i_, pr in enumerate(projects_all, 1):
        pr.ProjectSort = i_
        pr.DoNotShowOnInvoice = False
        pr.ExcludeSalesTax = pr.ProjectID % 11 == 0
        pr.SiteForemanID = by_cust.get(pr.CustomerID)
        if pr.ProjectID % 2 == 0:
            pgc = m.ProjectGeneralContractor(ProjectID=pr.ProjectID, GeneralContractorID=gcs[pr.ProjectID % len(gcs)].PullDownGeneralContractorID)
            db.add(pgc)
            db.flush()
            pr.ProjectGeneralContractorID = pgc.ProjectGeneralContractorID
            pr.GCVerifyMethodID = methods[pr.ProjectID % len(methods)].PullDownGCVerifyMethodID
            pr.GCVerifyUserName = "RMV"
            pr.GCVerifyTimestamp = datetime(2026, 3, 2, 10, 0)
    # the Refresh sources: grade / OSHA-10 / expense-type pull-downs and the employee, customer and
    # customer-week profile values, taken from each employee's latest assignment (deterministic)
    grade_rows = {g: m.PullDownGrade(PullDownGrade=g, PullDownGradeSort=i_) for i_, g in enumerate(
        sorted({t.Grade for t in db.query(m.Tracking).all() if t.Grade}), 1)}
    osha_rows = {d_: m.PullDownOSHA10Status(PullDownOSHA10Status=d_.split()[-1] if d_ else d_, PullDownOSHA10StatusDesc=d_, PullDownOSHA10StatusSort=i_)
                 for i_, d_ in enumerate(sorted({t.OSHA10StatusDesc for t in db.query(m.Tracking).all() if t.OSHA10StatusDesc}), 1)}
    exp_rows = {d_: m.PullDownExpenseType(PullDownExpenseType=d_, PullDownExpenseTypeSort=i_, PullDownExpenseTypeActive=True)
                for i_, d_ in enumerate(sorted({t.ExpenseType for t in db.query(m.Tracking).all() if t.ExpenseType}), 1)}
    db.add_all(list(grade_rows.values()) + list(osha_rows.values()) + list(exp_rows.values()))
    db.flush()
    latest: dict[int, m.Tracking] = {}
    for t in db.query(m.Tracking).order_by(m.Tracking.WeekEndingDate, m.Tracking.TrackingID).all():
        latest[t.EmployeeID] = t
    for e_ in db.query(m.Employee).all():
        t = latest.get(e_.EmployeeID)
        if t is None:
            continue
        for k in ("AgencyReferralRatePerHr", "EmployeeReferralRatePerHr", "CoExpHealthInsPerHr", "AccumulatedReferral",
                  "AccumulatedReferralStartDate", "CoExpTravelPerHr", "CoExpHolidaysPerHr", "CoExpVacationPerHr",
                  "CoExpSchoolingPerHr", "CoExpToolsPerHr", "CoExpSpare1PerHr", "CoExpSpare2PerHr", "CoExpParkingPerHr",
                  "ReferralAgencyID"):
            setattr(e_, k, getattr(t, k, None))
        e_.EmGradeID = grade_rows[t.Grade].PullDownGradeID if t.Grade in grade_rows else None
        e_.OSHA10StatusID = osha_rows[t.OSHA10StatusDesc].PullDownOSHA10StatusID if t.OSHA10StatusDesc in osha_rows else None
        e_.TextVerifiedUserName = "RMV" if t.TextVerified == "T" else None
        e_.DoesNotTextUserName = "RMV" if t.TextVerified == "N" else None
        e_.EmSmartPhone = t.SmartPhone
        e_.FaceMeeting = False
        e_.ExcludeWorkersComp = False
    for c_ in customers:
        c_.PayRateToBillRateMultiplierX1, c_.PayRateToBillRateMultiplierX2, c_.PayRateToBillRateMultiplierX3 = 1.6, 1.75, None
    for cw_ in db.query(m.CustomerWeek).all():
        c_ = cust_by_id.get(cw_.CustomerID)
        cw_.CustomerWeekSalesmanID = c_.SalesmanID if c_ else None
    db.flush()
    for wc_ in wccs.values():
        for st_obj in states.values():
            for pc in payroll.values():
                k = (wc_.PullDownWCCID * 7 + st_obj.PullDownStateID * 3 + pc.PullDownContractWith_PayrollCoID) % 20
                db.add(m.WccRate(WCCID=wc_.PullDownWCCID, WccRateType="Tracking", WccStateID=st_obj.PullDownStateID,
                                 WccContractWith_PayrollCoID=pc.PullDownContractWith_PayrollCoID, WccRate=30 + k, WccRateActive=True))
                db.add(m.WccRate(WCCID=wc_.PullDownWCCID, WccRateType="Code", WccStateID=st_obj.PullDownStateID,
                                 WccContractWith_PayrollCoID=pc.PullDownContractWith_PayrollCoID, WccRate=25 + k, WccRateActive=True))
    db.flush()
    # per employee-per-payroll-co job-application status (the Job App Problems check source):
    # most are compliant (7 or 15), a few are problems
    seen_pairs: set[tuple[int, int]] = set()
    epc_rows = db.execute(select(m.Tracking.EmployeeID, m.Tracking.PayrollCoOnSiteID).distinct()).all()
    for eid, pid in epc_rows:
        if pid is None or (eid, pid) in seen_pairs:
            continue
        seen_pairs.add((eid, pid))
        db.add(m.EmployeePayrollCoOnSite(
            EmployeeID=eid, PayrollCoOnSiteID=pid,
            EmployeePayrollCoOnSiteJobApplicationStatusID=random.choices([7, 15, 3, 6], weights=[70, 15, 8, 7])[0]))
    # Customer payment status (the office list) and invoice segments. Own RNG so the rest of the seed is unchanged.
    _ps = _json.loads((_Path(__file__).parent / "_data" / "cust_payment_status.json").read_text(encoding="utf-8"))["rows"]
    db.add_all([m.PullDownCustPaymentStatus(PullDownCustPaymentStatusID=r["id"], PullDownCustPaymentStatus=r["name"],
                                            PullDownCustPaymentStatusSort=r["sort"]) for r in _ps])
    _rng = random.Random(4242)
    in_tracking = set(db.execute(select(m.Tracking.CustomerID).distinct()).scalars())
    with_job = set(db.execute(select(m.Project.CustomerID).where(m.Project.ExpenseTypeID.is_(None))).scalars())
    never = sorted(c.CustomerID for c in customers if c.CustomerID not in in_tracking and c.CustomerID in with_job
                   and not c.FutureSales and c.CustStatusID != 2 and c.CustContractWith_PayrollCoID not in (None, 8))
    for c in customers:
        c.SegmentNumber = 0
        if c.CustomerID in in_tracking:   # customers already worked for: an office-like spread of statuses
            c.CustPaymentStatusID = _rng.choices([11, 16, 14, 15, 17, 13, 19], weights=[55, 15, 10, 8, 5, 4, 3])[0]
    # Employee Quick Search (deterministic): the office's profile types (tblPullDownEmployeeProfileTypesLocal), the Max fields
    # as SetEmployeeMaxFields keeps them (latest WeekEndingDate of the non-expense rows, then the highest TrackingID), and the
    # demo permissions: the administrators and office managers may see every payroll company on site
    for i, (n, srt) in enumerate([("Main", 1), ("Recruit", 2), ("Health Care Employees", 5), ("Hold", 4), ("Research", 3), ("Profile 6", 6),
                                  ("Profile 7", 7), ("Profile 8", 8), ("Profile 9", 9), ("Profile 10", 10)], 1):
        db.add(m.PullDownEmployeeProfileType(PullDownEmployeeProfileTypeID=i, PullDownEmployeeProfileType=n, PullDownEmployeeProfileTypeSort=srt,
                                             PullDownEmployeeProfileTypeActive=True))
    best: dict = {}
    best_pc: dict = {}
    for t in db.execute(select(m.Tracking).where(m.Tracking.ExpenseTypeID.is_(None), m.Tracking.EmployeeID.is_not(None))).scalars():
        k = (t.WeekEndingDate, t.TrackingID)
        if t.EmployeeID not in best or k > best[t.EmployeeID]:
            best[t.EmployeeID] = k
        kp = (t.EmployeeID, t.PayrollCoOnSiteID)
        if kp not in best_pc or k > best_pc[kp]:
            best_pc[kp] = k
    for eid, (wd, tid) in best.items():
        e = db.get(m.Employee, eid)
        if e is not None:
            e.MaxTrackingID, e.MaxWeekEndingDate = tid, datetime.combine(wd, datetime.min.time()) if wd else None
    for pc in db.execute(select(m.EmployeePayrollCoOnSite)).scalars():
        k = best_pc.get((pc.EmployeeID, pc.PayrollCoOnSiteID))
        if k:
            pc.EmployeePayrollCoOnSiteMaxWeekEndingDate, pc.EmployeePayrollCoOnSiteMaxTrackingID = datetime.combine(k[0], datetime.min.time()), k[1]
    pcos_ids = [p.PullDownPayrollCoOnSiteID for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()]
    pf = {pid: m.Feature(ObjectName="Payroll Company On Site", ControlName=str(pid), FeatureTitle=f"Payroll Company On Site {pid}",
                         FeatureDescription="See this payroll company on site", FeatureSort=950 + pid) for pid in pcos_ids}
    db.add_all(pf.values())
    db.flush()
    for s in db.execute(select(m.OfficeStaff)).scalars():
        if s.OfficeStaffTitle in ("Administrator", "Office Manager"):
            for pid in pcos_ids:
                db.add(m.OfficeStaffPermission(OfficeStaffID=s.OfficeStaffID, FeatureID=pf[pid].FeatureID))
                db.add(m.PayrollCoOnSitePermission(OfficeStaffID=s.OfficeStaffID, PayrollCoOnSiteID=pid))
    # the This Week drop-down filter (deterministic, no random draws): every customer is a profile-type-1 customer shown in
    # Tracking, except a few never-worked ones (a different profile type, or Show In Tracking cleared)
    for c in customers:
        c.CustomerProfileTypeID, c.CustomerShowInTracking = 1, True
        if c.CustomerID not in in_tracking and c.CustomerID % 5 == 0:
            c.CustomerProfileTypeID = 2
        elif c.CustomerID not in in_tracking and c.CustomerID % 7 == 0:
            c.CustomerShowInTracking = False
    for k, cid in enumerate(never[:2]):   # two never-worked customers are segmented (invoice numbers start at N x 53 + 1)
        db.get(m.Customer, cid).SegmentNumber = k + 1
    # the flagship example is a customer on the current week's list (tracking in this week)
    worked = sorted(set(db.execute(select(m.Tracking.CustomerID).where(m.Tracking.WeekEndingDate == week_ending(date.today()))).scalars()))
    if len(worked) > 3:   # one customer is billed under a flagship: its This Week header + contacts come from the flagship
        db.get(m.Customer, worked[3]).FlagshipCustomerID = worked[0]
    _seed_hours_usage(db)
    db.commit()
    try:
        from . import demodocs
        demodocs.seed_demo_documents(customers)
    except Exception:  # noqa: BLE001 - demo convenience only; never block seeding
        pass
    return {"staff": len(staff), "employees": len(employees), "customers": len(customers), "projects": len(projects), "tracking": count}
