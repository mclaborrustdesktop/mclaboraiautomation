from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import audit, derived
from .. import models as m
from ..config import settings
from ..database import get_db
from ..schemas import (
    EmployeeCreate, EmployeeNoteIn, EmployeeNoteOut, EmployeeOut, EmployeeSummary, EmployeeUpdate, Page, TrackingSummary,
)
from ..duplicates import blocking, find_employee_duplicates
from ..integrity import validate_references
from ..search import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, search_employees, tracking_summary
from ..security import require_feature

router = APIRouter(prefix="/api/employees", tags=["employees"])


class EmployeeDuplicateCheck(BaseModel):
    EmFirstName: str | None = None
    EmLastName: str | None = None
    EmMobilePhone: str | None = None
    EmHomePhone: str | None = None
    EmEmail: str | None = None
    EmDOB: date | None = None
    EmCity: str | None = None
    exclude_id: int | None = None


def _load(db: Session, employee_id: int, for_update: bool = False) -> m.Employee:
    """``for_update`` locks the row until the transaction ends, so two people saving at the same moment are
    serialised and the second one's version check sees the first one's change (PostgreSQL / SQL Server; SQLite ignores it)."""
    stmt = select(m.Employee)
    if for_update and settings.db_backend != "sqlite":
        stmt = stmt.with_for_update()
    e = db.execute(
        stmt
        .options(
            selectinload(m.Employee.status), selectinload(m.Employee.trade), selectinload(m.Employee.sub_trade1),
            selectinload(m.Employee.sub_trade2), selectinload(m.Employee.qualification), selectinload(m.Employee.experience),
            selectinload(m.Employee.payroll_co),
            selectinload(m.Employee.licenses).selectinload(m.EmployeeLicense.state),
            selectinload(m.Employee.licenses).selectinload(m.EmployeeLicense.trade),
            selectinload(m.Employee.licenses).selectinload(m.EmployeeLicense.license_type),
            selectinload(m.Employee.notes).selectinload(m.EmployeeNote.note_type),
        )
        .where(m.Employee.EmployeeID == employee_id)
    ).scalar_one_or_none()
    if e is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    return e


def employee_out(db: Session, e: m.Employee) -> EmployeeOut:
    recent = db.execute(
        select(m.Tracking)
        .options(selectinload(m.Tracking.customer), selectinload(m.Tracking.project), selectinload(m.Tracking.employee),
                 selectinload(m.Tracking.payroll_co_on_site))
        .where(m.Tracking.EmployeeID == e.EmployeeID)
        .order_by(m.Tracking.WeekEndingDate.desc())
        .limit(12)
    ).scalars().all()
    out = EmployeeOut.model_validate(e)
    out.status_name = e.status.PullDownEmployeeStatus if e.status else None
    out.trade_name = e.trade.PullDownTrade if e.trade else None
    out.sub_trade1_name = e.sub_trade1.PullDownTrade if e.sub_trade1 else None
    out.sub_trade2_name = e.sub_trade2.PullDownTrade if e.sub_trade2 else None
    out.qualification_name = e.qualification.PullDownQualification if e.qualification else None
    out.experience_name = e.experience.PullDownExperience if e.experience else None
    out.payroll_co_name = e.payroll_co.PullDownContractWith_PayrollCoName if e.payroll_co else None
    for lic_out, lic in zip(out.licenses, e.licenses):
        lic_out.state_code = lic.state.PullDownState if lic.state else None
        lic_out.trade_name = lic.trade.PullDownTrade if lic.trade else None
        lic_out.license_type_name = lic.license_type.PullDownLicenseType if lic.license_type else None
    for n_out, n in zip(out.notes, e.notes):
        n_out.note_type_name = n.note_type.PullDownEmployeeNoteType if n.note_type else None
    out.recent_assignments = [TrackingSummary(**tracking_summary(t)) for t in recent]
    out.version = audit.row_version(e, _children(e))
    return out


def _children(e: m.Employee) -> dict[str, list]:
    return {"licenses": list(e.licenses)}


