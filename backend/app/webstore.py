"""Website-side stores for the Access menu features whose office tables are not part of the approved
33-table synchronization. They live in the website's OWN database (the web sign-in store, like the audit
log): they survive a mirror refresh and never touch the McLabor business tables.

Access originals, proven from the front-end VBA (read-only byte scan, tools/access-audit method):
- Lock Weeks  -> frmLockWeeks over tblLockWeeks, which mirrors tblCustomerWeeks.WeekLocked; a locked week
  makes the tracking screens read-only (ControlsReadOnly True). The web keeps its own lock list and the
  tracking endpoints refuse changes to a locked week.
- Edit Policies / Edit Notes -> frmSettingsBE over tblCompanyPolicies.CompanyPolicyText and
  SettingsBE.CompanyHistoryNotes. The web keeps the displayed texts here, editable by administrators.
- View Map / Edit -> tblPullDownMaps (PullDownMapID, name, PullDownMapHLink) listing map files under the
  office "00 Maps" folder. The web keeps name + link entries; office file paths become links once the
  files are available on the web.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Integer, LargeBinary, String, Text, select

from .webauth import AuthBase, _session

try:  # Mapped/mapped_column import kept with webauth's style
    from sqlalchemy.orm import Mapped, mapped_column
except ImportError:  # pragma: no cover
    raise


class WebWeekLock(AuthBase):
    """One row per week that has ever been locked or unlocked on the website (Access: tblCustomerWeeks.WeekLocked)."""

    __tablename__ = "web_week_locks"
    week_ending: Mapped[date] = mapped_column(Date, primary_key=True)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    set_by: Mapped[str | None] = mapped_column(String(10))
    set_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WebContent(AuthBase):
    """Editable site texts (Access: tblCompanyPolicies.CompanyPolicyText, SettingsBE.CompanyHistoryNotes)."""

    __tablename__ = "web_content"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(String(10))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WebMap(AuthBase):
    """View Map entries (Access: tblPullDownMaps.PullDownMapHLink under the office "00 Maps" folder)."""

    __tablename__ = "web_maps"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120))
    hyperlink: Mapped[str] = mapped_column(String(600))
    sort: Mapped[int] = mapped_column(Integer, default=0)
    updated_by: Mapped[str | None] = mapped_column(String(10))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# One key per editable TEXT on the home sheets. The sheets' layout is fixed in the page; the web
# stores only the individual texts an administrator replaces (Access: frmSettingsBE edited the same
# texts field by field in tblCompanyPolicies / SettingsBE). Editing one field can never touch another.
class WebChromeDriverReport(AuthBase):
    """What the office PC's chromedriver updater last reported (tools/chromedriver-update).

    Access original: basUpdateChromeDriver.UpdateChromeDriver() checks the installed Chrome version
    (registry BLBeacon) against %LOCALAPPDATA%\\SeleniumBasic\\chromedriver.exe --version and, on a
    mismatch, downloads the matching win64 driver from the official chrome-for-testing list. That can
    only run ON the office PC; the website stores the tool's reports so the button shows real status.
    """

    __tablename__ = "web_chromedriver_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    computer: Mapped[str] = mapped_column(String(80))
    chrome_version: Mapped[str | None] = mapped_column(String(40))
    driver_version: Mapped[str | None] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(20))   # "check" or "update"
    target: Mapped[str | None] = mapped_column(String(200))  # where it installed; distinguishes a TEST install from the real SeleniumBasic driver
    result: Mapped[str] = mapped_column(String(400))
    reported_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


def save_chromedriver_report(computer: str, chrome_version: str | None, driver_version: str | None,
                             action: str, result: str, target: str | None = None) -> None:
    with _session() as s:
        s.add(WebChromeDriverReport(computer=computer, chrome_version=chrome_version,
                                    driver_version=driver_version, action=action, result=result, target=target))
        s.commit()


def last_chromedriver_report() -> dict | None:
    with _session() as s:
        row = s.execute(select(WebChromeDriverReport)
                        .order_by(WebChromeDriverReport.reported_at.desc(), WebChromeDriverReport.id.desc())
                        .limit(1)).scalars().first()
        if row is None:
            return None
        return {"computer": row.computer, "chrome_version": row.chrome_version,
                "driver_version": row.driver_version, "action": row.action, "target": row.target,
                "result": row.result, "reported_at": row.reported_at}


class WebDocument(AuthBase):
    """Protected persistent storage for the office documents the Access screen opens (W-9, WC/GL
    certificates, contracts, timesheets - the HLink* files on the office drives). The office uploads
    them with tools/office-docs (staff upload key); the website serves them to signed-in staff. One
    current file per (entity, entity_id, kind); re-upload replaces."""

    __tablename__ = "web_documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity: Mapped[str] = mapped_column(String(20))        # "customer" | "tracking"
    entity_id: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))          # "w9" | "wc" | "gl" | "contract" | "timesheet"
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


DOC_KINDS = ("w9", "wc", "gl", "contract", "timesheet")


def save_document(entity: str, entity_id: int, kind: str, filename: str, content_type: str, data: bytes) -> int:
    with _session() as s:
        row = s.execute(select(WebDocument).where(WebDocument.entity == entity, WebDocument.entity_id == entity_id,
                                                  WebDocument.kind == kind)).scalars().first()
        if row is None:
            row = WebDocument(entity=entity, entity_id=entity_id, kind=kind, filename=filename,
                              content_type=content_type, size=len(data), data=data)
            s.add(row)
        else:
            row.filename, row.content_type, row.size, row.data = filename, content_type, len(data), data
            row.uploaded_at = datetime.utcnow()
        s.commit()
        return row.id


def get_document(entity: str, entity_id: int, kind: str) -> dict | None:
    with _session() as s:
        row = s.execute(select(WebDocument).where(WebDocument.entity == entity, WebDocument.entity_id == entity_id,
                                                  WebDocument.kind == kind)).scalars().first()
        if row is None:
            return None
        return {"filename": row.filename, "content_type": row.content_type, "data": row.data,
                "size": row.size, "uploaded_at": row.uploaded_at}


def list_documents(entity: str, entity_id: int) -> list[dict]:
    with _session() as s:
        return [{"kind": r.kind, "filename": r.filename, "size": r.size, "uploaded_at": r.uploaded_at}
                for r in s.execute(select(WebDocument).where(WebDocument.entity == entity,
                                                             WebDocument.entity_id == entity_id)).scalars()]


class WebCallLog(AuthBase):
    """The web form of the recruiter call history (the Access Call Lists pages log calls into
    office contact-history tables, which are outside the approved sync; the website keeps its own
    call log here so the Call Lists workflow is genuinely usable)."""

    __tablename__ = "web_call_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(Integer, index=True)
    outcome: Mapped[str] = mapped_column(String(40))       # e.g. "Spoke", "Voicemail", "No Answer"
    note: Mapped[str | None] = mapped_column(Text)
    by: Mapped[str | None] = mapped_column(String(30))
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


def add_call(employee_id: int, outcome: str, note: str | None, by: str | None) -> int:
    with _session() as s:
        row = WebCallLog(employee_id=employee_id, outcome=outcome, note=note, by=by)
        s.add(row)
        s.commit()
        return row.id


def calls_for(employee_id: int, limit: int = 50) -> list[dict]:
    with _session() as s:
        rows = s.execute(select(WebCallLog).where(WebCallLog.employee_id == employee_id)
                         .order_by(WebCallLog.at.desc()).limit(limit)).scalars()
        return [{"outcome": r.outcome, "note": r.note, "by": r.by, "at": r.at} for r in rows]


def last_calls(employee_ids: list[int]) -> dict[int, dict]:
    if not employee_ids:
        return {}
    with _session() as s:
        out: dict[int, dict] = {}
        rows = s.execute(select(WebCallLog).where(WebCallLog.employee_id.in_(employee_ids))
                         .order_by(WebCallLog.at.desc())).scalars()
        for r in rows:
            if r.employee_id not in out:
                out[r.employee_id] = {"outcome": r.outcome, "by": r.by, "at": r.at}
        return out


class WebSavedSearch(AuthBase):
    """The web form of the Access saved multi-filter searches (front-end tblMultiFilter): a named set
    of Weekly Tracking screen settings (customer, job, view, search text), applied from cboSearch."""

    __tablename__ = "web_saved_searches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80))
    params: Mapped[str] = mapped_column(Text)              # JSON of the screen settings
    created_by: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


def list_searches() -> list[dict]:
    with _session() as s:
        return [{"id": r.id, "name": r.name, "params": r.params}
                for r in s.execute(select(WebSavedSearch).order_by(WebSavedSearch.name)).scalars()]


def save_search(name: str, params: str, by: str | None) -> int:
    with _session() as s:
        row = s.execute(select(WebSavedSearch).where(WebSavedSearch.name == name)).scalars().first()
        if row is None:
            row = WebSavedSearch(name=name, params=params, created_by=by)
            s.add(row)
        else:
            row.params, row.created_by = params, by
        s.commit()
        return row.id


def delete_search(search_id: int) -> bool:
    with _session() as s:
        row = s.get(WebSavedSearch, search_id)
        if row is None:
            return False
        s.delete(row)
        s.commit()
        return True


class WebWriteQueue(AuthBase):
    """The authorized production write-back queue (prepared 2026-12; OFF until WRITEBACK_QUEUE=true).

    On the search-only production site an administrator's tracking edit is stored here instead of
    being refused - the website never writes the mirror or the office SQL Server itself. The office
    applier tool (tools/office-writeback) fetches pending entries with the staff PC's upload key,
    applies them to the office SQL Server locally (dry-run by default, per-row backup, transaction)
    and reports the result back. The next sync then brings the change into the mirror.
    """

    __tablename__ = "web_write_queue"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    queued_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    queued_by: Mapped[str | None] = mapped_column(String(30))
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(200))
    table_name: Mapped[str] = mapped_column(String(60))
    record_id: Mapped[int | None] = mapped_column(Integer)
    payload: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pending")   # pending / applied / failed / skipped
    applied_at: Mapped[datetime | None] = mapped_column(DateTime)
    result: Mapped[str | None] = mapped_column(String(400))


def queue_write(method: str, path: str, table: str, record_id: int | None, payload: str | None, by: str | None) -> int:
    with _session() as s:
        row = WebWriteQueue(method=method, path=path[:200], table_name=table, record_id=record_id,
                            payload=payload, queued_by=by)
        s.add(row)
        s.commit()
        return row.id


def list_writes(status: str | None = None, limit: int = 200) -> list[dict]:
    with _session() as s:
        q = select(WebWriteQueue).order_by(WebWriteQueue.id)
        if status:
            q = q.where(WebWriteQueue.status == status)
        return [{"id": r.id, "queued_at": r.queued_at, "queued_by": r.queued_by, "method": r.method,
                 "path": r.path, "table": r.table_name, "record_id": r.record_id, "payload": r.payload,
                 "status": r.status, "applied_at": r.applied_at, "result": r.result}
                for r in s.execute(q.limit(limit)).scalars()]


def mark_write(write_id: int, status: str, result: str | None) -> bool:
    with _session() as s:
        row = s.get(WebWriteQueue, write_id)
        if row is None:
            return False
        row.status, row.result, row.applied_at = status, (result or "")[:400], datetime.utcnow()
        s.commit()
        return True


CONTENT_KEYS = (
    # Company Policy sheet
    "policy.company_name", "policy.company_address", "policy.org_date", "policy.tax_id",
    "policy.offices", "policy.phones", "policy.hillside_ein",
    # Company History Notes sheet
    "history.brand", "history.org_date", "history.tax_id", "history.first_week",
    "history.payroll", "history.sql_note", "history.handbook_note",
)


# ---------------------------------------------------------------- week locks
def week_is_locked(week_ending: date) -> bool:
    with _session() as s:
        row = s.get(WebWeekLock, week_ending)
        return bool(row and row.locked)


def locked_weeks() -> set[date]:
    with _session() as s:
        return {r.week_ending for r in s.execute(select(WebWeekLock).where(WebWeekLock.locked)).scalars()}


def lock_states() -> dict[date, dict]:
    with _session() as s:
        return {r.week_ending: {"locked": r.locked, "set_by": r.set_by, "set_at": r.set_at}
                for r in s.execute(select(WebWeekLock)).scalars()}


def set_week_lock(week_ending: date, locked: bool, by: str | None) -> None:
    with _session() as s:
        row = s.get(WebWeekLock, week_ending)
        if row is None:
            row = WebWeekLock(week_ending=week_ending)
            s.add(row)
        row.locked, row.set_by, row.set_at = locked, by, datetime.utcnow()
        s.commit()


# ---------------------------------------------------------------- content
def get_content(key: str) -> dict | None:
    with _session() as s:
        row = s.get(WebContent, key)
        if row is None:
            return None
        return {"key": row.key, "value": row.value, "updated_by": row.updated_by, "updated_at": row.updated_at}


def set_content(key: str, value: str, by: str | None) -> None:
    """An empty value removes the override: the page shows its printed sheet again."""
    with _session() as s:
        row = s.get(WebContent, key)
        if not value.strip():
            if row is not None:
                s.delete(row)
                s.commit()
            return
        if row is None:
            row = WebContent(key=key, value=value)
            s.add(row)
        row.value, row.updated_by, row.updated_at = value, by, datetime.utcnow()
        s.commit()


# ---------------------------------------------------------------- maps
def list_maps() -> list[dict]:
    with _session() as s:
        return [{"id": r.id, "name": r.name, "hyperlink": r.hyperlink, "sort": r.sort}
                for r in s.execute(select(WebMap).order_by(WebMap.sort, WebMap.name)).scalars()]


def save_map(name: str, hyperlink: str, by: str | None, map_id: int | None = None, sort: int = 0) -> int:
    with _session() as s:
        row = s.get(WebMap, map_id) if map_id else None
        if row is None:
            row = WebMap(name=name, hyperlink=hyperlink, sort=sort)
            s.add(row)
        row.name, row.hyperlink, row.sort, row.updated_by, row.updated_at = name, hyperlink, sort, by, datetime.utcnow()
        s.commit()
        return row.id


def delete_map(map_id: int) -> bool:
    with _session() as s:
        row = s.get(WebMap, map_id)
        if row is None:
            return False
        s.delete(row)
        s.commit()
        return True
