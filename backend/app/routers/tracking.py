from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import audit, webstore
from .. import models as m
from ..config import settings
from ..database import get_db
from ..integrity import validate_references
from ..schemas import Page, TrackingCreate, TrackingOut, TrackingSummary, TrackingUpdate
from ..search import DEFAULT_PAGE_SIZE, TRACKING_MAX_PAGE_SIZE, search_tracking, tracking_summary
from ..seed import access_week_year, week_ending
from ..security import require_feature

router = APIRouter(prefix="/api/tracking", tags=["tracking"])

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


def _refuse_locked(we) -> None:
    """Access makes the tracking screens read-only for a locked week (frmLockWeeks / tblCustomerWeeks.WeekLocked)."""
    d = we.date() if isinstance(we, datetime) else we
    if d is not None and webstore.week_is_locked(d):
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


@router.get("", response_model=Page[TrackingSummary])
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
    t.recompute()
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
        t.recompute()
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
@router.get("/edit-screen")
def edit_screen(week: date | None = Query(None), customer_id: int | None = Query(None),
                project_id: int | None = Query(None), db: Session = Depends(get_db),
                _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    we = week_ending(week or date.today())
    d = we.date() if isinstance(we, datetime) else we
    bounds = (m.Tracking.WeekEndingDate >= d) & (m.Tracking.WeekEndingDate < d + timedelta(days=1))

    # Assigned Cust drop-down: the customers with assignments this week (Access rebuilt the local
    # tblTrackingEditCustomerSelectDropDown the same way).
    cust_rows = db.execute(
        select(m.Customer.CustomerID, m.Customer.CustBusName, m.Customer.ContractOnFile, m.Customer.ContractDate)
        .join(m.Tracking, m.Tracking.CustomerID == m.Customer.CustomerID)
        .where(bounds).distinct().order_by(m.Customer.CustBusName)).all()
    customers = [{"CustomerID": c, "name": n, "contract_on_file": bool(cof), "contract_date": cd}
                 for c, n, cof, cd in cust_rows]

    # The OnSite button's payroll-company list (tblPullDownPayrollCoOnSite, mirrored).
    payroll_cos = [{"id": p.PullDownPayrollCoOnSiteID, "initials": p.PullDownPayrollCoOnSiteInitials,
                    "name": p.PullDownPayrollCoOnSiteName}
                   for p in db.execute(select(m.PullDownPayrollCoOnSite)
                                       .order_by(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteSort)).scalars()]

    projects = []
    if customer_id:
        proj_rows = db.execute(
            select(m.Project.ProjectID, m.Project.SiteName).join(m.Tracking, m.Tracking.ProjectID == m.Project.ProjectID)
            .where(bounds, m.Tracking.CustomerID == customer_id).distinct().order_by(m.Project.SiteName)).all()
        projects = [{"ProjectID": p, "SiteName": s} for p, s in proj_rows]

    def _wc_gl(c: m.Customer) -> tuple[date | None, date | None]:
        """The Access suffix rule: field name + payroll-co initials ('GS' and unknown -> no suffix, '&' -> '_')."""
        sfx = ""
        if c.CustContractWith_PayrollCoID:
            pc = db.get(m.PullDownContractWithPayrollCo, c.CustContractWith_PayrollCoID)
            ini = (pc.PullDownContractWith_PayrollCoInitials or "") if pc else ""
            if ini and ini != "GS":
                cand = ini.replace("&", "_")
                if hasattr(c, f"WCxDate{cand}"):
                    sfx = cand
        return getattr(c, f"WCxDate{sfx}", None) or c.WCxDate, getattr(c, f"GLxDate{sfx}", None) or c.GLxDate

    # WC / GL dates per assigned customer (the Missing/Expired WC/GL checks)
    cert_dates = {}
    for cr in customers:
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
            salesman = salesman_email = None
            if c.SalesmanID:
                s = db.get(m.PullDownSalesman, c.SalesmanID)
                if s is not None:
                    salesman = f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}".strip()
                    salesman_email = s.PullDownSalesmanEmail  # the Access salesmen send uses exactly this column
            contract_with = None
            if c.CustContractWith_PayrollCoID:
                pc = db.get(m.PullDownContractWithPayrollCo, c.CustContractWith_PayrollCoID)
                contract_with = pc.PullDownContractWith_PayrollCoName if pc else None
            wcx, glx = _wc_gl(c)
            # The QuickBooks figures, exactly as the Access VBA reads them (DMax Aging; OpenBalance of
            # the non-TOTAL summary row). tblQBOpenInvoices reaches the mirror through the existing AR
            # upload pipeline; where it is absent (the demo), the boxes stay empty like a fresh file.
            oldest_aging = total_owed = None
            qb = False
            try:
                from sqlalchemy import inspect as _sa_inspect, text as _sql

                if _sa_inspect(db.get_bind()).has_table("tblQBOpenInvoices"):
                    qb = True
                    oldest_aging = db.execute(_sql('SELECT MAX("Aging") FROM "tblQBOpenInvoices" WHERE "CustomerID" = :c'),
                                              {"c": customer_id}).scalar()
                    total_owed = db.execute(_sql('SELECT "OpenBalance" FROM "tblQBOpenInvoices" '
                                                 'WHERE "CustomerID" = :c AND "TotalDesc" IS NOT NULL '
                                                 "AND \"TotalDesc\" <> 'TOTAL'"), {"c": customer_id}).scalar()
            except Exception:  # noqa: BLE001 - the AR table is optional
                qb = False
            customer_info = {"name": c.CustBusName, "salesman": salesman, "salesman_email": salesman_email,
                             "contract_with": contract_with,
                             "contract_date": c.ContractDate, "wcx_date": wcx, "glx_date": glx,
                             "qb_available": qb, "oldest_invoice_aging": oldest_aging,
                             "total_owed": float(total_owed) if total_owed is not None else None}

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
    # The grid's row order, from FillTrackingEditHolding: project, grade, bill rate DESC, employee
    # name (ProjectSort is not an approved mirror column, so projects order by site name).
    records.sort(key=lambda t: ((t.project.SiteName if t.project else "") or "", t.Grade or "",
                                -float(t.BillRate or 0),
                                (t.employee.EmFirstName if t.employee else "") or "",
                                (t.employee.EmLastName if t.employee else "") or "",
                                (t.employee.EmMiddle if t.employee else "") or ""))
    # the Access "Emp Notes" column: 'Notes' with a per-employee count (tblEmployeeNotes is mirrored)
    emp_ids = {t.EmployeeID for t in records}
    notes_counts: dict[int, int] = {}
    if emp_ids:
        from sqlalchemy import func
        notes_counts = dict(db.execute(select(m.EmployeeNote.EmployeeID, func.count())
                                       .where(m.EmployeeNote.EmployeeID.in_(emp_ids))
                                       .group_by(m.EmployeeNote.EmployeeID)).all())
    s2_names = {r.PullDownS2ID: r.PullDownS2 for r in db.execute(select(m.PullDownS2)).scalars()}
    agency_names = {r.PullDownReferralAgencyID: r.PullDownReferralAgency
                    for r in db.execute(select(m.PullDownReferralAgency)).scalars()}
    rows = []
    total_hours = total_invoice = total_payroll = 0.0
    for t in records:
        e, p = t.employee, t.project
        total_hours += float(t.TotalHours or 0)
        total_invoice += float(t.InvoiceAmount or 0)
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
            "AccumulatedReferralEmployeeName": None,
            "AgencyReferralRatePerHr": t.AgencyReferralRatePerHr, "EmployeeReferralRatePerHr": t.EmployeeReferralRatePerHr,
            "ReferrerEmployee": None, "PullDownReferralAgency": agency_names.get(t.ReferralAgencyID),
            "CostPerHrWithOhWccCode": t.CostPerHrWithOhWccCode, "CostPerHrWithOhWccTracking": t.CostPerHrWithOhWccTracking,
            "TotalPayrollWccCode": t.TotalPayrollWccCode, "TotalPayrollWccTracking": t.TotalPayrollWccTracking,
            "TotalBenPerHr": t.TotalBenPerHr, "TotalBenAndReferralPerHr": t.TotalBenAndReferralPerHr,
            "TotalBenCostsPerWeek": t.TotalBenCostsPerWeek, "TotalReferralAndBenCostPerWeek": t.TotalReferralAndBenCostPerWeek,
            "TotalReferralCostPaidToAgent": t.TotalReferralCostPaidToAgent,
            "WccCodeProfit": t.WccCodeProfit, "WccTrackingProfit": t.WccTrackingProfit,
            "S2ID": s2_names.get(t.S2ID), "S2IDUserName": t.S2IDUserName, "S2IDTimestamp": t.S2IDTimestamp,
            "VerifySentUserName": t.VerifySentUserName, "VerifySentTimestamp": t.VerifySentTimestamp,
            "AutoTextUserName1": t.AutoTextUserName1, "AutoTextTimestamp1": t.AutoTextTimestamp1,
            "AutoTextUserName2": t.AutoTextUserName2, "AutoTextTimestamp2": t.AutoTextTimestamp2,
        }
        rows.append({
            "extra": {k: v for k, v in extra.items() if v is not None},
            "tracking_id": t.TrackingID, "version": audit.row_version(t),
            "customer_id": t.CustomerID, "project_id": t.ProjectID, "employee_id": t.EmployeeID,
            "payroll_initials": t.payroll_co_on_site.PullDownPayrollCoOnSiteInitials if t.payroll_co_on_site else None,
            "job": p.SiteName if p else None,
            "first": e.EmFirstName if e else None, "middle": e.EmMiddle if e else None,
            "last": e.EmLastName if e else None, "city": e.EmCity if e else None,
            "cell": e.EmMobilePhone if e else None,
            "wcc_state": p.SiteState if p else None, "wcc": t.WCC, "grade": t.Grade,
            "sent_email": bool(t.DirectionsSentEmail), "sent_text": bool(t.DirectionsSentText),
            "dir_verified": bool(t.DirVerified), "margin": t.CalcProfitMargin,
            "day_flags": {"sat": t.SatStatusFlagID, "sun": t.SunStatusFlagID, "mon": t.MonStatusFlagID,
                          "tue": t.TueStatusFlagID, "wed": t.WedStatusFlagID, "thu": t.ThuStatusFlagID,
                          "fri": t.FriStatusFlagID},
            "notes_count": notes_counts.get(t.EmployeeID, 0),
            "hours": {"sat": t.SatHours, "sun": t.SunHours, "mon": t.MonHours, "tue": t.TueHours,
                      "wed": t.WedHours, "thu": t.ThuHours, "fri": t.FriHours},
            "pay_rate": float(t.PayRate or 0), "bill_rate": float(t.BillRate or 0),
            "bill_rate_ot": float(t.BillRateOT or 0), "total_hours": float(t.TotalHours or 0),
            "invoice_amount": float(t.InvoiceAmount or 0),
            "assignment_user": t.AssignmentUserName, "assignment_ts": t.AssignmentTimestamp,
            "hours_note": t.HoursNote,
        })
    return {"week_ending": d, "locked": webstore.week_is_locked(d), "customers": customers,
            "projects": projects, "customer_info": customer_info, "status_flags": flags,
            "payroll_cos": payroll_cos, "jobapp_problem_employee_ids": problem_emp_ids,
            "rows": rows, "totals": {"total_hours": round(total_hours, 2), "total_invoice": round(total_invoice, 2),
                                     "total_payroll": round(total_payroll, 2)}}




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
        new.recompute()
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
    db.commit()
    audit.record(user, "tracking.copy_forward", "tblTracking", None, None,
                 {"from_week": str(we), "to_week": str(to_we), "copied": len(copied),
                  "skipped_existing": skipped_existing, "inactive_customers": inactive, "freed": freed},
                 summary=f"Copy Forward: {len(copied)} assignment(s) {we} -> {to_we}")
    return {"from_week": we, "to_week": to_we, "copied": len(copied),
            "skipped_existing": skipped_existing, "inactive_customers": inactive,
            "employees_freed": freed}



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
    for k, v in data.items():
        setattr(t, k, v)
    if any(k in data for k in ("EmployeeID", "ProjectID", "WeekEndingDate")):
        dup = db.execute(select(m.Tracking.TrackingID).where(m.Tracking.EmployeeID == t.EmployeeID, m.Tracking.ProjectID == t.ProjectID,
                                                             m.Tracking.WeekEndingDate == t.WeekEndingDate, m.Tracking.TrackingID != tracking_id)).first()
        if dup:
            raise HTTPException(status.HTTP_409_CONFLICT, "This employee is already assigned to that job for this week")
    t.recompute()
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


