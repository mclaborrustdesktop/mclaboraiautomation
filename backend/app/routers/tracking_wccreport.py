"""frmWCCPayrollReportByCustomerSearch ("WCC Payroll / Sales Report by Customer", This Week's
cmdWCCPayrollSalesReportByCustomer). The figures come from app.wccreport (cmdRefresh_Click, step by step).

The report reads payroll fields that are NOT approved for the website (wccreport.NEEDS). On real data those fields are not
mapped at all, so both routes answer 403 with the list - no figure is produced there. The demo / isolated test database
carries them so the Access logic stays testable."""
from __future__ import annotations

from datetime import date
from decimal import InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, onsite, wccreport
from .. import models as m
from ..database import get_db
from ..security import require_feature

router = APIRouter(prefix="/api/tracking/wcc-payroll-report", tags=["tracking"])

CLOSED = ("The WCC Payroll / Sales Report by Customer is not available on the website yet. It reads payroll fields that have not "
          "been approved for the website: " + "; ".join(wccreport.NEEDS) + ".")


def _require_available() -> None:
    if not wccreport.available():
        raise HTTPException(status.HTTP_403_FORBIDDEN, CLOSED)


@router.get("/init")
def init(request: Request, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """Form_Load's lists: lblStateFilterSelect (tblPullDownStates by Sort, State), lblPayrollCoOnSiteFilterSelect
    (qryPullDownPayrollCoOnSite_Permissions without 8; 1 reads 'IPG + HDE'), cboAssignYear, the Additional Updates and the
    MA / Others WC Report states."""
    _require_available()
    from ..security import payroll_scope_both

    states = [{"id": s.PullDownStateID, "state": s.PullDownState}
              for s in db.execute(select(m.PullDownState).order_by(m.PullDownState.PullDownStateSort, m.PullDownState.PullDownState)).scalars()]
    allowed = payroll_scope_both(request, db, user)     # pick-list (FeaturePermission) INTERSECT data (tblPayrollCoOnSitePermissions); 403 unless tied to a person
    cos = [{"id": c.PullDownPayrollCoOnSiteID, "initials": "IPG + HDE" if c.PullDownPayrollCoOnSiteID == 1 else c.PullDownPayrollCoOnSiteInitials,
            "active": "Active" if c.PullDownPayrollCoOnSiteActive else "Inactive", "name": c.PullDownPayrollCoOnSiteName,
            "sort": c.PullDownPayrollCoOnSiteSort or 0, "raw": c.PullDownPayrollCoOnSiteInitials or ""}
           for c in db.execute(select(m.PullDownPayrollCoOnSite)).scalars() if c.PullDownPayrollCoOnSiteID in allowed and c.PullDownPayrollCoOnSiteID != 8]
    cos.sort(key=lambda c: (c["active"], c["sort"], c["raw"].lower()))
    names = {c.PullDownPayrollCoOnSiteID: c.PullDownPayrollCoOnSiteName for c in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}
    be = db.execute(select(m.SettingsBE)).scalars().first()
    return {"states": states, "payroll_cos": [{k: c[k] for k in ("id", "initials", "active", "name")} for c in cos], "payroll_co_names": names,
            "years": onsite.years(db), "update_logic": wccreport.UPDATE_LOGIC,
            "ma_others": {"states": getattr(be, "MAOthersWCReportStates", None), "ids": getattr(be, "MAOthersWCReportStateIDs", None)},
            "adjust_ny": {"start": wccreport.ADJUST_NY_START, "end": wccreport.ADJUST_NY_END}}


class RefreshIn(BaseModel):
    start: date | None = None
    end: date | None = None
    state_ids: list[int] = Field(default_factory=list, max_length=80)
    payroll_co_ids: list[int] = Field(default_factory=list, max_length=80)
    address_state_type: int = Field(2, ge=1, le=2)
    adjust_ny: bool = False
    no_employee_exclusions: bool = False
    updates: list[int] = Field(default_factory=list, max_length=10)


@router.post("/refresh")
def refresh(request: Request, body: RefreshIn, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdRefresh_Click. The Access prompts come back as {"message", "title"} (HTTP 200), the rows otherwise."""
    _require_available()
    from ..security import payroll_scope_both

    scope = payroll_scope_both(request, db, user)       # 403 unless tied to a person; a company the caller may not pick (either permission model) is refused, never silently widened
    if any(i not in scope for i in body.payroll_co_ids):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not permitted for this payroll company.")
    if not body.state_ids:
        return {"title": "Refresh", "message": "Please select a value for State" + ("" if body.payroll_co_ids else ", and a Payroll Company (if needed)")
                + ".\r\n\r\nAnd then click the Refresh button.."}
    for v, label in ((body.start, "Start"), (body.end, "End")):   # ReportDateSE_Valid
        if v is None:
            return {"title": "Check Dates", "message": f"Please enter a value for {label} Week Ending Friday."}
    if body.end < body.start:
        return {"title": "Check Dates",
                "message": "Please enter a value for End Week Ending Friday that is greater than or equal to Start Week Ending Friday."}
    try:
        rows = wccreport.refresh(db, user, start=body.start, end=body.end, state_ids=body.state_ids, payroll_co_ids=body.payroll_co_ids,
                                 address_state_type=body.address_state_type, adjust_ny=body.adjust_ny,
                                 no_employee_exclusions=body.no_employee_exclusions, updates=body.updates, permitted=scope)
    except (InvalidOperation, ValueError):   # ParseSickTime's CCur on a note without an amount: Access stops the refresh there
        return {"title": "ParseSickTime()", "message": "13 Type mismatch"}
    audit.record(user, "report.wcc_payroll_by_customer", "tblTracking", None, None, None,
                 summary=f"WCC Payroll / Sales Report by Customer {body.start} - {body.end}, states {body.state_ids}, payroll cos {body.payroll_co_ids}: {len(rows)} rows")
    return {"rows": rows}
