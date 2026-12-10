"""The six import wizards on the This Week S Admin page, ported from their VBA and saved queries:

  employees       frmEmployeeImportProcess              "Employee Import"
  new-addresses   frmEmployeeImportNewAddressesProcess  "Employee Import New Addresses"
  customers       frmCustomerImportProcess              "Customer Import"
  customers-2c    frmCustomerImport2CProcess            "Customer Import - 2 Contacts"
  customers-3c    frmCustomerImport3CProcess            "Customer Import - 3 Contacts"
  customers-3cnew frmCustomerImport3CNewProcess         "Customer Import - 3 Contacts [NR]"

Every form is the same numbered wizard (Create, Browse, Match, Analyze, Edit, Check, Import). The match list, default Excel
headers, holding column, required fields and hidden columns all come from the office catalogue table tbl<X>Fields, exactly as
in the VBA - nothing is assumed, and with no catalogue rows nothing can be matched. The local Access scratch tables
(tbl<X>Data, tbl<X>MatchFields, tbl<X>) are the browser window's state and travel with each request; only the final Import
(and the city list additions Analyze makes, as in Access) writes to the database, in one transaction.

Every route is a POST under /api/tracking, so the production read-only middleware refuses all of them (423) wherever
business writes are not enabled."""
from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from .. import models as m
from ..config import settings
from ..database import get_db
from ..security import require_feature

router = APIRouter(prefix="/api/tracking/imports", tags=["tracking"])
OK = "OK to import"
ANALYZED = "The records from the data file have been analyzed."


def _cols(spec: str) -> dict[str, str]:
    """'Name:AccessType' list -> {name: t(ext) | i(nt) | n(umber) | d(ate)} (DAO types 10/12 text, 4 long, 5/7 number, 8 date)."""
    kinds = {"10": "t", "12": "t", "4": "i", "5": "n", "7": "n", "8": "d", "1": "i"}
    return {a.split(":")[0]: kinds[a.split(":")[1]] for a in spec.split(";")}


_CUST_BASE = ("CustomerID:4;CustBusName:10;MailStreet:10;ImportMailingAddressCity:10;ImportMailingAddressState:10;MailStateCityID:4;MailCity:10;"
              "MailState:10;MailAddress:10;MailZip:10;Street:10;StateCityID:4;City:10;State:10;Zip:10;Address:10;")
_CUST_TAIL = "CustWebSiteHLink:10;CustFaxNum:10;Phone:10;RevenuePerYear:5;EmployeeSize:10;ImportNote:12;"
_C = "CustomerContactLName{n}:10;CustomerContactFName{n}:10;CustomerContactEmail{n}:10;"
_CN = _C + "CustomerContactCell{n}:10;CustomerContactLinkedInProfile{n}:12;CustomerContactNotes{n}:12;"
_END = "ImportStatus:10;CustEntryUserName:10;CustEntryTimestamp:8"


@dataclass
class Kind:
    key: str
    form: str
    caption: str
    model: type
    pk: str                      # the holding table's AutoNumber
    cols: dict[str, str]         # the holding table's columns (the only possible import targets)
    headers: list[str]           # the field names of the office's last tbl<X>Data (the generated template)
    template: str
    blank: str                   # rows where this column is blank are deleted by Analyze
    confirm: str
    done: str = "The import was successful."


KINDS: dict[str, Kind] = {k.key: k for k in [
    Kind("employees", "frmEmployeeImportProcess", "Employee Import", m.EmployeeImportField, "EmployeeImportID",
         _cols("EmFirstName:10;EmMiddle:10;EmLastName:10;EmMobilePhone:10;ImportCity:10;ImportState:10;EmCity:10;EmState:10;EmAddress:10;EmStateCityID:4;"
               "EmMailCity:10;EmMailState:10;EmMailAddress:10;EmMailStateCityID:4;BaseSalary:5;ImportTrade:10;EmTradeID:4;ImportQualification:10;"
               "EmQualificationID:4;EmEmail:10;ImportEmployeeStatus:10;EmEmployeeStatusID:4;ImportHowReferred:10;EmHowReferredID:4;"
               "ImportOtherDescEmployee:10;EmReferredBy:10;ImportStatus:10;EmployeeID:4"),
         ["First Name", "MI", "Last Name", "Cell #", "City", "State", "Pay", "Trade", "Qualification", "Email", "Employee Status", "How Referred",
          "Other Desc/Employee"], "Employee Import Template.xlsx", "EmFirstName", "{n} Employees and contacts will be imported.  Continue?"),
    Kind("new-addresses", "frmEmployeeImportNewAddressesProcess", "Employee Import New Addresses", m.EmployeeImportNewAddressesField,
         "EmployeeImportNewAddressesID",
         _cols("EmployeeID:4;EmFirstName:10;EmMiddle:10;EmLastName:10;EmStreet:10;ImportCity:10;ImportState:10;EmStateCityID:4;EmCity:10;EmState:10;"
               "EmZip:10;EmAddress:10;LicenseNumber:10;ImportStatus:10"),
         ["EmployeeID", "First Name", "MI", "Last Name", "Street", "City", "State", "Zip", "Lic Number"], "Employee Import New Addresses Template.xlsx",
         "EmployeeID", "{n} Employees will have their addresses updated from the import.  Continue?", "The address updates were successful."),
    Kind("customers", "frmCustomerImportProcess", "Customer Import", m.CustomerImportField, "CustomerImportID",
         _cols(_CUST_BASE + "CustomerContactEmail1:10;CustomerContactLName2:10;CustomerContactFName2:10;CustomerContactEmail2:10;" + _CUST_TAIL + _END),
         ["Company Name", "Mailing Address", "Mailing City", "Mailing State", "Mailing Zip Code", "Email Address 1", "Executive Last Name 2",
          "Executive First Name 2", "Email Address 2", "Web Site Address", "Fax Number Combined", "Phone Number Combined", "Revenue/Yr", "Employee Size",
          "Import Note"], "Customer Import Template.xlsx", "CustBusName", "{n} customers and contacts will be imported.  Continue?"),
    Kind("customers-2c", "frmCustomerImport2CProcess", "Customer Import - 2 Contacts", m.CustomerImport2CField, "CustomerImport2CID",
         _cols(_CUST_BASE + _C.format(n=1) + _C.format(n=2) + _CUST_TAIL + "CustomerContactID1:4;CustomerContactID2:4;" + _END),
         ["CustomerID", "Company Name", "Mailing Address", "Mailing City", "Mailing State", "Mailing Zip Code", "Executive Last Name 1",
          "Executive First Name 1", "Email Address 1", "Executive Last Name 2", "Executive First Name 2", "Email Address 2", "Web Site Address",
          "Fax Number Combined", "Phone Number Combined", "Revenue/Yr", "Employee Size", "Import Note"], "Customer Import 2C Template.xlsx",
         "CustBusName", "{n} customers and contacts will be imported.  Continue?"),
    Kind("customers-3c", "frmCustomerImport3CProcess", "Customer Import - 3 Contacts", m.CustomerImport3CField, "CustomerImport3CID",
         _cols(_CUST_BASE + _C.format(n=1) + _C.format(n=2) + _C.format(n=3) + _CUST_TAIL + "CustomerDescription:10;PPELoanAmount:5;JobsSaved:4;Industry:10;"
               "CustomerContactID1:4;CustomerContactID2:4;CustomerContactID3:4;" + _END),
         ["CustomerID", "Company Name", "Mailing Address", "Mailing City", "Mailing State", "Mailing Zip Code", "Key Principle Last Name",
          "Key Principle First Name", "Key Principle Email", "Info Last Name", "Info First Name", "Info Email", "B2B Last Name", "B2B First Name",
          "B2B Email", "Web Site Address", "Fax Number Combined", "Phone Number Combined", "Revenue/Yr", "Employee Size", "Import Note",
          "Customer Description", "PPE Loan Amount", "Jobs Saved", "Industry"], "Customer Import 3C Template.xlsx", "CustBusName",
         "{n} customers and contacts will be imported.  Continue?"),
    Kind("customers-3cnew", "frmCustomerImport3CNewProcess", "Customer Import - 3 Contacts [NR]", m.CustomerImport3CNewField, "CustomerImport3CNewID",
         _cols(_CUST_BASE + "CustomerLinkedInProfile:12;" + _CN.format(n=1) + _CN.format(n=2) + _CN.format(n=3) + _CUST_TAIL
               + "CustomerDescription:10;PPELoanAmount:5;JobsSaved:4;Industry:10;CustomerContactID1:4;CustomerContactID2:4;CustomerContactID3:4;"
               "PermitDate:8;PermitStreet:10;ImportPermitCity:10;ImportPermitState:10;PermitStateCityID:4;PermitCity:10;PermitState:10;PermitFee:5;"
               "PermitValue:5;ImportCustomerType:10;CustomerTypeID:4;CustomerLicenseNumber:10;CustomerLicenseIssueDate:8;CustomerLicenseExpDate:8;" + _END),
         ["Customer Type", "Company Name", "Permit Date", "Permit Street", "Permit City", "Permit State", "Permit Fee", "Permit Value", "Info First Name",
          "Info Last Name", "Info Cell", "Info Email", "Company LinkedIn Profile", "Revenue/Yr", "Web Site Address", "Mailing Address", "Mailing City",
          "Mailing State", "Mailing Zip Code", "Phone Number Combined", "Customer Description", "Key Principle First Name", "Key Principle Last Name",
          "Industry", "Fax Number Combined", "Employee Size", "Import Note", "PPE Loan Amount", "Jobs Saved", "Key Principle Email", "Key Principle Cell",
          "Key Principle LinkedIn Profile", "Key Principle Notes", "Info LinkedIn Profile", "Info Notes", "B2B First Name", "B2B Last Name", "B2B Email",
          "B2B Cell", "B2B LinkedIn Profile", "B2B Notes", "License Number", "License Issue Date", "License Expire Date"],
         "Customer Import 3C New Template.xlsx", "CustBusName", "{n} customers and contacts will be imported.  Continue?"),
]}


