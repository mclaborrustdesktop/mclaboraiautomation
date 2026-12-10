"""frmEmailTemplates ("Email/Text/Letter/Postcard Templates", This Week S Admin > Email/Text Templates) and
frmEmailTemplatesPreview, ported from their VBA (spec_r14_email_templates.md sections 1-3).

The editor never sends. Save is EmailTemplateSave (Valid, PlainText for a Text template, the 15 columns, the newsletter columns
nulled when the Newsletter selection is removed, a Copy carries them over); the list is frmEmailTemplatesList (Type filter required,
Send Type optional, name search, ORDER BY Sort, name); Up / Down / Delete renumber the filtered list as the VBA does; the Query
for Data field picker lists the output columns of the qryEmailTemplates_* queries (an allow-list: the injury date and claim
number of the Accident queries and the EmployeeContact relationship / emergency columns are not offered); Company Address is
CompanyAddress(...) over tblPullDownContractWith_PayrollCo; Preview runs the field replacement against the office's default
records (basGlobal glngcDefault*). Signature / Logo pictures are the office image files, uploaded to the website."""
from __future__ import annotations

import html
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from .. import models as m
from ..database import get_db
from ..security import require_feature

router = APIRouter(prefix="/api/tracking/email-templates", tags=["tracking"])
E = m.EmailTemplate

TYPES = ["Accident", "Customer", "Employee", "Newsletter"]
SEND_TYPES = ["Email", "Text", "Letter", "Postcard"]
# basGlobal glngcDefault* - the records the Preview fills the template queries from
DEFAULT_IDS = {"customer": 711, "customer_contact": 1867, "employee": 10886, "employee_contact": 8847, "newsletter_contact": 0}

_CC = ["CustomerContactID", "CustomerID", "CustomerContactPriority", "CustomerContactLName", "CustomerContactFName", "CustomerContactTitleID",
       "CustomerContactEmail", "CustomerContactCell", "CustomerContactCellCarrierID", "CustomerContactTextMsgAddress", "CustomerContactOfficePhone",
       "CustomerContactNotes", "CustomerContactSort", "CustomerContactUserName", "CustomerContactTimestamp", "CustomerContactKickback",
       "CustomerContactKickbackTimes", "CustomerContactLinkedInProfile"]
_EC = ["EmployeeContactID", "EmployeeID", "EmployeeContactFName", "EmployeeContactLName", "EmployeeContactTitleID", "EmployeeContactEmail",
       "EmployeeContactCell", "EmployeeContactCellCarrierID", "EmployeeContactTextMsgAddress", "EmployeeContactPhone",
       "EmployeeContactEmailKickbackNotes", "EmployeeContactEmailKickbackCount", "EmployeeContactTextMsgAddressKickbackNotes",
       "EmployeeContactTextMsgAddressKickbackCount"]   # Relationship / Emergency are not offered (family / emergency contacts)
_CUST = ["CustomerID", "CustBusName", "CustomerCity", "CustomerState", "CustomerType", "CustomerTypeAKA1", "CustomerTypeAKA2", "CustomerContactLName",
         "CustomerContactFName", "CustomerContactFullName", "CustomerContactTitle", "OfficeStaffFullName", "OfficeStaffTitle"]
_EMP_L = ["EmployeeID", "EmFirstName", "EmLastName", "EmFullName", "EmCity", "EmState", "Trade", "OfficeStaffFullName", "OfficeStaffTitle",
          "CompanyName", "FullCompany", "CompanyPhone"]