@router.get("", response_model=Page[EmployeeSummary])
def list_employees(
    q: str | None = Query(None, description="Free text (name, city, notes)"),
    trade_id: int | None = None,
    status_id: int | None = None,
    state: str | None = None,
    city: str | None = None,
    zip: str | None = Query(None, max_length=10, description="ZIP code or its first digits"),
    available: bool | None = None,
    licensed: bool | None = None,
    min_years: int | None = None,
    sort: str = Query("name", pattern="^(name|newest|relevance|years|rate)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
    _: m.OfficeStaff = Depends(require_feature("employees.view")),
):
    filters = {k: v for k, v in dict(trade_id=trade_id, status_id=status_id, state=state, city=city, zip=zip, available=available,
                                     licensed=licensed, min_years=min_years).items() if v is not None}
    keywords = [t for t in (q or "").lower().split() if t]
    res = search_employees(db, filters, keywords, page, page_size, sort="relevance" if keywords and sort == "name" else sort, strict_keywords=True)
    return Page(items=res.items, total=res.total, page=page, page_size=page_size, facets=res.facets)


@router.post("", response_model=EmployeeOut, status_code=201)
def create_employee(body: EmployeeCreate, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("employees.edit"))):
    data = _drop_restricted(body.model_dump(exclude={"licenses", "allow_duplicate"}))
    validate_references(db, m.Employee, data)
    for lic in body.licenses:
        validate_references(db, m.EmployeeLicense, lic.model_dump())
    _sync_city(db, data, "EmStateCityID", "EmCity", "EmState")
    matches = blocking(find_employee_duplicates(db, data))
    if matches and not body.allow_duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, {"message": "This looks like an employee who is already on file.", "matches": matches})
    after = derived.prepare_employee(db, data)
    e = m.Employee(**data, EmEntryUserName=user.Initials)
    for lic in body.licenses:
        e.licenses.append(m.EmployeeLicense(**lic.model_dump()))
    db.add(e)
    db.flush()
    if after:
        after(e.EmployeeID)
    action = "employee.create.duplicate_confirmed" if matches else "employee.create"
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName=action, OfficeStaffActivityObjectID=e.EmployeeID))
    db.commit()
    e = _load(db, e.EmployeeID)
    audit.record(user, action, "tblEmployee", e.EmployeeID, None, audit.snapshot(e, _children(e)), summary=e.full_name)
    return employee_out(db, e)


@router.post("/check-duplicates")
def check_duplicates(body: EmployeeDuplicateCheck, db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("employees.view"))):
    """Likely/possible existing employees for the given name, phone, e-mail or DOB (used while typing a new record)."""
    data = body.model_dump(exclude={"exclude_id"})
    return {"matches": find_employee_duplicates(db, data, exclude_id=body.exclude_id)}