def _kind(kind: str) -> Kind:
    if kind not in KINDS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown import.")
    if KINDS[kind].model is None:   # real data: the import's field-list table is not approved yet (config.PENDING_TABLES), so it is not mapped
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This import is not available on this site yet: its database items are waiting for approval.")
    return KINDS[kind]


def restricted_ok() -> bool:
    """May the imports touch the round-16 items that need separate authorization (config.UNAUTHORIZED_FIELDS / _TABLES)?
    Only on the demo database: on real data those columns are not even mapped."""
    return not settings.is_real_data


# ------------------------------------------------------------------ shared VBA helpers
def low(s) -> str:
    """Jet / Option Compare Database compare text without case."""
    return str(s).lower()


def full_address(name, street, city, state, zipc):
    """basMcLabor.FullAddress."""
    s = ""
    for part, sep in ((name, ", "), (street, ", "), (city, ", "), (state, " ")):
        if part is not None:
            s += f"{part}{sep}"
    if zipc is not None:
        z = str(zipc)
        if len(z) != 5 and z.isdigit():        # IsNumeric(Left(Zip, 6)) -> Format(Zip, "00000-0000")
            z = f"{int(z):09d}"
            z = f"{z[:-4]}-{z[-4:]}"
        s += z
    return s.strip() if s else None


def clean_phone(v):
    """basMcLabor.CleanPhoneNumber: Null unless exactly 10 digits remain; then (000) 000-0000."""
    if v is None:
        return None
    d = "".join(ch for ch in str(v).replace("+1", "") if ch.isdigit())
    return f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else None


def _lc(v):
    return None if v is None else str(v).lower()


def _website(v):
    """'no web site' -> ProperName ('No Web Site'), else LCase."""
    if v is not None and low(v) == "no web site":
        return "No Web Site"
    return _lc(v)


def _text_msg_17(db: Session, phone):
    """BuildTextMsgAddressUseID(phone, 17)."""
    from .tracking import build_text_msg_address
    return build_text_msg_address(phone, db.get(m.PullDownCellCarrier, 17)) if phone is not None else None


def _digits_at(cell, address):
    """BuildTextMsgAddressUseCarrierAddress(cell, address, False)."""
    return None if cell is None else "".join(ch for ch in str(cell) if ch.isdigit()) + "@" + address


def _initials(user) -> str:
    return user.Initials or ""


def _coerce(v, kind: str):
    """An Excel cell into a holding column; text is trimmed and '' becomes Null (BlankToNullAllFields)."""
    if v is None:
        return None
    if kind == "t":
        if isinstance(v, bool):
            v = "-1" if v else "0"
        elif isinstance(v, float) and v.is_integer():
            v = str(int(v))
        return str(v).strip() or None
    if kind == "d":
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return (datetime(1899, 12, 30) + timedelta(days=float(v))).isoformat(timespec="seconds")
        s = str(v).strip()
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
            try:
                return datetime.strptime(s, fmt).isoformat(timespec="seconds")
            except ValueError:
                pass
        return None
    try:
        n = float(str(v).replace("$", "").replace(",", "").strip()) if not isinstance(v, (int, float)) else float(v)
    except ValueError:
        return None
    return int(n) if kind == "i" or n.is_integer() else n


def _dt(v):
    return None if v is None else datetime.fromisoformat(str(v))


def _fields(db: Session, K: Kind) -> list[dict]:
    F = K.model
    idc = list(F.__table__.primary_key.columns)[0].name
    return [{"id": getattr(f, idc), "desc": f.DatabaseFieldDescription, "sort": f.DatabaseFieldSort, "default": f.DefaultImportField,
             "match": bool(f.MatchField), "field": f.FieldName, "control": f.ControlName, "required": bool(f.ControlRequired), "hidden": bool(f.ControlHidden)}
            for f in db.execute(select(F).order_by(F.DatabaseFieldSort, F.DatabaseFieldDescription)).scalars()]


def _add_cities(db: Session, hold: list[dict], state_key: str, city_key: str) -> None:
    """INSERT INTO tblPullDownStateCities the (state, city) pairs of qry<X>_UniqueCityStateID that are not there yet."""
    states = {low(s.PullDownState): s.PullDownStateID for s in db.execute(select(m.PullDownState)).scalars()}
    have = {(c.StateID, low(c.City)) for c in db.execute(select(m.PullDownStateCity)).scalars()}
    for h in hold:
        sid = states.get(low(h[state_key])) if h.get(state_key) is not None else None
        if sid is not None and h.get(city_key) is not None and (sid, low(h[city_key])) not in have:
            have.add((sid, low(h[city_key])))
            db.add(m.PullDownStateCity(StateID=sid, City=h[city_key], PullDownStateCityActive=True))
    db.flush()


def _city_index(db: Session) -> dict:
    """rstSC ORDER BY State, City; FindFirst State = .. And City = .. (the first match)."""
    out: dict = {}
    q = (select(m.PullDownStateCity.PullDownStateCityID, m.PullDownState.PullDownState, m.PullDownStateCity.City)
         .join(m.PullDownState, m.PullDownStateCity.StateID == m.PullDownState.PullDownStateID)
         .order_by(m.PullDownState.PullDownState, m.PullDownStateCity.City, m.PullDownStateCity.PullDownStateCityID))
    for scid, st, city in db.execute(q):
        out.setdefault((low(st), low(city)), scid)
    return out


class Stop(Exception):
    def __init__(self, title: str, message: str):
        self.title, self.message = title, message


def _need_cities(sc: dict, hold: list[dict]) -> None:
    if not sc:
        raise Stop("Cannot Analyze", "There aren't any City/State combinations to work with.")
    if not hold:
        raise Stop("Cannot Analyze", "There isn't any import data to work with.")


def _lookup(db: Session, model, name_col: str) -> dict:
    pk = list(model.__table__.primary_key.columns)[0].name
    out: dict = {}
    for r in db.execute(select(model)).scalars():
        if getattr(r, name_col) is not None:
            out.setdefault(low(getattr(r, name_col)), getattr(r, pk))
    return out


