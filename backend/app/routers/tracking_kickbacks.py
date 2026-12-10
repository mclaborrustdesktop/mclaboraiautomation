"""This Week S Admin kickback processes (frmCustomerContactEmailAddressKickbacksProcess,
frmEmployeeContactEmailAddressKickbacksProcess, frmEmployeeContactTextMsgAddressKickbacksProcess), ported from their VBA.

The kickback lists are the shared office tables (tblCustomerContactEmailAddressKickbacks, tblEmployeeContactEmailAddressKickbacks,
tblEmployeeContactTextMsgAddressKickbacks). Browse appends the uploaded workbook's first sheet (Access TransferSpreadsheet of the
"... Import Template.xlsx" layout); Check matches the addresses with the contacts; Set to Kickback / Remove / Remove-Fix apply them.
The customer form's footer (Remove) is Visible = False in Access and is not ported."""
from __future__ import annotations

import base64
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from .. import models as m
from ..database import get_db
from ..security import require_feature

router = APIRouter(prefix="/api/tracking/kickbacks", tags=["tracking"])

KINDS = {
    "customer-email": {"model": "CustomerContactEmailAddressKickback", "id": "CustomerContactEmailAddressKickbackID", "addr": "CustomerContactEmail",
                       "headers": ["Kickback Email Address"], "template": "Customer Contact Email Address Kickbacks Import Template.xlsx",
                       "ok": "Ok for Kickback", "noun": "kickback email addresses", "Noun": "kickback email address"},
    "employee-email": {"model": "EmployeeContactEmailAddressKickback", "id": "EmployeeContactEmailAddressKickbackID", "addr": "EmployeeContactEmail",
                       "headers": ["Kickback Email Address"], "template": "Employee Contact Email Address Kickbacks Import Template.xlsx",
                       "ok": "Ok to remove", "noun": "kickback email addresses", "Noun": "kickback email address"},
    "employee-text": {"model": "EmployeeContactTextMsgAddressKickback", "id": "EmployeeContactTextMsgAddressKickbackID", "addr": "EmployeeContactTextMsgAddress",
                      "headers": ["Kickback Text Msg Address", "Corrected Carrier"], "template": "Employee Contact Text Msg Address Kickbacks Import Template.xlsx",
                      "ok": "Ok to remove", "noun": "kickback Text Msg Addresses", "Noun": "kickback Text Msg Address"},
}


def _k(kind: str) -> dict:
    if kind not in KINDS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown kickback list")
    return KINDS[kind]


def _model(kind: str):
    return getattr(m, _k(kind)["model"])


def _same(a, b) -> bool:
    """SQL Server's default collation: case-insensitive, trailing blanks ignored."""
    return (a or "").rstrip().lower() == (b or "").rstrip().lower() and a is not None and b is not None


def _not_ok(kind: str, rows) -> int:
    ok = _k(kind)["ok"].lower()
    return sum(1 for r in rows if (r.RemovalStatus or "").lower() != ok)


def _rows(db: Session, kind: str) -> list:
    M = _model(kind)
    return db.execute(select(M).order_by(getattr(M, _k(kind)["id"]))).scalars().all()


def _out(db: Session, kind: str) -> list[dict]:
    """The subform RecordSource: the list LEFT JOIN customer / employee and the contact's name."""
    K = _k(kind)
    out = []
    for r in _rows(db, kind):
        d = {c.name: getattr(r, c.name) for c in r.__table__.columns}
        d["key"] = getattr(r, K["id"])
        if kind == "customer-email":
            c = db.get(m.Customer, r.CustomerID) if r.CustomerID else None
            k = db.get(m.CustomerContact, r.CustomerContactID) if r.CustomerContactID else None
            d["CustBusName"] = c.CustBusName if c else None
            d["ContactFullName"] = f"{k.CustomerContactFName or ''} {k.CustomerContactLName or ''}" if k else None
        else:
            e = db.get(m.Employee, r.EmployeeID) if r.EmployeeID else None
            k = db.get(m.EmployeeContact, r.EmployeeContactID) if r.EmployeeContactID else None
            d["Employee"] = f"{e.EmFirstName or ''} {((e.EmMiddle or '') + ' ' + (e.EmLastName or '')).strip()}" if e else None
            d["ContactFullName"] = f"{k.EmployeeContactFName or ''} {k.EmployeeContactLName or ''}" if k else None
        out.append(d)
    return out


