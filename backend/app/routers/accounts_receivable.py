"""Accounts Receivable report — a read-only recreation of the Microsoft Access AR report.

Source: the QuickBooks open-invoices table (ar_open_invoices) joined to the customer AR attributes
(ar_customer). The Access report's record source filters to invoices with a real aging value and no
summary marker (``Aging IS NOT NULL AND TotalDesc IS NULL``); the figures here reproduce that exactly.

Nothing in this module writes to the database. When the AR tables are not present (for example before the
AR data has been loaded on a host), every endpoint returns ``available: false`` instead of failing, so the
page can show a friendly "not loaded yet" notice just like the rest of the search-only site.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import models as m
from ..database import get_db
from ..security import require_feature

router = APIRouter(prefix="/api/accounts-receivable", tags=["accounts-receivable"])

# The report's record source: a real aging value and not a QuickBooks summary line.
BASE = 'i."Aging" IS NOT NULL AND i."TotalDesc" IS NULL'

# Aging bands (days), matching the Access report columns: Under 7/14/21/28/30, Over 30/60/90/120.
BANDS = [
    ("u7", 'i."Aging" BETWEEN 0 AND 7', "Under 7"),
    ("u14", 'i."Aging" BETWEEN 8 AND 14', "Under 14"),
    ("u21", 'i."Aging" BETWEEN 15 AND 21', "Under 21"),
    ("u28", 'i."Aging" BETWEEN 22 AND 28', "Under 28"),
    ("u30", 'i."Aging" BETWEEN 29 AND 30', "Under 30"),
    ("o30", 'i."Aging" BETWEEN 31 AND 60', "Over 30"),
    ("o60", 'i."Aging" BETWEEN 61 AND 90', "Over 60"),
    ("o90", 'i."Aging" BETWEEN 91 AND 120', "Over 90"),
    ("o120", 'i."Aging" > 120', "Over 120"),
]
_BAND_SUMS = ",\n".join(f'SUM(CASE WHEN {cond} THEN i."OpenBalance" ELSE 0 END) AS {key}' for key, cond, _ in BANDS)
# Over-term = aging beyond the customer's credit-term limit (default 30), as the Access OverTerm flag does.
_OVERTERM = 'i."Aging" > COALESCE(c."CreditTermLimit", 30)'

SORTS = {
    "owed": 'total_owed DESC',
    "name": 'c."CustBusName" ASC',
    "overdue": 'over_term DESC',
    "aging": 'max_aging DESC',
    "legal": 'c."LegalStatusID" ASC, total_owed DESC',
}


def _available(db: Session) -> bool:
    return db.execute(text("SELECT to_regclass('public.ar_open_invoices')")).scalar() is not None


def _meta(db: Session) -> dict | None:
    """The snapshot's as-of label (from ar_meta), so the UI never presents these balances as current."""
    if db.execute(text("SELECT to_regclass('public.ar_meta')")).scalar() is None:
        return None
    r = db.execute(text('SELECT "as_of","label","note","source" FROM ar_meta ORDER BY id LIMIT 1')).mappings().first()
    return dict(r) if r else None


def _filters_sql(q, legal_status_id, payment_status_id, salesman_id, state):
    clauses, params = [], {}
    if q:
        clauses.append('c."CustBusName" ILIKE :q')
        params["q"] = f"%{q.strip()}%"
    if legal_status_id is not None:
        clauses.append('c."LegalStatusID" = :legal')
        params["legal"] = legal_status_id
    if payment_status_id is not None:
        clauses.append('c."CustPaymentStatusID" = :pay')
        params["pay"] = payment_status_id
    if salesman_id is not None:
        clauses.append('c."SalesmanID" = :sm')
        params["sm"] = salesman_id
    if state:
        clauses.append('c."State" = :state')
        params["state"] = state
    return ("".join(f" AND {c}" for c in clauses), params)