# the output columns of each qryEmailTemplates_* query, in the query's column order (the Access field picker lists them A-Z)
QUERY_FIELDS: dict[str, list[str]] = {
    "qryEmailTemplates_Accident": ["ProjectAccidentReportID", "SiteName", "EmFirstName", "EmLastName", "EmFullName", "InsuranceCompanyName",
                                   "ClaimsAdjusterFName", "ClaimsAdjusterLName", "ClaimsAdjusterFullName", "OfficeStaffFullName", "OfficeStaffTitle"],
    "qryEmailTemplates_AccidentClaimsAdjuster": ["ProjectAccidentReportID", "InsuranceCompanyName", "ClaimsAdjusterFName", "ClaimsAdjusterLName",
                                                 "ClaimsAdjusterFullName", "OfficeStaffFullName", "OfficeStaffTitle"],
    "qryEmailTemplates_Customer": _CUST,
    "qryEmailTemplates_CustomerContact": _CC + ["CustomerContactFullName", "CustomerContactTitle", "OfficeStaffFullName", "OfficeStaffTitle"],
    "qryEmailTemplates_CustomerLetter": _CUST + ["CompanyName", "FullCompany"],
    "qryEmailTemplates_CustomerPostcard": _CUST + ["CompanyName", "FullCompany"],
    "qryEmailTemplates_Employee": ["EmployeeID", "EmFirstName", "EmLastName", "EmFullName", "EmCity", "EmState", "Trade", "EmployeeContactFName",
                                   "EmployeeContactLName", "EmployeeContactFullName", "EmployeeContactTitle", "OfficeStaffFullName", "OfficeStaffTitle"],
    "qryEmailTemplates_EmployeeContact": ["EmFirstName", "EmLastName", "EmFullName"] + _EC + ["EmployeeContactFullName", "EmployeeContactTitle",
                                                                                            "OfficeStaffFullName", "OfficeStaffTitle"],
    "qryEmailTemplates_EmployeeLetter": _EMP_L,
    "qryEmailTemplates_EmployeePostcard": _EMP_L,
    "qryEmailTemplates_NewsletterContact": ["NewsletterContactFirstName", "NewsletterContactLastName", "NewsletterContactFullName",
                                            "OfficeStaffFullName", "OfficeStaffTitle"],
}
NEWSLETTER_COLS = ["EmailTemplateMonthYear"] + [f"EmailTemplate{k}{i}" for i in range(1, 5) for k in ("ImagePath", "ImageCaption", "ImageCaptionLink", "Text")]
IMAGE_DIR = Path(os.environ.get("EMAIL_TEMPLATE_IMAGE_DIR", "./email_template_images"))


def _out(t: m.EmailTemplate) -> dict:
    return {c.key: getattr(t, c.key) for c in E.__table__.columns}


def _list(db: Session, type_: str | None, send_type: str | None, search: str | None) -> list[m.EmailTemplate]:
    """frmEmailTemplatesList: EmailTemplateType = the Type filter (blank -> nothing), Send Type Like the filter or *, the name
    filter Like '*text*'; ORDER BY EmailTemplateSort, EmailTemplate."""
    if not type_:
        return []
    q = select(E).where(E.EmailTemplateType == type_)
    if send_type:
        q = q.where(E.EmailTemplateSendType == send_type)
    rows = db.execute(q).scalars().all()
    if search:
        rows = [r for r in rows if search.lower() in (r.EmailTemplate or "").lower()]
    return sorted(rows, key=lambda r: (r.EmailTemplateSort is None, r.EmailTemplateSort or 0, (r.EmailTemplate or "").lower()))


