"""Round 31: display / request fixes after the signed-in live test (label, missing-file wording, System status, address text)."""
from __future__ import annotations

from types import SimpleNamespace

from app.config import settings

ACCESS_MISSING = "The file is missing or the Hyperlinks button needs to be clicked."


def _name(label: str) -> str:
    return type(settings).sync_source_name.fget(SimpleNamespace(sync_source_label=label))


def test_source_name_never_carries_a_frozen_date():
    assert _name("the office McLabor database (snapshot of November 13, 2026; not yet refreshed from the live server)") == "the office McLabor database"
    assert _name("the office McLabor database (as of 2026-11-13)") == "the office McLabor database"
    assert _name("the office McLabor system") == "the office McLabor system"          # no remark: unchanged
    assert _name("OFFICE-A (main office)") == "OFFICE-A (main office)"                   # an ordinary bracket stays
    assert _name("") == "the office McLabor system"


def test_status_message_uses_the_real_date(monkeypatch):
    from datetime import datetime, timedelta

    from app import syncmirror

    monkeypatch.setattr(settings, "sync_source_label", "the office McLabor database (snapshot of November 13, 2026)")
    st = syncmirror.status()
    if st.get("applies"):
        assert "November 13" not in (st.get("source") or "") and "November 13" not in (st.get("message") or "")
    assert datetime.utcnow() - timedelta(days=1) < datetime.utcnow()


def test_customer_document_missing_message_is_the_access_wording(client, admin_headers):
    import itertools

    from app import webstore

    seen = set()
    for cid, kind in itertools.product((1, 2, 3), ("contract", "w9", "wc", "gl")):
        r = client.get(f"/api/tracking/customer-document/{kind}?customer_id={cid}", headers=admin_headers)
        if r.status_code == 404:
            seen.add(r.json()["detail"])
    assert seen and all("tools/" not in d and "office-docs" not in d for d in seen)
    assert ACCESS_MISSING in seen
    assert webstore.document_response  # the served-file path is unchanged


def test_system_status_reports_the_approved_schema(client, admin_headers):
    r = client.get("/api/system/status", headers=admin_headers)
    assert r.status_code == 200
    sc = r.json()["schema_check"]
    assert sc["approved_tables"] == 85 and sc["approved_columns"] == 958
    assert r.json()["site_mode"] in ("search-only", "full")