# ------------------------------------------------------------------ Analyze, per form
def _an_employees(db: Session, hold: list[dict], user) -> None:
    _add_cities(db, hold, "ImportState", "ImportCity")
    sc = _city_index(db)
    _need_cities(sc, hold)
    trade, qual = _lookup(db, m.PullDownTrade, "PullDownTrade"), _lookup(db, m.PullDownQualification, "PullDownQualification")
    stat, how = _lookup(db, m.PullDownEmployeeStatus, "PullDownEmployeeStatus"), _lookup(db, m.PullDownHowReferred, "PullDownHowReferred")
    city, state = "", ""   # strCity / strState keep the previous row's values (the VBA never clears them)
    for h in hold:
        if h["ImportCity"] is not None and h["ImportState"] is not None:
            city, state = h["ImportCity"], h["ImportState"]
            scid = sc.get((low(state), low(city)))
            if scid is not None:
                h.update(EmStateCityID=scid, EmState=state, EmCity=city, EmMailStateCityID=scid, EmMailState=state, EmMailCity=city)
        h["EmAddress"] = full_address(None, None, h["EmCity"], h["EmState"], None)
        h["EmMailAddress"] = full_address(None, None, city, state, None)
        h["EmMobilePhone"] = clean_phone(h["EmMobilePhone"])
        if h["ImportTrade"] is not None:
            h["EmTradeID"] = trade.get(low(h["ImportTrade"]))
        if h["ImportQualification"] is not None:
            h["EmQualificationID"] = qual.get(low(h["ImportQualification"]))
        h["EmEmail"] = _lc(h["EmEmail"])
        if h["ImportEmployeeStatus"] is not None:
            h["EmEmployeeStatusID"] = stat.get(low(h["ImportEmployeeStatus"]))
        if h["ImportHowReferred"] is not None:
            h["EmHowReferredID"] = how.get(low(h["ImportHowReferred"]))
        if (h["EmHowReferredID"] or 0) in (4, 5):
            h["EmReferredBy"] = h["ImportOtherDescEmployee"]


def _an_new_addresses(db: Session, hold: list[dict], user) -> None:
    _add_cities(db, hold, "ImportState", "ImportCity")
    sc = _city_index(db)
    _need_cities(sc, hold)
    for h in hold:
        if h["ImportCity"] is not None and h["ImportState"] is not None:
            scid = sc.get((low(h["ImportState"]), low(h["ImportCity"])))
            if scid is not None:
                h.update(EmStateCityID=scid, EmState=h["ImportState"], EmCity=h["ImportCity"])
        h["EmAddress"] = full_address(None, h["EmStreet"], h["EmCity"], h["EmState"], h["EmZip"])


def _match_contacts(db: Session, cid: int, h: dict, n: int, current):
    """The four UPDATE ... INNER JOIN tblCustomerContacts passes for contact n of customer cid; returns the matched ID."""
    if current is not None:
        return current
    ln, fn, em = h[f"CustomerContactLName{n}"], h[f"CustomerContactFName{n}"], h[f"CustomerContactEmail{n}"]
    CC = m.CustomerContact
    rows = db.execute(select(CC).where(CC.CustomerID == cid).order_by(CC.CustomerContactID)).scalars().all()

    def eq(a, b):
        return a is not None and b is not None and low(a) == low(b)

    for test in (lambda c: ln is not None and fn is not None and eq(c.CustomerContactFName, fn) and eq(c.CustomerContactLName, ln),
                 lambda c: ln is not None and fn is None and c.CustomerContactFName is None and eq(c.CustomerContactLName, ln),
                 lambda c: fn is not None and ln is None and c.CustomerContactLName is None and eq(c.CustomerContactFName, fn),
                 lambda c: em is not None and eq(c.CustomerContactEmail, em)):
        hit = [c.CustomerContactID for c in rows if test(c)]
        if hit:
            return hit[-1]
    return None


def _an_customers(db: Session, hold: list[dict], user, K: Kind) -> None:
    three, new = K.key in ("customers-3c", "customers-3cnew"), K.key == "customers-3cnew"
    if K.key == "customers-3c":   # the name match: every customer of profile type 1 / 5 with this name -> the "multiple" path
        C = m.Customer
        for h in hold:
            if h["CustomerID"] is None and h["CustBusName"] is not None:
                ids = db.execute(select(C.CustomerID).where(func.lower(C.CustBusName) == low(h["CustBusName"]), C.CustomerProfileTypeID.in_((1, 5)))
                                 .order_by(C.CustomerID)).scalars().all()
                if ids:
                    h["_multi"] = (h.get("_multi") or []) + [{"CustomerID": i, "CustomerContactID1": None, "CustomerContactID2": None,
                                                                "CustomerContactID3": None} for i in ids]
                    h.update(CustomerID=0, CustomerContactID1=0, CustomerContactID2=0, CustomerContactID3=0)
    _add_cities(db, hold, "ImportMailingAddressState", "ImportMailingAddressCity")
    # 3C [NR]: qryCustomerImport3CNew_UniqueCityStateID_Permit joins on PermitState (still Null here), so it adds no permit cities
    sc = _city_index(db)
    if not sc:
        raise Stop("Cannot Analyze", "There aren't any City/State combinations to work with.")
    types = _lookup(db, m.PullDownCustomerType, "PullDownCustomerType") if new else {}
    if new and not types:
        raise Stop("Cannot Analyze", "There aren't any Customer Types to work with.")
    if not hold:
        raise Stop("Cannot Analyze", "There isn't any import data to work with.")
    city, state = "", ""
    for h in hold:
        if h["ImportMailingAddressCity"] is not None and h["ImportMailingAddressState"] is not None:
            city, state = h["ImportMailingAddressCity"], h["ImportMailingAddressState"]
            scid = sc.get((low(state), low(city)))
            if scid is not None:
                h.update(MailStateCityID=scid, MailState=state, MailCity=city, StateCityID=scid, State=state, City=city)
        if new:
            if h["ImportPermitCity"] is not None and h["ImportPermitState"] is not None:
                city, state = h["ImportPermitCity"], h["ImportPermitState"]
                scid = sc.get((low(state), low(city)))
                if scid is not None:
                    h.update(PermitStateCityID=scid, PermitState=state, PermitCity=city)
            if h["ImportCustomerType"] is not None and low(h["ImportCustomerType"]) in types:
                h["CustomerTypeID"] = types[low(h["ImportCustomerType"])]
        h["Street"], h["Zip"] = h["MailStreet"], h["MailZip"]
        h["MailAddress"] = full_address(None, h["MailStreet"], h["MailCity"], h["MailState"], h["MailZip"])
        h["Address"] = full_address(None, h["MailStreet"], city, state, h["MailZip"])
        for n in (1, 2, 3) if three else (1, 2):
            h[f"CustomerContactEmail{n}"] = _lc(h[f"CustomerContactEmail{n}"])
            if new:
                h[f"CustomerContactCell{n}"] = clean_phone(h[f"CustomerContactCell{n}"])
        h["CustWebSiteHLink"] = _website(h["CustWebSiteHLink"])
        h["CustFaxNum"], h["Phone"] = clean_phone(h["CustFaxNum"]), clean_phone(h["Phone"])
    if K.key in ("customers-2c", "customers-3c"):
        for n in (1, 2, 3) if three else (1, 2):
            for h in hold:
                if h["CustomerID"]:   # the single path: INNER JOIN on the import row's CustomerID (0 joins nothing)
                    h[f"CustomerContactID{n}"] = _match_contacts(db, h["CustomerID"], h, n, h[f"CustomerContactID{n}"])
                for x in h.get("_multi") or []:
                    x[f"CustomerContactID{n}"] = _match_contacts(db, x["CustomerID"], h, n, x[f"CustomerContactID{n}"])


# ------------------------------------------------------------------ Check (BuildImportStatus), per form
def _missing(req: list[dict], h: dict) -> str:
    return "".join(f"Missing {f['desc']}; " for f in req if f["field"] in h and h[f["field"]] is None)


def _acc(h: dict, text: str) -> None:
    h["ImportStatus"] = ((h["ImportStatus"] or "") + text).strip()[:255]


def _set(h: dict, s: str) -> None:
    if s:
        h["ImportStatus"] = s[:-1][:255]


