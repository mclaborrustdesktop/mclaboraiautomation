"""AR-only (historical snapshot) upload over the existing secure HTTPS upload endpoint (app.arupload + the upload path
in routers/sync.py + uploadsync). Covers: the upload key is required (security); only the AR tables and exactly their
columns are accepted (security/compatibility); the snapshot loads and is labelled with its as-of date (compatibility);
and - the point of keeping it separate - a later full 33-table office upload neither deletes nor overwrites the AR rows
(isolation). Reuses test_upload_sync's fixtures and test_access_export's writer for the core upload."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from sqlalchemy import text

from app import arupload, syncspec, uploadsync
from tests.test_access_export import write_export
from tests.test_upload_sync import H, _upload, mirror_engine, source_url, upload_env  # noqa: F401 - fixtures

AS_OF = "2026-11-13"

_SAMPLE = {
    "ar_open_invoices": [
        {"QBOpenInvoicesID": 1, "CustomerID": 10, "InvoiceDate": "2026-10-01", "DueDate": "2026-10-31", "RefNumber": "R1",
         "InvoiceNum": "100", "InvoiceYear": 2026, "Aging": 40, "OpenBalance": 1000.50, "TotalDesc": None,
         "InvoiceNote": "note", "CollectionsNote": None, "Salesman": "SM"},
        {"QBOpenInvoicesID": 2, "CustomerID": 10, "InvoiceDate": "2026-10-15", "DueDate": "2026-11-14", "RefNumber": "R2",
         "InvoiceNum": "101", "InvoiceYear": 2026, "Aging": 10, "OpenBalance": 250.00, "TotalDesc": None,
         "InvoiceNote": None, "CollectionsNote": None, "Salesman": "SM"},
        {"QBOpenInvoicesID": 3, "CustomerID": 20, "InvoiceDate": "2026-09-01", "DueDate": "2026-10-01", "RefNumber": "R3",
         "InvoiceNum": "102", "InvoiceYear": 2026, "Aging": 70, "OpenBalance": 9999.99, "TotalDesc": None,
         "InvoiceNote": None, "CollectionsNote": None, "Salesman": None},
    ],
    "ar_customer": [
        {"CustomerID": 10, "CustBusName": "Acme Co", "State": "MA", "LegalStatusID": 1, "LegalStatus": "Non Legal",
         "CustPaymentStatusID": 1, "PaymentStatus": "Good", "CreditLimit": 5000, "CreditTermLimit": 30, "SalesmanID": 7,
         "Salesman": "Pat Lee", "OnHold": False, "Phone": "555-1000", "CustEmail": "ap@acme.test"},
        {"CustomerID": 20, "CustBusName": "Beta LLC", "State": "NH", "LegalStatusID": 2, "LegalStatus": "Legal",
         "CustPaymentStatusID": 2, "PaymentStatus": "Slow", "CreditLimit": 1000, "CreditTermLimit": 15, "SalesmanID": 7,
         "Salesman": "Pat Lee", "OnHold": True, "Phone": "555-2000", "CustEmail": None},
    ],
    "ar_meta": [
        {"id": 1, "as_of": AS_OF, "label": "Financial data as of November 13, 2026",
         "note": "Historical snapshot - not current balances", "source": "McLabor (QuickBooks open invoices)"},
    ],
}


def write_ar_export(folder: Path, tables=None, tweak_columns=None) -> Path:
    """Build an AR-only upload folder (manifest + gzipped jsonl per table) the way the packaging step will."""
    tables = tables or list(_SAMPLE)
    folder = Path(folder)
    (folder / "tables").mkdir(parents=True, exist_ok=True)
    eid = "20261201-120000-artest"
    manifest = {"format": arupload.AUX_FORMAT, "export_id": eid, "exported_at": "2026-12-01T12:00:00Z", "as_of": AS_OF, "tables": {}}
    for table in tables:
        rows = _SAMPLE[table]
        path = folder / "tables" / f"{table}.jsonl.gz"
        with gzip.open(path, "wt", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        cols = sorted(_SAMPLE[table][0].keys())
        if tweak_columns and table in tweak_columns:
            cols = tweak_columns[table]
        data = path.read_bytes()
        manifest["tables"][table] = {"file": f"tables/{table}.jsonl.gz", "rows": len(rows),
                                     "columns": cols, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def _ar_rows(engine, table):
    with engine.connect() as conn:
        return conn.execute(text(f'SELECT COUNT(*) FROM {table}')).scalar()


def test_ar_tables_are_not_in_the_core_approved_sync_set():
    """The invariant that makes the whole thing safe: the AR tables are never part of the 33-table sync."""
    approved = set(syncspec.approved_tables())
    assert not (set(arupload.AUX_TABLES) & approved)
    assert "ar_open_invoices" in arupload.AUX_TABLES and "ar_customer" in arupload.AUX_TABLES


def test_ar_upload_requires_the_upload_key(client, upload_env):
    folder = write_ar_export(upload_env / "ar")
    manifest = json.loads((folder / "manifest.json").read_text())
    eid = manifest["export_id"]
    body = (folder / "tables" / "ar_open_invoices.jsonl.gz").read_bytes()
    assert client.put(f"/api/sync/upload/{eid}/tables/ar_open_invoices", content=body).status_code == 401
    assert client.put(f"/api/sync/upload/{eid}/tables/ar_open_invoices", content=body,
                      headers={"X-Upload-Key": "wrong", "Content-Type": "application/gzip"}).status_code == 401
    assert client.put(f"/api/sync/upload/{eid}/tables/ar_open_invoices", content=body,
                      headers={**H, "Content-Type": "application/gzip"}).status_code == 200


def test_ar_snapshot_loads_and_is_labelled(client, upload_env, mirror_engine):
    folder = write_ar_export(upload_env / "ar")
    eid, r = _upload(client, folder)
    assert r.status_code == 200 and r.json()["state"] == "processing", r.text
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "done", final
    assert final["mode"] == "ar-snapshot" and final["deleted"] == 0 and final["as_of"] == AS_OF
    assert _ar_rows(mirror_engine, "ar_open_invoices") == 3
    assert _ar_rows(mirror_engine, "ar_customer") == 2
    with mirror_engine.connect() as conn:
        meta = conn.execute(text('SELECT "as_of","label" FROM ar_meta')).mappings().one()
    assert meta["as_of"] == AS_OF and "November 13, 2026" in meta["label"]
    assert not (Path(uploadsync.settings.sync_upload_dir) / eid / "tables").exists()  # files removed


def test_ar_upload_rejects_wrong_columns(client, upload_env):
    folder = write_ar_export(upload_env / "ar", tweak_columns={"ar_customer": sorted(_SAMPLE["ar_customer"][0].keys()) + ["SSNum"]})
    eid, r = _upload(client, folder, check_sha=False)
    assert r.status_code == 422 and ("column" in r.text.lower())
    assert uploadsync.read_status(eid)["state"] == "failed"


def test_ar_manifest_rejects_a_non_ar_table(client, upload_env):
    # Isolation is enforced at manifest validation: an AR upload that lists any non-AR (e.g. core office) table is refused.
    folder = write_ar_export(upload_env / "ar")
    manifest = json.loads((folder / "manifest.json").read_text())
    eid = manifest["export_id"]
    for table, info in manifest["tables"].items():
        client.put(f"/api/sync/upload/{eid}/tables/{table}", content=(folder / info["file"]).read_bytes(),
                   headers={**H, "Content-Type": "application/gzip"})
    manifest["tables"]["tblEmployee"] = {"file": "tables/tblEmployee.jsonl.gz", "rows": 1, "columns": ["EmployeeID"], "sha256": "x", "bytes": 1}
    r = client.post(f"/api/sync/upload/{eid}/manifest", json=manifest, headers=H)
    assert r.status_code == 422 and "tblEmployee" in r.text


def test_core_office_upload_does_not_delete_or_overwrite_ar_rows(client, upload_env, source_url, mirror_engine):
    """#7: after the AR snapshot is loaded, a full 33-table office upload must leave the AR tables untouched."""
    # 1) load the AR snapshot
    ar = write_ar_export(upload_env / "ar")
    eid, r = _upload(client, ar)
    assert uploadsync.process(eid, engine=mirror_engine)["state"] == "done"
    before = {t: _ar_rows(mirror_engine, t) for t in ("ar_open_invoices", "ar_customer", "ar_meta")}
    assert before == {"ar_open_invoices": 3, "ar_customer": 2, "ar_meta": 1}
    # 2) a full office export of the 33 approved tables, loaded into the SAME mirror (runs completeness-delete)
    core = write_export(upload_env / "core", source_url)
    eid2, r2 = _upload(client, core)
    final = uploadsync.process(eid2, engine=mirror_engine)
    assert final["state"] == "done" and final["mode"] == "full"
    # 3) the AR tables are exactly as before - not deleted, not changed
    after = {t: _ar_rows(mirror_engine, t) for t in ("ar_open_invoices", "ar_customer", "ar_meta")}
    assert after == before
    with mirror_engine.connect() as conn:
        bal = conn.execute(text('SELECT "OpenBalance" FROM ar_open_invoices WHERE "QBOpenInvoicesID"=3')).scalar()
    assert float(bal) == 9999.99
    # and the core tables did load
    with mirror_engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM tblCustomer")).scalar() > 0
