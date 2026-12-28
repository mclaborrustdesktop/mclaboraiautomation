from __future__ import annotations

import json
from decimal import Decimal
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import audit, webstore
from .. import models as m
from ..config import settings
from ..database import get_db
from ..integrity import validate_references
from ..schemas import Page, TrackingCreate, TrackingOut, TrackingSummary, TrackingUpdate
from ..search import DEFAULT_PAGE_SIZE, TRACKING_MAX_PAGE_SIZE, search_tracking, tracking_summary
from ..seed import access_week_year, week_ending
from typing import Any

from ..security import individual_identity, payroll_scope, payroll_scope_both, require_feature, require_individual_if_configured

router = APIRouter(prefix="/api/tracking", tags=["tracking"])


def customer_scope_guard(request: Request, customer_id: int | None = None, project_id: int | None = None, db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_feature("tracking.view"))) -> None:
    """Per-customer authorization of the routes keyed by a customer / project id (path or query parameter of the same name). PREPARED, OFF by default (REQUIRE_INDIVIDUAL_IDENTITY): with individual identities the
    caller must be a salesman record (Access: "not set up as a salesman and cannot view Tracking records") and the customer's Contract With payroll company must be one the person holds
    (qryContractWithPermissions / FeaturePermission "Contract With"). Access applies this only through the main screen's two customer drop-downs (own / all by See Customers, and this week's assigned
    customers by company); the routes themselves were reachable by any id."""
    if not settings.require_individual_identity:
        return
    if not individual_identity(request, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This list depends on who you are, and this session is not tied to one person.")
    if customer_id is None and project_id is not None:
        customer_id = db.execute(select(m.Project.CustomerID).where(m.Project.ProjectID == project_id)).scalar()
    if customer_id is None:
        return
    sc = user_scope(db, user)
    if not sc["salesmen"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The logged in user is not set up as a salesman and cannot view Tracking records.")
    pc = db.execute(select(m.Customer.CustContractWith_PayrollCoID).where(m.Customer.CustomerID == customer_id)).scalar()
    if pc is not None and pc not in sc["pcos"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this customer.")

def document_scope(request: Request, db: Session, user: m.OfficeStaff, entity: str, entity_id: int) -> None:
    """The same per-customer / per-company authorization for the stored office documents (timesheet copies, customer contract / W-9 / WC / GL files) so a document link cannot be
    used to get around the guard of the routes above. PREPARED, OFF by default (REQUIRE_INDIVIDUAL_IDENTITY). A tracking document also needs the record's payroll company in the
    caller's tblPayrollCoOnSitePermissions scope; refusals use the same answer as an unknown id for the company check (404) and 403 for the customer check."""
    from .. import company_scope

    if company_scope.current(db) is not None:
        # round 59: on real data every stored document of a customer / assignment follows the CALLER'S company scope (the shared password's approved companies, or the person's own): the
        # owner record is looked up through the scoped session, so a customer outside SHARED_CONTRACT_WITH or an assignment outside SHARED_PAYROLL_COMPANIES answers 404 exactly like an
        # unknown id (no existence oracle) and its files cannot be listed or fetched by id.
        owner = db.get(m.Customer, entity_id) if entity == "customer" else (db.get(m.Tracking, entity_id) if entity == "tracking" else None)
        if owner is None:
            _404()
    if not settings.require_individual_identity:
        return
    customer_id = entity_id if entity == "customer" else None
    if entity == "tracking":
        t = db.execute(select(m.Tracking.CustomerID, m.Tracking.PayrollCoOnSiteID).where(m.Tracking.TrackingID == entity_id)).first()
        if t is None:
            _404()
        customer_id = t[0]
        if t[1] is not None and t[1] not in payroll_scope(request, db, user):
            _404()
    customer_scope_guard(request, customer_id, None, db, user)


_OPTS = (
    selectinload(m.Tracking.employee), selectinload(m.Tracking.customer), selectinload(m.Tracking.project),
    selectinload(m.Tracking.payroll_co_on_site),
)


def _load(db: Session, tracking_id: int, for_update: bool = False) -> m.Tracking:
    stmt = select(m.Tracking)
    if for_update and settings.db_backend != "sqlite":
        stmt = stmt.with_for_update()  # serialises two people saving the same week at the same moment
    t = db.execute(stmt.options(*_OPTS).where(m.Tracking.TrackingID == tracking_id)).scalar_one_or_none()
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tracking record not found")
    return t


def tracking_out(t: m.Tracking) -> TrackingOut:
    out = TrackingOut.model_validate(t)
    s = tracking_summary(t)
    out.employee_name, out.customer_name, out.site_name, out.payroll_on_site = s["employee_name"], s["customer_name"], s["site_name"], s["payroll_on_site"]
    out.version = audit.row_version(t)
    return out


_HOURS = ("SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours")


def recalc(db: Session, t, regular_override: float | None = None) -> None:
    """Runs the Access DoCalculations with its two lookups: the site state's sick-time accrual
    (tblPullDownStates.PullDownStateWorkHoursFor1SickTimeHour) and tblEmployee.ExcludeSickTime."""
    rate = None
    sid = getattr(t, "SiteStateID", None)
    if sid is None and getattr(t, "ProjectID", None):
        p = db.get(m.Project, t.ProjectID)
        if p is not None and getattr(p, "SiteStateCityID", None):
            sc = db.get(m.PullDownStateCity, p.SiteStateCityID)
            sid = sc.StateID if sc else None
            t.SiteStateID = sid
    if sid:
        st = db.get(m.PullDownState, sid)
        rate = st.PullDownStateWorkHoursFor1SickTimeHour if st else None
    excl = False
    if getattr(t, "EmployeeID", None):
        e = db.get(m.Employee, t.EmployeeID)
        excl = bool(e and e.ExcludeSickTime)
    t.recompute(sick_rate_hours=rate, exclude_sick=excl, regular_override=regular_override)


def _fore_hex(v) -> str | None:
    """An Access long color (BGR) as #rrggbb."""
    if v is None:
        return None
    n = int(v)
    return f"#{n & 255:02x}{(n >> 8) & 255:02x}{(n >> 16) & 255:02x}"


def office_week_locked(d) -> bool:
    """The Access rule (frmTrackingEdit txtAssignDate_AfterUpdate): the week is read-only when
    DSum("WeekLocked*1","tblCustomerWeeks","WeekEndingDate=#d#") > 0 - any customer-week of that
    Friday locked in the office locks the screen. The website's own Lock Weeks store adds to it."""
    from ..database import SessionLocal

    if d is None:
        return False
    try:
        with SessionLocal() as s2:
            lo = datetime.combine(d, datetime.min.time())
            hi = lo + timedelta(days=1)
            return s2.execute(select(m.CustomerWeek.CustomerWeekID).where(
                m.CustomerWeek.WeekEndingDate >= lo, m.CustomerWeek.WeekEndingDate < hi,
                m.CustomerWeek.WeekLocked.is_(True)).limit(1)).first() is not None
    except Exception:  # noqa: BLE001 - a mirror without the table yet: no office locks
        return False


def week_locked(d) -> bool:
    return webstore.week_is_locked(d) or office_week_locked(d)


def _refuse_locked(we) -> None:
    """Access makes the tracking screens read-only for a locked week (frmLockWeeks / tblCustomerWeeks.WeekLocked)."""
    d = we.date() if isinstance(we, datetime) else we
    if d is not None and week_locked(d):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Week ending {d} is locked (Lock Weeks). Unlock it on the Lock Weeks screen to make changes.")


def _check_numbers(data: dict) -> None:
    """Hours 0-24 per day, rates not negative: the rules the Access form enforces with its own checks."""
    problems = []
    for k in _HOURS:
        v = data.get(k)
        if v is not None and not 0 <= float(v) <= 24:
            problems.append(f"{k[:3]} hours must be between 0 and 24")
    for k in ("PayRate", "OTPayRate", "BillRate", "BillRateOT"):
        v = data.get(k)
        if v is not None and (float(v) < 0 or float(v) > 1000):
            problems.append(f"{k} must be between 0 and 1000")
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(problems))


def _employee_usable(db: Session, employee_id: int) -> None:
    e = db.get(m.Employee, employee_id)
    if e is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown employee")
    if e.EmployeeNoCommunication:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{e.full_name} is marked 'do not contact' and cannot be assigned")
    if e.status and (e.status.PullDownEmployeeStatus or "").strip().lower() in ("do not use", "inactive"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{e.full_name} has status '{e.status.PullDownEmployeeStatus}' and cannot be assigned")


@router.get("/weeks")
def weeks(db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    # the two most recent years of weeks; older weeks are reached by typing a date
    rows = db.execute(select(m.Tracking.WeekEndingDate).distinct().order_by(m.Tracking.WeekEndingDate.desc()).limit(104)).all()
    current = week_ending(date.today())
    # On the PostgreSQL mirror WeekEndingDate comes back as a datetime; normalise to date so dates never mix with datetimes.
    seen = {(d.date() if isinstance(d, datetime) else d) for (d,) in rows if d is not None}
    dates = sorted(seen | {current, current + timedelta(weeks=1)}, reverse=True)
    return {"current": current, "weeks": dates}


@router.get("", response_model=Page[TrackingSummary], dependencies=[Depends(customer_scope_guard)])
def list_tracking(
    week_ending_date: date | None = None,
    employee_id: int | None = None,
    customer_id: int | None = None,
    project_id: int | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=TRACKING_MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
    _: m.OfficeStaff = Depends(require_feature("tracking.view")),
):
    rows, total = search_tracking(db, week_ending_date, employee_id, customer_id, project_id, q, page, page_size)
    return Page(items=[tracking_summary(t) for t in rows], total=total, page=page, page_size=page_size)


def _validate_refs(db: Session, data: dict) -> None:
    if "EmployeeID" in data and db.get(m.Employee, data["EmployeeID"]) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown employee")
    if "ProjectID" in data:
        p = db.get(m.Project, data["ProjectID"])
        if p is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown project")
        data.setdefault("CustomerID", p.CustomerID)
        if data.get("CustomerID") != p.CustomerID:
            data["CustomerID"] = p.CustomerID  # project owns the customer relationship


@router.post("", response_model=TrackingOut, status_code=201)
def create_tracking(body: TrackingCreate, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    data = body.model_dump()
    _validate_refs(db, data)
    _employee_usable(db, data["EmployeeID"])
    _check_numbers(data)
    validate_references(db, m.Tracking, {k: data.get(k) for k in ("PayrollCoOnSiteID",)})
    we = week_ending(data["WeekEndingDate"])
    _refuse_locked(we)
    dup = db.execute(
        select(m.Tracking.TrackingID).where(
            m.Tracking.EmployeeID == data["EmployeeID"], m.Tracking.ProjectID == data["ProjectID"], m.Tracking.WeekEndingDate == we
        )
    ).first()
    if dup:
        raise HTTPException(status.HTTP_409_CONFLICT, "This employee is already assigned to that job for this week")
    aw, ay = access_week_year(we)   # the Access DatePart("ww", d, 7, 1) numbering, not ISO
    data["WeekEndingDate"] = we
    if data.get("OTPayRate") is None:
        data["OTPayRate"] = round(float(data["PayRate"]) * 1.5, 2)
    if data.get("BillRateOT") is None:
        data["BillRateOT"] = round(float(data["BillRate"]) * 1.5, 2)
    t = m.Tracking(**data, AssignWeek=aw, AssignYear=ay, AssignmentUserName=user.Initials)
    recalc(db, t)
    db.add(t)
    db.flush()
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="tracking.create", OfficeStaffActivityObjectID=t.TrackingID))
    db.commit()
    t = _load(db, t.TrackingID)
    audit.record(user, "tracking.create", "tblTracking", t.TrackingID, None, audit.snapshot(t), summary=f"{t.employee.full_name if t.employee else ''} @ {t.project.SiteName if t.project else ''} week ending {we}")
    return tracking_out(t)


class BulkAssignRequest(BaseModel):
    ProjectID: int
    EmployeeIDs: list[int] = Field(..., min_length=1, max_length=100)
    WeekEndingDate: date
    PayrollCoOnSiteID: int | None = None
    PayRate: float | None = None  # None = use each employee's base rate
    BillRate: float | None = None  # None = pay rate x bill multiplier
    BillMultiplier: float = 1.5


@router.post("/bulk")
def bulk_assign(body: BulkAssignRequest, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """Assign several employees to one job for one week (from AI search multi-select)."""
    p = db.get(m.Project, body.ProjectID)
    if p is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown project")
    we = week_ending(body.WeekEndingDate)
    _refuse_locked(we)
    aw, ay = access_week_year(we)
    created, skipped = [], []
    for eid in dict.fromkeys(body.EmployeeIDs):
        e = db.get(m.Employee, eid)
        if e is None:
            skipped.append({"EmployeeID": eid, "reason": "unknown employee"})
            continue
        dup = db.execute(
            select(m.Tracking.TrackingID).where(m.Tracking.EmployeeID == eid, m.Tracking.ProjectID == p.ProjectID, m.Tracking.WeekEndingDate == we)
        ).first()
        if dup:
            skipped.append({"EmployeeID": eid, "name": e.full_name, "reason": "already assigned that week"})
            continue
        pay = body.PayRate if body.PayRate is not None else float(e.BaseSalary or 0)
        bill = body.BillRate if body.BillRate is not None else round(pay * body.BillMultiplier, 2)
        t = m.Tracking(
            CustomerID=p.CustomerID, EmployeeID=eid, ProjectID=p.ProjectID, WeekEndingDate=we, AssignWeek=aw, AssignYear=ay,
            PayrollCoOnSiteID=body.PayrollCoOnSiteID, PayRate=pay, OTPayRate=round(pay * 1.5, 2), BillRate=bill, BillRateOT=round(bill * 1.5, 2),
            WCC=p.wcc.PullDownWCC if p.wcc else None, AssignmentUserName=user.Initials,
        )
        recalc(db, t)
        db.add(t)
        db.flush()
        created.append({"TrackingID": t.TrackingID, "EmployeeID": eid, "name": e.full_name, "PayRate": pay, "BillRate": bill})
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="tracking.bulk_assign", OfficeStaffActivityObjectID=p.ProjectID))
    db.commit()
    for row in created:
        audit.record(user, "tracking.create", "tblTracking", row["TrackingID"], None, {"EmployeeID": row["EmployeeID"], "ProjectID": p.ProjectID, "WeekEndingDate": we.isoformat(), "PayRate": row["PayRate"], "BillRate": row["BillRate"]},
                     summary=f"{row['name']} @ {p.SiteName} week ending {we}")
    return {"project": p.SiteName, "week_ending": we, "created": created, "skipped": skipped}


# ---------------------------------------------------------------------------
# The Access This Week screen (frmTrackingEdit + sfrTrackingEditHolding), extracted from the
# original front-end with Access SaveAsText on a scratch copy (macros force-disabled, no record
# read, original file untouched). The web page renders the subform's exact visible columns; this
# endpoint supplies the data the approved mirror has for them, plus the header lookups.
class SemusResetBody(BaseModel):
    week: date
    customer_id: int
    project_id: int | None = None


@router.post("/semus-reset")
def semus_reset(body: SemusResetBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cboCustomerSelectDropDown / cboProjectSelectDropDown AfterUpdate -> UpdateSemus Null: after the sheet is refilled every
    Seamus 'Y' is cleared and an 'X' is kept ("WHERE [EmFirstName] Is Not Null AND Nz([Semus],'')<>'X'"); SaveData carries the
    holding's Semus into tblTracking. Called by the page when the week, customer or job selection changes."""
    we = week_ending(body.week)
    q = select(m.Tracking).where(m.Tracking.WeekEndingDate == we, m.Tracking.CustomerID == body.customer_id,
                                 m.Tracking.Semus.isnot(None), m.Tracking.Semus != "X")
    if body.project_id:
        q = q.where(m.Tracking.ProjectID == body.project_id)
    rows = list(db.execute(q).scalars())
    for t in rows:
        t.Semus = None
    if rows:
        db.commit()
    return {"cleared": len(rows)}


def access_text_key(s: str | None) -> tuple:
    """The order Access gives text in a datasheet sort (ACE "General" order, verified on all 64,406 office customer-weeks):
    upper/lower case and accents compared alike, hyphens and apostrophes ignored at first (Windows word sort), and spaces,
    then punctuation and symbols, then digits, then letters."""
    import unicodedata

    def rank(c: str) -> tuple[int, int]:
        return (0, ord(c)) if c.isspace() else (2, ord(c)) if c.isdigit() else (3, ord(c)) if c.isalpha() else (1, ord(c))

    s = s or ""
    folded = s.replace("-", "").replace("'", "").casefold()
    base = "".join(c for c in unicodedata.normalize("NFD", folded) if not unicodedata.combining(c))
    return (tuple(rank(c) for c in base), tuple(rank(c) for c in folded), s.casefold())


def salesman_order_key(s) -> tuple:
    """ORDER BY PullDownSalesmanSort, FName, LName as Access (Jet) sorts it: a blank Sort first, then the text in Access order."""
    return (s.PullDownSalesmanSort is not None, s.PullDownSalesmanSort or 0, access_text_key(s.PullDownSalesmanFName),
            access_text_key(s.PullDownSalesmanLName), s.PullDownSalesmanID)


def _snap_names(t: m.Tracking) -> tuple[str | None, str | None, str | None]:
    """First / middle / last name saved on the assignment (what Access shows). A row the office has not synchronized since the
    columns were approved has no saved name yet: it shows the employee's current name until the next synchronization."""
    if t.EmFirstName is None and t.EmLastName is None:
        e = t.employee
        return (e.EmFirstName, e.EmMiddle, e.EmLastName) if e else (None, None, None)
    return t.EmFirstName, t.EmMiddle, t.EmLastName


def _snap_job(t: m.Tracking) -> str | None:
    if t.SiteName is None:
        return t.project.SiteName if t.project else None
    return t.SiteName


def _snap_state(t: m.Tracking) -> str | None:
    if t.SiteName is None:            # the saved job fields arrive together; until then the job's current state
        return t.project.SiteState if t.project else None
    return t.SiteState


def _snap_initials(t: m.Tracking) -> str | None:
    if t.PayrollCoOnSiteInitials is None:
        return t.payroll_co_on_site.PullDownPayrollCoOnSiteInitials if t.payroll_co_on_site else None
    return t.PayrollCoOnSiteInitials


@router.get("/edit-screen")
def edit_screen(request: Request, week: date | None = Query(None), customer_id: int | None = Query(None),
                project_id: int | None = Query(None), db: Session = Depends(get_db),
                _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    require_individual_if_configured(request, _)          # prepared, OFF by default (REQUIRE_INDIVIDUAL_IDENTITY): the customer / salesman scope below depends on WHO is signed in
    we = week_ending(week or date.today())
    d = we.date() if isinstance(we, datetime) else we
    # Access selects the sheet by the stored week number, not by the week-ending date: qryTrackingEdit_Append filters
    # AssignWeek = txtAssignWeek AND AssignYear = txtAssignYear, both =DatePart("ww"/"yyyy", txtAssignDate, 7, 1). On most
    # weeks the two agree; on 89 office weeks (1999-2000, 2010-2011) the stored week number belongs to the neighbouring date.
    sel_week, sel_year = access_week_year(d)
    bounds = (m.Tracking.AssignWeek == sel_week) & (m.Tracking.AssignYear == sel_year)

    # The customers with assignments this week (SetCustomerID, ShowContractProblems, the WC / GL checks).
    cust_rows = db.execute(
        select(m.Customer.CustomerID, m.Customer.CustBusName, m.Customer.ContractOnFile, m.Customer.ContractDate)
        .join(m.Tracking, m.Tracking.CustomerID == m.Customer.CustomerID)
        .where(bounds).distinct().order_by(m.Customer.CustBusName)).all()
    # SetCustomerID: ORDER BY CustomerBusName in Access text order (round 71: the database's own order put names with a hyphen
    # or an apostrophe elsewhere than Access does)
    assigned = sorted(({"CustomerID": c, "name": n, "contract_on_file": bool(cof), "contract_date": cd} for c, n, cof, cd in cust_rows),
                      key=lambda a: (access_text_key(a["name"]), a["CustomerID"]))
    scope = user_scope(db, _)
    # Assigned Cust drop-down (FillCustomerSelectDropDown -> tblTrackingEditCustomerSelectDropDown):
    # qryTrackingEditCustomerSelectDropDown_Append = every tblCustomer with CustomerProfileTypeID = 1 AND
    # CustomerShowInTracking = True, ORDER BY CustBusName; columns Customer, Payroll Company (tblPullDownContractWith_PayrollCo
    # name), Status (tblPullDownCustStatus). The SeePayrollCo / SeeCustomer steps depend on the logged-in office staff member
    # (qryContractWithPermissions, GetPullDownSalesmanSeeCustomersID); the website has one shared login, which sees every
    # customer (SeeCustomersID 3) of every payroll company.
    PC, CS = m.PullDownContractWithPayrollCo, m.PullDownCustStatus
    customers = [{"CustomerID": c, "name": n, "payroll_co": pc, "status": st, "contract_on_file": bool(cof), "contract_date": cd, "_s": (sid, csid, pcid)}
                 for c, n, pc, st, cof, cd, sid, csid, pcid in db.execute(
                     select(m.Customer.CustomerID, m.Customer.CustBusName, PC.PullDownContractWith_PayrollCoName, CS.PulldownCustStatus,
                            m.Customer.ContractOnFile, m.Customer.ContractDate, m.Customer.SalesmanID, m.Customer.ContractSalesmanID,
                            m.Customer.CustContractWith_PayrollCoID)
                     .outerjoin(PC, PC.PullDownContractWith_PayrollCoID == m.Customer.CustContractWith_PayrollCoID)
                     .outerjoin(CS, CS.PulldownCustStatusID == m.Customer.CustStatusID)
                     .where(m.Customer.CustomerProfileTypeID == 1, m.Customer.CustomerShowInTracking.is_(True))).all()]
    customers.sort(key=lambda cr: (access_text_key(cr["name"]), cr["CustomerID"]))   # the row source ORDER BY CustBusName, in Access text order (round 71)
    # SeePayrollCo (qryContractWithPermissions) and SeeCustomer (GetPullDownSalesmanSeeCustomersID 1 / 2 / 3, other = read-only)
    refusal = None
    if not scope["salesmen"]:
        customers, refusal = [], {"title": "Assign Cust", "message": "The logged in user is not set up as a salesman and cannot view Tracking records."}
    from .. import company_scope as _cs

    _sc = _cs.current(db)
    if refusal is None and _sc is not None and _sc["shared"] and not _sc["companies"] and not _sc["unassigned_employees"]:
        refusal = {"title": "Payroll companies", "message": "The shared password has not been given access to any payroll company yet, so no assignments are shown. The owner chooses the companies (SHARED_PAYROLL_COMPANIES)."}
    kept = []
    for cr in customers:
        sid, csid, pcid = cr.pop("_s")
        if not (pcid is None or pcid in scope["pcos"]):
            continue
        own = sid in scope["salesmen"] or csid in scope["salesmen"] or (sid is None and csid is None)
        see = scope["see"]
        if see == 1 and not own:
            continue
        cr["see_customer"] = True if see in (1, 3) else (own if see == 2 else False)
        kept.append(cr)
    customers = kept
    # SetCustomerID's list: the payroll-company filter only
    pc_of = {c: p for c, p in db.execute(select(m.Customer.CustomerID, m.Customer.CustContractWith_PayrollCoID).where(
        m.Customer.CustomerID.in_([a["CustomerID"] for a in assigned]))).all()}
    assigned = [a for a in assigned if pc_of.get(a["CustomerID"]) is None or pc_of.get(a["CustomerID"]) in scope["pcos"]]

    if customer_id and settings.require_individual_identity and customer_id not in ({c["CustomerID"] for c in customers} | {x["CustomerID"] for x in assigned}):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this customer.")      # prepared, OFF by default: a customer outside the person's drop-down cannot be opened by id (Access only offers the permitted ones)

    # The OnSite button's payroll-company list (tblPullDownPayrollCoOnSite, mirrored).
    payroll_cos = [{"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials,
                    "name": p.PullDownPayrollCoOnSiteName}
                   for p in db.execute(select(m.PullDownPayrollCoOnSite)
                                       .order_by(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteSort)).scalars()]

    projects = []
    if customer_id:
        proj_rows = db.execute(
            select(m.Project.ProjectID, m.Project.SiteName).join(m.Tracking, m.Tracking.ProjectID == m.Project.ProjectID)
            .where(bounds, m.Tracking.CustomerID == customer_id).distinct().order_by(m.Project.ProjectID)).all()
        # round 71: the row source is SELECT DISTINCT ProjectID, ... with no ORDER BY, so Access lists the jobs by ProjectID
        # cboProjectSelectDropDown: DoNotShowInTracking jobs only with FeaturePermission(me, "All Jobs in Tracking", "All Jobs in Tracking")
        hide = set()
        if not feature_permission(db, _, "All Jobs in Tracking", "All Jobs in Tracking"):
            hide = {p for (p,) in db.execute(select(m.Project.ProjectID).where(m.Project.ProjectID.in_([p for p, _s in proj_rows]),
                                                                                m.Project.DoNotShowInTracking.is_(True))).all()}
        projects = [{"ProjectID": p, "SiteName": s} for p, s in proj_rows if p not in hide]

    def _wc_gl(c: m.Customer, src: m.Customer | None = None) -> tuple[date | None, date | None]:
        """The Access suffix rule: field name + payroll-co initials ('GS' and unknown -> no suffix, '&' -> '_'). The suffix
        comes from the customer's Contract With; the dates from src (the flagship customer, when the header uses it)."""
        src = src or c
        sfx = ""
        if c.CustContractWith_PayrollCoID:
            pc = db.get(m.PullDownContractWithPayrollCo, c.CustContractWith_PayrollCoID)
            ini = (pc.PullDownContractWith_PayrollCoInitials or "") if pc else ""
            if ini and ini != "GS":
                cand = ini.replace("&", "_")
                if hasattr(c, f"WCxDate{cand}"):
                    sfx = cand
        return getattr(src, f"WCxDate{sfx}", None) or src.WCxDate, getattr(src, f"GLxDate{sfx}", None) or src.GLxDate

    # WC / GL dates per assigned customer (the Missing/Expired WC/GL checks)
    # Round 66: this loop used to run one single-row db.get() per customer and one per Contract-With row (about 3,300 statements per request - the 8-14 s load on Railway, where every
    # statement is a network round trip). Load the customers and the (small) Contract-With table with a few set-based queries instead; db.get() then answers from the session. The
    # objects are held in _preloaded because the session only keeps weak references. Same rows, same values: only the number of statements changes.
    _preloaded: list = list(db.execute(select(m.PullDownContractWithPayrollCo)).scalars().all())
    _cust_ids = sorted({cr["CustomerID"] for cr in assigned + customers if cr.get("CustomerID") is not None})
    for _i in range(0, len(_cust_ids), 500):
        _preloaded.extend(db.execute(select(m.Customer).where(m.Customer.CustomerID.in_(_cust_ids[_i:_i + 500]))).scalars().all())
    cert_dates = {}
    for cr in assigned + customers:
        cobj = db.get(m.Customer, cr["CustomerID"])
        if cobj is not None:
            wcx, glx = _wc_gl(cobj)
            cr["wcx_date"], cr["glx_date"] = wcx, glx
            cert_dates[cr["CustomerID"]] = (wcx, glx)

    # The exact Access Job App Problems source: EmployeePayrollCoOnSite status Not In (7, 15).
    problem_emp_ids = [eid for (eid,) in db.execute(
        select(m.Tracking.EmployeeID).distinct()
        .join(m.EmployeePayrollCoOnSite,
              (m.Tracking.EmployeeID == m.EmployeePayrollCoOnSite.EmployeeID)
              & (m.Tracking.PayrollCoOnSiteID == m.EmployeePayrollCoOnSite.PayrollCoOnSiteID))
        .where(bounds, m.EmployeePayrollCoOnSite.EmployeePayrollCoOnSiteJobApplicationStatusID.notin_((7, 15)))).all()]

    # Header strip (Access filled these from tblCustomer on customer selection).
    customer_info = None
    if customer_id:
        c = db.get(m.Customer, customer_id)
        if c is not None:
            # cboCustomerSelectDropDown_AfterUpdate reads salesman, payment status, contract date, WC/GL dates and the
            # invoice options from the FLAGSHIP customer when the customer has one (txtFlagshipCustomerID = Column(8))
            hc = (db.get(m.Customer, c.FlagshipCustomerID) if c.FlagshipCustomerID else None) or c
            salesman = salesman_email = None
            if hc.SalesmanID:
                s = db.get(m.PullDownSalesman, hc.SalesmanID)
                if s is not None:
                    salesman = f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}".strip()
                    salesman_email = s.PullDownSalesmanEmail  # the Access salesmen send uses exactly this column
            contract_with = None
            band_color = band_fore = None
            if c.CustContractWith_PayrollCoID:
                pc = db.get(m.PullDownContractWithPayrollCo, c.CustContractWith_PayrollCoID)
                contract_with = pc.PullDownContractWith_PayrollCoName if pc else None
                # the Access GetColorBackAndForeLong(txtContractWith_PayrollCoColorID): the nav band and
                # the Contract With box take the payroll company's color
                if pc is not None and pc.PullDownContractWith_PayrollCoColorID:
                    col = db.get(m.PullDownColor, pc.PullDownContractWith_PayrollCoColorID)
                    if col is not None:
                        band_color, band_fore = col.PullDownColorHex, _fore_hex(col.PullDownColorForeColor)
            wcx, glx = _wc_gl(c, hc)
            # cboCustomerSelectDropDown_AfterUpdate: Select Case Nz(varCustContractWith_PayrollCoID, 0) - 0, 2, 6 leave the six boxes
            # Null; otherwise the suffixed columns (GS = no suffix, '&' -> '_') of the customer or its flagship, no fallback.
            hdr = {k: None for k in ("hl_sales_contract", "hl_w9", "hl_wcx", "hl_glx", "wcx", "glx")}
            if (c.CustContractWith_PayrollCoID or 0) not in (0, 2, 6):
                pcx = db.get(m.PullDownContractWithPayrollCo, c.CustContractWith_PayrollCoID)
                ini = (pcx.PullDownContractWith_PayrollCoInitials or "") if pcx else ""
                sx = "" if ini in ("", "GS") else ini.replace("&", "_")
                hdr = {"hl_sales_contract": getattr(hc, f"HLinkSalesContract{sx}", None), "hl_w9": getattr(hc, f"HLinkW9{sx}", None),
                       "hl_wcx": getattr(hc, f"HLinkWCxDate{sx}", None), "hl_glx": getattr(hc, f"HLinkGLxDate{sx}", None),
                       "wcx": getattr(hc, f"WCxDate{sx}", None), "glx": getattr(hc, f"GLxDate{sx}", None)}
            pay_status = None
            if hc.CustPaymentStatusID is not None:   # DLookup on tblPullDownCustPaymentStatusLocal
                ps = db.get(m.PullDownCustPaymentStatus, hc.CustPaymentStatusID)
                pay_status = ps.PullDownCustPaymentStatus if ps else None
            # The QuickBooks figures, exactly as the Access VBA reads them (DMax Aging; OpenBalance of
            # the non-TOTAL summary row). tblQBOpenInvoices reaches the mirror through the existing AR
            # upload pipeline; where it is absent (the demo), the boxes stay empty like a fresh file.
            oldest_aging = total_owed = None
            qb = False
            try:
                from sqlalchemy import inspect as _sa_inspect

                if _sa_inspect(db.get_bind()).has_table("tblQBOpenInvoices"):
                    qb = True
                    QB = m.QBOpenInvoice
                    # Me.txtMaxOfAging = DMax("Aging", "tblQBOpenInvoices", "CustomerID=" & lngCustomerID)
                    oldest_aging = db.execute(select(func.max(QB.Aging)).where(QB.CustomerID == customer_id)).scalar()
                    # DLookup("OpenBalance", "tblQBOpenInvoices", "CustomerID=.. AND TotalDesc Is Not Null AND TotalDesc <>'TOTAL'"):
                    # the first such row (the customer's summary line), in the table's key order
                    total_owed = db.execute(select(QB.OpenBalance).where(QB.CustomerID == customer_id, QB.TotalDesc.is_not(None),
                                                                         func.upper(QB.TotalDesc) != "TOTAL")
                                            .order_by(QB.QBOpenInvoicesID).limit(1)).scalar()
            except Exception:  # noqa: BLE001 - the table is absent until the first synchronization after the approval
                qb = False
            customer_info = {"name": c.CustBusName, "salesman": salesman, "salesman_email": salesman_email,
                             "contract_with": contract_with,
                             "contract_date": hc.ContractDate, "wcx_date": hdr["wcx"], "glx_date": hdr["glx"], "payment_status": pay_status,
                             # sfrTrackingEditInvoiceNote / sfrTrackingEditCustomerNote: tblCustomer of the customer itself
                             "invoice_note": c.InvoiceNote, "customer_note": c.CustomerNote,
                             "hl_sales_contract": hdr["hl_sales_contract"], "hl_w9": hdr["hl_w9"], "hl_wcx": hdr["hl_wcx"], "hl_glx": hdr["hl_glx"],
                             "flagship_customer_id": c.FlagshipCustomerID,
                             "qb_available": qb, "oldest_invoice_aging": oldest_aging,
                             "total_owed": float(total_owed) if total_owed is not None else None,
                             "band_color": band_color, "band_fore": band_fore,
                             # chkTotalByJobInvoice / chkSendTimesheetsWithInvoice load from the customer
                             "total_by_job_invoice": bool(hc.TotalByJobInvoice),
                             "send_timesheets_with_invoice": bool(hc.SendTimesheetsWithInvoice),
                             "use_text_a": bool(hc.UseTextA)}   # chkUseTextA (cmdTimeText refuses when False)

    color_hex = {c.PullDownColorID: c.PullDownColorHex for c in db.execute(select(m.PullDownColor)).scalars()}
    flags = [{"id": f.PullDownStatusFlagID, "flag": f.PullDownStatusFlag, "desc": f.PullDownStatusFlagDesc}
             for f in db.execute(select(m.PullDownStatusFlag)
                                 .order_by(m.PullDownStatusFlag.PullDownStatusFlagSort, m.PullDownStatusFlag.PullDownStatusFlag)).scalars()]

    q = (select(m.Tracking).where(bounds)
         .options(selectinload(m.Tracking.employee), selectinload(m.Tracking.project),
                  selectinload(m.Tracking.customer), selectinload(m.Tracking.payroll_co_on_site)))
    if customer_id:
        q = q.where(m.Tracking.CustomerID == customer_id)
    if project_id:
        q = q.where(m.Tracking.ProjectID == project_id)
    records = list(db.execute(q).scalars())
    # The grid's row order, from FillTrackingEditHolding: ORDER BY tblProject.ProjectSort, tblTrackingEdit.SiteName, Grade,
    # Nz(BillRate,0) DESC, EmFirstName, EmLastName, EmMiddle - the values SAVED ON THE ASSIGNMENT, compared the way Access
    # orders text (access_text_key). Ties keep the append order (SiteName, GradePrefix, BillRate, GradeSuffix, names).
    records.sort(key=lambda t: ((t.project.ProjectSort is not None) if t.project else False,
                                (t.project.ProjectSort or 0) if t.project else 0,
                                access_text_key(_snap_job(t)), access_text_key(t.Grade),
                                -float(t.BillRate or 0),
                                *(access_text_key(_snap_names(t)[i]) for i in (0, 2, 1)),   # first, LAST, middle
                                access_text_key(t.GradePrefix), float(t.BillRate or 0), access_text_key(t.GradeSuffix), t.TrackingID))
    # the Access "Emp Notes" column: 'Notes' with a per-employee count (tblEmployeeNotes is mirrored)
    emp_ids = {t.EmployeeID for t in records}
    notes_counts: dict[int, int] = {}
    if emp_ids:
        notes_counts = dict(db.execute(select(m.EmployeeNote.EmployeeID, func.count())
                                       .where(m.EmployeeNote.EmployeeID.in_(emp_ids))
                                       .group_by(m.EmployeeNote.EmployeeID)).all())
    s2_names = {r.PullDownS2ID: r.PullDownS2 for r in db.execute(select(m.PullDownS2)).scalars()}
    agency_names = {r.PullDownReferralAgencyID: r.PullDownReferralAgency
                    for r in db.execute(select(m.PullDownReferralAgency)).scalars()}
    # the subform record source's two name expressions (a name of only spaces shows as blank, like the Access cell):
    #   ReferrerEmployee                = [tblEmployee].[EmFirstName] & " " & [tblEmployee].[EmLastName]
    #   AccumulatedReferralEmployeeName = Trim([EmFirstName] & " " & [EmMiddle]) & " " & [EmLastName]
    ref_ids = {x for t in records for x in (t.ReferrerEmployeeID, t.AccumulatedReferralEmployeeID) if x}
    ref_emps = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_(ref_ids))).scalars()} if ref_ids else {}

    def _blank_if_spaces(s: str) -> str | None:
        return s if s.strip() else None

    referrer_names = {i: _blank_if_spaces(f"{e.EmFirstName or ''} {e.EmLastName or ''}") for i, e in ref_emps.items()}
    accumulated_names = {i: _blank_if_spaces(f"{e.EmFirstName or ''} {e.EmMiddle or ''}".strip() + " " + (e.EmLastName or "")) for i, e in ref_emps.items()}
    rows = []
    total_hours = total_payroll = 0.0
    # qryTrackingEditHolding_Calculations adds the stored amounts exactly (Access Sum over Currency / Decimal columns); a Sum over
    # nothing but Null is Null, and the box then stays empty
    inv_vals = [Decimal(str(t.InvoiceAmount)) for t in records if t.InvoiceAmount is not None]
    prof_vals = [Decimal(str(t.WccTrackingProfit)) for t in records if t.WccTrackingProfit is not None]
    sum_invoice = sum(inv_vals, Decimal(0)) if inv_vals else None
    sum_profit = sum(prof_vals, Decimal(0)) if prof_vals else None
    for t in records:
        e, p = t.employee, t.project
        total_hours += float(t.TotalHours or 0)
        total_payroll += float(t.EmGrossPayroll or 0)
        # every remaining grid column, keyed by its Access column name (the page maps them 1:1)
        extra = {
            "JobApplicationStatusDesc": t.JobApplicationStatusDesc, "OSHA10StatusDesc": t.OSHA10StatusDesc,
            "HealthInsuranceDesc": t.HealthInsuranceDesc, "WCCDesc": t.WCCDesc, "ExpenseType": t.ExpenseType,
            "GradeChange": t.GradeChange, "Semus": t.Semus, "TimeTextSummary": t.TimeTextSummary,
            "TimeTextUserDate": t.TimeTextUserDate,
            "TextVerified": t.TextVerified, "SmartPhone": t.SmartPhone,
            "TrackMargin": t.TrackMargin, "TrackMarginCostPerHr": t.TrackMarginCostPerHr,
            "WccCode": t.WccCode, "WccTracking": t.WccTracking,
            "CoExpHealthInsPerHr": t.CoExpHealthInsPerHr, "CoExpTravelPerHr": t.CoExpTravelPerHr,
            "CoExpVacationPerHr": t.CoExpVacationPerHr, "CoExpHolidaysPerHr": t.CoExpHolidaysPerHr,
            "CoExpSchoolingPerHr": t.CoExpSchoolingPerHr, "CoExpToolsPerHr": t.CoExpToolsPerHr,
            "CoExpParkingPerHr": t.CoExpParkingPerHr, "CoExpSpare1PerHr": t.CoExpSpare1PerHr,
            "CoExpSpare2PerHr": t.CoExpSpare2PerHr, "SickTime": t.SickTime,
            "AccumulatedReferral": t.AccumulatedReferral, "AccumulatedReferralStartDate": t.AccumulatedReferralStartDate,
            "AccumulatedReferralEmployeeName": accumulated_names.get(t.AccumulatedReferralEmployeeID),
            "AgencyReferralRatePerHr": t.AgencyReferralRatePerHr, "EmployeeReferralRatePerHr": t.EmployeeReferralRatePerHr,
            "ReferrerEmployee": referrer_names.get(t.ReferrerEmployeeID), "PullDownReferralAgency": agency_names.get(t.ReferralAgencyID),
            "CostPerHrWithOhWccCode": t.CostPerHrWithOhWccCode, "CostPerHrWithOhWccTracking": t.CostPerHrWithOhWccTracking,
            "TotalPayrollWccCode": t.TotalPayrollWccCode, "TotalPayrollWccTracking": t.TotalPayrollWccTracking,
            "TotalBenPerHr": t.TotalBenPerHr, "TotalBenAndReferralPerHr": t.TotalBenAndReferralPerHr,
            "TotalBenCostsPerWeek": t.TotalBenCostsPerWeek, "TotalReferralAndBenCostPerWeek": t.TotalReferralAndBenCostPerWeek,
            "TotalReferralCostPaidToAgent": t.TotalReferralCostPaidToAgent,
            "WccCodeProfit": t.WccCodeProfit, "WccTrackingProfit": t.WccTrackingProfit,
            # round 72: the five remaining money columns of the Access datasheet (stored on the assignment; withheld like the
            # others unless SHARED_FINANCIALS is on)
            "OTPayRate": t.OTPayRate, "EmGrossPayroll": t.EmGrossPayroll, "WccCode_WccTracking": t.WccCode_WccTracking,
            "CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax": t.CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax,
            "EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax": t.EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax,
            "S2NotesHistory": "History",   # FillTrackingEditHolding writes S2NotesHistory='History' on every row
            "S2ID": s2_names.get(t.S2ID), "S2IDUserName": t.S2IDUserName, "S2IDTimestamp": t.S2IDTimestamp,
            "VerifySentUserName": t.VerifySentUserName, "VerifySentTimestamp": t.VerifySentTimestamp,
            "AutoTextUserName1": t.AutoTextUserName1, "AutoTextTimestamp1": t.AutoTextTimestamp1,
            "AutoTextUserName2": t.AutoTextUserName2, "AutoTextTimestamp2": t.AutoTextTimestamp2,
            "PayrollChangeColor": t.PayrollChangeColor, "HLinkTimesheet": t.HLinkTimesheet,
            "HLinkTimesheetColor": t.HLinkTimesheetColor, "HLinkTimesheetCV": t.HLinkTimesheetCV,
            "HLinkTimesheetColorCV": t.HLinkTimesheetColorCV, "RegularHours": t.RegularHours,
            "OvertimeHours": t.OvertimeHours, "Placeholder": True if t.Placeholder else None,
            "S2IDNum": t.S2ID,
            # round 67: the remaining columns of the Access datasheet (hidden in the office views, shown when a user unhides them)
            "Grade": t.Grade, "ProjectID": t.ProjectID, "EmployeeNotesCount": notes_counts.get(t.EmployeeID, 0),
            "PayrollCoOnSiteColorID": t.PayrollCoOnSiteColorID,
            # the subform record source's "Y" markers: IIf([X]=True,"Y",Null)
            "FaceMeetingText": "Y" if t.FaceMeeting else None, "PayrollInfoSentText": "Y" if t.PayrollInfoSent else None,
            "OCIPJobText": "Y" if t.OCIPJob else None, "RateJobText": "Y" if t.RateJob else None,
            "ShiftDifferentialText": "Y" if t.ShiftDifferential else None,
        }
        first, middle, last = _snap_names(t)
        rows.append({
            "extra": {k: v for k, v in extra.items() if v is not None},
            "tracking_id": t.TrackingID, "version": audit.row_version(t),
            "customer_id": t.CustomerID, "project_id": t.ProjectID, "employee_id": t.EmployeeID,
            "payroll_initials": _snap_initials(t),
            "row_color": color_hex.get(t.PayrollCoOnSiteColorID),
            # the values saved on the assignment (tblTracking), like Access (city and cell: approved in round 72)
            "job": _snap_job(t),
            "first": first, "middle": middle, "last": last, "city": t.EmCity, "cell": t.EmMobilePhone,
            "wcc_state": _snap_state(t), "wcc": t.WCC, "grade": t.Grade,
            "sent_email": bool(t.DirectionsSentEmail), "sent_text": bool(t.DirectionsSentText),
            "dir_verified": bool(t.DirVerified), "margin": t.CalcProfitMargin,
            "day_flags": {"sat": t.SatStatusFlagID, "sun": t.SunStatusFlagID, "mon": t.MonStatusFlagID,
                          "tue": t.TueStatusFlagID, "wed": t.WedStatusFlagID, "thu": t.ThuStatusFlagID,
                          "fri": t.FriStatusFlagID},
            "notes_count": notes_counts.get(t.EmployeeID, 0),
            "hours": {"sat": t.SatHours, "sun": t.SunHours, "mon": t.MonHours, "tue": t.TueHours,
                      "wed": t.WedHours, "thu": t.ThuHours, "fri": t.FriHours},
            # Null stays Null (Access shows a blank cell; the Refresh queries can leave rates Null)
            "pay_rate": None if t.PayRate is None else float(t.PayRate),
            "bill_rate": None if t.BillRate is None else float(t.BillRate),
            "bill_rate_ot": None if t.BillRateOT is None else float(t.BillRateOT),
            "total_hours": None if t.TotalHours is None else float(t.TotalHours),   # an empty Total Hours stays blank, as in Access
            "invoice_amount": None if t.InvoiceAmount is None else float(t.InvoiceAmount),   # round 72: an empty Invoice Amount stays blank, as in Access
            "assignment_user": t.AssignmentUserName, "assignment_ts": t.AssignmentTimestamp,
            "hours_note": t.HoursNote,
        })
    # the side panels, exactly as their Access record sources define them
    margin_history, bill_rates, cust_week = [], [], None
    if customer_id:
        # qryTracking_Margin: per week of this customer, Total = Sum(InvoiceAmount),
        # Margin = RoundToLarger(Sum(WccTrackingProfit)/Sum(InvoiceAmount), 4)
        for wk, tot, prof in db.execute(
                select(m.Tracking.WeekEndingDate, func.sum(m.Tracking.InvoiceAmount), func.sum(m.Tracking.WccTrackingProfit))
                .where(m.Tracking.CustomerID == customer_id).group_by(m.Tracking.WeekEndingDate)
                .order_by(m.Tracking.WeekEndingDate)).all():
            # Total = Sum(InvoiceAmount) (Null when the week has no amount); Margin = IIf(Sum=0, Null, RoundToLarger(profit/total, 4))
            margin = None
            if tot is not None and prof is not None and Decimal(str(tot)) != 0:
                margin = _round_larger(Decimal(str(prof)) / Decimal(str(tot)), 4)
            margin_history.append({"week_ending": wk, "total": None if tot is None else float(tot), "margin": margin})
        bill_rates = [{"grade": b.BillRateGrade, "rate": float(b.BillRate) if b.BillRate is not None else None,
                       "note": b.BillRateNote, "user": b.BillRateUserName, "timestamp": b.BillRateTimestamp}
                      # frmTrackingEditBillRates: SELECT tblCustomerBillRates.* WHERE BillRateActive = True ORDER BY BillRateSort
                      # (rows with the same Sort keep the table's key order, as the Access query returns them)
                      for b in db.execute(select(m.CustomerBillRate).where(m.CustomerBillRate.CustomerID == customer_id,
                                                                           m.CustomerBillRate.BillRateActive.is_(True))
                                          .order_by(m.CustomerBillRate.BillRateSort, m.CustomerBillRate.CustomerBillRateID)).scalars()]
        aw, ay = access_week_year(d)
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == customer_id, m.CustomerWeek.AssignWeek == aw,
                                                     m.CustomerWeek.AssignYear == ay)).scalars().first()
        if cw is not None:
            cust_week = {"cust_color_flag": cw.CustColorFlag, "all_hours_in": bool(cw.AllHoursIn),
                         "invoice_num": cw.InvoiceNum, "invoice_sent": bool(cw.InvoiceSent),
                         "invoice_note": cw.InvoiceNote, "schedule_sent": cw.ScheduleSentTimestamp,
                         "ready_to_invoice": bool(cw.ReadyToInvoice),
                         "ready_user": cw.ReadyToInvoiceUserName, "ready_ts": cw.ReadyToInvoiceTimestamp,
                         "sent_user": cw.InvoiceSentUserName, "sent_ts": cw.InvoiceSentTimestamp}
    time_texts = [{"id": x.PullDownTimeTextID, "display": x.PullDownTimeTextDisplay, "sort": x.PullDownTimeTextSort}
                  for x in db.execute(select(m.PullDownTimeText).order_by(m.PullDownTimeText.PullDownTimeTextSort)).scalars()]
    latest = db.execute(select(func.max(m.CustomerWeek.WeekEndingDate))).scalar()   # cmdRefresh: the latest tracking week
    contract_problems = _contract_problems(db, d)
    # SeeCustomer of the chosen customer (Column(7)); a customer that is not in the list gives Null -> editable, as in Access
    see_customer = next((c["see_customer"] for c in customers if c["CustomerID"] == customer_id), None) if customer_id else None
    return {"week_ending": d, "locked": week_locked(d), "customers": customers, "assigned_customers": assigned, "time_texts": time_texts,
            "health_ins_alarm": health_ins_alarm(db),
            "see_customer": see_customer, "customer_refusal": refusal,
            "contract_problems": contract_problems,
            "latest_week_ending": latest.date().isoformat() if isinstance(latest, datetime) else (latest.isoformat() if latest else None),
            "projects": projects, "customer_info": customer_info, "status_flags": flags,
            "payroll_cos": payroll_cos, "jobapp_problem_employee_ids": problem_emp_ids,
            "rows": rows, "margin_history": margin_history, "bill_rates": bill_rates, "customer_week": cust_week,
            # qryTrackingEditHolding_Calculations: TIA, the WCC tracking profit, CPM = profit / TIA
            #   CompanyProfitMargin = IIf(Sum([InvoiceAmount])=0, Null, Sum([WccTrackingProfit])/Sum([InvoiceAmount]))
            #   (a Null sum makes the division Null: the box stays empty)
            "totals": {"total_hours": round(total_hours, 2),
                       "total_invoice": None if sum_invoice is None else float(sum_invoice),
                       "total_payroll": round(total_payroll, 2),
                       "total_wcc_tracking_profit": None if sum_profit is None else float(sum_profit),
                       "cpm": None if (sum_invoice is None or sum_profit is None or sum_invoice == 0) else float(sum_profit / sum_invoice)}}




# ---------------------------------------------------------------------------
# Copy Forward (Access: cmdCopyForward -> frmCopyTrackingForward ->
# qryTracking_Append_CopyTrackingForward + qryEmployee_UpdateEmployeeStatus_CopyTrackingForward,
# extracted from the original). Copies the week\'s assignments into the next week:
#   - skips rows whose Friday flag is 5 (red) or 8 (ended)  [Nz(FriStatusFlagID,0) Not In (5,8)]
#   - skips customers whose CustStatusID = 2 (InActive) - Access lists them and asks "Continue?"
#   - carries the assignment fields (rates, benefits, descs, grades, S2, Semus, ...) but NOT the
#     day hours, day flags, hours note, or the Verify/AutoText stamps - a fresh week
#   - employees with an "ended" (flag 8) day in the source week get the Access status 16
# The office tblCustomerWeeks/tblProjectWeeks and employee Max* bookkeeping are office-side tables
# outside the approved mirror; the website\'s week store stands in for them.
_CF_SKIP_COLUMNS = {
    "TrackingID", "WeekEndingDate", "AssignWeek", "AssignYear",
    "SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours",
    "TotalHours", "RegularHours", "OvertimeHours", "InvoiceAmount", "EmGrossPayroll",
    "SatStatusFlagID", "SunStatusFlagID", "MonStatusFlagID", "TueStatusFlagID",
    "WedStatusFlagID", "ThuStatusFlagID", "FriStatusFlagID",
    "HoursNote", "VerifySentUserName", "VerifySentTimestamp",
    "AutoTextUserName1", "AutoTextTimestamp1", "AutoTextUserName2", "AutoTextTimestamp2",
    "TimeTextSummary", "TimeTextUserDate",
}

_DAY_FLAG_COLS = ("SatStatusFlagID", "SunStatusFlagID", "MonStatusFlagID", "TueStatusFlagID",
                  "WedStatusFlagID", "ThuStatusFlagID", "FriStatusFlagID")


def _access_flag_ids(db: Session) -> tuple[int, int]:
    """The Access day-flag ids: 5 = red / not working, 8 = assignment ended. The production mirror
    carries the office ids, so 5/8 are exact there; the demo's own small flag list stands in by
    position (first = red, last = ended) - the same resolution the End Assignment flow uses."""
    ids = [f.PullDownStatusFlagID for f in db.execute(
        select(m.PullDownStatusFlag).order_by(m.PullDownStatusFlag.PullDownStatusFlagSort)).scalars()]
    red = 5 if 5 in ids else (ids[0] if ids else 5)
    ended = 8 if 8 in ids else (ids[-1] if ids else 8)
    return red, ended


def _copy_forward_candidates(db: Session, we):
    """The source-week rows the Access append copies, plus the InActive-customer warning list."""
    red_id, end_id = _access_flag_ids(db)
    rows = db.execute(
        select(m.Tracking).where(m.Tracking.WeekEndingDate == we)
        .options(selectinload(m.Tracking.customer), selectinload(m.Tracking.employee))
    ).scalars().all()
    eligible, inactive_names = [], set()
    for t in rows:
        inactive = t.customer is not None and (t.customer.CustStatusID or 0) == 2
        fri = t.FriStatusFlagID or 0
        if inactive:
            if fri not in (red_id, end_id):
                inactive_names.add(t.customer.CustBusName)   # the Access warning list
            continue
        if fri in (red_id, end_id):
            continue
        eligible.append(t)
    return rows, eligible, sorted(inactive_names)


@router.get("/copy-forward/preview")
def copy_forward_preview(week: date | None = Query(None), db: Session = Depends(get_db),
                         _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """What the Copy Forward dialog shows before the copy: From/To weeks, how many assignments
    qualify, the InActive customers whose assignments will NOT copy (the Access prompt), and how
    many already exist in the target week (those are skipped, never duplicated)."""
    we = week_ending(week or date.today())
    to_we = week_ending(we + timedelta(days=7))
    rows, eligible, inactive = _copy_forward_candidates(db, we)
    existing = {(r[0], r[1]) for r in db.execute(
        select(m.Tracking.EmployeeID, m.Tracking.ProjectID).where(m.Tracking.WeekEndingDate == to_we))}
    already = sum(1 for t in eligible if (t.EmployeeID, t.ProjectID) in existing)
    _, end_id = _access_flag_ids(db)
    ended = len({t.EmployeeID for t in rows
                 if not x_placeholder(t)
                 and (t.customer is None or (t.customer.CustStatusID or 0) != 2)
                 and any((getattr(t, c) or 0) == end_id for c in _DAY_FLAG_COLS)})
    aw, ay = access_week_year(we)
    taw, tay = access_week_year(to_we)
    return {"from_week": we, "from_assign_week": aw, "from_assign_year": ay,
            "to_week": to_we, "to_assign_week": taw, "to_assign_year": tay,
            "will_copy": len(eligible) - already, "already_in_target": already,
            "inactive_customers": inactive, "ended_employees_to_free": ended,
            "target_locked": webstore.week_is_locked(to_we)}


def x_placeholder(t) -> bool:
    return bool(getattr(t, "Placeholder", False))


class CopyForwardBody(BaseModel):
    week: date | None = None          # the From week (any date in it); To = +1 week, like Access
    confirm_inactive: bool = False    # the Access "Continue?" answer when InActive customers exist


@router.post("/copy-forward")
def copy_forward(body: CopyForwardBody, db: Session = Depends(get_db),
                 user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    we = week_ending(body.week or date.today())
    to_we = week_ending(we + timedelta(days=7))
    _refuse_locked(to_we)
    rows, eligible, inactive = _copy_forward_candidates(db, we)
    if not eligible:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "There are no assignments to copy forward for this week.")
    if inactive and not body.confirm_inactive:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "These customers are set to 'InActive'.  Their assignments will not copy forward: "
                            + ", ".join(inactive) + "  Continue?")
    existing = {(r[0], r[1]) for r in db.execute(
        select(m.Tracking.EmployeeID, m.Tracking.ProjectID).where(m.Tracking.WeekEndingDate == to_we))}
    aw, ay = access_week_year(to_we)
    cols = [c.key for c in m.Tracking.__mapper__.column_attrs if c.key not in _CF_SKIP_COLUMNS]
    copied, skipped_existing = [], 0
    for t in eligible:
        if (t.EmployeeID, t.ProjectID) in existing:
            skipped_existing += 1
            continue
        new = m.Tracking(**{k: getattr(t, k) for k in cols})
        new.WeekEndingDate, new.AssignWeek, new.AssignYear = to_we, aw, ay
        recalc(db, new)
        db.add(new)
        db.flush()
        copied.append(new.TrackingID)
    # qryEmployee_UpdateEmployeeStatus_CopyTrackingForward: any source-week day flag 8 (ended,
    # non-placeholder, active customer) -> the Access employee status 16; the demo pull-down list
    # has no id 16, so the "Available" status stands in for it there.
    status_id = 16
    if db.get(m.PullDownEmployeeStatus, 16) is None:
        avail = db.execute(select(m.PullDownEmployeeStatus).where(
            m.PullDownEmployeeStatus.PullDownEmployeeStatus == "Available")).scalars().first()
        status_id = avail.PullDownEmployeeStatusID if avail else None
    freed = 0
    if status_id is not None:
        _, end_id = _access_flag_ids(db)
        ended_ids = {t.EmployeeID for t in rows
                     if not x_placeholder(t)
                     and (t.customer is None or (t.customer.CustStatusID or 0) != 2)
                     and any((getattr(t, c) or 0) == end_id for c in _DAY_FLAG_COLS)}
        for eid in ended_ids:
            e = db.get(m.Employee, eid)
            if e is not None and e.EmEmployeeStatusID != status_id:
                e.EmEmployeeStatusID = status_id
                freed += 1
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID,
                                 OfficeStaffActivityObjectName="tracking.copy_forward",
                                 OfficeStaffActivityObjectID=len(copied)))
    # frmCopyTrackingForward: every to-week row whose customer is not inactive (Nz(CustStatusID,0)<>2)
    db.flush()
    set_employee_max_fields(db, {(e, p) for e, p in db.execute(
        select(m.Tracking.EmployeeID, m.Tracking.PayrollCoOnSiteID).join(m.Customer, m.Customer.CustomerID == m.Tracking.CustomerID)
        .where(m.Tracking.WeekEndingDate == to_we,
               func.coalesce(m.Customer.CustStatusID, 0) != 2)).all()})
    db.commit()
    audit.record(user, "tracking.copy_forward", "tblTracking", None, None,
                 {"from_week": str(we), "to_week": str(to_we), "copied": len(copied),
                  "skipped_existing": skipped_existing, "inactive_customers": inactive, "freed": freed},
                 summary=f"Copy Forward: {len(copied)} assignment(s) {we} -> {to_we}")
    return {"from_week": we, "to_week": to_we, "copied": len(copied),
            "skipped_existing": skipped_existing, "inactive_customers": inactive,
            "employees_freed": freed}



_DAYNUM = {"Sun": 1, "Mon": 2, "Tue": 3, "Wed": 4, "Thu": 5, "Fri": 6, "Sat": 7}


def _day_date(we, day: str):
    """DateFromDayOfWeek: the date of a Sat..Fri column in the week ending `we` (Saturday = we - 6)."""
    d = we.date() if isinstance(we, datetime) else we
    offset = {"Sat": -6, "Sun": -5, "Mon": -4, "Tue": -3, "Wed": -2, "Thu": -1, "Fri": 0}[day]
    return d + timedelta(days=offset)


def _flag_side_effects(db: Session, t, changed: dict, user) -> list[str]:
    """The Access StatusFlag_AfterUpdate + StatusFlagNotification:
       flag 1 -> Alerts_Add(type 1); flag 8 (LD) -> Alerts_Add(type 2);
       flag 2 / 9 -> EmployeeNotes_Add(flag description, note type 4 / 3, customer, week, day);
       a flag set on TODAY's column whose PullDownStatusFlagNotifyText is on -> text the salesman."""
    notices = []
    emp = db.get(m.Employee, t.EmployeeID) if t.EmployeeID else None
    who = f"{(emp.EmFirstName if emp else '') or ''} {((emp.EmMiddle or '') + ' ' + (emp.EmLastName or '')).strip() if emp else ''}".strip()
    site = t.project.SiteName if getattr(t, "project", None) else (t.SiteName or "")
    cust = t.customer.CustBusName if getattr(t, "customer", None) else (t.CustomerBusName or "")
    _, ld_id = _access_flag_ids(db)
    for key, val in changed.items():
        if val is None:
            continue
        day = key[:3]
        when = _day_date(t.WeekEndingDate, day)
        alert_text = f"{day} {when:%m/%d/%Y} {who} at {site} for {cust}"
        flag = db.get(m.PullDownStatusFlag, val)
        if val == 1 or val == ld_id:
            db.add(m.Alert(Alert=alert_text, AlertTypeID=1 if val == 1 else 2,
                           AlertUserName=user.Initials, AlertTimestamp=datetime.now()))
            notices.append(f"Alert added: {alert_text}")
        elif val in (2, 9):
            db.add(m.EmployeeNote(EmployeeID=t.EmployeeID, EmployeeNote=(flag.PullDownStatusFlagDesc if flag else None) or "",
                                  EmployeeNoteTypeID=4 if val == 2 else 3, EmployeeNoteCustomerID=t.CustomerID,
                                  EmployeeNoteUserName=user.Initials, EmployeeNoteTimestamp=datetime.now(),
                                  EmployeeNoteWeekEndingDate=datetime.combine(
                                      t.WeekEndingDate.date() if isinstance(t.WeekEndingDate, datetime) else t.WeekEndingDate,
                                      datetime.min.time()),
                                  EmployeeNoteAssignmentDate=datetime.combine(when, datetime.min.time())))
            notices.append("Employee note added: " + ((flag.PullDownStatusFlagDesc if flag else "") or ""))
        # StatusFlagNotification: only for today's column and a 'notify' flag
        if day == date.today().strftime("%a") and flag is not None and flag.PullDownStatusFlagNotifyText:
            notices.append(_notify_salesman(db, t, flag, emp))
    return notices


def _notify_salesman(db: Session, t, flag, emp) -> str:
    from .. import mailer

    cust = db.get(m.Customer, t.CustomerID) if t.CustomerID else None
    sm = db.get(m.PullDownSalesman, cust.SalesmanID) if cust and cust.SalesmanID else None
    if sm is None or not (sm.PullDownSalesmanTextMsgAddress or "").strip():
        return "The salesman for this job does not have a text message address or some job information is missing."
    if not mailer.configured():
        return "Salesman text NOT sent: " + mailer.MISSING
    subject = f"{(sm.PullDownSalesmanFName or ' ')[:1]} {sm.PullDownSalesmanLName or ''}: {(cust.CustBusName or '')[:7]}"
    p = db.get(m.Project, t.ProjectID) if t.ProjectID else None
    body = (f"{flag.PullDownStatusFlagDesc or ''}\n{emp.EmFirstName if emp else ''} {emp.EmLastName if emp else ''}\n"
            f"{emp.EmMobilePhone if emp else ''}\nCo Name: {cust.CustBusName}. Job Info: {p.SiteName if p else ''}, "
            f"{(p.SiteStreet or '') if p else ''}.")
    try:
        mailer.send([sm.PullDownSalesmanTextMsgAddress.strip()], subject, body)
        return "Text was sent."
    except Exception as exc:  # noqa: BLE001
        return f"Salesman text failed: {exc}"


class EndBody(BaseModel):
    last_day: str = Field(..., pattern="^(Sat|Sun|Mon|Tue|Wed|Thu|Fri)$")


@router.post("/{tracking_id}/end")
def end_assignment(tracking_id: int, body: EndBody, db: Session = Depends(get_db),
                   user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmEndAssignment.EndJobAssignment: the last worked day gets LD (8), every later day 5 (red),
    then qryEmployee_UpdateEmployeeStatus_EndAssignment sets the employee to status 16 when the
    assignment's yyyyww >= today's yyyymm (the Access comparison, kept as written) and it is not a
    placeholder."""
    t = _load(db, tracking_id, for_update=True)
    _refuse_locked(t.WeekEndingDate)
    red_id, ld_id = _access_flag_ids(db)
    before = audit.snapshot(t)
    days = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]
    i = days.index(body.last_day)
    setattr(t, f"{days[i]}StatusFlagID", ld_id)
    for d in days[i + 1:]:
        setattr(t, f"{d}StatusFlagID", red_id)
    freed = False
    if not t.Placeholder and int(f"{t.AssignYear}{int(t.AssignWeek):02d}") >= int(date.today().strftime("%Y%m")):
        emp = db.get(m.Employee, t.EmployeeID)
        sid = _available_status_id(db)
        if emp is not None and sid is not None:
            emp.EmEmployeeStatusID = sid
            freed = True
    notices = _flag_side_effects(db, t, {f"{days[i]}StatusFlagID": ld_id}, user)
    recalc(db, t)
    db.commit()
    audit.record(user, "tracking.end", "tblTracking", tracking_id, before, audit.snapshot(t),
                 summary=f"Assignment ended on {body.last_day}")
    return {"tracking_id": tracking_id, "last_day": body.last_day, "employee_freed": freed, "notices": notices}


def _available_status_id(db: Session):
    """The office's employee status 16 (Available); the demo list stands in with its 'Available'."""
    if db.get(m.PullDownEmployeeStatus, 16) is not None:
        return 16
    row = db.execute(select(m.PullDownEmployeeStatus).where(
        m.PullDownEmployeeStatus.PullDownEmployeeStatus == "Available")).scalars().first()
    return row.PullDownEmployeeStatusID if row else None


class DeleteSelectedBody(BaseModel):
    ids: list[int] = Field(..., min_length=1, max_length=500)
    week: date


@router.post("/delete-selected")
def delete_selected(body: DeleteSelectedBody, db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingEdit.SaveData with Selected rows - the Access Delete, rule for rule:
      1. list the selected employees' FUTURE assignments (after this week) for the dialog
      2. qryTrackingEditHolding_MakeAvailable -> status 16 when deleting ALL their assignments this
         week and they have NO future assignments (qryEmployee_UpdateEmployeeStatus_DeleteAssignment)
      3. delete the rows (qryTracking_DeleteSelected)
      4. DeleteProjectWeek for each project-week left without assignments
      5. customer has no assignments left this week -> DeleteWeekAndResetInvoiceNum
      6. customer has no customer-weeks at all -> CustStatusID = 9"""
    we = week_ending(body.week)
    _refuse_locked(we)
    rows = db.execute(select(m.Tracking).where(m.Tracking.TrackingID.in_(body.ids))).scalars().all()
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "None of the selected assignments exist")
    for t in rows:
        if t.TotalHours and not user.OfficeStaffCanDelete:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only users with delete rights can remove a week with hours entered")
    emp_ids = {t.EmployeeID for t in rows if t.EmployeeID}
    sel_by_emp = {}
    for t in rows:
        sel_by_emp[t.EmployeeID] = sel_by_emp.get(t.EmployeeID, 0) + 1
    # 1. future assignments of the selected employees
    future = db.execute(select(m.Tracking).where(m.Tracking.EmployeeID.in_(emp_ids), m.Tracking.WeekEndingDate > we)
                        .order_by(m.Tracking.WeekEndingDate)).scalars().all()
    future_out = [{"tracking_id": f.TrackingID, "employee_id": f.EmployeeID,
                   "employee": f"{f.employee.EmFirstName or ''} {((f.employee.EmMiddle or '') + ' ' + (f.employee.EmLastName or '')).strip()}".strip() if f.employee else "",
                   "week_ending": f.WeekEndingDate, "customer": f.customer.CustBusName if f.customer else "",
                   "job": f.project.SiteName if f.project else "", "total_hours": f.TotalHours} for f in future]
    future_emps = {f.EmployeeID for f in future}
    # 2. make available
    freed = []
    sid = _available_status_id(db)
    for eid in emp_ids:
        total_this_week = db.execute(select(func.count()).select_from(m.Tracking).where(
            m.Tracking.EmployeeID == eid, m.Tracking.WeekEndingDate == we)).scalar() or 0
        if total_this_week - sel_by_emp.get(eid, 0) == 0 and eid not in future_emps and sid is not None:
            emp = db.get(m.Employee, eid)
            placeholder = any(t.Placeholder for t in rows if t.EmployeeID == eid)
            if emp is not None and not placeholder:
                emp.EmEmployeeStatusID = sid
                freed.append(eid)
    # 3. delete
    proj_weeks = {(t.ProjectID, t.AssignWeek, t.AssignYear) for t in rows}
    customers = {t.CustomerID for t in rows}
    before = [audit.snapshot(t) for t in rows]
    max_pairs = {(t.EmployeeID, t.PayrollCoOnSiteID) for t in rows if t.EmployeeID is not None}
    for t in rows:
        db.delete(t)
    db.flush()
    set_employee_max_fields(db, max_pairs)   # SaveData: tblTrackingChangesEmployees of the Selected rows
    # 4. project weeks
    pw_removed = 0
    for pid, aw, ay in proj_weeks:
        left = db.execute(select(m.Tracking.TrackingID).where(m.Tracking.ProjectID == pid, m.Tracking.AssignWeek == aw,
                                                             m.Tracking.AssignYear == ay).limit(1)).first()
        if not left:
            for pw in db.execute(select(m.ProjectWeek).where(m.ProjectWeek.ProjectID == pid, m.ProjectWeek.AssignWeek == aw,
                                                            m.ProjectWeek.AssignYear == ay)).scalars():
                db.delete(pw)
                pw_removed += 1
    # 5 + 6. customer weeks / status 9
    aw, ay = access_week_year(we)
    cw_removed, status9 = 0, []
    for cid in customers:
        left = db.execute(select(m.Tracking.TrackingID).where(m.Tracking.CustomerID == cid, m.Tracking.AssignWeek == aw,
                                                             m.Tracking.AssignYear == ay).limit(1)).first()
        if not left:
            cw_removed += _delete_week_and_reset_invoice_num(db, cid, ay, aw)
        if db.execute(select(m.CustomerWeek.CustomerWeekID).where(m.CustomerWeek.CustomerID == cid).limit(1)).first() is None:
            c = db.get(m.Customer, cid)
            if c is not None and db.get(m.PullDownCustStatus, 9) is not None:
                c.CustStatusID = 9
                status9.append(cid)
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="tracking.delete_selected",
                                 OfficeStaffActivityObjectID=len(rows)))
    db.commit()
    for snap in before:
        audit.record(user, "tracking.delete", "tblTracking", snap.get("TrackingID"), snap, None,
                     summary=f"Deleted assignment {snap.get('TrackingID')} (Delete with SaveData rules)")
    return {"deleted": len(rows), "employees_freed": freed, "project_weeks_removed": pw_removed,
            "customer_weeks_removed": cw_removed, "customers_set_status_9": status9, "future": future_out}


def _delete_week_and_reset_invoice_num(db: Session, customer_id: int, assign_year: int, assign_week: int) -> int:
    """basMcLabor.DeleteWeekAndResetInvoiceNum: delete the customer's week; if that customer-year's
    invoice numbers were uniform 01,02,03..., renumber the remaining weeks the same way."""
    weeks = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == customer_id,
                                                    m.CustomerWeek.AssignYear == assign_year)
                       .order_by(m.CustomerWeek.AssignWeek)).scalars().all()
    uniform = all((w.InvoiceNum or "") == f"{i:02d}" for i, w in enumerate(weeks, 1))
    removed = 0
    for w in weeks:
        if w.AssignWeek == assign_week:
            db.delete(w)
            removed += 1
    db.flush()
    if uniform and removed:
        rest = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == customer_id,
                                                       m.CustomerWeek.AssignYear == assign_year)
                          .order_by(m.CustomerWeek.AssignWeek)).scalars().all()
        for i, w in enumerate(rest, 1):
            w.InvoiceYear = w.AssignYear
            w.InvoiceNum = f"{i:02d}"
    return removed


class DeleteFutureBody(BaseModel):
    ids: list[int] = Field(..., min_length=1, max_length=500)


@router.post("/delete-future")
def delete_future(body: DeleteFutureBody, db: Session = Depends(get_db),
                  user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingDeleteFutureAssignments 'Delete Selected Assignments': removes the chosen future
    assignments (locked weeks refused, like every change)."""
    rows = db.execute(select(m.Tracking).where(m.Tracking.TrackingID.in_(body.ids))).scalars().all()
    for t in rows:
        _refuse_locked(t.WeekEndingDate)
    def _order(t):   # qryTrackingDeleteFutureAssignmentsHolding_Append: EmFullName, WeekEndingDate, CustomerBusName, TrackingID, SiteName
        e = db.get(m.Employee, t.EmployeeID) if t.EmployeeID else None
        name = ((e.EmFirstName or "") + " " + f"{e.EmMiddle or ''} {e.EmLastName or ''}".strip()) if e else ""
        return (name.lower(), t.WeekEndingDate or date.min, ((t.customer.CustBusName if t.customer else "") or "").lower(), t.TrackingID,
                ((t.project.SiteName if t.project else "") or "").lower())
    rows = sorted(rows, key=_order)
    snaps = [audit.snapshot(t) for t in rows]
    for t in rows:
        pair = (t.EmployeeID, t.PayrollCoOnSiteID)
        db.delete(t)
        db.flush()
        set_employee_max_fields(db, [pair])   # one pair per row, as cmdDeleteSelectedAssignments_Click
    db.commit()
    for snap in snaps:
        audit.record(user, "tracking.delete", "tblTracking", snap.get("TrackingID"), snap, None,
                     summary=f"Deleted future assignment {snap.get('TrackingID')}")
    return {"deleted": len(rows)}


@router.get("/onsite-per-week")
def onsite_per_week(week: date | None = Query(None), payroll_co_id: int | None = Query(None),
                    db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeesOnSitePerWeekSearch (the OnSite button): the employees on site in a week,
    filtered by payroll company, with THW (total hours worked at that customer to date) and FWA
    (first week assigned there)."""
    we = week_ending(week or date.today())
    q = select(m.Tracking).where(m.Tracking.WeekEndingDate == we)
    if payroll_co_id:
        q = q.where(m.Tracking.PayrollCoOnSiteID == payroll_co_id)
    rows = sorted(db.execute(q).scalars().all(),
                  key=lambda t: ((t.employee.EmLastName or "") if t.employee else "", (t.employee.EmFirstName or "") if t.employee else ""))
    out = []
    for t in rows:
        e, c, p = t.employee, t.customer, t.project
        thw = db.execute(select(func.coalesce(func.sum(m.Tracking.TotalHours), 0)).where(
            m.Tracking.EmployeeID == t.EmployeeID, m.Tracking.CustomerID == t.CustomerID,
            m.Tracking.WeekEndingDate <= we)).scalar() or 0
        fwa = db.execute(select(func.min(m.Tracking.WeekEndingDate)).where(
            m.Tracking.EmployeeID == t.EmployeeID, m.Tracking.CustomerID == t.CustomerID)).scalar()
        sm = db.get(m.PullDownSalesman, c.SalesmanID) if c and c.SalesmanID else None
        out.append({"week_ending": we, "payroll": t.payroll_co_on_site.PullDownPayrollCoOnSiteInitials if t.payroll_co_on_site else None,
                    "first": e.EmFirstName if e else None, "last": e.EmLastName if e else None, "mi": e.EmMiddle if e else None,
                    "customer": c.CustBusName if c else None,
                    "salesman": f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}".strip() if sm else None,
                    "thw": float(thw), "fwa": fwa, "cell": e.EmMobilePhone if e else None, "job": p.SiteName if p else None})
    cos = [{"id": c.PullDownPayrollCoOnSiteID, "initials": c.PullDownPayrollCoOnSiteInitials, "name": c.PullDownPayrollCoOnSiteName}
           for c in db.execute(select(m.PullDownPayrollCoOnSite).order_by(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteSort)).scalars()]
    return {"week_ending": we, "rows": out, "payroll_cos": cos}


@router.get("/onsite-search")
def onsite_search(request: Request, start: date | None = None, end: date | None = None, db: Session = Depends(get_db),
                  user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeesOnSitePerWeekSearch cmdRefresh_Click (ReportDateSE_Valid first): the holding rows and the
    per-week counts (sfrEmployeesOnSitePerWeekSearchCounts) between the Start and End week ending Fridays."""
    from .. import onsite

    scope = payroll_scope(request, db, user)           # first: a session that cannot be tied to a person gets 403 before anything (even a validation message) is computed
    if start is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please enter a value for Start Week Ending Friday.")
    if end is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please enter a value for End Week Ending Friday.")
    if end < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Please enter a value for End Week Ending Friday that is greater than or equal to Start Week Ending Friday.")
    from .. import report_forms as rf

    rows, counts = onsite.rows(db, start, end, scope)
    cos = [{"id": c.PullDownPayrollCoOnSiteID, "initials": c.PullDownPayrollCoOnSiteInitials, "name": c.PullDownPayrollCoOnSiteName,
            "active": "Active" if c.PullDownPayrollCoOnSiteActive else "Inactive", "sort": c.PullDownPayrollCoOnSiteSort or 0}
           for c in db.execute(select(m.PullDownPayrollCoOnSite)).scalars() if c.PullDownPayrollCoOnSiteID in scope]      # the company list is limited too
    cos.sort(key=lambda c: (c["active"], c["sort"], c["initials"] or ""))
    return {"rows": rows, "counts": counts, "years": onsite.years(db), "payroll_cos": cos}


class GradeBody(BaseModel):
    grade: str | None = Field(None, max_length=8)


@router.post("/{tracking_id}/grade-change")
def grade_change(tracking_id: int, body: GradeBody, db: Session = Depends(get_db),
                 user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """txtGradeChange_DblClick: X1/X2/X3 grades multiply the pay rate by the customer-week's
    PayRateToBillRateMultiplierX#; any other grade takes tblCustomerBillRates.BillRate for that
    grade; Bill Rate OT = Bill Rate x CustomerWeekBillRateOTMultiplier; prefix/suffix split; recalc."""
    t = _load(db, tracking_id, for_update=True)
    _refuse_locked(t.WeekEndingDate)
    before = audit.snapshot(t)
    g = (body.grade or "").strip() or None
    notice = None
    if g is None:
        t.GradeChange, t.GradePrefix, t.GradeSuffix = None, None, None
    else:
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == t.CustomerID,
                                                     m.CustomerWeek.AssignWeek == t.AssignWeek,
                                                     m.CustomerWeek.AssignYear == t.AssignYear)).scalars().first()
        if g[0] == "X" and len(g) == 2:
            mult = getattr(cw, f"CustomerWeekPayRateToBillRateMultiplierX{g[1]}", None) if cw else None
            if mult is None:
                notice = f"The Bill Rate cannot be calculated because there is no rate specified for '{g}'."
            else:
                t.BillRate = round(float(mult) * float(t.PayRate or 0), 2)
        else:
            br = db.execute(select(m.CustomerBillRate.BillRate).where(
                m.CustomerBillRate.CustomerID == t.CustomerID, m.CustomerBillRate.BillRateGrade == g)).scalar()
            t.BillRate = br
        ot_mult = cw.CustomerWeekBillRateOTMultiplier if cw else None
        t.BillRateOT = round(float(t.BillRate) * float(ot_mult), 2) if (t.BillRate is not None and ot_mult is not None) else None
        t.GradeChange, t.GradePrefix, t.GradeSuffix = g, g[1:], g[:1]
    recalc(db, t)
    db.commit()
    audit.record(user, "tracking.grade_change", "tblTracking", tracking_id, before, audit.snapshot(t),
                 summary=f"Grade change to {g}")
    return {"tracking_id": tracking_id, "grade": g, "bill_rate": t.BillRate, "bill_rate_ot": t.BillRateOT, "notice": notice}


def _round_larger(v, places: int):
    """basRoundToLarger: Excel-style half-up rounding."""
    from decimal import ROUND_HALF_UP, Decimal

    return float(Decimal(str(v)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


class CustomerWeekBody(BaseModel):
    customer_id: int
    week: date
    cust_color_flag: str | None = Field(None, max_length=20)
    all_hours_in: bool | None = None
    set_color: bool = False   # True: write cust_color_flag (None = Blank)


@router.post("/customer-week")
def set_customer_week(body: CustomerWeekBody, db: Session = Depends(get_db),
                      user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """SetCustColorFlag (the Customer Menu color squares) and the All Hours In check box -
    both an UPDATE of the customer's tblCustomerWeeks row for the week (Access updates only an
    existing row; the website does the same)."""
    we = week_ending(body.week)
    _refuse_locked(we)
    aw, ay = access_week_year(we)
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == body.customer_id, m.CustomerWeek.AssignWeek == aw,
                                                 m.CustomerWeek.AssignYear == ay)).scalars().first()
    if cw is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This customer has no customer-week record for that week.")
    if body.set_color:
        cw.CustColorFlag = body.cust_color_flag if body.cust_color_flag not in (None, "", "Blank") else None
    if body.all_hours_in is not None:
        cw.AllHoursIn = body.all_hours_in
    db.commit()
    audit.record(user, "customer_week.update", "tblCustomerWeeks", cw.CustomerWeekID, None,
                 {"CustColorFlag": cw.CustColorFlag, "AllHoursIn": cw.AllHoursIn}, summary="Customer week flags")
    return {"cust_color_flag": cw.CustColorFlag, "all_hours_in": bool(cw.AllHoursIn)}


@router.get("/{tracking_id}/history-update")
def history_update_data(tracking_id: int, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmHistoryUpdate.GetData: the row's rates, with WccCode / WccTracking shown as percents
    ((value - 1) * 100) and the customer-week OT multiplier and invoicing company."""
    t = _load(db, tracking_id)
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == t.CustomerID, m.CustomerWeek.AssignWeek == t.AssignWeek,
                                                 m.CustomerWeek.AssignYear == t.AssignYear)).scalars().first()
    pct = lambda v: None if v is None else round((float(v) - 1) * 100, 6)  # noqa: E731
    f = lambda v: None if v is None else float(v)  # noqa: E731
    e, p = t.employee, t.project
    wccs = [{"wcc": w.PullDownWCC, "desc": w.PullDownWCCDesc}
            for w in db.execute(select(m.PullDownWCC).order_by(m.PullDownWCC.PullDownWCCSort, m.PullDownWCC.PullDownWCC)).scalars()]
    return {"tracking_id": t.TrackingID, "version": audit.row_version(t),
            "EmFirstName": e.EmFirstName if e else None, "EmMiddle": e.EmMiddle if e else None, "EmLastName": e.EmLastName if e else None,
            "SiteName": p.SiteName if p else None, "SiteState": p.SiteState if p else None, "SiteStateID": t.SiteStateID,
            "CustomerID": t.CustomerID, "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear,
            "WCC": t.WCC, "WCCDesc": t.WCCDesc, "Grade": t.Grade, "GradeChange": t.GradeChange,
            "WccCode": pct(t.WccCode), "WccTracking": pct(t.WccTracking),
            "PayRate": f(t.PayRate), "OTPayRate": f(t.OTPayRate), "BillRate": f(t.BillRate), "BillRateOT": f(t.BillRateOT),
            "CoExpHealthInsPerHr": f(t.CoExpHealthInsPerHr), "CoExpTravelPerHr": f(t.CoExpTravelPerHr),
            "CoExpSchoolingPerHr": f(t.CoExpSchoolingPerHr), "CoExpToolsPerHr": f(t.CoExpToolsPerHr),
            "CoExpSpare1PerHr": f(t.CoExpSpare1PerHr), "CoExpSpare2PerHr": f(t.CoExpSpare2PerHr),
            "CoExpParkingPerHr": f(t.CoExpParkingPerHr), "AgencyReferralRatePerHr": f(t.AgencyReferralRatePerHr),
            "EmployeeReferralRatePerHr": f(t.EmployeeReferralRatePerHr),
            "CustomerWeekBillRateOTMultiplier": f(cw.CustomerWeekBillRateOTMultiplier) if cw else None,
            "CustomerWeekContractWith_PayrollCoID": cw.CustomerWeekContractWith_PayrollCoID if cw else None,
            "multipliers": {f"X{i}": f(getattr(cw, f"CustomerWeekPayRateToBillRateMultiplierX{i}")) if cw else None for i in (1, 2, 3)},
            "bill_rates": {b.BillRateGrade: f(b.BillRate) for b in db.execute(select(m.CustomerBillRate).where(m.CustomerBillRate.CustomerID == t.CustomerID)).scalars()},
            "wccs": wccs}


@router.get("/wcc-rates")
def wcc_rates(wcc: str = Query(..., max_length=20), state_id: int | None = None, payroll_co_id: int | None = None,
              db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmHistoryUpdate.cboWCC_AfterUpdate: WCCDesc, and the Tracking / Code overhead rates from
    qryWccRates_Tracking / qryWccRates_Code for the WCC, site state and invoicing company."""
    w = db.execute(select(m.PullDownWCC).where(m.PullDownWCC.PullDownWCC == wcc)).scalars().first()
    out = {"desc": w.PullDownWCCDesc if w else None, "tracking": None, "code": None}
    if w is None or state_id is None or payroll_co_id is None:
        return out
    for typ in ("Tracking", "Code"):
        r = db.execute(select(m.WccRate.WccRate).where(m.WccRate.WCCID == w.PullDownWCCID, m.WccRate.WccRateType == typ,
                                                       m.WccRate.WccStateID == state_id,
                                                       m.WccRate.WccContractWith_PayrollCoID == payroll_co_id)).scalars().first()
        out[typ.lower()] = None if r is None else float(r)
    return out


@router.get("/job-info/{project_id}", dependencies=[Depends(customer_scope_guard)])
def job_info(project_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """txtSpare20_Click (the Info column): the frmInfo pop-up text, line for line."""
    p = db.get(m.Project, project_id)
    if p is None or not p.SiteState:
        return {"text": ""}
    c = p.customer
    fm = db.get(m.CustomerForeman, p.SiteForemanID) if p.SiteForemanID else None
    gc_name = None
    if p.ProjectGeneralContractorID:
        pgc = db.get(m.ProjectGeneralContractor, p.ProjectGeneralContractorID)
        gc = db.get(m.PullDownGeneralContractor, pgc.GeneralContractorID) if pgc and pgc.GeneralContractorID else None
        gc_name = gc.PullDownGeneralContractorName if gc else None
    method = db.get(m.PullDownGCVerifyMethod, p.GCVerifyMethodID) if p.GCVerifyMethodID else None
    s = lambda v: "" if v is None else str(v)  # noqa: E731  (VBA & treats Null as "")
    job_type = " ".join(x for x in ("OCIP" if p.OCIPJob else "", "Rate" if p.RateJob else "",
                                    "Shift Differential" if p.ShiftDifferential else "")).strip()
    job = f"{s(p.SiteName)} ({s(p.SiteCity)}, {s(p.SiteState)}) {job_type}"
    text = "\r\n".join([s(c.CustBusName if c else None), job, s(p.SiteStreet),
                         f"{s(fm.CustomerForeman if fm else None)}, {s(fm.CustomerForemanPhone if fm else None)}", s(p.ProjStartTime)])
    if gc_name is not None:
        text += "\r\nGC Name:  " + gc_name
    if method is not None:
        gcd = p.GCVerifyTimestamp
        text += "\r\nGC Verify:  " + f"{method.PullDownGCVerifyMethod}, {s(p.GCVerifyUserName)}, " + (f"{gcd.month}/{gcd.day}/{gcd.year}" if gcd else "")
    return {"text": text}


def _assigned_status_id(db: Session):
    """The office 'Assigned' employee status (EmEmployeeStatusID 17 - qryEmployeeID_Assigned); the
    demo pull-down list has no id 17, so its 'On Assignment' status stands in for it there."""
    if db.get(m.PullDownEmployeeStatus, 17) is not None:
        return 17
    row = db.execute(select(m.PullDownEmployeeStatus).where(
        m.PullDownEmployeeStatus.PullDownEmployeeStatus == "On Assignment")).scalars().first()
    return row.PullDownEmployeeStatusID if row else 17


def _unassigned_employee_ids(db: Session) -> list[int]:
    """qryEmployeeID_AssignedButNotInCurrentWeekTracking: status Assigned, with no tblTracking row for
    the CURRENT week (ThisWeekdayDate(Date(), 7) - today's work week, not the screen's date)."""
    aw, ay = access_week_year(week_ending(date.today()))
    in_week = select(m.Tracking.EmployeeID).where(m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay)
    return list(db.execute(select(m.Employee.EmployeeID).where(m.Employee.EmEmployeeStatusID == _assigned_status_id(db),
                                                                m.Employee.EmployeeID.not_in(in_week))).scalars())


@router.get("/unassigned-to-available")
def unassigned_preview(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdUpdateUnassignedToAvailable: the DCount shown in the confirmation prompt."""
    return {"count": len(_unassigned_employee_ids(db))}


@router.post("/unassigned-to-available")
def unassigned_apply(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """qryEmployee_UpdateStatusToAvailable: EmEmployeeStatusID = 16 (Available) for those employees."""
    ids = _unassigned_employee_ids(db)
    avail = _available_status_id(db)
    for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_(ids))).scalars():
        e.EmEmployeeStatusID = avail
    db.commit()
    audit.record(user, "employee.update_unassigned_to_available", "tblEmployee", None, None,
                 {"employee_ids": ids, "status": avail}, summary=f"{len(ids)} employee(s) set Available")
    return {"updated": len(ids), "employee_ids": ids}


_DAT = {"verify": ("Verify Hours Due Date and Time", 8), "invoice": ("Invoice Due Date and Time", 13)}


@router.get("/date-time")
def date_time_defaults(kind: str = Query(..., pattern="^(verify|invoice)$"), week: date = Query(...), db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmDateAndTime.Form_Load: default = the screen date + 4 days and time ID 8 (verify) / 13 (invoice);
    the last values used (SettingsBE.LastVerifyDate/TimeID - kept in the website store) are shown first."""
    import json as _json

    title, default_time = _DAT[kind]
    times = [{"id": t.PullDownTimeID, "time": t.PullDownTime}
             for t in db.execute(select(m.PullDownTime).order_by(m.PullDownTime.PullDownTimeSort)).scalars()]
    last = webstore.get_content(f"settings.last_{kind}_date_time")
    lv = _json.loads(last["value"]) if last else {}
    return {"title": title, "times": times, "default_date": week_ending(week) + timedelta(days=4), "default_time_id": default_time,
            "last_date": lv.get("date"), "last_time_id": lv.get("time_id")}


class DateTimeBody(BaseModel):
    kind: str = Field(..., pattern="^(verify|invoice)$")
    date: date
    time_id: int


@router.post("/date-time")
def date_time_save(body: DateTimeBody, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmDateAndTime.cmdOK: remember the date/time as the last used (UPDATE SettingsBE ...)."""
    import json as _json

    webstore.set_content(f"settings.last_{body.kind}_date_time", _json.dumps({"date": body.date.isoformat(), "time_id": body.time_id}),
                         user.Initials or str(user.OfficeStaffID))
    return {"ok": True}


@router.get("/employees-on-job", dependencies=[Depends(customer_scope_guard)])
def employees_on_job(project_id: int = Query(...), week: date = Query(...), db: Session = Depends(get_db),
                     user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeesOnJob: the screen's rows for the job whose employee status is Assigned (17),
    FullName = Trim(First & " " & Middle) & " " & Last, ordered by first / last / middle."""
    rows = db.execute(select(m.Tracking).where(m.Tracking.ProjectID == project_id, m.Tracking.WeekEndingDate == week_ending(week))).scalars().all()
    assigned = _assigned_status_id(db)
    out = []
    for t in rows:
        e = t.employee
        if e is None or e.EmEmployeeStatusID != assigned:
            continue
        out.append((e.EmFirstName or "", e.EmLastName or "", e.EmMiddle or "",
                    (f"{e.EmFirstName or ''} {e.EmMiddle or ''}".strip() + " " + (e.EmLastName or ""))))
    out.sort(key=lambda x: (x[0].lower(), x[1].lower(), x[2].lower()))
    p = db.get(m.Project, project_id)
    return {"site_name": p.SiteName if p else None, "names": [x[3] for x in out]}


class RefreshBody(BaseModel):
    scope: str = Field(..., pattern="^(all|job|employee)$")
    week: date
    customer_id: int
    project_id: int | None = None
    tracking_id: int | None = None
    pass_code: str | None = None


@router.post("/refresh")
def refresh_tracking(body: RefreshBody, db: Session = Depends(get_db),
                     user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdRefresh / cmdRefreshJob / cmdRefreshEmployee (DoRefresh*, app/refresh.py)."""
    from .. import refresh as rf

    we = week_ending(body.week)
    _refuse_locked(we)
    if body.scope == "all":
        later = db.execute(select(m.CustomerWeek.CustomerWeekID).where(
            m.CustomerWeek.WeekEndingDate > datetime.combine(we, datetime.min.time())).limit(1)).first()
        if later:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"There is already tracking data beyond the week of {we.month}/{we.day}/{we.year}.  "
                                "You may only refresh data in the latest tracking week.")
    if body.scope == "job" and body.project_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a Job or an employee within a job before clicking Refresh.")
    if body.scope == "employee" and body.tracking_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select an Employee assignment before clicking Refresh Employee Assignment.")
    code = settings.refresh_pass_code or ("demo" if settings.is_demo else None)
    if code is None or (body.pass_code or "") != code:   # InputBox 'Enter the pass code:' compared with gstrcPassCode
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The pass code entered was not correct.")
    aw, ay = access_week_year(we)
    n = rf.refresh(db, customer_id=body.customer_id, aw=aw, ay=ay, scope=body.scope, project_id=body.project_id,
                   tracking_id=body.tracking_id, recalc=lambda d, t: recalc(d, t))
    db.commit()
    audit.record(user, f"tracking.refresh_{body.scope}", "tblTracking", None, None,
                 {"customer_id": body.customer_id, "week": str(we), "project_id": body.project_id, "tracking_id": body.tracking_id, "rows": n},
                 summary=f"Refresh ({body.scope}) {n} row(s)")
    return {"refreshed": n}


class TrackingExportBody(BaseModel):
    scope: str = Field(..., pattern="^(all|customer|selected)$")
    week: date
    customer_id: int | None = None
    tracking_ids: list[int] = Field(default_factory=list, max_length=5000)   # the holding rows (customer) / the X marks (selected)


CANNOT_GET_DATA = ("Please select some assignments (that are not Placeholders, Per Diem, Corrections, etc.).  "
                   "Use the Go to Select View button to go the selection screen.")


@router.post("/tracking-export")
def tracking_export(body: TrackingExportBody, db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdExportAllTrackingExport / cmdExportCustomerTrackingExport / cmdExportSelectedTrackingExport ->
    basTrackingExport.TrackingExport(txtAssignDate[, TrackingIDList, Customer]) (app/tracking_export.py)."""
    from urllib.parse import quote

    from fastapi.responses import Response

    from .. import tracking_export as tx

    we = week_ending(body.week)
    ids: list[int] | None = None
    customer = ""
    if body.scope == "customer":
        if body.customer_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select an Assigned Cust value before attempting to Export.")
        c = db.get(m.Customer, body.customer_id)
        customer = (c.CustBusName or "") if c else ""
    if body.scope in ("customer", "selected"):
        # SELECT TrackingID FROM tblTrackingEditHolding WHERE ActionSelect='X' AND EmFirstName Is Not Null
        #   AND ExpenseTypeID Is Null AND PlaceHolder=False
        ok = [t.TrackingID for t in (db.get(m.Tracking, i) for i in body.tracking_ids)
              if t is not None and t.ExpenseTypeID is None and not t.Placeholder]
        if not ok:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, CANNOT_GET_DATA)
        ids = ok
        if body.scope == "selected":
            customer = "Selected"
    data = tx.build(db, we, ids)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no data.")
    name = tx.file_name(we, customer)
    audit.record(user, "tracking.export", "tblTracking", None, None, {"scope": body.scope, "week": str(we), "rows": len(ids or [])},
                 summary=f"Tracking Export ({body.scope}) {name}")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


class PassCodeBody(BaseModel):
    code: str = Field("", max_length=100)


@router.post("/pass-code")
def check_pass_code(body: PassCodeBody, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """basMcLabor.PassCode: InputBox("Enter the pass code:", "Requires Pass Code") compared with gstrcPassCode (the same
    office code the Refresh buttons use - REFRESH_PASS_CODE; the demo uses 'demo'). Wrong: "The pass code entered was not correct."."""
    code = settings.refresh_pass_code or ("demo" if settings.is_demo else None)
    if code is None or body.code != code:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The pass code entered was not correct.")
    return {"ok": True}


def _placeholder_text(pairs: list[tuple]) -> str | None:
    """basCustomerMenu.CustomerPlaceholders: CountOfGrade & Grade & "-" per grade (ORDER BY Grade), the last "-" removed."""
    if not pairs:
        return None
    pairs = sorted(pairs, key=lambda p: (p[1] is not None, p[1] or ""))
    return "-".join(f"{n}{g or ''}" for n, g in pairs)


# cboSearch's design RowSource leaves these out unless the office staff member has the "Tracking <Search>" feature for the
# item (the UNION over tblFeature / tblOfficeStaffPermission, GetOfficeStaffID). Round 71: the UNION is applied for the
# signed-in office staff record (for the shared password, the SITE_DEFAULT_USER record), as Access does.
SEARCH_RESTRICTED = ("PPP Loans", "D&B", "Hold", "Research", "Deleted", "Health Care Employees", "[Sub Div 1] Recruit Employee Search",
                     "[Sub Div 3] Hold Employee Search", "[Sub Div 2] Research Employee Search", "Spare 1", "Spare 2", "Spare 3",
                     "Health Care Customers", "Permits Search")
MENU_IDS = {"cboAdmin": 2, "cboJobApplication": 3, "cboReports": 5, "cboSearch": 6, "cboReports2": 8}


def feature_permission(db: Session, user, object_name: str, control_name: str | None = None) -> bool:
    """basOfficeStaff.FeaturePermission: a tblOfficeStaffPermission row for an active tblFeature of the object (and the
    control, when one is given)."""
    q = (select(m.Feature.FeatureID).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID)
         .where(m.OfficeStaffPermission.OfficeStaffID == user.OfficeStaffID, m.Feature.ObjectName == object_name, m.Feature.FeatureActive.is_(True)))
    if control_name:
        q = q.where(m.Feature.ControlName == control_name)
    return db.execute(q.limit(1)).first() is not None


@router.get("/feature-permission")
def feature_permission_check(request: Request, object_name: str = Query(..., max_length=255), control_name: str | None = Query(None, max_length=255),
                             db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """FeaturePermission(GetOfficeStaffID(), object, control) for the page (its message is shown by the caller)."""
    require_individual_if_configured(request, user)
    return {"ok": feature_permission(db, user, object_name, control_name)}


@router.get("/show-controls")
def show_controls(request: Request, form: str = Query(..., max_length=255), db: Session = Depends(get_db),
                  user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    require_individual_if_configured(request, user)
    """basOfficeStaff.ShowControls: for every active tblFeature row of the form with a ControlName, the control is Visible only
    when this office staff member has that feature (tblOfficeStaffPermission)."""
    rows = db.execute(select(m.Feature).where(m.Feature.ObjectName == form, m.Feature.ControlName.is_not(None),
                                              m.Feature.FeatureActive.is_(True))).scalars().all()
    mine = {f for (f,) in db.execute(select(m.OfficeStaffPermission.FeatureID).where(m.OfficeStaffPermission.OfficeStaffID == user.OfficeStaffID))}
    return {f.ControlName: f.FeatureID in mine for f in rows}


def _help_out(t) -> dict:
    return {"HelpTopicID": t.HelpTopicID, "HelpTopicObjectName": t.HelpTopicObjectName, "HelpTopicTitle": t.HelpTopicTitle,
            "HelpTopicText": t.HelpTopicText, "HelpTopicSort": t.HelpTopicSort, "HelpTopicStepByStepPath": t.HelpTopicStepByStepPath,
            "HelpTopicAdmin": bool(t.HelpTopicAdmin)}


@router.get("/help-topics")
def help_topics(request: Request, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    require_individual_if_configured(request, user)
    """frmHelpTopicTitlesHolding RecordSource: tblHelpTopics WHERE HelpTopicAdmin Like IIf(FeaturePermission(me,
    "frmHelpTopics","")=True,"*",False) ORDER BY HelpTopicSort - admin topics only for staff with a frmHelpTopics feature.
    The screen filter ((HelpTopicObjectName='Tracking') OR HelpTopicID In (8,17)) and SEARCH are the form's Filter."""
    H = m.HelpTopic
    q = select(H).order_by(H.HelpTopicSort)
    if not feature_permission(db, user, "frmHelpTopics"):
        q = q.where((H.HelpTopicAdmin.is_(False)) | (H.HelpTopicAdmin.is_(None)))
    return [_help_out(t) for t in db.execute(q).scalars()]


class HelpTopicBody(BaseModel):
    HelpTopicObjectName: str | None = Field(None, max_length=255)
    HelpTopicTitle: str | None = Field(None, max_length=255)
    HelpTopicText: str | None = Field(None, max_length=200_000)
    HelpTopicStepByStepPath: str | None = Field(None, max_length=2000)
    HelpTopicAdmin: bool = False


def _help_valid(db: Session, body: HelpTopicBody, topic_id: int | None) -> dict | None:
    """frmHelpTopics.Valid (its exact messages and titles)."""
    H = m.HelpTopic
    if not body.HelpTopicObjectName:
        return {"ok": False, "title": "Missing Information", "message": "Please enter a value for Screen.", "focus": "txtHelpTopicObjectName"}
    if not body.HelpTopicTitle:
        return {"ok": False, "title": "Missing Information", "message": "Please enter a value for Topic Title.", "focus": "txtHelpTopicTitle"}
    q = select(H.HelpTopicID).where(H.HelpTopicObjectName == body.HelpTopicObjectName, H.HelpTopicTitle == body.HelpTopicTitle)
    if topic_id is not None:
        q = q.where(H.HelpTopicID != topic_id)
    if db.execute(q.limit(1)).first() is not None:
        return {"ok": False, "title": "Repeated Topic - Cannot Save",
                "message": "The same combination of Scren and Topic Title has already been used.", "focus": "txtHelpTopicObjectName"}
    if not body.HelpTopicText:
        return {"ok": False, "title": "Missing Information", "message": "Please enter a value for Topic Text.", "focus": "txtHelpTopicText"}
    return None


@router.post("/help-topics")
def help_topic_insert(body: HelpTopicBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSave_Click on a new topic: Valid, then InsertData (HelpTopicSort = DCount(all) + 1)."""
    bad = _help_valid(db, body, None)
    if bad:
        return bad
    n = db.execute(select(func.count(m.HelpTopic.HelpTopicID))).scalar() or 0
    t = m.HelpTopic(HelpTopicObjectName=body.HelpTopicObjectName, HelpTopicTitle=body.HelpTopicTitle, HelpTopicText=body.HelpTopicText,
                    HelpTopicSort=n + 1, HelpTopicStepByStepPath=body.HelpTopicStepByStepPath or None, HelpTopicAdmin=body.HelpTopicAdmin)
    db.add(t)
    db.commit()
    audit.record(user, "help.insert", "tblHelpTopics", t.HelpTopicID, None, {"title": t.HelpTopicTitle}, summary="Help topic added")
    return {"ok": True, "saved": "Insert", "topic": _help_out(t)}


@router.put("/help-topics/{topic_id}")
def help_topic_update(topic_id: int, body: HelpTopicBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSave_Click on an existing topic: Valid, then UpdateData (every column except HelpTopicSort)."""
    t = db.get(m.HelpTopic, topic_id) or _404()
    bad = _help_valid(db, body, topic_id)
    if bad:
        return bad
    t.HelpTopicObjectName, t.HelpTopicTitle, t.HelpTopicText = body.HelpTopicObjectName, body.HelpTopicTitle, body.HelpTopicText
    t.HelpTopicStepByStepPath, t.HelpTopicAdmin = body.HelpTopicStepByStepPath or None, body.HelpTopicAdmin
    db.commit()
    return {"ok": True, "saved": "Update", "topic": _help_out(t)}


class HelpRowsBody(BaseModel):
    ids: list[int] = Field(default_factory=list, max_length=5000)        # the subform's rows in display order (filtered)
    sel_top: int = 0                                                      # SelTop (1-based)
    sel_height: int = 0                                                   # SelHeight


@router.post("/help-topics/delete")
def help_topic_delete(body: HelpRowsBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdDelete_Click after "Delete?" Yes: the selected rows of the subform recordset are deleted and the rows after them
    renumbered from the first deleted row's HelpTopicSort."""
    rows = [db.get(m.HelpTopic, i) for i in body.ids]
    rows = [r for r in rows if r is not None]
    if not rows or body.sel_height <= 0:
        return {"ok": False}
    k = body.sel_top - 1
    sort = rows[k].HelpTopicSort
    for r in rows[k:k + body.sel_height]:
        db.delete(r)
    for r in rows[k + body.sel_height:]:
        r.HelpTopicSort = sort
        sort = (sort or 0) + 1
    db.commit()
    return {"ok": True}


@router.post("/help-topics/move")
def help_topic_move(body: HelpRowsBody, direction: str = Query(..., pattern="^(up|down)$"), db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdUp_Click / cmdDown_Click: the exact HelpTopicSort arithmetic of the VBA over the subform recordset."""
    rows = [r for r in (db.get(m.HelpTopic, i) for i in body.ids) if r is not None]
    n, k, h = len(rows), body.sel_top - 1, body.sel_height
    title = "Move Up" if direction == "up" else "Move Down"
    if not rows:
        return {"ok": False}
    if h == 0:
        return {"ok": False, "title": title, "message": "Please use your mouse to select some records.  Click on the gray bar(s) to the left of "
                                                         "the record(s) that you wish to move."}
    if h == n:
        return {"ok": False, "title": title, "message": "Rather than select all the records, select a subset of records that you wish to move."}
    sort = rows[k].HelpTopicSort or 0
    if direction == "up":
        if sort == 1:
            return {"ok": False, "title": title, "message": "The selection of records is already as far up as it will go."}
        if k > 0:
            rows[k - 1].HelpTopicSort = (sort + h) - 1
        for r in rows[k:k + h]:
            r.HelpTopicSort = (r.HelpTopicSort or 0) - 1
        new_top_sort = sort - 1
    else:
        if sort + (h - 1) == n:
            return {"ok": False, "title": title, "message": "The selection of records is already as far down as it will go."}
        for r in rows[k:k + h]:
            r.HelpTopicSort = (r.HelpTopicSort or 0) + 1
        if k + h < n:
            rows[k + h].HelpTopicSort = sort
        new_top_sort = sort + 1
    db.commit()
    return {"ok": True, "sel_sort": new_top_sort, "sel_height": h}


@router.get("/help-topics/report", response_class=HTMLResponse)
def help_topics_report(ids: str = Query("", max_length=20000), db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """RunReport "rptHelpTopics" (print preview): one topic (HelpTopicID=n) or all, sorted by Screen, Sort, Title. The rich
    text is printed as its text with its line breaks."""
    import html as _html
    import re as _re

    from .. import report_data as rd
    from ..access_reports import render

    H = m.HelpTopic
    q = select(H)
    want = [int(x) for x in ids.split(",") if x.strip().isdigit()]
    if want:
        q = q.where(H.HelpTopicID.in_(want))
    if not feature_permission(db, user, "frmHelpTopics"):
        q = q.where((H.HelpTopicAdmin.is_(False)) | (H.HelpTopicAdmin.is_(None)))

    def plain(s):
        s = _re.sub(r"(?i)<br\s*/?>|</div>|</p>|</li>", "\n", s or "")
        return _html.unescape(_re.sub(r"<[^>]+>", "", s)).strip()

    rows = [{"HelpTopicObjectName": t.HelpTopicObjectName, "HelpTopicSort": t.HelpTopicSort, "HelpTopicTitle": t.HelpTopicTitle,
             "HelpTopicText": plain(t.HelpTopicText)} for t in db.execute(q).scalars()]
    rows.sort(key=lambda r: ((r["HelpTopicObjectName"] or "").lower(), r["HelpTopicSort"] or 0, (r["HelpTopicTitle"] or "").lower()))
    return HTMLResponse(render(rd.Report(rd.Report.load("rptHelpTopics")), rows, title="Help Topics"))


def _week_dt(we) -> datetime:
    return datetime.combine(week_ending(we), datetime.min.time())


def referral_agency_weeks_refresh(db: Session, we) -> None:
    """basMcLabor.ReferralAgencyWeeks_Refresh (frmReferralAgencyInvoicesSent Form_Open): unsent rows of the week take the
    agency's current note / e-mail / print name / position; one row is added per ReferralAgencyID in tblTracking that week;
    rows whose agency no longer has tracking that week are deleted (also sent ones)."""
    W, A = m.ReferralAgencyWeek, m.PullDownReferralAgency
    d = _week_dt(we)
    lo, hi = d, d + timedelta(days=1)
    ags = {a.PullDownReferralAgencyID: a for a in db.execute(select(A)).scalars()}
    rows = db.execute(select(W).where(W.WeekEndingDate >= lo, W.WeekEndingDate < hi)).scalars().all()
    for r in rows:
        a = ags.get(r.ReferralAgencyID)
        if a is not None and r.ReferralAgencyInvoiceSentUserName is None:
            r.ReferralAgencyInvoiceNote, r.ReferralAgencyInvoiceEmail = a.PullDownReferralAgencyInvoiceNote, a.PullDownReferralAgencyEmail
            r.ReferralAgencyInvoicePrintName, r.ReferralAgencyInvoicePositionAtCompany = a.PullDownReferralAgencyPrintName, a.PullDownReferralAgencyPositionAtCompany
    used = {x for (x,) in db.execute(select(m.Tracking.ReferralAgencyID).where(
        m.Tracking.WeekEndingDate >= lo.date(), m.Tracking.WeekEndingDate < hi.date(), m.Tracking.ReferralAgencyID.is_not(None)).distinct())}
    have = {r.ReferralAgencyID for r in rows}
    for aid in sorted(used - have):
        a = ags.get(aid)
        db.add(W(ReferralAgencyID=aid, WeekEndingDate=d, ReferralAgencyInvoiceNote=a.PullDownReferralAgencyInvoiceNote if a else None,
                 ReferralAgencyInvoiceEmail=a.PullDownReferralAgencyEmail if a else None,
                 ReferralAgencyInvoicePrintName=a.PullDownReferralAgencyPrintName if a else None,
                 ReferralAgencyInvoicePositionAtCompany=a.PullDownReferralAgencyPositionAtCompany if a else None))
    for r in rows:
        if r.ReferralAgencyID not in used:
            db.delete(r)
    db.commit()


def _referral_week_rows(db: Session, we) -> list[dict]:
    """frmReferralAgencyInvoicesSent RecordSource: tblReferralAgencyWeeks.* + PullDownReferralAgency of the week, by agency."""
    W, A = m.ReferralAgencyWeek, m.PullDownReferralAgency
    d = _week_dt(we)
    out = []
    for r, name in db.execute(select(W, A.PullDownReferralAgency).outerjoin(A, A.PullDownReferralAgencyID == W.ReferralAgencyID)
                              .where(W.WeekEndingDate >= d, W.WeekEndingDate < d + timedelta(days=1))).all():
        out.append({"ReferralAgencyWeekID": r.ReferralAgencyWeekID, "ReferralAgencyID": r.ReferralAgencyID, "WeekEndingDate": r.WeekEndingDate,
                    "PullDownReferralAgency": name, "ReferralAgencyInvoiceSentUserName": r.ReferralAgencyInvoiceSentUserName,
                    "ReferralAgencyInvoiceSentTimestamp": r.ReferralAgencyInvoiceSentTimestamp, "ReferralAgencyInvoiceNote": r.ReferralAgencyInvoiceNote,
                    "ReferralAgencyInvoiceEmail": r.ReferralAgencyInvoiceEmail, "ReferralAgencyInvoicePrintName": r.ReferralAgencyInvoicePrintName,
                    "ReferralAgencyInvoicePositionAtCompany": r.ReferralAgencyInvoicePositionAtCompany})
    out.sort(key=lambda x: (x["PullDownReferralAgency"] or "").lower())
    return out


@router.post("/referral-invoices/open")
def referral_invoices_open(week: date | None = Query(None), db: Session = Depends(get_db),
                           user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmReferralAgencyInvoicesSent Form_Open: no week -> the message; else ReferralAgencyWeeks_Refresh, then the rows."""
    if week is None:
        return {"ok": False, "title": "Form_Open()", "message": "Please select a week ending Date on the Tracking Screen before attempting to use this screen."}
    referral_agency_weeks_refresh(db, week)
    return {"ok": True, "week_ending": week_ending(week), "rows": _referral_week_rows(db, week)}


def referral_invoice_rows(db: Session, we, agency_id: int) -> list[dict]:
    """qryReferralAgencyInvoice (View Invoice / Email All Invoices): the agency's tblTracking rows of the week INNER JOIN
    tblCustomerWeeks, tblProject and the agency (qryPullDownReferralAgencies_WithState); BillRate = AgencyReferralRatePerHr,
    BillRateOT = x 1.5, InvoiceAmount = TotalReferralCostPaidToAgent."""
    from ..access_reports import full_address

    a = db.get(m.PullDownReferralAgency, agency_id)
    if a is None:
        return []
    st = db.get(m.PullDownState, a.PullDownReferralAgencyStateID) if a.PullDownReferralAgencyStateID else None
    d = week_ending(we)
    out = []
    for t in db.execute(select(m.Tracking).where(m.Tracking.WeekEndingDate == d, m.Tracking.ReferralAgencyID == agency_id)).scalars():
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == t.CustomerID, m.CustomerWeek.AssignWeek == t.AssignWeek,
                                                     m.CustomerWeek.AssignYear == t.AssignYear)).scalars().first()
        p, c, e = t.project, t.customer, t.employee
        if cw is None or p is None:
            continue
        f = lambda v: None if v is None else float(v)  # noqa: E731
        rate = f(t.AgencyReferralRatePerHr)
        out.append({"CustomerID": t.CustomerID, "AssignWeek": t.AssignWeek, "AssignYear": t.AssignYear,
                    "CustomerBusName": c.CustBusName if c else None, "CustStreet": c.Street if c else None, "CustCity": c.City if c else None,
                    "CustState": c.State if c else None, "CustZip": c.Zip if c else None, "CustPhone": c.Phone if c else None,
                    "SiteName": p.SiteName, "SiteCity": p.SiteCity, "SiteState": p.SiteState, "ProjectSort": p.ProjectSort,
                    "JobType": " ".join(x for x in ("OCIP" if p.OCIPJob else "", "Rate" if p.RateJob else "", "Shift Differential" if p.ShiftDifferential else "") if x).strip() or None,
                    "EmFirstName": e.EmFirstName if e else None, "EmLastName": e.EmLastName if e else None, "EmMiddle": e.EmMiddle if e else None,
                    "Grade": t.Grade, **{k: f(getattr(t, k)) for k in ("SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours",
                                                                       "RegularHours", "OvertimeHours")},
                    "BillRate": rate, "BillRateOT": None if rate is None else rate * 1.5, "InvoiceAmount": f(t.TotalReferralCostPaidToAgent),
                    "InvoiceYear": cw.InvoiceYear, "InvoiceNum": cw.InvoiceNum,
                    "WeekEndingDate": cw.WeekEndingDate or datetime.combine(d, datetime.min.time()),
                    "PullDownReferralAgency": a.PullDownReferralAgency,
                    "ReferralAgencyAddress": full_address(None, a.PullDownReferralAgencyStreet, a.PullDownReferralAgencyCity, st.PullDownState if st else None,
                                                          a.PullDownReferralAgencyZip),
                    "PullDownReferralAgencyPhone": a.PullDownReferralAgencyPhone, "PullDownReferralAgencyPrintName": a.PullDownReferralAgencyPrintName,
                    "PullDownReferralAgencyPositionAtCompany": a.PullDownReferralAgencyPositionAtCompany})
    return out


def _referral_invoice_html(db: Session, we, agency_id: int) -> str | None:
    """rptReferralAgencyInvoice; ReportHeader_Format fills the payroll company 4 header (name, street, city, state + zip, phone)."""
    from .. import report_data as rd
    from ..access_reports import render

    rows = referral_invoice_rows(db, we, agency_id)
    if not rows:
        return None   # Report_NoData: "There is no data for the report."
    pc = db.get(m.PullDownContractWithPayrollCo, 4)
    st = db.get(m.PullDownState, pc.PullDownContractWith_PayrollCoStateID) if pc and pc.PullDownContractWith_PayrollCoStateID else None

    def header(ctl, ctx, state):
        if pc is None:
            return
        vals = {"txtPayrollCoName": pc.PullDownContractWith_PayrollCoName, "txtPayrollCoStreet": pc.PullDownContractWith_PayrollCoStreet,
                "txtPayrollCoCity": pc.PullDownContractWith_PayrollCoCity,
                "txtPayrollCoStateAndZip": f"{st.PullDownState if st else ''} {pc.PullDownContractWith_PayrollCoZip or ''}",
                "txtPayrollCoPhone": f"Phone: {pc.PullDownContractWith_PayrollCoPhone or ''}"}
        for k, v in vals.items():
            if k in ctl:
                ctl[k]["value"] = v
    rep = rd.Report(rd.Report.load("rptReferralAgencyInvoice"), hooks={"GroupHeader2": header})
    return render(rep, rows, title="Referral Agency Invoice")


@router.get("/referral-invoices/view", response_class=HTMLResponse)
def referral_invoice_view(week: date = Query(...), agency_id: int = Query(...), db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdViewInvoice_Click: rptReferralAgencyInvoice for the row's week and agency (print preview)."""
    html = _referral_invoice_html(db, week, agency_id)
    if html is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no data for the report.")
    return HTMLResponse(html)


class ReferralEmailBody(BaseModel):
    week: date
    confirm: bool = False


@router.post("/referral-invoices/email")
def referral_invoices_email(body: ReferralEmailBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailAllInvoices_Click: the counts and both questions; per eligible agency (by name) the certification e-mail with
    the invoice PDF ("Invoice Week Ending m-d-yyyy"), stamping Sender & Timestamp; stops at the first failed send;
    "<sent> of <n> emails were sent."."""
    from zoneinfo import ZoneInfo

    rows = _referral_week_rows(db, body.week)
    unsent = [r for r in rows if r["ReferralAgencyInvoiceSentUserName"] is None]
    ok_rows = [r for r in unsent if r["ReferralAgencyInvoiceEmail"] and r["ReferralAgencyInvoicePrintName"] and r["ReferralAgencyInvoicePositionAtCompany"]]
    n, k = len(ok_rows), len(unsent) - len(ok_rows)
    if n == 0:
        return {"ok": False, "title": "No Invoices to Email",
                "message": "There are no Referral Agency Invoices to email.\r\n\r\nIf you see records, check:\r\n1) Email Address must have a value.\r\n"
                           "2) Name must have a value.\r\n3) Position at Company must have a value.\r\n4) Sender & Timestamp must be blank."}
    if not body.confirm:
        if k > 0:
            return {"ok": True, "ask": True, "title": f"Email {k} out of {n + k} of the Invoices?",
                    "message": f"{k} out of {n + k} do not have an Email Address, a Name, or a Position at Company value.\r\n\r\nThose cannot be emailed.  Continue anyway?"}
        return {"ok": True, "ask": True, "title": "Email Invoices?", "message": f"{n} invoices will be emailed.\r\n\r\nContinue?"}
    _require_mail_and_pdf()
    we = week_ending(body.week)
    wd = f"{we.month}/{we.day}/{we.year}"
    pc = db.get(m.PullDownContractWithPayrollCo, 4)
    footer = (f"<P>{user.OfficeStaffFullName or ''}<BR>{pc.PullDownContractWith_PayrollCoName if pc else ''}<BR>"
              f"Phone {pc.PullDownContractWith_PayrollCoPhone if pc else ''}</P>")
    sent = 0
    for r in ok_rows:
        ag = r["PullDownReferralAgency"] or ""
        subject = f"{ag} - {wd}"
        html_body = (f"<p>I, {r['ReferralAgencyInvoicePrintName']}, in my position as {r['ReferralAgencyInvoicePositionAtCompany']}, am authorized by {ag} to:</p>"
                     f"<p>Certify to the best of my knowledge that this is an accurate record of hours worked by {ag} employees that were supplied to "
                     f"Industrial Power Group, Inc. for the week ending Friday {wd}.&nbsp;&nbsp;<b>I approve the hours by replying to this email.</b></p>") + footer
        rep = _referral_invoice_html(db, we, r["ReferralAgencyID"]) or ""
        try:
            _send_pdf(r["ReferralAgencyInvoiceEmail"], subject, subject, f"Invoice Week Ending {we.month}-{we.day}-{we.year}", rep,
                      html_body=html_body, sender=user.OfficeStaffEmail)
        except Exception:  # noqa: BLE001 - SendOutlookMessage False: stop and report the count
            break
        w = db.get(m.ReferralAgencyWeek, r["ReferralAgencyWeekID"])
        w.ReferralAgencyInvoiceSentUserName = user.Initials
        w.ReferralAgencyInvoiceSentTimestamp = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
        db.commit()
        sent += 1
    audit.record(user, "referral.email_invoices", "tblReferralAgencyWeeks", None, None, {"week": str(we), "sent": sent, "eligible": n},
                 summary=f"Email All Invoices: {sent} of {n}")
    return {"ok": True, "title": "Email All Invoices", "message": f"{sent} of {n} emails were sent.", "rows": _referral_week_rows(db, we)}


def set_employee_max_fields(db: Session, pairs) -> None:
    """basMcLabor.SetEmployeeMaxFields over the (EmployeeID, PayrollCoOnSiteID) pairs Access records in tblTrackingChangesEmployees.
    Rows = qryTracking_WeekEndingDate (ExpenseTypeID Is Null) INNER JOINed on both keys to the pairs (a Null payroll company never
    matches); the latest WeekEndingDate, then the highest TrackingID on that date. tblEmployee.MaxWeekEndingDate / MaxTrackingID are
    nulled for every listed employee and set from the listed pairs only; tblEmployeePayrollCoOnSite...Max* likewise per pair."""
    db.flush()
    pairs = {(e, p) for e, p in pairs if e is not None}
    emp_ids = {e for e, _p in pairs}
    match = {(e, p) for e, p in pairs if p is not None}
    best_e: dict = {}
    best_ep: dict = {}
    if match:
        T_ = m.Tracking
        ids = sorted({e for e, _p in match})
        for i in range(0, len(ids), 500):
            for t in db.execute(select(T_).where(T_.EmployeeID.in_(ids[i:i + 500]), T_.ExpenseTypeID.is_(None))).scalars():
                if (t.EmployeeID, t.PayrollCoOnSiteID) not in match or t.WeekEndingDate is None:
                    continue
                wd = t.WeekEndingDate if isinstance(t.WeekEndingDate, datetime) else datetime.combine(t.WeekEndingDate, datetime.min.time())
                k = (wd, t.TrackingID)
                best_e[t.EmployeeID] = max(best_e.get(t.EmployeeID, k), k)
                kp = (t.EmployeeID, t.PayrollCoOnSiteID)
                best_ep[kp] = max(best_ep.get(kp, k), k)
    for eid in emp_ids:
        e = db.get(m.Employee, eid)
        if e is None:
            continue
        e.MaxWeekEndingDate, e.MaxTrackingID = best_e.get(eid, (None, None))
    if match:
        P_ = m.EmployeePayrollCoOnSite
        ids = sorted({e for e, _p in match})
        for i in range(0, len(ids), 500):
            for pc in db.execute(select(P_).where(P_.EmployeeID.in_(ids[i:i + 500]))).scalars():
                if (pc.EmployeeID, pc.PayrollCoOnSiteID) in match:
                    pc.EmployeePayrollCoOnSiteMaxWeekEndingDate, pc.EmployeePayrollCoOnSiteMaxTrackingID = best_ep.get(
                        (pc.EmployeeID, pc.PayrollCoOnSiteID), (None, None))
    db.flush()


def user_scope(db: Session, user) -> dict:
    """The office's login-time state, per request: SetPullDownSalesmanSeeCustomersID (the user's tblPullDownSalesman row),
    FillOfficeStaffSalesman (that salesman + the active tblPullDownSalesmanSeeOtherSalesmen; empty when the see-customers value is
    Null) and qryContractWithPermissions (the user's 'Contract With' features, as frmLogin fills tblContractWithPermissions)."""
    S = m.PullDownSalesman
    row = db.execute(select(S).where(S.OfficeStaffID == user.OfficeStaffID).order_by(S.PullDownSalesmanID)).scalars().first()
    see = row.PullDownSalesmanSeeCustomersID if row else None
    salesmen: list[int] = []
    if row is not None and see is not None:
        salesmen.append(row.PullDownSalesmanID)
        O = m.PullDownSalesmanSeeOtherSalesman
        for (oid,) in db.execute(select(O.PullDownSalesmanOtherID).where(O.PullDownSalesmanID == row.PullDownSalesmanID,
                                                                          O.PullDownSalesmanSeeOtherSalesmenActive.is_(True))).all():
            if oid is not None and oid not in salesmen:
                salesmen.append(oid)
    # frmLogin rebuilds tblContractWithPermissions at every login from FeaturePermission(me, 'Contract With', <payroll co id>)
    pcos = set()
    for (cn,) in db.execute(select(m.Feature.ControlName).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID)
                            .where(m.OfficeStaffPermission.OfficeStaffID == user.OfficeStaffID, m.Feature.ObjectName == "Contract With",
                                   m.Feature.FeatureActive.is_(True))).all():
        if cn and str(cn).isdigit():
            pcos.add(int(cn))
    return {"see": see, "salesmen": salesmen, "pcos": pcos}


def _permitted_pcos(db: Session, user) -> set[int]:
    """qryPullDownPayrollCoOnSite_Permissions: the payroll companies on site with FeaturePermission(me, "Payroll Company On
    Site", <PullDownPayrollCoOnSiteID>)."""
    ids = set()
    for (cn,) in db.execute(select(m.Feature.ControlName).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID)
                            .where(m.OfficeStaffPermission.OfficeStaffID == user.OfficeStaffID, m.Feature.ObjectName == "Payroll Company On Site",
                                   m.Feature.FeatureActive.is_(True))).all():
        if cn and str(cn).isdigit():
            ids.add(int(cn))
    return ids


def _employee_companies(db: Session) -> dict[int, set]:
    out: dict[int, set] = {}
    for eid, pid in db.execute(select(m.EmployeePayrollCoOnSite.EmployeeID, m.EmployeePayrollCoOnSite.PayrollCoOnSiteID)).all():
        out.setdefault(eid, set()).add(pid)
    return out


def _quick_search_visible(db: Session, employee_id: int, allowed: set) -> bool:
    """qryEmployeeQuickSearchHolding_Append (+ _NoPCOS): an employee is listed when AT LEAST ONE of his payroll companies is permitted (DISTINCT over the permitted join), or when he has no
    payroll-company record at all. An employee whose companies are ALL outside the scope is never visible - in the list, the company sub-list or the folder lookup."""
    if not allowed:                                         # a staff member with no permitted company sees no employee at all (Access would still list the employees without any company record)
        return False
    rows = {pid for (pid,) in db.execute(select(m.EmployeePayrollCoOnSite.PayrollCoOnSiteID).where(m.EmployeePayrollCoOnSite.EmployeeID == employee_id)).all()}
    return not rows or bool(rows & allowed)


@router.get("/empl-quick-search")
def empl_quick_search(request: Request, fill_last_customer: bool = False, db: Session = Depends(get_db),
                      user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeQuickSearch cmdRefresh: qryEmployeeQuickSearchHolding_Append (DISTINCT employees with a payroll company on
    site this office staff member is permitted to see) + _Append_NoPCOS (employees with no payroll-company record at all),
    then the status / grade / profile type / FullName updates; Fill Last Customer = the MaxTrackingID row's customer.
    Week Ending = tblEmployee.MaxWeekEndingDate; PayrollCoOnSite = the constant text 'Payroll Co On Site'."""
    allowed = payroll_scope_both(request, db, user)       # 403 unless tied to a person; the two company-permission models INTERSECTED (see security.payroll_scope_both)
    if not allowed:
        return []                                         # no permitted company: no employees (an intentional website rule; see _quick_search_visible)
    pcos = _employee_companies(db)
    stat = {s.PullDownEmployeeStatusID: s.PullDownEmployeeStatus for s in db.execute(select(m.PullDownEmployeeStatus)).scalars()}
    grade = {g.PullDownGradeID: g.PullDownGrade for g in db.execute(select(m.PullDownGrade)).scalars()}
    prof = {p.PullDownEmployeeProfileTypeID: p.PullDownEmployeeProfileType for p in db.execute(select(m.PullDownEmployeeProfileType)).scalars()}
    out = []
    for e in db.execute(select(m.Employee)).scalars():
        mine = pcos.get(e.EmployeeID)
        if mine is not None and not (mine & allowed):
            continue   # every payroll-company record of the employee is one this user may not see
        r = {"key": e.EmployeeID, "EmployeeID": e.EmployeeID, "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName, "EmMiddle": e.EmMiddle,
             "EmCity": e.EmCity, "EmState": e.EmState, "EmMobilePhone": e.EmMobilePhone, "EmEmployeeStatusID": e.EmEmployeeStatusID,
             "EmEmployeeStatus": stat.get(e.EmEmployeeStatusID), "EmLicensedIn": e.EmLicensedIn, "EmGradeID": e.EmGradeID, "EmGrade": grade.get(e.EmGradeID),
             "BaseSalary": None if (e.BaseSalary is None or getattr(request.state, "strip_financial", False)) else float(e.BaseSalary), "MaxTrackingID": e.MaxTrackingID, "WeekEndingDate": e.MaxWeekEndingDate,
             "PayrollCoOnSite": "Payroll Co On Site", "EmployeeProfileType": prof.get(e.EmployeeProfileTypeID),
             "FullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}", "CustomerID": None, "CustomerBusName": None}
        if fill_last_customer and e.MaxTrackingID:
            t = db.get(m.Tracking, e.MaxTrackingID)
            if t is not None:
                r["CustomerID"], r["CustomerBusName"] = t.CustomerID, t.customer.CustBusName if t.customer else None
        out.append(r)
    return out


@router.get("/empl-quick-search/pcos/{employee_id}")
def empl_quick_search_pcos(request: Request, employee_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeQuickSearchPayrollCoOnSite: the employee's tblEmployeePayrollCoOnSite rows for the payroll companies in this
    office staff member's tblPayrollCoOnSitePermissions, with the job-application status, the last assignment week and
    customer (EmployeePayrollCoOnSiteMaxTrackingID) and the payroll-info-sent fields; ORDER BY Default, payroll company."""
    P = m.EmployeePayrollCoOnSite
    allowed = payroll_scope_both(request, db, user)
    if not _quick_search_visible(db, employee_id, allowed):
        return []                                            # an employee outside the scope looks exactly like one without company records: no existence oracle
    names = {p.PullDownPayrollCoOnSiteID: p.PullDownPayrollCoOnSiteName for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    jas = {j.PullDownJobApplicationStatusID: j for j in db.execute(select(m.PullDownJobApplicationStatus)).scalars()}
    rows = []
    for r in db.execute(select(P).where(P.EmployeeID == employee_id)).scalars():
        if r.PayrollCoOnSiteID not in allowed or r.PayrollCoOnSiteID not in names:
            continue
        j = jas.get(r.EmployeePayrollCoOnSiteJobApplicationStatusID)
        t = db.get(m.Tracking, r.EmployeePayrollCoOnSiteMaxTrackingID) if r.EmployeePayrollCoOnSiteMaxTrackingID else None
        rows.append({"key": r.EmployeePayrollCoOnSiteID, "PayrollCoOnSiteID": r.PayrollCoOnSiteID, "PullDownPayrollCoOnSiteName": names[r.PayrollCoOnSiteID],
                     "EmployeePayrollCoOnSiteDefault": bool(r.EmployeePayrollCoOnSiteDefault),
                     "EmployeePayrollCoOnSiteJobApplicationDate": r.EmployeePayrollCoOnSiteJobApplicationDate,
                     "JobApplicationStatus": None if j is None else f"{j.PullDownJobApplicationStatus or ''} {j.PullDownJobApplicationStatusDesc or ''}",
                     "EmployeePayrollCoOnSiteMaxWeekEndingDate": r.EmployeePayrollCoOnSiteMaxWeekEndingDate,
                     "CustomerBusName": t.customer.CustBusName if t is not None and t.customer else None,
                     "EmployeePayrollCoOnSitePayrollInfoSent": bool(r.EmployeePayrollCoOnSitePayrollInfoSent),
                     "EmployeePayrollCoOnSitePayrollInfoSentUserName": r.EmployeePayrollCoOnSitePayrollInfoSentUserName,
                     "EmployeePayrollCoOnSitePayrollInfoSentTimestamp": r.EmployeePayrollCoOnSitePayrollInfoSentTimestamp,
                     "EmployeePayrollCoOnSitePayrollInfoSentNotes": r.EmployeePayrollCoOnSitePayrollInfoSentNotes})
    rows.sort(key=lambda x: (x["EmployeePayrollCoOnSiteDefault"], (x["PullDownPayrollCoOnSiteName"] or "").lower()))
    return rows


@router.get("/employee-data-entry/{employee_id}")
def employee_data_entry(request: Request, employee_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeDataEntry as a READ-ONLY window: the approved, non-sensitive header fields of one employee (name, status, grade, placeholder / duplicate / recruiter / text flags, mobile phone, entry
    stamp, id) plus txtCopyForMobileApp (CopyForMobileApp(): "First Last,<digits of the mobile phone>"; the last name without a trailing ".."). Not returned: SSN, addresses, unemployment / post-as-available fields,
    base salary (compensation), the notes and every tab of the Access form. The employee must be visible to the caller (the Employee Quick Search rule: a permitted payroll company, or none recorded;
    403 without an individual identity) - otherwise 404, exactly like an unknown id."""
    if not _quick_search_visible(db, employee_id, payroll_scope_both(request, db, user)):
        _404()
    e = db.get(m.Employee, employee_id) or _404()
    status_ = {s.PullDownEmployeeStatusID: s.PullDownEmployeeStatus for s in db.execute(select(m.PullDownEmployeeStatus)).scalars()}
    grade = {g.PullDownGradeID: g.PullDownGrade for g in db.execute(select(m.PullDownGrade)).scalars()}
    last = e.EmLastName
    last_conv = (last[:-2].strip() if last and last.endswith("..") else last)            # SUBEmployeeConvertLastName
    digits = "".join(ch for ch in (e.EmMobilePhone or "").replace("+1", "") if ch.isdigit())
    copy = (f"{e.EmFirstName or ''} {last_conv or ''}".strip() + ("," if digits else "") + digits)
    return {"EmployeeID": e.EmployeeID, "EmFirstName": e.EmFirstName, "EmMiddle": e.EmMiddle, "EmLastName": e.EmLastName, "EmEmployeeStatusID": e.EmEmployeeStatusID, "EmGradeID": e.EmGradeID,
            "Placeholder": bool(getattr(e, "EmPlaceholder", False)), "EmployeeDuplicate": bool(e.EmployeeDuplicate), "Recruiter": bool(e.Recruiter), "EmUseTextA": bool(e.EmUseTextA),
            "EmMobilePhone": e.EmMobilePhone, "EmEntryTimestamp": e.EmEntryTimestamp, "EmEntryUserName": e.EmEntryUserName, "CopyForMobileApp": copy,
            "statuses": [{"id": k, "label": v} for k, v in sorted(status_.items(), key=lambda kv: (kv[1] or "").lower())], "grades": [{"id": k, "label": v} for k, v in sorted(grade.items(), key=lambda kv: (kv[1] or ""))]}


@router.get("/empl-quick-search/folder/{employee_id}")
def empl_quick_search_folder(request: Request, employee_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """txtEmLastName_DblClick: EmployeeFolder Null -> "The folder path has not been created." (Open Employee Face Sheet
    Failed); otherwise OpenEmployeeFaceSheet opens the face sheet in the office folder, which the website cannot reach."""
    if not _quick_search_visible(db, employee_id, payroll_scope_both(request, db, user)):
        _404()                                               # the same answer as an unknown employee
    e = db.get(m.Employee, employee_id) or _404()
    if not e.EmployeeFolder:
        return {"ok": False, "title": "Open Employee Face Sheet Failed", "message": "The folder path has not been created."}
    return {"ok": False, "title": "Open Employee Face Sheet Failed",
            "message": "The employee's face sheet is in the office folder, which the website cannot open."}


def _osn_out(n) -> dict:
    return {"key": n.OfficeStaffNotesID, "OfficeStaffNotesID": n.OfficeStaffNotesID, "OfficeStaffNote": n.OfficeStaffNote,
            "OfficeStaffNoteUserName": n.OfficeStaffNoteUserName, "OfficeStaffNoteTimestamp": n.OfficeStaffNoteTimestamp,
            "OfficeStaffNoteTo": n.OfficeStaffNoteTo, "OfficeStaffNoteCompleted": bool(n.OfficeStaffNoteCompleted),
            "OfficeStaffNoteCompletedUserName": n.OfficeStaffNoteCompletedUserName, "OfficeStaffNoteCompletedTimestamp": n.OfficeStaffNoteCompletedTimestamp}


@router.get("/office-staff-notes")
def office_staff_notes(show: int = Query(1, ge=1, le=3), db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmOfficeStaffNotes: tblOfficeStaffNotes ORDER BY OfficeStaffNotesID; fraCompleteFilter 1 Incomplete
    (Completed = False), 2 Complete, 3 All; the To combo (active, non-profile staff, Initials Not In ("0","1"))."""
    N = m.OfficeStaffNote
    q = select(N).order_by(N.OfficeStaffNotesID)
    if show == 1:
        q = q.where((N.OfficeStaffNoteCompleted.is_(False)) | (N.OfficeStaffNoteCompleted.is_(None)))
    elif show == 2:
        q = q.where(N.OfficeStaffNoteCompleted.is_(True))
    S = m.OfficeStaff
    to = [{"initials": s.Initials, "name": s.OfficeStaffFullName} for s in db.execute(select(S).where(
        S.Initials.not_in(["0", "1"]), S.OfficeStaffActive.is_(True), (S.Profile.is_(False)) | (S.Profile.is_(None))).order_by(S.Initials)).scalars()]
    return {"rows": [_osn_out(n) for n in db.execute(q).scalars()], "to": to}


class OfficeStaffNoteBody(BaseModel):
    OfficeStaffNote: str | None = Field(None, max_length=200_000)
    OfficeStaffNoteTo: str | None = Field(None, max_length=255)
    OfficeStaffNoteCompleted: bool | None = None


def _osn_valid(note, to) -> dict | None:
    if not note:
        return {"ok": False, "title": "Missing Information", "message": "Please enter a value for Note.", "focus": "txtOfficeStaffNote"}
    if not to:
        return {"ok": False, "title": "Missing Information", "message": "Please select a value for To.", "focus": "cboOfficeStaffNoteTo"}
    return None


@router.post("/office-staff-notes")
def office_staff_note_add(body: OfficeStaffNoteBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """Form_BeforeUpdate on a new record: Valid, then OfficeStaffNoteTimestamp = Now(), OfficeStaffNoteUserName = GetInitials()."""
    bad = _osn_valid(body.OfficeStaffNote, body.OfficeStaffNoteTo)
    if bad:
        return bad
    from zoneinfo import ZoneInfo

    n = m.OfficeStaffNote(OfficeStaffNote=body.OfficeStaffNote, OfficeStaffNoteTo=body.OfficeStaffNoteTo, OfficeStaffNoteCompleted=False,
                          OfficeStaffNoteUserName=user.Initials, OfficeStaffNoteTimestamp=datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None))
    db.add(n)
    db.commit()
    return {"ok": True, "row": _osn_out(n)}


@router.put("/office-staff-notes/{note_id}")
def office_staff_note_edit(note_id: int, body: OfficeStaffNoteBody, db: Session = Depends(get_db),
                           user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """Edits in the datasheet (Valid on save); chkOfficeStaffNoteCompleted_AfterUpdate stamps Completed At / By (Null when
    cleared). Deletion is not allowed (AllowDeletions = No)."""
    from zoneinfo import ZoneInfo

    n = db.get(m.OfficeStaffNote, note_id) or _404()
    data = body.model_dump(exclude_unset=True)
    note = data.get("OfficeStaffNote", n.OfficeStaffNote)
    to = data.get("OfficeStaffNoteTo", n.OfficeStaffNoteTo)
    if "OfficeStaffNote" in data or "OfficeStaffNoteTo" in data:
        bad = _osn_valid(note, to)
        if bad:
            return bad
    n.OfficeStaffNote, n.OfficeStaffNoteTo = note, to
    if "OfficeStaffNoteCompleted" in data:
        n.OfficeStaffNoteCompleted = bool(data["OfficeStaffNoteCompleted"])
        if n.OfficeStaffNoteCompleted:
            n.OfficeStaffNoteCompletedTimestamp = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
            n.OfficeStaffNoteCompletedUserName = user.Initials
        else:
            n.OfficeStaffNoteCompletedTimestamp = n.OfficeStaffNoteCompletedUserName = None
    db.commit()
    return {"ok": True, "row": _osn_out(n)}


@router.get("/margin-calc/lists")
def margin_calc_lists(state_id: int | None = None, contract_with_id: int | None = None, db: Session = Depends(get_db),
                      user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The three Margin Calculator combos: cboSiteStateIDN (states with an active Tracking WCC rate; ID;State;
    WorkHoursFor1SickTimeHour), cboContractWith_PayrollCoIDN (their Contract With companies), cboWccDescN ([Wcc Desc] =
    PullDownWCCDesc & " " & PullDownWCC; WccRate; Format(WccRate,"Fixed"); WCCID) ORDER BY PullDownWCCDesc."""
    W = m.WccRate
    act = (W.WccRateType == "Tracking", W.WccRateActive.is_(True))
    st = {s.PullDownStateID: s for s in db.execute(select(m.PullDownState)).scalars()}
    sids = {sid for (sid,) in db.execute(select(W.WccStateID).where(*act).distinct()).all() if sid in st}
    states = sorted(({"id": s, "state": st[s].PullDownState, "work_hours": st[s].PullDownStateWorkHoursFor1SickTimeHour, "sort": st[s].PullDownStateSort}
                     for s in sids), key=lambda x: (x["sort"] or 0, x["state"] or ""))
    cws, wccs = [], []
    if state_id is not None:
        pcs = {p.PullDownContractWith_PayrollCoID: p for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()}
        ids = {c for (c,) in db.execute(select(W.WccContractWith_PayrollCoID).where(*act, W.WccStateID == state_id).distinct()).all() if c in pcs}
        cws = sorted(({"id": c, "initials": pcs[c].PullDownContractWith_PayrollCoInitials, "sort": pcs[c].PullDownContractWith_PayrollCoSort} for c in ids),
                     key=lambda x: (x["sort"] or 0, x["initials"] or ""))
        if contract_with_id is not None:
            for r, w in db.execute(select(W, m.PullDownWCC).join(m.PullDownWCC, m.PullDownWCC.PullDownWCCID == W.WCCID).where(
                    *act, W.WccStateID == state_id, W.WccContractWith_PayrollCoID == contract_with_id)).all():
                wccs.append({"desc": f"{w.PullDownWCCDesc} {w.PullDownWCC}", "rate": None if r.WccRate is None else float(r.WccRate),
                             "fixed": None if r.WccRate is None else f"{float(r.WccRate):.2f}", "wcc_id": r.WCCID, "sortdesc": w.PullDownWCCDesc or ""})
            wccs.sort(key=lambda x: x["sortdesc"])
    return {"states": states, "contract_with": cws, "wcc": wccs}


@router.get("/margin-calc/per-diem")
def margin_calc_per_diem(wcc_id: int | None = None, state_id: int | None = None, contract_with_id: int | None = None,
                         db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """basMcLabor.GetWccCoExpPerDiemPerHr: its two messages, or the Co Exp Per Diem Per Hr of the Tracking rate."""
    if wcc_id is None or state_id is None or contract_with_id is None:
        return {"ok": False, "title": "Cannot Retrieve Per Diem Rate", "message": "The Site State, WCC, or Contract With is missing."}
    W = m.WccRate
    r = db.execute(select(W).where(W.WccRateType == "Tracking", W.WCCID == wcc_id, W.WccContractWith_PayrollCoID == contract_with_id,
                                   W.WccStateID == state_id)).scalars().first()
    if r is None or r.WccCoExpPerDiemPerHr is None:
        w, s, c = db.get(m.PullDownWCC, wcc_id), db.get(m.PullDownState, state_id), db.get(m.PullDownContractWithPayrollCo, contract_with_id)
        return {"ok": False, "title": "Cannot Continue Without Per Diem Rate",
                "message": "There is no matching Co Exp Per Diem Per Hr value in the\r\nWcc Rates table for:\r\n\r\n"
                           f"WCC: {(w.PullDownWCC if w else '')} {(w.PullDownWCCDesc if w else '')}\r\nState: {s.PullDownState if s else ''}\r\n"
                           f"Contract With: {c.PullDownContractWith_PayrollCoInitials if c else ''}\r\n\r\n"
                           "Your Admin must enter the value in Wcc Rates before you can continue."}
    return {"ok": True, "per_hr": float(r.WccCoExpPerDiemPerHr)}


class MarginBody(BaseModel):
    WccTracking: float | None = None
    PayRate: float | None = None
    HrsVac: float | None = None
    Travel: float | None = None
    Health: float | None = None
    Other2: float | None = None
    Schooling: float | None = None
    Tools: float | None = None
    Spare1: float | None = None
    Spare2: float | None = None
    Parking: float | None = None
    WeeklyPerDiem: float | None = None
    BillRateRegHr: float | None = None
    WorkHours: float | None = None          # cboSiteStateIDN.Column(2)


HEALTH_TYPES = ("Family", "Individual", "IndividualAndSpouse", "IndividualAndChild")


@router.get("/margin-calc/health-policies")
def health_policies(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmHealthInsuranceCalculator.cboHealthInsurancePolicyID: every policy (not filtered by the calculator's Contract With)
    INNER JOIN tblPullDownContractWith_PayrollCo, ORDER BY Initials, Desc, LegalName."""
    H, PC = m.PullDownHealthInsurancePolicy, m.PullDownContractWithPayrollCo
    num = lambda v: None if v is None else float(v)  # noqa: E731
    rows = db.execute(select(H, PC.PullDownContractWith_PayrollCoInitials).join(
        PC, PC.PullDownContractWith_PayrollCoID == H.PullDownHealthInsurancePolicyContractWith_PayrollCoID)).all()
    out = [{"id": h.PullDownHealthInsurancePolicyID, "initials": ini, "contract_with": h.PullDownHealthInsurancePolicyContractWith_PayrollCoID,
            "desc": h.PullDownHealthInsurancePolicyDesc, "legal_name": h.PullDownHealthInsurancePolicyLegalName,
            **{f"cost_{t}": num(getattr(h, f"PullDownHealthInsurancePolicyCost{t}")) for t in HEALTH_TYPES}} for h, ini in rows]
    out.sort(key=lambda r: ((r["initials"] or "").lower(), (r["desc"] or "").lower(), (r["legal_name"] or "").lower()))
    return out


class HealthQuoteBody(BaseModel):
    pay_rate: float | None = None            # txtPayRateBeforeHealthIns (= the margin calculator's txtPayRateN)
    wcc_tracking: float | None = None        # txtWccTracking (Val(cboWccDesc.Column(1)))
    policy_id: int | None = None
    average_hours: float = 160               # txtAverageHoursPerMonth (locked, 160 on load)


@router.post("/margin-calc/health-quote")
def health_quote(body: HealthQuoteBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmHealthInsuranceCalculator.CalculateQuote per policy type: cost/hr = RoundToLarger(cost / 160, 2); deduction =
    RoundToLarger(cost/hr / (1 + WCC% / 100), 2) (Null without a Wcc); pay after = pay before - deduction. Nulls carry through."""
    from ..access_reports import round_to_larger as rtl

    overhead = None if body.wcc_tracking is None else 1 + body.wcc_tracking / 100
    pol = db.get(m.PullDownHealthInsurancePolicy, body.policy_id) if body.policy_id else None
    out = {"overhead": overhead, "policy": None, "types": {}}
    if pol is not None:
        out["policy"] = {"contract_with": pol.PullDownHealthInsurancePolicyContractWith_PayrollCoID, "desc": pol.PullDownHealthInsurancePolicyDesc,
                         "legal_name": pol.PullDownHealthInsurancePolicyLegalName}
    for t in HEALTH_TYPES:
        cost = getattr(pol, f"PullDownHealthInsurancePolicyCost{t}") if pol is not None else None
        cost = None if cost is None else float(cost)
        per_hr = None if cost is None else rtl(cost / body.average_hours, 2)
        ded = None if overhead is None or per_hr is None else rtl(per_hr / overhead, 2)
        before = body.pay_rate
        after = None if before is None or ded is None else round(before - ded, 10)
        out["types"][t] = {"cost": cost, "cost_per_hr": per_hr, "deduction": ded, "before": before, "after": after}
    return out


@router.post("/margin-calc/calculate")
def margin_calc(body: MarginBody, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmOfficeStaffNotes.CalculateMarginN, the VBA arithmetic as written (RoundToLarger = half away from zero; the per diem
    per hour is added and subtracted in the numerator, so it only changes the denominator; a zero divisor is VBA error 11)."""
    from ..access_reports import round_to_larger as rtl

    b = body
    nz = lambda v: v or 0  # noqa: E731
    f = 1 + nz(b.WccTracking) / 100
    out: dict = {}
    try:
        vac = None if b.PayRate is None or b.HrsVac is None else rtl((b.PayRate * f * b.HrsVac) / 2000, 2)
        out["Vacation"] = vac
        out["WorkHoursFor1HourVacation"] = None if vac is None else rtl((nz(b.PayRate) * f) / vac, 2)
        partial = nz(b.Travel) + nz(b.Health) + nz(vac) + nz(b.Other2) + nz(b.Schooling) + nz(b.Tools) + nz(b.Spare1) + nz(b.Spare2) + nz(b.Parking)
        wh = nz(b.WorkHours)
        sick = 0 if wh == 0 else ((nz(b.PayRate) * f) + partial + 1) / wh
        out["SickTime"] = sick
        hpd = 0
        if b.BillRateRegHr is None:
            out["Margin"] = None
        else:
            total = partial + nz(sick)
            hpd = rtl(nz(b.WeeklyPerDiem) / 40, 2)
            out["Margin"] = rtl(100 * (b.BillRateRegHr + hpd - nz(b.PayRate) * f - hpd - total) / (b.BillRateRegHr + hpd), 2)
        out["MarginDollars"] = None if b.BillRateRegHr is None else (b.BillRateRegHr + hpd) * out["Margin"] / 100
        out["MarkUp"] = None if b.BillRateRegHr is None or b.PayRate is None else rtl(b.BillRateRegHr / b.PayRate, 2)
    except ZeroDivisionError:
        return {"ok": False, "title": "CalculateMargin()", "message": "11 Division by zero", "values": out}
    return {"ok": True, "values": out}


@router.get("/shortcuts")
def shortcuts(object_name: str = Query("frmTrackingEdit", max_length=255), db: Session = Depends(get_db),
              user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmShortcuts RecordSource: SELECT tblShortcuts.* WHERE ObjectName = GetObjectName() ORDER BY ShortcutSort."""
    S = m.Shortcut
    return [{"ShortcutID": s.ShortcutID, "ObjectName": s.ObjectName, "ShortcutObjectName": s.ShortcutObjectName,
             "ShortcutObjectTitle": s.ShortcutObjectTitle, "ShortcutType": s.ShortcutType, "ShortcutViewType": s.ShortcutViewType,
             "ShortcutSort": s.ShortcutSort}
            for s in db.execute(select(S).where(S.ObjectName == object_name).order_by(S.ShortcutSort)).scalars()]


@router.get("/menus")
def tracking_menus(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The five menu combos' RowSources: SELECT PullDownTrackingReport, PullDownTrackingReportFunction FROM
    tblPullDownTrackingReports WHERE Active = True AND MenuID = n ORDER BY PullDownTrackingReportSort, PullDownTrackingReport
    (cboSearch also excludes SEARCH_RESTRICTED). Row 0 is the '<...>' heading item (ItemData(0))."""
    T = m.PullDownTrackingReport
    out = {}
    for combo, mid in MENU_IDS.items():
        q = select(T).where(T.PullDownTrackingReportActive.is_(True), T.PullDownTrackingReportMenuID == mid)
        if combo == "cboSearch":
            # ... WHERE Not In (SEARCH_RESTRICTED) UNION SELECT ... FROM (tblFeature INNER JOIN tblPullDownTrackingReports ON
            # ControlName = PullDownTrackingReport) INNER JOIN tblOfficeStaffPermission ... WHERE ObjectName = "Tracking <Search>"
            # AND OfficeStaffID = GetOfficeStaffID() (no FeatureActive condition in the Access UNION)
            permitted = {c for (c,) in db.execute(
                select(m.Feature.ControlName).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID)
                .where(m.Feature.ObjectName == "Tracking <Search>", m.OfficeStaffPermission.OfficeStaffID == user.OfficeStaffID)).all()}
            q = q.where(T.PullDownTrackingReport.not_in([x for x in SEARCH_RESTRICTED if x not in permitted]))
        rows = db.execute(q.order_by(T.PullDownTrackingReportSort, T.PullDownTrackingReport)).scalars().all()
        out[combo] = [{"item": r.PullDownTrackingReport or "", "function": r.PullDownTrackingReportFunction} for r in rows]
    return out


def _customer_setup_cells(db: Session, rows: list[dict]) -> None:
    """frmCustomerSetUp: Salesman = qryCustomerSetUp_UpdateSalesman (FName & " " & LName of CustomerWeekSalesmanID); Accounts
    Receivable / Invoices / Verify Hours = "X" when the customer, or its flagship (the UNION ALL in qryCustomerContacts_*), has a
    contact with title 7 / 17 / 18; Null (shown yellow) when it has none."""
    if not rows:
        return
    ids = [r["CustomerID"] for r in rows]
    flag = {c: f for c, f in db.execute(select(m.Customer.CustomerID, m.Customer.FlagshipCustomerID).where(m.Customer.CustomerID.in_(ids))).all()}
    owners = set(ids) | {f for f in flag.values() if f}
    titles: dict[int, set] = {}
    for cid, tid in db.execute(select(m.CustomerContact.CustomerID, m.CustomerContact.CustomerContactTitleID).where(
            m.CustomerContact.CustomerID.in_(owners), m.CustomerContact.CustomerContactTitleID.in_([7, 17, 18]))).all():
        titles.setdefault(cid, set()).add(tid)
    sm = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    for r in rows:
        have = titles.get(r["CustomerID"], set()) | titles.get(flag.get(r["CustomerID"]) or -1, set())
        s = sm.get(r["SalesmanID"])
        r["Salesman"] = f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}" if s else None
        r["AccountsReceivable"] = "X" if 7 in have else None
        r["Invoices"] = "X" if 17 in have else None
        r["VerifyHours"] = "X" if 18 in have else None


def first_customer_work_date(db: Session, customer_id: int) -> date | None:
    """basMcLabor.FirstCustomerWorkDate: the first week with any hours (qryTracking_CustomerIDMinOfWeekEndingDateB), then the
    earliest day of that week with hours: WeekEndingDate - k, k = 6 (Sat) .. 0 (Fri), the highest k with a day total."""
    T_ = m.Tracking
    days = ["FriHours", "ThuHours", "WedHours", "TueHours", "MonHours", "SunHours", "SatHours"]   # k = 0..6
    any_hours = None
    for dname in days:
        c = func.coalesce(getattr(T_, dname), 0) > 0
        any_hours = c if any_hours is None else (any_hours | c)
    we = db.execute(select(func.min(T_.WeekEndingDate)).where(T_.CustomerID == customer_id, any_hours)).scalar_one()
    if we is None:
        return None
    sums = db.execute(select(*[func.sum(func.coalesce(getattr(T_, dname), 0)) for dname in days]).where(
        T_.CustomerID == customer_id, T_.WeekEndingDate == we)).one()
    k = max((i for i, v in enumerate(sums) if (v or 0) > 0), default=None)
    if k is None:
        return None
    we = we if isinstance(we, date) else date.fromisoformat(str(we)[:10])
    return we - timedelta(days=k)


@router.get("/customer-menu/first-day")
def customer_setup_first_day(ids: str = Query(..., max_length=20000), db: Session = Depends(get_db),
                             user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmCustomerSetUpView cmdFillFirstDayInTracking: FirstCustomerWorkDate per row (display only, never stored)."""
    out = {}
    for x in ids.split(","):
        if x.strip().isdigit():
            out[int(x)] = first_customer_work_date(db, int(x))
    return out


@router.get("/job-app-status")
def job_app_status(week: date = Query(...), db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmTrackingJobAppStatusView / qryTrackingJobAppStatus: the week's assignments whose JobApplicationStatusDesc is "RTG - EP"
    (one row per assignment), ORDER BY first, last, middle, status, customer, job. The names come from tblEmployee /
    tblCustomer / tblProject (the tblTracking name snapshots are not on the website)."""
    we = week_ending(week)
    rows = []
    for t in db.execute(select(m.Tracking).where(m.Tracking.WeekEndingDate == we, m.Tracking.JobApplicationStatusDesc == "RTG - EP")).scalars():
        e = db.get(m.Employee, t.EmployeeID) if t.EmployeeID else None
        ts = t.AssignmentTimestamp
        rows.append({"EmFirstName": e.EmFirstName if e else None, "EmLastName": e.EmLastName if e else None, "EmMiddle": e.EmMiddle if e else None,
                     "JobApplicationStatusDesc": t.JobApplicationStatusDesc, "CustomerBusName": t.customer.CustBusName if t.customer else None,
                     "SiteName": t.project.SiteName if t.project else None, "AssignmentUserName": t.AssignmentUserName,
                     "AssignmentDate": ts.date() if ts else None})
    key = lambda v: (v is None, (v or "").lower() if isinstance(v, str) else v)  # noqa: E731
    rows.sort(key=lambda r: tuple(key(r[k]) for k in ("EmFirstName", "EmLastName", "EmMiddle", "JobApplicationStatusDesc", "CustomerBusName", "SiteName")))
    return rows


@router.get("/customer-menu")
def customer_menu(week: date = Query(...), db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdCustomerMenu_Click -> FillCustomerMenu(AssignWeek, AssignYear) + frmCustomerMenu: the week's customers (tblTracking
    INNER JOIN tblCustomerWeeks, GROUP BY customer, ORDER BY CustBusName) six to a row; per customer CustColorFlag,
    CompanyProfitMargin = IIf(Sum(InvoiceAmount)=0, Null, Sum(WccTrackingProfit)/Sum(InvoiceAmount)), AllHoursIn, the
    customer-week Contract With initials + colour, and the placeholder string; the header's All Placeholders and the
    customer-week counts of Contract With 4 and 8 (in PullDownContractWith_PayrollCoSort order).
    The office narrows the list by tblContractWithPermissions and the salesman see-customers rule; those tables are not
    mirrored, so the website shows the same customers as its This Week list."""
    we = week_ending(week)
    aw, ay = access_week_year(we)
    scope = user_scope(db, user)
    if not scope["salesmen"]:   # FillCustomerMenu: GetOfficeStaffSalesman() empty
        return {"ok": False, "title": "Customer Menu", "message": "The logged in user is not set up as a salesman and cannot view Tracking records."}
    cws = {w.CustomerID: w for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay)).scalars()}
    pcs = {p.PullDownContractWith_PayrollCoID: p for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()}
    colors = {c.PullDownColorID: c for c in db.execute(select(m.PullDownColor)).scalars()}
    cust_pc = {c: p for c, p in db.execute(select(m.Customer.CustomerID, m.Customer.CustContractWith_PayrollCoID)).all()}
    payroll_ok = lambda cid: cust_pc.get(cid) is None or cust_pc.get(cid) in scope["pcos"]  # noqa: E731 - qryContractWithPermissions
    agg: dict[int, dict] = {}
    ph: dict[int, dict] = {}
    for t in db.execute(select(m.Tracking).where(m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay)).scalars():
        if not payroll_ok(t.CustomerID):
            continue
        if t.Placeholder:   # the placeholder totals: payroll filter only (case 1 still counts other salesmen's placeholders)
            g = ph.setdefault(t.CustomerID, {})
            g[t.Grade] = g.get(t.Grade, 0) + 1
        if t.CustomerID not in cws:
            continue   # INNER JOIN tblCustomerWeeks
        a = agg.setdefault(t.CustomerID, {"inv": 0.0, "prof": 0.0})
        a["inv"] += float(t.InvoiceAmount or 0)
        a["prof"] += float(t.WccTrackingProfit or 0)
    out = []
    setup = []
    for cid, a in agg.items():
        c, w = db.get(m.Customer, cid), cws[cid]
        # case 1: own customers only - SalesmanID or ContractSalesmanID in the list (no "both Null" clause here)
        if scope["see"] == 1 and not (c is not None and (c.SalesmanID in scope["salesmen"] or c.ContractSalesmanID in scope["salesmen"])):
            continue
        if c is not None and not c.CustomerIsSetUp:
            setup.append({"CustomerID": cid, "CustBusName": c.CustBusName, "SalesmanID": w.CustomerWeekSalesmanID})
        pc = pcs.get(w.CustomerWeekContractWith_PayrollCoID)
        col = colors.get(pc.PullDownContractWith_PayrollCoColorID) if pc and pc.PullDownContractWith_PayrollCoColorID else None
        out.append({"CustomerID": cid, "CustBusName": c.CustBusName if c else None, "CustColorFlag": w.CustColorFlag,
                    "CompanyProfitMargin": None if a["inv"] == 0 else a["prof"] / a["inv"], "AllHoursIn": bool(w.AllHoursIn),
                    "PayrollCoInitials": pc.PullDownContractWith_PayrollCoInitials if pc else None,
                    "PayrollCoColor": col.PullDownColorHex if col else None, "PayrollCoFore": _fore_hex(col.PullDownColorForeColor) if col else None,
                    "Placeholders": _placeholder_text([(n, g) for g, n in ph.get(cid, {}).items()])})
    out.sort(key=lambda r: (r["CustBusName"] or "").lower())
    tot: dict = {}
    for g in ph.values():
        for grade, n in g.items():
            tot[grade] = tot.get(grade, 0) + n
    counts = []
    for pid in sorted((4, 8), key=lambda i: (pcs[i].PullDownContractWith_PayrollCoSort or 0) if i in pcs else 0):
        pc = pcs.get(pid)
        if pc is None:
            continue
        col = colors.get(pc.PullDownContractWith_PayrollCoColorID) if pc.PullDownContractWith_PayrollCoColorID else None
        counts.append({"initials": pc.PullDownContractWith_PayrollCoInitials, "back": col.PullDownColorHex if col else None,
                       "fore": _fore_hex(col.PullDownColorForeColor) if col else None,
                       "count": sum(1 for w in cws.values() if w.CustomerWeekContractWith_PayrollCoID == pid)})
    setup.sort(key=lambda r: (r["CustBusName"] or "").lower())
    _customer_setup_cells(db, setup)
    return {"ok": True, "week_ending": we,
            "show_setup": feature_permission(db, user, "frmCustomerSetupView", "Show Screen"),
            "show_job_app": feature_permission(db, user, "frmTrackingJobAppStatusView", "Show Screen"), "customers": out, "all_placeholders": _placeholder_text([(n, g) for g, n in tot.items()]) or "None",
            "counts": counts, "setup": setup}


class ResetColorsBody(BaseModel):
    week: date
    pass_code: str = Field("", max_length=100)


@router.post("/customer-menu/reset-colors")
def customer_menu_reset_colors(body: ResetColorsBody, db: Session = Depends(get_db),
                               user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmCustomerMenu.cmdResetCustomerColors_Click (after PassCode and the "Reset Customer Colors?" confirm):
    UPDATE tblCustomerWeeks SET CustColorFlag = Null WHERE AssignWeek = <wk> AND AssignYear = <yr>."""
    code = settings.refresh_pass_code or ("demo" if settings.is_demo else None)
    if code is None or body.pass_code != code:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The pass code entered was not correct.")
    we = week_ending(body.week)
    _refuse_locked(we)
    aw, ay = access_week_year(we)
    n = 0
    for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay)).scalars():
        if w.CustColorFlag is not None:
            w.CustColorFlag = None
            n += 1
    db.commit()
    audit.record(user, "customer_menu.reset_colors", "tblCustomerWeeks", None, None, {"week": str(we), "cleared": n},
                 summary=f"Reset Customer Colors ({n})")
    return {"cleared": n}


class SalesmanTextBody(BaseModel):
    salesman_ids: list[int] = Field(default_factory=list, max_length=200)   # tblTrackingEditSalesman ActionSelect = 'X'
    text: str | None = Field(None, max_length=2000)                         # txtSendAsTextSalesmen
    customer_id: int | None = None                                          # cboCustomerSelectDropDown.Column(1) in the subject


@router.post("/salesman-send-text")
def salesman_send_text(body: SalesmanTextBody, db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSendAsTextSalesmen_Click: txtSendAsTextSalesmen Null -> "Please enter a text message to send." (Send as Text
    Failed); the X salesmen with a PullDownSalesmanTextMsgAddress (by TrackingEditSalesmanID), none -> "Please select some
    salesmen using the Select column.  Each salesman must have a text address." (Text Directions Failed); each gets the
    text with subject Left(FName,1) & " " & LName & ": " & Left(customer, 7); then "Texts were sent." (Send as Text)."""
    from .. import mailer

    if not (body.text or ""):
        return {"ok": False, "title": "Send as Text Failed", "message": "Please enter a text message to send."}
    sal = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman).where(
        m.PullDownSalesman.PullDownSalesmanID.in_(body.salesman_ids))).scalars()}
    picked = [sal[i] for i in body.salesman_ids if i in sal and sal[i].PullDownSalesmanTextMsgAddress]
    if not picked:
        return {"ok": False, "title": "Text Directions Failed",
                "message": "Please select some salesmen using the Select column.  Each salesman must have a text address."}
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    c = db.get(m.Customer, body.customer_id) if body.customer_id else None
    cust7 = ((c.CustBusName if c else "") or "")[:7]
    for s in picked:
        subject = f"{(s.PullDownSalesmanFName or '')[:1]} {s.PullDownSalesmanLName or ''}: {cust7}"
        try:
            mailer.send([s.PullDownSalesmanTextMsgAddress], subject, body.text)
        except Exception:  # noqa: BLE001 - SendOutlookMessage's result is not checked by the office code
            pass
    audit.record(user, "salesman.text", "tblPullDownSalesman", None, None, {"salesmen": [s.PullDownSalesmanID for s in picked]},
                 summary=f"Send as Text to {len(picked)} salesman(en)")
    return {"ok": True, "title": "Send as Text", "message": "Texts were sent."}


class VerifyOnJobBody(BaseModel):
    customer_id: int | None = None
    project_id: int | None = None                                           # cboProjectSelectDropDown
    tracking_ids: list[int] = Field(default_factory=list, max_length=500)   # tblTrackingEditHolding ActionSelect = 'X'


@router.post("/text-verify-on-job")
def text_verify_on_job(body: VerifyOnJobBody, db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdTextVerifyOnJob_Click: needs the Assigned Customer and Assigned Job; the X rows whose employee has a
    TextMsgAddress each get (no subject) 'Are u on site with ' & CustBusName & ', Job: ' & SiteName & ', ' & SiteStreet &
    ', ' & City & ', ' & State & '?' (the row's job; Null pieces are empty, like &); then "<n> Text(s) were sent."."""
    from .. import mailer

    title = "Text Verify on Job Failed"
    if body.customer_id is None or body.project_id is None:
        return {"ok": False, "title": title,
                "message": "Please select an Assigned Customer and Assigned Job before trying to text the Verify on Job message."}
    rows = [t for t in (db.get(m.Tracking, i) for i in body.tracking_ids)
            if t is not None and t.employee is not None and t.employee.TextMsgAddress and t.project is not None]
    if not rows:
        return {"ok": False, "title": title,
                "message": "Please select some employees using the Select column.  Each employee must have a text address."}
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    n = 0
    for t in rows:
        p = t.project
        c = db.get(m.Customer, p.CustomerID)
        amp = lambda v: "" if v is None else str(v)  # noqa: E731 - the Access & operator
        text = (f"Are u on site with {amp(c.CustBusName if c else None)}, Job: {amp(p.SiteName)}, {amp(p.SiteStreet)}, "
                f"{amp(p.SiteCity)}, {amp(p.SiteState)}?")
        try:
            mailer.send([t.employee.TextMsgAddress], "", text)
        except Exception:  # noqa: BLE001 - the office counts every row it attempts
            pass
        n += 1
    audit.record(user, "tracking.text_verify_on_job", "tblTracking", None, None, {"rows": [t.TrackingID for t in rows]},
                 summary=f"Text Verify on Job ({n})")
    return {"ok": True, "title": "Text Verify on Job", "message": f"{n} Text(s) were sent."}


class TextDirSalesmenBody(BaseModel):
    customer_id: int | None = None
    project_id: int | None = None                                           # cboProjectSelectDropDown
    salesman_ids: list[int] = Field(default_factory=list, max_length=200)   # tblTrackingEditSalesman ActionSelect = 'X'
    tracking_ids: list[int] = Field(default_factory=list, max_length=500)   # the holding rows, in sheet order


def _directions_text(db: Session, tracking_ids: list[int]) -> str | None:
    """The 'Co Name: ... Start Time: ...' text from the FIRST holding row with an employee (cmdTextDirectionsSalesmen /
    cmdTextDirectionsReferralAgencies / cmdSendDirections). None = "There are no employees assigned to this Job."."""
    first = next((t for t in (db.get(m.Tracking, i) for i in tracking_ids) if t is not None and t.EmployeeID is not None
                  and t.project is not None), None)
    if first is None:
        return None
    p = first.project
    c = db.get(m.Customer, p.CustomerID)
    f = db.get(m.CustomerForeman, p.SiteForemanID) if p.SiteForemanID else None
    amp = lambda v: "" if v is None else str(v)  # noqa: E731 - the Access & operator
    return (f"Co Name: {amp(c.CustBusName if c else None)}. Job Info: {amp(p.SiteName)}, {amp(p.SiteStreet)}, {amp(p.SiteCity)}, "
            f"{amp(p.SiteState)}{'' if p.SiteZip is None else ' ' + p.SiteZip}. Foreman Info: {amp(f.CustomerForeman if f else None)} "
            f"{amp(f.CustomerForemanPhone if f else None)}. Start Time: {amp(p.ProjStartTime)}")


@router.get("/referral-agencies")
def referral_agencies(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """qryTrackingEditReferralAgencies_Append: the active agencies with a text address (Referral Agency | Select)."""
    rows = db.execute(select(m.PullDownReferralAgency).where(m.PullDownReferralAgency.PullDownReferralAgencyActive.is_(True),
                                                             m.PullDownReferralAgency.PullDownReferralAgencyTextMsgAddress.is_not(None))
                      .order_by(m.PullDownReferralAgency.PullDownReferralAgencyID)).scalars()
    return [{"id": a.PullDownReferralAgencyID, "name": a.PullDownReferralAgency} for a in rows]


class AgencyTextBody(BaseModel):
    agency_ids: list[int] = Field(default_factory=list, max_length=200)     # tblTrackingEditReferralAgencies ActionSelect = 'X'
    text: str | None = Field(None, max_length=2000)                         # txtSendAsTextReferralAgencies (send as text)
    customer_id: int | None = None
    project_id: int | None = None                                           # text directions
    tracking_ids: list[int] = Field(default_factory=list, max_length=500)   # the holding rows (text directions)


def _agencies_with_text(db: Session, ids: list[int]) -> list:
    ag = {a.PullDownReferralAgencyID: a for a in db.execute(select(m.PullDownReferralAgency).where(
        m.PullDownReferralAgency.PullDownReferralAgencyID.in_(ids))).scalars()}
    return [ag[i] for i in sorted(ids) if i in ag and ag[i].PullDownReferralAgencyTextMsgAddress]   # ORDER BY TrackingEditReferralAgencyID


@router.post("/referral-send-text")
def referral_send_text(body: AgencyTextBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSendAsTextReferralAgencies_Click: subject PullDownReferralAgency & ": " & Left(customer, 7); "Texts were sent."."""
    from .. import mailer

    if not (body.text or ""):
        return {"ok": False, "title": "Send as Text Failed", "message": "Please enter a text message to send."}
    picked = _agencies_with_text(db, body.agency_ids)
    if not picked:
        return {"ok": False, "title": "Text Directions Failed",
                "message": "Please select some referral agencies using the Select column.  Each agency must have a text address."}
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    c = db.get(m.Customer, body.customer_id) if body.customer_id else None
    cust7 = ((c.CustBusName if c else "") or "")[:7]
    for a in picked:
        try:
            mailer.send([a.PullDownReferralAgencyTextMsgAddress], f"{a.PullDownReferralAgency or ''}: {cust7}", body.text)
        except Exception:  # noqa: BLE001 - SendOutlookMessage is not checked here
            pass
    audit.record(user, "agency.text", "tblPullDownReferralAgencies", None, None, {"agencies": [a.PullDownReferralAgencyID for a in picked]},
                 summary=f"Send as Text to {len(picked)} referral agency(ies)")
    return {"ok": True, "title": "Send as Text", "message": "Texts were sent."}


@router.post("/referral-text-directions")
def referral_text_directions(body: AgencyTextBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdTextDirectionsReferralAgencies_Click: subject PullDownReferralAgency & ": " & Left(job, 7); the first holding row's
    directions text; "Texts were sent." (Text Directions)."""
    from .. import mailer

    title = "Text Directions Failed"
    if body.customer_id is None or body.project_id is None:
        return {"ok": False, "title": title,
                "message": "Please select an Assigned Customer and Assigned Job before trying to text the Directions report."}
    picked = _agencies_with_text(db, body.agency_ids)
    if not picked:
        return {"ok": False, "title": title,
                "message": "Please select some referral agencies using the Select column.  Each agency must have a text address."}
    text = _directions_text(db, body.tracking_ids)
    if text is None:
        return {"ok": False, "title": title, "message": "There are no employees assigned to this Job."}
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    job = db.get(m.Project, body.project_id)
    job7 = ((job.SiteName if job else "") or "")[:7]
    for a in picked:
        try:
            mailer.send([a.PullDownReferralAgencyTextMsgAddress], f"{a.PullDownReferralAgency or ''}: {job7}", text)
        except Exception:  # noqa: BLE001
            pass
    audit.record(user, "agency.text_directions", "tblProject", body.project_id, None, {"agencies": [a.PullDownReferralAgencyID for a in picked]},
                 summary=f"Text Directions to {len(picked)} referral agency(ies)")
    return {"ok": True, "title": "Text Directions", "message": "Texts were sent."}


@router.post("/text-directions-salesmen")
def text_directions_salesmen(body: TextDirSalesmenBody, db: Session = Depends(get_db),
                             user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdTextDirectionsSalesmen_Click: needs the customer and job; the X salesmen with a text address; the body comes from
    the FIRST holding row with an employee: 'Co Name: ' & CustBusName & '. Job Info: ' & SiteName & ', ' & SiteStreet & ', ' &
    City & ', ' & State & IIf(SiteZip Is Null,'',' ' & SiteZip) & '. Foreman Info: ' & Foreman & ' ' & ForemanPhone &
    '. Start Time: ' & ProjStartTime; subject Left(FName,1) & " " & LName & ": " & Left(job name, 7); "Texts were sent."."""
    from .. import mailer

    title = "Text Directions Failed"
    if body.customer_id is None or body.project_id is None:
        return {"ok": False, "title": title,
                "message": "Please select an Assigned Customer and Assigned Job before trying to text the Directions report."}
    sal = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman).where(
        m.PullDownSalesman.PullDownSalesmanID.in_(body.salesman_ids))).scalars()}
    picked = [sal[i] for i in body.salesman_ids if i in sal and sal[i].PullDownSalesmanTextMsgAddress]
    if not picked:
        return {"ok": False, "title": title,
                "message": "Please select some salesmen using the Select column.  Each salesman must have an text address."}
    first = next((t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None and t.EmployeeID is not None
                  and t.project is not None), None)
    if first is None:
        return {"ok": False, "title": title, "message": "There are no employees assigned to this Job."}
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    p = first.project
    c = db.get(m.Customer, p.CustomerID)
    f = db.get(m.CustomerForeman, p.SiteForemanID) if p.SiteForemanID else None
    amp = lambda v: "" if v is None else str(v)  # noqa: E731 - the Access & operator
    text = (f"Co Name: {amp(c.CustBusName if c else None)}. Job Info: {amp(p.SiteName)}, {amp(p.SiteStreet)}, {amp(p.SiteCity)}, "
            f"{amp(p.SiteState)}{'' if p.SiteZip is None else ' ' + p.SiteZip}. Foreman Info: {amp(f.CustomerForeman if f else None)} "
            f"{amp(f.CustomerForemanPhone if f else None)}. Start Time: {amp(p.ProjStartTime)}")
    job = db.get(m.Project, body.project_id)
    job7 = ((job.SiteName if job else "") or "")[:7]
    for s in picked:
        try:
            mailer.send([s.PullDownSalesmanTextMsgAddress], f"{(s.PullDownSalesmanFName or '')[:1]} {s.PullDownSalesmanLName or ''}: {job7}", text)
        except Exception:  # noqa: BLE001 - the office does not check SendOutlookMessage here
            pass
    audit.record(user, "salesman.text_directions", "tblProject", body.project_id, None, {"salesmen": [s.PullDownSalesmanID for s in picked]},
                 summary=f"Text Directions to {len(picked)} salesman(en)")
    return {"ok": True, "title": "Text Directions", "message": "Texts were sent."}


def _job_direction_rows(db: Session, project_id: int, we, employee_id: int) -> list[dict]:
    """qryJobDirections (WHERE ProjectID = cboProjectSelectDropDown AND the week) with the report's WHERE EmployeeID = n:
    tblProject INNER JOIN tblEmployee/tblTracking, LEFT JOIN tblCustomerForeman (SiteForemanID), INNER JOIN tblCustomerWeeks,
    LEFT JOIN tblPullDownWCC, INNER JOIN tblCustomer (the job's customer), LEFT JOIN the customer-week salesman."""
    aw, ay = access_week_year(we)
    out = []
    ts = db.execute(select(m.Tracking).where(m.Tracking.ProjectID == project_id, m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay,
                                             m.Tracking.EmployeeID == employee_id).order_by(m.Tracking.TrackingID)).scalars().all()
    for t in ts:
        p, e = t.project, t.employee
        if p is None or e is None:
            continue
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == t.CustomerID, m.CustomerWeek.AssignWeek == aw,
                                                     m.CustomerWeek.AssignYear == ay)).scalars().first()
        c = db.get(m.Customer, p.CustomerID)
        if cw is None or c is None:
            continue
        f = db.get(m.CustomerForeman, p.SiteForemanID) if p.SiteForemanID else None
        s = db.get(m.PullDownSalesman, cw.CustomerWeekSalesmanID) if cw.CustomerWeekSalesmanID else None
        q = {None: "", 2: "Licensed", 3: "Helper", 4: "Helper"}
        qual = q.get(e.EmQualificationID) if e.EmQualificationID in q else None
        wdesc = p.wcc.PullDownWCCDesc if p.wcc else ""
        out.append({"ProjectID": p.ProjectID, "EmployeeID": e.EmployeeID, "AssignWeek": aw, "AssignYear": ay,
                    "CustomerBusName": t.customer.CustBusName if t.customer else None, "SiteName": p.SiteName, "SiteStreet": p.SiteStreet,
                    "SiteCity": p.SiteCity, "SiteState": p.SiteState, "SiteZip": p.SiteZip,
                    "FullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}", "EmStreet": e.EmStreet, "EmCity": e.EmCity,
                    "EmState": e.EmState, "EmZip": e.EmZip, "EmEmail": e.EmEmail, "PayRate": None if t.PayRate is None else float(t.PayRate),
                    "EmHomePhone": e.EmHomePhone, "EmMobilePhone": e.EmMobilePhone,
                    "SiteForemanName": f.CustomerForeman if f else None, "SiteForemanPhone": f.CustomerForemanPhone if f else None,
                    "ProjNote": p.ProjNote, "ProjStartTime": p.ProjStartTime,
                    "EndDate": datetime.combine(p.EndDate, datetime.min.time()) if p.EndDate else None,
                    "JobPosition": (("" if qual is None else qual) + " " + (wdesc or "")).strip(), "MailAddress": c.MailAddress,
                    "Salesman": None if cw.CustomerWeekSalesmanID is None else f"{s.PullDownSalesmanFName if s else ''} {s.PullDownSalesmanLName if s else ''}",
                    "SalesmanCell": s.PullDownSalesmanCell if s else None})
    return out


IMPORT_HOURS_COLS = ["TrackingID", "SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours", "CustomerColorCode",
                     "CustomerID", "AssignWeek", "AssignYear", "WeekEndingDate", "Status"]
DAY_COLS = ["SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours"]


class ImportHoursBody(BaseModel):
    week: date                                                  # txtAssignDate (the lock check)
    filename: str = Field(..., max_length=260)
    file_time: str | None = Field(None, max_length=40)          # FileDateTime(file), formatted by the browser (General Date)
    data_b64: str = Field(..., max_length=14_000_000)
    confirm: bool = False                                       # the "Import?" Yes


@router.post("/import-hours")
def import_hours(body: ImportHoursBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdTrackingExportImportHours_Click + basTrackingExport.TrackingExportImportHours: the uploaded workbook replaces
    <RootFolder>/00 Reports/Mobile App Reports/Tracking Hours Import.xlsx. Lock check of the shown week; TransferSpreadsheet of
    the first sheet into tblTrackingExportImportHours (unknown header = error 2391); the Status rules; the problems query; the
    "Import?" question; then day hours -> tblTracking, CustomerColorCode -> tblCustomerWeeks.CustColorFlag ('Blank' = Null),
    DoCalculationsRefresh with CalcOTRates (OTPayRate = PayRate x 1.5, BillRateOT = BillRate x the week's OT multiplier);
    "The hours were imported."."""
    import base64

    from ..xlsx_reader import XlsxError, first_sheet_rows

    def fail(title, message, **kw):
        return {"ok": False, "title": title, "message": message, **kw}

    if week_locked(body.week):
        return fail("Cannot Import", "This week is locked.  You must unlock it before importing hours.")
    try:
        sheet = first_sheet_rows(base64.b64decode(body.data_b64))
    except (XlsxError, ValueError):
        return fail("Cannot Import", f"The file {body.filename} does not exist.  Cannot import.")
    if not sheet:
        return fail("Cannot Import", "There were no hours records to import.")
    hdr = [("" if h is None else str(h)).strip() for h in sheet[0]]
    canon = {c.lower(): c for c in IMPORT_HOURS_COLS}
    for h in hdr:
        if h and h.lower() not in canon:
            return fail("TrackingExportImportHours()", f"2391 Field '{h}' doesn't exist in destination table 'tblTrackingExportImportHours.'")

    def num(v):
        if v is None or isinstance(v, bool):
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None   # TransferSpreadsheet: a type conversion failure imports Null

    rows = []
    for raw in sheet[1:]:
        rec = {c: None for c in IMPORT_HOURS_COLS}
        for h, v in zip(hdr, raw):
            if h:
                rec[canon[h.lower()]] = v
        tid = num(rec["TrackingID"])
        rec["TrackingID"] = int(tid) if tid is not None else None
        for d in DAY_COLS:
            rec[d] = num(rec[d])
        for k in ("CustomerColorCode", "Status"):   # BlankToNullAllFields
            v = rec[k]
            rec[k] = None if v is None or str(v).strip() == "" else str(v).strip()
        rows.append(rec)
    if not rows:
        return fail("Cannot Import", "There were no hours records to import.")
    tmap = {}
    for r in rows:
        if r["Status"] is None and r["TrackingID"] is None:
            r["Status"] = "Blank TrackingID (Please delete blank rows in Excel file)"
        if r["Status"] is None and r["CustomerColorCode"] is None:
            r["Status"] = "Blank CustomerColorCode"
        t = db.get(m.Tracking, r["TrackingID"]) if r["TrackingID"] is not None else None
        r["CustomerID"] = r["AssignWeek"] = r["AssignYear"] = r["WeekEndingDate"] = None
        if t is not None:
            tmap[r["TrackingID"]] = t
            r["CustomerID"], r["AssignWeek"], r["AssignYear"], r["WeekEndingDate"] = t.CustomerID, t.AssignWeek, t.AssignYear, t.WeekEndingDate
        if r["Status"] is None and r["CustomerID"] is None:
            r["Status"] = "Invalid TrackingID"
    codes: dict = {}
    for r in rows:
        if r["CustomerID"] is not None:
            codes.setdefault((r["AssignWeek"], r["AssignYear"], r["CustomerID"]), set()).add(r["CustomerColorCode"])
    for r in rows:
        if r["Status"] is None and len(codes.get((r["AssignWeek"], r["AssignYear"], r["CustomerID"]), ())) > 1:
            r["Status"] = "Multiple CustomerColorCode for the same Customer"
    problems = [r for r in rows if r["Status"] is not None]
    if problems:
        cols = ["Status", "TrackingID", *DAY_COLS, "CustomerColorCode", "CustomerID", "AssignWeek", "AssignYear", "WeekEndingDate"]
        return fail("Cannot Import - Problems", "There were some problems with import file.  When you click OK, a query will appear that "
                    "shows the problems (see the Status column).", problems=[{c: r[c] for c in cols} for r in problems], columns=cols)
    weeks = sorted({(r["WeekEndingDate"].date() if isinstance(r["WeekEndingDate"], datetime) else r["WeekEndingDate"]) for r in rows})
    if not body.confirm:
        dates = "".join(f"{d.month}/{d.day}/{d.year}\r\n" for d in weeks)
        return {"ok": True, "ask": True, "title": "Import?",
                "message": f"Using a file from {body.file_time or ''}, you are about to update the hours for {len(rows)} assignments in these "
                           f"weeks:\r\n\r\n{dates}\r\nContinue?"}
    for r in rows:                                   # qryTracking_UpdateHours_TrackingExportImportHours
        t = tmap[r["TrackingID"]]
        for d in DAY_COLS:
            setattr(t, d, r[d])
    for (aw, ay, cid), cs in codes.items():          # qryCustomerWeeks_UpdateCustColorFlag_TrackingExportImportHours
        code = next(iter(cs))
        for cw in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == cid, m.CustomerWeek.AssignWeek == aw,
                                                          m.CustomerWeek.AssignYear == ay)).scalars():
            cw.CustColorFlag = None if code == "Blank" else code
    for t in {id(t): t for t in tmap.values()}.values():   # DoCalculationsRefresh ... CalcOTRates:=True, CalcHours:=True
        t.OTPayRate = None if t.PayRate is None else float(t.PayRate) * 1.5
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == t.CustomerID, m.CustomerWeek.AssignWeek == t.AssignWeek,
                                                     m.CustomerWeek.AssignYear == t.AssignYear)).scalars().first()
        mult = cw.CustomerWeekBillRateOTMultiplier if cw else None
        t.BillRateOT = None if t.BillRate is None or mult is None else float(t.BillRate) * float(mult)
        recalc(db, t)
    db.commit()
    audit.record(user, "tracking.import_hours", "tblTracking", None, None, {"file": body.filename, "rows": len(rows),
                 "weeks": [str(w) for w in weeks]}, summary=f"Import Hours: {len(rows)} assignments")
    return {"ok": True, "title": "Import Hours", "message": "The hours were imported."}


# frmCustomerImportUpdateProcess ("Import to Update Hunter"): every field rule comes from tblCustomerImportUpdateFields, as in
# the VBA (no assumed fields). The demo holds no rows of that office table.
def _hunter_fields(db: Session) -> list[dict]:
    F = m.CustomerImportUpdateField
    return [{"id": f.CustomerImportUpdateFieldID, "desc": f.DatabaseFieldDescription, "sort": f.DatabaseFieldSort, "default": f.DefaultImportField,
             "match": bool(f.MatchField), "field": f.FieldName, "control": f.ControlName, "required": bool(f.ControlRequired), "hidden": bool(f.ControlHidden)}
            for f in db.execute(select(F).order_by(F.DatabaseFieldSort, F.DatabaseFieldDescription)).scalars()]


class XlsxBody(BaseModel):
    filename: str = Field(..., max_length=260)
    data_b64: str = Field(..., max_length=14_000_000)


@router.get("/import-hunter/meta")
def import_hunter_meta(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboHunterID: every tblPullDownSalesman, FName & " " & LName, ORDER BY FName, LName; the field catalogue."""
    S = m.PullDownSalesman
    hunters = [{"id": s.PullDownSalesmanID, "name": f"{s.PullDownSalesmanFName or ''} {s.PullDownSalesmanLName or ''}"}
               for s in db.execute(select(S).order_by(S.PullDownSalesmanFName, S.PullDownSalesmanLName)).scalars()]
    return {"hunters": hunters, "fields": _hunter_fields(db)}


@router.get("/import-hunter/template")
def import_hunter_template(user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdCreate_Click copies <RootFolder>/00 Templates/Customer Import Update Template.xlsx; that office file is not on the
    website, so the template is generated with the import's two field names."""
    from .tracking_imports import office_template
    return office_template("Customer Import Update Template.xlsx", ["Customer ID", "Company Name"])


@router.post("/import-hunter/read")
def import_hunter_read(body: XlsxBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdBrowse_Click: TransferSpreadsheet of the first worksheet into tblCustomerImportUpdateData (row 1 = field names,
    a blank header becomes F<n>); one tblCustomerImportUpdateMatchFields row per field with the DefaultImportField match."""
    import base64

    from ..xlsx_reader import XlsxError, first_sheet_rows

    try:
        sheet = first_sheet_rows(base64.b64decode(body.data_b64))
    except (XlsxError, ValueError) as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    if not sheet:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The workbook's first worksheet is empty.")
    hdr = [("" if h is None else str(h).strip()) or f"F{i + 1}" for i, h in enumerate(sheet[0])]
    rows = [dict(zip(hdr, r)) for r in sheet[1:] if any(v not in (None, "") for v in r)]
    default = {}   # DLookup("CustomerImportUpdateFieldID", "tblCustomerImportUpdateFields", "DefaultImportField='<header>'")
    for f in _hunter_fields(db):
        if f["default"] is not None:
            default.setdefault(f["default"], f["id"])
    return {"fields": hdr, "rows": rows, "match": [{"ImportField": h, "FieldID": default.get(h)} for h in hdr]}


class HunterCheckRow(BaseModel):
    CustomerImportUpdateID: int
    CustomerID: int | None = None
    CustBusName: str | None = Field(None, max_length=255)


class HunterCheckBody(BaseModel):
    rows: list[HunterCheckRow] = Field(default_factory=list, max_length=20000)


@router.post("/import-hunter/check")
def import_hunter_check(body: HunterCheckBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """BuildImportStatus: ' Repeated import Customer ID (ID:<the other row's ID>);' (trimmed), else 'Missing <field>;' for
    the required fields, else 'OK to import'; then the Check MsgBox."""
    if not body.rows:
        return {"ok": False, "title": "Check", "message": "There is no import data to check."}
    out = {}
    for r in body.rows:
        other = next((x.CustomerImportUpdateID for x in body.rows if x.CustomerID == r.CustomerID and x.CustomerImportUpdateID != r.CustomerImportUpdateID
                      and r.CustomerID is not None), None)
        st = f"Repeated import Customer ID (ID:{other});"[:255] if other is not None else ""
        if not st:
            req = [f for f in _hunter_fields(db) if f["required"]]   # WHERE ControlRequired=True
            miss = "".join(f"Missing {f['desc']}; " for f in req if getattr(r, f["field"] or "", None) is None)
            st = miss[:-1][:255] if miss else ""
        out[r.CustomerImportUpdateID] = st or "OK to import"
    bad = sum(1 for v in out.values() if v != "OK to import")
    msg = (f"There are {bad} import records that have a problem that will prevent them from being imported.  Please check the Import Status column."
           if bad else "All of the import records are ready to import.")
    return {"ok": True, "title": "Check", "message": msg, "status": out}


class HunterImportBody(BaseModel):
    customer_ids: list[int] = Field(default_factory=list, max_length=20000)
    hunter_id: int | None = None


@router.post("/import-hunter/import")
def import_hunter_import(body: HunterImportBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """qryCustomer_UpdateCustomerImportUpdate: UPDATE tblCustomerImportUpdate INNER JOIN tblCustomer SET HunterID = cboHunterID
    (Null when blank) - customer IDs that do not exist are skipped; one transaction; "The import was successful."."""
    n = 0
    for cid in dict.fromkeys(body.customer_ids):
        c = db.get(m.Customer, cid)
        if c is not None:
            c.HunterID = body.hunter_id
            n += 1
    db.commit()
    audit.record(user, "customer.import_hunter", "tblCustomer", None, None, {"customers": n, "hunter_id": body.hunter_id},
                 summary=f"Import to Update Hunter: {n} customers")
    return {"ok": True, "title": "Import", "message": "The import was successful.", "updated": n}


# frmEmployeeImportCarriersProcess ("Employee Import Carriers", S Admin cmdImportEmployeeCarriers): every field rule comes from
# tblEmployeeImportCarriersFields, as in the VBA. The demo holds no rows of that office table.
CARRIER_HOLD_TEXT = ("EmFirstName", "EmLastName", "EmMobilePhone", "ImportCarrier", "ImportTextMsgAddress")   # holding-table targets


def _carrier_fields(db: Session) -> list[dict]:
    F = m.EmployeeImportCarriersField
    return [{"id": f.EmployeeImportCarriersFieldID, "desc": f.DatabaseFieldDescription, "sort": f.DatabaseFieldSort, "default": f.DefaultImportField,
             "match": bool(f.MatchField), "field": f.FieldName, "control": f.ControlName, "required": bool(f.ControlRequired), "hidden": bool(f.ControlHidden)}
            for f in db.execute(select(F).order_by(F.DatabaseFieldSort, F.DatabaseFieldDescription)).scalars()]


@router.get("/import-carriers/meta")
def import_carriers_meta(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboEmCellCarrierID (ID, Carrier, Match / Address; ORDER BY Sort, Carrier) and the field catalogue."""
    C = m.PullDownCellCarrier
    carriers = [{"id": c.PullDownCellCarrierID, "carrier": c.PullDownCellCarrier, "match": c.PullDownCellCarrierMatch,
                 "address": c.PullDownCellCarrierAddress, "prefix_one": bool(c.PullDownCellCarrierUsePrefixOne)}
                for c in db.execute(select(C).order_by(C.PullDownCellCarrierSort, C.PullDownCellCarrier)).scalars()]
    return {"carriers": carriers, "fields": _carrier_fields(db)}


@router.get("/import-carriers/template")
def import_carriers_template(user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdCreate_Click copies <RootFolder>/00 Templates/Employee Import Carriers Template.xlsx; that office file is not on the
    website, so the template is generated with the field names of the office's tblEmployeeImportCarriersData."""
    from .tracking_imports import office_template
    return office_template("Employee Import Carriers Template.xlsx", ["Cell #", "Carrier", "Text Msg Address", "First Name", "Last Name"])


@router.post("/import-carriers/read")
def import_carriers_read(body: XlsxBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdBrowse_Click: the first worksheet into tblEmployeeImportCarriersData (row 1 = field names, blank header = F<n>); one
    match row per field with its DefaultImportField match. Blank rows inside the data are kept (the Row numbers are Excel's)."""
    import base64

    from ..xlsx_reader import XlsxError, first_sheet_rows

    try:
        sheet = first_sheet_rows(base64.b64decode(body.data_b64))
    except (XlsxError, ValueError) as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    if not sheet:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The workbook's first worksheet is empty.")
    hdr = [("" if h is None else str(h).strip()) or f"F{i + 1}" for i, h in enumerate(sheet[0])]
    body_rows = sheet[1:]
    while body_rows and not any(v not in (None, "") for v in body_rows[-1]):
        body_rows.pop()
    rows = [dict(zip(hdr, r)) for r in body_rows]
    default = {}
    for f in _carrier_fields(db):
        if f["default"] is not None:
            default.setdefault(f["default"], f["id"])
    return {"fields": hdr, "rows": rows, "match": [{"ImportField": h, "FieldID": default.get(h)} for h in hdr]}


class CarrierMatch(BaseModel):
    ImportField: str = Field(..., max_length=255)
    FieldID: int | None = None


class CarrierAnalyzeBody(BaseModel):
    rows: list[dict] = Field(default_factory=list, max_length=20000)
    match: list[CarrierMatch] = Field(default_factory=list, max_length=500)
    next_id: int = 1


def _cell_text(v) -> str | None:
    """An Excel cell into the holding table's text column, then BlankToNullAllFields (trim, '' -> Null)."""
    if v is None:
        return None
    if isinstance(v, bool):
        v = "-1" if v else "0"
    elif isinstance(v, float) and v.is_integer():
        v = str(int(v))
    s = str(v).strip()
    return s[:255] or None


@router.post("/import-carriers/analyze")
def import_carriers_analyze(body: CarrierAnalyzeBody, db: Session = Depends(get_db),
                            user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdAnalyze_Click: the match check; qryEmployeeImportCarriersMatchFields_Repeats counts the catalogue, so a repeated
    Database Field is never caught there and fails in the INSERT (3063, after the holding table was emptied); DELETE the
    holding rows, INSERT the matched columns, Row = 2, 3, ..; no rows -> its message; DELETE the rows with a blank first name;
    BlankToNull; EmployeeID by (EmMobilePhone, EmLastName, EmFirstName); for matched employees the numbers-only phone and the
    carrier by name; TextMsgAddress where the carrier has an address; HideColumns."""
    used = [x for x in body.match if x.FieldID is not None]
    if not used:
        return {"ok": False, "title": "Cannot Analyze", "message": "Please match some Import Fields with Database Fields before attempting to Analyze."}
    fields = _carrier_fields(db)
    by_id = {f["id"]: f for f in fields}
    pairs = [(x.ImportField, by_id[x.FieldID]["field"]) for x in used if x.FieldID in by_id]   # MatchFields INNER JOIN Fields
    seen = set()
    for _, fn in pairs:
        if fn in seen:
            return {"ok": False, "title": "cmdAnalyze_Click()", "message": f"3063 Duplicate output destination '{fn}'.", "rows": []}
        seen.add(fn)
    pairs = [(i, fn) for i, fn in pairs if fn in CARRIER_HOLD_TEXT]
    hold = []
    nid = body.next_id
    for n, r in enumerate(body.rows):
        h = {"EmployeeImportCarriersID": nid, "Row": n + 2, "EmFirstName": None, "EmLastName": None, "EmMobilePhone": None,
             "ImportCarrier": None, "EmCellCarrierID": None, "ImportTextMsgAddress": None, "TextMsgAddress": None,
             "ImportStatus": None, "EmployeeID": None}
        nid += 1
        for imp, fn in pairs:
            h[fn] = _cell_text(r.get(imp))
        hold.append(h)
    if not hold:
        return {"ok": False, "title": "Cannot Analyze", "message": "There are no rows of data to import.", "rows": [], "next_id": nid}
    hold = [h for h in hold if h["EmFirstName"] is not None]

    def low(s: str) -> str:   # Jet compares text without case
        return s.lower()

    E = m.Employee
    phones = {h["EmMobilePhone"] for h in hold if h["EmMobilePhone"] is not None}
    emp = {}
    if phones:
        for e in db.execute(select(E).where(func.lower(E.EmMobilePhone).in_({low(x) for x in phones})).order_by(E.EmployeeID)).scalars():
            if e.EmLastName is not None and e.EmFirstName is not None:
                emp[(low(e.EmMobilePhone), low(e.EmLastName), low(e.EmFirstName))] = e.EmployeeID
    carriers = {low(c.PullDownCellCarrier): c for c in db.execute(select(m.PullDownCellCarrier)).scalars() if c.PullDownCellCarrier}
    for h in hold:
        if None not in (h["EmMobilePhone"], h["EmLastName"], h["EmFirstName"]):
            h["EmployeeID"] = emp.get((low(h["EmMobilePhone"]), low(h["EmLastName"]), low(h["EmFirstName"])))
        if h["EmployeeID"] is None:
            continue
        digits = h["EmMobilePhone"].replace("(", "").replace(")", "").replace(" ", "").replace("-", "")
        c = carriers.get(low(h["ImportCarrier"])) if h["ImportCarrier"] is not None else None
        if c is not None:
            h["EmCellCarrierID"] = c.PullDownCellCarrierID
            if c.PullDownCellCarrierAddress is not None:
                h["TextMsgAddress"] = ("1" if c.PullDownCellCarrierUsePrefixOne else "") + digits + "@" + c.PullDownCellCarrierAddress
    ctl = [f for f in fields if f["control"]]
    return {"ok": True, "title": "Analyze", "message": "The records from the data file have been analyzed.", "rows": hold, "next_id": nid,
            "hide_problem": not ctl, "columns": {f["control"]: f["hidden"] for f in ctl}}


class CarrierHoldRow(BaseModel):
    EmployeeImportCarriersID: int
    Row: int | None = None
    EmFirstName: str | None = Field(None, max_length=255)
    EmLastName: str | None = Field(None, max_length=255)
    EmMobilePhone: str | None = Field(None, max_length=255)
    ImportCarrier: str | None = Field(None, max_length=255)
    EmCellCarrierID: int | None = None
    ImportTextMsgAddress: str | None = Field(None, max_length=255)
    TextMsgAddress: str | None = Field(None, max_length=255)
    ImportStatus: str | None = Field(None, max_length=255)
    EmployeeID: int | None = None


class CarrierCheckBody(BaseModel):
    rows: list[CarrierHoldRow] = Field(default_factory=list, max_length=20000)
    carrier_text: str | None = Field(None, max_length=255)   # Me.cboEmCellCarrierID.Column(1) - the Valid List Values selection


@router.post("/import-carriers/check")
def import_carriers_check(body: CarrierCheckBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """BuildImportStatus: 'Missing <field>; ' for the required fields, 'Missing Carrier (Database); ', 'Missing Text Msg
    Address (Database); ' only when the form's Carriers combo has a selection other than "No Carrier" (the VBA compares the
    combo, so with nothing selected it is never added), 'No Match on Database Employee; '; else 'OK to import'."""
    if not body.rows:
        return {"ok": False, "title": "Check", "message": "There is no import data to check."}
    req = [f for f in _carrier_fields(db) if f["required"] and f["field"] in CarrierHoldRow.model_fields]
    out = {}
    for r in body.rows:
        st = "".join(f"Missing {f['desc']}; " for f in req if getattr(r, f["field"]) is None)
        if r.ImportCarrier is not None and r.EmCellCarrierID is None:
            st += "Missing Carrier (Database); "
        if r.EmMobilePhone is not None and r.ImportCarrier is not None and r.TextMsgAddress is None:
            if body.carrier_text is not None and body.carrier_text != "No Carrier":
                st += "Missing Text Msg Address (Database); "
        if r.EmFirstName is not None and r.EmLastName is not None and r.EmMobilePhone is not None and r.EmployeeID is None:
            st += "No Match on Database Employee; "
        out[r.EmployeeImportCarriersID] = st[:-1][:255] if st else "OK to import"
    bad = sum(1 for v in out.values() if v != "OK to import")
    msg = (f"There are {bad} import records that have a problem that will prevent them from being imported.  Please check the Import Status column."
           if bad else "All of the import records are ready to import.")
    return {"ok": True, "title": "Check", "message": msg, "status": out}


class CarrierImportRow(BaseModel):
    EmployeeImportCarriersID: int | None = None
    EmployeeID: int | None = None
    EmCellCarrierID: int | None = None
    TextMsgAddress: str | None = Field(None, max_length=255)


class CarrierImportBody(BaseModel):
    rows: list[CarrierImportRow] = Field(default_factory=list, max_length=20000)
    as_access: bool = False   # isolated parity tests only (settings.import_access_parity)


def carrier_safety_findings(db: Session, rows: list[CarrierImportRow]) -> list[tuple[str, list[int]]]:
    """Import Safety Check for Employee Carriers (website only): updates that would blank an employee's carrier or text
    address, and the same employee more than once (the last row would win)."""
    out = []
    no_carrier = {c.PullDownCellCarrierID for c in db.execute(select(m.PullDownCellCarrier)).scalars() if (c.PullDownCellCarrier or "").lower() == "no carrier"}
    rid = lambda r, n: r.EmployeeImportCarriersID if r.EmployeeImportCarriersID is not None else n   # noqa: E731
    hit = [rid(r, n) for n, r in enumerate(rows, 1) if r.EmployeeID is not None and r.EmCellCarrierID is None]
    if hit:
        out.append(("The update would blank the employee's cell carrier and text address (no Carrier (Database))", hit))
    hit = [rid(r, n) for n, r in enumerate(rows, 1) if r.EmployeeID is not None and r.EmCellCarrierID is not None and r.TextMsgAddress is None
           and r.EmCellCarrierID not in no_carrier]
    if hit:
        out.append(("The update would blank the employee's text address (the carrier has no text gateway address)", hit))
    seen: dict = {}
    hit = []
    for n, r in enumerate(rows, 1):
        if r.EmployeeID is not None:
            if r.EmployeeID in seen:
                hit.append(rid(r, n))
            seen.setdefault(r.EmployeeID, n)
    if hit:
        out.append(("The same employee more than once (only the last row would be kept)", hit))
    return out


@router.post("/import-carriers/import")
def import_carriers_import(body: CarrierImportBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdImport_Click ("Update"): UPDATE tblEmployee INNER JOIN the holding rows SET EmCellCarrierID, TextMsgAddress (Nulls
    overwrite); UPDATE tblEmployeeContacts SET EmployeeContactCellCarrierID, EmployeeContactTextMsgAddress WHERE
    EmployeeContactTitleID = 0 ([SAME PERSON]); one transaction; "The update was successful."."""
    from .tracking_imports import parity_mode, safety_stop
    found = carrier_safety_findings(db, body.rows)
    if found and not (body.as_access and parity_mode()):
        stop = safety_stop(found)
        stop["message"] = stop["message"].split("\n\nNothing was imported.")[0] + (
            "\n\nNothing was updated. Correct the marked rows (choose a Carrier (Database), or select a row by its row selector and press "
            "Delete), then press Check and Update again.")
        return stop
    n = nc = 0
    for r in body.rows:
        e = db.get(m.Employee, r.EmployeeID) if r.EmployeeID is not None else None
        if e is None:
            continue
        e.EmCellCarrierID, e.TextMsgAddress = r.EmCellCarrierID, r.TextMsgAddress
        n += 1
        for c in db.execute(select(m.EmployeeContact).where(m.EmployeeContact.EmployeeID == r.EmployeeID,
                                                            m.EmployeeContact.EmployeeContactTitleID == 0)).scalars():
            c.EmployeeContactCellCarrierID, c.EmployeeContactTextMsgAddress = r.EmCellCarrierID, r.TextMsgAddress
            nc += 1
    db.commit()
    audit.record(user, "employee.import_carriers", "tblEmployee", None, None, {"employees": n, "contacts": nc},
                 summary=f"Employee Import Carriers: {n} employees, {nc} contacts")
    return {"ok": True, "title": "Update", "message": "The update was successful.", "updated": n, "contacts": nc}


# basGlobal.gstrImportantNoticePath - the ImportantNotice.png image at the top of every directions e-mail (a public internet
# address, not an office file; StitchReportHTMLFiles puts <img src=...> before the exported rptJobDirections pages).
IMPORTANT_NOTICE_URL = ("http://nebula.wsimg.com/8de11a20219c038d016fa9b0e063a5c6?AccessKeyId=7B299911779CD8864E61"
                        "&disposition=0&alloworigin=1")


def _directions_email_html(db: Session, project_id: int, we, employee_id: int) -> str | None:
    """rptJobDirections for one employee, stitched like StitchReportHTMLFiles: the Important Notice image, then the report."""
    from .. import report_data as rd
    from ..access_reports import render

    rows = _job_direction_rows(db, project_id, we, employee_id)
    if not rows:
        return None
    h = render(rd.Report(rd.Report.load("rptJobDirections")), rows, title="Job Directions")
    i = h.index("<body>") + 6
    return h[:i] + f'<img src="{IMPORTANT_NOTICE_URL}" />' + h[i:]


class EmailDirSalesmenBody(BaseModel):
    week: date
    customer_id: int | None = None
    project_id: int | None = None                                           # cboProjectSelectDropDown
    salesman_ids: list[int] = Field(default_factory=list, max_length=200)   # tblTrackingEditSalesman ActionSelect = 'X'
    tracking_ids: list[int] = Field(default_factory=list, max_length=500)   # the sheet rows, in sheet order


@router.post("/email-directions-salesmen")
def email_directions_salesmen(body: EmailDirSalesmenBody, db: Session = Depends(get_db),
                              user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailDirectionsSalesmen_Click: needs the customer and job; the X salesmen with an e-mail address (by
    TrackingEditSalesmanID); the FIRST sheet row with an employee (the Employees selection is ignored); each salesman gets
    rptJobDirections for that employee (with the Important Notice image), subject Left(FName,1) & " " & LName & ": " &
    Left(customer, 7); the send result is not checked and nothing is written; then "Emails were sent."."""
    from .. import mailer

    title = "Email Directions Failed"
    if body.customer_id is None or body.project_id is None:
        return {"ok": False, "title": title,
                "message": "Please select an Assigned Customer and Assigned Job before trying to email the Directions report."}
    sal = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman).where(
        m.PullDownSalesman.PullDownSalesmanID.in_(body.salesman_ids))).scalars()}
    picked = [sal[i] for i in body.salesman_ids if i in sal and sal[i].PullDownSalesmanEmail]
    if not picked:
        return {"ok": False, "title": title,
                "message": "Please select some salesmen using the Select column.  Each salesman must have an email address."}
    first = next((t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None and t.employee is not None
                  and t.employee.EmFirstName is not None), None)
    if first is None:
        return {"ok": False, "title": title, "message": "There are no employees assigned to this Job."}
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    we = week_ending(body.week)
    html = _directions_email_html(db, body.project_id, we, first.EmployeeID)
    c = db.get(m.Customer, body.customer_id)
    cust7 = ((c.CustBusName if c else "") or "")[:7]
    for s in picked:
        subject = f"{(s.PullDownSalesmanFName or '')[:1]} {s.PullDownSalesmanLName or ''}: {cust7}"
        try:
            mailer.send([s.PullDownSalesmanEmail.strip()], subject, subject, html=html or "", sender=user.OfficeStaffEmail)
        except Exception:  # noqa: BLE001 - SendOutlookMessage's result is not checked here
            pass
    audit.record(user, "salesman.email_directions", "tblProject", body.project_id, None,
                 {"salesmen": [s.PullDownSalesmanID for s in picked], "employee": first.EmployeeID}, summary=f"Email Directions to {len(picked)} salesman(en)")
    return {"ok": True, "title": "Email Directions", "message": "Emails were sent."}


class SendDirectionsBody(BaseModel):
    week: date
    customer_id: int | None = None
    project_id: int | None = None                                           # cboProjectSelectDropDown
    tracking_ids: list[int] = Field(default_factory=list, max_length=500)   # tblTrackingEditHolding ActionSelect = 'X'


def _send_dir_rows(db: Session, body: SendDirectionsBody) -> list:
    """The X rows INNER JOIN tblEmployee (blank rows drop out), in holding order."""
    return [t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None and t.employee is not None]


@router.post("/send-directions/rates")
def send_directions_rates(body: SendDirectionsBody, db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdSendDirections_Click's checks, then frmTrackingDirectionsRates (qryTrackingDirectionsRatesHolding_Append): each X
    employee's First / Last, Pay Rate, Travel / Parking / Health Ins company cost per hour, Has Text, Has Email; OK is enabled
    only when no Pay Rate is blank and every employee has an e-mail address."""
    title = "Send Directions Failed"
    if body.customer_id is None or body.project_id is None:
        return {"ok": False, "title": title,
                "message": "Please select an Assigned Customer and Assigned Job before trying to send the Directions report."}
    if not body.tracking_ids:
        return {"ok": False, "title": title, "message": "Please select some employees using the Select column."}
    f = lambda v: None if v is None else float(v)  # noqa: E731
    rows = [{"TrackingID": t.TrackingID, "EmFirstName": t.employee.EmFirstName, "EmLastName": t.employee.EmLastName,
             "PayRate": f(t.PayRate), "CoExpTravelPerHr": f(t.CoExpTravelPerHr), "CoExpParkingPerHr": f(t.CoExpParkingPerHr),
             "CoExpHealthInsPerHr": f(t.CoExpHealthInsPerHr), "HasText": "No" if t.employee.TextMsgAddress is None else "Yes",
             "HasEmail": "No" if t.employee.EmEmail is None else "Yes"} for t in _send_dir_rows(db, body)]
    return {"ok": True, "rows": rows, "ok_enabled": all(r["PayRate"] is not None and r["HasEmail"] == "Yes" for r in rows)}


@router.post("/send-directions")
def send_directions(body: SendDirectionsBody, db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSendDirections_Click after OK in frmTrackingDirectionsRates: per X employee - rptJobDirections (Important Notice
    image) e-mailed to EmEmail (subject Left(EmFirstName,1) & " " & EmLastName & ": " & Left(CustBusName,7)) -> DirectionsSentEmail;
    the 'Co Name: ...' text to TextMsgAddress when there is one -> DirectionsSentText; always a tblEmployeeContactHistory row
    (action -50, the employee's own [SAME PERSON] contact, "Emailed [and texted] directions for <customer>: <job>. <initials>
    <date>"); then "(n) emails and (n) texts were sent."."""
    from zoneinfo import ZoneInfo

    from .. import mailer

    chk = send_directions_rates(body, db, user)
    if not chk["ok"]:
        return chk
    if not chk["ok_enabled"]:   # the OK button is disabled in frmTrackingDirectionsRates
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Some employees have no Pay Rate or no Email address.")
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    we = week_ending(body.week)
    sender = user.OfficeStaffEmail   # GetOfficeStaffEmail()
    emails = texts = 0
    for t in _send_dir_rows(db, body):
        e, p = t.employee, db.get(m.Project, body.project_id)
        c = db.get(m.Customer, p.CustomerID) if p else None
        cust = (c.CustBusName if c else None) or ""
        subject = f"{(e.EmFirstName or '')[:1]} {e.EmLastName or ''}: {cust[:7]}"
        html = _directions_email_html(db, body.project_id, we, e.EmployeeID)
        try:
            mailer.send([e.EmEmail.strip()], subject, subject, html=html or "", sender=sender)
            t.DirectionsSentEmail = True
            emails += 1
        except Exception:  # noqa: BLE001 - a failed send is not counted
            pass
        texted = False
        if e.TextMsgAddress:
            text = _directions_text(db, [t.TrackingID]) or ""
            try:
                mailer.send([e.TextMsgAddress.strip()], subject, text, sender=sender)
                t.DirectionsSentText = True
                texts += 1
                texted = True
            except Exception:  # noqa: BLE001
                pass
        d = datetime.now(ZoneInfo("America/New_York"))
        note = (("Emailed and texted directions for " if texted else "Emailed directions for ") + f"{cust}: {(p.SiteName if p else None) or ''}. "
                ) + f"{user.Initials or ''} {d.month}/{d.day}/{d.year}"
        own = db.execute(select(m.EmployeeContact.EmployeeContactID).where(m.EmployeeContact.EmployeeID == e.EmployeeID,
                                                                           m.EmployeeContact.EmployeeContactTitleID == 0)).scalars().first()
        db.add(m.EmployeeContactHistory(EmployeeID=e.EmployeeID, EmployeeContactHistoryActionTypeID=-50, EmployeeContactHistoryUserName=user.Initials,
                                        EmployeeContactHistoryTimestamp=d.replace(tzinfo=None), EmployeeContactHistoryContactID=own,
                                        EmployeeContactHistoryNote=note))
    db.commit()
    audit.record(user, "tracking.send_directions", "tblTracking", None, None, {"tracking_ids": body.tracking_ids, "emails": emails, "texts": texts},
                 summary=f"Send Directions: {emails} emails, {texts} texts")
    return {"ok": True, "title": "Send Directions", "message": f"({emails}) emails and ({texts}) texts were sent."}


@router.get("/directions", response_class=HTMLResponse, dependencies=[Depends(customer_scope_guard)])
def job_directions(project_id: int = Query(...), week: date = Query(...), employee_ids: str = Query(..., max_length=4000),
                   db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdViewDirections (one employee: the first X row, else the first sheet row with a name) / cmdPrintDirections (each X
    employee by first / last name, else the first sheet employee): DoCmd.OpenReport "rptJobDirections", , , "EmployeeID=n"
    once per employee - the website shows those reports one after another (Print = the browser's print of them)."""
    from .. import report_data as rd
    from ..access_reports import render

    we = week_ending(week)
    ids = [int(x) for x in employee_ids.split(",") if x.strip().isdigit()]
    bodies, head = [], None
    for eid in ids:
        rows = _job_direction_rows(db, project_id, we, eid)
        if not rows:
            continue
        h = render(rd.Report(rd.Report.load("rptJobDirections")), rows, title="Job Directions")
        i, j = h.index("<body>"), h.rindex("</body>")
        head = head or h[:i]
        bodies.append(h[i + 6:j])
    if not bodies:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There are no employees assigned to this Job.")
    audit.record(user, "report.view", "tblProject", project_id, None, {"report": "rptJobDirections", "employees": ids}, summary="Viewed Job Directions")
    return HTMLResponse(head + "<body>" + "".join(bodies) + "</body></html>")


def compare_weeks_rows(db: Session, we) -> list[dict]:
    """basMcLabor.FillCompareCompanyTrackingWeeks("frmTrackingEdit"): qryCompareCompanyTrackingWeeks_AppendLastTracking (the
    previous week's customers - DISTINCT tblTracking INNER JOIN tblCustomerWeeks), _UpdateThisTracking (those also in this week),
    _AppendThisTracking (this week's customers that were not in last week); then rptCompareCompanyTrackingWeeks's record
    source joins tblCustomer (CustBusName) and the customer's salesman."""
    def week_customers(d):
        aw, ay = access_week_year(d)
        cws = {w.CustomerID: w for w in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay)).scalars()}
        ids = {c for (c,) in db.execute(select(m.Tracking.CustomerID).where(m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay).distinct())}
        return {c: cws[c] for c in ids if c in cws}

    last, this = week_customers(week_ending(we - timedelta(days=7))), week_customers(we)
    rows: dict[int, dict] = {}
    for cid, w in last.items():
        rows[cid] = {"CustomerID": cid, "CustomerIDLastWeek": cid, "InvoiceNumLastWeek": w.InvoiceNum,
                     "CustomerIDThisWeek": None, "InvoiceNumThisWeek": None}
    for cid, w in this.items():
        r = rows.setdefault(cid, {"CustomerID": cid, "CustomerIDLastWeek": None, "InvoiceNumLastWeek": None})
        r["CustomerIDThisWeek"], r["InvoiceNumThisWeek"] = cid, w.InvoiceNum
    out = []
    for r in rows.values():
        c = db.get(m.Customer, r["CustomerID"])
        if c is None:
            continue   # INNER JOIN tblCustomer
        s = db.get(m.PullDownSalesman, c.SalesmanID) if c.SalesmanID else None
        r.update({"CustBusName": c.CustBusName,
                  "CustomerBusNameLastWeek": c.CustBusName if r["CustomerIDLastWeek"] else None,
                  "CustomerBusNameThisWeek": c.CustBusName if r["CustomerIDThisWeek"] else None,
                  "Salesman": f"{s.PullDownSalesmanFName if s else ''} {s.PullDownSalesmanLName if s else ''}"})
        out.append(r)
    out.sort(key=lambda r: (r["CustBusName"] or "").lower())
    return out


@router.get("/compare-weeks", response_class=HTMLResponse)
def compare_weeks(week: date = Query(...), db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboAdmin "Compare Tracking Weeks" -> CompareCompanyTrackingWeeks(): FillCompareCompanyTrackingWeeks(Me.Name) +
    RunReport("rptCompareCompanyTrackingWeeks") (print preview)."""
    from .. import report_data as rd
    from ..access_reports import render

    rows = compare_weeks_rows(db, week_ending(week))
    return HTMLResponse(render(rd.Report(rd.Report.load("rptCompareCompanyTrackingWeeks")), rows, title="Compare Company Tracking Weeks"))


@router.get("/edit-salesman-report")
def edit_salesman_report(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEditSalesmanReport (cmdEditSalesmanReport, OpenArgs "Edit Salesman Report"): qryEditSalesmanReportHolding_Append =
    every tblCustomer row with CustBusName, ContractSalesmanID, SalesmanID and [PullDownSalesmanFName] & " " &
    [PullDownSalesmanLName] AS ContractSalesmanFullName (LEFT JOIN on ContractSalesmanID); the holding form sorts by CustBusName.
    cboSalesmanID lists every salesman (FullName, ORDER BY first, last name)."""
    sal = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    rows = []
    for c in db.execute(select(m.Customer)).scalars():
        s = sal.get(c.ContractSalesmanID)
        rows.append({"key": str(c.CustomerID), "CustomerID": c.CustomerID, "CustBusName": c.CustBusName, "ContractSalesmanID": c.ContractSalesmanID,
                     "SalesmanID": c.SalesmanID,
                     "ContractSalesmanFullName": f"{s.PullDownSalesmanFName if s else ''} {s.PullDownSalesmanLName if s else ''}"})
    rows.sort(key=lambda r: (r["CustBusName"] or "").lower())
    opts = sorted(sal.values(), key=lambda s: ((s.PullDownSalesmanFName or "").lower(), (s.PullDownSalesmanLName or "").lower()))
    return {"rows": rows, "salesmen": [{"id": s.PullDownSalesmanID, "name": f"{s.PullDownSalesmanFName or ''} {s.PullDownSalesmanLName or ''}"} for s in opts]}


class CustomerSalesmanBody(BaseModel):
    salesman_id: int | None = None


@router.put("/edit-salesman-report/{customer_id}", dependencies=[Depends(customer_scope_guard)])
def edit_salesman_report_set(customer_id: int, body: CustomerSalesmanBody, db: Session = Depends(get_db),
                             user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmEditSalesmanReportHolding.cboSalesmanID_AfterUpdate: UPDATE tblCustomer SET SalesmanID = <value or Null>
    WHERE CustomerID = <row> (the Salesman "Master Control"). A business write - refused (423) where writes are not enabled."""
    c = db.get(m.Customer, customer_id) or _404()
    if body.salesman_id is not None:
        validate_references(db, m.Customer, {"SalesmanID": body.salesman_id})
    before = {"SalesmanID": c.SalesmanID}
    c.SalesmanID = body.salesman_id
    db.commit()
    audit.record(user, "customer.salesman", "tblCustomer", customer_id, before, {"SalesmanID": body.salesman_id},
                 summary="Edit Salesman Report: salesman changed")
    return {"ok": True}


def build_text_msg_address(mobile: str | None, carrier) -> str | None:
    """basMcLabor.BuildTextMsgAddress: Null when the phone or carrier is Null or the carrier has no address; else the phone's
    digits & "@" & PullDownCellCarrierAddress, with "1" in front when PullDownCellCarrierUsePrefixOne."""
    if mobile is None or carrier is None or not (carrier.PullDownCellCarrierAddress or ""):
        return None
    out = "".join(ch for ch in mobile if ch.isdigit()) + "@" + carrier.PullDownCellCarrierAddress
    return ("1" + out) if carrier.PullDownCellCarrierUsePrefixOne else out


@router.get("/ts-history/{employee_id}")
def ts_history(employee_id: int, all_weeks: bool = False, db: Session = Depends(get_db),
               user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdTSHistory_Click -> frmEmployeeTimesheethistory (OpenArgs = EmployeeID): FullName = Trim(First & ' ' & Middle) & ' ' &
    Last, TextMsgAddress, EmMobilePhone, EmSmartPhone, EmCellCarrierID; the subform = the employee's tblTracking rows LEFT JOIN
    tblEmployeeNotes ON (EmployeeID, CustomerID = EmployeeNoteCustomerID, WeekEndingDate = EmployeeNoteWeekEndingDate),
    ORDER BY WeekEndingDate DESC, CustomerBusName; fraWeeks 1 (default) = WeekEndingDate >= DateAdd("ww", -7, this Friday)."""
    from zoneinfo import ZoneInfo

    e = db.get(m.Employee, employee_id) or _404()
    carriers = db.execute(select(m.PullDownCellCarrier).order_by(m.PullDownCellCarrier.PullDownCellCarrierSort,
                                                                 m.PullDownCellCarrier.PullDownCellCarrier)).scalars().all()
    q = select(m.Tracking).where(m.Tracking.EmployeeID == employee_id)
    if not all_weeks:
        q = q.where(m.Tracking.WeekEndingDate >= week_ending(datetime.now(ZoneInfo("America/New_York")).date()) - timedelta(weeks=7))
    notes: dict = {}
    for n in db.execute(select(m.EmployeeNote).where(m.EmployeeNote.EmployeeID == employee_id)).scalars():
        if n.EmployeeNoteWeekEndingDate is not None:
            notes.setdefault((n.EmployeeNoteCustomerID, n.EmployeeNoteWeekEndingDate.date() if isinstance(n.EmployeeNoteWeekEndingDate, datetime)
                              else n.EmployeeNoteWeekEndingDate), []).append(n)
    rows = []
    for t in db.execute(q).scalars():
        cust = t.customer.CustBusName if t.customer else None
        base = {"TrackingID": t.TrackingID, "EmployeeID": t.EmployeeID, "WeekEndingDate": t.WeekEndingDate, "CustomerBusName": cust,
                "AutoTextTimestamp1": t.AutoTextTimestamp1, "AutoTextTimestamp2": t.AutoTextTimestamp2, "HoursNote": t.HoursNote,
                "HLinkTimesheetCV": t.HLinkTimesheetCV, "HLinkTimesheetColorCV": t.HLinkTimesheetColorCV}
        matches = notes.get((t.CustomerID, t.WeekEndingDate)) or [None]
        for n in matches:   # the LEFT JOIN repeats a tracking row once per matching note
            rows.append({**base, "key": f"{t.TrackingID}-{n.EmployeeNoteID if n else 0}", "EmployeeNote": n.EmployeeNote if n else None,
                         "EmployeeNoteTimestamp": n.EmployeeNoteTimestamp if n else None})
    rows.sort(key=lambda r: (r["CustomerBusName"] or "").lower())
    rows.sort(key=lambda r: r["WeekEndingDate"], reverse=True)
    full = f"{((e.EmFirstName or '') + ' ' + (e.EmMiddle or '')).strip()} {e.EmLastName or ''}"
    return {"employee": {"EmployeeID": e.EmployeeID, "FullName": full, "TextMsgAddress": e.TextMsgAddress, "EmMobilePhone": e.EmMobilePhone,
                         "EmSmartPhone": e.EmSmartPhone, "EmCellCarrierID": e.EmCellCarrierID},
            "carriers": [{"id": c.PullDownCellCarrierID, "carrier": c.PullDownCellCarrier, "address": c.PullDownCellCarrierAddress} for c in carriers],
            "rows": rows}


class TSHistoryEmployeeBody(BaseModel):
    EmMobilePhone: str | None = Field(None, max_length=30)
    EmSmartPhone: str | None = Field(None, max_length=10)
    EmCellCarrierID: int | None = None


@router.put("/ts-history/{employee_id}")
def ts_history_employee(employee_id: int, body: TSHistoryEmployeeBody, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmEmployeeTimesheethistory header edits (bound to tblEmployee): txtEmMobilePhone_AfterUpdate and
    cboEmCellCarrierID_AfterUpdate set TextMsgAddress = BuildTextMsgAddress(phone, carrier); cboEmSmartPhone Yes / No."""
    e = db.get(m.Employee, employee_id) or _404()
    data = body.model_dump(exclude_unset=True)
    before = {k: getattr(e, k) for k in data}
    for k, v in data.items():
        setattr(e, k, v)
    if "EmMobilePhone" in data or "EmCellCarrierID" in data:
        car = db.get(m.PullDownCellCarrier, e.EmCellCarrierID) if e.EmCellCarrierID else None
        e.TextMsgAddress = build_text_msg_address(e.EmMobilePhone, car)
    db.commit()
    audit.record(user, "employee.ts_history", "tblEmployee", employee_id, before, data, summary="TS History: employee phone / carrier")
    return {"TextMsgAddress": e.TextMsgAddress}


class HoursNoteBody(BaseModel):
    note: str | None = Field(None, max_length=4000)


@router.put("/ts-history/hours-note/{tracking_id}")
def ts_history_hours_note(tracking_id: int, body: HoursNoteBody, db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmEmployeeTimesheetHistoryTracking.txtHoursNote_AfterUpdate: blank -> Null, otherwise the text & " " & GetInitials &
    " " & Format(Date, "Short Date"); the record is saved."""
    from zoneinfo import ZoneInfo

    t = db.get(m.Tracking, tracking_id) or _404()
    _refuse_locked(t.WeekEndingDate)
    if body.note is None or not body.note.strip():
        t.HoursNote = None
    else:
        d = datetime.now(ZoneInfo("America/New_York")).date()
        t.HoursNote = f"{body.note} {user.Initials or ''} {d.month}/{d.day}/{d.year}"
    db.commit()
    return {"HoursNote": t.HoursNote}


@router.get("/salesmen")
def salesmen_list(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """qryTrackingEditSalesman_Append: the active salesmen, sorted by Sort, first, last name - as Access sorts: a blank Sort first
    (Postgres would put it last), text in Access order (round 71)."""
    rows = sorted(db.execute(select(m.PullDownSalesman).where(m.PullDownSalesman.PullDownSalesmanActive.is_(True))).scalars(), key=salesman_order_key)
    return [{"id": s.PullDownSalesmanID, "first": s.PullDownSalesmanFName, "name": f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}",
             "email": s.PullDownSalesmanEmail} for s in rows]


class EmailContact(BaseModel):
    email: str = Field(..., max_length=200)
    first_name: str | None = Field(None, max_length=60)


class EmailReportBody(BaseModel):
    kind: str = Field(..., pattern="^(schedule|timesheet)$")
    week: date
    customer_id: int
    contacts: list[EmailContact] = Field(default_factory=list, max_length=50)     # tblTrackingEditCustomerContacts Select
    tracking_ids: list[int] = Field(default_factory=list, max_length=300)          # tblTrackingEditHolding Select (employees)
    salesman_ids: list[int] | None = None                                          # fraCustomersSalesmen = 2
    show_rates: bool = False
    show_cell: bool = False
    show_hours: bool = False
    notes: str | None = Field(None, max_length=2000)                               # cboAdditionalNotesSchedule


@router.post("/email-report")
def email_report(body: EmailReportBody, db: Session = Depends(get_db),
                 user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailSchedule  = EmailReportToEmployeesAndCustomerContactsB("rptManpowerSchedule", ..., Null, Embed, Attach)
    cmdEmailTimesheet = EmailReportToEmployeesAndCustomerContacts("rptTimesheet", ..., [cboAdditionalNotesSchedule], False, True)
    Each selected contact gets the whole report, each selected employee (with an e-mail) the report for
    their own assignment, or each selected salesman. Schedule: the report is the message body and is
    attached, then tblCustomerWeeks.ScheduleSentTimestamp is stamped. Timesheet: the Additional Notes are
    the body and the report is attached. The attachment is the report printed to PDF (app/pdf.py), as Access's
    DoCmd.OutputTo acFormatPDF."""
    from .. import mailer
    from .. import report_data as rd
    from ..access_reports import render

    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    title = "Manpower Schedule" if body.kind == "schedule" else "Timesheet"
    we = week_ending(body.week)
    aw, ay = access_week_year(we)
    ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == body.customer_id, m.Tracking.WeekEndingDate == we)).scalars().all()
    if body.kind == "schedule" and not any(not t.Placeholder for t in ts):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "All of the assignments are for placeholders, or there are no assignments.  Cannot continue.")
    # recipients exactly as the two Access functions select them
    sends: list[tuple[str, str | None, set[int] | None]] = []   # (email, first name, employee filter)
    if body.salesman_ids is not None:
        for s in db.execute(select(m.PullDownSalesman).where(m.PullDownSalesman.PullDownSalesmanID.in_(body.salesman_ids))
                            .order_by(m.PullDownSalesman.PullDownSalesmanID)).scalars():
            if (s.PullDownSalesmanEmail or "").strip():
                sends.append((s.PullDownSalesmanEmail.strip(), s.PullDownSalesmanFName, None))
        if not sends:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select some salesmen using the Select column.  Each salesman must have an email address.")
    else:
        sends += [(c.email.strip(), c.first_name, None) for c in body.contacts if c.email.strip()]
        picked = [t for t in ts if t.TrackingID in set(body.tracking_ids)]
        for t in picked:
            e = t.employee
            if e is not None and (e.EmEmail or "").strip():
                sends.append((e.EmEmail.strip(), e.EmFirstName, {e.EmployeeID}))
        if not sends:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Please select some customer contacts using the Select column, or select some employees below using the "
                                "Select column.  Each contact and employee must have an email address.")
    report = rd.schedule_report(body.show_rates, body.show_cell) if body.kind == "schedule" else rd.timesheet_report(body.show_hours)
    rows_all = rd.holding_rows(db, ts)
    if body.kind == "schedule":
        rows_all = [r for r in rows_all if not r["Placeholder"]]
    forms = {"frmTrackingEdit!cboAdditionalNotesSchedule": body.notes or None}
    subject = f"{title} for Week Ending {we.month}/{we.day}/{we.year}"
    stem = f"{title} Week Ending {we.month}-{we.day}-{we.year}"     # strFileName (... .PDF)
    from .. import pdf
    if not pdf.available():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, pdf.MISSING)
    for email, first, emp_filter in sends:
        rows = [r for r in rows_all if emp_filter is None or r["EmployeeID"] in emp_filter]
        html = render(report, rows, forms=forms, funcs={"GetFirstName": lambda f=first: f or ""}, title=title)
        text = (body.notes or "") if body.kind == "timesheet" else ""   # strBody = Nz(EmailBody, "")
        try:
            mailer.send([email], subject, text or title, pdf.attachment(stem, html),
                        html=html if body.kind == "schedule" else None)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The e-mail service refused the message: {exc}")
    if body.kind == "schedule":
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == body.customer_id, m.CustomerWeek.AssignWeek == aw,
                                                     m.CustomerWeek.AssignYear == ay)).scalars().first()
        if cw is not None:
            cw.ScheduleSentTimestamp = datetime.now()
            db.commit()
    audit.record(user, f"{body.kind}.email", "tblCustomerWeeks", body.customer_id, None,
                 {"week": str(we), "recipients": [s[0] for s in sends], "notes": body.notes}, summary=f"{title} e-mailed to {len(sends)} recipient(s)")
    return {"sent": len(sends), "recipients": [s[0] for s in sends], "message": "Emails were sent."}


class EmailVHoursBody(BaseModel):
    week: date
    customer_id: int
    tracking_ids: list[int] = Field(default_factory=list, max_length=500)       # tblTrackingEditHolding ActionSelect = 'X'
    contacts: list[EmailContact] = Field(default_factory=list, max_length=50)   # tblTrackingEditCustomerContacts ActionSelect = 'X'
    notes: str | None = Field(None, max_length=2000)                             # cboAdditionalNotes
    due_date: date | None = None                                                 # frmDateAndTime "Verify Hours Due Date and Time"
    due_time: str | None = Field(None, max_length=20)


@router.post("/email-vhours")
def email_vhours(body: EmailVHoursBody, db: Session = Depends(get_db),
                 user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailVHours_Click: for each selected customer contact with an e-mail, rptVerifyWorkHours (SetFirstName =
    the contact's first name) over the selected employees is the HTML body and is attached as
    "Verify Work Hours m-d-yyyy.PDF"; subject "Please verify hours asap"; CC the customer's salesman
    (qryCustomer_Salesman) only when Additional Notes are entered; sent from the "Verify Work Hours Customer"
    mailbox. Then the selected rows get VerifySentUserName / VerifySentTimestamp and "Emails were sent."."""
    from .. import mailer, pdf
    from .. import report_data as rd
    from .. import sent_forms as sf
    from ..access_reports import render

    we = week_ending(body.week)
    ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == body.customer_id, m.Tracking.WeekEndingDate == we)
                    .options(selectinload(m.Tracking.employee), selectinload(m.Tracking.project),
                             selectinload(m.Tracking.customer))).scalars().all()
    wanted = set(body.tracking_ids)
    picked = [t for t in ts if t.TrackingID in wanted]
    if not picked:   # DCount(... "TrackingID Is Not Null AND ActionSelect='X'") = 0
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select some employees before trying to view the Verify Hours report.")
    contacts = [c for c in body.contacts if (c.email or "").strip()]
    if not contacts:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Please select some customer contacts using the Select column.  Each contact must have an email address.")
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    if not pdf.available():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, pdf.MISSING)
    mailbox, eu_full, eu_title = sf.email_user(db, "Verify Work Hours Customer")
    report = rd.verify_report()
    rows = [r for r in rd.holding_rows(db, ts) if r["TrackingID"] in wanted]
    dd = datetime.combine(body.due_date, datetime.min.time()) if body.due_date else None
    cc: list[str] = []
    if (body.notes or "").strip():   # Len(Trim(Nz(cboAdditionalNotes, ""))) > 0 -> the salesman is copied
        c = db.get(m.Customer, body.customer_id)
        s = db.get(m.PullDownSalesman, c.SalesmanID) if c is not None and c.SalesmanID else None
        if s is not None and (s.PullDownSalesmanEmail or "").strip():
            cc = [s.PullDownSalesmanEmail.strip()]
    stem = f"Verify Work Hours {we.month}-{we.day}-{we.year}"
    for k in contacts:
        funcs = {"GetFirstName": lambda f=k.first_name: f or "", "GetDATTime": lambda: body.due_time, "GetDATDate": lambda: dd,
                 "GetDATDay": lambda: dd.strftime("%A") if dd else None,
                 "GetPullDownEmailUserFullName": lambda _t: eu_full, "GetPullDownEmailUserTitle": lambda _t: eu_title}
        html = render(report, rows, forms={"frmTrackingEdit!cboAdditionalNotes": body.notes or None}, funcs=funcs, title="Verify Work Hours")
        try:
            mailer.send([k.email.strip()], "Please verify hours asap", "Please verify hours asap", pdf.attachment(stem, html),
                        html=html, sender=mailbox, cc=cc or None)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The e-mail service refused the message: {exc}")
    # UPDATE tblTrackingEditHolding SET VerifySentUserName = GetInitials(), VerifySentTimestamp = Now() WHERE ActionSelect='X'; SaveData
    initials, now_ = user.Initials or str(user.OfficeStaffID), datetime.now()
    stamped = 0
    if settings.writes_allowed:
        for t in picked:
            t.VerifySentUserName, t.VerifySentTimestamp = initials, now_
            stamped += 1
        db.commit()
    elif settings.writeback_queue:
        import json as _json

        for t in picked:
            webstore.queue_write("PUT", f"/api/tracking/{t.TrackingID}", "tblTracking", t.TrackingID,
                                 _json.dumps({"VerifySentUserName": initials}), initials)
            stamped += 1
    audit.record(user, "verify.email", "tblTracking", body.customer_id, None,
                 {"week": str(we), "recipients": [k.email for k in contacts], "cc": cc, "rows": len(picked)},
                 summary=f"Verify Hours e-mailed to {len(contacts)} contact(s)")
    return {"sent": len(contacts), "recipients": [k.email for k in contacts], "cc": cc, "stamped": stamped,
            "title": "Email V Hours", "message": "Emails were sent."}


def _future_call_rows(db: Session, salesman_ids: list[int]) -> list[dict]:
    """qryFutureCallReport: tblCustomer INNER JOIN tblPullDownSalesman ON ContractSalesmanID, FutureCall <= Date(),
    ORDER BY salesman first / last name, FutureCall; the report's WHERE is SalesmanID In (...) (tblCustomer.SalesmanID)."""
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("America/New_York")).date()
    q = (select(m.Customer, m.PullDownSalesman).join(m.PullDownSalesman, m.Customer.ContractSalesmanID == m.PullDownSalesman.PullDownSalesmanID)
         .where(m.Customer.FutureCall.is_not(None), m.Customer.FutureCall <= today, m.Customer.SalesmanID.in_(salesman_ids)))
    out = []
    for c, s in db.execute(q).all():
        out.append({"SalesmanID": c.SalesmanID, "Salesman": f"{s.PullDownSalesmanFName or ''} {s.PullDownSalesmanLName or ''}",
                    "CustBusName": c.CustBusName, "FutureCall": datetime.combine(c.FutureCall, datetime.min.time()),
                    "_k": ((s.PullDownSalesmanFName or "").lower(), (s.PullDownSalesmanLName or "").lower(), c.FutureCall)})
    out.sort(key=lambda r: r.pop("_k"))
    return out


@router.get("/future-calls", response_class=HTMLResponse)
def view_future_calls(salesman_ids: str = Query(..., max_length=2000), db: Session = Depends(get_db),
                      user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdViewFutureCalls_Click: the selected salesmen (tblTrackingEditSalesman ActionSelect='X') ->
    DoCmd.OpenReport "rptFutureCallReport", acViewPreview, , "SalesmanID In(...)"; Report_NoData: "There is no data for the report."."""
    from .. import report_data as rd
    from ..access_reports import render

    ids = [int(x) for x in salesman_ids.split(",") if x.strip().isdigit()]
    if not ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select some salesmen using the Select column.")
    rows = _future_call_rows(db, ids)
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no data for the report.")
    return HTMLResponse(render(rd.Report(rd.Report.load("rptFutureCallReport")), rows, title="Future Call Report"))


class FutureCallsBody(BaseModel):
    salesman_ids: list[int] = Field(default_factory=list, max_length=200)


@router.post("/email-future-calls")
def email_future_calls(body: FutureCallsBody, db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailFutureCalls_Click: for each selected salesman with an e-mail (by TrackingEditSalesmanID), the report for
    SalesmanID = that salesman embedded as the HTML body (OpenArgs "Email": no data = skipped silently); subject
    "F Last: Future Calls"; then "<n> emails were sent." (only the successful sends are counted)."""
    from .. import mailer
    from .. import report_data as rd
    from ..access_reports import render

    sal = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman).where(
        m.PullDownSalesman.PullDownSalesmanID.in_(body.salesman_ids))).scalars()}
    picked = [sal[i] for i in body.salesman_ids if i in sal and (sal[i].PullDownSalesmanEmail or "").strip()]
    if not picked:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Please select some salesmen using the Select column.  Each salesman must have an email address.")
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    n = 0
    for s in picked:
        rows = _future_call_rows(db, [s.PullDownSalesmanID])
        if not rows:
            continue   # Err 2501: the report was cancelled because of no data - do not e-mail
        html = render(rd.Report(rd.Report.load("rptFutureCallReport")), rows, title="Future Call Report")
        subject = f"{(s.PullDownSalesmanFName or '')[:1]} {s.PullDownSalesmanLName or ''}: Future Calls"
        try:
            mailer.send([s.PullDownSalesmanEmail.strip()], subject, subject, html=html)
            n += 1
        except Exception:  # noqa: BLE001 - SendOutlookMessage returned False: not counted
            pass
    audit.record(user, "future_calls.email", "tblCustomer", None, None, {"salesmen": [s.PullDownSalesmanID for s in picked], "sent": n},
                 summary=f"Future Calls e-mailed to {n} salesman(en)")
    return {"sent": n, "title": "Email Future Calls", "message": f"{n} emails were sent."}


class CustomerWeekReadyBody(BaseModel):
    week: date
    customer_id: int
    ready: bool
    project_id: int | None = None   # the job chosen in cboProjectSelectDropDown (the holding rows follow it)


@router.post("/customer-week/ready")
def customer_week_ready(body: CustomerWeekReadyBody, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingEditCustomerWeeks.chkReadyToInvoice:
    BeforeUpdate (checking only): DCount("*", "tblTrackingEditHolding", "EmployeeID Is Not Null And BillRate Is Null") > 0 ->
      "There are n assignments that do not have a Bill Rate.  Please provide those with a Bill Rate before setting
      Ready to Invoice." / "Missing Bill Rate", undo.
    AfterUpdate (check and uncheck): ReadyToInvoiceUserName = GetInitials, ReadyToInvoiceTimestamp = Now(), save.
    No Invoice Sent guard; the subform is not made read-only by ControlsReadOnly (locked week / read-only customer)."""
    we = week_ending(body.week)
    aw, ay = access_week_year(we)
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == body.customer_id, m.CustomerWeek.AssignWeek == aw,
                                                 m.CustomerWeek.AssignYear == ay)).scalars().first()
    if cw is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no customer week record.")
    if body.ready:
        q = select(func.count()).select_from(m.Tracking).where(
            m.Tracking.CustomerID == body.customer_id, m.Tracking.WeekEndingDate == we, m.Tracking.EmployeeID.is_not(None),
            m.Tracking.BillRate.is_(None))
        if body.project_id is not None:
            q = q.where(m.Tracking.ProjectID == body.project_id)
        n = db.execute(q).scalar_one()
        if n > 0:
            return {"ok": False, "title": "Missing Bill Rate",
                    "message": f"There are {n} assignments that do not have a Bill Rate.  Please provide those with a Bill Rate before setting Ready to Invoice."}
    before = {"ReadyToInvoice": cw.ReadyToInvoice}
    cw.ReadyToInvoice = body.ready
    cw.ReadyToInvoiceUserName = user.Initials or str(user.OfficeStaffID)
    cw.ReadyToInvoiceTimestamp = datetime.now().replace(microsecond=0)
    db.commit()
    audit.record(user, "customer_week.ready", "tblCustomerWeeks", cw.CustomerWeekID, before, {"ReadyToInvoice": body.ready},
                 summary=f"Ready to Invoice {'set' if body.ready else 'cleared'}")
    return {"ok": True, "ready_user": cw.ReadyToInvoiceUserName, "ready_ts": cw.ReadyToInvoiceTimestamp}


def health_ins_alarm(db: Session) -> bool | None:
    """Form_Load: DCount("EmployeeID", "qryEmployeeHealthInsuranceAlarm") = 0 -> lblHealthIns black / normal, else red / bold.
    qryEmployeeHealthInsuranceAlarm = employees with HealthInsuranceTurnOffAlarm = False whose newest health-insurance date
    (qryEmployeeHealthInsurance_EmployeeIDMaxDate: Max(EmployeeHealthInsuranceDate) over rows with Cost > 0 Or CostEmployee > 0)
    is later than tblEmployee.MaxWeekEndingDate.
    Real data: the health table is never on the website. The office export runs that very Access query on the office PC and
    sends its COUNT (webstore.OfficeSummary); None = the office has not sent one, and the label stays in its no-alarm state."""
    H = m.EmployeeHealthInsurance
    if H is None:
        s = webstore.get_summary("health_insurance_alarm")
        return None if s is None else s["value"] > 0
    mx = (select(H.EmployeeID.label("eid"), func.max(H.EmployeeHealthInsuranceDate).label("d"))
          .where((H.EmployeeHealthInsuranceCost > 0) | (H.EmployeeHealthInsuranceCostEmployee > 0)).group_by(H.EmployeeID).subquery())
    n = db.execute(select(func.count()).select_from(m.Employee).join(mx, mx.c.eid == m.Employee.EmployeeID)
                   .where(m.Employee.HealthInsuranceTurnOffAlarm.is_(False), mx.c.d > m.Employee.MaxWeekEndingDate)).scalar_one()
    return n > 0


# tblPopulateFile (a local table of the office front end), PopulateFileTitle = 'Employee Face Sheet'
FACE_SHEET_PATH = r"<EmployeeFolder>\09 <EmployeeFullName> Employee Face Sheet.xlsx"


def face_sheet_path(folder: str | None, first: str | None, last: str | None, middle: str | None) -> str | None:
    """basMcLabor.PopulateFileReplaceEmployee: <EmployeeFolder> (Null folder -> Null) and <EmployeeFullName> =
    Trim(EmFirstName & " " & EmLastName & " " & EmMiddle)."""
    if folder is None:
        return None
    full = f"{first or ''} {last or ''} {middle or ''}".strip()
    return FACE_SHEET_PATH.replace("<EmployeeFolder>", folder).replace("<EmployeeFullName>", full)


@router.get("/employee-face-sheet/{employee_id}")
def employee_face_sheet(request: Request, employee_id: int, check: bool = False, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmTrackingEditHolding.txtEmLastName_DblClick -> basMcLabor.OpenEmployeeFaceSheet:
      EmployeeFolder Null -> "The folder path has not been created.  Please use the Create Employee Folder button first."
      the file does not exist -> "An Employee Face Sheet has not been populated yet for this employee.  Please use the
        Populate Employee Face Sheet button first."  (both titled "Open Employee Face Sheet Failed")
      otherwise FollowHyperlink: the website serves the copy the office uploaded (tools/office-docs, entity employee).
    Website-only guard (not in Access): the face sheet is a personal document, so on real data it is served only where the
    site identifies individual staff (settings.face_sheets_allowed). Every opening is written to the audit log.
    check=true answers as JSON without sending the file (the page asks first, then opens)."""
    from fastapi import Response as _Resp

    title = "Open Employee Face Sheet Failed"
    e = db.get(m.Employee, employee_id) or _404()
    if settings.require_individual_identity and not _quick_search_visible(db, employee_id, payroll_scope_both(request, db, user)):   # prepared: the Employee Quick Search visibility rule
        _404()
    if e.EmployeeFolder is None:
        return {"ok": False, "title": title, "message": "The folder path has not been created.  Please use the Create Employee Folder button first."}
    if not settings.face_sheets_allowed:
        return {"ok": False, "title": title, "restricted": True,
                "message": "Employee Face Sheets are not available on this website.  They are personal documents and stay closed "
                           "until the website signs in each staff member individually.  Please open the file in the office system."}
    doc = webstore.get_document("employee", employee_id, "facesheet")
    if doc is None:
        return {"ok": False, "title": title,
                "message": "An Employee Face Sheet has not been populated yet for this employee.  Please use the Populate Employee Face Sheet button first."}
    if check:
        return {"ok": True, "filename": doc["filename"]}
    audit.record(user, "employee.face_sheet.open", "tblEmployee", employee_id, None, None, summary=f"Employee Face Sheet opened ({doc['filename']})")
    return webstore.document_response(doc)


HDR_DOCS = {"contract": ("HLinkSalesContract", "contract file", "Open Contract Failed"),
            "w9": ("HLinkW9", "W-9f file", "Open W-9 Failed"),
            "wc": ("HLinkWCxDate", "WCxDate file", "Open WC Failed"),
            "gl": ("HLinkGLxDate", "GLxDate file", "Open GL Failed")}


@router.get("/customer-document/{kind}", dependencies=[Depends(customer_scope_guard)])
def customer_document(kind: str, customer_id: int | None = None, db: Session = Depends(get_db),
                      user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdOpenContract / cmdOpenW9 / cmdOpenWC / cmdOpenGL: txtHLink<doc> = tblCustomer.HLink<doc><suffix> of the flagship
    (or the customer), Null for Contract With 0/2/6; Len(Nz(field)) = 0 -> "The file is missing or the Hyperlinks button
    needs to be clicked."; otherwise FollowHyperlink (the website serves the uploaded copy of that file)."""
    from fastapi import Response as _Resp

    if kind not in HDR_DOCS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown document")
    col, what, title = HDR_DOCS[kind]
    if customer_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Please select an Assigned Customer before trying to open a {what}.")
    c = db.get(m.Customer, customer_id) or _404()
    hc = db.get(m.Customer, c.FlagshipCustomerID) if c.FlagshipCustomerID else c
    hc = hc or c
    value, sx = None, ""
    if (c.CustContractWith_PayrollCoID or 0) not in (0, 2, 6):
        pcx = db.get(m.PullDownContractWithPayrollCo, c.CustContractWith_PayrollCoID)
        ini = (pcx.PullDownContractWith_PayrollCoInitials or "") if pcx else ""
        sx = "" if ini in ("", "GS") else ini.replace("&", "_")
        value = getattr(hc, f"{col}{sx}", None)
    if not (value or "").strip():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The file is missing or the Hyperlinks button needs to be clicked.")
    doc = webstore.get_document("customer", hc.CustomerID, kind + (f"-{sx}" if sx else ""))
    if doc is None:   # the office file behind the link has not been uploaded to the website: Access's own wording
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The file is missing or the Hyperlinks button needs to be clicked.")
    return webstore.document_response(doc)


TIMESHEET_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".tif": "image/tiff",
                   ".tiff": "image/tiff", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                   ".xls": "application/vnd.ms-excel", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                   ".doc": "application/msword"}


class TimesheetFileBody(BaseModel):
    tracking_id: int
    field: str = Field(..., pattern="^(HLinkTimesheet|HLinkTimesheetCV)$")      # the HL / HL CV field the cursor is on
    filename: str = Field(..., min_length=1, max_length=200)
    data_b64: str = Field(..., max_length=14_000_000)


@router.post("/timesheet-file")
def timesheet_file(body: TimesheetFileBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdHLinkTimesheetBrowse_Click after its cursor checks: Access stores the path of the file chosen under
    <RootFolder>\\00 Time Sheets in the HL / HL CV field. The website cannot use an office path, so the chosen file is stored in
    the website's own protected document store (signed-in staff only) and the field holds its name. Document types and size
    are limited; the route is a business write, refused (423) wherever writes are not enabled."""
    import base64
    import os

    t = db.get(m.Tracking, body.tracking_id) or _404()
    name = os.path.basename(body.filename.replace("\\", "/"))
    ext = os.path.splitext(name)[1].lower()
    if ext not in TIMESHEET_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Timesheet files must be PDF, image, Word or Excel documents.")
    try:
        data = base64.b64decode(body.data_b64, validate=True)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file could not be read.") from e
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty.")
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Timesheet files are limited to 10 MB.")
    kind = "timesheet" if body.field == "HLinkTimesheet" else "timesheetcv"
    webstore.save_document("tracking", t.TrackingID, kind, name, TIMESHEET_TYPES[ext], data)
    before = getattr(t, body.field)
    setattr(t, body.field, name)
    db.commit()
    audit.record(user, "tracking.timesheet_file", "tblTracking", t.TrackingID, {body.field: before}, {body.field: name},
                 summary=f"Timesheet file selected ({len(data)} bytes)")
    return {"ok": True, "value": name, "size": len(data)}


@router.get("/timesheet-file/{tracking_id}/{field}")
def timesheet_file_open(request: Request, tracking_id: int, field: str, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The stored copy behind an HL / HL CV link (FollowHyperlink)."""
    from fastapi import Response as _Resp
    document_scope(request, db, user, "tracking", tracking_id)

    if field not in ("HLinkTimesheet", "HLinkTimesheetCV"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown field")
    doc = webstore.get_document("tracking", tracking_id, "timesheet" if field == "HLinkTimesheet" else "timesheetcv")
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This timesheet file is not on the website.")
    return webstore.document_response(doc)


@router.post("/customer-hyperlinks/{customer_id}", dependencies=[Depends(customer_scope_guard)])
def customer_hyperlinks(customer_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdRefreshHL_Click -> RefreshCustomerHLAll: for each contract company (AMP, GS, HDE, HSG, IPG, ISG, MLS, T&R) Access looks
    in the customer's folders on the office share and stores the first file's path in HLinkSalesContract / HLinkW9 (GS only) /
    HLinkGLxDate / HLinkWCxDate<suffix>, or Null when there is none. The website cannot read the share: it looks in its own
    document store instead (the documents the office uploaded for this customer) and stores each document's name, or Null."""
    c = db.get(m.Customer, customer_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    if not (getattr(c, "CustomerFolder", None) or "").strip():
        return {"ok": False, "title": "Refresh of Hyperlinks Failed",
                "message": "This customer does not have a Customer Folder yet.  The folder must be created on the Create/Edit Customer Records screen "
                           "before clicking Hyperlinks."}
    have = {d["kind"]: d["filename"] for d in webstore.list_documents("customer", customer_id)}
    changed = {}
    for sx in ("AMP", "", "HDE", "HSG", "IPG", "ISG", "MLS", "T_R"):
        for kind, col in (("contract", "HLinkSalesContract"), ("w9", "HLinkW9"), ("gl", "HLinkGLxDate"), ("wc", "HLinkWCxDate")):
            attr = f"{col}{sx}"
            if not hasattr(c, attr) or getattr(m.Customer, attr, None) is None:
                continue
            value = None if (kind == "w9" and sx) else have.get(kind + (f"-{sx}" if sx else ""))   # the W-9 folder exists for GS only
            if getattr(c, attr) != value:
                changed[attr] = value
                setattr(c, attr, value)
    db.commit()
    audit.record(user, "customer.hyperlinks", "tblCustomer", customer_id, None, changed, summary="Hyperlinks refreshed from the document store")
    return {"ok": True, "title": "Hyperlinks", "message": "The customer hyperlink refresh has completed.", "changed": sorted(changed)}


@router.get("/employee-menu")
def employee_menu(week: date = Query(...), db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeMenuSearch.cmdRefresh_Click ("Employee Menu"): INSERT INTO tblEmployeeMenuSearchHolding SELECT DISTINCT
    WeekEndingDate, CustomerID, EmployeeID, CustomerBusName, EmMobilePhone, EmFirstName, EmLastName, First & ' ' & Last AS
    FullName, ReferralAgencyID, EmTradeID, EmQualificationID, GradeChange, WCCDesc, CustomerID & ' ' & EmployeeID AS UniqueID
    FROM tblTracking INNER JOIN tblEmployee WHERE WeekEndingDate = #week#, then the three INNER JOIN updates
    (EmQualification, EmTrade, ReferralAgency). The customer / employee name copies on tblTracking are read from the
    profiles on the website (the Refresh copy step keeps them equal)."""
    we = week_ending(week)
    quals = {q.PullDownQualificationID: q.PullDownQualification for q in db.execute(select(m.PullDownQualification)).scalars()}
    trades = {q.PullDownTradeID: q.PullDownTrade for q in db.execute(select(m.PullDownTrade)).scalars()}
    agencies = {a.PullDownReferralAgencyID: a.PullDownReferralAgency for a in db.execute(select(m.PullDownReferralAgency)).scalars()}
    ts = db.execute(select(m.Tracking).where(m.Tracking.WeekEndingDate == we)
                    .options(selectinload(m.Tracking.employee), selectinload(m.Tracking.customer))).scalars().all()
    seen, rows = set(), []
    for t in ts:
        e, c = t.employee, t.customer
        if e is None:
            continue
        key = (t.CustomerID, t.EmployeeID, c.CustBusName if c else None, e.EmMobilePhone, e.EmFirstName, e.EmLastName,
               t.ReferralAgencyID, e.EmTradeID, e.EmQualificationID, t.GradeChange, t.WCCDesc)
        if key in seen:
            continue
        seen.add(key)
        rows.append({"key": f"{len(rows) + 1}", "EmployeeMenuSearchHoldingID": len(rows) + 1, "WeekEndingDate": we,
                     "CustomerID": t.CustomerID, "EmployeeID": t.EmployeeID, "CustBusName": key[2], "EmMobilePhone": e.EmMobilePhone,
                     "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName,
                     "FullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}",
                     "ReferralAgency": agencies.get(t.ReferralAgencyID), "EmTrade": trades.get(e.EmTradeID),
                     "EmQualification": quals.get(e.EmQualificationID), "GradeChange": t.GradeChange, "WCCDesc": t.WCCDesc,
                     "UniqueID": f"{t.CustomerID} {t.EmployeeID}"})
    # Form_Load: OrderBy "EmFirstName, EmLastName, CustBusName"
    rows.sort(key=lambda r: ((r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower(), (r["CustBusName"] or "").lower()))
    return {"week_ending": we, "rows": rows}


@router.get("/s2-list")
def s2_list(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboS2ID row source: PullDownS2ID, PullDownS2, Active/Inactive."""
    rows = db.execute(select(m.PullDownS2).order_by(m.PullDownS2.PullDownS2Sort, m.PullDownS2.PullDownS2)).scalars()
    return [{"id": r.PullDownS2ID, "s2": r.PullDownS2, "active": "Active" if r.PullDownS2Active else "Inactive"} for r in rows]


class S2Body(BaseModel):
    s2_id: int | None = None
    expected_version: str | None = None


@router.post("/{tracking_id}/s2")
def set_s2(tracking_id: int, body: S2Body, db: Session = Depends(get_db),
           user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cboS2ID_AfterUpdate: stamp the row (S2IDUserName / S2IDTimestamp), save, UPDATE tblEmployeeB S2,
    add the S2 note ('Cleared S2.' when cleared) - the page then opens frmEmployeeS2NotesEdit on it."""
    t = _load(db, tracking_id, for_update=True)
    _refuse_locked(t.WeekEndingDate)
    audit.require_version(t, body.expected_version)
    validate_references(db, m.Tracking, {"S2ID": body.s2_id})
    initials, now_ = user.Initials or str(user.OfficeStaffID), datetime.now()
    t.S2ID, t.S2IDUserName, t.S2IDTimestamp = body.s2_id, initials, now_
    e = t.employee
    if e is not None and not settings.production_shape:
        e.EmS2ID, e.EmS2IDUserName, e.EmS2IDTimestamp = body.s2_id, initials, now_
    note = m.EmployeeS2Note(EmployeeID=t.EmployeeID, EmployeeS2ID=body.s2_id, EmployeeS2Note=None if body.s2_id else "Cleared S2.",
                            EmployeeS2NoteUserName=initials, EmployeeS2NoteTimestamp=now_)
    db.add(note)
    db.commit()
    audit.record(user, "tracking.s2", "tblTracking", tracking_id, None, {"S2ID": body.s2_id, "note_id": note.EmployeeS2NoteID},
                 summary="S2 changed")
    return {"note_id": note.EmployeeS2NoteID, "employee_id": t.EmployeeID}


@router.get("/s2-notes/{employee_id}")
def s2_notes(employee_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeS2Notes record source: the employee's notes with PullDownS2, by EmployeeS2NoteID."""
    names = {r.PullDownS2ID: r.PullDownS2 for r in db.execute(select(m.PullDownS2)).scalars()}
    rows = db.execute(select(m.EmployeeS2Note).where(m.EmployeeS2Note.EmployeeID == employee_id)
                      .order_by(m.EmployeeS2Note.EmployeeS2NoteID)).scalars()
    return [{"EmployeeS2NoteID": n.EmployeeS2NoteID, "EmployeeID": n.EmployeeID, "PullDownS2": names.get(n.EmployeeS2ID),
             "EmployeeS2Note": n.EmployeeS2Note, "EmployeeS2NoteUserName": n.EmployeeS2NoteUserName,
             "EmployeeS2NoteTimestamp": n.EmployeeS2NoteTimestamp} for n in rows]


class S2NoteBody(BaseModel):
    note: str | None = Field(None, max_length=255)


@router.put("/s2-notes/note/{note_id}")
def s2_note_update(note_id: int, body: S2NoteBody, db: Session = Depends(get_db),
                   user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """txtEmployeeS2Note_AfterUpdate: blank -> Null and the user/timestamp cleared; else stamped now."""
    n = db.get(m.EmployeeS2Note, note_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    txt = body.note if body.note is not None and body.note.strip() else None
    n.EmployeeS2Note = txt
    n.EmployeeS2NoteTimestamp = datetime.now() if txt else None
    n.EmployeeS2NoteUserName = (user.Initials or str(user.OfficeStaffID)) if txt else None
    db.commit()
    return {"ok": True}


class S2DeleteBody(BaseModel):
    ids: list[int] = Field(..., min_length=1, max_length=200)


@router.post("/s2-notes/delete")
def s2_notes_delete(body: S2DeleteBody, db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmEmployeeS2NotesEdit.cmdDelete_Click: delete the selected note records (after the Yes/No prompt)."""
    n = 0
    for note in db.execute(select(m.EmployeeS2Note).where(m.EmployeeS2Note.EmployeeS2NoteID.in_(body.ids))).scalars():
        db.delete(note)
        n += 1
    db.commit()
    audit.record(user, "s2note.delete", "tblEmployeeS2Notes", None, None, {"ids": body.ids}, summary=f"{n} S2 note(s) deleted")
    return {"deleted": n}


class NewAssignmentEmployee(BaseModel):
    employee_id: int
    payroll_co_on_site_id: int | None = None


class NewAssignmentBody(BaseModel):
    week: date
    customer_id: int
    project_id: int | None = None
    start_day: int | None = Field(None, ge=1, le=7)          # fraStartDate: 1 = Sat ... 7 = Fri
    employees: list[NewAssignmentEmployee] = Field(default_factory=list, max_length=100)
    confirm_no_wcc: bool = False                               # the "No Matching WCC ... Continue anyway?" Yes
    isg_override: bool = False                                 # frmMessageBox:ISGAssignment button 3


def _check_new_assignment_customer(db: Session, customer_id: int):
    """cmdNewAssignment_Click: the customer gates before frmNewAssignment opens."""
    c = db.get(m.Customer, customer_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    if c.FutureSales:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{c.CustBusName} is in the Future Sales folder.  Please move the customer folder before making assignments.")
    if c.CustStatusID == 2:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{c.CustBusName} is set to 'InActive'.  Please talk to the owner of Mc Labor Sources, Inc. before attempting to make assignments.")
    return c


@router.get("/new-assignment/check", dependencies=[Depends(customer_scope_guard)])
def new_assignment_check(customer_id: int = Query(...), db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    c = _check_new_assignment_customer(db, customer_id)
    isg = c.CustContractWith_PayrollCoID == 8
    return {"ok": True, "isg": isg, "isg_message": (f"{c.CustBusName.upper()} is an Industrial Service Group (ISG) customer.\r\n\r\nISG is being phased out, "
                                                    f"so you may not make a new assignment to {c.CustBusName.upper()} until you have changed their contract company.") if isg else None}


def _create_customer_week(db: Session, customer_id: int, aw: int, ay: int, we: date) -> m.CustomerWeek:
    """basMcLabor.CreateCustomerWeek: next invoice number of the year ('01'.. two digits, or from SegmentNumber x 53 + 1
    for a segmented customer), the
    customer's invoicing company / salesman / multipliers, and the week's lock; CustStatusID = 1."""
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == customer_id, m.CustomerWeek.AssignWeek == aw,
                                                 m.CustomerWeek.AssignYear == ay)).scalars().first()
    c = db.get(m.Customer, customer_id)
    if cw is None:
        # qryCustomerWeeks_LastInvoiceByYear = Max(InvoiceNum) per customer + year. InvoiceNum is TEXT (nvarchar), so the
        # maximum is a text maximum, exactly as in Access ("99" > "100": a segment-1 customer repeats "100" once past 99).
        seg = int(c.SegmentNumber or 0)
        nums = [x for x in db.execute(select(m.CustomerWeek.InvoiceNum).where(m.CustomerWeek.CustomerID == customer_id,
                                                                              m.CustomerWeek.AssignYear == ay)).scalars() if x is not None]
        if not nums:
            inv = "01" if seg == 0 else str(seg * 53 + 1)
        else:
            # settings.invoice_numbering: 'access' = the office's text maximum; 'numeric' = the safe correction (real data default)
            digits = [int(x) for x in nums if str(x).strip().isdigit()]
            last = int(max(nums)) if settings.invoice_numbering == "access" or not digits else max(digits)
            inv = ("0" + str(last + 1))[-2:] if seg == 0 else str(last + 1)   # Right("0" & n + 1, 2) / CLng(n) + 1
        locked = bool(db.execute(select(m.CustomerWeek.CustomerWeekID).where(
            m.CustomerWeek.WeekEndingDate == datetime.combine(we, datetime.min.time()), m.CustomerWeek.WeekLocked.is_(True)).limit(1)).first())
        cw = m.CustomerWeek(CustomerID=customer_id, AssignWeek=aw, AssignYear=ay, InvoiceYear=ay, InvoiceNum=inv,
                            WeekEndingDate=datetime.combine(we, datetime.min.time()),
                            CustomerWeekContractWith_PayrollCoID=c.CustContractWith_PayrollCoID, CustomerWeekSalesmanID=c.SalesmanID,
                            CustomerWeekBillRateOTMultiplier=c.BillRateOTMultiplier,
                            CustomerWeekPayRateToBillRateMultiplierX1=c.PayRateToBillRateMultiplierX1,
                            CustomerWeekPayRateToBillRateMultiplierX2=c.PayRateToBillRateMultiplierX2,
                            CustomerWeekPayRateToBillRateMultiplierX3=c.PayRateToBillRateMultiplierX3, WeekLocked=locked)
        db.add(cw)
        db.flush()
    c.CustStatusID = 1
    return cw


@router.get("/assignment-candidates")
def assignment_candidates(week: date = Query(...), q: str | None = Query(None, max_length=60), db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """Employees with their payroll-company-on-site records (tblEmployeePayrollCoOnSite), not already
    assigned in the week - the selection behind Select Employees (frmEmployeeAssignmentSearch)."""
    we = week_ending(week)
    busy = set(db.execute(select(m.Tracking.EmployeeID).where(m.Tracking.WeekEndingDate == we)).scalars())
    pcos = {p.PullDownPayrollCoOnSiteID: p.PullDownPayrollCoOnSiteInitials for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    out = []
    epcs = db.execute(select(m.EmployeePayrollCoOnSite).order_by(m.EmployeePayrollCoOnSite.EmployeeID)).scalars().all()
    emps = {e.EmployeeID: e for e in db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_({x.EmployeeID for x in epcs}))).scalars()}
    for x in epcs:
        e = emps.get(x.EmployeeID)
        if e is None or e.EmployeeID in busy:
            continue
        name = f"{e.EmLastName}, {e.EmFirstName}"
        if q and q.lower() not in name.lower():
            continue
        out.append({"employee_id": e.EmployeeID, "name": name, "payroll_co_on_site_id": x.PayrollCoOnSiteID,
                    "payroll": pcos.get(x.PayrollCoOnSiteID), "city": e.EmCity, "cell": e.EmMobilePhone})
    out.sort(key=lambda r: (r["name"].lower(), r["payroll"] or ""))
    return out[:300]


@router.post("/new-assignment")
def new_assignment(body: NewAssignmentBody, db: Session = Depends(get_db),
                   user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmNewAssignment.cmdCreateJobAssignment_Click + CreateJobAssignment, step by step."""
    from .. import refresh as rf

    we = week_ending(body.week)
    _refuse_locked(we)
    c = _check_new_assignment_customer(db, body.customer_id)
    if c.CustContractWith_PayrollCoID == 8 and not body.isg_override:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cannot Assign to ISG Customer")
    # Valid()
    if body.project_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Active Job.")
    if body.start_day is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Start Date.")
    if not body.employees:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please use the Select Employees button to select some employees first.")
    p = db.get(m.Project, body.project_id)
    if p is None or p.CustomerID != body.customer_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Active Job.")
    aw, ay = access_week_year(we)
    # the WCC + State + Contract With check (asked before anything is written)
    pc_id = c.CustContractWith_PayrollCoID
    st = db.execute(select(m.PullDownState).where(m.PullDownState.PullDownState == p.SiteState)).scalars().first()
    has_wcc = bool(p.ProjectWCCID and st and db.execute(select(m.WccRate.WccRateID).where(
        m.WccRate.WCCID == p.ProjectWCCID, m.WccRate.WccContractWith_PayrollCoID == pc_id, m.WccRate.WccStateID == st.PullDownStateID,
        m.WccRate.WccRateType == "Tracking").limit(1)).first())
    if not has_wcc and not body.confirm_no_wcc:
        return {"needs_confirm": True, "title": "No Matching WCC",
                "prompt": "It appears that there is not a matching WCC + State + Contract With combination for the project and week selected.  Continue anyway?"}
    # CreateJobAssignment: "Set the CustPaymentStatusID to New (3) if this customer has never been in tracking before."
    if not db.execute(select(m.Tracking.TrackingID).where(m.Tracking.CustomerID == body.customer_id).limit(1)).first():
        c.CustPaymentStatusID = 3
        db.add(m.CustomerCustPaymentStatusNote(CustomerID=body.customer_id, CustomerCustPaymentStatusID=3, CustomerCustPaymentStatusNote=None,
                                               CustomerCustPaymentStatusNoteUserName=user.Initials,
                                               CustomerCustPaymentStatusNoteTimestamp=datetime.now()))   # CustomerCustPaymentStatusNotes_Add
    cw = _create_customer_week(db, body.customer_id, aw, ay, we)
    if not db.execute(select(m.ProjectWeek).where(m.ProjectWeek.ProjectID == p.ProjectID, m.ProjectWeek.AssignWeek == aw,
                                                  m.ProjectWeek.AssignYear == ay)).scalars().first():
        db.add(m.ProjectWeek(ProjectID=p.ProjectID, AssignWeek=aw, AssignYear=ay, WeekEndingDate=datetime.combine(we, datetime.min.time())))
    days = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]
    start = days[body.start_day - 1]
    grades = {g.PullDownGradeID: g.PullDownGrade for g in db.execute(select(m.PullDownGrade)).scalars()}
    made: list[m.Tracking] = []
    for sel in body.employees:
        e = db.get(m.Employee, sel.employee_id)
        if e is None:
            continue
        t = m.Tracking(CustomerID=body.customer_id, EmployeeID=e.EmployeeID, ProjectID=p.ProjectID, WeekEndingDate=we,
                       AssignWeek=aw, AssignYear=ay, PayrollCoOnSiteID=sel.payroll_co_on_site_id,
                       AssignmentUserName=user.Initials, AssignmentTimestamp=datetime.now())
        for k in range(body.start_day - 1):          # the days before the start day: flag 5
            setattr(t, f"{days[k]}StatusFlagID", 5)
        setattr(t, f"{start}StatusFlagID", 1)        # the start day: flag 1
        g = grades.get(e.EmGradeID)                  # qryTrackingNewAssignment_UpdateGrade: Grade = GradeChange = employee grade
        t.Grade, t.GradeChange = g, g
        db.add(t)
        made.append(t)
    db.flush()
    # qryTrackingNewAssignment_Update* = the Refresh steps over the new rows, then DoCalculations
    rf.refresh(db, customer_id=body.customer_id, aw=aw, ay=ay, scope="job", project_id=p.ProjectID, rows=made,
               recalc=lambda d, t: recalc(d, t))
    # qryEmployee_UpdateEmployeeStatus_NewAssignment: Assigned (17) when the week is this month or later, not placeholders
    assigned = _assigned_status_id(db)
    for t in made:
        if int(f"{ay}{aw:02d}") >= int(date.today().strftime("%Y%m")) and not t.Placeholder and t.employee is not None:
            t.employee.EmEmployeeStatusID = assigned
    # one alert per assignment: "<Day> mm/dd/yyyy First Middle Last at Site for Customer"
    day_date = we - timedelta(days=6 - (body.start_day - 1))
    for t in made:
        e = t.employee
        db.add(m.Alert(Alert=f"{start} {day_date:%m/%d/%Y} {e.EmFirstName} " + f"{e.EmMiddle or ''} {e.EmLastName}".strip()
                       + f" at {p.SiteName} for {c.CustBusName}", AlertTypeID=1, AlertUserName=user.Initials, AlertTimestamp=datetime.now()))
    # cmdCreateJobAssignment: IgnoreAutoWCCPerDiemRate = False -> tblPerDiemEmployees; This Week then runs UpdateNewPerDiem
    per_diem = None
    if not p.IgnoreAutoWCCPerDiemRate:
        per_diem = _update_new_per_diem(db, p, body.customer_id, we, aw, ay, [t.EmployeeID for t in made])
    # cmdCreateJobAssignment_Click: every 'X' employee pair (tblTrackingChangesEmployees), after CreateJobAssignment
    set_employee_max_fields(db, {(sel.employee_id, sel.payroll_co_on_site_id) for sel in body.employees})
    db.commit()
    audit.record(user, "tracking.new_assignment", "tblTracking", None, None,
                 {"customer_id": body.customer_id, "project_id": p.ProjectID, "week": str(we), "start": start, "ids": [t.TrackingID for t in made]},
                 summary=f"{len(made)} assignment(s) created")
    return {"created": [t.TrackingID for t in made], "message": "The assignment was created.", "invoice_num": cw.InvoiceNum,
            "per_diem_rate": per_diem}


# ------------------------------------------------------------------ txtPullDownReferralAgency (This Week's grid)
class AgencyNameBody(BaseModel):
    name: str | None = Field(None, max_length=100)


@router.put("/{tracking_id}/referral-agency-name")
def referral_agency_name(tracking_id: int, body: AgencyNameBody, db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingEditHolding.txtPullDownReferralAgency: an unlocked text box bound to
    tblPullDownReferralAgencies.PullDownReferralAgency through the record source's LEFT JOIN on ReferralAgencyID, in a
    dynaset form with AllowEdits on. Typing in it edits that agency's name - the pull-down row itself, so every assignment
    and every list using the agency shows the new name. Form_BeforeUpdate refuses rows without job information. A row
    with no Referral Agency has no agency row to edit (Access cannot add one through the join)."""
    t = _load(db, tracking_id, for_update=True)
    _refuse_locked(t.WeekEndingDate)
    if t.employee is None or not t.employee.EmLastName:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "There is no job information on this row, so you cannot save changes to this row.  "
                                                                   "Press the ESC key to clear the changes that you have made to this row.")
    if t.ReferralAgencyID is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "This assignment has no Referral Agency, so there is no agency name to change.")
    a = db.get(m.PullDownReferralAgency, t.ReferralAgencyID) or _404()
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please enter a value for Referral Agency.")
    before = a.PullDownReferralAgency
    a.PullDownReferralAgency = name
    db.commit()
    audit.record(user, "referral_agency.rename", "tblPullDownReferralAgencies", a.PullDownReferralAgencyID, {"PullDownReferralAgency": before},
                 {"PullDownReferralAgency": name}, summary=f"Referral agency renamed from This Week ({tracking_id})")
    return {"PullDownReferralAgency": name, "PullDownReferralAgencyID": a.PullDownReferralAgencyID}


# ------------------------------------------------------------------ frmEmployeeNotesEdit (the Notes column)
@router.get("/employee-notes/{employee_id}")
def employee_notes_list(employee_id: int, show_completed: bool = True, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    from .. import employee_notes as en

    e = db.get(m.Employee, employee_id) or _404()
    types = db.execute(select(m.PullDownEmployeeNoteType).order_by(m.PullDownEmployeeNoteType.PullDownEmployeeNoteTypeSort)).scalars().all()
    rts = db.execute(select(m.PullDownEmployeeReviewType).order_by(m.PullDownEmployeeReviewType.PullDownEmployeeReviewTypeSort)).scalars().all()
    custs = db.execute(select(m.Customer.CustomerID, m.Customer.CustBusName).order_by(m.Customer.CustBusName)).all()
    return {"full_name": f"{e.EmFirstName} " + f"{e.EmMiddle or ''} {e.EmLastName}".strip(),   # lblFullName
            "notes": en.notes(db, employee_id, show_completed),
            "types": [{"id": t.PullDownEmployeeNoteTypeID, "name": t.PullDownEmployeeNoteType} for t in types],
            "review_types": [{"id": r.PullDownEmployeeReviewTypeID, "name": r.PullDownEmployeeReviewType, "active": r.PullDownEmployeeReviewTypeActive}
                             for r in rts],
            "customers": [{"id": c[0], "name": c[1]} for c in custs], "open_review": en.open_scheduled_review(db, employee_id)}


class NoteBody(BaseModel):
    type_id: int | None = None
    note: str | None = Field(None, max_length=8000)
    customer_id: int | None = None
    week_ending: date | None = None
    review_type_id: int | None = None
    request: date | None = None
    schedule: date | None = None
    complete: date | None = None
    # GetCustomerAndWeekEnding: frmTrackingEditHolding passes This Week's customer and date
    calling_form: str | None = Field(None, max_length=60)
    screen_customer_id: int | None = None
    screen_week: date | None = None
    confirm_clear_review: bool = False


@router.post("/employee-notes/{employee_id}")
def employee_note_add(employee_id: int, body: NoteBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """A new row in sfrEmployeeNotes (Form_BeforeUpdate / Valid / GetCustomerAndWeekEnding)."""
    from .. import employee_notes as en

    db.get(m.Employee, employee_id) or _404()
    bad = en.valid(body.type_id, body.note, body.request, body.schedule, body.complete, body.review_type_id)
    if bad:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, bad)
    cust, wk = body.customer_id, body.week_ending
    if cust is None and wk is None:
        if body.calling_form == "frmTrackingEditHolding":
            cust, wk = body.screen_customer_id, body.screen_week
        else:
            wk = week_ending(date.today())
            cust = en.default_customer(db, employee_id, wk)
    n = en.add(db, employee_id, body.note, body.type_id, user.Initials, customer_id=cust, week_ending=wk,
               review_type_id=body.review_type_id if body.type_id == en.REVIEW else None, request=body.request, schedule=body.schedule, complete=body.complete)
    db.commit()
    return {"EmployeeNoteID": n.EmployeeNoteID}


@router.put("/employee-notes/note/{note_id}")
def employee_note_update(note_id: int, body: NoteBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """An edited row: cboEmployeeNoteTypeID_BeforeUpdate (leaving Review loses the review entries - asks first), Valid,
    then the timestamp and initials are restamped (Form_BeforeUpdate)."""
    from .. import employee_notes as en

    n = db.get(m.EmployeeNote, note_id) or _404()
    leaving_review = n.EmployeeNoteTypeID == en.REVIEW and body.type_id != en.REVIEW
    has_review = any(v is not None for v in (n.EmployeeNoteReviewTypeID, n.EmployeeNoteReviewRequestDate, n.EmployeeNoteReviewScheduleDate,
                                             n.EmployeeNoteReviewCompleteDate))
    if leaving_review and has_review and not body.confirm_clear_review:
        return {"needs_confirm": True, "title": "Change Value - Continue?", "prompt":
                "There are some Review-related entries on this row.  If you change to a different Note Type, you will lose those entries.\r\n\r\nContinue?"}
    rt, rq, sc, cp = body.review_type_id, body.request, body.schedule, body.complete
    if leaving_review:
        rt = rq = sc = cp = None
    bad = en.valid(body.type_id, body.note, rq, sc, cp, rt)
    if bad:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, bad)
    n.EmployeeNoteTypeID, n.EmployeeNote = body.type_id, (body.note if (body.note or "").strip() else None)
    n.EmployeeNoteCustomerID = body.customer_id
    n.EmployeeNoteWeekEndingDate = en._dt(body.week_ending)
    n.EmployeeNoteReviewTypeID = rt if body.type_id == en.REVIEW else None
    n.EmployeeNoteReviewRequestDate, n.EmployeeNoteReviewScheduleDate, n.EmployeeNoteReviewCompleteDate = en._dt(rq), en._dt(sc), en._dt(cp)
    n.EmployeeNoteTimestamp, n.EmployeeNoteUserName = datetime.now(), user.Initials
    db.commit()
    return {"EmployeeNoteID": n.EmployeeNoteID}


class NoteDeleteBody(BaseModel):
    ids: list[int] = Field(..., max_length=2000)


@router.post("/employee-notes/{employee_id}/delete")
def employee_notes_delete(employee_id: int, body: NoteDeleteBody, db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdDelete_Click (after 'Are you sure that you want to delete the selected records?')."""
    from .. import employee_notes as en

    if not body.ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please use your mouse to select some records.  "
                                                                   "Click on the gray bar(s) to the left of the record(s) that you wish to delete.")
    n = en.delete(db, employee_id, body.ids)
    db.commit()
    audit.record(user, "employee_notes.delete", "tblEmployeeNotes", employee_id, {"ids": body.ids}, None, summary=f"{n} note(s) deleted")
    return {"deleted": n}


class ReviewBody(BaseModel):
    action: str = Field(..., pattern="^(request|schedule|complete)$")
    when: date | None = Field(None, alias="date")        # the date dialog (DateWithoutTime)
    review_type_id: int | None = None


@router.post("/employee-notes/{employee_id}/review")
def employee_notes_review(employee_id: int, body: ReviewBody, db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdRequestAReview (frmSelectEmployeeReviewType), cmdScheduleAReview ('Schedule Date for Review'),
    cmdCompleteAReview ('Date Review was Completed')."""
    from .. import employee_notes as en

    db.get(m.Employee, employee_id) or _404()
    if body.action == "request":
        if body.review_type_id is None:
            return {"cancelled": True}
        today = date.today()
        n = en.add(db, employee_id, f"Requested a review on {en.short(today)}.", en.REVIEW, user.Initials,
                   review_type_id=body.review_type_id, request=today)
    elif body.action == "schedule":
        if body.when is None:
            return {"cancelled": True}
        n = en.add(db, employee_id, f"Scheduled a review for {en.short(body.when)}.", en.REVIEW, user.Initials, schedule=body.when)
    else:
        if body.when is None:
            return {"cancelled": True}
        n = en.complete_review(db, employee_id, body.when, user.Initials)
    db.commit()
    return {"EmployeeNoteID": n.EmployeeNoteID}


class EmNote5Body(BaseModel):
    note: str | None = Field(None, max_length=4000)


@router.put("/assigned-search/emnote5/{employee_id}")
def assigned_emnote5(request: Request, employee_id: int, body: EmNote5Body, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """txtEmNote5_AfterUpdate ("App Front Desk Note"): blank -> Null, otherwise the text + initials + Short Date,
    then SaveEmployeeNote writes tblEmployee.EmNote5."""
    from .. import employee_notes as en

    if not _quick_search_visible(db, employee_id, payroll_scope_both(request, db, user)):
        _404()                                             # prepared for the day writes are enabled: an employee outside the caller's companies looks like an unknown one
    e = db.get(m.Employee, employee_id) or _404()
    t = body.note
    if t is None or not t.strip():
        t = None
    else:
        t = f"{t} {user.Initials} {en.short(date.today())}"
    e.EmNote5 = t
    db.commit()
    return {"EmNote5": t}


class HealthNotesBody(BaseModel):
    payroll_co_on_site_id: int
    note: str | None = Field(None, max_length=4000)


@router.put("/assigned-search/health-notes/{employee_id}")
def assigned_health_notes(employee_id: int, body: HealthNotesBody, db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """txtHealthInsuranceNotes_AfterUpdate: tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteHealthInsuranceNotes for the
    employee and payroll company (every holding row of that pair shows it). Health information: demo data only - the
    column is withheld from production (config.RESTRICTED_FIELDS) until it is explicitly approved."""
    if not settings.is_demo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Health insurance notes are withheld on this site.")
    x = db.execute(select(m.EmployeePayrollCoOnSite).where(m.EmployeePayrollCoOnSite.EmployeeID == employee_id,
                                                           m.EmployeePayrollCoOnSite.PayrollCoOnSiteID == body.payroll_co_on_site_id)).scalars().first() or _404()
    x.EmployeePayrollCoOnSiteHealthInsuranceNotes = body.note if body.note else None
    db.commit()
    return {"HealthInsuranceNotes": x.EmployeePayrollCoOnSiteHealthInsuranceNotes}


# ------------------------------------------------------------------ frmEmployeeAssignmentSearch ("New Assignment")
@router.get("/employee-assignment-search")
def employee_assignment_search(status_mode: int = Query(2, ge=1, le=2), fill: str = Query("", max_length=40), db: Session = Depends(get_db),
                               user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdRefresh_Click (fraEmployeeStatus 1 = all, 2 = Office interview / Available / Assigned), plus the columns the
    Fill First Date Assigned / Fill Last Customer / Fill Total Hours Worked buttons add (fill=first,last,hours)."""
    from .. import employee_assignment_search as eas

    rows = eas.rows(db, status_mode, set(x for x in fill.split(",") if x))
    return {"rows": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]}


class AssignCheckBody(BaseModel):
    customer_id: int
    project_id: int | None = None
    keys: list[str] = Field(default_factory=list, max_length=2000)   # the rows with Assign = 'X'
    status_mode: int = 2
    fill: str = ""


@router.post("/employee-assignment-search/check")
def employee_assignment_check(body: AssignCheckBody, db: Session = Depends(get_db),
                              user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdAction_Click ("Assign") for frmNewAssignment and SetSelected's caption."""
    from .. import employee_assignment_search as eas

    rows = eas.rows(db, body.status_mode, set(x for x in body.fill.split(",") if x))
    wanted = list(body.keys)
    picked = [r for k in wanted for r in rows if r["key"] == k]
    out = eas.assign_check(db, body.customer_id, body.project_id, picked)
    out["caption"] = eas.selected_caption(db, picked)
    out["selected"] = [{"employee_id": r["EmployeeID"], "payroll_co_on_site_id": r["PayrollCoOnSiteID"]} for r in picked]
    return out


def _update_new_per_diem(db: Session, p, screen_customer_id: int, we: date, aw: int, ay: int, emp_ids: list[int]) -> float | None:
    """This Week's UpdateNewPerDiem: the per diem job's WCC rate (WccCoExpPerDiemPerHr, Tracking type, the customer
    week's Contract With and the job's state) goes to tblEmployee.CoExpSpare1PerHr of each employee and to their other
    non-expense assignments on the screen's customer this week, which are then recalculated."""
    if p.ExpenseTypeID != 1 or not p.ProjectWCCID:
        return None
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == p.CustomerID, m.CustomerWeek.AssignWeek == aw,
                                                 m.CustomerWeek.AssignYear == ay)).scalars().first()
    st = db.execute(select(m.PullDownState).where(m.PullDownState.PullDownState == p.SiteState)).scalars().first()
    rate = db.execute(select(m.WccRate.WccCoExpPerDiemPerHr).where(
        m.WccRate.WCCID == p.ProjectWCCID, m.WccRate.WccContractWith_PayrollCoID == (cw.CustomerWeekContractWith_PayrollCoID if cw else None),
        m.WccRate.WccStateID == (st.PullDownStateID if st else None), m.WccRate.WccRateType == "Tracking",
        m.WccRate.WccCoExpPerDiemPerHr.is_not(None))).scalars().first()
    if rate is None:
        return None
    for eid in emp_ids:
        db.get(m.Employee, eid).CoExpSpare1PerHr = rate
    for t in db.execute(select(m.Tracking).join(m.Project, m.Tracking.ProjectID == m.Project.ProjectID).where(
            m.Tracking.CustomerID == screen_customer_id, m.Tracking.WeekEndingDate == we, m.Tracking.EmployeeID.in_(emp_ids),
            m.Tracking.ProjectID != p.ProjectID, m.Project.ExpenseTypeID.is_(None))).scalars():
        t.CoExpSpare1PerHr = float(rate)
        recalc(db, t)
    return float(rate)


# ------------------------------------------------------------------ frmTrackingAddFutureAssignments
_FUTURE_SKIP = {"TrackingID", "WeekEndingDate", "AssignWeek", "AssignYear"} | {
    f"{d}{k}" for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri") for k in ("Hours", "StatusFlagID")}


@router.get("/future-assignments")
def future_assignments(week: date, ids: str = Query(..., max_length=4000), db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingAddFutureAssignments Form_Open (after Create Job Assignment): every new non-placeholder assignment x every
    unlocked customer week after this one (qryCustomerWeeks_Unlocked), less the weeks where the employee already has that
    payroll company and job. Empty = the form does not open."""
    we = week_ending(week)
    made = [t for t in (db.get(m.Tracking, int(x)) for x in ids.split(",") if x.strip().isdigit()) if t is not None and not t.Placeholder]
    weeks = set()
    for w, aw, ay in db.execute(select(m.CustomerWeek.WeekEndingDate, m.CustomerWeek.AssignWeek, m.CustomerWeek.AssignYear).where(
            m.CustomerWeek.WeekLocked.is_not(True))).all():
        if w is not None:
            weeks.add((w.date() if isinstance(w, datetime) else w, aw, ay))
    weeks = sorted(w for w in weeks if w[0] > we)
    out = []

    def name(t):
        e = t.employee
        return ((e.EmFirstName or "") if e else "", (e.EmLastName or "") if e else "", (e.EmMiddle or "") if e else "")

    for t in sorted(made, key=name):
        e = t.employee
        for w, aw, ay in weeks:
            if db.execute(select(m.Tracking.TrackingID).where(m.Tracking.EmployeeID == t.EmployeeID, m.Tracking.ProjectID == t.ProjectID,
                                                              m.Tracking.PayrollCoOnSiteID == t.PayrollCoOnSiteID, m.Tracking.WeekEndingDate == w)).first():
                continue
            full = None
            if e is not None:
                full = (e.EmFirstName or "") + " " + f"{e.EmMiddle or ''} {e.EmLastName or ''}".strip()
            out.append({"key": f"{t.TrackingID}|{w.isoformat()}", "TrackingID": t.TrackingID, "EmployeeID": t.EmployeeID,
                        "CustomerBusName": t.customer.CustBusName if t.customer else None, "SiteName": t.project.SiteName if t.project else None,
                        "EmFirstName": e.EmFirstName if e else None, "EmLastName": e.EmLastName if e else None,
                        "EmMiddle": e.EmMiddle if e else None, "EmFullName": full, "WeekEndingDate": w, "AssignWeek": aw, "AssignYear": ay})
    return {"rows": out}


class FuturePick(BaseModel):
    tracking_id: int
    week_ending: date


class FutureBody(BaseModel):
    picks: list[FuturePick] = Field(default_factory=list, max_length=2000)
    # the New Assignment's created rows: Access reuses that whole tblTrackingChangesEmployees pair set
    new_assignment_ids: list[int] = Field(default_factory=list, max_length=2000)


@router.post("/future-assignments")
def add_future_assignments(body: FutureBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdAddSelectedAssignments_Click: a copy of each selected new assignment in each selected week, flagged Sat = 1 and the
    other days blank (qryTracking_AppendTrackingNewAssignment), then the customer and project weeks."""
    if not body.picks:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select some assignments to add.")
    made = []
    for pk in body.picks:
        src = db.get(m.Tracking, pk.tracking_id)
        if src is None:
            continue
        we = week_ending(pk.week_ending)
        _refuse_locked(we)
        aw, ay = access_week_year(we)
        data = {c.key: getattr(src, c.key) for c in m.Tracking.__table__.columns if c.key not in _FUTURE_SKIP}
        t = m.Tracking(**data, WeekEndingDate=we, AssignWeek=aw, AssignYear=ay, SatStatusFlagID=1)
        t.AssignmentUserName, t.AssignmentTimestamp = user.Initials, datetime.now()
        db.add(t)
        db.flush()
        for k, v in data.items():          # a column default (e.g. BillRate = 0) must not replace a copied Null
            if v is None and getattr(t, k) is not None:
                setattr(t, k, None)
        made.append(t)
        _create_customer_week(db, src.CustomerID, aw, ay, we)
        if not db.execute(select(m.ProjectWeek).where(m.ProjectWeek.ProjectID == src.ProjectID, m.ProjectWeek.AssignWeek == aw,
                                                      m.ProjectWeek.AssignYear == ay)).scalars().first():
            db.add(m.ProjectWeek(ProjectID=src.ProjectID, AssignWeek=aw, AssignYear=ay, WeekEndingDate=datetime.combine(we, datetime.min.time())))
        db.flush()
    for t in made:
        recalc(db, t)
    src_ids = body.new_assignment_ids or [pk.tracking_id for pk in body.picks]
    set_employee_max_fields(db, {(e, p) for e, p in db.execute(select(m.Tracking.EmployeeID, m.Tracking.PayrollCoOnSiteID).where(
        m.Tracking.TrackingID.in_(src_ids))).all()})
    db.commit()
    audit.record(user, "tracking.future_assignments", "tblTracking", None, None, {"created": [t.TrackingID for t in made]},
                 summary=f"{len(made)} future assignments added")
    return {"message": f"{len(made)} future assignments were added.", "created": [t.TrackingID for t in made]}


# ------------------------------------------------------------------ frmTransferEmployee
@router.get("/transfer/candidates", dependencies=[Depends(customer_scope_guard)])
def transfer_candidates(week: date, customer_id: int, project_id: int, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmEmployeeAssignmentSearch opened by frmTransferEmployee (cmdSelectEmployees): the employees on This Week's
    'from' job whose status is Assigned (17), and the job's placeholder assignments."""
    we = week_ending(week)
    assigned = _assigned_status_id(db)
    out, seen = [], set()
    for t in db.execute(select(m.Tracking).where(m.Tracking.CustomerID == customer_id, m.Tracking.ProjectID == project_id,
                                                 m.Tracking.WeekEndingDate == we)).scalars():
        e = t.employee
        # WHERE EmEmployeeStatusID = 17 OR the job's placeholders (tblTrackingEditHolding.Placeholder = True)
        if e is None or (e.EmEmployeeStatusID != assigned and not t.Placeholder) or (e.EmployeeID, t.PayrollCoOnSiteID) in seen:
            continue
        seen.add((e.EmployeeID, t.PayrollCoOnSiteID))
        pc = t.payroll_co_on_site
        out.append({"EmployeeID": e.EmployeeID, "PayrollCoOnSiteID": t.PayrollCoOnSiteID, "EmFirstName": e.EmFirstName,
                    "EmLastName": e.EmLastName, "EmMiddle": e.EmMiddle, "PayrollCoOnSiteInitials": pc.PullDownPayrollCoOnSiteInitials if pc else None})
    return sorted(out, key=lambda r: (r["EmFirstName"] or "", r["EmLastName"] or ""))


@router.get("/transfer/customers")
def transfer_customers(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cboCustomerSelectDropDownTo: every customer with its Active column ("No" = InActive, refused on selection)."""
    rows = db.execute(select(m.Customer.CustomerID, m.Customer.CustBusName, m.Customer.CustStatusID).order_by(m.Customer.CustBusName)).all()
    return [{"CustomerID": r[0], "name": r[1], "active": r[2] != 2} for r in rows]


@router.get("/transfer/jobs", dependencies=[Depends(customer_scope_guard)])
def transfer_jobs(customer_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cboProjectSelectDropDown / cboProjectSelectDropDownTo: the customer's Active jobs (ProjStatusID = 1) with a site
    name, ORDER BY SiteName (with the ExpenseTypeID / IgnoreAutoWCCPerDiemRate columns the per diem rules read)."""
    active = 1                                   # the office's Active project status; the demo list numbers it differently
    st = db.get(m.PullDownProjStatus, 1)
    if st is not None and st.PullDownProjStatus != "Active":
        hit = db.execute(select(m.PullDownProjStatus).where(m.PullDownProjStatus.PullDownProjStatus == "Active")).scalars().first()
        active = hit.PullDownProjStatusID if hit else 1
    rows = db.execute(select(m.Project).where(m.Project.CustomerID == customer_id, m.Project.SiteName.is_not(None),
                                              m.Project.ProjStatusID == active).order_by(m.Project.SiteName)).scalars().all()
    return [{"ProjectID": p.ProjectID, "SiteName": p.SiteName, "ExpenseTypeID": p.ExpenseTypeID,
             "IgnoreAutoWCCPerDiemRate": bool(p.IgnoreAutoWCCPerDiemRate)} for p in rows]


class TransferBody(BaseModel):
    week: date
    from_customer_id: int
    from_project_id: int | None = None
    end_day: int | None = Field(None, ge=1, le=7)          # fraEndDate: 1 = Sat .. 7 = Fri
    to_customer_id: int | None = None
    to_project_id: int | None = None
    start_day: int | None = Field(None, ge=1, le=7)        # fraStartDateTo
    employees: list[NewAssignmentEmployee] = Field(default_factory=list, max_length=500)


@router.post("/transfer")
def transfer_employees(body: TransferBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTransferEmployee.cmdTransferEmployee_Click -> Valid, then per employee TransferEmployee_1: the 'from'
    assignment gets the Last Day flag (8) on the end day and Off (5) after it; a new assignment on the 'to' job gets
    First Day (1) on the start day and Off (5) before it, then the Refresh steps (qryTracking_Update*_TransferEmployee_1);
    the 'to' customer is made Active, its customer week and project week are created; LD and FD alerts. Afterwards
    the per diem rules (UpdateEndPerDiem / UpdateNewPerDiem) of This Week's cmdTransferEmployee_Click."""
    from .. import refresh as rf

    we = week_ending(body.week)
    _refuse_locked(we)
    if body.from_project_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Active Job.")
    if body.end_day is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for End Date.")
    if not body.employees:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please use the Select Employees button to select some employees first.")
    if body.to_customer_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Active Customer.")
    if body.to_project_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Active Job.")
    if body.start_day is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Start Date.")
    from_c, to_c = db.get(m.Customer, body.from_customer_id), db.get(m.Customer, body.to_customer_id)
    from_p, to_p = db.get(m.Project, body.from_project_id), db.get(m.Project, body.to_project_id)
    if None in (from_c, to_c, from_p, to_p) or to_p.CustomerID != to_c.CustomerID:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Active Job.")
    if to_c.CustStatusID == 2:   # cboCustomerSelectDropDownTo_BeforeUpdate (the office text names the 'from' customer)
        raise HTTPException(status.HTTP_409_CONFLICT, f"{from_c.CustBusName} is set to 'InActive'.  Please talk to the owner of "
                                                      "Mc Labor Sources, Inc. before attempting to make assignments.")
    aw, ay = access_week_year(we)
    days = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]
    ld, fd = days[body.end_day - 1], days[body.start_day - 1]
    ld_date, fd_date = we - timedelta(days=7 - body.end_day), we - timedelta(days=7 - body.start_day)
    if to_c.CustStatusID != 1:
        to_c.CustStatusID = 1
    _create_customer_week(db, to_c.CustomerID, aw, ay, we)
    if not db.execute(select(m.ProjectWeek).where(m.ProjectWeek.ProjectID == to_p.ProjectID, m.ProjectWeek.AssignWeek == aw,
                                                  m.ProjectWeek.AssignYear == ay)).scalars().first():
        db.add(m.ProjectWeek(ProjectID=to_p.ProjectID, AssignWeek=aw, AssignYear=ay, WeekEndingDate=datetime.combine(we, datetime.min.time())))
    made, ended = [], []
    for sel in body.employees:
        old = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == from_c.CustomerID, m.Tracking.ProjectID == from_p.ProjectID,
                                                  m.Tracking.EmployeeID == sel.employee_id, m.Tracking.WeekEndingDate == we)).scalars().first()
        if old is None:   # DLookup TrackingID in tblTrackingEditHolding is Null: TransferEmployee_1 = False, the loop stops
            break
        if body.end_day == 7:
            old.ThuStatusFlagID = 8          # (the office code sets Thu = 8 for a Friday end day)
        else:
            setattr(old, f"{ld}StatusFlagID", 8)
            for d in days[body.end_day:]:
                setattr(old, f"{d}StatusFlagID", 5)
        ended.append(old)
        t = m.Tracking(CustomerID=to_c.CustomerID, ProjectID=to_p.ProjectID, EmployeeID=sel.employee_id, PayrollCoOnSiteID=sel.payroll_co_on_site_id,
                       AssignWeek=aw, AssignYear=ay, WeekEndingDate=we, AssignmentUserName=user.Initials, AssignmentTimestamp=datetime.now())
        for d in days[:body.start_day - 1]:
            setattr(t, f"{d}StatusFlagID", 5)
        setattr(t, f"{fd}StatusFlagID", 1)
        db.add(t)
        made.append(t)
        e = db.get(m.Employee, sel.employee_id)
        name = f"{e.EmFirstName} " + f"{e.EmMiddle or ''} {e.EmLastName}".strip()
        db.add(m.Alert(Alert=f"{ld} {ld_date:%m/%d/%Y} {name} at {from_p.SiteName} for {from_c.CustBusName}", AlertTypeID=2,
                       AlertUserName=user.Initials, AlertTimestamp=datetime.now()))
        db.add(m.Alert(Alert=f"{fd} {fd_date:%m/%d/%Y} {name} at {to_p.SiteName} for {to_c.CustBusName}", AlertTypeID=1,
                       AlertUserName=user.Initials, AlertTimestamp=datetime.now()))
    db.flush()
    if made:
        rf.refresh(db, customer_id=to_c.CustomerID, aw=aw, ay=ay, scope="job", project_id=to_p.ProjectID, rows=made, recalc=lambda d, t: recalc(d, t))
    for t in ended:
        recalc(db, t)
    # the per diem rules (tblPerDiemEmployees = the transferred employees)
    emp_ids = [t.EmployeeID for t in made]
    per_diem = ""
    if from_p.ExpenseTypeID == 1 and not from_p.IgnoreAutoWCCPerDiemRate and to_p.ExpenseTypeID != 1:
        per_diem = "End"
        others = {t.EmployeeID for t in db.execute(select(m.Tracking).join(m.Project, m.Tracking.ProjectID == m.Project.ProjectID).where(
            m.Tracking.CustomerID == from_c.CustomerID, m.Tracking.WeekEndingDate == we, m.Tracking.ProjectID != from_p.ProjectID,
            m.Project.ExpenseTypeID == 1)).scalars()}
        for eid in emp_ids:
            if eid not in others:
                db.get(m.Employee, eid).CoExpSpare1PerHr = None
    elif from_p.ExpenseTypeID != 1 and to_p.ExpenseTypeID == 1 and not to_p.IgnoreAutoWCCPerDiemRate:
        per_diem = "New"
        _update_new_per_diem(db, to_p, from_c.CustomerID, we, aw, ay, emp_ids)
    set_employee_max_fields(db, {(sel.employee_id, sel.payroll_co_on_site_id) for sel in body.employees})   # the 'X' pairs
    db.commit()
    audit.record(user, "tracking.transfer", "tblTracking", None, None,
                 {"from": [from_c.CustomerID, from_p.ProjectID], "to": [to_c.CustomerID, to_p.ProjectID], "week": str(we),
                  "end": ld, "start": fd, "created": [t.TrackingID for t in made], "per_diem": per_diem}, summary=f"{len(made)} employee(s) transferred")
    return {"message": "The employees were transferred.", "created": [t.TrackingID for t in made], "ended": [t.TrackingID for t in ended],
            "per_diem": per_diem or None}


VIEW_FORMS = {"frmProjectSearchHolding", "frmMultipleJobsPerEmployeeSearchHolding", "frmInvoicesByWeekSearchHolding", "frmMarginByWeekSearchHolding", "frmEmployeeHoursByWeekSearchHolding", "frmEmployeeHoursByMonthSearchHolding", "frmFullTimeEmployeesByMonthSearchHolding", "frmEmployeeReviewSearchHolding", "frmYearlyRevenueSearchHolding", "frmCheckWeeklyRatesSearchHolding", "frmActiveCustomersSearchHolding", "frmWCCOnSiteSearchHolding", "frmVacationHoursSearchHolding", "frmSickHoursSearchHolding", "frmIAndTSearchHolding", "frmTrackingEditHolding", "frmAssignedEmployeeSearchHolding", "frmEmployeesOnSitePerWeekSearchHolding", "frmWCCPayrollReportByCustomerSearchHolding",
              "frmContractReportSearchHolding", "frmEmployeeAssignmentSearchHolding",
              "frmEmployeeMenuSearchHolding", "frmEditSalesmanReportHolding"}


def _view_form(form: str) -> str:
    if form not in VIEW_FORMS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown datasheet")
    return form


@router.get("/views/{form}")
def list_views(form: str, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboViewName row source: the saved views of a datasheet (tblDatasheetColumnInfo)."""
    return webstore.datasheet_views(_view_form(form))


@router.get("/views/{form}/{view:path}")   # view names may contain "/" (office views "Bennafits / H", "Bennafits / W")
def get_view(form: str, view: str, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboViewName_AfterUpdate -> RestoreDatasheetColumnInfo."""
    cols = webstore.datasheet_view(_view_form(form), view)
    if not cols:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"There is no saved view named '{view}'.")
    return cols


class ViewColumn(BaseModel):
    column: str = Field(..., max_length=80)
    order: int
    width: int = Field(..., ge=-1, le=40000)   # -1 = the Access default column width
    hidden: bool
    label: str | None = Field(None, max_length=120)


class SaveViewBody(BaseModel):
    columns: list[ViewColumn] = Field(..., min_length=1, max_length=300)
    note: str | None = Field(None, max_length=255)


@router.put("/views/{form}/{view:path}")
def save_view(form: str, view: str, body: SaveViewBody, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdSaveView_Click -> SaveDatasheetColumnInfo (the Access front-end local table; per website here)."""
    name = view.strip()
    if not name or len(name) > 80:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please enter a view name.")
    return webstore.save_datasheet_view(_view_form(form), name, [c.model_dump() for c in body.columns], body.note)


@router.delete("/views/{form}/{view:path}")
def delete_view(form: str, view: str, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdDeleteView_Click."""
    return {"deleted": webstore.delete_datasheet_view(_view_form(form), view)}


def _assigned_rows(db: Session, mode: str, start: date | None, end: date | None, scope: set | None = None) -> list[dict]:
    """The Job App Problems / MLS / T Sheets HL rows. `scope` = the payroll companies the request may see: Access joins qryPayrollCoOnSitePermissions on the employee's payroll-company record
    for Job App Problems; the website applies the same rule to all three (an intentional difference for MLS and T Sheets HL). scope=None is the unrestricted Access result."""
    from .. import assigned_search as asr

    if mode in ("job_app", "mls"):
        rows = asr.job_app_problems(db, mls=mode == "mls", assigned_status_id=_assigned_status_id(db))
    else:
        if start is None or end is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please enter dates for both Start Week Ending and End Week Ending.")
        rows = asr.tsheets_hl(db, week_ending(start), week_ending(end))   # SetStart/EndWeekEndingDate ThisWeekDayDate(..., 7)
    return rows if scope is None else [r for r in rows if r.get("PayrollCoOnSiteID") in scope]


@router.get("/assigned-search")
def assigned_search(request: Request, mode: str = Query(..., pattern="^(job_app|mls|tsheets)$"), start: date | None = None, end: date | None = None,
                    db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmAssignedEmployeeSearch: Job App Problems / MLS Job App Problems / T Sheets HL Tracking rows - limited to the payroll companies the signed-in staff member may see (403 without an individual identity)."""
    scope = payroll_scope_both(request, db, user)
    pcos = [p for p in db.execute(select(m.PullDownPayrollCoOnSite).order_by(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteSort)).scalars().all() if p.PullDownPayrollCoOnSiteID in scope]
    sms = {s.PullDownSalesmanID: s for s in db.execute(select(m.PullDownSalesman)).scalars()}
    tt = db.execute(select(m.PullDownTimeText).order_by(m.PullDownTimeText.PullDownTimeTextSort)).scalars().all()
    rows = _assigned_rows(db, mode, start, end, scope)
    # cboSelectSalesmanID: DISTINCT holding SalesmanID, Salesman, tblPullDownSalesman.PullDownSalesmanEmail (INNER JOIN)
    seen: dict = {}
    for r in rows:
        sid = r.get("SalesmanID")
        if sid is not None and sid in sms and (sid, r.get("Salesman")) not in seen:
            seen[(sid, r.get("Salesman"))] = {"id": sid, "name": r.get("Salesman"), "email": sms[sid].PullDownSalesmanEmail}
    return {"rows": rows, "this_week": week_ending(date.today()),
            "salesmen": sorted(seen.values(), key=lambda s: s["name"] or ""),
            # cboPayrollCoOnSiteIDFilter: <Payroll Co>, then ORDER BY ActiveText, Sort, Initials
            "payroll_cos": [{"id": 0, "initials": "<Payroll Co>", "active": "", "name": ""}] + sorted(
                [{"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials,
                  "active": "Active" if getattr(p, "PullDownPayrollCoOnSiteActive", True) else "Inactive",
                  "name": getattr(p, "PullDownPayrollCoOnSiteName", None), "sort": p.PullDownPayrollCoOnSiteSort or 0} for p in pcos],
                key=lambda x: (x["active"], x["sort"], x["initials"] or "")),
            "time_texts": [{"id": t.PullDownTimeTextID, "display": t.PullDownTimeTextDisplay, "sort": t.PullDownTimeTextSort} for t in tt],
            # the day status flag combos (cbo<Day>StatusFlagID rows: ID, flag, description)
            "flags": [{"id": f.PullDownStatusFlagID, "flag": f.PullDownStatusFlag, "desc": f.PullDownStatusFlagDesc}
                      for f in db.execute(select(m.PullDownStatusFlag).order_by(m.PullDownStatusFlag.PullDownStatusFlagSort)).scalars()]}


@router.get("/duplicate-mobile-phone/{employee_id}")
def duplicate_mobile_phone(request: Request, employee_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeDataEntry.cmdSearchDuplicates -> frmEmployeeSearch3 opened with "frmEmployeeDataEntry" (title "Duplicate Mobile Phone"): qryEmployeeSearch3Holding_AppendEmMobilePhone = the
    employees whose EmMobilePhone equals this employee's (DISTINCT), sorted EmMobilePhone, EmFirstName, EmLastName, EmMiddle. Access appends the version WITHOUT admin-only employees
    (tblEmployeeB.EmployeeAdminOnly = False) unless the staff member has FeaturePermission("Employee Screens", "Include Admin-Only Records"). EmployeeAdminOnly is not approved, so the
    website cannot exclude admin-only employees: it answers (409 with the reason) unless the staff member holds that permission. Employees of payroll companies the caller may not see
    are dropped (Employee Quick Search rule); EmNote1-3 and the no-communication user / timestamp are not approved (None); 403 without an individual identity."""
    scope = payroll_scope_both(request, db, user)
    if not _quick_search_visible(db, employee_id, scope):
        _404()
    e = db.get(m.Employee, employee_id) or _404()
    if not e.EmMobilePhone:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "This employee does not have a Mobile Phone value to check against.  The duplicates may be in this employee's contacts or references.")
    if not feature_permission(db, user, "Employee Screens", "Include Admin-Only Records"):
        raise HTTPException(status.HTTP_409_CONFLICT, "The list of duplicates needs the 'Include Admin-Only Records' permission: tblEmployeeB.EmployeeAdminOnly, which Access uses to leave admin-only employees out for everybody else, is not approved for the website.")
    comp = _employee_companies(db)
    cities = {c.PullDownStateCityID: c for c in db.execute(select(m.PullDownStateCity)).scalars()}
    out = []
    for x in db.execute(select(m.Employee).where(m.Employee.EmMobilePhone == e.EmMobilePhone)).scalars():
        if comp.get(x.EmployeeID) is not None and not (comp[x.EmployeeID] & scope):
            continue
        out.append({"key": str(x.EmployeeID), "EmployeeID": x.EmployeeID, "EmFirstName": x.EmFirstName, "EmMiddle": x.EmMiddle, "EmLastName": x.EmLastName, "EmMobilePhone": x.EmMobilePhone,
                    "EmHomePhone": x.EmHomePhone, "EmCity": x.EmCity, "EmState": x.EmState, "EmLicensedIn": x.EmLicensedIn, "WeekEndingDate": x.MaxWeekEndingDate,
                    "EmNote1": None, "EmNote2": None, "EmNote3": None})
    out.sort(key=lambda r: ((r["EmMobilePhone"] or ""), (r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower(), (r["EmMiddle"] or "").lower()))
    return {"rows": out, "title": "Duplicate Mobile Phone", "unavailable_columns": ["EmNote1", "EmNote2", "EmNote3"]}


@router.get("/employee-work-history/{employee_id}")
def employee_work_history(request: Request, employee_id: int, start: date | None = None, end: date | None = None, adjustments: int = Query(1, ge=1, le=3), db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmAssignedEmployeeSearch "Employee Work History" (opened by frmEmployeeDataEntry.cmdEmployeeWorkHistory): the employee's tracking history for the Start .. End week ending dates (default: all
    weeks, as Form_Load's "<ALL>" year does) in the shape of the option picked in fraAdjustments (1 with payroll adjustments, 2 without, 3 one row per week). The caller must have an individual identity
    (403); only assignments of payroll companies the caller may see are returned and the employee must be visible (Employee Quick Search rule, else 404); pay / bill / payroll columns need financials.view.
    tblPayrollCheckNotes and tblEmployeeAdvances are not approved: PayrollCheckNote / EmployeeAdvanceAmount are None."""
    from .. import assigned_modes as am
    from ..security import compensation_allowed

    scope = payroll_scope_both(request, db, user)
    if not _quick_search_visible(db, employee_id, scope):
        _404()
    e = db.get(m.Employee, employee_id) or _404()
    comp = compensation_allowed(request, user)      # shared password profile: withheld unless the owner allowed it (SHARED_FINANCIALS)
    start_d = week_ending(start) if start else None
    end_d = week_ending(end) if end else None
    rows = am.work_history(db, employee_id, start_d, end_d, adjustments, scope, comp)
    years = sorted({int(str(r["WeekEndingDate"])[:4]) for r in am.work_history(db, employee_id, None, None, 2, scope, False) if r.get("WeekEndingDate")}, reverse=True)
    cos = [{"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials, "name": p.PullDownPayrollCoOnSiteName, "active": "Active" if p.PullDownPayrollCoOnSiteActive else "Inactive",
            "sort": p.PullDownPayrollCoOnSiteSort or 0} for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars() if p.PullDownPayrollCoOnSiteID in scope]
    return {"rows": rows, "full_name": f"{e.EmFirstName or ''} {e.EmMiddle or ''}".strip() + " " + (e.EmLastName or ""), "years": years, "payroll_cos": cos,
            "unavailable_columns": am.WORK_HISTORY_UNAVAILABLE + ([] if comp else am.WORK_HISTORY_COMPENSATION)}


@router.get("/assigned-search/mode")
def assigned_search_mode(request: Request, mode: str = Query(...), week: date | None = None, work_date: date | None = None, start: date | None = None, end: date | None = None,
                         current_week_vs: str | None = None, db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmAssignedEmployeeSearch opened from the This Week menus (cboAdmin / cboReports): Employee Licenses, Email Addresses, Smart Phone, Face Meeting,
    OSHA, Attendance, Deleted Employees Tracking. See app/assigned_modes.py for the queries each one ports and the columns it cannot read."""
    from .. import assigned_modes as am

    scope = payroll_scope_both(request, db, user)           # 403 before anything is computed when the session is not tied to a person
    if mode not in am.MODES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown mode")
    we = week_ending(week or date.today())
    if mode == "Deleted Employees Tracking" and (start is None or end is None):
        vs = current_week_vs if current_week_vs in am.CURRENT_WEEK_VS else am.CURRENT_WEEK_VS[0]
        start, end = am.weeks_from_current_week_vs(we, vs)
    rows = am.rows_for(db, mode, week_end=we, work_date=work_date, start=start, end=end, permitted=scope)
    return {"rows": rows, "this_week": we, "unavailable_columns": am.UNAVAILABLE.get(mode, []), "current_week_vs": am.CURRENT_WEEK_VS,
            "assigned_status_id": am.assigned_status_id(db),
            "start": start, "end": end, "work_date": work_date or date.today()}


@router.get("/sick-hours")
def sick_hours_rows(request: Request, year: str = "*", payroll_co_id: int = 0, fill: str = "", db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmSickHoursSearch ("Sick Hours Report - All"): the holding rows for the Assign Year; fill = "Days Worked" / "First Date on Job" (cmdRunFilter2).
    The used / balance / zero-out / dollar columns read tblEmployeeSickHours, which the website is not approved to read: None + unavailable_columns."""
    from .. import search_forms as sf
    from ..security import compensation_allowed

    scope = payroll_scope_both(request, db, user)           # 403 unless tied to a person; leave rows are per payroll company, so only the permitted ones exist for this caller
    if year != "*" and not year.isdigit():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Assign Year.  If you select the first value, then data for all of the years will be retrieved.")
    if payroll_co_id and payroll_co_id not in scope:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this payroll company.")
    payco = [p for p in db.execute(select(m.PullDownPayrollCoOnSite).order_by(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteSort)).scalars() if p.PullDownPayrollCoOnSiteID in scope]
    out = sf.sick_hours(db, year, payroll_co_id, tuple(x for x in fill.split(",") if x), permitted=scope, compensation=compensation_allowed(request, user))
    out["payroll_cos"] = [{"id": 0, "initials": "<Payroll Co>", "active": "", "name": ""}] + [
        {"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials, "name": getattr(p, "PullDownPayrollCoOnSiteName", None),
         "active": "Active" if getattr(p, "PullDownPayrollCoOnSiteActive", True) else "Inactive"} for p in payco]
    out["this_year"] = week_ending(date.today()).year
    return out


@router.get("/tracking-search", dependencies=[Depends(customer_scope_guard)])
def tracking_search_rows(week: date | None = None, customer_id: int | None = None, db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmIAndTSearch ("Tracking Search" / "Invoice Search"): the customer weeks of the week (AppendByWeek) or of one customer (AppendByCustomerID)."""
    from .. import search_forms as sf

    out = sf.tracking_search(db, week_ending(week) if week else None, customer_id)
    out["this_week"] = week_ending(week or date.today())
    return out


@router.get("/tracking-search/customers")
def tracking_search_customers(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The customer drop-down of frmIAndTSearch (Invoice Search mode)."""
    from .. import search_forms as sf

    return {"customers": sf.invoice_customers(db)}


@router.get("/invoice-search/invoices")
def invoice_search_invoices(items: str, by_job: bool = False, mode: str = "view", db: Session = Depends(get_db),
                            user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmIAndTSearch cmdViewInvoices / cmdPrintInvoices / cmdSaveInvoicesToSinglePDF in READ-ONLY mode: rptInvoice (or rptInvoiceByJob) for the selected customer weeks
    (items = "customerId:weekEnding,..."), one document with a page break between invoices. Nothing is written to the office database and nothing is e-mailed
    (Access's own commands only read tblTracking / tblCustomerWeeks and fill local holding tables). mode: view = the report; print = the report that opens the print
    dialog; pdf = the report as one PDF (needs the Chromium renderer: 503 with the reason when the server has none)."""
    import re

    from fastapi.responses import Response

    from .. import report_data as rd
    from ..access_reports import render

    if mode not in ("view", "print", "pdf"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown mode")
    pairs = []
    for it in [x for x in items.split(",") if x.strip()][:200]:
        try:
            cid, wk = it.split(":", 1)
            pairs.append((int(cid), week_ending(date.fromisoformat(wk[:10]))))
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select some invoices using the Select column.")
    if not pairs:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select some invoices using the Select column.")
    if mode == "pdf":
        from .. import pdf

        if not pdf.available():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, pdf.MISSING)
    report = rd.invoice_report(db, "rptInvoiceByJob" if by_job else "rptInvoice")
    pages = []
    for cid, we in sorted(pairs, key=lambda p: (p[1], p[0])):
        aw, ay = access_week_year(we)
        pages.append(render(report, rd.invoice_rows(db, cid, aw, ay, by_job), title="Invoice"))
    bodies = [re.search(r"<body[^>]*>(.*)</body>", h, re.S | re.I) for h in pages]
    if all(bodies):
        html = re.sub(r"<body[^>]*>.*</body>", lambda _m: "<body>" + '<div style="page-break-after:always"></div>'.join(b.group(1) for b in bodies) + "</body>",
                      pages[0], count=1, flags=re.S | re.I)
    else:
        html = "".join(pages)
    audit.record(user, "report.view", "tblTracking", pairs[0][0], None, {"report": "invoice-search", "invoices": len(pairs), "mode": mode}, summary="Viewed invoices")
    if mode == "pdf":
        return Response(pdf.html_to_pdf(html), media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="Invoices.pdf"'})
    if mode == "print":
        html = html.replace("</body>", "<script>window.addEventListener('load',function(){window.print();});</script></body>", 1)
    return HTMLResponse(html)


@router.get("/invoices-by-week")
def invoices_by_week_rows(start: date, end: date | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmInvoicesByWeekSearch: 14 week columns ending with Start Week Ending (snapped to its Friday)."""
    from .. import report_forms as rf

    s = week_ending(start)
    return {"rows": rf.invoices_by_week(db, s, week_ending(end) if end else None), "start": s, "weeks": rf.week_columns(s)}


@router.get("/margin-by-week")
def margin_by_week_rows(start: date, end: date | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmMarginByWeekSearch: 14 week columns ending with Start Week Ending (snapped to its Friday)."""
    from .. import report_forms as rf

    s = week_ending(start)
    return {"rows": rf.margin_by_week(db, s, week_ending(end) if end else None), "start": s, "weeks": rf.week_columns(s)}


@router.get("/employee-hours")
def employee_hours_rows(request: Request, kind: str, year: int, quarter: str | None = None, start: date | None = None, end: date | None = None, hours_type: str = "Regular Hours",
                        work_hours: str | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeHoursByWeekSearch / frmEmployeeHoursByMonthSearch (kind = week | month): hours per employee and payroll company by week of the year / month."""
    from .. import report_forms as rf

    scope = payroll_scope(request, db, user)
    if kind not in ("week", "month"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "kind must be week or month")
    return {"rows": rf.employee_hours(db, kind, year, quarter, start, end, hours_type, work_hours, scope), "years": rf.hours_years(db),
            "payroll_cos": [{"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials} for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()
                            if p.PullDownPayrollCoOnSiteID in scope]}


@router.get("/full-time-employees-by-month")
def full_time_employees_by_month_rows(request: Request, year: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmFullTimeEmployeesByMonthSearch: per payroll company and month of the year, the employees with 130 or more hours (full time), the part-time hours and their full-time equivalent."""
    from .. import report_forms as rf

    scope = payroll_scope(request, db, user)
    out = rf.full_time_employees_by_month(db, year, scope)
    return {**out, "years": rf.hours_years(db),
            "payroll_cos": [{"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials} for p in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()
                            if p.PullDownPayrollCoOnSiteID in scope]}


@router.get("/yearly-revenue")
def yearly_revenue_rows(request: Request, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmYearlyRevenueSearch ("Yearly Revenue"): invoiced revenue per customer and year over the last 15 years."""
    from .. import report_forms as rf

    import gzip


    # every customer (107,881 on the real data, ~65 MB as JSON): sent gzip-compressed when the browser accepts it
    body = json.dumps(rf.yearly_revenue(db), separators=(",", ":"), default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o)).encode("utf-8")
    headers = {"Vary": "Accept-Encoding"}
    if "gzip" in request.headers.get("accept-encoding", ""):
        body, headers["Content-Encoding"] = gzip.compress(body, 5), "gzip"
    return Response(content=body, media_type="application/json", headers=headers)


@router.get("/employee-reviews")
def employee_review_rows(weeks_assigned: bool = False, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmployeeReviewSearch ("Employee Review Search"): review requests / schedule / completion per employee (employee notes of type 7)."""
    from .. import report_forms as rf

    return {"rows": rf.employee_reviews(db, weeks_assigned)}


@router.get("/multiple-jobs")
def multiple_jobs_rows(request: Request, week: date | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmMultipleJobsPerEmployeeSearch: the employees assigned to more than one job in the week - limited, on the server, to the payroll companies the signed-in staff member may see
    (an intentional difference from the Access query; 403 when the session cannot be tied to a person)."""
    from .. import report_forms as rf

    we = week_ending(week or date.today())
    return {"rows": rf.multiple_jobs(db, we, payroll_scope(request, db, user)), "week_ending": we}


class DeleteAssignments(BaseModel):
    tracking_ids: list[int] = Field(..., min_length=1, max_length=2000)


@router.post("/multiple-jobs/delete-assignments")
def multiple_jobs_delete_assignments(request: Request, body: DeleteAssignments, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdDelete_Click of frmMultipleJobsPerEmployeeSearch: delete the selected assignments. A WRITE: refused (423) while production write-back is disabled (the middleware answers before
    this code runs). Prepared for the day writes are enabled, NOT enabled now: the caller's payroll-company scope must be established (403 otherwise) and EVERY record must exist and belong
    to a permitted company - one record outside the scope refuses the whole request, nothing is deleted, and the answer does not reveal which record or company. Locked weeks and the
    delete-rights rule are the same as the single delete."""
    scope = payroll_scope(request, db, user)
    rows = [db.get(m.Tracking, i) for i in dict.fromkeys(body.tracking_ids)]
    if any(t is None for t in rows):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this payroll company.")           # same answer as "outside the scope": no existence oracle
    require_company_records(db, scope, rows)
    for t in rows:
        _refuse_locked(t.WeekEndingDate)
        if t.TotalHours and not user.OfficeStaffCanDelete:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only users with delete rights can remove a week with hours entered")
    logs = []
    for t in rows:
        logs.append((t.TrackingID, audit.snapshot(t), f"{t.employee.full_name if t.employee else ''} @ {t.project.SiteName if t.project else ''} week ending {t.WeekEndingDate}"))
        db.delete(t)
        db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="tracking.delete", OfficeStaffActivityObjectID=t.TrackingID))
    db.commit()
    for tid, before, summary in logs:
        audit.record(user, "tracking.delete", "tblTracking", tid, before, None, summary=summary)
    return {"deleted": len(rows)}


@router.get("/project-search/current-jobs")
def project_search_current_jobs(week: date | None = None, all_weeks: bool = False, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmProjectSearch ("Current Jobs"): the jobs worked in the week (Form_Load's filter) or in every week (Clear Filters)."""
    from .. import report_forms as rf

    we = None if all_weeks else week_ending(week or date.today())
    return {"rows": rf.current_jobs(db, we), "week_ending": we, "unavailable": list(rf.PROJECT_UNAPPROVED)}


@router.get("/project-search/jobs")
def project_search_jobs(mode: str, request: Request, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmProjectSearch modes All Jobs / OCIP Jobs / Rate Jobs / Shift Differential Jobs / Job Employees (OpenArgs of the Access form)."""
    from .. import report_forms as rf

    if mode not in rf.PROJECT_MODES:
        raise HTTPException(400, "unknown Project Search mode")
    if mode == "All Jobs":
        rows = rf.all_jobs(db)
    elif mode == "Job Employees":
        rows = rf.job_employees(db, payroll_scope(request, db, user))          # employee names / phones: limited to the permitted payroll companies, 403 for a shared session
    else:
        rows = rf.flagged_jobs(db, mode)
    unavailable = list(rf.PROJECT_UNAPPROVED) + (list(rf.RATE_REPORT_UNAPPROVED) if mode == "Rate Jobs" else [])
    import gzip

    # All Jobs (every project, ~13 MB as JSON) and Job Employees (every job x employee, ~40 MB on the real data) are sent gzip-compressed when the browser accepts it
    body = json.dumps({"rows": rows, "mode": mode, "unavailable": unavailable}, separators=(",", ":"), default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o)).encode("utf-8")
    headers = {"Vary": "Accept-Encoding"}
    if "gzip" in request.headers.get("accept-encoding", ""):
        body, headers["Content-Encoding"] = gzip.compress(body, 5), "gzip"
    return Response(content=body, media_type="application/json", headers=headers)


@router.get("/check-weekly-rates")
def check_weekly_rates_rows(request: Request, week: date | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmCheckWeeklyRatesSearch ("Check Weekly Rates"): the week's assignments with pay / bill rates, margin, company expenses and the salesmen."""
    from .. import report_forms as rf

    we = week_ending(week or date.today())
    return {**rf.check_weekly_rates(db, we, payroll_scope(request, db, user)), "week_ending": we}


class CheckRatesSalesman(BaseModel):
    customer_id: int
    week_ending: date
    salesman_id: int | None = None


@router.post("/check-weekly-rates/salesman")
def check_weekly_rates_salesman(request: Request, body: CheckRatesSalesman, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cboSalesmanID_AfterUpdate: the customer's salesman and the salesman of its customer weeks from that week on. A WRITE: refused (423) while the site is search-only.
    Prepared for the day writes are enabled (not enabled now): the scope must be established and EVERY assignment of the customer's week must belong to a permitted payroll company."""
    from .. import report_forms as rf

    require_company_records(db, payroll_scope(request, db, user), [t for t in db.execute(select(m.Tracking).where(
        m.Tracking.CustomerID == body.customer_id, m.Tracking.WeekEndingDate == week_ending(body.week_ending))).scalars()])
    if body.salesman_id is not None and db.get(m.PullDownSalesman, body.salesman_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown salesman")
    try:
        out = rf.set_customer_salesman(db, body.customer_id, week_ending(body.week_ending), body.salesman_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    audit.record(user, "customer.salesman", "tblCustomer", body.customer_id, None, {"salesman_id": body.salesman_id, **out}, summary="Changed the customer's salesman (Check Weekly Rates)")
    db.commit()
    return out


@router.get("/active-customers")
def active_customers_rows(week: date | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmActiveCustomersSearch: the customers with a customer week ending on `week` (snapped to its Friday), with New / Existing / Returning."""
    from .. import search_forms as sf

    we = week_ending(week or date.today())
    return {"rows": sf.active_customers(db, we), "week_ending": we}


@router.get("/wcc-on-site")
def wcc_on_site_rows(week: date | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmWCCOnSiteSearch: the number of assignments per WCC description for the week ending `week`."""
    from .. import search_forms as sf

    we = week_ending(week or date.today())
    return {"rows": sf.wcc_on_site(db, we), "week_ending": we}


@router.get("/vacation-hours")
def vacation_hours_rows(request: Request, year: str = "*", payroll_co_id: int = 0, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmVacationHoursSearch ("Vacation Hours Report - All"). On real data the report is closed (blocked = what is not approved)."""
    from .. import search_forms as sf
    from ..security import compensation_allowed

    scope = payroll_scope_both(request, db, user)
    if year != "*" and not year.isdigit():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a value for Assign Year.  If you select the first value, then data for all of the years will be retrieved.")
    if payroll_co_id and payroll_co_id not in scope:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this payroll company.")
    out = sf.vacation_hours(db, year, payroll_co_id, permitted=scope, compensation=compensation_allowed(request, user))
    payco = [p for p in db.execute(select(m.PullDownPayrollCoOnSite).order_by(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteSort)).scalars() if p.PullDownPayrollCoOnSiteID in scope]
    out["payroll_cos"] = [{"id": 0, "initials": "<Payroll Co>", "active": "", "name": ""}] + [
        {"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials, "name": getattr(p, "PullDownPayrollCoOnSiteName", None),
         "active": "Active" if getattr(p, "PullDownPayrollCoOnSiteActive", True) else "Inactive"} for p in payco]
    return out


@router.get("/contract-report")
def contract_report_rows(week: date, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmContractReportSearch ("Contract Report"): the holding rows for This Week's txtAssignDate."""
    from .. import contract_report as cr

    return {"rows": cr.holding_rows(db, week_ending(week))}


# ------------------------------------------------------------------ frmSchedulesSent / frmVerifySent / frmInvoicesSent
@router.get("/sent/{kind}")
def sent_rows(kind: str, week: date, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The record source of frmSchedulesSent ("Schedules Sent"), frmVerifySent or frmInvoicesSent for This Week's week."""
    from .. import sent_forms as sf

    aw, ay = access_week_year(week_ending(week))
    fn = {"schedules": sf.schedules_rows, "verify": sf.verify_rows, "invoices": sf.invoices_rows}.get(kind)
    if fn is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown form")
    return {"rows": fn(db, aw, ay), "assign_week": aw, "assign_year": ay}


class SentEmailBody(BaseModel):
    week: date
    customer_ids: list[int] = Field(default_factory=list, max_length=2000)   # the Select column (Schedules / Verify)
    notes: str | None = Field(None, max_length=2000)                         # cboAdditionalNotes(Schedule)
    show_rates: bool = False
    show_cell: bool = False
    due_date: date | None = None                                             # the DateAndTime dialog (Verify / Invoices)
    due_time: str | None = Field(None, max_length=20)
    confirm_missing_contacts: bool = False
    confirm_missing_files: bool = False


def _timesheets(db: Session, cid: int, aw: int, ay: int, what: str) -> tuple[list[str], list[tuple[str, bytes, str, str]]]:
    """The timesheet loop of cmdEmailInvoice_Click (and the verify / invoices-sent senders): the customer week's assignments
    with an HLinkTimesheet, ORDER BY SiteName, EmFirstName, EmLastName, EmMiddle. Access tests each path with Dir(): a file that
    is not there gets the 'Missing File - Continue?' prompt (No stops everything, Yes leaves that file out); a file that is
    there joins the attachment list. The website's files are the copies in its own document store (Browse for Timesheet File,
    or the office upload), so 'not there' means: no stored copy for that assignment.
    Returns (the prompts for the missing files, the attachments for the files found)."""
    T = m.Tracking
    rows = db.execute(select(T).where(T.CustomerID == cid, T.AssignWeek == aw, T.AssignYear == ay, T.HLinkTimesheet.is_not(None))).scalars().all()

    def key(t):
        e, p = t.employee, t.project
        return ((p.SiteName if p else "") or "", (e.EmFirstName if e else "") or "", (e.EmLastName if e else "") or "", (e.EmMiddle if e else "") or "")

    msgs, files = [], []
    for t in sorted(rows, key=lambda t: tuple(s.lower() for s in key(t))):
        e, p = t.employee, t.project
        doc = webstore.get_document("tracking", t.TrackingID, "timesheet")
        if doc is None:
            msgs.append(f"{t.customer.CustBusName if t.customer else ''} requires that the timesheet files be attached to the {what}.  "
                        f"The timesheet file for {e.EmFirstName if e else ''} {e.EmLastName if e else ''} on job {p.SiteName if p else ''} "
                        f"could not be found:\r\n\r\n{t.HLinkTimesheet}\r\n\r\nContinue anyway?")
        else:
            maintype, _, subtype = (doc["content_type"] or "application/octet-stream").partition("/")
            files.append((doc["filename"], doc["data"], maintype, subtype or "octet-stream"))
    return msgs, files


def _timesheet_files(db: Session, cid: int, aw: int, ay: int, what: str) -> list[str]:
    """The 'Missing File - Continue?' prompts only."""
    return _timesheets(db, cid, aw, ay, what)[0]


def _send_pdf(to: str, subject: str, body: str, stem: str, html: str, *, html_body: str | None, cc: str | None = None, sender: str | None = None,
              extra: list | None = None):
    from .. import mailer, pdf

    recipients = [to] + ([cc] if cc else [])
    mailer.send(recipients, subject, body, pdf.attachment(stem, html), html=html_body, sender=sender, **({"attachments": extra} if extra else {}))


def _require_mail_and_pdf():
    from .. import mailer, pdf

    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    if not pdf.available():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, pdf.MISSING)


@router.post("/sent/schedules/email")
def sent_schedules_email(body: SentEmailBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailAllSelectedSchedules_Click: rptManpowerScheduleBlast (the schedule layout, Show Rates / Show Cell from
    This Week) to every Manpower contact of each selected customer, as the message body and a PDF; then
    tblCustomerWeeks.ScheduleSentTimestamp."""
    from .. import report_data as rd
    from .. import sent_forms as sf
    from ..access_reports import render

    we = week_ending(body.week)
    aw, ay = access_week_year(we)
    rows = [r for r in sf.schedules_rows(db, aw, ay) if r["CustomerID"] in set(body.customer_ids)]
    if not rows:
        return {"title": "Email All Selected Schedules", "message": "There are no schedules selected to be sent."}
    missing = [r["CustBusName"] for r in rows if not sf.contacts(db, r["CustomerID"], sf.TITLE_MANPOWER)]
    if missing and not body.confirm_missing_contacts:
        return {"needs_confirm": "contacts", "title": "Missing Manpower Contact", "prompt":
                "These customers do not have a Manpower contact (with an email address) assigned.  A schedule cannot be automatically "
                "emailed to them:\r\n\r\n" + "".join(f"{n}\r\n" for n in missing) + "\r\n\r\nContinue with the other schedules anyway?"}
    sends = [(r, c) for r in rows for c in sorted(sf.contacts(db, r["CustomerID"], sf.TITLE_MANPOWER), key=lambda c: c.CustomerContactEmail or "")]
    if not sends:
        return {"title": "Email All Selected Schedules Failed", "message":
                "There are no schedules to email.  It could be that there are no customers with Manpower contacts that have email addresses."}
    _require_mail_and_pdf()
    subject = f"Manpower Schedule for Week Ending {we.month}/{we.day}/{we.year}"
    stem = f"Manpower Schedule Week Ending {we.month}-{we.day}-{we.year}"
    stamp = sf.now()
    n = 0
    report = rd.schedule_report(body.show_rates, body.show_cell)
    for r, c in sends:
        ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == r["CustomerID"], m.Tracking.AssignWeek == aw,
                                                 m.Tracking.AssignYear == ay)).scalars().all()
        data = [x for x in rd.holding_rows(db, ts) if not x["Placeholder"]]
        html = render(report, data, forms={"frmTrackingEdit!cboAdditionalNotesSchedule": body.notes or None},
                      funcs={"GetFirstName": lambda f=c.CustomerContactFName: f or ""}, title="Manpower Schedule")
        try:
            _send_pdf(c.CustomerContactEmail, subject, "Manpower Schedule", stem, html, html_body=html)
        except Exception:  # noqa: BLE001 - SendOutlookMessage failed: the loop stops, the count says how many went
            break
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == r["CustomerID"], m.CustomerWeek.AssignWeek == aw,
                                                     m.CustomerWeek.AssignYear == ay)).scalars().first()
        if cw is not None:
            cw.ScheduleSentTimestamp = stamp
        db.commit()
        n += 1
    audit.record(user, "schedule.email_selected", "tblCustomerWeeks", None, None, {"week": str(we), "sent": n}, summary=f"{n} schedules e-mailed")
    return {"title": "Email All Ready Invoices", "message": f"{n} of {len(sends)} emails were sent.", "sent": n}   # (sic: the Access caption)


@router.post("/sent/verify/email")
def sent_verify_email(body: SentEmailBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailVerifyToSelectedCustomers_Click: rptVerifyWorkHours_VerifySent (all of the customer's assignments,
    the due date/time, frmVerifySent's Additional Notes) to every Verify Hours contact, as the body and a PDF, from the
    'Verify Work Hours Customer' mailbox; the salesman is copied when there are Additional Notes; then the next free
    Verify Sent 1 / 2 / 3 stamp (once per customer)."""
    from .. import report_data as rd
    from .. import sent_forms as sf
    from ..access_reports import render

    we = week_ending(body.week)
    aw, ay = access_week_year(we)
    rows = [r for r in sf.verify_rows(db, aw, ay) if r["CustomerID"] in set(body.customer_ids)]
    if not rows:
        return {"title": "Cannot Email Verify", "message": "Please select some customers by clicking the Select column, or by using the Select All button."}
    missing = [r["CustBusName"] for r in rows if not sf.contacts(db, r["CustomerID"], sf.TITLE_VERIFY)]
    if missing and not body.confirm_missing_contacts:
        return {"needs_confirm": "contacts", "title": "Missing Verify Hours Contact", "prompt":
                "These customers do not have an Verify Hours contact (with an email address) assigned.  A Verify email cannot be "
                "automatically emailed to them:\r\n\r\n" + "".join(f"{n}\r\n" for n in missing) + "\r\n\r\nContinue with the other customers anyway?"}
    sends = [(r, c) for r in rows for c in sorted(sf.contacts(db, r["CustomerID"], sf.TITLE_VERIFY), key=lambda c: c.CustomerContactEmail or "")]
    if not sends:
        return {"title": "Email Verify to Selected Customers Failed", "message":
                "There are no verify emails to send.  It could be that there are no customers with Verify Hours contacts that have email addresses."}
    if body.due_date is None or not body.due_time:
        return {"needs_date_time": True, "title": "Verify Hours Due Date and Time"}
    if not body.confirm_missing_files:
        files = [msg for r in rows if db.get(m.Customer, r["CustomerID"]).SendTimesheetsWithVerify
                 for msg in _timesheet_files(db, r["CustomerID"], aw, ay, "verify email")]
        if files:
            return {"needs_confirm": "files", "title": "Missing File - Continue?", "prompt": files[0], "count": len(files)}
    _require_mail_and_pdf()
    sender, full, title = sf.email_user(db, "Verify Work Hours Customer")
    dd = datetime.combine(body.due_date, datetime.min.time())
    funcs = {"GetDATTime": lambda: body.due_time, "GetDATDate": lambda: dd, "GetDATDay": lambda: dd.strftime("%A"),
             "GetPullDownEmailUserFullName": lambda _t: full, "GetPullDownEmailUserTitle": lambda _t: title}
    report = Report_load("rptVerifyWorkHours_VerifySent")
    stem = f"Verify Work Hours {we.month}-{we.day}-{we.year}"
    n, last = 0, None
    for r, c in sends:
        ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == r["CustomerID"], m.Tracking.AssignWeek == aw,
                                                 m.Tracking.AssignYear == ay)).scalars().all()
        html = render(report, rd.holding_rows(db, ts), forms={"frmVerifySent!cboAdditionalNotes": body.notes or None},
                      funcs={**funcs, "GetFirstName": lambda f=c.CustomerContactFName: f or ""}, title="Verify Work Hours")
        cc = None
        if (body.notes or "").strip():
            cust = db.get(m.Customer, r["CustomerID"])
            sm = db.get(m.PullDownSalesman, cust.SalesmanID) if cust and cust.SalesmanID else None
            cc = (sm.PullDownSalesmanEmail or None) if sm else None
        try:
            cust_v = db.get(m.Customer, r["CustomerID"])
            extra = _timesheets(db, r["CustomerID"], aw, ay, "verify email")[1] if cust_v and cust_v.SendTimesheetsWithVerify else None
            _send_pdf(c.CustomerContactEmail, "Please verify hours asap", "Please verify hours asap", stem, html, html_body=html, cc=cc, sender=sender,
                      extra=extra)
        except Exception:  # noqa: BLE001
            break
        if last != r["CustomerID"]:   # not a repeated customer: the next free Verify Sent slot (3 is reused once full)
            cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == r["CustomerID"], m.CustomerWeek.AssignWeek == aw,
                                                         m.CustomerWeek.AssignYear == ay)).scalars().first()
            slot = 1 if cw.VerifySentUserName1 is None else 2 if cw.VerifySentUserName2 is None else 3
            setattr(cw, f"VerifySentUserName{slot}", user.Initials)
            setattr(cw, f"VerifySentTimestamp{slot}", sf.now())
            db.commit()
        last = r["CustomerID"]
        n += 1
    audit.record(user, "verify.email_selected", "tblCustomerWeeks", None, None, {"week": str(we), "sent": n}, summary=f"{n} verify e-mails")
    return {"title": "Email Verify to Selected Customers", "message": f"{n} of {len(sends)} emails were sent.", "sent": n}


def Report_load(name: str):
    from ..access_reports import Report

    return Report(Report.load(name))


def calc_open_balance(db: Session, cw, total) -> float | None:
    """basMcLabor.CalcOpenBalance: Nz(InvoiceTotal,0) + Nz(InvoiceAdjustment,0) - Nz(Sum(tblCustomerInvoicePayments for the
    customer week),0); Null when all three are Null."""
    pays = [float(p) for (p,) in db.execute(select(m.CustomerInvoicePayment.CustomerInvoicePayment).where(
        m.CustomerInvoicePayment.CustomerWeekID == cw.CustomerWeekID)).all() if p is not None]
    adj = cw.InvoiceAdjustment
    if total is None and adj is None and not pays:
        return None
    return round(float(total or 0) + float(adj or 0) - sum(pays), 2)


class EmailInvoiceBody(BaseModel):
    week: date
    customer_id: int | None = None
    contacts: list[str] = Field(default_factory=list, max_length=100)   # the selected (X) contacts' e-mail addresses
    confirm_files: bool = False                                          # every "Missing File - Continue?" answered Yes
    due_date: date | None = None                                         # frmDateAndTime "Invoice Due Date and Time"
    due_time: str | None = Field(None, max_length=20)
    comments: str | None = Field(None, max_length=4000)                  # frmComments "Reason for change" (OK given)
    comments_ok: bool = False


@router.post("/email-invoice")
def email_invoice(body: EmailInvoiceBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailInvoice_Click: the checks, the missing timesheet files, Invoice Due Date and Time, Reason for change, then
    rptInvoice / rptInvoiceByJob as "Invoice Week Ending m-d-yyyy" to each selected contact from the 'Invoice Customer'
    mailbox (first send "<customer>, Invoice for Week Ending d", a re-send "<customer>, Revised Invoice for Week Ending d (Take
    n)"), then InvoiceSent, ReadyToInvoice = False, the sent stamps, InvoiceSentTake, InvoiceTotal, OpenBalance, Paid;
    "Emails were sent.". As in Access (SendOutlookMessage DisplayMessage:=True), each message is opened for review (a draft)
    and is sent only when the user presses Send; the customer-week stamps are written at once, as the VBA does."""
    from .. import report_data as rd
    from .. import sent_forms as sf
    from ..access_reports import render

    fail = "Email Invoice Failed"
    if body.customer_id is None:
        return {"ok": False, "title": fail, "message": "Please select an Assigned Customer and Date before trying to email the Invoice."}
    we = week_ending(body.week)
    aw, ay = access_week_year(we)
    c = db.get(m.Customer, body.customer_id) or _404()
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == c.CustomerID, m.CustomerWeek.AssignWeek == aw,
                                                 m.CustomerWeek.AssignYear == ay)).scalars().first()
    if cw is None or not cw.ReadyToInvoice:
        return {"ok": False, "title": fail, "message": "The invoice has not been flagged as Ready to Invoice."}
    to = [e.strip() for e in body.contacts if e and e.strip()]
    if not to:
        return {"ok": False, "title": fail, "message": "Please select some customer contacts using the Select column.  Each contact must have an email address."}
    if c.SendTimesheetsWithInvoice and not body.confirm_files:
        files = _timesheet_files(db, c.CustomerID, aw, ay, "invoice")
        if files:
            return {"ok": True, "files": files, "title": "Missing File - Continue?"}
    if body.due_date is None or not body.due_time:
        return {"ok": True, "needs_date_time": True, "title": "Invoice Due Date and Time"}
    if not body.comments_ok:
        return {"ok": True, "needs_comments": True, "title": "Reason for change"}
    # the messages only open for review here (.Display); the mail account is needed when Send is pressed (email-drafts/{id}/send)
    from .. import pdf
    if not pdf.available():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, pdf.MISSING)
    take = None if cw.InvoiceSentUserName is None else (cw.InvoiceSentTake or 1) + 1
    sender, full, title = sf.email_user(db, "Invoice Customer")
    d = we
    subject = (f"{c.CustBusName}, Invoice for Week Ending {d.month}/{d.day}/{d.year}" if take is None
               else f"{c.CustBusName}, Revised Invoice for Week Ending {d.month}/{d.day}/{d.year} (Take {take})")
    co = db.get(m.PullDownContractWithPayrollCo, cw.CustomerWeekContractWith_PayrollCoID) if cw.CustomerWeekContractWith_PayrollCoID else None
    dd = body.due_date
    html_body = ((f"<P>Reason for change:<BR>{body.comments}</P>" if body.comments else "") +
                 f"<P>Please find your invoice attached.  If you find a discrepancy, please contact our office no later than "
                 f'<B><FONT color="#2f3699">{body.due_time} on {dd.strftime("%A")}, {dd.month}/{dd.day}/{dd.year}</FONT></B>.  '
                 f'If we do not hear from you by <B><FONT color="#2f3699">{body.due_time}</FONT></B>, we will take it that you agree '
                 f"with all rates and hours billed.</P><P>Thank you for your business.</P><P>{full or ''}<BR>{title or ''}<BR>"
                 f"Mc Labor Sources, Inc.<BR>Phone {(co.PullDownContractWith_PayrollCoPhone or '') if co else ''}</P>")
    by_job = bool(c.TotalByJobInvoice)
    html = render(rd.invoice_report(db, "rptInvoiceByJob" if by_job else "rptInvoice"), rd.invoice_rows(db, c.CustomerID, aw, ay, by_job), title="Invoice")
    stem = f"Invoice Week Ending {d.month}-{d.day}-{d.year}"
    from .. import pdf

    attach = pdf.attachment(stem, html)
    sheets = _timesheets(db, c.CustomerID, aw, ay, "invoice")[1] if c.SendTimesheetsWithInvoice else []   # strFiles = strFileName & ";" & strFiles
    drafts = []
    for addr in to:   # SendOutlookMessage ..., DisplayMessage:=True: each message is opened in Outlook for the user to send
        drafts.append(_new_draft(user, to=addr, subject=subject, html=html_body, text="Please find your invoice attached.", attachment=attach,
                                 sender=sender, attachments=sheets))
    total = sf.calc_invoice_total(db, c.CustomerID, ay, aw)
    bal = calc_open_balance(db, cw, total)
    cw.InvoiceSent, cw.ReadyToInvoice = True, False
    cw.InvoiceSentUserName, cw.InvoiceSentTimestamp, cw.InvoiceSentTake = user.Initials, sf.now(), take
    cw.InvoiceTotal, cw.OpenBalance = total, bal
    cw.Paid = bool(total is not None and total > 0 and bal == 0)
    db.commit()
    audit.record(user, "invoice.email", "tblCustomerWeeks", cw.CustomerWeekID, None, {"to": to, "take": take}, summary=f"Email Invoice drafts for {len(to)}")
    return {"ok": True, "title": "Email Invoice", "message": "Emails were sent.", "subject": subject, "drafts": drafts}


# The Outlook messages Access opens with .Display (DisplayMessage = True): kept until the user sends or closes them
# (per office staff member, in memory - like an unsent Outlook window).
_DRAFTS: dict[str, dict] = {}


def _new_draft(user, *, to: str, subject: str, html: str, text: str, attachment, sender: str | None, cc: str = "", attachments: list | None = None) -> dict:
    import uuid

    did = uuid.uuid4().hex
    _DRAFTS[did] = {"owner": user.OfficeStaffID, "to": to, "cc": cc, "subject": subject, "html": html, "text": text, "attachment": attachment,
                    "sender": sender, "attachments": list(attachments or [])}
    return {"id": did, "to": to, "cc": cc, "subject": subject, "html": html, "from": sender,
            "attachment": attachment[0] if attachment else None,
            # every attached file in Outlook's order: the report PDF first, then the timesheets (index for .../attachment?index=)
            "attachments": ([attachment[0]] if attachment else []) + [a[0] for a in attachments or []]}


def _draft(did: str, user) -> dict:
    d = _DRAFTS.get(did)
    if d is None or d["owner"] != user.OfficeStaffID:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This message is no longer open.")
    return d


@router.get("/email-drafts/{did}/attachment")
def email_draft_attachment(did: str, index: int = 0, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """Opening the attachment of an Outlook message under review."""
    from fastapi.responses import Response

    d = _draft(did, user)
    every = ([d["attachment"]] if d["attachment"] else []) + d.get("attachments", [])
    if not 0 <= index < len(every):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No attachment")
    name, data, maintype, subtype = every[index]
    return Response(data, media_type=f"{maintype}/{subtype}", headers={"Content-Disposition": f'inline; filename="{name}"'})


class DraftSendBody(BaseModel):
    to: str = Field(..., max_length=2000)
    cc: str | None = Field(None, max_length=2000)
    subject: str = Field("", max_length=1000)
    html: str = Field("", max_length=2_000_000)


@router.post("/email-drafts/{did}/send")
def email_draft_send(did: str, body: DraftSendBody, user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """The user presses Send on the reviewed Outlook message (with any changes made to To / Cc / Subject / the body)."""
    from .. import mailer

    d = _draft(did, user)
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    to = [x.strip() for x in body.to.split(";") if x.strip()]
    if not to:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "There must be at least one name or contact group in the To, Cc, or Bcc box.")
    cc = [x.strip() for x in (body.cc or "").split(";") if x.strip()]
    more = d.get("attachments") or []   # the timesheet files after the report PDF
    mailer.send(to, body.subject, d["text"], d["attachment"], html=body.html, sender=d["sender"], cc=cc or None,
                **({"attachments": more} if more else {}))
    _DRAFTS.pop(did, None)
    audit.record(user, "email.draft_sent", "email", None, None, {"to": to, "subject": body.subject}, summary=f"Sent: {body.subject}")
    return {"ok": True}


@router.delete("/email-drafts/{did}")
def email_draft_close(did: str, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """Closing the Outlook message without sending it (nothing is sent)."""
    _draft(did, user)
    _DRAFTS.pop(did, None)
    return {"ok": True}


@router.post("/sent/invoices/email")
def sent_invoices_email(body: SentEmailBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdEmailAllReadyInvoices_Click: every Ready To Invoice customer of the week gets rptInvoice (or rptInvoiceByJob)
    as a PDF with the due-date message, from the 'Invoice Customer' mailbox; then InvoiceSent, ReadyToInvoice = False,
    the sent stamps and InvoiceTotal = OpenBalance = CalcInvoiceTotal."""
    from .. import report_data as rd
    from .. import sent_forms as sf
    from ..access_reports import render

    we = week_ending(body.week)
    aw, ay = access_week_year(we)
    ready = [cw for cw in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay,
                                                                  m.CustomerWeek.ReadyToInvoice.is_(True))).scalars()]
    if not ready:
        return {"title": "Email All Ready Invoices Failed", "message": "There are no invoices that are ready to send."}
    custs = sorted((db.get(m.Customer, cw.CustomerID) for cw in ready), key=lambda c: c.CustBusName or "")
    missing = [c.CustBusName for c in custs if not sf.contacts(db, c.CustomerID, sf.TITLE_INVOICES)]
    if missing and not body.confirm_missing_contacts:
        return {"needs_confirm": "contacts", "title": "Missing Invoices Contact", "prompt":
                "These customers do not have an Invoices contact (with an email address) assigned.  An invoice cannot be automatically "
                "emailed to them:\r\n\r\n" + "".join(f"{n}\r\n" for n in missing) + "\r\n\r\nContinue with the other invoices anyway?"}
    sends = [(c, k) for c in custs for k in sorted(sf.contacts(db, c.CustomerID, sf.TITLE_INVOICES), key=lambda k: k.CustomerContactEmail or "")]
    if not sends:
        return {"title": "Email All Ready Invoices Failed", "message":
                "There are no invoices to email.  It could be that there are no customers with Invoices contacts that have email addresses."}
    if body.due_date is None or not body.due_time:
        return {"needs_date_time": True, "title": "Invoice Due Date and Time"}
    if not body.confirm_missing_files:
        files = [msg for c in custs if c.SendTimesheetsWithInvoice for msg in _timesheet_files(db, c.CustomerID, aw, ay, "invoice")]
        if files:
            return {"needs_confirm": "files", "title": "Missing File - Continue?", "prompt": files[0], "count": len(files)}
    _require_mail_and_pdf()
    sender, full, title = sf.email_user(db, "Invoice Customer")
    dd = body.due_date
    stem = f"Invoice Week Ending {we.month}-{we.day}-{we.year}"
    n = 0
    for c, k in sends:
        cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == c.CustomerID, m.CustomerWeek.AssignWeek == aw,
                                                     m.CustomerWeek.AssignYear == ay)).scalars().first()
        co = db.get(m.PullDownContractWithPayrollCo, cw.CustomerWeekContractWith_PayrollCoID) if cw.CustomerWeekContractWith_PayrollCoID else None
        html_body = (f"<P>Please find your invoice attached.  If you find a discrepancy, please contact our office no later than "
                     f'<B><FONT color="#2f3699">{body.due_time} on {dd.strftime("%A")}, {dd.month}/{dd.day}/{dd.year}</FONT></B>.  '
                     f'If we do not hear from you by <B><FONT color="#2f3699">{body.due_time}</FONT></B>, we will take it that you agree '
                     f"with all rates and hours billed.</P><P>Thank you for your business.</P><P>{full or ''}<BR>{title or ''}<BR>"
                     f"Mc Labor Sources, Inc.<BR>Phone {(co.PullDownContractWith_PayrollCoPhone or '') if co else ''}</P>")
        by_job = bool(c.TotalByJobInvoice)
        html = render(rd.invoice_report(db, "rptInvoiceByJob" if by_job else "rptInvoice"), rd.invoice_rows(db, c.CustomerID, aw, ay, by_job),
                      title="Invoice")
        subject = f"{c.CustBusName}, Invoice for Week Ending {we.month}/{we.day}/{we.year}"
        try:
            extra = _timesheets(db, c.CustomerID, aw, ay, "invoice")[1] if c.SendTimesheetsWithInvoice else None
            _send_pdf(k.CustomerContactEmail, subject, "Please find your invoice attached.", stem, html, html_body=html_body, sender=sender, extra=extra)
        except Exception:  # noqa: BLE001
            break
        total = sf.calc_invoice_total(db, c.CustomerID, ay, aw)
        cw.InvoiceSent, cw.ReadyToInvoice = True, False
        cw.InvoiceSentUserName, cw.InvoiceSentTimestamp = user.Initials, sf.now()
        cw.InvoiceTotal = cw.OpenBalance = total
        db.commit()
        n += 1
    audit.record(user, "invoice.email_ready", "tblCustomerWeeks", None, None, {"week": str(we), "sent": n}, summary=f"{n} invoices e-mailed")
    return {"title": "Email All Ready Invoices", "message": f"{n} of {len(sends)} emails were sent.", "sent": n}


class ReadyBody(BaseModel):
    week: date
    customer_id: int
    ready: bool


@router.post("/sent/invoices/ready")
def sent_invoices_ready(body: ReadyBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """txtReady_Click / txtNotReady_Click: only while the invoice is not already in that state and not sent."""
    aw, ay = access_week_year(week_ending(body.week))
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == body.customer_id, m.CustomerWeek.AssignWeek == aw,
                                                 m.CustomerWeek.AssignYear == ay)).scalars().first()
    if cw is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer week not found")
    if not cw.InvoiceSent and bool(cw.ReadyToInvoice) != body.ready:
        cw.ReadyToInvoice = body.ready
        cw.ReadyToInvoiceUserName = user.Initials if body.ready else None
        cw.ReadyToInvoiceTimestamp = datetime.now().replace(microsecond=0) if body.ready else None
        db.commit()
    return {"ReadyToInvoice": bool(cw.ReadyToInvoice)}


@router.post("/sent/invoices/set-all-ready")
def sent_invoices_set_all_ready(body: SentEmailBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSetAllUnsentInvoicesReady_Click -> qryCustomerWeeks_UpdateReadyToInvoiceTrue (after 'Continue?')."""
    aw, ay = access_week_year(week_ending(body.week))
    n = 0
    for cw in db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay)).scalars():
        if not cw.InvoiceSent and not cw.ReadyToInvoice:
            cw.ReadyToInvoice, cw.ReadyToInvoiceUserName, cw.ReadyToInvoiceTimestamp = True, user.Initials, datetime.now().replace(microsecond=0)
            n += 1
    db.commit()
    return {"updated": n}


@router.get("/sent/verify/report", response_class=HTMLResponse, dependencies=[Depends(customer_scope_guard)])
def sent_verify_report(week: date, customer_id: int, notes: str | None = Query(None, max_length=2000), due_date: date | None = None,
                       due_time: str | None = Query(None, max_length=20), db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdViewVerify_Click: rptVerifyWorkHours_VerifySent for the customer's whole week (SetFirstName "")."""
    from .. import report_data as rd
    from .. import sent_forms as sf
    from ..access_reports import render

    we = week_ending(week)
    aw, ay = access_week_year(we)
    ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == customer_id, m.Tracking.AssignWeek == aw,
                                             m.Tracking.AssignYear == ay)).scalars().all()
    _e, full, title = sf.email_user(db, "Verify Work Hours Customer")
    dd = datetime.combine(due_date, datetime.min.time()) if due_date else None
    return HTMLResponse(render(Report_load("rptVerifyWorkHours_VerifySent"), rd.holding_rows(db, ts), forms={"frmVerifySent!cboAdditionalNotes": notes or None},
                               funcs={"GetFirstName": lambda: "", "GetDATTime": lambda: due_time, "GetDATDate": lambda: dd,
                                      "GetDATDay": lambda: dd.strftime("%A") if dd else None,
                                      "GetPullDownEmailUserFullName": lambda _t: full, "GetPullDownEmailUserTitle": lambda _t: title},
                               title="Verify Work Hours"))


class ContractNoteBody(BaseModel):
    note: str | None = Field(None, max_length=4000)


@router.put("/contract-report/{customer_id}/note", dependencies=[Depends(customer_scope_guard)])
def contract_report_note(customer_id: int, body: ContractNoteBody, db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """txtContractReportNote_AfterUpdate: UPDATE tblCustomer SET ContractReportNote (Locked unless CustomerAllowEdit;
    the website's office login has the All Customers permission)."""
    c = db.get(m.Customer, customer_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    before = c.ContractReportNote
    c.ContractReportNote = body.note if (body.note or "").strip() else None
    db.commit()
    audit.record(user, "customer.contract_report_note", "tblCustomer", customer_id, {"ContractReportNote": before},
                 {"ContractReportNote": c.ContractReportNote}, summary="Contract report note")
    return {"ContractReportNote": c.ContractReportNote}


class ContractOpenBody(BaseModel):
    week: date
    customer_ids: list[int] = Field(..., max_length=2000)


@router.post("/contract-report/open")
def contract_report_open(body: ContractOpenBody, db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdAction_Click ("Open Current Contract"): for each selected customer (ORDER BY CustBusName) the sales
    contract link of its Contract With payroll company, or the 'Missing Contract Link' message."""
    from .. import contract_report as cr

    rows = [r for r in cr.holding_rows(db, week_ending(body.week)) if r["CustomerID"] in set(body.customer_ids)]
    if not rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please click the Select column for the Customers that you wish to select.")
    out = []
    for r in sorted((r for r in rows if r["ContractWith"] is not None), key=lambda r: r["CustBusName"] or ""):   # INNER JOIN the Local co list
        path = r.get(cr.contract_field(r["ContractWith"])) or ""
        if not path:
            out.append({"customer": r["CustBusName"], "link": None, "message":
                        f"There is not a {r['ContractWith']} contract link in the customer profile for {r['CustBusName']}.  Skipping that contact."})
        else:
            out.append({"customer": r["CustBusName"], "link": path, "message": None})
    return {"results": out}


def require_company_records(db: Session, scope: set, rows) -> None:
    """Record-level company authorization (used by the writes that are prepared but not enabled): EVERY record must belong to a payroll company in `scope`; a record without a company,
    or of another company, refuses the WHOLE request with 403 (no partial change, and the answer does not say which record or company)."""
    for t in rows:
        if t.PayrollCoOnSiteID is None or t.PayrollCoOnSiteID not in scope:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this payroll company.")


# the six payroll-company-scoped forms: how the server re-derives their authorized rows (an export is revalidated against this, never against what the client says)
def _scoped_keys(db: Session, form: str, args: dict, scope: set) -> set[str]:
    from .. import onsite
    from .. import report_forms as rf

    def d(k):
        v = args.get(k)
        return date.fromisoformat(str(v)[:10]) if v else None
    if form == "Check Weekly Rates":
        rows = rf.check_weekly_rates(db, week_ending(d("week") or date.today()), scope)["rows"]
    elif form in ("Employee Hours By Week Report", "Employee Hours By Month Report"):
        rows = rf.employee_hours(db, "week" if form.endswith("Week Report") else "month", int(args.get("year")), args.get("quarter") or None, d("start"), d("end"),
                                 args.get("hours_type") or "Regular Hours", args.get("work_hours") or None, scope)
    elif form == "Full-Time Employees by Month":
        rows = rf.full_time_employees_by_month(db, int(args.get("year")), scope)["rows"]
    elif form == "Employees On Site":
        rows = onsite.rows(db, d("start"), d("end"), scope)[0]
    elif form == "Job Employees":
        rows = rf.job_employees(db, scope)
    elif form == "Multiple Jobs":
        rows = rf.multiple_jobs(db, week_ending(d("week") or date.today()), scope)
    elif form in ("Sick Hours Report", "Vacation Hours Report"):
        from .. import search_forms as sf

        yr = str(args.get("year") or "*")
        co = int(args.get("payroll_co_id") or 0)
        if co and co not in scope:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this payroll company.")
        rows = (sf.sick_hours(db, yr, co, tuple(x for x in str(args.get("fill") or "").split(",") if x), permitted=scope)["rows"] if form == "Sick Hours Report"
                else sf.vacation_hours(db, yr, co, permitted=scope)["rows"])
    elif form == "Employee Work History":
        from .. import assigned_modes as am

        eid = int(args.get("employee_id") or 0)
        if not _quick_search_visible(db, eid, scope):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This export contains records outside the payroll companies you may see.")
        rows = am.work_history(db, eid, week_ending(d("start")) if d("start") else None, week_ending(d("end")) if d("end") else None, int(args.get("adjustments") or 1), scope)
    elif form == "Assigned Employee Search":
        from .. import assigned_modes as am

        md = str(args.get("mode"))
        if md in ("job_app", "mls", "tsheets"):
            rows = _assigned_rows(db, md, d("start"), d("end"), scope)
        else:
            we = week_ending(d("week") or date.today())
            s0, e0 = d("start"), d("end")
            if md == "Deleted Employees Tracking" and (s0 is None or e0 is None):
                vs = args.get("current_week_vs")
                s0, e0 = am.weeks_from_current_week_vs(we, vs if vs in am.CURRENT_WEEK_VS else am.CURRENT_WEEK_VS[0])
            if md not in am.MODES:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown export scope.")
            rows = am.rows_for(db, md, week_end=we, work_date=d("work_date"), start=s0, end=e0, permitted=scope)
    elif form == "Employee Quick Search":
        allowed_e = scope
        comp = _employee_companies(db)
        rows = [{"key": str(e.EmployeeID)} for e in db.execute(select(m.Employee)).scalars() if allowed_e and (comp.get(e.EmployeeID) is None or comp[e.EmployeeID] & allowed_e)]
    elif form == "WCC Payroll Report":
        from .. import wccreport

        rows = wccreport.refresh(db, None, start=d("start"), end=d("end"), state_ids=[int(x) for x in args.get("state_ids", [])], payroll_co_ids=[int(x) for x in args.get("payroll_co_ids", [])],
                                 address_state_type=int(args.get("address_state_type") or 2), adjust_ny=bool(args.get("adjust_ny")), no_employee_exclusions=bool(args.get("no_employee_exclusions")),
                                 updates=[int(x) for x in args.get("updates", [])], permitted=scope)
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown export scope.")
    return {str(r["key"]) for r in rows}


SCOPED_EXPORT_TITLES = {"Check Weekly Rates", "Employee Hours By Week Report", "Employee Hours By Month Report", "Full-Time Employees by Month", "Employees On Site Per Week Report",
                        "Job Employees", "Multiple Jobs per Employee", "Employee Quick Search", "WCC Payroll / Sales Report By Customer"}


class ExportScope(BaseModel):
    form: str = Field(..., max_length=80)
    args: dict[str, Any] = Field(default_factory=dict)
    keys: list[str] = Field(..., max_length=20000)          # the record keys of the exported rows, in order


class ExportBody(BaseModel):
    view: str | None = Field(None, max_length=100)
    title: str | None = Field(None, max_length=100)     # frmContractReportSearch: two rows inserted, A1 = the form's OpenArgs
    preamble: list[list[str | None]] | None = Field(None, max_length=10)   # rows Access inserts above the headers (ReportDateSE titles)
    headers: list[str] = Field(..., max_length=300)
    rows: list[list[str | float | int | bool | None]] = Field(..., max_length=20000)
    scope: ExportScope | None = None                    # REQUIRED for the payroll-company-scoped forms (revalidated here, see assigned_export)


@router.post("/assigned-search/export")
def assigned_export(request: Request, body: ExportBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdExportView_Click -> ExportView: the visible columns of the saved view, in its order, over the
    datasheet's filtered and sorted records, written to ExportView.xlsx (the page sends what it shows).

    The payroll-company-scoped forms (Check Weekly Rates, Employee Hours, Full-Time by Month, Employees On Site, Job Employees, Multiple Jobs) send `scope`: the server re-establishes the
    caller's company scope (403 for a session that cannot be tied to a person), re-derives the rows that scope may see and refuses (403, generic message) an export containing any record outside
    it or a different number of rows than keys. The client's keys / rows are never proof of authorization. An export that names one of these forms (title / preamble) without `scope` is refused."""
    from fastapi.responses import Response

    from ..xlsx_writer import workbook

    first_cell = (body.preamble[0][0] if body.preamble and body.preamble[0] else None) or body.title
    if body.scope is not None:
        scope = payroll_scope_both(request, db, user) if body.scope.form in ("Employee Quick Search", "WCC Payroll Report", "Assigned Employee Search", "Sick Hours Report", "Vacation Hours Report", "Employee Work History") else payroll_scope(request, db, user)
        allowed = _scoped_keys(db, body.scope.form, dict(body.scope.args), scope)
        if len(body.scope.keys) != len(body.rows) or any(k not in allowed for k in body.scope.keys):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This export contains records outside the payroll companies you may see.")
    elif first_cell in SCOPED_EXPORT_TITLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This export must be generated from the signed-in session's payroll-company scope.")
    if not body.view:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a view before attempting to Export.")
    if getattr(request.state, "strip_financial", False):
        # the shared password's export carries no financial column, whatever the page sent (the page's own data was already withheld; this also stops a hand-made request)
        from .. import financial_policy as _fp

        keep = [i for i, h in enumerate(body.headers) if not _fp.is_financial_header(h)]
        if len(keep) != len(body.headers):
            body.headers = [body.headers[i] for i in keep]
            body.rows = [[r[i] for i in keep if i < len(r)] for r in body.rows]
    if body.preamble:
        pre = [list(r) for r in body.preamble]
        return Response(workbook("ExportView", pre[0], pre[1:] + [body.headers] + body.rows),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="ExportView.xlsx"'})
    if body.title:
        from ..xlsx_writer import workbook_titled
        return Response(workbook_titled("ExportView", body.title, body.headers, body.rows),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="ExportView.xlsx"'})
    return Response(workbook("ExportView", body.headers, body.rows),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="ExportView.xlsx"'})


class SelectedRows(BaseModel):
    tracking_ids: list[int] = Field(..., max_length=2000)          # the holding rows with ActionSelect = 'X'


@router.post("/assigned-search/live-check")
def assigned_live_check(request: Request, body: SelectedRows, send: bool = True, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSendLiveCheck_Click / cmdNoLiveCheck_Click: a 'Send Live Check' payroll adjustment of 0 and
    tblTracking.SendLiveCheckColor = 'Red' for the employee's week (or both removed)."""
    rows = [t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None]
    require_company_records(db, payroll_scope_both(request, db, user), rows)      # every selected record must belong to a permitted company, else nothing happens
    rows = [t for t in rows if (t.SendLiveCheckColor is None) == send]       # SendLiveCheck Is Null / = 'X'
    if not rows:
        if send:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Please check mark the employees that you wish to send a live check to by clicking in the Select column.  "
                                "Only employees without a Send Live Check check mark will be considered.")
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Please check mark the employees that you wish remove sending a live check to by clicking in the Select column.  "
                            "Only employees with an existing Send Live Check check mark will be considered.")
    now = datetime.now()
    for t in rows:
        week = select(m.Tracking).where(m.Tracking.EmployeeID == t.EmployeeID, m.Tracking.AssignWeek == t.AssignWeek,
                                         m.Tracking.AssignYear == t.AssignYear)
        we = t.WeekEndingDate.date() if isinstance(t.WeekEndingDate, datetime) else t.WeekEndingDate
        if send:
            db.add(m.PayrollAdjustment(EmployeeID=t.EmployeeID, WeekEndingDate=we, AssignWeek=t.AssignWeek, AssignYear=t.AssignYear,
                                       PayrollAdjustmentNote="Send Live Check", PayrollAdjustmentAmount=0,
                                       PayrollAdjustmentUserName=user.Initials, PayrollAdjustmentTimestamp=now))
        else:
            for a in db.execute(select(m.PayrollAdjustment).where(m.PayrollAdjustment.EmployeeID == t.EmployeeID,
                                                                  m.PayrollAdjustment.WeekEndingDate == we,
                                                                  m.PayrollAdjustment.PayrollAdjustmentNote == "Send Live Check")).scalars():
                db.delete(a)
        for x in db.execute(week).scalars():
            x.SendLiveCheckColor = "Red" if send else None
    db.commit()
    n = len(rows)
    who = "1 employee" if n == 1 else f"{n} employees"
    audit.record(user, "tracking.live_check", "tblTracking", rows[0].TrackingID, None, {"send": send, "tracking_ids": [t.TrackingID for t in rows]},
                 summary=f"Send Live Check {'set' if send else 'removed'} for {who}")
    return {"count": n, "title": "Send Live Check" if send else "No Live Check",
            "message": f"Send Live Check has been {'set' if send else 'removed'} for {who}."}


class HLBody(BaseModel):
    tracking_id: int
    field: str = Field(..., pattern="^(HLinkTimesheet|HLinkTimesheetCV)$")      # the HL / HL CV field the cursor is on
    color: str | None = Field(None, pattern="^(White|Yellow|Green|Orange|Purple|Blue|Red)$")   # None = clear / Blank


@router.post("/assigned-search/hl-color")
def assigned_hl_color(request: Request, body: HLBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """SetHLinkTimesheetColor: the color of the HL (HLinkTimesheetColor) or HL CV (HLinkTimesheetColorCV) link.
    A color on the HL field then runs AutoText2 (the page asks first, then calls /assigned-search/auto-text)."""
    t = db.get(m.Tracking, body.tracking_id) or _404()
    require_company_records(db, payroll_scope_both(request, db, user), [t])
    setattr(t, "HLinkTimesheetColor" if body.field == "HLinkTimesheet" else "HLinkTimesheetColorCV", body.color)
    db.commit()
    return {"auto_text": body.field == "HLinkTimesheet" and body.color is not None}


@router.post("/assigned-search/clear-hl")
def assigned_clear_hl(request: Request, body: HLBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdClearHL_Click (after 'This will remove the hyperlink value that you have selected.  Continue?'):
    UPDATE tblTracking SET <HLinkTimesheet | HLinkTimesheetCV> = Null."""
    t = db.get(m.Tracking, body.tracking_id) or _404()
    require_company_records(db, payroll_scope_both(request, db, user), [t])
    before = getattr(t, body.field)
    setattr(t, body.field, None)
    db.commit()
    audit.record(user, "tracking.clear_hl", "tblTracking", t.TrackingID, {body.field: before}, {body.field: None}, summary="Clear HL")
    return {"ok": True}


def _404():
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found")


def _time_text_body(template: str, e, cust_name, site_name, reg, ot) -> str:
    def nz(v):
        return "0" if v is None else (str(int(v)) if float(v).is_integer() else str(float(v)))
    b = (template or "").replace("[Employee First Name]", e.EmFirstName or "")
    b = b.replace("[Customer]", cust_name or "").replace("[Job Name]", site_name or "")
    return b.replace("[Regular Hours]", nz(reg)).replace("[Overtime Hours]", nz(ot))


def _append_time_text(t, num: int, user_date: str) -> None:
    t.TimeTextSummary = str(num) if t.TimeTextSummary is None else f"{t.TimeTextSummary},{num}"
    t.TimeTextUserDate = user_date if t.TimeTextUserDate is None else f"{t.TimeTextUserDate}, {user_date}"


def _access_now() -> str:
    n = datetime.now()
    h = n.hour % 12 or 12
    return f"{n.month}/{n.day}/{n.year} {h}:{n.minute:02d}:{n.second:02d} {'AM' if n.hour < 12 else 'PM'}"


def _sender(db: Session) -> str | None:
    """GetPullDownEmailUserEmail("Timesheet Text Employee")."""
    u = db.execute(select(m.PullDownEmailUser).where(m.PullDownEmailUser.PullDownEmailUserType == "Timesheet Text Employee")
                   .order_by(m.PullDownEmailUser.PullDownEmailUserSort)).scalars().first()
    return u.PullDownEmailUserEmail if u else None


class AutoTextBody(BaseModel):
    tracking_id: int
    confirm: bool = False


@router.post("/assigned-search/auto-text")
def assigned_auto_text(request: Request, body: AutoTextBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """AutoText2 (time text 8) after a color is put on the HL field."""
    from .. import mailer

    num = 8
    t = db.get(m.Tracking, body.tracking_id) or _404()
    require_company_records(db, payroll_scope_both(request, db, user), [t])
    e, c = t.employee, t.customer
    if not (c and c.UseTextA):
        return {"title": "Cannot Text", "message": f"The customer {c.CustBusName if c else ''} does not allow hours/timesheet texts."}
    if not (e and e.TextMsgAddress):
        return {"title": f"Auto Hours/Timesheet Text {num} Failed", "message": f"{e.EmFirstName} {e.EmLastName} does not have a text address."}
    if not e.EmUseTextA:
        return {"title": f"Auto Hours/Timesheet Text {num} Failed",
                "message": f"{e.EmFirstName} {e.EmLastName} does not allow timesheet hyperlink texts."}
    if not body.confirm:
        return {"needs_confirm": True, "title": "Send Text?", "prompt": f"Send a timesheet text to {e.EmFirstName} {e.EmLastName}?"}
    tmpl = db.execute(select(m.PullDownTimeText).where(m.PullDownTimeText.PullDownTimeTextSort == num)).scalars().first()
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    text = _time_text_body(tmpl.PullDownTimeText if tmpl else "", e, c.CustBusName, t.project.SiteName if t.project else None,
                           t.RegularHours, t.OvertimeHours)
    try:
        mailer.send([e.TextMsgAddress], "", text)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The e-mail service refused the message: {exc}")
    _append_time_text(t, num, f"{num} {user.Initials} {_access_now()}")
    t.AutoTextTimestamp2 = datetime.now()
    t.AutoTextUserName2 = user.Initials
    db.commit()
    return {"title": f"Auto HL Text {num}", "message": "Text was sent."}


class SendTextBody(BaseModel):
    tracking_ids: list[int] = Field(..., max_length=2000)
    freehand: str | None = Field(None, max_length=2000)        # fraSendAsText = 1: txtSendAsText
    time_text_id: int | None = None                           # fraSendAsText = 2: cboTimeText
    confirm: bool = False


@router.post("/assigned-search/send-text")
def assigned_send_text(request: Request, body: SendTextBody, freehand: bool = True, db: Session = Depends(get_db),
                       user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdSendAsText_Click: FreeHandText (fraSendAsText = 1) or TimeText (fraSendAsText = 2), sent from the
    'Timesheet Text Employee' mailbox (T Sheets HL modes)."""
    from .. import mailer

    picked = [t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None and t.employee is not None]
    require_company_records(db, payroll_scope_both(request, db, user), picked)        # a text goes to employees only of permitted companies
    sender = _sender(db)
    if freehand:
        if not (body.freehand or "").strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please enter a text message to send.")
        rows = [t for t in picked if t.employee.TextMsgAddress]
        if not rows:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Please select some employees using the Select column.  Each employee must have a text address.")
        if not mailer.configured():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
        n = 0
        for t in rows:
            e = t.employee
            subject = f"{(e.EmFirstName or '')[:1]} {e.EmLastName or ''}: {((t.customer.CustBusName if t.customer else '') or '')[:7]}"
            try:
                mailer.send([e.TextMsgAddress], subject, body.freehand, sender=sender)
                n += 1
            except Exception:  # noqa: BLE001 - SendOutlookMessage returns False; the count shows what went out
                pass
        return {"title": "Send as Text", "message": "1 text was sent." if n == 1 else f"{n} texts were sent.", "sent": n}
    tmpl = db.get(m.PullDownTimeText, body.time_text_id) if body.time_text_id else None
    if tmpl is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a text message to send.")
    num = tmpl.PullDownTimeTextSort
    if not picked:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select some employees using the Select column.")
    no_addr = [t for t in picked if not t.employee.TextMsgAddress]
    no_em = [t for t in picked if not t.employee.EmUseTextA]
    no_cust = [t for t in picked if not (t.customer and t.customer.UseTextA)]
    if not body.confirm and (no_addr or no_em or no_cust):
        def names(ts, cust=False):
            return "".join((f"{t.customer.CustBusName if t.customer else ''}: " if cust else "") + f"{t.employee.EmFirstName} {t.employee.EmLastName}\r\n" for t in ts)
        p = ""
        if no_addr:
            p += "These selected employees do not have a Text Message Address:\r\n" + names(no_addr) + "\r\n\r\n"
        if no_em:
            p += "These selected employees do not allow time text messages:\r\n" + names(no_em) + "\r\n\r\n"
        if no_cust:
            p += "These selected employees worked for customers that do not allow time text messages:\r\n" + names(no_cust, True) + "\r\n\r\n"
        return {"needs_confirm": True, "title": "Text Issues - Continue?", "prompt": p + "Continue?"}
    ok = [t for t in picked if t.employee.TextMsgAddress and t.employee.EmUseTextA and t.customer and t.customer.UseTextA]
    if ok and not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    user_date = f"{num} {user.Initials} {_access_now()}"
    n = 0
    for t in ok:
        e = t.employee
        text = _time_text_body(tmpl.PullDownTimeText, e, t.customer.CustBusName, t.project.SiteName if t.project else None,
                               t.RegularHours, t.OvertimeHours)
        try:
            mailer.send([e.TextMsgAddress], "", text, sender=sender)
        except Exception:  # noqa: BLE001
            continue
        _append_time_text(t, num, user_date)
        n += 1
    db.commit()
    return {"title": f"Hours/Timesheet Text {num}", "message": "1 text was sent." if n == 1 else f"{n} texts were sent.", "sent": n}


class TimeTextBody(BaseModel):
    customer_id: int
    tracking_ids: list[int] = Field(default_factory=list, max_length=2000)   # the Select column (ActionSelect = 'X')
    time_text_id: int | None = None                                           # cboTimeText
    confirm: bool = False


@router.post("/time-text")
def this_week_time_text(body: TimeTextBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingEdit cmdTimeText_Click (Employees page): the Hours/Timesheet Text chosen in cboTimeText, to the selected
    employees, from the default mailbox (SendOutlookMessage without an account); appends TimeTextSummary / TimeTextUserDate."""
    from .. import mailer

    c = db.get(m.Customer, body.customer_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    hc = (db.get(m.Customer, c.FlagshipCustomerID) if c.FlagshipCustomerID else None) or c   # chkUseTextA loads from the flagship
    if not hc.UseTextA:
        return {"title": "Cannot Text", "message": f"The customer {c.CustBusName} does not allow hours/timesheet texts.", "sent": 0}
    tmpl = db.get(m.PullDownTimeText, body.time_text_id) if body.time_text_id else None
    if tmpl is None:
        return {"title": "Missing Information", "message": "Please select a value for Hours/Timesheet Text.", "sent": 0}
    num = tmpl.PullDownTimeTextSort                                           # cboTimeText.Column(2)
    picked = [t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None and t.employee is not None]
    if not picked:
        return {"title": f"Hours/Timesheet Text {num} Failed", "message": "Please select some employees using the Select column.", "sent": 0}
    no_addr = [t for t in picked if not t.employee.TextMsgAddress]
    no_em = [t for t in picked if not t.employee.EmUseTextA]
    if not body.confirm and (no_addr or no_em):
        p = ""
        if no_addr:
            p += "These selected employees do not have a Text Message Address:\r\n" + "".join(f"{t.employee.EmFirstName} {t.employee.EmLastName}\r\n" for t in no_addr) + "\r\n\r\n"
        if no_em:
            p += "These selected employees do not allow time text messages:\r\n" + "".join(f"{t.employee.EmFirstName} {t.employee.EmLastName}\r\n" for t in no_em) + "\r\n\r\n"
        return {"needs_confirm": True, "title": "Text Issues - Continue?", "prompt": p + "Continue?"}
    ok = [t for t in picked if t.employee.TextMsgAddress and t.employee.EmUseTextA]
    if ok and not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    user_date = f"{num} {user.Initials} {_access_now()}"
    n = 0
    for t in ok:
        cust_name = getattr(t, "CustomerBusName", None) or (t.customer.CustBusName if t.customer else None)   # holding CustomerBusName
        site = getattr(t, "SiteName", None) or (t.project.SiteName if t.project else None)                     # holding SiteName
        text = _time_text_body(tmpl.PullDownTimeText, t.employee, cust_name, site, t.RegularHours, t.OvertimeHours)
        try:
            mailer.send([t.employee.TextMsgAddress], "", text)
        except Exception:  # noqa: BLE001 - SendOutlookMessage returned False: not counted, history not written
            continue
        _append_time_text(t, num, user_date)
        n += 1
    db.commit()
    return {"title": f"Hours/Timesheet Text {num}", "message": "1 text was sent." if n == 1 else f"{n} texts were sent.", "sent": n}


class HrsAutoTextBody(BaseModel):
    customer_id: int
    tracking_ids: list[int] = Field(default_factory=list, max_length=2000)   # rows whose Send Auto Text is "X"
    confirm: bool = False


@router.post("/hrs-autotext")
def this_week_hrs_autotext(body: HrsAutoTextBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingEdit cmdHrsAutoText_Click: Hours/Timesheet Text 4 to the rows marked in Send Auto Text. Rows without a text
    address or EmUseTextA lose their mark; a sent row loses its mark and gets AutoTextTimestamp1 / AutoTextUserName1 and the
    TimeTextSummary / TimeTextUserDate history. 'keep' = rows whose send failed (their mark stays)."""
    from .. import mailer

    c = db.get(m.Customer, body.customer_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    hc = (db.get(m.Customer, c.FlagshipCustomerID) if c.FlagshipCustomerID else None) or c
    if not hc.UseTextA:
        return {"title": "Cannot Text", "message": f"The customer {c.CustBusName} does not allow hours/timesheet texts.", "sent": 0, "keep": body.tracking_ids}
    num = 4                                                                   # intTimeTextNum = 4
    picked = [t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None and t.employee is not None]
    if not picked:
        return {"title": f"Hours/Timesheet Text {num} Failed", "message": "Please select some employees using Send Auto Text.", "sent": 0, "keep": []}
    no_addr = [t for t in picked if not t.employee.TextMsgAddress]
    no_em = [t for t in picked if not t.employee.EmUseTextA]
    if not body.confirm and (no_addr or no_em):
        p = ""
        if no_addr:
            p += "These selected employees do not have a Text Message Address:\r\n" + "".join(f"{t.employee.EmFirstName} {t.employee.EmLastName}\r\n" for t in no_addr) + "\r\n\r\n"
        if no_em:
            p += "These selected employees do not allow time text messages:\r\n" + "".join(f"{t.employee.EmFirstName} {t.employee.EmLastName}\r\n" for t in no_em) + "\r\n\r\n"
        return {"needs_confirm": True, "title": "Text Issues - Continue?", "prompt": p + "Continue?"}
    tmpl = db.execute(select(m.PullDownTimeText).where(m.PullDownTimeText.PullDownTimeTextSort == num)).scalars().first()
    ok = [t for t in picked if t.employee.TextMsgAddress and t.employee.EmUseTextA]
    if ok and not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    user_date = f"{num} {user.Initials} {_access_now()}"
    n, keep = 0, []
    for t in ok:
        cust_name = t.customer.CustBusName if t.customer else None
        site = t.project.SiteName if t.project else None
        text = _time_text_body(tmpl.PullDownTimeText if tmpl else "", t.employee, cust_name, site, t.RegularHours, t.OvertimeHours)
        try:
            mailer.send([t.employee.TextMsgAddress], "", text)
        except Exception:  # noqa: BLE001 - SendOutlookMessage returned False: the mark stays, nothing is written
            keep.append(t.TrackingID)
            continue
        _append_time_text(t, num, user_date)
        t.AutoTextTimestamp1, t.AutoTextUserName1 = datetime.now(), user.Initials
        n += 1
    db.commit()
    return {"title": f"Hours/Timesheet Text {num}", "message": "1 text was sent." if n == 1 else f"{n} texts were sent.", "sent": n, "keep": keep}


class SendAsTextBody(BaseModel):
    tracking_ids: list[int] = Field(default_factory=list, max_length=2000)   # the Select column
    text: str | None = Field(None, max_length=2000)                          # txtSendAsText


@router.post("/send-as-text")
def this_week_send_as_text(body: SendAsTextBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmTrackingEdit cmdSendAsText_Click (Employees page): txtSendAsText to every selected employee with a text address,
    no subject, the default mailbox; nothing is recorded on the assignment."""
    from .. import mailer

    if not (body.text or "").strip():
        return {"title": "Send as Text Failed", "message": "Please enter a text message to send.", "sent": 0}
    rows = [t for t in (db.get(m.Tracking, i) for i in body.tracking_ids) if t is not None and t.employee is not None and t.employee.TextMsgAddress]
    if not rows:
        return {"title": "Send as Text Failed", "message": "Please select some employees using the Select column.  Each employee must have a text address.", "sent": 0}
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    n = 0
    for t in rows:
        try:
            mailer.send([t.employee.TextMsgAddress], "", body.text)
            n += 1
        except Exception:  # noqa: BLE001 - SendOutlookMessage's result is not checked in Access either
            pass
    return {"title": "Send as Text", "message": "Texts were sent.", "sent": n}


class SalesmanReportBody(BaseModel):
    report: str = Field(..., pattern="^(hours|tsheets)$")
    salesman_id: int | None = None
    start: date
    end: date
    preview: bool = False


def _salesman_report(db: Session, body: SalesmanReportBody, scope: set | None = None) -> tuple[str, str, list[dict]]:
    name = "rptAllHoursNotIn" if body.report == "hours" else "rptAllTSheetsNotIn"
    rows = [r for r in _assigned_rows(db, "tsheets", body.start, body.end, scope) if r.get("SalesmanID") == body.salesman_id]
    if body.report == "hours":
        rows = [r for r in rows if all(r[f"{d}Hours"] is None for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"))]
    else:
        rows = [r for r in rows if r["FilterID"] == 0]                         # WHERE FilterID = False
    out = []
    for r in rows:                                                             # LEFT JOIN tblEmployeeNotes (employee, customer, week)
        we = r["WeekEndingDate"]
        notes = db.execute(select(m.EmployeeNote.EmployeeNote).where(
            m.EmployeeNote.EmployeeID == r["EmployeeID"], m.EmployeeNote.EmployeeNoteCustomerID == r["CustomerID"],
            m.EmployeeNote.EmployeeNoteWeekEndingDate == datetime.combine(we, datetime.min.time()))).scalars().all() or [None]
        out += [{**r, "EmployeeNote": n} for n in notes]
    return name, ("All Hours Not In" if body.report == "hours" else "All T Sheets Not In"), out


@router.post("/assigned-search/email-salesman")
def assigned_email_salesman(request: Request, body: SalesmanReportBody, db: Session = Depends(get_db),
                            user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """EmailReportToSalesman("rptAllHoursNotIn" | "rptAllTSheetsNotIn") for cboSelectSalesmanID: the report is the
    message body and is attached as a PDF (strFileName = "<title>.PDF")."""
    from .. import mailer
    from ..access_reports import Report, render

    if body.salesman_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select a Salesperson.")
    sm = db.get(m.PullDownSalesman, body.salesman_id)
    name, title, rows = _salesman_report(db, body, payroll_scope_both(request, db, user))
    html = render(Report(Report.load(name)), rows, title=title)
    if body.preview:
        return HTMLResponse(html)
    if sm is None or not (sm.PullDownSalesmanEmail or "").strip():
        label = next((r["Salesman"] for r in rows if r.get("Salesman")), None) or (f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}" if sm else "")
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{label} does not have an email address.  The report cannot be emailed.")
    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    subject = f"{title} Report"
    from .. import pdf
    if not pdf.available():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, pdf.MISSING)
    try:
        mailer.send([sm.PullDownSalesmanEmail.strip()], subject, title, pdf.attachment(title, html), html=html)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The e-mail service refused the message: {exc}")
    audit.record(user, "tracking.email_salesman", "tblPullDownSalesman", sm.PullDownSalesmanID, None,
                 {"report": name, "start": str(body.start), "end": str(body.end)}, summary=f"{title} e-mailed")
    return {"message": "Email was sent.", "rows": len(rows)}


@router.get("/assigned-search/mls-report", response_class=HTMLResponse)
def assigned_search_mls_report(request: Request, keys: str | None = None, db: Session = Depends(get_db),
                               user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdReport_Click (MLS Job App Problems): rptJobAppProblemsMLS over the datasheet's filtered rows - re-derived on the server for the caller's companies; the client's keys can only narrow it."""
    from ..access_reports import Report, render

    rows = _assigned_rows(db, "mls", None, None, payroll_scope_both(request, db, user))
    if keys is not None:
        wanted = set(keys.split(","))
        rows = [r for r in rows if r["key"] in wanted]
    return HTMLResponse(render(Report(Report.load("rptJobAppProblemsMLS")), rows, title="MLS Job App Problems"))


@router.get("/assigned-search/deleted-report", response_class=HTMLResponse)
def assigned_search_deleted_report(request: Request, week: date | None = None, current_week_vs: str | None = None, keys: str | None = None, db: Session = Depends(get_db),
                                   user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdReport_Click (Deleted Employees / Deleted Employees Tracking): rptDeletedEmployees over the datasheet's filtered rows (its record source is tblAssignedEmployeeSearchHolding)."""
    from .. import assigned_modes as am
    from ..access_reports import Report, render

    we = week_ending(week or date.today())
    vs = current_week_vs if current_week_vs in am.CURRENT_WEEK_VS else am.CURRENT_WEEK_VS[0]
    start, end = am.weeks_from_current_week_vs(we, vs)
    rows = am.rows_for(db, "Deleted Employees Tracking", week_end=we, work_date=None, start=start, end=end, permitted=payroll_scope_both(request, db, user))
    if keys is not None:
        wanted = set(keys.split(","))
        rows = [r for r in rows if str(r["key"]) in wanted]
    return HTMLResponse(render(Report(Report.load("rptDeletedEmployees")), rows, title="Deleted Employees"))


REPORT_NAMES = {"invoice", "schedule", "timesheet", "verify"}


@router.get("/report/{name}", response_class=HTMLResponse, dependencies=[Depends(customer_scope_guard)])
def tracking_report(name: str, week: date = Query(...), customer_id: int = Query(...), ids: str | None = None,
                    total_by_job: bool = False, show_rates: bool = False, show_cell: bool = False, show_hours: bool = False,
                    notes: str | None = Query(None, max_length=2000), due_date: date | None = None,
                    due_time: str | None = Query(None, max_length=20), db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The This Week report previews, rendered from the office report layouts:
    invoice  = cmdViewInvoice (rptInvoice, or rptInvoiceByJob when Total By Job is checked)
    schedule = cmdViewSchedule (rptManpowerSchedule; Show Rates / Show Cell)
    timesheet= cmdViewTimesheet (rptTimesheet; Show Hours)
    verify   = cmdViewVHours (rptVerifyWorkHours over the Selected rows, due date/time + additional notes)"""
    from .. import report_data as rd
    from ..access_reports import render

    if name not in REPORT_NAMES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown report")
    we = week_ending(week)
    aw, ay = access_week_year(we)
    ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == customer_id, m.Tracking.WeekEndingDate == we)
                    .options(selectinload(m.Tracking.employee), selectinload(m.Tracking.project),
                             selectinload(m.Tracking.customer))).scalars().all()
    forms: dict = {}
    funcs: dict = {}
    if name == "invoice":
        report = rd.invoice_report(db, "rptInvoiceByJob" if total_by_job else "rptInvoice")
        rows = rd.invoice_rows(db, customer_id, aw, ay, total_by_job)
        title = "Invoice"
    elif name == "schedule":
        report = rd.schedule_report(show_rates, show_cell)
        rows = [r for r in rd.holding_rows(db, ts) if not r["Placeholder"]]
        forms["frmTrackingEdit!cboAdditionalNotesSchedule"] = notes or None
        title = "Manpower Schedule"
    elif name == "timesheet":
        report = rd.timesheet_report(show_hours)
        rows = rd.holding_rows(db, ts)
        title = "Timesheet"
    else:
        wanted = {int(x) for x in (ids or "").split(",") if x.strip().isdigit()}
        if not wanted:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Please select some employees before trying to view the Verify Hours report.")
        report = rd.verify_report()
        rows = [r for r in rd.holding_rows(db, ts) if r["TrackingID"] in wanted]
        forms["frmTrackingEdit!cboAdditionalNotes"] = notes or None
        dd = datetime.combine(due_date, datetime.min.time()) if due_date else None
        from .. import sent_forms as sf

        _e, eu_full, eu_title = sf.email_user(db, "Verify Work Hours Customer")   # GetPullDownEmailUserFullName / Title
        funcs.update({"GetFirstName": lambda: "", "GetDATTime": lambda: due_time, "GetDATDate": lambda: dd,
                      "GetDATDay": lambda: dd.strftime("%A") if dd else None,
                      "GetPullDownEmailUserFullName": lambda _t: eu_full,
                      "GetPullDownEmailUserTitle": lambda _t: eu_title})
        title = "Verify Work Hours"
    html = render(report, rows, forms=forms, funcs=funcs, title=title)
    audit.record(user, "report.view", "tblTracking", customer_id, None, {"report": name, "week": str(we), "rows": len(rows)},
                 summary=f"Viewed {title}")
    return HTMLResponse(html)


@router.get("/{tracking_id}", response_model=TrackingOut)
def get_tracking(tracking_id: int, db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    return tracking_out(_load(db, tracking_id))


@router.put("/{tracking_id}", response_model=TrackingOut)
def update_tracking(tracking_id: int, body: TrackingUpdate, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    t = _load(db, tracking_id, for_update=True)
    _refuse_locked(t.WeekEndingDate)
    data = body.model_dump(exclude_unset=True)
    if "WeekEndingDate" in data:
        _refuse_locked(week_ending(data["WeekEndingDate"]))  # nor may a record be moved INTO a locked week
    audit.require_version(t, data.pop("expected_version", None))
    before = audit.snapshot(t)
    _validate_refs(db, data)
    if "EmployeeID" in data and data["EmployeeID"] != t.EmployeeID:
        _employee_usable(db, data["EmployeeID"])
    _check_numbers(data)
    _DAY_FLAGS = ("SatStatusFlagID", "SunStatusFlagID", "MonStatusFlagID", "TueStatusFlagID",
                  "WedStatusFlagID", "ThuStatusFlagID", "FriStatusFlagID")
    validate_references(db, m.Tracking, {k: data.get(k) for k in ("PayrollCoOnSiteID",) + _DAY_FLAGS if k in data})
    if "WeekEndingDate" in data:
        we = week_ending(data["WeekEndingDate"])
        data["WeekEndingDate"] = we
        t.AssignWeek, t.AssignYear = access_week_year(we)
    # the Access StatusFlag_BeforeUpdate rules (frmTrackingEditHolding)
    red_id, ld_id = _access_flag_ids(db)
    changed_flags = {k: v for k, v in data.items() if k in _DAY_FLAGS and v != getattr(t, k)}
    for k, v in changed_flags.items():
        if v is not None and v == ld_id and not getattr(body, "_from_end", False):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "You may not change a status flag to LD.")   # StatusFlag_BeforeUpdate, word for word
        if v == 9:
            dup = db.execute(select(m.EmployeeNote.EmployeeNoteID).where(
                m.EmployeeNote.EmployeeID == t.EmployeeID, m.EmployeeNote.EmployeeNoteTypeID == 3,
                m.EmployeeNote.EmployeeNoteCustomerID == t.CustomerID).limit(1)).first()
            if dup:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                    "There is already a First Day Not on Site for this employee at this customer.")
    regular_override = data.pop("RegularHours", None)
    for k, v in data.items():
        setattr(t, k, v)
    if any(k in data for k in ("EmployeeID", "ProjectID", "WeekEndingDate")):
        dup = db.execute(select(m.Tracking.TrackingID).where(m.Tracking.EmployeeID == t.EmployeeID, m.Tracking.ProjectID == t.ProjectID,
                                                             m.Tracking.WeekEndingDate == t.WeekEndingDate, m.Tracking.TrackingID != tracking_id)).first()
        if dup:
            raise HTTPException(status.HTTP_409_CONFLICT, "This employee is already assigned to that job for this week")
    recalc(db, t, regular_override=regular_override)
    notices = _flag_side_effects(db, t, changed_flags, user) if changed_flags else []
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="tracking.update", OfficeStaffActivityObjectID=tracking_id))
    db.commit()
    db.expire_all()
    t = _load(db, tracking_id)
    audit.record(user, "tracking.update", "tblTracking", tracking_id, before, audit.snapshot(t), summary=f"{t.employee.full_name if t.employee else ''} @ {t.project.SiteName if t.project else ''}")
    return tracking_out(t)


@router.delete("/{tracking_id}", status_code=204)
def delete_tracking(tracking_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    t = _load(db, tracking_id)
    _refuse_locked(t.WeekEndingDate)
    if t.TotalHours and not user.OfficeStaffCanDelete:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only users with delete rights can remove a week with hours entered")
    before = audit.snapshot(t)
    summary = f"{t.employee.full_name if t.employee else ''} @ {t.project.SiteName if t.project else ''} week ending {t.WeekEndingDate}"
    db.delete(t)
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="tracking.delete", OfficeStaffActivityObjectID=tracking_id))
    db.commit()
    audit.record(user, "tracking.delete", "tblTracking", tracking_id, before, None, summary=summary)




def _contract_problems(db: Session, week: date) -> dict:
    """frmTrackingEdit ShowContractProblems (run on a date change): only payroll company 4 (IPG) is checked - its initials give
    the suffix; customers with CustContractWith_PayrollCoID = 4 INNER JOIN their tblCustomerWeeks row of the week. Missing =
    the HLink column Is Null; Expired = the date < Date() (the office's local date)."""
    from zoneinfo import ZoneInfo

    out = {"missing_wc": False, "expired_wc": False, "missing_gl": False, "expired_gl": False, "missing_contract": False}
    pc4 = db.get(m.PullDownContractWithPayrollCo, 4)
    if pc4 is None:
        return out
    ini = pc4.PullDownContractWith_PayrollCoInitials or ""
    sx = "" if ini in ("", "GS") else ini.replace("&", "_")
    today = datetime.now(ZoneInfo("America/New_York")).date()
    custs = db.execute(select(m.Customer).join(m.CustomerWeek, m.CustomerWeek.CustomerID == m.Customer.CustomerID).where(
        m.Customer.CustContractWith_PayrollCoID == 4, m.CustomerWeek.WeekEndingDate == datetime.combine(week, datetime.min.time()))).scalars().all()
    for c in custs:
        wd, gd = getattr(c, f"WCxDate{sx}", None), getattr(c, f"GLxDate{sx}", None)
        out["missing_wc"] |= getattr(c, f"HLinkWCxDate{sx}", None) is None
        out["missing_gl"] |= getattr(c, f"HLinkGLxDate{sx}", None) is None
        out["missing_contract"] |= getattr(c, f"HLinkSalesContract{sx}", None) is None   # round 71: cmdContractReport red (FindFirst "HLSalesContract Is Null")
        out["expired_wc"] |= wd is not None and (wd.date() if isinstance(wd, datetime) else wd) < today
        out["expired_gl"] |= gd is not None and (gd.date() if isinstance(gd, datetime) else gd) < today
    return out


CONCURRENT_FORM = "frmTrackingEdit"


def _presence_permitted(db: Session, user) -> bool:
    """FeaturePermission(OfficeStaffID, "frmTrackingEdit", "txtConcurrentOfficeStaff", False): tblOfficeStaffPermission + tblFeature."""
    return bool(db.execute(select(m.Feature.FeatureID).join(m.OfficeStaffPermission, m.OfficeStaffPermission.FeatureID == m.Feature.FeatureID).where(
        m.OfficeStaffPermission.OfficeStaffID == user.OfficeStaffID, m.Feature.ObjectName == CONCURRENT_FORM,
        m.Feature.ControlName == "txtConcurrentOfficeStaff", m.Feature.FeatureActive.is_(True)).limit(1)).first())


@router.post("/presence", dependencies=[Depends(customer_scope_guard)])
def screen_presence(customer_id: int | None = Query(None), week: date | None = Query(None), db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """basConcurrentOfficeStaff_Tracking.ConcurrentOfficeStaff_Tracking (cboCustomerSelectDropDown / txtAssignDate
    AfterUpdate): without the permission nothing is registered and the box is hidden; otherwise this user's
    tblConcurrentOfficeStaff rows for 'frmTrackingEdit' are deleted, then (customer and date given) the other users' Initials
    on that customer / week (ORDER BY Initials, no DISTINCT) -> "Users: AB, CD" / "No other users", and this user is added."""
    C = m.ConcurrentOfficeStaff
    if settings.search_only:
        # Round 66: the site is a search-only mirror - nothing is registered, deleted or committed (no insert, no delete). The box is shown disabled, empty, like a disabled Access box.
        return {"visible": _presence_permitted(db, user), "others": [], "value": None}
    if not _presence_permitted(db, user):
        return {"visible": False, "others": [], "value": None}
    db.execute(C.__table__.delete().where(C.ConcurrentOfficeStaffFormName == CONCURRENT_FORM, C.OfficeStaffID == user.OfficeStaffID))
    if customer_id is None or week is None:
        db.commit()
        return {"visible": True, "others": [], "value": None}
    we = datetime.combine(week_ending(week), datetime.min.time())
    others = [i or "" for (i,) in db.execute(select(C.Initials).where(C.ConcurrentOfficeStaffFormName == CONCURRENT_FORM, C.CustomerID == customer_id,
                                                                     C.WeekEndingDate == we).order_by(C.Initials)).all()]
    db.add(C(ConcurrentOfficeStaffFormName=CONCURRENT_FORM, OfficeStaffID=user.OfficeStaffID, Initials=user.Initials, CustomerID=customer_id, WeekEndingDate=we))
    db.commit()
    return {"visible": True, "others": others, "value": f"Users: {', '.join(others)}" if others else "No other users"}


@router.post("/presence/leave")
def screen_presence_leave(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """Form_Close: ConcurrentOfficeStaffDelete_Tracking when the box is visible - this user's 'frmTrackingEdit' rows."""
    C = m.ConcurrentOfficeStaff
    if settings.search_only:
        return {"ok": True}      # Round 66: search-only mirror - no delete, no commit
    if _presence_permitted(db, user):
        db.execute(C.__table__.delete().where(C.ConcurrentOfficeStaffFormName == CONCURRENT_FORM, C.OfficeStaffID == user.OfficeStaffID))
        db.commit()
    return {"ok": True}