@router.get("")
def report(
    q: str | None = None,
    legal_status_id: int | None = None,
    payment_status_id: int | None = None,
    salesman_id: int | None = None,
    state: str | None = None,
    overdue_only: bool = False,
    sort: str = Query("owed"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    _: m.OfficeStaff = Depends(require_feature("financials.view")),
):
    """The Accounts Receivable report: one row per customer with an open balance, aged into bands, plus report totals."""
    if not _available(db):
        return {"available": False, "rows": [], "total": 0, "page": page, "page_size": page_size,
                "summary": None, "meta": None, "historical": False,
                "message": "The Accounts Receivable data has not been loaded on this website yet."}
    meta = _meta(db)

    filt, params = _filters_sql(q, legal_status_id, payment_status_id, salesman_id, state)
    having = " HAVING SUM(CASE WHEN " + _OVERTERM + ' THEN i."OpenBalance" ELSE 0 END) > 0' if overdue_only else ""
    order = SORTS.get(sort, SORTS["owed"])

    grouped = f"""
        SELECT c."CustomerID", c."CustBusName", c."State", c."LegalStatusID", c."LegalStatus",
               c."CustPaymentStatusID", c."PaymentStatus", c."CreditLimit", c."CreditTermLimit",
               c."SalesmanID", c."Salesman", c."OnHold", c."Phone", c."CustEmail",
               COUNT(*) AS invoice_count,
               SUM(i."OpenBalance") AS total_owed,
               {_BAND_SUMS},
               SUM(CASE WHEN {_OVERTERM} THEN i."OpenBalance" ELSE 0 END) AS over_term,
               MAX(i."Aging") AS max_aging,
               MIN(i."InvoiceDate") AS oldest_invoice
        FROM ar_open_invoices i JOIN ar_customer c ON i."CustomerID" = c."CustomerID"
        WHERE {BASE}{filt}
        GROUP BY c."CustomerID", c."CustBusName", c."State", c."LegalStatusID", c."LegalStatus",
                 c."CustPaymentStatusID", c."PaymentStatus", c."CreditLimit", c."CreditTermLimit",
                 c."SalesmanID", c."Salesman", c."OnHold", c."Phone", c."CustEmail"{having}
    """

    total = db.execute(text(f"SELECT COUNT(*) FROM ({grouped}) g"), params).scalar() or 0
    page_params = {**params, "limit": page_size, "offset": (page - 1) * page_size}
    rows = db.execute(text(f"SELECT * FROM ({grouped}) g ORDER BY {order} OFFSET :offset LIMIT :limit"), page_params).mappings().all()

    # Report totals over the WHOLE filtered set (not just this page), like the Access report's footer.
    band_cols = ",\n".join(f"SUM({key}) AS {key}" for key, _, _ in BANDS)
    s = db.execute(text(f"""
        SELECT COUNT(*) AS customers, SUM(invoice_count) AS invoices, SUM(total_owed) AS total_owed,
               SUM(over_term) AS over_term, {band_cols}
        FROM ({grouped}) g"""), params).mappings().one()
    legal = db.execute(text(f"""
        SELECT g."LegalStatusID" AS id, g."LegalStatus" AS label, COUNT(*) AS customers, SUM(g.total_owed) AS total_owed
        FROM ({grouped}) g GROUP BY g."LegalStatusID", g."LegalStatus" ORDER BY g."LegalStatusID" """), params).mappings().all()

    def num(v):
        return float(v) if v is not None else 0.0

    return {
        "available": True,
        "meta": meta,
        "historical": bool(meta),
        "as_of": meta.get("as_of") if meta else None,
        "as_of_label": meta.get("label") if meta else None,
        "bands": [{"key": k, "label": lbl} for k, _, lbl in BANDS],
        "rows": [
            {
                "customer_id": r["CustomerID"], "customer": r["CustBusName"], "state": r["State"],
                "legal_status_id": r["LegalStatusID"], "legal_status": r["LegalStatus"],
                "payment_status_id": r["CustPaymentStatusID"], "payment_status": r["PaymentStatus"],
                "credit_limit": num(r["CreditLimit"]) if r["CreditLimit"] is not None else None,
                "credit_term_limit": r["CreditTermLimit"], "salesman": r["Salesman"], "salesman_id": r["SalesmanID"],
                "on_hold": r["OnHold"], "phone": r["Phone"], "email": r["CustEmail"],
                "invoice_count": r["invoice_count"], "total_owed": num(r["total_owed"]),
                "over_term": num(r["over_term"]), "max_aging": r["max_aging"],
                "oldest_invoice": r["oldest_invoice"].isoformat() if r["oldest_invoice"] else None,
                "bands": {k: num(r[k]) for k, _, _ in BANDS},
            }
            for r in rows
        ],
        "total": total, "page": page, "page_size": page_size,
        "summary": {
            "customers": s["customers"] or 0, "invoices": s["invoices"] or 0,
            "total_owed": num(s["total_owed"]), "over_term": num(s["over_term"]),
            "bands": {k: num(s[k]) for k, _, _ in BANDS},
            "by_legal_status": [
                {"id": l["id"], "label": l["label"], "customers": l["customers"], "total_owed": num(l["total_owed"])}
                for l in legal
            ],
        },
    }


@router.get("/filters")
def filters(db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("financials.view"))):
    """Dropdown options for the report: only values that actually appear among customers with open balances."""
    if not _available(db):
        return {"available": False, "legal_statuses": [], "payment_statuses": [], "salesmen": [], "states": []}
    opts = lambda sql: [dict(r) for r in db.execute(text(sql)).mappings().all()]
    inv = f"SELECT DISTINCT i.\"CustomerID\" FROM ar_open_invoices i WHERE {BASE}"
    return {
        "available": True,
        "legal_statuses": opts(f'SELECT DISTINCT c."LegalStatusID" AS id, c."LegalStatus" AS label FROM ar_customer c WHERE c."CustomerID" IN ({inv}) AND c."LegalStatusID" IS NOT NULL ORDER BY 1'),
        "payment_statuses": opts(f'SELECT DISTINCT c."CustPaymentStatusID" AS id, c."PaymentStatus" AS label FROM ar_customer c WHERE c."CustomerID" IN ({inv}) AND c."CustPaymentStatusID" IS NOT NULL ORDER BY 1'),
        "salesmen": opts(f'SELECT DISTINCT c."SalesmanID" AS id, c."Salesman" AS label FROM ar_customer c WHERE c."CustomerID" IN ({inv}) AND c."SalesmanID" IS NOT NULL ORDER BY 2'),
        "states": [r["State"] for r in db.execute(text(f'SELECT DISTINCT c."State" AS "State" FROM ar_customer c WHERE c."CustomerID" IN ({inv}) AND c."State" IS NOT NULL ORDER BY 1')).mappings().all()],
    }


