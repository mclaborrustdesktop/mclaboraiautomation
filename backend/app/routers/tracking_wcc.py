"""frmWccRatesEdit ("Wcc Rates": This Week S Admin cmdWccRates, Office Staff Notes Wcc Tracking double-click) with the
frmWccRatesHolding grid, ported from their VBA.

FillWccRatesHolding = qryWccRatesHolding_Append (DISTINCT WCCID / WccStateID / WccContractWith_PayrollCoID of tblWccRates) +
_UpdateWccRateCode (the 'Code' row) + _UpdateWccRateTracking (the 'Tracking' row, its cost build-up, notes, yearly rates, per
diem; Difference = Nz(WccRate,0) - Nz(WccBaseNumber,0)) + the WCC / state / Contract With names. Saving a row is
frmWccRatesHolding.Form_BeforeUpdate (Valid, Code = Tracking when blank, UpdateRecord: insert / update / delete of the Code and
Tracking rows with basAudit rows in tblWccRatesAudit) and Form_AfterUpdate (a changed Hide goes to every other row of that WCC and
Contract With)."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from .. import models as m
from ..database import get_db
from ..security import require_feature

router = APIRouter(prefix="/api/tracking/wcc-rates-edit", tags=["tracking"])

COSTS = ["WccStateRate", "WccPenalty", "WccMLSCost", "WccMLSMarkup", "WccSS", "WccMed", "WccStateUI", "WccEMAC", "WccFedUI"]
YEARS = [f"WccRate{y}" for y in range(2015, 2026)]
AUTOFILL = ["WccStateRate", "WccPenalty", "WccMLSMarkup", "WccSS", "WccMed", "WccStateUI", "WccFedUI", "WccEMAC"]


def _f(v):
    return None if v is None else float(v)


def _key(r) -> tuple:
    return (r.WCCID, r.WccStateID, r.WccContractWith_PayrollCoID)


def holding(db: Session) -> list[dict]:
    """FillWccRatesHolding."""
    W = m.WccRate
    rates = db.execute(select(W).order_by(W.WccRateID)).scalars().all()
    wcc = {w.PullDownWCCID: w for w in db.execute(select(m.PullDownWCC)).scalars()}
    st = {s.PullDownStateID: s.PullDownState for s in db.execute(select(m.PullDownState)).scalars()}
    pc = {p.PullDownContractWith_PayrollCoID: p.PullDownContractWith_PayrollCoInitials for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()}
    out: dict[tuple, dict] = {}
    for r in rates:   # DISTINCT keys, in tblWccRates order (WccRateHoldingID)
        out.setdefault(_key(r), {"WCCID": r.WCCID, "WccStateID": r.WccStateID, "WccContractWith_PayrollCoID": r.WccContractWith_PayrollCoID,
                                 "WccRateIDCode": None, "WccRateCode": None, "WccRateIDTracking": None, "WccRateTracking": None,
                                 "WccRateActive": None, "WccRateHide": None, "Difference": None, "WccCoExpPerDiemPerHr": None, "WccBaseNumber": None,
                                 "WccNotes": None, **{k: None for k in COSTS + YEARS}, "ActionSelect": None})
    for r in rates:
        h = out[_key(r)]
        if r.WccRateType == "Code":
            h.update(WccRateIDCode=r.WccRateID, WccRateCode=_f(r.WccRate), WccRateActive=r.WccRateActive, WccRateHide=r.WccRateHide)
        elif r.WccRateType == "Tracking":
            h.update(WccRateIDTracking=r.WccRateID, WccRateTracking=_f(r.WccRate), WccRateActive=r.WccRateActive, WccRateHide=r.WccRateHide,
                     WccBaseNumber=_f(r.WccBaseNumber), WccNotes=r.WccNotes, WccCoExpPerDiemPerHr=_f(r.WccCoExpPerDiemPerHr),
                     Difference=(_f(r.WccRate) or 0) - (_f(r.WccBaseNumber) or 0), **{k: _f(getattr(r, k)) for k in COSTS + YEARS})
    rows = []
    for i, h in enumerate(out.values(), 1):
        w = wcc.get(h["WCCID"])
        h.update(key=i, WccRateHoldingID=i, Wcc=w.PullDownWCC if w else None, WccDesc=w.PullDownWCCDesc if w else None,
                 WccState=st.get(h["WccStateID"]), WccContractWith_PayrollCo=pc.get(h["WccContractWith_PayrollCoID"]))
        rows.append(h)
    return rows


def _filtered(rows, contract_with_id, wcc_id, state_id, incl_hidden) -> list[dict]:
    """SetFilter, OrderBy "WccState, WccDesc"."""
    out = [r for r in rows if (contract_with_id is None or r["WccContractWith_PayrollCoID"] == contract_with_id)
           and (wcc_id is None or r["WCCID"] == wcc_id) and (state_id is None or r["WccStateID"] == state_id)
           and (incl_hidden or not r["WccRateHide"])]
    out.sort(key=lambda r: ((r["WccState"] or "").lower(), (r["WccDesc"] or "").lower()))
    return out


@router.get("")
def wcc_rates(contract_with_id: int | None = None, wcc_id: int | None = None, state_id: int | None = None, incl_hidden: bool = False,
              db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    rows = holding(db)
    s = db.execute(select(m.SettingsBE).order_by(m.SettingsBE.SettingsBEID)).scalars().first()
    R = m.PullDownResearch
    research = [{"desc": r.PullDownResearchDescription, "research": r.PullDownResearch, "address": r.PullDownResearchAddress}
                for r in db.execute(select(R).where(R.PullDownResearchActive.is_(True), R.PullDownResearchObjectName == "frmWccRatesHolding")
                                    .order_by(R.PullDownResearchSort)).scalars()]
    pcs = {p.PullDownContractWith_PayrollCoID: p for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()}
    filters = {   # the three filter combos: the DISTINCT values in the holding table
        "states": sorted({(r["WccStateID"], r["WccState"]) for r in rows if r["WccStateID"] is not None}, key=lambda x: x[1] or ""),
        "wccs": sorted({(r["WCCID"], f"{r['WccDesc'] or ''} {r['Wcc'] or ''}") for r in rows if r["WCCID"] is not None}, key=lambda x: x[1]),
        "contract_with": [(i, p.PullDownContractWith_PayrollCoInitials, p.PullDownContractWith_PayrollCoName) for i, p in sorted(pcs.items())],
        "all_wcc": [(w.PullDownWCCID, w.PullDownWCC, w.PullDownWCCDesc) for w in db.execute(select(m.PullDownWCC).order_by(m.PullDownWCC.PullDownWCCDesc)).scalars()],
        "all_states": [(x.PullDownStateID, x.PullDownState) for x in db.execute(select(m.PullDownState).order_by(m.PullDownState.PullDownStateSort, m.PullDownState.PullDownState)).scalars()],
    }
    return {"rows": _filtered(rows, contract_with_id, wcc_id, state_id, incl_hidden), "notes": s.WccRatesNotes if s else None,
            "file_path": s.WCCRatesFilePath if s else None, "research": research, "filters": filters}


def _audit(db: Session, rate_id: int | None, kind: str, ts: datetime, user) -> None:
    """basAudit.AuditAppend + AuditExecute: the tblWccRates row as it is now (after the change)."""
    r = db.get(m.WccRate, rate_id) if rate_id is not None else None
    db.flush()
    if r is None:
        return   # (the VBA audits a delete after the DELETE, so nothing is copied)
    cols = {c.name: getattr(r, c.name) for c in r.__table__.columns}
    if cols.get("WccMLSMarkup") is not None:
        cols["WccMLSMarkup"] = int(cols["WccMLSMarkup"])   # the audit column is int
    db.add(m.WccRatesAudit(AuditTimestamp=ts, AuditType=kind, AuditUserName=user.Initials, **cols))


class HoldingRow(BaseModel):
    WCCID: int | None = None
    WccStateID: int | None = None
    WccContractWith_PayrollCoID: int | None = None
    WccRateIDCode: int | None = None
    WccRateIDTracking: int | None = None
    WccRateCode: float | None = None
    WccRateTracking: float | None = None
    WccRateActive: bool = False
    WccRateHide: bool = False
    WccRateHideOld: bool | None = None          # chkWccRateHide.OldValue
    WccBaseNumber: float | None = None
    WccNotes: str | None = Field(None, max_length=20000)
    WccCoExpPerDiemPerHr: float | None = None
    WccStateRate: float | None = None
    WccPenalty: float | None = None
    WccMLSCost: float | None = None
    WccMLSMarkup: float | None = None
    WccSS: float | None = None
    WccMed: float | None = None
    WccStateUI: float | None = None
    WccEMAC: float | None = None
    WccFedUI: float | None = None
    WccRate2015: float | None = None
    WccRate2016: float | None = None
    WccRate2017: float | None = None
    WccRate2018: float | None = None
    WccRate2019: float | None = None
    WccRate2020: float | None = None
    WccRate2021: float | None = None
    WccRate2022: float | None = None
    WccRate2023: float | None = None
    WccRate2024: float | None = None
    WccRate2025: float | None = None


def _valid(b: HoldingRow, is_new: bool) -> dict | None:
    """frmWccRatesHolding.Valid."""
    if is_new:
        for v, n in ((b.WCCID, "WCC"), (b.WccContractWith_PayrollCoID, "Contract With"), (b.WccStateID, "State")):
            if v is None:
                return {"ok": False, "title": "Missing Information", "message": f"Please select a value for {n}."}
    if b.WccRateTracking is None:
        return {"ok": False, "title": "Missing Information",
                "message": "Please enter a value for Tracking Wcc Rate, or enter values for State Rate, Penalty %, and MLS Markup."}
    return None


def save_row(db: Session, b: HoldingRow, user) -> dict:
    """Form_BeforeUpdate + UpdateRecord + Form_AfterUpdate (SetWccRateHide)."""
    bad = _valid(b, b.WccRateIDCode is None and b.WccRateIDTracking is None)
    if bad:
        return bad
    if b.WccRateCode is None:
        b.WccRateCode = b.WccRateTracking
    ts = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    keys = dict(WCCID=b.WCCID, WccStateID=b.WccStateID, WccContractWith_PayrollCoID=b.WccContractWith_PayrollCoID)
    common = {**{k: getattr(b, k) for k in COSTS}, "WccRateActive": b.WccRateActive, "WccRateHide": b.WccRateHide,
              "WccCoExpPerDiemPerHr": b.WccCoExpPerDiemPerHr}
    for typ, rid_attr, rate in (("Code", "WccRateIDCode", b.WccRateCode), ("Tracking", "WccRateIDTracking", b.WccRateTracking)):
        rid = getattr(b, rid_attr)
        extra = {} if typ == "Code" else {"WccBaseNumber": b.WccBaseNumber, "WccNotes": b.WccNotes, **{k: getattr(b, k) for k in YEARS}}
        if rid is None:
            if rate is not None:
                r = m.WccRate(**keys, WccRateType=typ, WccRate=rate, **common, **extra)
                db.add(r)
                db.flush()
                setattr(b, rid_attr, r.WccRateID)
                _audit(db, r.WccRateID, "Insert", ts, user)
        elif rate is None:
            r = db.get(m.WccRate, rid)
            if r is not None:
                db.delete(r)
            _audit(db, rid, "Delete", ts, user)
            setattr(b, rid_attr, None)
        else:
            r = db.get(m.WccRate, rid)
            if r is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "The rate no longer exists - click Refresh.")
            for k, v in {**keys, "WccRate": rate, **common, **extra}.items():
                setattr(r, k, v)
            _audit(db, rid, "Update", ts, user)
    if b.WccRateHideOld is not None and b.WccRateHideOld != b.WccRateHide:   # SetWccRateHide: the WCC + Contract With's other rows
        for r in db.execute(select(m.WccRate).where(m.WccRate.WCCID == b.WCCID, m.WccRate.WccContractWith_PayrollCoID == b.WccContractWith_PayrollCoID,
                                                    m.WccRate.WccStateID != b.WccStateID)).scalars():
            r.WccRateHide = b.WccRateHide
            _audit(db, r.WccRateID, "Update", ts, user)
    db.commit()
    return {"ok": True, "WccRateIDCode": b.WccRateIDCode, "WccRateIDTracking": b.WccRateIDTracking}


@router.put("/row")
def wcc_rate_save(body: HoldingRow, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    r = save_row(db, body, user)
    if r.get("ok"):
        audit.record(user, "wcc_rates.save", "tblWccRates", r.get("WccRateIDTracking"), None, body.model_dump(), summary="Wcc Rates row saved")
    return r


def calc_wcc_rate(b: HoldingRow) -> HoldingRow:
    """frmWccRatesHolding.CalcWccRate: MLS Cost = State Rate x Penalty; Tracking = MLS Cost + MLS Markup + SS + Med + State UI +
    EMAC + Fed UI (Null when any part is Null, like the VBA +); Code = Tracking."""
    parts = [b.WccMLSMarkup, b.WccSS, b.WccMed, b.WccStateUI, b.WccEMAC, b.WccFedUI]
    b.WccMLSCost = None if b.WccStateRate is None or b.WccPenalty is None else b.WccStateRate * b.WccPenalty
    b.WccRateTracking = None if b.WccMLSCost is None or any(p is None for p in parts) else b.WccMLSCost + sum(parts)
    b.WccRateCode = b.WccRateTracking
    return b


class AutoFillBody(BaseModel):
    contract_with_id: int | None = None
    wcc_id: int | None = None
    state_id: int | None = None
    incl_hidden: bool = False
    values: dict[str, float | None] = Field(default_factory=dict)
    confirm: bool = False


@router.post("/autofill")
def wcc_autofill(body: AutoFillBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdAutoFill_Click: nothing when every Auto Fill box is blank; "Auto Fill?"; no rows -> "No Auto Fill"; each filtered row
    takes the non-blank values, CalcWccRate, then is saved like the grid saves a row."""
    vals = {k: v for k, v in body.values.items() if k in AUTOFILL and v is not None}
    if not vals:
        return {"ok": True, "nothing": True}
    if not body.confirm:
        return {"ok": True, "ask": True, "title": "Auto Fill?", "message": "This process will use the Auto Fill values you have entered to overwrite the "
                "existing values in the records as you have them filtered.  Blank Auto Fill values are ignored.  Continue?"}
    rows = _filtered(holding(db), body.contract_with_id, body.wcc_id, body.state_id, body.incl_hidden)
    if not rows:
        return {"ok": False, "title": "No Auto Fill", "message": "There are no records to Auto Fill.  Please change the filter or add some records."}
    n = 0
    for h in rows:
        b = HoldingRow(**{k: h.get(k) for k in HoldingRow.model_fields if k in h}, WccRateHideOld=h.get("WccRateHide"))
        b.WccRateActive, b.WccRateHide = bool(h.get("WccRateActive")), bool(h.get("WccRateHide"))
        for k, v in vals.items():
            setattr(b, k, v)
        r = save_row(db, calc_wcc_rate(b), user)
        if not r.get("ok"):
            return {**r, "done": n}
        n += 1
    audit.record(user, "wcc_rates.autofill", "tblWccRates", None, None, {"rows": n, "values": vals}, summary=f"Wcc Rates Auto Fill: {n}")
    return {"ok": True, "done": n}