def _ck_employees(db: Session, hold: list[dict], req: list[dict], K: Kind, params: dict) -> None:
    E = m.Employee
    for h in hold:
        last = h["EmLastName"] or ""
        q = select(func.count()).select_from(E).where(func.lower(E.EmLastName) == low(last))
        q = q.where(E.EmMobilePhone.is_(None)) if h["EmMobilePhone"] is None else q.where(func.lower(E.EmMobilePhone) == low(h["EmMobilePhone"]))
        if db.execute(q).scalar():
            _acc(h, " Duplicate Last Name/Cell # in database;")
        other = next((o[K.pk] for o in hold if o[K.pk] != h[K.pk] and low(o["EmFirstName"] or "\0") == low(h["EmFirstName"] or "")
                      and (o["EmMiddle"] is None if h["EmMiddle"] is None else low(o["EmMiddle"] or "\0") == low(h["EmMiddle"]))
                      and low(o["EmLastName"] or "\0") == low(last)), None)
        if other is not None:
            _acc(h, f" Repeated import Employee Name (ID:{other});")
        other = next((o[K.pk] for o in hold if o[K.pk] != h[K.pk] and h["EmMobilePhone"] is not None and o["EmMobilePhone"] is not None
                      and low(o["EmMobilePhone"]) == low(h["EmMobilePhone"])), None)
        if other is not None:
            _acc(h, f" Repeated import Cell # (ID:{other});")
        if not h["ImportStatus"]:
            s = _missing(req, h)
            for imp, dbc, name in (("ImportState", "EmState", "State"), ("ImportTrade", "EmTradeID", "Trade"),
                                   ("ImportQualification", "EmQualificationID", "Qualification"), ("ImportHowReferred", "EmHowReferredID", "How Referred")):
                if h[imp] is not None and h[dbc] is None:
                    s += f"Missing {name} (Database); "
            _set(h, s)


def _ck_new_addresses(db: Session, hold: list[dict], req: list[dict], K: Kind, params: dict) -> None:
    for h in hold:
        s = _missing(req, h)
        if h["ImportState"] is not None and h["EmState"] is None:
            s += "Missing State (Database); "
        _set(h, s)


def _dup_email(db: Session, cid: int, email, titles, exclude=None) -> bool:
    CC = m.CustomerContact
    q = select(func.count()).select_from(CC).where(CC.CustomerID == cid, CC.CustomerContactTitleID.in_(titles), func.lower(CC.CustomerContactEmail) == low(email))
    if exclude is not None:
        q = q.where(CC.CustomerContactID != exclude)
    return bool(db.execute(q).scalar())


def _ck_customers(db: Session, hold: list[dict], req: list[dict], K: Kind, params: dict) -> None:
    key = K.key
    C = m.Customer
    nn = {"customers": (), "customers-2c": (1, 2), "customers-3c": (1, 2, 3), "customers-3cnew": (1, 2, 3)}[key]
    names = {"customers-2c": {1: "Contact Email 1", 2: "Contact Email 2"}, "customers-3c": {1: "Key Principle Email", 2: "Info Email", 3: "B2B Email"}}.get(key, {})
    titles, tail = ((8, 22, 26, 34), "Key Principle, Manpower, B2B, or Info") if key == "customers-3c" else ((8, 22, 26), "Manpower, B2B, or Info")
    same = ("The same Email address may only have one of these titles: " + ("B2B, Info" if key in ("customers", "customers-2c") else "Key Principle, B2B, Info") + "; ")
    for h in hold:
        if key != "customers-3cnew":
            is_new = h["CustomerID"] is None
            if key == "customers" or (key == "customers-2c" and is_new):
                if db.execute(select(func.count()).select_from(C).where(func.lower(C.CustBusName) == low(h["CustBusName"] or ""),
                                                                        C.CustomerProfileTypeID.in_((1, 5)))).scalar():
                    _acc(h, " Duplicate Customer Name in database;")
            if (key == "customers" or is_new) and h["Phone"] is not None:
                nm = db.execute(select(C.CustBusName).where(C.Phone == h["Phone"], C.CustomerProfileTypeID.in_((1, 5))).order_by(C.CustomerID)).scalars().first()
                if nm is not None:
                    _acc(h, f" Same Customer Phone as {nm} in database;")
            other = next((o[K.pk] for o in hold if o[K.pk] != h[K.pk] and low(o["CustBusName"] or "\0") == low(h["CustBusName"] or "")), None)
            if other is not None:
                _acc(h, f" Repeated import Customer Name (ID:{other});")
            other = next((o[K.pk] for o in hold if o[K.pk] != h[K.pk] and h["Phone"] is not None and o["Phone"] == h["Phone"]), None)
            if other is not None:
                _acc(h, f" Repeated import Customer Phone (ID:{other});")
        if not h["ImportStatus"]:
            _set(h, _missing(req, h))
        if h["ImportStatus"]:
            continue
        if key == "customers":
            if h["CustomerContactEmail1"] is not None and h["CustomerContactEmail1"] == h["CustomerContactEmail2"]:
                _set(h, same)
            continue
        fresh = {n: h[f"CustomerContactID{n}"] is None and h[f"CustomerContactEmail{n}"] is not None for n in nn}
        s = ""
        for a, b in ((1, 2), (2, 3), (3, 1)) if len(nn) == 3 else ((1, 2),):
            if fresh[a] and fresh[b] and h[f"CustomerContactEmail{a}"] == h[f"CustomerContactEmail{b}"]:
                s = same
        if key == "customers-3cnew":
            _set(h, s)
            if not h["ImportStatus"] and h["PermitDate"] is None and any(h[k] is not None for k in ("PermitStreet", "PermitStateCityID", "PermitFee", "PermitValue")):
                _set(h, "There must be a Permit Date if there is any other permit information; ")
            continue

        def msg(n):
            return f"There is already a duplicate of {names[n]} in the database with a title of: {tail}; "

        def new_contacts(cid, ids):
            return "".join(msg(n) for n in nn if ids[n] is None and h[f"CustomerContactEmail{n}"] is not None
                           and _dup_email(db, cid, h[f"CustomerContactEmail{n}"], titles))

        def matched(cid, ids, zero_ok):
            out = ""
            for n in nn:
                i = ids[n]
                if i is None or (not zero_ok and i == 0) or h[f"CustomerContactEmail{n}"] is None:
                    continue
                c = db.get(m.CustomerContact, i)
                if c is not None and c.CustomerContactTitleID in titles and _dup_email(db, cid, h[f"CustomerContactEmail{n}"], titles, exclude=i):
                    out += msg(n)
            return out

        own = {n: h[f"CustomerContactID{n}"] for n in nn}
        if not s and h["CustomerID"]:
            s += new_contacts(h["CustomerID"], own)
        if not s and h["CustomerID"]:
            s += matched(h["CustomerID"], own, False)
        multi = h.get("_multi") or []
        if not s:
            for x in multi:
                s += new_contacts(x["CustomerID"], {n: x[f"CustomerContactID{n}"] for n in nn})
        if not s:
            for x in multi:
                s += matched(x["CustomerID"], {n: x[f"CustomerContactID{n}"] for n in nn}, True)
        _set(h, s)


# ------------------------------------------------------------------ Import, per form
def _im_employees(db: Session, hold: list[dict], params: dict, user) -> dict:
    now, ini, grade = datetime.now().replace(microsecond=0), _initials(user), params.get("cboEmGradeID")
    ids = []
    for h in sorted(hold, key=lambda r: r["EmployeeImportID"]):
        ph = h["EmMobilePhone"]
        e = m.Employee(EmFirstName=h["EmFirstName"], EmMiddle=h["EmMiddle"], EmLastName=h["EmLastName"], EmMobilePhone=ph,
                       EmMobilePhoneUserName=ini if ph is not None else None, EmMobilePhoneTimestamp=now if ph is not None else None,
                       EmCellCarrierID=17 if ph is not None else None, TextMsgAddress=_text_msg_17(db, ph),
                       EmCity=h["EmCity"], EmState=h["EmState"], EmStateCityID=h["EmStateCityID"], EmMailAddress=h["EmMailAddress"],
                       **({"EmAddress": h["EmAddress"], "EmMailCity": h["EmMailCity"], "EmMailState": h["EmMailState"],
                           "EmMailStateCityID": h["EmMailStateCityID"]} if restricted_ok() else {}),   # I1: only with separate authorization
                       BaseSalary=h["BaseSalary"], EmTradeID=h["EmTradeID"], EmQualificationID=h["EmQualificationID"], EmEmail=h["EmEmail"],
                       EmEmployeeStatusID=h["EmEmployeeStatusID"], EmHowReferredID=h["EmHowReferredID"], EmReferredBy=h["EmReferredBy"],
                       EmEntryUserName=ini, EmEntryTimestamp=now, EmGradeID=int(grade) if grade not in (None, "") else None)
        db.add(e)
        db.flush()
        db.add(m.EmployeeBRow(EmployeeID=e.EmployeeID, EmployeeBCreate=True))
        ids.append((e.EmployeeID, h))
    for eid, h in ids:   # qryEmployeeContacts_AppendEmployeeImport: the [SAME PERSON] contact
        ph = h["EmMobilePhone"]
        db.add(m.EmployeeContact(EmployeeID=eid, EmployeeContactFName=h["EmFirstName"], EmployeeContactLName=h["EmLastName"], EmployeeContactTitleID=0,
                                 EmployeeContactEmail=h["EmEmail"], EmployeeContactCell=ph, EmployeeContactCellCarrierID=17 if ph is not None else None,
                                 EmployeeContactTextMsgAddress=_text_msg_17(db, ph)))
    return {"employees": len(ids), "ids": [i for i, _ in ids]}