# ---------------------------------------------------------------------------
# The Access Employee Search (frmEmployeeSearch3 + sfrEmployeeSearch3Holding), extracted from the
# original front-end. The web page renders the form\'s real saved datasheet views
# (tblDatasheetColumnInfo, 138 views); this endpoint supplies the mirror\'s data for them with the
# exact SetFilter search semantics:
#   name    -> FullName Like *x*            cell  -> EmMobilePhone Like *digits*
#   email   -> EmEmail Like *x*             text  -> TextMsgAddress Like *x*
#   license -> EmployeeLicenseNumber Like *x* (tblEmployeeLicenses)
#   trade   -> EmTradeID or SubTrade1/2 (the Access form also checks SubTrade3/4 - not approved)
#   in_tracking/date_range -> the employee\'s last WeekEndingDate against the Access ranges
# The contact-person searches (EmployeeContact*) need tblEmployeeContacts, outside the approved sync.
@router.get("/search-screen")
def employee_search_screen(
    name: str | None = Query(None, max_length=80),
    cell: str | None = Query(None, max_length=40),
    email: str | None = Query(None, max_length=80),
    text: str | None = Query(None, max_length=80),
    license: str | None = Query(None, max_length=40),
    status_id: int | None = Query(None),
    trade_id: int | None = Query(None),
    in_tracking: str | None = Query(None, pattern="^(in|not)$"),
    date_range: str | None = Query(None, max_length=30),
    cities: str | None = Query(None, max_length=2000, description="comma list - the Access cluster filter (tblClusterCitiesLocal)"),
    contact: str | None = Query(None, max_length=80, description="contact-person name (tblEmployeeContacts)"),
    contact_cell: str | None = Query(None, max_length=40),
    contact_email: str | None = Query(None, max_length=80),
    contact_text: str | None = Query(None, max_length=80),
    call_number_id: int | None = Query(None, description="tblPullDownCallNumbers (the Call # Filter | 036)"),
    interview_number_id: int | None = Query(None),
    sort: str | None = Query(None, pattern="^(name|entry|week)$"),
    limit: int = Query(500, le=2000),
    db: Session = Depends(get_db),
    _: m.OfficeStaff = Depends(require_feature("employees.view")),
):
    from ..seed import week_ending as _we

    last_week = (
        select(m.Tracking.EmployeeID, func.max(m.Tracking.WeekEndingDate).label("lw"))
        .group_by(m.Tracking.EmployeeID).subquery()
    )
    q = (select(m.Employee, last_week.c.lw)
         .join(last_week, last_week.c.EmployeeID == m.Employee.EmployeeID, isouter=True))
    if name:
        q = q.where(func.lower(m.Employee.EmFirstName + " " + func.coalesce(m.Employee.EmLastName, "")).contains(name.lower().strip())
                    | func.lower(func.coalesce(m.Employee.EmLastName, "") + " " + m.Employee.EmFirstName).contains(name.lower().strip()))
    if cell:
        digits = "".join(ch for ch in cell if ch.isdigit())
        if digits:
            cleaned = m.Employee.EmMobilePhone
            for chx in "() -.":
                cleaned = func.replace(cleaned, chx, "")
            q = q.where(cleaned.contains(digits))
    if email:
        q = q.where(func.lower(func.coalesce(m.Employee.EmEmail, "")).contains(email.lower().strip()))
    if text:
        q = q.where(func.lower(func.coalesce(m.Employee.TextMsgAddress, "")).contains(text.lower().strip()))
    if license:
        lic = select(m.EmployeeLicense.EmployeeID).where(
            func.lower(func.coalesce(m.EmployeeLicense.EmployeeLicenseNumber, "")).contains(license.lower().strip()))
        q = q.where(m.Employee.EmployeeID.in_(lic))
    if status_id:
        q = q.where(m.Employee.EmEmployeeStatusID == status_id)
    if trade_id:
        q = q.where((m.Employee.EmTradeID == trade_id) | (m.Employee.SubTrade1ID == trade_id)
                    | (m.Employee.SubTrade2ID == trade_id))
    if cities:
        wanted = [c.strip().lower() for c in cities.split(",") if c.strip()][:200]
        if wanted:
            q = q.where(func.lower(func.coalesce(m.Employee.EmCity, "")).in_(wanted))
    # the Access contact-person searches (SetFilter: EmployeeContactName/Cell/Email/TextMsgAddress)
    if contact:
        sub = select(m.EmployeeContact.EmployeeID).where(func.lower(
            func.coalesce(m.EmployeeContact.EmployeeContactFName, "") + " "
            + func.coalesce(m.EmployeeContact.EmployeeContactLName, "")).contains(contact.lower().strip()))
        q = q.where(m.Employee.EmployeeID.in_(sub))
    if contact_cell:
        digits = "".join(ch for ch in contact_cell if ch.isdigit())
        if digits:
            cleaned = func.coalesce(m.EmployeeContact.EmployeeContactCell, "")
            for chx in "() -.":
                cleaned = func.replace(cleaned, chx, "")
            sub = select(m.EmployeeContact.EmployeeID).where(cleaned.startswith(digits))
            q = q.where(m.Employee.EmployeeID.in_(sub))
    if contact_email:
        sub = select(m.EmployeeContact.EmployeeID).where(
            func.lower(func.coalesce(m.EmployeeContact.EmployeeContactEmail, "")).contains(contact_email.lower().strip()))
        q = q.where(m.Employee.EmployeeID.in_(sub))
    if contact_text:
        sub = select(m.EmployeeContact.EmployeeID).where(
            func.lower(func.coalesce(m.EmployeeContact.EmployeeContactTextMsgAddress, "")).contains(contact_text.lower().strip()))
        q = q.where(m.Employee.EmployeeID.in_(sub))
    if call_number_id:
        q = q.where(m.Employee.CallNumberID == call_number_id)
    if interview_number_id:
        q = q.where(m.Employee.InterviewNumberID == interview_number_id)
    if in_tracking:
        from datetime import date as _date, timedelta as _td

        bound = None
        if date_range == "Present Week":
            bound = _we(_date.today())
        elif date_range == "In Last 2 Weeks":
            bound = _date.today() - _td(weeks=2)
        elif date_range == "In Last 1 Month":
            bound = _date.today() - _td(days=30)
        elif date_range == "In Last 3 Months":
            bound = _date.today() - _td(days=91)
        elif date_range == "In Last 6 Months":
            bound = _date.today() - _td(days=182)
        elif date_range == "In Last 12 Months":
            bound = _date.today() - _td(days=365)
        if in_tracking == "in":
            q = q.where(last_week.c.lw >= bound) if bound else q.where(last_week.c.lw.is_not(None))
        else:
            q = q.where(last_week.c.lw < bound) if bound else q.where(last_week.c.lw.is_(None))
    if sort == "entry":
        q = q.order_by(m.Employee.EmEntryDate.desc().nulls_last() if hasattr(m.Employee.EmEntryDate.desc(), "nulls_last") else m.Employee.EmEntryDate.desc())
    elif sort == "week":
        q = q.order_by(last_week.c.lw.desc())
    else:
        q = q.order_by(m.Employee.EmLastName, m.Employee.EmFirstName)
    total = db.execute(select(func.count()).select_from(q.subquery())).scalar() or 0
    found = db.execute(q.limit(limit)).all()

    # lookups the Access columns reference
    trades = {t.PullDownTradeID: t.PullDownTrade for t in db.execute(select(m.PullDownTrade)).scalars()}
    statuses = {s.PullDownEmployeeStatusID: s.PullDownEmployeeStatus
                for s in db.execute(select(m.PullDownEmployeeStatus)).scalars()}
    quals = {x.PullDownQualificationID: x.PullDownQualification
             for x in db.execute(select(m.PullDownQualification)).scalars()}
    exps = {x.PullDownExperienceID: x.PullDownExperience
            for x in db.execute(select(m.PullDownExperience)).scalars()}
    call_numbers = {c.PullDownCallNumberID: c.PullDownCallNumber
                    for c in db.execute(select(m.PullDownCallNumber)).scalars()}
    interview_numbers = {c.PullDownInterviewNumberID: c.PullDownInterviewNumber
                         for c in db.execute(select(m.PullDownInterviewNumber)).scalars()}
    emp_ids = [e.EmployeeID for e, _lw in found]
    lic_by_emp: dict[int, list[str]] = {}
    notes_count: dict[int, int] = {}
    contact_by_emp: dict[int, m.EmployeeContact] = {}
    last_action: dict[int, m.EmployeeContactHistory] = {}
    history_count: dict[int, int] = {}
    if emp_ids:
        for lic_row in db.execute(select(m.EmployeeLicense).where(m.EmployeeLicense.EmployeeID.in_(emp_ids))).scalars():
            if lic_row.EmployeeLicenseNumber:
                lic_by_emp.setdefault(lic_row.EmployeeID, []).append(lic_row.EmployeeLicenseNumber)
        for eid, cnt in db.execute(select(m.EmployeeNote.EmployeeID, func.count())
                                   .where(m.EmployeeNote.EmployeeID.in_(emp_ids))
                                   .group_by(m.EmployeeNote.EmployeeID)):
            notes_count[eid] = cnt
        for con in db.execute(select(m.EmployeeContact).where(m.EmployeeContact.EmployeeID.in_(emp_ids))).scalars():
            contact_by_emp.setdefault(con.EmployeeID, con)
        for h in db.execute(select(m.EmployeeContactHistory)
                            .where(m.EmployeeContactHistory.EmployeeID.in_(emp_ids))
                            .order_by(m.EmployeeContactHistory.EmployeeContactHistoryTimestamp.desc())).scalars():
            last_action.setdefault(h.EmployeeID, h)
            history_count[h.EmployeeID] = history_count.get(h.EmployeeID, 0) + 1

    cols = [c.key for c in m.Employee.__mapper__.column_attrs]
    rows = []
    for e, lw in found:
        extra = {k: v for k in cols if (v := getattr(e, k)) is not None}
        for k in list(extra):
            v = extra[k]
            if hasattr(v, "isoformat"):
                extra[k] = v.isoformat()
            elif not isinstance(v, (str, int, float, bool)):
                extra[k] = str(v)
        extra["FullName"] = f"{e.EmFirstName or ''} {e.EmLastName or ''}".strip()
        extra["EmployeeStatus"] = statuses.get(e.EmEmployeeStatusID)
        extra["EmTrade"] = trades.get(e.EmTradeID)
        extra["SubTrade1"] = trades.get(e.SubTrade1ID)
        extra["SubTrade2"] = trades.get(e.SubTrade2ID)
        extra["EmQualification"] = quals.get(e.EmQualificationID)
        extra["EmExperience"] = exps.get(e.EmExperienceID)
        extra["WeekEndingDate"] = lw.isoformat() if lw else None
        extra["LicenseNumber"] = ", ".join(lic_by_emp.get(e.EmployeeID, [])) or None
        extra["EmployeeNotesCount"] = notes_count.get(e.EmployeeID, 0)
        extra["CallNumber"] = call_numbers.get(e.CallNumberID)
        extra["InterviewNumber"] = interview_numbers.get(e.InterviewNumberID)
        con = contact_by_emp.get(e.EmployeeID)
        if con is not None:
            extra["EmployeeContactName"] = f"{con.EmployeeContactFName or ''} {con.EmployeeContactLName or ''}".strip()
            extra["EmployeeContactCell"] = con.EmployeeContactCell
            extra["EmployeeContactEmail"] = con.EmployeeContactEmail
            extra["EmployeeContactRelationship"] = con.EmployeeContactRelationship
            extra["EmployeeContactEmergency"] = bool(con.EmployeeContactEmergency)
        la = last_action.get(e.EmployeeID)
        if la is not None:
            extra["LastActionDate"] = la.EmployeeContactHistoryTimestamp.isoformat() if la.EmployeeContactHistoryTimestamp else None
            extra["LastActionNote"] = la.EmployeeContactHistoryNote
            extra["LastActionUser"] = la.EmployeeContactHistoryUserName
        extra["ContactHistoryCount"] = history_count.get(e.EmployeeID, 0)
        rows.append({
            "employee_id": e.EmployeeID,
            "first": e.EmFirstName, "last": e.EmLastName,
            "city": e.EmCity, "state": e.EmState,
            "cell": e.EmMobilePhone, "email": e.EmEmail,
            "status_id": e.EmEmployeeStatusID,
            "extra": {k: v for k, v in extra.items() if v is not None},
        })
    return {
        "total": total, "shown": len(rows), "rows": rows,
        "trades": [{"id": i, "name": n} for i, n in sorted(trades.items(), key=lambda x: str(x[1]))],
        "statuses": [{"id": i, "name": n} for i, n in sorted(statuses.items())],
        "call_numbers": [{"id": i, "name": n} for i, n in sorted(call_numbers.items())],
        "interview_numbers": [{"id": i, "name": n} for i, n in sorted(interview_numbers.items())],
    }





