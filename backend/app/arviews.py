r"""Accounts Receivable denormalized views over the approved raw mirror tables.

The AR report reads ``ar_open_invoices`` and ``ar_customer``; those are views that resolve the lookups
(legal status, payment status, credit-term days, salesman name) from the raw mirror tables the sync copies
(tblQBOpenInvoices, tblCustomer and the AR pulldowns). Re-created idempotently after every mirror build, and
runnable on its own:

    backend\.venv\Scripts\python.exe -m app.arviews apply <postgresql url>

If the base tables are not present yet (AR not synced), it does nothing, so a cloud database without AR data
keeps working and the report simply reports available:false.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from sqlalchemy import text

log = logging.getLogger("mclabor.arviews")

_SQL = Path(__file__).resolve().parent / "_data" / "ar_views.sql"
# All base tables the views need; views are created only when every one exists in the mirror.
BASE_TABLES = ("tblQBOpenInvoices", "tblCustomer", "tblPullDownLegalStatus",
               "tblPullDownCustPaymentStatus", "tblPullDownCreditTermLimits", "tblPullDownSalesman")


def base_tables_present(engine) -> bool:
    with engine.connect() as conn:
        for t in BASE_TABLES:
            if conn.execute(text("SELECT to_regclass(:n)"), {"n": f"public.{t}"}).scalar() is None:
                return False
    return True


def ensure_views(engine) -> bool:
    """Create or replace the AR views when their base tables exist. Returns True if (re)created, False if skipped.
    Never raises into the caller's startup/sync path: a view problem must not take the site down."""
    try:
        if engine.dialect.name != "postgresql":
            return False  # the mirror views use PostgreSQL features; nothing to do on SQLite/other
        if not base_tables_present(engine):
            log.info("AR views skipped: base AR tables not present in the mirror yet.")
            return False
        ddl = _SQL.read_text(encoding="utf-8")
        with engine.begin() as conn:
            conn.execute(text(ddl))
        log.info("AR views ensured (ar_open_invoices, ar_customer).")
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("AR views not created: %s", exc)
        return False


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] != "apply":
        print(__doc__)
        return 2
    from sqlalchemy import create_engine

    engine = create_engine(argv[1])
    ok = ensure_views(engine)
    print("AR views created." if ok else "AR views skipped (base tables absent).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