@router.get("/{kind}")
def kickback_list(kind: str, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    _k(kind)
    carriers = [{"id": c.PullDownCellCarrierID, "carrier": c.PullDownCellCarrier}
                for c in db.execute(select(m.PullDownCellCarrier).order_by(m.PullDownCellCarrier.PullDownCellCarrierSort)).scalars()]
    return {"rows": _out(db, kind), "carriers": carriers}


@router.get("/{kind}/template")
def kickback_template(kind: str, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdCreate_Click copies <RootFolder>/00 Templates/<the import template>; the office file is not on the website, so the
    workbook is generated with the import's exact header row (TransferSpreadsheet needs exactly these field names)."""
    from ..xlsx_writer import workbook

    K = _k(kind)
    return Response(workbook("Sheet1", K["headers"], []), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{K["template"]}"'})


class BrowseBody(BaseModel):
    filename: str = Field(..., max_length=260)
    data_b64: str = Field(..., max_length=14_000_000)


def _carrier_match(db: Session, text: str | None):
    """tblPullDownCellCarriersLocal.PullDownCellCarrierMatch = ImportCellCarrierCorrected (text equality)."""
    if text is None:
        return None
    for c in db.execute(select(m.PullDownCellCarrier)).scalars():
        if _same(c.PullDownCellCarrierMatch, text):
            return c.PullDownCellCarrierID
    return None


@router.post("/{kind}/browse")
def kickback_browse(kind: str, body: BrowseBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdBrowse_Click: TransferSpreadsheet of the first sheet into the local Import table (an unknown header fails like
    error 2391), then INSERT INTO the shared list WHERE Trim(Nz(address,"")) <> "" (appended, untrimmed); the text list also
    matches Corrected Carrier to a carrier; "<n> kickback ... have been added to the list."."""
    from ..xlsx_reader import XlsxError, first_sheet_rows

    K, M = _k(kind), _model(kind)
    try:
        sheet = first_sheet_rows(base64.b64decode(body.data_b64))
    except (XlsxError, ValueError) as e:
        return {"ok": False, "title": "cmdBrowse_Click()", "message": str(e)}
    hdr = [("" if h is None else str(h)).strip() for h in (sheet[0] if sheet else [])]
    known = {h.lower(): h for h in K["headers"]}
    for h in hdr:
        if h and h.lower() not in known:
            return {"ok": False, "title": "cmdBrowse_Click()",
                    "message": f"2391 Field '{h}' doesn't exist in destination table 'tbl{K['model']}sImport.'"}
    n = 0
    for raw in sheet[1:]:
        rec = {known[h.lower()]: v for h, v in zip(hdr, raw) if h}
        a = rec.get(K["headers"][0])
        a = None if a is None else (str(int(a)) if isinstance(a, float) and a.is_integer() else str(a))
        if (a or "").strip() == "":
            continue
        row = M(**{K["addr"]: a})
        if kind == "employee-text":
            cc = rec.get("Corrected Carrier")
            row.ImportCellCarrierCorrected = None if cc is None or str(cc).strip() == "" else str(cc)
        db.add(row)
        n += 1
    db.flush()
    if kind == "employee-text":   # for ALL rows of the list
        for r in _rows(db, kind):
            r.EmployeeContactCellCarrierIDCorrected = _carrier_match(db, r.ImportCellCarrierCorrected) if r.ImportCellCarrierCorrected else r.EmployeeContactCellCarrierIDCorrected
    db.commit()
    return {"ok": True, "title": "Browse", "message": f"{n} {K['noun']} have been added to the list.", "rows": _out(db, kind)}


class RowBody(BaseModel):
    address: str | None = Field(None, max_length=255)
    cell_corrected: str | None = Field(None, max_length=60)
    carrier_corrected: int | None = None
    import_carrier_corrected: str | None = Field(None, max_length=255)


@router.post("/{kind}/rows")
def kickback_add(kind: str, body: RowBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """(3) Edit the data: a kickback address typed into the datasheet's new row."""
    K, M = _k(kind), _model(kind)
    db.add(M(**{K["addr"]: body.address}))
    db.commit()
    return {"rows": _out(db, kind)}


@router.put("/{kind}/rows/{row_id}")
def kickback_edit(kind: str, row_id: int, body: RowBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """(3) Edit the data: the address; on the text list also Import Cell Carrier / Cell / Carrier - Corrected."""
    K, M = _k(kind), _model(kind)
    r = db.get(M, row_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    data = body.model_dump(exclude_unset=True)
    if "address" in data:
        setattr(r, K["addr"], data["address"])
    if kind == "employee-text":
        if "cell_corrected" in data:
            r.EmployeeContactCellCorrected = data["cell_corrected"]
        if "carrier_corrected" in data:
            r.EmployeeContactCellCarrierIDCorrected = data["carrier_corrected"]
        if "import_carrier_corrected" in data:
            r.ImportCellCarrierCorrected = data["import_carrier_corrected"]
    db.commit()
    return {"rows": _out(db, kind)}


@router.delete("/{kind}/rows/{row_id}")
def kickback_delete_row(kind: str, row_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """'You may delete no match ...': deleting a datasheet row."""
    r = db.get(_model(kind), row_id)
    if r is not None:
        db.delete(r)
        db.commit()
    return {"rows": _out(db, kind)}


@router.post("/{kind}/reset")
def kickback_reset(kind: str, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdReset_Click after Reset? Yes: DELETE * FROM the list."""
    for r in _rows(db, kind):
        db.delete(r)
    db.commit()
    return {"rows": []}


def _build_text(db: Session, cell: str | None, carrier_id: int | None) -> str | None:
    """basMcLabor.BuildTextMsgAddressUseID."""
    c = db.get(m.PullDownCellCarrier, carrier_id) if carrier_id is not None else None
    if cell is None or c is None or not c.PullDownCellCarrierAddress:
        return None
    out = "".join(ch for ch in cell if ch.isdigit()) + "@" + c.PullDownCellCarrierAddress
    return ("1" + out) if c.PullDownCellCarrierUsePrefixOne else out


@router.post("/{kind}/check")
def kickback_check(kind: str, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """BuildRemovalStatus: clear the status; match the address with the contacts (the matched IDs are never cleared, like
    Access); the text list copies the contact's cell / carrier, defaults Cell - Corrected and rebuilds Text Msg Address -
    Corrected; '<Ok>' / 'No match'; the Check MsgBox."""
    K = _k(kind)
    rows = _rows(db, kind)
    for r in rows:
        r.RemovalStatus = None
    for r in rows:
        a = getattr(r, K["addr"])
        if kind == "customer-email":
            for c in db.execute(select(m.CustomerContact)).scalars():
                if _same(c.CustomerContactEmail, a):
                    r.CustomerID, r.CustomerContactID = c.CustomerID, c.CustomerContactID
        else:
            col = "EmployeeContactEmail" if kind == "employee-email" else "EmployeeContactTextMsgAddress"
            for c in db.execute(select(m.EmployeeContact)).scalars():
                if _same(getattr(c, col), a):
                    r.EmployeeID, r.EmployeeContactID = c.EmployeeID, c.EmployeeContactID
                    if kind == "employee-text":
                        r.EmployeeContactCell, r.EmployeeContactCellCarrierID = c.EmployeeContactCell, c.EmployeeContactCellCarrierID
                        if r.EmployeeContactCellCorrected is None and r.EmployeeContactCellCarrierIDCorrected is not None:
                            r.EmployeeContactCellCorrected = c.EmployeeContactCell
    if kind == "employee-text":
        for r in rows:
            r.EmployeeContactTextMsgAddressCorrected = _build_text(db, r.EmployeeContactCellCorrected, r.EmployeeContactCellCarrierIDCorrected)
    for r in rows:
        matched = (r.CustomerContactID if kind == "customer-email" else r.EmployeeContactID) is not None
        r.RemovalStatus = K["ok"] if matched else "No match"
    db.commit()
    bad = _not_ok(kind, rows)
    if kind == "customer-email":
        msg = (f"There are {bad} kickback email address records that have a problem that will prevent them from being set to Kickback.  Please check the Status column."
               if bad else "All of the Contacts have been set to 'Ok for Kickback'.")
    elif kind == "employee-email":
        msg = (f"There are {bad} kickback email address records that have a problem that will prevent them from being removed.  Please check the Removal Status column."
               if bad else "All of the kickback email addresses are ready to be removed.")
    else:
        msg = (f"There are {bad} kickback Text Msg Address records that have a problem that will prevent them from being removed.  Please check the Removal Status column."
               if bad else "All of the kickback Text Msg Addresses are ready to be removed.")
    return {"ok": True, "title": "Check", "message": msg, "rows": _out(db, kind)}


class ApplyBody(BaseModel):
    confirm: bool = False            # the "Set to Kickback?" / "Remove?" Yes
    skip_carrier_fix: bool = False   # "Missing Carrier Matches - Fix?" answered No


def _note(prefix: str, first, last, addr, initials) -> str:
    d = datetime.now(ZoneInfo("America/New_York")).date()
    name = f"{first or ''} {last or ''}".strip()
    return f"{prefix} kickback (" + (f"{name}, " if name else "") + f"{addr}). {initials or ''} {d.month}/{d.day}/{d.year}"


@router.post("/{kind}/apply")
def kickback_apply(kind: str, body: ApplyBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """customer-email = cmdSetToKickback_Click; employee-email = cmdRemove_Click; employee-text = cmdRemove_Click (Remove/Fix)."""
    K = _k(kind)
    rows = _rows(db, kind)
    bad = _not_ok(kind, rows)
    if kind == "customer-email":
        if bad:
            return {"ok": False, "title": "Set to Kickback Failed", "show_status": True,
                    "message": f"There are {bad} contact email address records that have not been Checked or that have a problem preventing them from being set to Kickback.  Please check the Status column."}
        if not body.confirm:
            return {"ok": True, "ask": True, "title": "Set to Kickback?", "message": f"{len(rows)} customer contacts will be set to Kickback.  Continue?"}
        n = 0
        for r in rows:
            for c in db.execute(select(m.CustomerContact)).scalars():
                if _same(c.CustomerContactEmail, r.CustomerContactEmail):
                    c.CustomerContactKickback = True
                    c.CustomerContactKickbackTimes = (c.CustomerContactKickbackTimes or 0) + 1
                    n += 1
            db.delete(r)
        db.commit()
        audit.record(user, "kickback.customer_email", "tblCustomerContacts", None, None, {"contacts": n}, summary=f"Set to Kickback: {n}")
        return {"ok": True, "title": "Set to Kickback", "message": f"Successful - {n} contacts were set to Kickback.", "rows": _out(db, kind)}
    noun = "kickback email address" if kind == "employee-email" else "kickback Text Msg Address"
    if bad:
        return {"ok": False, "title": "Remove Failed", "show_status": True,
                "message": f"There are {bad} {noun} records that have not been Checked or that have a problem preventing them from being removed.  Please check the Removal Status column."}
    if kind == "employee-text" and not body.skip_carrier_fix:
        miss = sum(1 for r in rows if r.ImportCellCarrierCorrected is not None and r.EmployeeContactCellCarrierIDCorrected is None)
        if miss:
            return {"ok": True, "ask_fix": True, "title": "Missing Carrier Matches - Fix?",
                    "message": f"There are {miss} kickback Text Msg Address records where Import Cell Carrier - Corrected has not been matched with a Carrier - "
                               "Corrected selection.  These records will not get a new carrier and text message address unless they are fixed.\r\n\r\nStop and fix them?"}
    if not body.confirm:
        what = "Employee contact email address will be removed and kickback notes added." if kind == "employee-email" \
            else "Employee contact Text Msg Address will be removed and kickback notes added."
        return {"ok": True, "ask": True, "title": "Remove?", "message": f"{len(rows)} {what}  Continue?"}
    n = 0
    nl = "\r\n"
    for r in rows:
        if kind == "employee-email":
            for c in db.execute(select(m.EmployeeContact)).scalars():
                if not _same(c.EmployeeContactEmail, r.EmployeeContactEmail):
                    continue
                note = _note("Email", c.EmployeeContactFName, c.EmployeeContactLName, c.EmployeeContactEmail, user.Initials)
                c.EmployeeContactEmail = None
                c.EmployeeContactEmailKickbackNotes = note if not c.EmployeeContactEmailKickbackNotes else c.EmployeeContactEmailKickbackNotes + nl + note
                c.EmployeeContactEmailKickbackCount = (c.EmployeeContactEmailKickbackCount or 0) + 1
                if c.EmployeeContactTitleID == 0:   # [SAME PERSON]: the employee's own e-mail
                    e = db.get(m.Employee, c.EmployeeID)
                    if e is not None:
                        e.EmEmail = None
                n += 1
        else:
            for c in db.execute(select(m.EmployeeContact)).scalars():
                if not _same(c.EmployeeContactTextMsgAddress, r.EmployeeContactTextMsgAddress):
                    continue
                note = _note("Text", c.EmployeeContactFName, c.EmployeeContactLName, c.EmployeeContactTextMsgAddress, user.Initials)
                modify, prof = False, None
                if r.EmployeeContactCellCorrected is None and r.EmployeeContactCellCarrierIDCorrected is None:              # (1) remove
                    c.EmployeeContactCell = c.EmployeeContactCellCarrierID = c.EmployeeContactTextMsgAddress = None
                    modify, prof = True, (None, None, None)
                elif (r.EmployeeContactTextMsgAddressCorrected or "") == (r.EmployeeContactTextMsgAddress or ""):          # (2) no change
                    pass
                elif (r.EmployeeContactCellCorrected or "") == (r.EmployeeContactCell or "") and \
                        str(r.EmployeeContactCellCarrierID or "") != str(r.EmployeeContactCellCarrierIDCorrected or ""):       # (3) new carrier
                    c.EmployeeContactCellCarrierID, c.EmployeeContactTextMsgAddress = r.EmployeeContactCellCarrierIDCorrected, r.EmployeeContactTextMsgAddressCorrected
                    modify, prof = True, (r.EmployeeContactCellCorrected, r.EmployeeContactCellCarrierIDCorrected, r.EmployeeContactTextMsgAddressCorrected)
                elif (r.EmployeeContactCellCorrected or "") != (r.EmployeeContactCell or "") and \
                        str(r.EmployeeContactCellCarrierID or "") != str(r.EmployeeContactCellCarrierIDCorrected or ""):       # (4) new cell + carrier
                    c.EmployeeContactCell, c.EmployeeContactCellCarrierID = r.EmployeeContactCellCorrected, r.EmployeeContactCellCarrierIDCorrected
                    c.EmployeeContactTextMsgAddress = r.EmployeeContactTextMsgAddressCorrected
                    modify, prof = True, (r.EmployeeContactCellCorrected, r.EmployeeContactCellCarrierIDCorrected, r.EmployeeContactTextMsgAddressCorrected)
                c.EmployeeContactTextMsgAddressKickbackNotes = note if not c.EmployeeContactTextMsgAddressKickbackNotes else c.EmployeeContactTextMsgAddressKickbackNotes + nl + note
                c.EmployeeContactTextMsgAddressKickbackCount = (c.EmployeeContactTextMsgAddressKickbackCount or 0) + 1
                if c.EmployeeContactTitleID == 0 and modify:   # [SAME PERSON]: the employee profile
                    e = db.get(m.Employee, c.EmployeeID)
                    if e is not None:
                        e.EmMobilePhone, e.EmCellCarrierID, e.TextMsgAddress = prof
                n += 1
        db.delete(r)
    db.commit()
    audit.record(user, f"kickback.{kind}", "tblEmployeeContacts", None, None, {"contacts": n}, summary=f"Kickbacks removed: {n}")
    what = "email addresses" if kind == "employee-email" else "Text Msg Addresses"
    return {"ok": True, "title": "Remove", "message": f"The removal was successful - {n} {what} were removed.", "rows": _out(db, kind)}