@router.get("/search-screen/export")
def employee_search_export(
    columns: str = Query(..., max_length=4000, description="comma list of view column keys"),
    captions: str = Query("", max_length=6000),
    name: str | None = Query(None, max_length=80), cell: str | None = Query(None, max_length=40),
    email: str | None = Query(None, max_length=80), text: str | None = Query(None, max_length=80),
    license: str | None = Query(None, max_length=40), status_id: int | None = Query(None),
    trade_id: int | None = Query(None), in_tracking: str | None = Query(None, pattern="^(in|not)$"),
    date_range: str | None = Query(None, max_length=30), cities: str | None = Query(None, max_length=2000),
    contact: str | None = Query(None, max_length=80), contact_cell: str | None = Query(None, max_length=40),
    contact_email: str | None = Query(None, max_length=80), contact_text: str | None = Query(None, max_length=80),
    call_number_id: int | None = Query(None), interview_number_id: int | None = Query(None),
    view: str = Query("View", max_length=60),
    db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("employees.view")),
):
    """The Access cmdExportView: the current view\'s visible columns for the filtered employees as
    a real Excel workbook."""
    from datetime import date as _date

    from fastapi import Response as _Resp

    from ..xlsxlite import workbook

    data = employee_search_screen(name=name, cell=cell, email=email, text=text, license=license,
                                  status_id=status_id, trade_id=trade_id, in_tracking=in_tracking,
                                  date_range=date_range, cities=cities, contact=contact, contact_cell=contact_cell,
                                  contact_email=contact_email, contact_text=contact_text,
                                  call_number_id=call_number_id, interview_number_id=interview_number_id,
                                  sort=None, limit=2000, db=db, _=user)
    keys = [k.strip() for k in columns.split(",") if k.strip()][:120]
    caps = [c.strip() for c in captions.split("|")] if captions else []
    header = [caps[i] if i < len(caps) and caps[i] else k for i, k in enumerate(keys)]
    sheet = [header]
    for r in data["rows"]:
        sheet.append([r["extra"].get(k) for k in keys])
    content = workbook(view[:28] or "View", sheet)
    fname = f"{_date.today().strftime('%Y_%m_%d')} Employee Search {view}.xlsx"
    return _Resp(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                 headers={"Content-Disposition": f'attachment; filename="{fname}"',
                          "X-Report-Rows": str(len(data["rows"]))})



