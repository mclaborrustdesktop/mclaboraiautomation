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

from sqlalchemy import Boolean, Date, DateTime, Integer, String, Text, select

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