@router.get("/{customer_id}/invoices")
def customer_invoices(customer_id: int, db: Session = Depends(get_db), _: m.OfficeStaff = Depends(require_feature("financials.view"))):
    """The individual open invoices behind a customer's balance (for the drill-down panel)."""
    if not _available(db):
        return {"available": False, "customer": None, "invoices": []}
    c = db.execute(text('SELECT "CustomerID","CustBusName","CreditTermLimit" FROM ar_customer WHERE "CustomerID"=:id'), {"id": customer_id}).mappings().first()
    rows = db.execute(text(f"""
        SELECT "QBOpenInvoicesID","InvoiceDate","DueDate","RefNumber","InvoiceNum","Aging","OpenBalance","InvoiceNote"
        FROM ar_open_invoices i WHERE {BASE} AND i."CustomerID"=:id ORDER BY i."Aging" DESC, i."InvoiceDate" """), {"id": customer_id}).mappings().all()
    term = (c["CreditTermLimit"] if c else None) or 30
    return {
        "available": True,
        "customer": {"customer_id": customer_id, "customer": c["CustBusName"] if c else None, "credit_term_limit": term},
        "invoices": [
            {
                "id": r["QBOpenInvoicesID"], "invoice_date": r["InvoiceDate"].isoformat() if r["InvoiceDate"] else None,
                "due_date": r["DueDate"].isoformat() if r["DueDate"] else None, "ref_number": r["RefNumber"],
                "invoice_num": r["InvoiceNum"], "aging": r["Aging"], "open_balance": float(r["OpenBalance"] or 0),
                "over_term": (r["Aging"] or 0) > term, "note": r["InvoiceNote"],
            }
            for r in rows
        ],
    }