@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: int, db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("employees.view"))):
    return employee_out(db, _load(db, employee_id))


@router.put("/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: int, body: EmployeeUpdate, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("employees.edit"))):
    e = _load(db, employee_id, for_update=True)
    data = _drop_restricted(body.model_dump(exclude_unset=True))
    audit.require_version(e, data.pop("expected_version", None), _children(e))
    before = audit.snapshot(e, _children(e))
    licenses = data.pop("licenses", None)
    validate_references(db, m.Employee, data)
    for lic in licenses or []:
        validate_references(db, m.EmployeeLicense, lic)
    _sync_city(db, data, "EmStateCityID", "EmCity", "EmState")
    after = derived.prepare_employee(db, data)
    for k, v in data.items():
        setattr(e, k, v)
    if licenses is not None:
        e.licenses.clear()
        db.flush()
        for lic in licenses:
            e.licenses.append(m.EmployeeLicense(**lic))
    db.flush()
    if after:
        after(employee_id)
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="employee.update", OfficeStaffActivityObjectID=employee_id))
    db.commit()
    db.expire_all()
    e = _load(db, employee_id)
    audit.record(user, "employee.update", "tblEmployee", employee_id, before, audit.snapshot(e, _children(e)), summary=e.full_name)
    return employee_out(db, e)


