"""Saved datasheet views (tblDatasheetColumnInfo -> web_datasheet_column_info): office seed, Save / Delete View, and
self-healing when two seedings collide (the cause of the doubled views found on 2026-12-08). Runs on test_web_auth.db."""
import json
from collections import Counter
from pathlib import Path

from app import webstore
from app.config import settings

FORM = "frmTrackingEditHolding"
OFFICE = [r for r in json.loads((Path(webstore.__file__).parent / "_data" / "datasheet_views.json").read_text(encoding="utf-8"))
          if r["FormName"] == FORM]


def test_store_is_isolated():
    assert not settings.web_store_shared and settings.web_auth_url.endswith("test_web_auth.db")


def test_office_views_seeded_once_and_complete():
    names = [v["view"] for v in webstore.datasheet_views(FORM)]
    office = sorted({r["ViewName"] for r in OFFICE})
    assert names == office and "01 Tracking" in names          # every office view, listed by name like cboViewName
    cols = webstore.datasheet_view(FORM, "01 Tracking")
    exp = sorted((r for r in OFFICE if r["ViewName"] == "01 Tracking"), key=lambda r: r["COrder"])
    assert [(c["column"], c["order"], c["width"], c["hidden"]) for c in cols] == [(r["ColumnName"], r["COrder"], r["CWidth"], bool(r["CHidden"])) for r in exp]


def test_colliding_seed_is_healed():
    W = webstore.WebDatasheetColumnInfo
    with webstore._session() as s:     # a second process inserting the office rows again
        for r in OFFICE:
            s.add(W(**r))
        s.commit()
    webstore.datasheet_views(FORM)
    with webstore._session() as s:
        rows = s.query(W).filter(W.FormName == FORM).all()
        c = Counter((r.ViewName, r.ColumnName) for r in rows)
    assert max(c.values()) == 1 and len(rows) == len(OFFICE)


def test_save_and_delete_view():
    base = webstore.datasheet_view(FORM, "01 Tracking")
    wide = [dict(c, width=c["width"] + 450) if i == 2 else c for i, c in enumerate(base)]
    assert webstore.save_datasheet_view(FORM, "Audit View", wide, "audit note")["new"] is True
    assert any(v["view"] == "Audit View" and v["note"] == "audit note" for v in webstore.datasheet_views(FORM))
    assert webstore.datasheet_view(FORM, "Audit View")[2]["width"] == base[2]["width"] + 450
    assert webstore.save_datasheet_view(FORM, "Audit View", base, "ignored")["new"] is False           # existing view keeps its note
    assert next(v for v in webstore.datasheet_views(FORM) if v["view"] == "Audit View")["note"] == "audit note"
    assert webstore.delete_datasheet_view(FORM, "Audit View") == len(base)
    assert "Audit View" not in [v["view"] for v in webstore.datasheet_views(FORM)]
    assert webstore.datasheet_view(FORM, "01 Tracking") == base                                       # the office view untouched


def test_view_names_with_a_slash(client, admin_headers):
    """Office views 'Bennafits / H' and 'Bennafits / W' contain '/': the API must take the encoded name (was a 404)."""
    from urllib.parse import quote

    for v in ("Bennafits / H", "Bennafits / W"):
        r = client.get(f"/api/tracking/views/{FORM}/{quote(v, safe='')}", headers=admin_headers)
        exp = [r_["ColumnName"] for r_ in sorted((x for x in OFFICE if x["ViewName"] == v), key=lambda x: x["COrder"])]
        assert r.status_code == 200 and [c["column"] for c in r.json()] == exp, v
    body = {"columns": webstore.datasheet_view(FORM, "Bennafits / H"), "note": "n"}
    assert client.put(f"/api/tracking/views/{FORM}/{quote('A / B', safe='')}", json=body, headers=admin_headers).status_code == 200
    assert "A / B" in [v["view"] for v in webstore.datasheet_views(FORM)]
    assert client.delete(f"/api/tracking/views/{FORM}/{quote('A / B', safe='')}", headers=admin_headers).status_code == 200
    assert "A / B" not in [v["view"] for v in webstore.datasheet_views(FORM)]
