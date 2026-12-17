"""The Access main-menu operations, rebuilt from the original frmMenu VBA (proven by read-only byte
scan of the front-end file; see app/webstore.py). Each endpoint names the Access original it implements.

Write endpoints are protected like every other write: the production read-only middleware answers 423
while the site is a search-only mirror, and administrators are required where Access asked for the
master code. Every change is written to the web audit log."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .. import audit, webstore
from .. import models as m
from ..database import get_db
from ..search import tracking_summary
from ..security import require_admin, require_feature
from ..config import settings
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
def _tracking_report_file(db: Session, we) -> tuple[str, bytes, int]:
    """The Access workbook: all job assignments for the week, named exactly like the original."""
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
    return filename, content, len(rows)


class SendReportBody(BaseModel):
    week: date | None = None
    recipients: list[str] = Field(..., min_length=1, max_length=20)


@router.post("/send-tracking-report")
def send_tracking_report(body: SendReportBody, db: Session = Depends(get_db),
                         user: m.OfficeStaff = Depends(require_admin)):
    """ACTUALLY e-mails the Tracking Report workbook (the Access SendTrackingReportEmailAndSave:
    Outlook send with the Excel attachment). Needs the SMTP settings; until they are set this
    answers 503 naming them - it never pretends to send."""
    from .. import mailer

    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    we = week_ending(body.week or date.today())
    filename, content, nrows = _tracking_report_file(db, we)
    subject = f"Job Assignments for Week Ending {we.strftime('%m/%d/%Y')}"
    text = ("An Excel workbook is attached to this email that contains all of the job assignments "
            "for the current week ending date.")
    try:
        mailer.send(body.recipients, subject, text,
                    (filename, content, "application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
    except Exception as exc:  # noqa: BLE001 - surface the mail server's refusal clearly
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The e-mail service refused the message: {exc}")
    audit.record(user, "report.email", "tblTracking", None, None,
                 {"week": str(we), "recipients": body.recipients, "rows": nrows},
                 summary=f"Tracking Report for {we} e-mailed to {len(body.recipients)} recipient(s)")
    return {"sent": True, "recipients": body.recipients, "rows": nrows, "filename": filename}


@router.get("/tracking-report")
def tracking_report(week: date | None = Query(None), customer_id: int | None = Query(None),
                    ids: str | None = Query(None, max_length=2000), db: Session = Depends(get_db),
                    _: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """The Access version exported an Excel workbook of all job assignments for the week, saved it as
    "yyyy_mm_dd Tracking Report for Week Ending mm-dd-yyyy.xlsx" and e-mailed it via Outlook. This
    produces the same workbook for download; POST /send-tracking-report e-mails it when SMTP is set.
    customer_id / ids (comma list of TrackingIDs) are the Admin tab's Export Customer/Selected
    Assignments for the Week; without them this is Export ALL."""
    we = week_ending(week or date.today())
    q = select(m.Tracking).where(_week_bounds(we))
    if customer_id:
        q = q.where(m.Tracking.CustomerID == customer_id)
    if ids:
        try:
            id_list = [int(x) for x in ids.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "ids must be a comma-separated list of assignment numbers")
        q = q.where(m.Tracking.TrackingID.in_(id_list[:500]))
    rows = db.execute(q.order_by(m.Tracking.CustomerID, m.Tracking.EmployeeID)).scalars().all()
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


# ---------------------------------------------------------------- Update Chrome Driver (Access: basUpdateChromeDriver)
# The Access button updates %LOCALAPPDATA%\SeleniumBasic\chromedriver.exe ON THE OFFICE PC to match the
# installed Chrome (registry BLBeacon version), downloading from Google's official chrome-for-testing
# list. A website cannot update the office PC, so the web button shows the truth instead: the versions
# Google currently offers (fetched live from the SAME official list the VBA uses) and what the office
# updater tool (tools/chromedriver-update) last reported. The tool authenticates with the staff PC's
# existing upload key; its reports land in the website's own store, never in business tables.
_CFT_BASE = "https://googlechromelabs.github.io/chrome-for-testing"
_cft_cache: dict[str, tuple[float, dict]] = {}


def _cft_get(name: str) -> dict | None:
    """One of Google's small chrome-for-testing JSON files, cached for an hour; None when unreachable."""
    import json as _json
    import time
    import urllib.request

    hit = _cft_cache.get(name)
    if hit and time.monotonic() - hit[0] < 3600:
        return hit[1]
    try:
        req = urllib.request.Request(f"{_CFT_BASE}/{name}", headers={"User-Agent": "mclabor-website"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = _json.loads(r.read().decode())
    except Exception:  # noqa: BLE001 - the dialog simply says the list is unreachable
        return hit[1] if hit else None
    _cft_cache[name] = (time.monotonic(), data)
    return data


@router.get("/chromedriver")
def chromedriver_status(_: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    stable = None
    data = _cft_get("last-known-good-versions.json")
    if data:
        stable = (((data.get("channels") or {}).get("Stable") or {}).get("version"))
    office = webstore.last_chromedriver_report()
    for_office = None
    if office and office.get("chrome_version"):
        milestone = str(office["chrome_version"]).split(".")[0]
        per = _cft_get("latest-versions-per-milestone.json")
        if per:
            entry = (per.get("milestones") or {}).get(milestone)
            if entry:
                for_office = {"milestone": milestone, "version": entry.get("version")}
    return {"stable": stable, "for_office_chrome": for_office, "office": office,
            "list_reachable": data is not None}


class ChromeDriverReport(BaseModel):
    computer: str = Field(..., max_length=80)
    chrome_version: str | None = Field(None, max_length=40)
    driver_version: str | None = Field(None, max_length=40)
    action: str = Field(..., pattern="^(check|update)$")
    target: str | None = Field(None, max_length=200)  # install folder: tells a TEST install apart from the real SeleniumBasic driver
    result: str = Field(..., max_length=400)


def _require_uploader(request: Request) -> str:
    """The office updater proves itself with the staff PC's existing upload key (tools/access-export)."""
    from .sync import require_uploader

    return require_uploader(request)


@router.post("/chromedriver/report")
def chromedriver_report(body: ChromeDriverReport, ip: str = Depends(_require_uploader)):
    webstore.save_chromedriver_report(body.computer.strip(), body.chrome_version, body.driver_version,
                                      body.action, body.result.strip(), body.target)
    return {"ok": True}


@router.get("/writeback")
def writeback_list(_: m.OfficeStaff = Depends(require_admin)):
    """The production write-back queue (prepared; empty until WRITEBACK_QUEUE is enabled)."""
    from ..config import settings

    return {"enabled": settings.writeback_queue, "items": webstore.list_writes()}


# ---------------------------------------------------------------- office documents (webstore.WebDocument)
@router.get("/documents/{entity}/{entity_id}")
def document_list(request: Request, entity: str, entity_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    if entity not in ("customer", "tracking"):   # employee documents are served only by their own guarded route
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown document owner")
    from .tracking import document_scope
    document_scope(request, db, user, entity, entity_id)
    return {"items": webstore.list_documents(entity, entity_id)}


@router.get("/documents/{entity}/{entity_id}/{kind}")
def document_fetch(request: Request, entity: str, entity_id: int, kind: str, db: Session = Depends(get_db),
                   user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    if entity not in ("customer", "tracking"):   # employee documents are served only by their own guarded route
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown document owner")
    from .tracking import document_scope
    document_scope(request, db, user, entity, entity_id)
    doc = webstore.get_document(entity, entity_id, kind)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "This document has not been uploaded to the website yet.")
    return webstore.document_response(doc)


# ---------------------------------------------------------------- saved searches (Access multi-filter)
@router.get("/searches")
def searches_list(_: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    return {"items": webstore.list_searches()}


class SearchBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    params: str = Field(..., max_length=4000)


@router.post("/searches")
def searches_save(body: SearchBody, user: m.OfficeStaff = Depends(require_admin)):
    sid = webstore.save_search(body.name.strip(), body.params, user.Initials)
    audit.record(user, "search.save", "web_saved_searches", sid, None, {"name": body.name}, summary=f"Saved search: {body.name}")
    return {"id": sid}


@router.delete("/searches/{search_id}", status_code=204)
def searches_delete(search_id: int, user: m.OfficeStaff = Depends(require_admin)):
    if not webstore.delete_search(search_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saved search not found")
    audit.record(user, "search.delete", "web_saved_searches", search_id, None, None, summary=f"Saved search removed: {search_id}")


# ---------------------------------------------------------------- the Schedule / Verify Hours / Hrs AutoText sends
# (Access: cmdEmailSchedule -> rptManpowerSchedule to selected contacts; cmdEmailVHours -> the
# "Verify Work Hours m-d-yyyy" report to selected contacts; cmdHrsAutoText -> each employee's hours
# to their e-mail-to-text gateway address with the tblPullDownTimeTexts placeholders. All use the
# same SMTP settings as the Tracking Report; nothing pretends to send.)
def _week_rows(db: Session, we, customer_id: int | None, tracking_ids: list[int] | None):
    q = select(m.Tracking).where(_week_bounds(we))
    if customer_id:
        q = q.where(m.Tracking.CustomerID == customer_id)
    if tracking_ids:
        q = q.where(m.Tracking.TrackingID.in_(tracking_ids))
    return db.execute(q.order_by(m.Tracking.EmployeeID)).scalars().all()


class SendScheduleBody(BaseModel):
    week: date | None = None
    customer_id: int
    recipients: list[str] = Field(default_factory=list, max_length=20)
    to_salesman: bool = False     # the Access Salesmen option: send to the customer's salesman
    include_rates: bool = False   # the Access Show Rates checkbox
    include_cell: bool = False    # the Access Show Cell checkbox
    timesheet: bool = False       # False = Manpower Schedule, True = Timesheet (Show Hours grid)


@router.post("/send-schedule")
def send_schedule(body: SendScheduleBody, db: Session = Depends(get_db),
                  user: m.OfficeStaff = Depends(require_admin)):
    from .. import mailer

    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    we = week_ending(body.week or date.today())
    rows = [t for t in _week_rows(db, we, body.customer_id, None) if not t.Placeholder]
    if not rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "All of the assignments are for placeholders, or there are no assignments.  Cannot continue.")
    cust = db.get(m.Customer, body.customer_id)
    recipients = list(body.recipients)
    if body.to_salesman:
        # the Access Salesmen option: the send goes to the salesman's e-mail (tblPullDownSalesman.PullDownSalesmanEmail)
        sm = db.get(m.PullDownSalesman, cust.SalesmanID) if cust and cust.SalesmanID else None
        if sm is None or not (sm.PullDownSalesmanEmail or "").strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "This customer's salesman has no e-mail address on file.")
        recipients.append(sm.PullDownSalesmanEmail.strip())
    if not recipients:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Please select some customer contacts using the Select column.  Each contact must have an email address.")
    name = "Timesheet" if body.timesheet else "Manpower Schedule"
    header = ["Employee"] + (["Cell #"] if body.include_cell else []) + ["Job"]
    if body.timesheet:
        header += ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Total"]
    if body.include_rates:
        header += ["Bill Rate"]
    data = [header]
    for t in rows:
        e, p = t.employee, t.project
        line = [f"{e.EmFirstName} {e.EmLastName}".strip() if e else ""] \
            + ([e.EmMobilePhone if e else ""] if body.include_cell else []) + [p.SiteName if p else ""]
        if body.timesheet:
            line += [t.SatHours, t.SunHours, t.MonHours, t.TueHours, t.WedHours, t.ThuHours, t.FriHours, t.TotalHours]
        if body.include_rates:
            line += [float(t.BillRate or 0)]
        data.append(line)
    content = workbook(f"{name} {we.strftime('%m-%d-%Y')}", data)
    filename = f"{name} for {cust.CustBusName if cust else ''} Week Ending {we.strftime('%m-%d-%Y')}.xlsx"
    subject = f"{name} for Week Ending {we.strftime('%m/%d/%Y')}"
    text = (f"The {name.lower()} for {cust.CustBusName if cust else 'the customer'} for the week ending "
            f"{we.strftime('%m/%d/%Y')} is attached.")
    try:
        mailer.send(recipients, subject, text,
                    (filename, content, "application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The e-mail service refused the message: {exc}")
    audit.record(user, "schedule.email", "tblTracking", None, None,
                 {"week": str(we), "customer": body.customer_id, "recipients": recipients, "timesheet": body.timesheet},
                 summary=f"{name} for week {we} e-mailed to {len(recipients)} recipient(s)")
    return {"sent": True, "recipients": recipients, "rows": len(rows), "filename": filename}


class SendVerifyBody(BaseModel):
    week: date | None = None
    customer_id: int
    recipients: list[str] = Field(..., min_length=1, max_length=20)
    tracking_ids: list[int] = Field(..., min_length=1, max_length=200)   # the Access Selected employees
    due: str = Field("", max_length=120)                                  # the Access due date/time dialog


@router.post("/send-verify-hours")
def send_verify_hours(body: SendVerifyBody, db: Session = Depends(get_db),
                      user: m.OfficeStaff = Depends(require_admin)):
    from .. import mailer, webstore as _ws

    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    we = week_ending(body.week or date.today())
    rows = _week_rows(db, we, body.customer_id, body.tracking_ids)
    if not rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Please select some employees before trying to send the Verify Hours report.")
    data = [["Employee", "Job", "Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Total Hours"]]
    for t in rows:
        e, p = t.employee, t.project
        data.append([f"{e.EmFirstName} {e.EmLastName}".strip() if e else "", p.SiteName if p else "",
                     t.SatHours, t.SunHours, t.MonHours, t.TueHours, t.WedHours, t.ThuHours, t.FriHours, t.TotalHours])
    content = workbook(f"Verify Work Hours {we.strftime('%m-%d-%Y')}", data)
    filename = f"Verify Work Hours {we.strftime('%m-%d-%Y')}.xlsx"   # the Access file name (PDF in Access)
    subject = f"Verify Work Hours for Week Ending {we.strftime('%m/%d/%Y')}"
    text = ("Please verify the attached work hours for the week ending "
            f"{we.strftime('%m/%d/%Y')}." + (f" Reply needed by {body.due}." if body.due else ""))
    try:
        mailer.send(body.recipients, subject, text,
                    (filename, content, "application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The e-mail service refused the message: {exc}")
    # stamp VerifySent like Access - a business write: demo writes directly; the search-only site
    # queues it when the write-back is enabled, otherwise the stamp waits for the office
    stamped = 0
    if settings.writes_allowed:
        from datetime import datetime as _dt

        for t in rows:
            t.VerifySentUserName, t.VerifySentTimestamp = user.Initials, _dt.now()
            stamped += 1
        db.commit()
    elif settings.writeback_queue:
        import json as _json

        for t in rows:
            _ws.queue_write("PUT", f"/api/tracking/{t.TrackingID}", "tblTracking", t.TrackingID,
                            _json.dumps({"VerifySentUserName": user.Initials}), user.Initials)
            stamped += 1
    audit.record(user, "verify.email", "tblTracking", None, None,
                 {"week": str(we), "customer": body.customer_id, "recipients": body.recipients, "rows": len(rows)},
                 summary=f"Verify Hours for week {we} e-mailed to {len(body.recipients)} contact(s)")
    return {"sent": True, "recipients": body.recipients, "rows": len(rows), "stamped": stamped, "filename": filename}


DEFAULT_TIME_TEXT = ("Hi [Employee First Name], your hours at [Job Name] for [Customer] this week: "
                     "[Regular Hours] regular, [Overtime Hours] overtime. Reply to the office with any corrections.")


class AutoTextBody(BaseModel):
    week: date | None = None
    tracking_ids: list[int] = Field(..., min_length=1, max_length=200)
    template: str = Field(DEFAULT_TIME_TEXT, max_length=1000)


@router.post("/send-hours-autotext")
def send_hours_autotext(body: AutoTextBody, db: Session = Depends(get_db),
                        user: m.OfficeStaff = Depends(require_admin)):
    """The Access Hrs AutoText: each selected employee gets their hours at their e-mail-to-text
    gateway address (tblEmployee.TextMsgAddress) - SMS over the same SMTP service. Employees without
    an address or who do not allow time texts are skipped and reported, like the Access prompts."""
    from .. import mailer

    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    we = week_ending(body.week or date.today())
    rows = _week_rows(db, we, None, body.tracking_ids)
    if not rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Select the assignments to text first.")
    sent, skipped = [], []
    from datetime import datetime as _dt

    for t in rows:
        e = t.employee
        addr = (e.TextMsgAddress or "").strip() if e else ""
        allow = bool(e.EmUseTextA) if e and e.EmUseTextA is not None else True
        who = f"{e.EmFirstName} {e.EmLastName}".strip() if e else f"#{t.EmployeeID}"
        if not addr or not allow:
            skipped.append({"employee": who,
                            "reason": "no Text Message Address" if not addr else "does not allow time text messages"})
            continue
        txt = (body.template
               .replace("[Employee First Name]", e.EmFirstName or "")
               .replace("[Customer]", t.customer.CustBusName if t.customer else "")
               .replace("[Job Name]", t.project.SiteName if t.project else "")
               .replace("[Regular Hours]", str(t.RegularHours or 0))
               .replace("[Overtime Hours]", str(t.OvertimeHours or 0)))
        try:
            mailer.send([addr], "", txt)   # empty subject, exactly like the Access send
        except Exception as exc:  # noqa: BLE001
            skipped.append({"employee": who, "reason": f"send failed: {exc}"})
            continue
        if settings.writes_allowed:
            t.AutoTextUserName1, t.AutoTextTimestamp1 = user.Initials, _dt.now()
        sent.append(who)
    if settings.writes_allowed:
        db.commit()
    audit.record(user, "autotext.send", "tblTracking", None, None,
                 {"week": str(we), "sent": sent, "skipped": skipped},
                 summary=f"Hours auto-text sent to {len(sent)} employee(s), {len(skipped)} skipped")
    return {"sent": sent, "skipped": skipped}


# ---------------------------------------------------------------- Employee Search sends
# (Access: frmEmployeeSearch3 cmdSendEmail / cmdSendText / cmdSendTextAll - a message to the
# selected employees, e-mail or text-by-gateway. Same SMTP gate as every other send.)
class EmployeeMessageBody(BaseModel):
    employee_ids: list[int] = Field(..., min_length=1, max_length=300)
    subject: str = Field("", max_length=200)
    message: str = Field(..., min_length=1, max_length=4000)
    mode: str = Field(..., pattern="^(email|text)$")
    all_numbers: bool = False   # the Access Text All #: every cell's gateway (TextMsgAddress 1-4)


@router.post("/send-employee-message")
def send_employee_message(body: EmployeeMessageBody, db: Session = Depends(get_db),
                          user: m.OfficeStaff = Depends(require_admin)):
    from .. import mailer

    if not mailer.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, mailer.MISSING)
    emps = db.execute(select(m.Employee).where(m.Employee.EmployeeID.in_(body.employee_ids))).scalars().all()
    sent, skipped = [], []
    for e in emps:
        who = f"{e.EmFirstName or ''} {e.EmLastName or ''}".strip()
        if body.mode == "email":
            addrs = [a for a in [(e.EmEmail or "").strip()] if a]
            reason = "no e-mail address on file"
        else:
            allow = bool(e.EmUseTextA) if e.EmUseTextA is not None else True
            gateways = [(e.TextMsgAddress or "").strip()]
            if body.all_numbers:   # the Access Text All #: gateways for cell numbers 2-4 (tblEmployeeB)
                gateways += [(getattr(e, f"TextMsgAddress{i}", None) or "").strip() for i in (2, 3, 4)]
            addrs = [a for a in gateways if a]
            reason = "no Text Message Address" if not addrs else ("does not allow time text messages" if not allow else "")
            if addrs and not allow:
                addrs = []
        if not addrs:
            skipped.append({"employee": who, "reason": reason})
            continue
        try:
            for addr in addrs:
                mailer.send([addr], body.subject if body.mode == "email" else "", body.message)
            sent.append(who if len(addrs) == 1 else f"{who} ({len(addrs)} numbers)")
        except Exception as exc:  # noqa: BLE001
            skipped.append({"employee": who, "reason": f"send failed: {exc}"})
    audit.record(user, f"employee.{body.mode}", "tblEmployee", None, None,
                 {"sent": sent, "skipped": skipped, "subject": body.subject},
                 summary=f"Employee {body.mode} sent to {len(sent)}, {len(skipped)} skipped")
    return {"sent": sent, "skipped": skipped}


# ---------------------------------------------------------------- the web call log (Call Lists)
class CallLogBulkBody(BaseModel):
    employee_ids: list[int] = Field(..., min_length=1, max_length=600)


@router.post("/call-log/last")
def call_log_last(body: CallLogBulkBody, _: m.OfficeStaff = Depends(require_feature("employees.view"))):
    out = webstore.last_calls(body.employee_ids)
    return {"items": {str(k): v for k, v in out.items()}}


class CallLogBody(BaseModel):
    outcome: str = Field(..., min_length=1, max_length=40)
    note: str = Field("", max_length=1000)


@router.post("/call-log/{employee_id}", status_code=201)
def call_log_add(employee_id: int, body: CallLogBody, db: Session = Depends(get_db),
                 user: m.OfficeStaff = Depends(require_feature("employees.view"))):
    if db.get(m.Employee, employee_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown employee")
    cid = webstore.add_call(employee_id, body.outcome.strip(), body.note.strip() or None, user.Initials)
    audit.record(user, "call.log", "web_call_log", cid, None,
                 {"employee_id": employee_id, "outcome": body.outcome},
                 summary=f"Call logged for employee {employee_id}: {body.outcome}")
    return {"id": cid}


@router.get("/call-log/{employee_id}")
def call_log_history(employee_id: int, _: m.OfficeStaff = Depends(require_feature("employees.view"))):
    return {"items": webstore.calls_for(employee_id)}