@router.post("/{employee_id}/notes", response_model=EmployeeNoteOut, status_code=201)
def add_note(employee_id: int, body: EmployeeNoteIn, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("employees.edit"))):
    _load(db, employee_id)
    validate_references(db, m.EmployeeNote, body.model_dump())
    n = m.EmployeeNote(EmployeeID=employee_id, EmployeeNoteUserName=user.Initials, **body.model_dump())
    db.add(n)
    db.commit()
    db.refresh(n)
    out = EmployeeNoteOut.model_validate(n)
    out.note_type_name = n.note_type.PullDownEmployeeNoteType if n.note_type else None
    audit.record(user, "employee.note", "tblEmployee", employee_id, None, None, summary=body.EmployeeNote[:300])
    return out


@router.delete("/{employee_id}", status_code=204)
def delete_employee(employee_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("employees.edit"))):
    if not user.OfficeStaffCanDelete:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account cannot delete records")
    e = _load(db, employee_id)
    if db.execute(select(m.Tracking.TrackingID).where(m.Tracking.EmployeeID == employee_id).limit(1)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Employee has tracking history; set status to Inactive instead")
    before = audit.snapshot(e, _children(e))
    name = e.full_name
    db.delete(e)
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="employee.delete", OfficeStaffActivityObjectID=employee_id))
    db.commit()
    audit.record(user, "employee.delete", "tblEmployee", employee_id, before, None, summary=name)


