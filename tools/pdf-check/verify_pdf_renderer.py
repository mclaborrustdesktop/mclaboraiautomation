"""Verifies the PDF renderer (backend/app/pdf.py) against every This Week report layout: each report is rendered from
demo data, printed to PDF, and its PDF page count is compared with the report's own page count. Prints the time and
size of each PDF. Read-only: it builds a throwaway in-memory demo database. Run from the repository root:

    backend\\.venv\\Scripts\\python.exe tools\\pdf-check\\verify_pdf_renderer.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("MCLABOR_ENV_FILE", "none")
os.environ.setdefault("DATA_SOURCE", "demo")

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import models as m  # noqa: E402
from app import pdf  # noqa: E402
from app import report_data as rd  # noqa: E402
from app.access_reports import Report, render  # noqa: E402
from app.database import Base  # noqa: E402
from app.seed import access_week_year, seed, week_ending  # noqa: E402


def pages(b: bytes) -> int:
    return b.count(b"/Type /Page") - b.count(b"/Type /Pages")


def main() -> int:
    if not pdf.available():
        print("PDF renderer NOT available:", pdf.MISSING)
        return 1
    eng = create_engine("sqlite://", future=True)
    Base.metadata.create_all(eng)
    from datetime import date

    with Session(eng) as db:
        seed(db)
        db.commit()
        we = week_ending(date.today())
        aw, ay = access_week_year(we)
        cid = db.execute(select(m.Tracking.CustomerID).where(m.Tracking.WeekEndingDate == we)).scalars().first()
        ts = db.execute(select(m.Tracking).where(m.Tracking.CustomerID == cid, m.Tracking.WeekEndingDate == we)).scalars().all()
        rows = rd.holding_rows(db, ts)
        jobs = [
            ("rptInvoice", rd.invoice_report(db, "rptInvoice"), rd.invoice_rows(db, cid, aw, ay, False)),
            ("rptManpowerSchedule", rd.schedule_report(True, True), [r for r in rows if not r["Placeholder"]]),
            ("rptManpowerScheduleBlast", rd.schedule_report(False, True), [r for r in rows if not r["Placeholder"]]),
            ("rptTimesheet", rd.timesheet_report(True), rows),
            ("rptVerifyWorkHours", rd.verify_report(), rows),
            ("rptVerifyWorkHours_VerifySent", Report(Report.load("rptVerifyWorkHours_VerifySent")), rows),
            ("rptJobAppProblemsMLS (x40 rows)", Report(Report.load("rptJobAppProblemsMLS")),
             [{"CustomerBusName": "Demo Co", "Salesman": "A B", "SiteName": f"Job {i // 8}", "EmLastName": f"Last{i}", "EmFirstName": "First"} for i in range(40)]),
        ]
        ok = True
        for name, rep, data in jobs:
            html = render(rep, data, title=name)
            t0 = time.perf_counter()
            b = pdf.html_to_pdf(html)
            dt = time.perf_counter() - t0
            want = html.count('class="page"')
            got = pages(b)
            good = b[:5] == b"%PDF-" and got == want
            ok &= good
            print(f"{'OK ' if good else 'BAD'} {name:38} html pages {want:3}  pdf pages {got:3}  {len(b) / 1024:7.1f} KB  {dt:5.2f}s")
    print("all reports print to PDF with matching page counts" if ok else "MISMATCH - see above")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
