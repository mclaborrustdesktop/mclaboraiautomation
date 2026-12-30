"""The direct SQL export writer (app/sqlexport.py): its folder is exactly what the staging gates read, and it loads through the real upload path."""
from __future__ import annotations

import json

from sqlalchemy import text

from app import sqlexport, syncagent, syncmirror, syncstage, uploadsync
from app.config import settings
from tests.test_upload_sync import _count, _mirror_counts, _upload, mirror_engine, source_url, upload_env  # noqa: F401


def test_the_sql_export_has_the_manifest_the_gates_need(source_url, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sync_max_data_age_hours", 10 ** 6)       # the synthetic data is old: this test is about the format
    folder = sqlexport.export(tmp_path / "out", source_url=source_url, server_name="LIVE-HOST")
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert m["format"] == "mclabor-access-export/1" and m["server_name"] == "LIVE-HOST" and m["server_reported"] == "sqlite (given)" and m["partial"] is False
    assert (tmp_path / "out" / "latest.txt").read_text() == folder.name
    assert m["row_total"] == sum(t["rows"] for t in m["tables"].values()) and set(m["tables"]) == set(__import__("app.syncspec", fromlist=["x"]).lane_tables("core"))
    src = syncagent.ExportSource(folder, max_age_hours=36)                         # the loader accepts it
    problems = syncstage.preflight(src, {}, None)
    assert [p for p in problems if p.kind == syncstage.HARD] == [], problems


def test_the_sql_export_loads_through_the_upload_path(client, upload_env, source_url, mirror_engine, monkeypatch):
    monkeypatch.setattr(settings, "sync_max_data_age_hours", 10 ** 6)
    monkeypatch.setattr(settings, "sync_expected_source", None)
    folder = sqlexport.export(upload_env / "sqlout", source_url=source_url, server_name="LIVE-HOST", label="LIVE-HOST/McLabor via Access export")
    eid, r = _upload(client, folder)
    assert r.status_code == 200, r.text
    final = uploadsync.process(eid, engine=mirror_engine)
    assert final["state"] == "done", final
    for table in ("tblEmployee", "tblCustomer", "tblTracking"):
        assert _mirror_counts(mirror_engine)[table] == _count(source_url, table)
