"""The Access main-menu operations, rebuilt from the original frmMenu VBA (proven by read-only byte
scan of the front-end file; see app/webstore.py). Each endpoint names the Access original it implements.

Write endpoints are protected like every other write: the production read-only middleware answers 423
while the site is a search-only mirror, and administrators are required where Access asked for the
master code. Every change is written to the web audit log."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .. import audit, webstore
from .. import models as m
from ..database import get_db
from ..search import tracking_summary
from ..security import require_admin, require_feature
from ..seed import week_ending
from ..xlsxlite import workbook

router = APIRouter(prefix="/api/menu", tags=["menu"])


def _week_bounds(we: date):
    """Half-open day bounds: WeekEndingDate is a datetime on the mirror but a plain date in the demo."""
    return and_(m.Tracking.WeekEndingDate >= we, m.Tracking.WeekEndingDate < we + timedelta(days=1))


# ---------------------------------------------------------------- Lock Weeks (Access: frmLockWeeks / tblCustomerWeeks.WeekLocked)
@router.get("/locks")
def list_locks(db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """Every tracking week with its lock state - the web form of the frmLockWeeks datasheet."""
    rows = db.execute(select(m.Tracking.WeekEndingDate).distinct().order_by(m.Tracking.WeekEndingDate.desc()).limit(260)).all()
    weeks = sorted({(d.date() if isinstance(d, datetime) else d) for (d,) in rows if d is not None}, reverse=True)
    states = webstore.lock_states()
    out = []
    for w in weeks:
        st = states.get(w, {})
        out.append({"week_ending": w, "locked": bool(st.get("locked")), "set_by": st.get("set_by"), "set_at": st.get("set_at")})
    return {"items": out}


class LockBody(BaseModel):
    locked: bool


@router.put("/locks/{week}")
def set_lock(week: date, body: LockBody, user: m.OfficeStaff = Depends(require_admin)):
    we = week_ending(week)
    webstore.set_week_lock(we, body.locked, user.Initials)
    audit.record(user, "week.lock" if body.locked else "week.unlock", "web_week_locks", None,
                 summary=f"Week ending {we} {'locked' if body.locked else 'unlocked'}")
    return {"week_ending": we, "locked": body.locked}


# ---------------------------------------------------------------- Delete Week (Access: cmdDeleteWeek_Click, transactional)
class DeleteWeekBody(BaseModel):
    week_ending_date: date
    confirm: str = ""  # the person must type DELETE, the web form of the Access master-code prompt


@router.post("/delete-week")
def delete_week(body: DeleteWeekBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_admin)):
    """Access deleted the week from tblTracking, tblProjectWeeks and tblCustomerWeeks in one transaction.
    Of those, only tblTracking is part of the website's 33 synchronized tables, so the web version deletes
    the week's tracking assignments; the office Customer/Project Weeks tables remain office-only.
    Like Access, it does NOT touch employee adjustments (sick hours, vacation, advances, per diem)."""
    if body.confirm.strip().upper() != "DELETE":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, 'Type DELETE to confirm (the web form of the Access master code).')
    if not user.OfficeStaffCanDelete:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only users with delete rights can delete a week")
    we = week_ending(body.week_ending_date)
    if webstore.week_is_locked(we):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Week ending {we} is locked (Lock Weeks). Unlock it first.")
    rows = db.execute(select(m.Tracking).where(_week_bounds(we))).scalars().all()
    count = len(rows)
    if count == 0:
        return {"week_ending": we, "deleted": 0, "message": f"No tracking records exist for week ending {we}."}
    for t in rows:  # one transaction: all deletes commit together or not at all
        db.delete(t)
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="tracking.delete_week", OfficeStaffActivityObjectID=0))
    db.commit()
    audit.record(user, "tracking.delete_week", "tblTracking", None,
                 summary=f"Deleted all {count} tracking records for week ending {we}")
    return {"week_ending": we, "deleted": count,
            "message": f"Deleted {count} tracking record{'s' if count != 1 else ''} for week ending {we}. "
                       "Employee adjustments are not touched; the office Customer Weeks and Project Weeks tables are office-only."}


# ---------------------------------------------------------------- Delete Blank Employees (Access: cmdDeleteBlankEmployees_Click)
@router.post("/delete-blank-employees")
def delete_blank_employees(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_admin)):
    """Access ran: DELETE FROM tblEmployee WHERE EmLastName Is Null AND EmFirstName Is Null.
    The web version matches it (blank meaning NULL or empty after trimming) and skips any blank record
    that still has tracking assignments or notes, which the SQL Server foreign keys would refuse anyway."""
    blank = or_(m.Employee.EmLastName.is_(None), func.trim(m.Employee.EmLastName) == "")
    blank_first = or_(m.Employee.EmFirstName.is_(None), func.trim(m.Employee.EmFirstName) == "")
    rows = db.execute(select(m.Employee).where(and_(blank, blank_first))).scalars().all()
    deleted, skipped = 0, []
    for e in rows:
        refs = db.execute(select(func.count()).select_from(m.Tracking).where(m.Tracking.EmployeeID == e.EmployeeID)).scalar() or 0
        notes = db.execute(select(func.count()).select_from(m.EmployeeNote).where(m.EmployeeNote.EmployeeID == e.EmployeeID)).scalar() or 0
        if refs or notes:
            skipped.append({"EmployeeID": e.EmployeeID, "reason": f"{refs} tracking rows, {notes} notes"})
            continue
        audit.record(user, "employee.delete_blank", "tblEmployee", e.EmployeeID, audit.snapshot(e), None, summary="Blank employee record deleted")
        db.delete(e)
        deleted += 1
    db.add(m.OfficeStaffActivity(OfficeStaffID=user.OfficeStaffID, OfficeStaffActivityObjectName="employee.delete_blank", OfficeStaffActivityObjectID=deleted))
    db.commit()
    word = "record was" if deleted == 1 else "records were"
    return {"deleted": deleted, "skipped": skipped, "message": f"{deleted} blank Employee {word} deleted."}


# ---------------------------------------------------------------- Edit Policies / Edit Notes (Access: frmSettingsBE)
_DEFAULT_CONTENT: dict[str, str] = {}  # unset keys fall back to the page's built-in text


@router.get("/content")
def get_content(_: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    out = {}
    for key in webstore.CONTENT_KEYS:
        row = webstore.get_content(key)
        out[key] = row and {"value": row["value"], "updated_by": row["updated_by"], "updated_at": row["updated_at"]}
    return out


class ContentBody(BaseModel):
    value: str = Field(..., max_length=20_000)


@router.put("/content/{key}")
def put_content(key: str, body: ContentBody, user: m.OfficeStaff = Depends(require_admin)):
    if key not in webstore.CONTENT_KEYS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown content key")
    before = webstore.get_content(key)
    webstore.set_content(key, body.value, user.Initials)
    audit.record(user, "content.update", "web_content", None,
                 {"value": before["value"] if before else None}, {"value": body.value},
                 summary=f"Edited {key.replace('.', ' ').replace('_', ' ')}")
    return {"key": key, "value": body.value}


# ---------------------------------------------------------------- View Map / Edit (Access: tblPullDownMaps + frmPullDownMaps)
@router.get("/maps")
def get_maps(_: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    return {"items": webstore.list_maps()}


class MapBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    hyperlink: str = Field(..., min_length=1, max_length=600)
    sort: int = 0


def _check_link(link: str) -> str:
    link = link.strip()
    if not (link.startswith("https://") or link.startswith("http://") or link.startswith("/")):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "The link must be a web address (https://...) or a file published on this site (/...). "
                            'Office paths under "00 Maps" work once those files are made available to the website.')
    return link


@router.post("/maps", status_code=201)
def create_map(body: MapBody, user: m.OfficeStaff = Depends(require_admin)):
    map_id = webstore.save_map(body.name.strip(), _check_link(body.hyperlink), user.Initials, sort=body.sort)
    audit.record(user, "map.create", "web_maps", map_id, None, {"name": body.name, "hyperlink": body.hyperlink}, summary=f"Map added: {body.name}")
    return {"id": map_id}


@router.put("/maps/{map_id}")
def update_map(map_id: int, body: MapBody, user: m.OfficeStaff = Depends(require_admin)):
    existing = {r["id"]: r for r in webstore.list_maps()}.get(map_id)
    if existing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Map entry not found")
    webstore.save_map(body.name.strip(), _check_link(body.hyperlink), user.Initials, map_id=map_id, sort=body.sort)
    audit.record(user, "map.update", "web_maps", map_id, existing, {"name": body.name, "hyperlink": body.hyperlink}, summary=f"Map edited: {body.name}")
    return {"id": map_id}


@router.delete("/maps/{map_id}", status_code=204)
def remove_map(map_id: int, user: m.OfficeStaff = Depends(require_admin)):
    existing = {r["id"]: r for r in webstore.list_maps()}.get(map_id)
    if not webstore.delete_map(map_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Map entry not found")
    audit.record(user, "map.delete", "web_maps", map_id, existing, None, summary=f"Map removed: {existing['name'] if existing else map_id}")


# ---------------------------------------------------------------- Send Tracking Report (Access: SendTrackingReportEmailAndSave)
@router.get("/tracking-report")
def tracking_report(week: date | None = Query(None), db: Session = Depends(get_db),
                    _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The Access version exported an Excel workbook of all job assignments for the week, saved it as
    "yyyy_mm_dd Tracking Report for Week Ending mm-dd-yyyy.xlsx" and e-mailed it via Outlook. This
    produces the same workbook for download; sending it automatically needs an e-mail service."""
    we = week_ending(week or date.today())
    rows = db.execute(select(m.Tracking).where(_week_bounds(we)).order_by(m.Tracking.CustomerID, m.Tracking.EmployeeID)).scalars().all()
    header = ["Employee", "Customer", "Site", "Payroll Co On Site", "Week Ending",
              "Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Total Hours"]
    data = [header]
    for t in rows:
        s = tracking_summary(t)
        data.append([s["employee_name"], s["customer_name"], s["site_name"], s["payroll_on_site"], we,
                     t.SatHours, t.SunHours, t.MonHours, t.TueHours, t.WedHours, t.ThuHours, t.FriHours, t.TotalHours])
    if len(data) == 1:
        data.append([f"No job assignments recorded for week ending {we}."])
    content = workbook(f"Week Ending {we.strftime('%m-%d-%Y')}", data)
    filename = f"{date.today().strftime('%Y_%m_%d')} Tracking Report for Week Ending {we.strftime('%m-%d-%Y')}.xlsx"
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "X-Report-Rows": str(len(rows))})
