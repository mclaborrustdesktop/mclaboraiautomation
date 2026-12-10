"""basTrackingExport.TrackingExport (frmTrackingEdit Admin tab: Export All / Export Customer / Export Selected).

TrackingExport_GetData fills four tables, then TransferSpreadsheet writes qryTrackingExportEmployees / Customers /
Projects / Tracking into one workbook whose sheets are renamed Employees / Customers / Jobs / Assignments and
auto-fitted. Every fill uses

    WHERE tblTracking.WeekEndingDate = #week# AND tblTracking.ExpenseTypeID Is Null AND tblTracking.PlaceHolder = False
          [AND tblTracking.TrackingID In (<list>)]

The office writes the file to the mobile-app reports folder and opens it in Excel; the website hands the same
workbook to the browser under the same file name ("yyyy-mm-dd Tracking Export[ - Customer].xlsx")."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .xlsx_writer import Currency, workbook_sheets

EMPLOYEE_COLS = ["EmployeeID", "EmFirstName", "EmLastName", "FullName", "EmHomePhone", "EmMobilePhone", "EmEmail", "Trade", "EmAddress"]
CUSTOMER_COLS = (["CustomerID", "Salesman", "CustomerType", "CustBusName", "Street", "City", "State", "Zip", "MailAddress"]
                 + [f"{f}{n:02d}" for n in range(1, 11) for f in ("CustomerContactFName", "CustomerContactLName", "CustomerContactTitle",
                                                                 "CustomerContactEmail", "CustomerContactCell", "CustomerContactOfficePhone")])
PROJECT_COLS = ["ProjectID", "SiteName", "SiteStreet", "SiteCity", "SiteState", "SiteAddress", "StartDate", "ProjStartTime",
                "CustomerForeman", "CustomerForemanEmail", "CustomerForemanPhone", "ProjNote"]
TRACKING_COLS = ["TrackingID", "CustomerID", "ProjectID", "EmployeeID", "PayRate", "JobPosition", "Salesman", "SalesmanCell"]

# tblTrackingExportCustomerContacts.Sort: Switch(TitleID=18,1, 17,2, 7,3, 8,4, 26,5, other,99)
_TITLE_SORT = {18: 1, 17: 2, 7: 3, 8: 4, 26: 5}


def _amp(*parts) -> str:
    """The Access & operator: Null pieces become empty strings."""
    return "".join("" if p is None else str(p) for p in parts)


def sub_employee_convert_last_name(last):
    """basSUBEmployee.SUBEmployeeConvertLastName: drop a trailing '..' (SUB employees)."""
    if last is None:
        return None
    return last[:-2].strip() if last.endswith("..") else last


def _rows(db: Session, week: date, tracking_ids: list[int] | None) -> list:
    q = select(m.Tracking).where(m.Tracking.WeekEndingDate == week, m.Tracking.ExpenseTypeID.is_(None),
                                 m.Tracking.Placeholder.is_not(True))
    if tracking_ids is not None:
        q = q.where(m.Tracking.TrackingID.in_(tracking_ids))
    return list(db.execute(q).scalars())


def get_data(db: Session, week: date, tracking_ids: list[int] | None = None) -> dict | None:
    """TrackingExport_GetData. None = 'There is no data.' (tblTrackingExportEmployees is empty)."""
    ts = _rows(db, week, tracking_ids)

    # TrackingExportEmployees_Fill: tblTracking INNER JOIN tblEmployee LEFT JOIN tblPullDownTrade, DISTINCT, ORDER BY EmployeeID
    trades = {x.PullDownTradeID: x.PullDownTrade for x in db.execute(select(m.PullDownTrade)).scalars()}
    emps: dict[int, list] = {}
    for t in ts:
        e = t.employee
        if e is None or e.EmployeeID in emps:
            continue
        emps[e.EmployeeID] = [e.EmployeeID, e.EmFirstName, sub_employee_convert_last_name(e.EmLastName),
                              _amp(e.EmFirstName, " ", e.EmLastName), e.EmHomePhone, e.EmMobilePhone, e.EmEmail,
                              trades.get(e.EmTradeID), _amp(e.EmStreet, ", ", e.EmCity, ", ", e.EmState, " ", e.EmZip)]
    if not emps:
        return None
    employees = [emps[k] for k in sorted(emps)]

    # TrackingExportCustomers_Fill: INNER JOIN tblCustomer, LEFT JOIN customer type / salesman, ORDER BY CustomerID
    ctypes = {x.PullDownCustomerTypeID: x.PullDownCustomerType for x in db.execute(select(m.PullDownCustomerType)).scalars()}
    salesmen = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    titles = {x.PullDownCustomerContactTitleID: x.PullDownCustomerContactTitle
              for x in db.execute(select(m.PullDownCustomerContactTitle)).scalars()}
    custs: dict[int, list] = {}
    for t in ts:
        c = t.customer
        if c is None or c.CustomerID in custs:
            continue
        s = salesmen.get(c.SalesmanID)
        row = [c.CustomerID, _amp(s.PullDownSalesmanFName if s else None, " ", s.PullDownSalesmanLName if s else None),
               ctypes.get(c.CustomerTypeID), c.CustBusName, c.Street, c.City, c.State, c.Zip, getattr(c, "MailAddress", None)]
        # TrackingExportCustomerContacts_Fill: INNER JOIN tblPullDownCustomerContactTitles (contacts without a title are
        # left out), SELECT DISTINCT ... ORDER BY Sort, FName, LName; the first 10 fill slots 01-10.
        seen, contacts = set(), []
        for k in c.contacts:
            if k.CustomerContactTitleID is None or k.CustomerContactTitleID not in titles:
                continue
            key = (k.CustomerContactFName, k.CustomerContactLName, titles[k.CustomerContactTitleID], k.CustomerContactEmail,
                   k.CustomerContactCell, k.CustomerContactOfficePhone, _TITLE_SORT.get(k.CustomerContactTitleID, 99))
            if key not in seen:
                seen.add(key)
                contacts.append(key)
        contacts.sort(key=lambda x: (x[6], (x[0] or "").lower(), (x[1] or "").lower()))
        slots: list = []
        for x in contacts[:10]:
            slots += list(x[:6])
        row += slots + [None] * (60 - len(slots))
        custs[c.CustomerID] = row
    customers = [custs[k] for k in sorted(custs)]

    # TrackingExportProjects_Fill: INNER JOIN tblProject LEFT JOIN tblCustomerForeman ON SiteForemanID, ORDER BY ProjectID
    foremen = {f.CustomerForemanID: f for f in db.execute(select(m.CustomerForeman)).scalars()}
    projs: dict[int, list] = {}
    for t in ts:
        p = t.project
        if p is None or p.ProjectID in projs:
            continue
        f = foremen.get(p.SiteForemanID)
        projs[p.ProjectID] = [p.ProjectID, p.SiteName, p.SiteStreet, p.SiteCity, p.SiteState,
                              _amp(p.SiteStreet, ", ", p.SiteCity, ", ", p.SiteState, "  ", p.SiteZip),
                              p.StartDate, p.ProjStartTime, f.CustomerForeman if f else None,
                              getattr(f, "CustomerForemanEmail", None) if f else None, f.CustomerForemanPhone if f else None,
                              p.ProjNote]
    projects = [projs[k] for k in sorted(projs)]

    # TrackingExportTracking_Fill: INNER JOIN tblProject, tblCustomerWeeks (AssignYear/Week/Customer), tblEmployee;
    # LEFT JOIN tblPullDownWCC and the customer-week salesman. ORDER BY CustomerID, ProjectID, EmployeeID.
    cws = {(w.CustomerID, w.AssignWeek, w.AssignYear): w for w in db.execute(
        select(m.CustomerWeek).where(m.CustomerWeek.CustomerID.in_({t.CustomerID for t in ts}))).scalars()}
    assigns = []
    for t in ts:
        p, e = t.project, t.employee
        w = cws.get((t.CustomerID, t.AssignWeek, t.AssignYear))
        if p is None or e is None or w is None:
            continue
        q = {None: "", 2: "Licensed", 3: "Helper", 4: "Helper"}
        qual = q.get(e.EmQualificationID) if e.EmQualificationID in q else None   # Switch() with no match is Null
        wcc = p.wcc.PullDownWCCDesc if p.wcc else None
        s = salesmen.get(w.CustomerWeekSalesmanID)
        assigns.append(((t.CustomerID, t.ProjectID, t.EmployeeID, t.TrackingID),
                        [t.TrackingID, t.CustomerID, t.ProjectID, t.EmployeeID,
                         None if t.PayRate is None else Currency(float(t.PayRate)),
                         _amp(qual, " ", wcc or "").strip(),
                         None if w.CustomerWeekSalesmanID is None else _amp(s.PullDownSalesmanFName if s else None, " ",
                                                                            s.PullDownSalesmanLName if s else None),
                         s.PullDownSalesmanCell if s else None]))
    assigns.sort(key=lambda x: x[0])
    return {"Employees": employees, "Customers": customers, "Jobs": projects, "Assignments": [a[1] for a in assigns]}


def file_name(week: date, customer: str = "") -> str:
    base = f"{week:%Y-%m-%d} Tracking Export"
    return f"{base}.xlsx" if not customer else f"{base} - {customer}.xlsx"


def build(db: Session, week: date, tracking_ids: list[int] | None = None) -> bytes | None:
    d = get_data(db, week, tracking_ids)
    if d is None:
        return None
    return workbook_sheets([("Employees", EMPLOYEE_COLS, d["Employees"]), ("Customers", CUSTOMER_COLS, d["Customers"]),
                            ("Jobs", PROJECT_COLS, d["Jobs"]), ("Assignments", TRACKING_COLS, d["Assignments"])])