def _im_new_addresses(db: Session, hold: list[dict], params: dict, user) -> dict:
    if not restricted_ok():   # the whole import is employee addresses (I1)
        raise Stop("Not Authorized", "Employee addresses are not authorized on this site yet (approval list item I1).")
    n = 0
    for h in hold:   # both UPDATEs join on EmployeeID: unknown IDs are skipped, Nulls overwrite
        e = db.get(m.Employee, h["EmployeeID"]) if h["EmployeeID"] is not None else None
        if e is None:
            continue
        e.EmStreet, e.EmStateCityID, e.EmCity, e.EmState, e.EmZip, e.EmAddress = (h["EmStreet"], h["EmStateCityID"], h["EmCity"], h["EmState"],
                                                                                 h["EmZip"], h["EmAddress"])
        e.EmMailStreet, e.EmMailStateCityID, e.EmMailCity, e.EmMailState, e.EmMailZip, e.EmMailAddress = (
            h["EmStreet"], h["EmStateCityID"], h["EmCity"], h["EmState"], h["EmZip"], h["EmAddress"])
        n += 1
    return {"employees": n}


def _next_sort(db: Session, cid: int) -> int:
    """qryCustomerContacts_NextCustomerContactSort: Nz(Max(CustomerContactSort), 0) + 1."""
    return (db.execute(select(func.max(m.CustomerContact.CustomerContactSort)).where(m.CustomerContact.CustomerID == cid)).scalar() or 0) + 1


def create_isr_id(db: Session, c) -> int | None:
    """basMcLabor.CreateInternetSalesReadyID."""
    if c.CustomerNoCommunication:
        return 8
    have = set(db.execute(select(m.CustomerContact.CustomerContactTitleID).where(m.CustomerContact.CustomerID == c.CustomerID)).scalars())
    for title, isr in ((8, 9), (26, 10), (22, 1), (31, 24), (34, 26), (32, 25)):
        if title in have:
            return isr
    return None


def customer_is_set_up(db: Session, cid: int) -> bool:
    """basMcLabor.CustomerIsSetUp: contacts with all three titles 7 (Accounts Receivable), 17 (Invoices), 18 (Verify Hours)."""
    have = set(db.execute(select(m.CustomerContact.CustomerContactTitleID).where(m.CustomerContact.CustomerID == cid)).scalars())
    return {7, 17, 18} <= have


_UPD = ("MailStreet", "MailStateCityID", "MailCity", "MailState", "MailAddress", "MailZip", "Street", "StateCityID", "City", "State", "Zip", "Address",
        "CustWebSiteHLink", "CustFaxNum", "Phone", "RevenuePerYear", "EmployeeSize", "ImportNote")


def _p(params: dict, key: str, cast=int):
    v = params.get(key)
    if v in (None, ""):
        return None
    return cast(v)


def _im_customers(db: Session, hold: list[dict], params: dict, user, K: Kind) -> dict:
    key = K.key
    now, ini = datetime.now().replace(microsecond=0), _initials(user)
    nn = {"customers": (), "customers-2c": (1, 2), "customers-3c": (1, 2, 3), "customers-3cnew": (1, 2, 3)}[key]
    flag1 = _p(params, "cboCustomerUserFlag1", str)
    # ---- existing customers
    if key == "customers-2c":
        for h in hold:
            c = db.get(m.Customer, h["CustomerID"]) if h["CustomerID"] is not None else None
            if c is not None:
                for f in _UPD:
                    setattr(c, f, h[f])            # overwrites, even with Null
                if flag1 is not None:
                    c.CustomerUserFlag1 = flag1
    if key == "customers-3c":
        for h in hold:
            targets = ([h["CustomerID"]] if h["CustomerID"] else []) + [x["CustomerID"] for x in h.get("_multi") or []]
            for cid in targets:
                c = db.get(m.Customer, cid)
                if c is None:
                    continue
                for f in _UPD + (("CustomerDescription", "JobsSaved", "Industry") if restricted_ok() else ("CustomerDescription", "Industry")):   # PPELoanAmount: the saved query sets the import table's own column
                    if h[f] is not None:
                        setattr(c, f, h[f])
                if flag1 is not None:
                    c.CustomerUserFlag1 = flag1
    # ---- new customers
    entry_user = (_p(params, "cboCustEntryUserName", str) if key == "customers-3cnew" else None) or ini
    new_ids = []
    for h in hold:
        if h["CustomerID"] is not None:
            continue
        h["CustEntryUserName"], h["CustEntryTimestamp"] = entry_user, now.isoformat()
        vals = {f: h[f] for f in ("CustBusName",) + _UPD}
        vals.update(HunterID=_p(params, "cboHunterID"), CustomerTypeID=_p(params, "cboCustomerTypeID"),
                    AllowContractWith_PayrollCoID=_p(params, "cboAllowContractWith_PayrollCoID"), ContractSalesmanID=_p(params, "cboContractSalesmanID"),
                    CustStatusID=_p(params, "cboCustStatusID"), CustomerUserFlag1=flag1, WhereCustomerFoundID=_p(params, "cboWhereCustomerFoundID"),
                    BillRateOTMultiplier=1.5, CustEntryUserName=entry_user, CustEntryTimestamp=now, LegalStatusID=1)
        if key in ("customers-3c", "customers-3cnew"):
            vals.update({f: h[f] for f in (("CustomerDescription", "PPELoanAmount", "JobsSaved", "Industry") if restricted_ok()
                                           else ("CustomerDescription", "Industry"))})   # I7: only with separate authorization
        if key == "customers-3cnew":
            vals.update(CustomerLinkedInProfile=h["CustomerLinkedInProfile"], CustomerUserFlag8=_p(params, "cboCustomerUserFlag8", str),
                        CustomerLicenseNumber=h["CustomerLicenseNumber"], CustomerLicenseIssueDate=_dt(h["CustomerLicenseIssueDate"]),
                        CustomerLicenseExpDate=_dt(h["CustomerLicenseExpDate"]))
            if h["CustomerTypeID"] is not None:
                vals["CustomerTypeID"] = h["CustomerTypeID"]
        c = m.Customer(**vals)
        db.add(c)
        db.flush()
        h["CustomerID"] = c.CustomerID     # qry<X>_UpdateCustomerID (the inserted key instead of the timestamp + user + name join)
        new_ids.append(c.CustomerID)
    CC = m.CustomerContact
    # ---- contact updates (2C overwrites; 3C only where the import value is not Null)
    if key in ("customers-2c", "customers-3c"):
        for n in nn:
            for h in hold:
                pairs = [h[f"CustomerContactID{n}"]] + [x[f"CustomerContactID{n}"] for x in h.get("_multi") or []]
                for cid in pairs:
                    cc = db.get(CC, cid) if cid else None
                    if cc is None:
                        continue
                    for src, dst in ((f"CustomerContactLName{n}", "CustomerContactLName"), (f"CustomerContactFName{n}", "CustomerContactFName"),
                                     (f"CustomerContactEmail{n}", "CustomerContactEmail")):
                        if key == "customers-2c" or h[src] is not None:
                            setattr(cc, dst, h[src])
    # ---- contact inserts: one saved query per contact, each reading NextCustomerContactSort when it runs
    made = 0

    def insert(n, title, single, need, fname=None, extra=False):
        nonlocal made
        todo = []
        for h in hold:
            if not need(h):
                continue
            targets = []
            if single and h["CustomerID"] and h.get(f"CustomerContactID{n}", None) is None:
                targets.append(h["CustomerID"])
            if not single:
                targets += [x["CustomerID"] for x in h.get("_multi") or [] if x[f"CustomerContactID{n}"] is None]
            todo += [(cid, h) for cid in targets]
        sorts = {cid: _next_sort(db, cid) for cid, _ in todo}
        for cid, h in todo:
            kw = dict(CustomerID=cid, CustomerContactLName=h.get(f"CustomerContactLName{n}"), CustomerContactTitleID=title,
                      CustomerContactFName=fname(h) if fname else h.get(f"CustomerContactFName{n}"), CustomerContactEmail=h[f"CustomerContactEmail{n}"],
                      CustomerContactSort=sorts[cid], CustomerContactUserName=ini, CustomerContactTimestamp=now)
            if extra:
                cell = h[f"CustomerContactCell{n}"]
                kw.update(CustomerContactCell=cell, CustomerContactNotes=h[f"CustomerContactNotes{n}"])
                if restricted_ok():   # I10: only with separate authorization
                    kw.update(CustomerContactCellCarrierID=17, CustomerContactTextMsgAddress=_digits_at(cell, "textmagic.com"),
                              CustomerContactLinkedInProfile=h[f"CustomerContactLinkedInProfile{n}"])
            db.add(CC(**kw))
            made += 1
        db.flush()

    def has(k):
        return lambda h: h[k] is not None

    if key == "customers":
        insert(1, 22, True, has("CustomerContactEmail1"), fname=lambda h: "Info")
        insert(2, 26, True, has("CustomerContactEmail2"), fname=lambda h: h["CustomerContactFName2"] if h["CustomerContactFName2"] is not None else "B2B")
    elif key == "customers-2c":
        insert(1, 22, True, has("CustomerContactEmail1"))
        insert(2, 26, True, lambda h: h["CustomerContactFName2"] is not None and h["CustomerContactEmail2"] is not None)
    elif key == "customers-3c":
        for n, title in ((1, 34), (2, 22), (3, 26)):
            insert(n, title, True, has(f"CustomerContactEmail{n}"))
            insert(n, title, False, has(f"CustomerContactEmail{n}"))
    else:
        insert(1, 34, True, lambda h: h["CustomerContactLName1"] is not None and h["CustomerContactFName1"] is not None, extra=True)
        insert(2, 22, True, has("CustomerContactFName2"), extra=True)
        insert(3, 26, True, has("CustomerContactFName3"), extra=True)
    # ---- Internet Sales Ready (A then B), single then multiple
    touched = [h["CustomerID"] for h in hold if h["CustomerID"]] + [x["CustomerID"] for h in hold for x in h.get("_multi") or []]
    for cid in dict.fromkeys(touched):
        c = db.get(m.Customer, cid)
        if c is None:
            continue
        c.InternetSalesReadyID = create_isr_id(db, c)
        c.InternetSalesReadyUserName, c.InternetSalesReadyTimestamp = (ini, now) if c.InternetSalesReadyID is not None else (None, None)
        if key == "customers":
            c.CustomerIsSetUp = customer_is_set_up(db, cid)
    permits = 0
    if key == "customers-3cnew" and restricted_ok():   # H9: only with separate authorization
        for h in hold:
            if h["PermitDate"] is not None:
                db.add(m.CustomerPermit(CustomerID=h["CustomerID"], CustomerPermitStreet=h["PermitStreet"], CustomerPermitStateCityID=h["PermitStateCityID"],
                                        CustomerPermitCity=h["PermitCity"], CustomerPermitState=h["PermitState"], CustomerPermitDate=_dt(h["PermitDate"]),
                                        CustomerPermitFee=h["PermitFee"], CustomerPermitValue=h["PermitValue"], CustomerPermitUserName=ini,
                                        CustomerPermitTimestamp=now))
                permits += 1
    return {"new_customers": len(new_ids), "ids": new_ids, "contacts": made, "permits": permits}


