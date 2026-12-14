"""THROWAWAY (Railway build check of the PDF-capable image): renders real invoice reports to PDF inside the container with demo data. Not part of the release."""
import os
import re
import time

os.environ.setdefault("DATA_SOURCE", "demo")
from fastapi.testclient import TestClient

from app import pdf
from app.main import app

print("PDFCHECK start; pdf.available =", pdf.available(), flush=True)
with TestClient(app) as c:
    es = c.get("/api/tracking/edit-screen").json()
    week = es["week_ending"]
    rows = c.get("/api/tracking/tracking-search?week=" + week).json()["rows"]
    print("PDFCHECK customer weeks:", len(rows), flush=True)
    for n in (1, 3):
        items = ",".join(f"{r['CustomerID']}:{str(r['WeekEndingDate'])[:10]}" for r in rows[:n])
        t = time.time()
        r = c.get("/api/tracking/invoice-search/invoices?mode=pdf&items=" + items)
        pages = len(re.findall(rb"/Type\s*/Page[^s]", r.content)) if r.status_code == 200 else None
        print(f"PDFCHECK invoices={n} status={r.status_code} bytes={len(r.content)} starts={r.content[:5]!r} pages={pages} seconds={time.time() - t:.1f}", flush=True)
    for rep in ("invoice", "schedule", "timesheet"):
        cust = rows[0]["CustomerID"]
        r = c.get(f"/api/tracking/report/{rep}?customer_id={cust}&week={week}")
        print(f"PDFCHECK html report {rep}: status={r.status_code} len={len(r.text)}", flush=True)
        if r.status_code == 200:
            b = pdf.html_to_pdf(r.text)
            print(f"PDFCHECK {rep} -> pdf bytes={len(b)} starts={b[:5]!r}", flush=True)
print("PDFCHECK done", flush=True)