def _drop_restricted(data: dict) -> dict:
    """Restricted fields (date of birth, citizenship, I-9) are never sent to the production database."""
    hidden = settings.restricted_field_names
    return {k: v for k, v in data.items() if k not in hidden} if hidden else data


def _sync_city(db: Session, data: dict, id_key: str, city_key: str, state_key: str) -> None:
    """Keep the denormalised City/State text in step with the StateCityID lookup."""
    cid = data.get(id_key)
    if cid:
        sc = db.get(m.PullDownStateCity, cid)
        if sc is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown city id")
        data[city_key] = sc.City
        data[state_key] = sc.state.PullDownState


class MergeBody(BaseModel):
    keep_id: int
    merge_ids: list[int] = Field(..., min_length=1, max_length=20)


@router.post("/merge")
def merge_employees(body: MergeBody, db: Session = Depends(get_db),
                    user: m.OfficeStaff = Depends(require_feature("employees.edit"))):
    """The Access duplicate merge (AutoMergeDuplicates_Merge): keeps one employee, repoints the
    child records (assignments, notes, licenses, contacts, contact history, job-application links)
    of the duplicates to it, fills the keeper's empty fields from the duplicates, then deletes the
    duplicate employees. A business write: demo writes; production stays read-only until the
    write-back is authorized."""
    if body.keep_id in body.merge_ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The kept employee cannot also be merged away")
    keep = db.get(m.Employee, body.keep_id)
    if keep is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown employee to keep")
    merged, repointed = [], 0
    FILL_FIELDS = ("EmEmail", "TextMsgAddress", "EmHomePhone", "EmStreet", "EmZip", "EmMiddle")
    for mid in dict.fromkeys(body.merge_ids):
        dup = db.get(m.Employee, mid)
        if dup is None:
            continue
        # fill empty keeper fields from the duplicate, like the Access merge
        for fld in FILL_FIELDS:
            if getattr(keep, fld, None) in (None, "") and getattr(dup, fld, None) not in (None, ""):
                setattr(keep, fld, getattr(dup, fld))
        from sqlalchemy import update as _update

        for model, col in ((m.Tracking, m.Tracking.EmployeeID), (m.EmployeeNote, m.EmployeeNote.EmployeeID),
                           (m.EmployeeLicense, m.EmployeeLicense.EmployeeID),
                           (m.EmployeeContact, m.EmployeeContact.EmployeeID),
                           (m.EmployeeContactHistory, m.EmployeeContactHistory.EmployeeID),
                           (m.EmployeePayrollCoOnSite, m.EmployeePayrollCoOnSite.EmployeeID)):
            # bulk UPDATE: the ORM would otherwise cascade-delete the repointed children with the duplicate
            res = db.execute(_update(model).where(col == mid).values(EmployeeID=body.keep_id)
                             .execution_options(synchronize_session=False))
            repointed += res.rowcount or 0
        db.expire(dup)
        db.delete(dup)
        merged.append(mid)
    db.commit()
    audit.record(user, "employee.merge", "tblEmployee", body.keep_id, None,
                 {"merged": merged, "repointed": repointed},
                 summary=f"Merged {len(merged)} duplicate(s) into employee {body.keep_id}")
    return {"keep_id": body.keep_id, "merged": merged, "repointed": repointed}