# ------------------------------------------------------------------ Import Safety Check (website only - NOT in Access)
def parity_mode() -> bool:
    """May a request import exactly as Access does, past the Import Safety Check? Only in the isolated parity tests."""
    return bool(settings.import_access_parity) and not settings.is_real_data


SAFETY_HELP = ("\n\nNothing was imported. Correct the marked rows, then press Check and Import again:\n- an address: double-click City, State and choose (or Clear) the city, or retype the street / zip;\n- a missing city ID: double-click City, State and choose the city;\n- a repeated row: select it by its row selector and press Delete.")


def safety_findings(K: Kind, hold: list[dict]) -> list[tuple[str, list[int]]]:
    """Problems Access would import without a word (docs/production/this-week-import-quirks.md): (finding, row IDs). The
    Access logic above is untouched; these stop the Import before it commits and the user corrects the rows."""
    out: list[tuple[str, list[int]]] = []

    def add(text, rows):
        if rows:
            out.append((text, [h[K.pk] for h in rows]))

    def differs(a, b):
        return (a or "") != (b or "")

    if K.key == "employees":
        add("Mailing address does not match the row's own city / state (it was carried over from another row)",
            [h for h in hold if differs(h["EmMailAddress"], full_address(None, None, h["EmMailCity"], h["EmMailState"], None))])
    if K.key in ("employees", "new-addresses"):
        add("City is filled but has no city ID (State was chosen by hand for a city that already exists)",
            [h for h in hold if h["EmCity"] is not None and h["EmStateCityID"] is None])
    if K.key.startswith("customers"):
        add("Street address does not match the row's own city / state (it was carried over from another row or from the permit)",
            [h for h in hold if differs(h["Address"], full_address(None, h["MailStreet"], h["City"], h["State"], h["MailZip"]))])
    seen: dict = {}
    dup = []
    for h in hold:
        sig = tuple((k, h[k]) for k in K.cols if k not in ("ImportStatus", "CustEntryUserName", "CustEntryTimestamp"))
        if sig in seen:
            dup.append(h)
        seen.setdefault(sig, h[K.pk])
    add("Identical rows (Analyze was run more than once, or the file repeats a line)", dup)
    if K.key == "customers-3cnew":
        names: dict = {}
        add("The same Company Name more than once (this import has no repeat check)",
            [h for h in hold if h not in dup and names.setdefault(low(h["CustBusName"] or ""), h[K.pk]) != h[K.pk]])
    return out


def safety_stop(found: list[tuple[str, list[int]]]) -> dict:
    """The hard stop: the message, and for every affected row what is wrong with it."""
    def ids(v):
        return ", ".join(str(i) for i in v[:12]) + (" ..." if len(v) > 12 else "")

    rows: dict = {}
    for text, v in found:
        for i in v:
            rows.setdefault(str(i), []).append(text)
    return {"ok": False, "guard": True, "hard": True, "title": "Import Safety Check", "findings": [f"{t} - ID {ids(v)}." for t, v in found], "rows": rows,
            "message": "The website stopped this import (Access would have imported these rows as they are):\n\n"
                       + "\n".join(f"- {t} - ID {ids(v)}." for t, v in found) + SAFETY_HELP}


ANALYZE = {"employees": _an_employees, "new-addresses": _an_new_addresses}
CHECK = {"employees": _ck_employees, "new-addresses": _ck_new_addresses}
IMPORT = {"employees": _im_employees, "new-addresses": _im_new_addresses}


