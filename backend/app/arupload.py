r"""AR-only upload: load the historical Accounts Receivable snapshot through the EXISTING secure HTTPS upload
endpoint (routers/sync.py, authenticated by the upload key), isolated from the 33-table office synchronization.

Why this exists (and why it is separate from the core sync):
- The office twice-daily upload replaces the whole *approved* table set (syncspec, 33 tables) and may delete mirror
  rows that are absent from its export. The AR tables must NOT be part of that set, or (a) the office export would be
  rejected for "missing" them and (b) a core upload's completeness pass could delete the AR rows.
- So the AR report reads two *denormalized, self-contained* tables - ``ar_open_invoices`` and ``ar_customer`` - that are
  NOT in ``syncspec.approved_tables()``. They are loaded only by this module, upsert-only (never deleted here), and the
  core sync never touches them. A one-row ``ar_meta`` table carries the snapshot's as-of date for the UI.

Security: this module performs no authentication itself; the upload endpoint already requires the upload key over HTTPS
and writes only to the backend's own (internal) PostgreSQL. It accepts only the three AR tables and exactly their
columns, so nothing else can enter through this path.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, Column, Date, Integer, MetaData, Numeric, Table, Text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

log = logging.getLogger("mclabor.arupload")

# The upload format tag that routes an upload to this AR-only path instead of the core 33-table sync.
AUX_FORMAT = "mclabor-ar-upload/1"

AUX_META = MetaData()

# ar_open_invoices - pass-through of the approved QuickBooks open-invoice columns (same shape as the committed view).
Table(
    "ar_open_invoices", AUX_META,
    Column("QBOpenInvoicesID", Integer, primary_key=True, autoincrement=False),
    Column("CustomerID", Integer),
    Column("InvoiceDate", Date),
    Column("DueDate", Date),
    Column("RefNumber", Text),
    Column("InvoiceNum", Text),
    Column("InvoiceYear", Integer),
    Column("Aging", Integer),
    Column("OpenBalance", Numeric),
    Column("TotalDesc", Text),
    Column("InvoiceNote", Text),
    Column("CollectionsNote", Text),
    Column("Salesman", Text),
)

# ar_customer - customer AR attributes with the lookups already resolved (legal/payment status, credit-term days,
# salesman name), same shape as the committed view, so routers/accounts_receivable.py reads it unchanged.
Table(
    "ar_customer", AUX_META,
    Column("CustomerID", Integer, primary_key=True, autoincrement=False),
    Column("CustBusName", Text),
    Column("State", Text),
    Column("LegalStatusID", Integer),
    Column("LegalStatus", Text),
    Column("CustPaymentStatusID", Integer),
    Column("PaymentStatus", Text),
    Column("CreditLimit", Numeric),
    Column("CreditTermLimit", Integer),
    Column("SalesmanID", Integer),
    Column("Salesman", Text),
    Column("OnHold", Boolean),
    Column("Phone", Text),
    Column("CustEmail", Text),
)

# ar_meta - one row carrying the snapshot's as-of date and the labels the UI must show (never "current").
Table(
    "ar_meta", AUX_META,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("as_of", Text),       # e.g. "2026-11-13"
    Column("label", Text),       # e.g. "Financial data as of November 13, 2026"
    Column("note", Text),        # e.g. "Historical snapshot - not current balances"
    Column("source", Text),      # e.g. "McLabor (QuickBooks open invoices), extracted 2026-12-01"
)

AUX_TABLES: dict[str, list[str]] = {t.name: sorted(c.name for c in t.columns) for t in AUX_META.tables.values()}


def is_aux_table(table: str) -> bool:
    return table in AUX_TABLES


def is_aux_manifest(manifest: dict[str, Any]) -> bool:
    return str(manifest.get("format", "")) == AUX_FORMAT


def _pk(table: str) -> str:
    return next(iter(AUX_META.tables[table].primary_key.columns)).name


def ensure_tables(engine) -> list[str]:
    """Create the AR tables that do not exist yet (never drops, never alters). Postgres/SQLite only."""
    if engine.dialect.name not in ("postgresql", "sqlite"):
        return []
    AUX_META.create_all(engine, checkfirst=True)
    return list(AUX_TABLES)


def validate(folder: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate an AR-only upload: our format, only AR tables, exactly their columns, checksums, and that the files
    decompress. Raises ValueError on any problem. Returns a short summary. No age check (this is a labelled snapshot)."""
    if not is_aux_manifest(manifest):
        raise ValueError(f"not an AR upload (format {manifest.get('format')!r}; expected {AUX_FORMAT})")
    tables = manifest.get("tables")
    if not isinstance(tables, dict) or not tables:
        raise ValueError("the AR manifest lists no tables")
    unknown = [t for t in tables if t not in AUX_TABLES]
    if unknown:
        raise ValueError(f"not AR tables: {', '.join(sorted(unknown)[:5])}")
    if "ar_open_invoices" not in tables or "ar_customer" not in tables:
        raise ValueError("an AR upload must include ar_open_invoices and ar_customer")
    tables_dir = folder / "tables"
    total = 0
    for table, info in tables.items():
        if sorted(info.get("columns", [])) != AUX_TABLES[table]:
            extra = sorted(set(info.get("columns", [])) - set(AUX_TABLES[table]))
            lacking = sorted(set(AUX_TABLES[table]) - set(info.get("columns", [])))
            raise ValueError(f"{table}: columns differ from the AR schema (extra: {extra[:5]}, missing: {lacking[:5]})")
        path = tables_dir / f"{table}.jsonl.gz"
        if not path.exists():
            raise ValueError(f"{table}: file missing from the upload")
        if hashlib.sha256(path.read_bytes()).hexdigest() != str(info.get("sha256", "")).lower():
            raise ValueError(f"{table}: checksum differs from the manifest")
        n = 0
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    n += 1
        total += n
    return {"tables": len(tables), "rows": total, "as_of": manifest.get("as_of")}


def _rows(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def load(engine, folder: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Upsert the AR tables into the mirror by primary key. Never deletes. Isolated from the core sync tables."""
    from . import syncmirror  # reuse the mirror's value coercion (JSON -> date/numeric/bool), identical to the core sync

    ensure_tables(engine)
    insert = {"postgresql": pg_insert, "sqlite": sqlite_insert}.get(engine.dialect.name)
    if insert is None:
        raise RuntimeError(f"unsupported database for AR upload: {engine.dialect.name}")
    tables_dir = folder / "tables"
    report: dict[str, int] = {}
    for table in manifest["tables"]:
        t = AUX_META.tables[table]
        pk = _pk(table)
        cols = list(t.columns)
        colnames = [c.name for c in cols]
        rows = []
        for r in _rows(tables_dir / f"{table}.jsonl.gz"):
            if r.get(pk) is None:
                raise ValueError(f"{table}: a row without {pk} cannot be loaded")
            rows.append({c.name: syncmirror._coerce(c, r.get(c.name)) for c in cols})
        n = 0
        per_stmt = max(1, 30000 // max(1, len(colnames)))
        with engine.begin() as conn:
            for i in range(0, len(rows), per_stmt):
                chunk = rows[i:i + per_stmt]
                stmt = insert(t).values(chunk)
                stmt = stmt.on_conflict_do_update(index_elements=[pk], set_={c: stmt.excluded[c] for c in colnames if c != pk})
                conn.execute(stmt)
                n += len(chunk)
        report[table] = n
    log.info("AR upload loaded: %s", report)
    return report