class DeleteBody(BaseModel):
    rows: list[dict] = Field(default_factory=list, max_length=2000)   # the selected rows' WccRateIDCode / WccRateIDTracking
    confirm: bool = False


@router.post("/delete")
def wcc_delete(body: DeleteBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdDelete_Click: "Please select one or more records to delete." (Delete Rate); "Delete?"; per row the audit of the Code and
    the Tracking rate (before the DELETE), then both are deleted."""
    if not body.rows:
        return {"ok": False, "title": "Delete Rate", "message": "Please select one or more records to delete."}
    if not body.confirm:
        return {"ok": True, "ask": True, "title": "Delete?", "message": "Deleting rates that have already been in Tracking can create problems.  Continue?"}
    ts = datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    n = 0
    for r in body.rows:
        for k in ("WccRateIDCode", "WccRateIDTracking"):
            rid = r.get(k)
            if rid is None:
                continue
            _audit(db, rid, "Delete", ts, user)
            x = db.get(m.WccRate, rid)
            if x is not None:
                db.delete(x)
        n += 1
    db.commit()
    audit.record(user, "wcc_rates.delete", "tblWccRates", None, None, {"rows": body.rows}, summary=f"Wcc Rates deleted: {n}")
    return {"ok": True, "done": n}


class NotesBody(BaseModel):
    notes: str | None = Field(None, max_length=200_000)
    pass_code: str = Field(..., max_length=200)


@router.put("/notes")
def wcc_notes(body: NotesBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """txtWccRatesNotes: double-click = PassCode("Cannot Edit"); AfterUpdate: blank -> Null, else the text & " " & initials &
    " " & Short Date, saved to SettingsBE.WccRatesNotes."""
    from ..config import settings

    code = settings.refresh_pass_code or ("demo" if settings.is_demo else None)   # PassCode: gstrcPassCode (REFRESH_PASS_CODE)
    if code is None or body.pass_code != code:
        return {"ok": False, "title": "Cannot Edit", "message": "The pass code entered was not correct."}
    s = db.execute(select(m.SettingsBE).order_by(m.SettingsBE.SettingsBEID)).scalars().first()
    if s is None:
        s = m.SettingsBE(SettingsBEID=1)
        db.add(s)
    d = datetime.now(ZoneInfo("America/New_York")).date()
    s.WccRatesNotes = None if not (body.notes or "").strip() else f"{body.notes} {user.Initials or ''} {d.month}/{d.day}/{d.year}"
    db.commit()
    return {"ok": True, "notes": s.WccRatesNotes}