# ------------------------------------------------------------------ the combo lists of the six forms
def _lists(db: Session, K: Kind) -> dict:
    def rows(q):
        return [[("" if v is None else v) for v in r] for r in db.execute(q)]

    def act(col):
        return func.coalesce(col, False)

    S, ST, SC = m.PullDownSalesman, m.PullDownState, m.PullDownStateCity
    states = rows(select(ST.PullDownStateID, ST.PullDownState).order_by(ST.PullDownStateSort, ST.PullDownState))
    out: dict = {"cboStateID": states}
    if K.key in ("employees", "new-addresses"):
        out["sheet:cboEmState"] = rows(select(ST.PullDownState, ST.PullDownStateName, ST.PullDownStateID).order_by(ST.PullDownStateSort, ST.PullDownState))
    if K.key == "new-addresses":
        return {"sheet:cboEmState": out["sheet:cboEmState"]}
    if K.key == "employees":
        T, Q, ES, G, H = m.PullDownTrade, m.PullDownQualification, m.PullDownEmployeeStatus, m.PullDownGrade, m.PullDownHowReferred
        out["cboEmTradeID"] = rows(select(T.PullDownTradeID, T.PullDownTrade).order_by(T.PullDownTradeSort, T.PullDownTrade))
        out["cboEmQualificationID"] = rows(select(Q.PullDownQualificationID, Q.PullDownQualification).order_by(Q.PullDownQualificationSort, Q.PullDownQualification))
        out["cboEmEmployeeStatusID"] = rows(select(ES.PullDownEmployeeStatusID, ES.PullDownEmployeeStatus).order_by(ES.PullDownEmployeeStatusSort, ES.PullDownEmployeeStatus))
        out["cboEmGradeID"] = rows(select(G.PullDownGradeID, G.PullDownGrade).order_by(G.PullDownGradeSort, G.PullDownGrade))
        hr = db.execute(select(H)).scalars().all()
        hr.sort(key=lambda r: ("Active" if r.PullDownHowReferredActive else "Inactive", r.PullDownHowReferredSort or 0, r.PullDownHowReferred or ""))
        out["cboEmHowReferredID"] = [[r.PullDownHowReferredID, r.PullDownHowReferred or "", "Active" if r.PullDownHowReferredActive else "Inactive"] for r in hr]
        for k in ("cboEmTradeID", "cboEmQualificationID", "cboEmEmployeeStatusID", "cboEmHowReferredID"):
            out["sheet:" + k] = out[k]
        return out
    sales = sorted(([s.PullDownSalesmanID, f"{s.PullDownSalesmanFName or ''} {s.PullDownSalesmanLName or ''}"] for s in db.execute(select(S)).scalars()),
                   key=lambda r: r[1].lower())
    CT, PC, CS, W, CCT = m.PullDownCustomerType, m.PullDownContractWithPayrollCo, m.PullDownCustStatus, m.PullDownWhereCustomerFound, m.PullDownCustomerContactTitle
    out["cboHunterID"] = out["cboContractSalesmanID"] = sales
    out["cboCustomerTypeID"] = rows(select(CT.PullDownCustomerTypeID, CT.PullDownCustomerType, CT.PullDownCustomerTypeContractWith_PayrollCoID)
                                    .order_by(CT.PullDownCustomerTypeSort, CT.PullDownCustomerType))
    # the Description column (0 wide in Access) is not on the website
    out["cboAllowContractWith_PayrollCoID"] = [[i, n or "", "", ini or ""] for i, n, ini in db.execute(
        select(PC.PullDownContractWith_PayrollCoID, PC.PullDownContractWith_PayrollCoName, PC.PullDownContractWith_PayrollCoInitials))]
    out["cboCustStatusID"] = rows(select(CS.PulldownCustStatusID, CS.PulldownCustStatus).order_by(CS.PulldownCustStatusSort, CS.PulldownCustStatus))
    out["cboCustomerUserFlag1"] = rows(select(m.Customer.CustomerUserFlag1).where(m.Customer.CustomerUserFlag1.is_not(None)).distinct().order_by(m.Customer.CustomerUserFlag1))
    wf = db.execute(select(W)).scalars().all()
    wf.sort(key=lambda r: ("Active" if r.PullDownWhereCustomerFoundActive else "Inactive", r.PullDownWhereCustomerFoundSort or 0, r.PullDownWhereCustomerFound or ""))
    out["cboWhereCustomerFoundID"] = [[r.PullDownWhereCustomerFoundID, r.PullDownWhereCustomerFound or "", "Active" if r.PullDownWhereCustomerFoundActive else "Inactive"] for r in wf]
    out["cboCity"] = rows(select(SC.City, ST.PullDownState, ST.PullDownStateID).join(ST, SC.StateID == ST.PullDownStateID).where(SC.City != "<UNKNOWN>")
                          .order_by(SC.City, ST.PullDownState))
    if K.key == "customers":
        out["cboCustomerContactTitleID"] = rows(select(CCT.PullDownCustomerContactTitleID, CCT.PullDownCustomerContactTitle)
                                                .order_by(CCT.PullDownCustomerContactTitleSort, CCT.PullDownCustomerContactTitle))
    if K.key == "customers-3cnew":
        out["cboCustomerUserFlag8"] = rows(select(m.Customer.CustomerUserFlag8).where(m.Customer.CustomerUserFlag8.is_not(None)).distinct().order_by(m.Customer.CustomerUserFlag8))
        O = m.OfficeStaff
        out["cboCustEntryUserName"] = rows(select(O.Initials, O.OfficeStaffFullName).where(O.Initials.not_in(("0", "1")), act(O.OfficeStaffActive))
                                           .order_by(O.Initials))
        out["cboCustomerTypeIDCopy"] = out["sheet:cboCustomerTypeID"] = [r[:2] for r in out["cboCustomerTypeID"]]
    return out


# ------------------------------------------------------------------ routes
class XlsxBody(BaseModel):
    filename: str = Field(..., max_length=260)
    data_b64: str = Field(..., max_length=14_000_000)


class MatchRow(BaseModel):
    ImportField: str = Field(..., max_length=255)
    FieldID: int | None = None


class AnalyzeBody(BaseModel):
    rows: list[dict] = Field(default_factory=list, max_length=20000)
    match: list[MatchRow] = Field(default_factory=list, max_length=500)
    hold: list[dict] = Field(default_factory=list, max_length=20000)
    next_id: int = 1


class HoldBody(BaseModel):
    hold: list[dict] = Field(default_factory=list, max_length=20000)
    params: dict = Field(default_factory=dict)
    as_access: bool = False   # isolated parity tests only (settings.import_access_parity): import exactly as Access would


def _clean_hold(K: Kind, hold: list[dict]) -> list[dict]:
    """Only the holding table's own columns come back from the browser (plus the 3C customer list)."""
    out = []
    for r in hold:
        h = {k: r.get(k) for k in K.cols}
        h[K.pk] = int(r[K.pk])
        if K.key == "customers-3c":
            h["_multi"] = [{k: (None if x.get(k) is None else int(x[k])) for k in ("CustomerID", "CustomerContactID1", "CustomerContactID2", "CustomerContactID3")}
                           for x in (r.get("_multi") or [])]
        out.append(h)
    return out