@router.get("")
def list_templates(type: str | None = Query(None, max_length=20), send_type: str | None = Query(None, max_length=20),
                   search: str | None = Query(None, max_length=255), db: Session = Depends(get_db),
                   user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    rows = [{"EmailTemplateID": r.EmailTemplateID, "EmailTemplateType": r.EmailTemplateType, "EmailTemplateSendType": r.EmailTemplateSendType,
             "EmailTemplate": r.EmailTemplate, "EmailTemplateSort": r.EmailTemplateSort} for r in _list(db, type, send_type, search)]
    reports = [{"id": r.EmailTemplateReportID, "name": r.EmailTemplateReport, "form": r.EmailTemplateReportForm}
               for r in db.execute(select(m.EmailTemplateReport).order_by(m.EmailTemplateReport.EmailTemplateReport)).scalars()]
    return {"rows": rows, "reports": reports, "queries": sorted(QUERY_FIELDS)}


@router.get("/meta/query-fields")
def query_fields(query: str = Query(..., max_length=255), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """FillQueryFieldNames(cboEmailTemplateQuery) -> frmQueryFieldNames (ORDER BY QueryFieldName)."""
    return sorted(QUERY_FIELDS.get(query, []), key=str.lower)


def company_address(name, street, city, state, zip_, phone, fax, prefix800=True, three_line=True) -> str | None:
    """basMcLabor.CompanyAddress."""
    l1 = name or ""
    l2 = ""
    if street:
        l2 += f"{street}, "
    if city:
        l2 += f"{city}, "
    if state:
        l2 += f"{state} "
    if zip_:
        z = str(zip_)
        if len(z) != 5 and z[:6].isdigit() and len(z) >= 9:
            z = f"{z[:5]}-{z[5:9]}"
        l2 += z
    l3 = ""
    if phone:
        l3 = ("Phone 1-" if prefix800 and str(phone).startswith("800") else "Phone ") + str(phone)
    if fax:
        if l3:
            l3 += "  "
        l3 += ("Fax 1-" if prefix800 and str(fax).startswith("800") else "Fax ") + str(fax)
    parts = [l1, l2.strip(), l3] if three_line else [l1, f"{l2.strip()}  {l3}".strip()]
    out = "\r\n".join(parts).strip()
    return out or None


@router.get("/meta/company-addresses")
def company_addresses(db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboCompanyAddress: Name, CompanyAddress(...), ModifiedAddress ("(800) " -> "1-800-", " Fax" -> "* Fax");
    ORDER BY Nz(Sort, 99), Name."""
    P, S = m.PullDownContractWithPayrollCo, m.PullDownState
    rows = db.execute(select(P, S.PullDownState).outerjoin(S, S.PullDownStateID == P.PullDownContractWith_PayrollCoStateID)).all()
    rows.sort(key=lambda r: (r[0].PullDownContractWith_PayrollCoSort if r[0].PullDownContractWith_PayrollCoSort is not None else 99,
                             (r[0].PullDownContractWith_PayrollCoName or "").lower()))
    out = []
    for p, st in rows:
        a = company_address("", p.PullDownContractWith_PayrollCoStreet, p.PullDownContractWith_PayrollCoCity, st or "",
                            p.PullDownContractWith_PayrollCoZip, p.PullDownContractWith_PayrollCoPhone, p.PullDownContractWith_PayrollCoFaxNum)
        mod = None if a is None else a.replace("(800) ", "1-800-").replace(" Fax", "* Fax")
        out.append({"name": p.PullDownContractWith_PayrollCoName, "address": a, "modified": mod})
    return out


@router.get("/{template_id}")
def get_template(template_id: int, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """EmailTemplateRetrieve."""
    t = db.get(E, template_id)
    if t is None:
        return {"ok": False, "title": "Retrieve Failed", "message": "Nothing to retrieve."}
    return {"ok": True, "template": _out(t), "fields": sorted(QUERY_FIELDS.get(t.EmailTemplateQuery or "", []), key=str.lower)}


@router.get("/meta/name-check")
def name_check(name: str = Query(..., max_length=255), db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """DCount("EmailTemplateID","tblEmailTemplates","EmailTemplate = '<name>'") > 0."""
    return {"exists": db.execute(select(func.count()).select_from(E).where(E.EmailTemplate == name)).scalar_one() > 0}


@router.get("/meta/next-sort")
def next_sort(type: str = Query(..., max_length=20), db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """cboEmailTemplateType_AfterUpdate: Nz(DMax("EmailTemplateSort","tblEmailTemplates","EmailTemplateType='<type>'"),0)+1."""
    return {"sort": (db.execute(select(func.max(E.EmailTemplateSort)).where(E.EmailTemplateType == type)).scalar_one() or 0) + 1}


class TemplateBody(BaseModel):
    EmailTemplateID: int | None = None
    EmailTemplate: str | None = Field(None, max_length=255)
    EmailTemplateType: str | None = Field(None, max_length=255)
    EmailTemplateSendType: str | None = Field(None, max_length=255)
    EmailTemplateSort: int | None = None
    EmailTemplateQuery: str | None = Field(None, max_length=255)
    EmailTemplateViewEmail: bool = False
    EmailTemplateFutureCallDays: int | None = None
    EmailTemplateAddresses: str | None = Field(None, max_length=4000)
    EmailTemplateAddressesCc: str | None = Field(None, max_length=4000)
    EmailTemplateAddressesBcc: str | None = Field(None, max_length=4000)
    EmailTemplateSubject: str | None = Field(None, max_length=255)
    EmailTemplateBody: str | None = Field(None, max_length=500_000)
    EmailTemplateReportID: int | None = None
    EmailTemplateSignaturePath: str | None = Field(None, max_length=1000)
    EmailTemplateLogoPath: str | None = Field(None, max_length=1000)
    copy_from_id: int | None = None   # varCopyEmailTemplateID: the newsletter fields of the copied template


def _blank(v):
    return v is None or (isinstance(v, str) and v.strip() == "")


def valid(b: TemplateBody) -> str | None:
    """frmEmailTemplates.Valid() (title "Missing Information")."""
    if _blank(b.EmailTemplate):
        return "Please enter a value for Template."
    if _blank(b.EmailTemplateType):
        return "Please enter a value for Email Type."
    if _blank(b.EmailTemplateSendType):
        return "Please enter a value for Send Type."
    if b.EmailTemplateSendType == "Email":
        if _blank(b.EmailTemplateSubject):
            return "Please enter a value for Subject."
        if b.EmailTemplateReportID is None and _blank(b.EmailTemplateBody):
            return "Please enter a value for Body."
    elif _blank(b.EmailTemplateBody):
        return "Please enter a value for Body."
    return None


def plain_text(h: str | None) -> str | None:
    """Access PlainText(): the rich-text HTML to text - <div>/<br>/<p> become line breaks, tags dropped, entities decoded."""
    if h is None:
        return None
    t = re.sub(r"(?i)<br\s*/?>", "\r\n", h)
    t = re.sub(r"(?i)</(div|p)>\s*", "\r\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).replace("\xa0", " ")
    return t.rstrip("\r\n") or None


@router.post("")
def save_template(b: TemplateBody, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """EmailTemplateSave(True)."""
    msg = valid(b)
    if msg:
        return {"ok": False, "title": "Missing Information", "message": msg}
    if b.EmailTemplateSendType == "Text":
        b.EmailTemplateBody = plain_text(b.EmailTemplateBody)
    t = db.get(E, b.EmailTemplateID) if b.EmailTemplateID else None
    action = "Update" if t is not None else "Insert"
    before = audit.snapshot(t) if t is not None else None
    if t is None:
        t = E()
        db.add(t)
    for k in ("EmailTemplate", "EmailTemplateType", "EmailTemplateSendType", "EmailTemplateSort", "EmailTemplateQuery", "EmailTemplateViewEmail",
              "EmailTemplateFutureCallDays", "EmailTemplateAddresses", "EmailTemplateAddressesCc", "EmailTemplateAddressesBcc",
              "EmailTemplateSubject", "EmailTemplateBody", "EmailTemplateReportID", "EmailTemplateSignaturePath", "EmailTemplateLogoPath"):
        v = getattr(b, k)
        setattr(t, k, None if isinstance(v, str) and v == "" else v)
    if action == "Update" and t.EmailTemplateReportID is None:   # (U2) no newsletter -> its fields go
        for c in NEWSLETTER_COLS:
            setattr(t, c, None)
    db.flush()
    if b.copy_from_id:
        src = db.get(E, b.copy_from_id)
        if src is not None:
            for c in NEWSLETTER_COLS:
                setattr(t, c, getattr(src, c))
    db.commit()
    audit.record(user, f"email_template.{action.lower()}", "tblEmailTemplates", t.EmailTemplateID, before, audit.snapshot(t),
                 summary=f"Email template {t.EmailTemplate} saved")
    return {"ok": True, "template": _out(t)}


class ListSel(BaseModel):
    type: str = Field(..., max_length=20)
    send_type: str | None = Field(None, max_length=20)
    search: str | None = Field(None, max_length=255)
    sel_top: int = Field(..., ge=1)       # 1-based row of the first selected row in the filtered list
    sel_height: int = Field(..., ge=0)


@router.post("/move")
def move(b: ListSel, direction: str = Query(..., pattern="^(up|down)$"), db: Session = Depends(get_db),
         user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdUp_Click / cmdDown_Click over the filtered list (sorts assumed 1..N, as the VBA does)."""
    rows = _list(db, b.type, b.send_type, b.search)
    title = "Move Up" if direction == "up" else "Move Down"
    if not rows:
        return {"ok": False}
    if b.sel_height == 0:
        return {"ok": False, "title": title, "message": "Please use your mouse to select some records.  Click on the gray bar(s) to the left of the record(s) that you wish to move."}
    if b.sel_height == len(rows):
        return {"ok": False, "title": title, "message": "Rather than select all the records, select a subset of records that you wish to move."}
    sel = rows[b.sel_top - 1:b.sel_top - 1 + b.sel_height]
    s = sel[0].EmailTemplateSort or 0
    if direction == "up":
        if s == 1:
            return {"ok": False, "title": title, "message": "The selection of records is already as far up as it will go."}
        above = rows[b.sel_top - 2] if b.sel_top >= 2 else None
        if above is not None:
            above.EmailTemplateSort = s + b.sel_height - 1
        for r in sel:
            r.EmailTemplateSort = (r.EmailTemplateSort or 0) - 1
        new_top = s - 1
    else:
        if s + (b.sel_height - 1) == len(rows):
            return {"ok": False, "title": title, "message": "The selection of records is already as far down as it will go."}
        below = rows[b.sel_top - 1 + b.sel_height] if b.sel_top - 1 + b.sel_height < len(rows) else None
        for r in sel:
            r.EmailTemplateSort = (r.EmailTemplateSort or 0) + 1
        if below is not None:
            below.EmailTemplateSort = s
        new_top = s + 1
    db.commit()
    return {"ok": True, "sel_top": new_top}


def _references(db: Session, template_id: int) -> list[str]:
    """TableRelationships_Enforced_CanDelete("tblEmailTemplates", id): the contact-history action types that use the template.
    Only tblEmployeeContactHistory is on the website; tblCustomerSalesHistory / tblProjectAccidentReportContactHistory are not."""
    n = db.execute(select(func.count()).select_from(m.EmployeeContactHistory)
                   .where(m.EmployeeContactHistory.EmployeeContactHistoryActionTypeID == template_id)).scalar_one()
    return [f"tblEmployeeContactHistory.EmployeeContactHistoryActionTypeID ({n})"] if n else []


@router.post("/delete")
def delete(b: ListSel, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """cmdDelete_Click (after the "Are you sure ...?" Yes): each selected row unless a related table uses it ("CANNOT Delete"),
    then the following rows of the filtered list are renumbered from the first selected row's Sort."""
    rows = _list(db, b.type, b.send_type, b.search)
    if not rows:
        return {"ok": False}
    if b.sel_height == 0:
        return {"ok": False, "title": "Delete", "message": "Please use your mouse to select some records.  Click on the gray bar(s) to the left of the record(s) that you wish to delete."}
    sel = rows[b.sel_top - 1:b.sel_top - 1 + b.sel_height]
    s = sel[0].EmailTemplateSort or 0
    blocked, deleted = [], 0
    for r in sel:
        refs = _references(db, r.EmailTemplateID)
        if refs:
            blocked.append("These tables contain the value that you are attempting to delete: \r\n\r\n" + "\r\n".join(refs))
            continue
        snap = audit.snapshot(r)
        db.delete(r)
        deleted += 1
        audit.record(user, "email_template.delete", "tblEmailTemplates", snap.get("EmailTemplateID"), snap, None,
                     summary=f"Email template {snap.get('EmailTemplate')} deleted")
    db.flush()
    # the rows after the selection get S, S+1, ... (a row that could not be deleted keeps its number, as in Access)
    for n, r in enumerate(rows[b.sel_top - 1 + b.sel_height:], start=s):
        r.EmailTemplateSort = n
    db.commit()
    return {"ok": True, "deleted": deleted, "blocked": blocked}


# ------------------------------------------------------------------ Preview (frmEmailTemplatesPreview)
def _cstr(v) -> str:
    """VBA CStr of a field value."""
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, datetime):
        d = f"{v.month}/{v.day}/{v.year}"
        return d if (v.hour, v.minute, v.second) == (0, 0, 0) else f"{d} {v.strftime('%I:%M:%S %p').lstrip('0')}"
    if isinstance(v, date):
        return f"{v.month}/{v.day}/{v.year}"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _staff(user) -> dict:
    return {"OfficeStaffFullName": f"{user.OfficeStaffFirstName or ''} {user.OfficeStaffLastName or ''}".strip(), "OfficeStaffTitle": user.OfficeStaffTitle}


def _customer_contact_row(db: Session, ccid: int, user) -> dict | None:
    c = db.get(m.CustomerContact, ccid)
    if c is None:
        return None
    title = db.get(m.PullDownCustomerContactTitle, c.CustomerContactTitleID) if c.CustomerContactTitleID else None
    row = {k: getattr(c, k, None) for k in _CC}
    row.update(CustomerContactFullName=f"{c.CustomerContactFName or ''} {c.CustomerContactLName or ''}",
               CustomerContactTitle=title.PullDownCustomerContactTitle if title else None, **_staff(user))
    return row


def _customer_row(db: Session, cid: int, ccid: int, user, letter: bool) -> dict | None:
    c = db.get(m.Customer, cid)
    if c is None:
        return None
    ct = db.get(m.PullDownCustomerType, c.CustomerTypeID) if c.CustomerTypeID else None
    cc = _customer_contact_row(db, ccid, user)
    if cc is not None and cc["CustomerID"] != cid:
        cc = None   # LEFT JOIN qryEmailTemplates_CustomerContact ON CustomerID
    row = {"CustomerID": c.CustomerID, "CustBusName": c.CustBusName, "CustomerCity": c.City, "CustomerState": c.State,
           "CustomerType": ct.PullDownCustomerType if ct else None,
           "CustomerTypeAKA1": None, "CustomerTypeAKA2": None,   # tblPullDownCustomerTypes AKA1 / AKA2 are not on the website
           **{k: (cc or {}).get(k) for k in ("CustomerContactLName", "CustomerContactFName", "CustomerContactFullName", "CustomerContactTitle")},
           **_staff(user)}
    if letter:
        row.update(CompanyName=None, FullCompany=None)   # SettingsBE.CompanyName is not on the website
    return row


def _employee_contact_row(db: Session, ecid: int, user) -> dict | None:
    ec = db.get(m.EmployeeContact, ecid)
    if ec is None:
        return None
    e = db.get(m.Employee, ec.EmployeeID)
    row = {"EmFirstName": e.EmFirstName if e else None, "EmLastName": e.EmLastName if e else None,
           "EmFullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}" if e else " "}
    row.update({k: getattr(ec, k, None) for k in _EC})
    row.update(EmployeeContactFullName=f"{ec.EmployeeContactFName or ''} {ec.EmployeeContactLName or ''}",
               EmployeeContactTitle=None,   # tblPullDownEmployeeContactTitles is not on the website
               **_staff(user))
    return row


def _employee_row(db: Session, eid: int, ecid: int, user, letter: bool) -> dict | None:
    e = db.get(m.Employee, eid)
    if e is None:
        return None
    tr = db.get(m.PullDownTrade, e.EmTradeID) if e.EmTradeID else None
    row = {"EmployeeID": e.EmployeeID, "EmFirstName": e.EmFirstName, "EmLastName": e.EmLastName,
           "EmFullName": f"{e.EmFirstName or ''} {e.EmLastName or ''}", "EmCity": e.EmCity, "EmState": e.EmState,
           "Trade": tr.PullDownTrade if tr else None}
    if letter:
        row.update(**_staff(user), CompanyName=None, FullCompany=None, CompanyPhone=None)
        return row
    ec = _employee_contact_row(db, ecid, user)
    if ec is not None and ec.get("EmployeeID") != eid:
        ec = None
    row.update({k: (ec or {}).get(k) for k in ("EmployeeContactFName", "EmployeeContactLName", "EmployeeContactFullName", "EmployeeContactTitle")})
    row.update(**_staff(user))
    return row


BLOCKED_SOURCES = {
    "qryEmailTemplates_Accident": "tblProjectAccidentReports / tblInsuranceCompanies / tblInsuranceCompanyClaimsAdjusters (injury records) are not on the website.",
    "qryEmailTemplates_AccidentClaimsAdjuster": "tblProjectAccidentReports / tblInsuranceCompanies / tblInsuranceCompanyClaimsAdjusters (injury records) are not on the website.",
    "qryEmailTemplates_NewsletterContact": None,   # default contact 0: Access always reports "There is no ... query."
}


def query_row(db: Session, query: str, ids: dict, user) -> dict | None:
    """The first row of <EmailTemplateQuery> for the current record ids (None = no row)."""
    if query in ("qryEmailTemplates_Customer", "qryEmailTemplates_CustomerLetter", "qryEmailTemplates_CustomerPostcard"):
        return _customer_row(db, ids["customer"], ids["customer_contact"], user, query != "qryEmailTemplates_Customer")
    if query == "qryEmailTemplates_CustomerContact":
        return _customer_contact_row(db, ids["customer_contact"], user)
    if query == "qryEmailTemplates_Employee":
        return _employee_row(db, ids["employee"], ids["employee_contact"], user, False)
    if query in ("qryEmailTemplates_EmployeeLetter", "qryEmailTemplates_EmployeePostcard"):
        return _employee_row(db, ids["employee"], ids["employee_contact"], user, True)
    if query == "qryEmailTemplates_EmployeeContact":
        return _employee_contact_row(db, ids["employee_contact"], user)
    return None


def replace_fields(text: str, row: dict, query: str) -> str:
    """The field replacement (2.3): every non-Null column, in the query's order, replaces "[<name>]" (case-sensitive)."""
    for k in QUERY_FIELDS.get(query, []):
        v = row.get(k)
        if v is not None:
            text = text.replace(f"[{k}]", _cstr(v))
    return text


@router.get("/{template_id}/preview")
def preview(template_id: int, customer_id: int | None = None, customer_contact_id: int | None = None, employee_id: int | None = None,
            employee_contact_id: int | None = None, db: Session = Depends(get_db), user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    """frmEmailTemplatesPreview.EmailTemplateRetrieve: the default records (or the ones given), the field replacement on Subject and
    Body. [Signature], [Logo] and the newsletter are not rendered here (as in Access)."""
    t = db.get(E, template_id)
    if t is None:
        return {"ok": True, "caption": "Email/Text Preview", "subject": "", "body": "", "subject_visible": True, "label": "Body"}
    st = t.EmailTemplateSendType
    label, caption = {"Letter": ("Letter", "Preview Letter"), "Postcard": ("Postcard", "Preview Postcard"),
                      "Text": ("Text", "Preview Text")}.get(st, ("Body", "Preview Email"))
    subject, body = t.EmailTemplateSubject or "", t.EmailTemplateBody or ""
    out = {"ok": True, "caption": caption, "label": label, "subject_visible": label == "Body"}
    q = t.EmailTemplateQuery or ""
    if q:
        ids = {**DEFAULT_IDS, **{k: v for k, v in {"customer": customer_id, "customer_contact": customer_contact_id, "employee": employee_id,
                                                     "employee_contact": employee_contact_id}.items() if v is not None}}
        if q in BLOCKED_SOURCES and BLOCKED_SOURCES[q]:
            out["blocked"] = BLOCKED_SOURCES[q]
            row = None
        else:
            row = query_row(db, q, ids, user)
        if row is None:
            out.update(msg_title="Replacements Failed", message=f"There is no {q} query.")
        else:
            subject, body = replace_fields(subject, row, q), replace_fields(body, row, q)
    if "[Employee Bio]" in body:
        # BuildEmployeeBio needs qryEmployeeBio (not exported) and tblEmployeeBios / tblEmployeeBioTemplates (not on the website):
        # Access raises 94 Invalid use of Null when the bio is empty
        out.update(msg_title="EmailTemplateRetrieve()", message="94 Invalid use of Null", subject="", body="")
        return out
    out.update(subject=subject, body=body)
    return out


# ------------------------------------------------------------------ Signature / Logo pictures (ImageBrowse / ImageRemove)
class ImageBody(BaseModel):
    kind: str = Field(..., pattern="^(Signature|Logo)$")
    filename: str = Field(..., max_length=255)
    data: str = Field(..., max_length=7_000_000)   # base64


@router.post("/images")
def upload_image(body: ImageBody, user: m.OfficeStaff = Depends(require_feature("tracking.edit"))):
    """ImageBrowse("Signature" | "Logo"): the office picks a jpg / png; the website keeps the uploaded file and stores its path."""
    import base64
    import binascii

    try:
        data = base64.b64decode(body.data, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select an image file (jpg or png).") from None
    if len(data) > 5_000_000:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The picture is too large.")
    ext = Path(body.filename).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".bmp") or not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF8", b"BM")):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Please select an image file (jpg or png).")
    d = IMAGE_DIR / f"{body.kind}s"
    d.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (d / name).write_bytes(data)
    return {"path": f"web:{body.kind}s/{name}", "original": body.filename}


@router.get("/images/{kind}/{name}")
def get_image(kind: str, name: str, user: m.OfficeStaff = Depends(require_feature("tracking.view"))):
    if kind not in ("Signatures", "Logos") or not re.fullmatch(r"[0-9a-f]{32}\.(jpg|jpeg|png|gif|bmp)", name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    f = IMAGE_DIR / kind / name
    if not f.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return FileResponse(f)