@router.get("/{kind}/meta")
def import_meta(kind: str, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    K = _kind(kind)
    from pathlib import Path as _P
    import os as _os
    folder = _P(_os.environ.get("IMPORT_TEMPLATE_DIR") or _P(__file__).resolve().parents[2] / "import_templates")
    return {"caption": K.caption, "fields": _fields(db, K), "lists": _lists(db, K), "initials": _initials(user),
            "template": {"name": K.template, "source": "office" if (folder / K.template).is_file() else "generated"},
            "restricted_ok": restricted_ok()}


def office_template(name: str, headers: list[str]) -> Response:
    """cmdCreate_Click copies the office template <RootFolder>/00 Templates/<name>. When the office has placed that workbook in
    the website's template folder (IMPORT_TEMPLATE_DIR, default backend/import_templates) it is served unchanged; otherwise a
    workbook with the field names of the office's own tbl<X>Data (its last imported file) is generated. X-Template-Source says which."""
    import os
    from pathlib import Path

    from ..xlsx_writer import workbook
    folder = Path(os.environ.get("IMPORT_TEMPLATE_DIR") or Path(__file__).resolve().parents[2] / "import_templates")
    f = folder / name
    data, source = (f.read_bytes(), "office") if f.is_file() else (workbook("Sheet1", headers, []), "generated")
    # a generated workbook is named as a substitute so it is never mistaken for the office template
    shown = name if source == "office" else name.replace(".xlsx", " (website substitute).xlsx")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{shown}"', "X-Template-Source": source})


@router.get("/{kind}/template")
def import_template(kind: str, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    K = _kind(kind)
    return office_template(K.template, K.headers)


@router.post("/{kind}/read")
def import_read(kind: str, body: XlsxBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdBrowse_Click: the first worksheet (row 1 = field names, a blank header = F<n>); one match row per field with the
    DefaultImportField match."""
    from ..xlsx_reader import XlsxError, first_sheet_rows
    K = _kind(kind)
    try:
        sheet = first_sheet_rows(base64.b64decode(body.data_b64))
    except (XlsxError, ValueError) as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    if not sheet:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The workbook's first worksheet is empty.")
    hdr = [("" if h is None else str(h).strip()) or f"F{i + 1}" for i, h in enumerate(sheet[0])]
    rows = [dict(zip(hdr, r)) for r in sheet[1:] if any(v not in (None, "") for v in r)]
    default: dict = {}
    for f in _fields(db, K):
        if f["default"] is not None:
            default.setdefault(f["default"], f["id"])
    return {"fields": hdr, "rows": rows, "match": [{"ImportField": h, "FieldID": default.get(h)} for h in hdr]}


@router.post("/{kind}/analyze")
def import_analyze(kind: str, body: AnalyzeBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdAnalyze_Click: the two match checks, INSERT of the matched columns (appended - Access does not empty the holding
    table), the blank rows deleted, BlankToNullAllFields, then the form's own analysis and HideColumns."""
    K = _kind(kind)
    used = [x for x in body.match if x.FieldID is not None]
    if not used:
        return {"ok": False, "title": "Cannot Analyze", "message": "Please match some Import Fields with Database Fields before attempting to Analyze."}
    counts: dict = {}
    for x in used:
        counts[x.FieldID] = counts.get(x.FieldID, 0) + 1
    rep = sum(1 for n in counts.values() if n > 1)
    if rep:
        return {"ok": False, "title": "Cannot Analyze",
                "message": f"{rep} Database Field(s) have been repeated.  You may only use a Database Field once when you match Import Fields."}
    fields = _fields(db, K)
    by_id = {f["id"]: f for f in fields}
    pairs = [(x.ImportField, by_id[x.FieldID]["field"]) for x in used if x.FieldID in by_id and by_id[x.FieldID]["field"] in K.cols]
    hold = _clean_hold(K, body.hold)
    nid = body.next_id
    for r in body.rows:
        h = dict.fromkeys(K.cols)
        h[K.pk] = nid
        nid += 1
        for imp, fn in pairs:
            h[fn] = _coerce(r.get(imp), K.cols[fn])
        if K.key == "customers-3c":
            h["_multi"] = []
        hold.append(h)
    hold = [h for h in hold if h[K.blank] is not None and str(h[K.blank]).strip() != ""]
    for h in hold:   # BlankToNullAllFields
        for c, t in K.cols.items():
            if t == "t" and h[c] is not None:
                h[c] = str(h[c]).strip() or None
    try:
        if kind in ANALYZE:
            ANALYZE[kind](db, hold, user)
        else:
            _an_customers(db, hold, user, K)
    except Stop as s:
        db.commit()   # the city rows Analyze added before it stopped stay, as in Access
        return {"ok": False, "title": s.title, "message": s.message, "rows": hold, "next_id": nid}
    db.commit()
    ctl = [f for f in fields if f["control"]]
    return {"ok": True, "title": "Analyze", "message": ANALYZED, "rows": hold, "next_id": nid, "hide_problem": not ctl,
            "columns": {f["control"]: f["hidden"] for f in ctl}}


@router.post("/{kind}/check")
def import_check(kind: str, body: HoldBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cmdCheck_Click / BuildImportStatus."""
    K = _kind(kind)
    hold = _clean_hold(K, body.hold)
    if not hold:
        return {"ok": False, "title": "Check", "message": "There is no import data to check."}
    for h in hold:
        h["ImportStatus"] = None
    req = [f for f in _fields(db, K) if f["required"]]
    (CHECK[kind] if kind in CHECK else _ck_customers)(db, hold, req, K, body.params)
    for h in hold:
        if h["ImportStatus"] is None or h["ImportStatus"] == "":
            h["ImportStatus"] = OK
    bad = sum(1 for h in hold if h["ImportStatus"] != OK)
    msg = (f"There are {bad} import records that have a problem that will prevent them from being imported.  Please check the Import Status column."
           if bad else "All of the import records are ready to import.")
    return {"ok": True, "title": "Check", "message": msg, "status": {str(h[K.pk]): h["ImportStatus"] for h in hold}}


@router.post("/{kind}/import")
def import_run(kind: str, body: HoldBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdImport_Click after its prompts: every row must be 'OK to import' (checked again here), the customer forms need Where
    Found; then the form's INSERT / UPDATE statements in the Access order, in one transaction (Access has none)."""
    K = _kind(kind)
    hold = _clean_hold(K, body.hold)
    bad = sum(1 for h in hold if (h["ImportStatus"] or "") != OK)
    if bad:
        return {"ok": False, "title": "Import Failed", "message": f"There are {bad} import records that have not been Checked or that have a problem "
                "preventing them from being imported.  Please check the Import Status column."}
    if kind.startswith("customers") and body.params.get("cboWhereCustomerFoundID") in (None, ""):
        return {"ok": False, "title": "Missing Information", "message": "Please select a value for Where Found."
                if kind == "customers" else "Please select a value for Where Found (used only for new customers)."}
    found = safety_findings(K, hold)
    if found and not (body.as_access and parity_mode()):   # a hard stop; as_access exists for the isolated parity tests only
        return safety_stop(found)
    try:
        res = (IMPORT[kind](db, hold, body.params, user) if kind in IMPORT else _im_customers(db, hold, body.params, user, K))
        db.commit()
    except Stop as s:
        db.rollback()
        return {"ok": False, "title": s.title, "message": s.message}
    except Exception as e:  # noqa: BLE001 - Access shows Err.Number & " " & Err.Description; nothing is kept here
        db.rollback()
        return {"ok": False, "title": "cmdImport_Click()", "message": str(e).split("\n")[0][:400]}
    audit.record(user, f"import.{kind}", "tblCustomer" if kind.startswith("customers") else "tblEmployee", None, None,
                 {"rows": len(hold), **{k: v for k, v in res.items() if k != "ids"}}, summary=f"{K.caption}: {len(hold)} rows")
    return {"ok": True, "title": "Import", "message": K.done, **res}


# ------------------------------------------------------------------ the datasheet's City / State helpers
class StateCityBody(BaseModel):
    state_id: int
    city: str = Field(..., min_length=1, max_length=255)
    create: bool = False


@router.post("/state-city")
def state_city(body: StateCityBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cboEmState_BeforeUpdate / _AfterUpdate: DLookup of (StateID, City); create = the Yes on '<city>, <state> does not exist
    yet in the master list of Cities.  Add it now?'."""
    SC = m.PullDownStateCity
    hit = db.execute(select(SC.PullDownStateCityID).where(SC.StateID == body.state_id, func.lower(SC.City) == low(body.city))
                     .order_by(SC.PullDownStateCityID)).scalars().first()
    if hit is None and body.create:
        row = SC(StateID=body.state_id, City=body.city, PullDownStateCityActive=True)
        db.add(row)
        db.commit()
        audit.record(user, "import.state_city", "tblPullDownStateCities", row.PullDownStateCityID, None, {"StateID": body.state_id, "City": body.city},
                     summary="City added from an import")
        hit = row.PullDownStateCityID
    return {"id": hit}


@router.get("/city-state/lists")
def city_state_lists(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmCityAndState: cboStateID (ID, State, Name, Valid) and every city by state (ID, City, Valid, Active / Inactive) in
    its sort order."""
    from sqlalchemy import null

    ST, SC = m.PullDownState, m.PullDownStateCity
    sv = ST.PullDownStateValidated if ST.PullDownStateValidated is not None else null()            # pending columns: not mapped on real data
    cv = SC.PullDownStateCityValidated if SC.PullDownStateCityValidated is not None else null()
    states = [{"id": i, "state": s, "name": n, "valid": "Valid" if v else ""}
              for i, s, n, v in db.execute(select(ST.PullDownStateID, ST.PullDownState, ST.PullDownStateName, sv)
                                           .order_by(ST.PullDownStateSort, ST.PullDownState))]
    cities = [{"id": i, "state_id": sid, "city": c, "valid": "Valid" if v else "", "active": "Active" if a else "Inactive"}
              for i, sid, c, v, a in db.execute(select(SC.PullDownStateCityID, SC.StateID, SC.City, cv, SC.PullDownStateCityActive)
                                                .order_by(SC.PullDownStateCitySort, SC.City))]
    return {"states": states, "cities": cities}


class ValidationBody(BaseModel):
    state_city_id: int


@router.post("/city-state/request-validation")
def request_city_validation(body: ValidationBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """frmCityAndState.RequestCityValidation: PullDownStateCityNotes = IIf(Notes Is Null, note, Notes & '; ' & note) with
    note = 'Request validation <initials> <short date>'."""
    if m.PullDownStateCity.PullDownStateCityNotes is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "City validation requests are not available on this site yet: the columns are waiting for approval.")
    sc = db.get(m.PullDownStateCity, body.state_city_id)
    if sc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "City not found.")
    d = datetime.now()
    note = f"Request validation {_initials(user)} {d.month}/{d.day}/{d.year}"
    sc.PullDownStateCityNotes = note if sc.PullDownStateCityNotes is None else f"{sc.PullDownStateCityNotes}; {note}"
    db.commit()
    audit.record(user, "import.city_validation", "tblPullDownStateCities", sc.PullDownStateCityID, None, {"note": note}, summary="City validation requested")
    return {"ok": True, "notes": sc.PullDownStateCityNotes}
