"""The Access Weekly Tracking screen's data endpoint (/api/tracking/edit-screen), rebuilt from
frmTrackingEdit + sfrTrackingEditHolding (SaveAsText extraction of the original front-end)."""
from __future__ import annotations

from datetime import date, timedelta


def _friday(weeks_ahead: int) -> str:
    d = date.today() + timedelta(weeks=weeks_ahead)
    d += timedelta(days=(4 - d.weekday()) % 7)
    return d.isoformat()


def test_edit_screen_shape_filters_and_mon_flag(client, admin_headers):
    # find a seeded week with assignments
    weeks = client.get("/api/tracking/weeks", headers=admin_headers).json()["weeks"]
    data = None
    for w in weeks:
        data = client.get(f"/api/tracking/edit-screen?week={w}", headers=admin_headers).json()
        if data["rows"]:
            break
    assert data and data["rows"], "the demo seed always has tracking weeks"
    row = data["rows"][0]
    # the row carries the mirror-backed Access columns
    for key in ("payroll_initials", "job", "first", "last", "city", "cell", "wcc_state", "wcc",
                "sent_email", "sent_text", "dir_verified", "day_flags", "notes_count", "hours",
                "pay_rate", "bill_rate", "bill_rate_ot", "assignment_user", "version"):
        assert key in row, key
    assert set(row["hours"]) == set(row["day_flags"]) == {"sat", "sun", "mon", "tue", "wed", "thu", "fri"}
    assert data["status_flags"] and {"id", "flag", "desc"} <= set(data["status_flags"][0])
    assert data["totals"]["total_hours"] >= 0

    # Assigned Cust filter narrows the sheet like the Access combo
    cid = data["assigned_customers"][0]["CustomerID"]   # round 12: the drop-down lists every ProfileType-1 customer (Access)
    f = client.get(f"/api/tracking/edit-screen?week={w}&customer_id={cid}", headers=admin_headers).json()
    assert f["rows"] and all(r["customer_id"] == cid for r in f["rows"])
    assert f["customer_info"] and f["customer_info"]["name"]
    assert f["projects"], "the customer's jobs fill the Assigned Job drop-down"

    # all SEVEN day flags save and validate like the Access combos (tblPullDownStatusFlag)
    rid = row["tracking_id"]
    fid = data["status_flags"][0]["id"]
    body = {f"{d}StatusFlagID": fid for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri")}
    assert client.put(f"/api/tracking/{rid}", headers=admin_headers, json=body).status_code == 200
    again = client.get(f"/api/tracking/edit-screen?week={w}", headers=admin_headers).json()
    saved = [r for r in again["rows"] if r["tracking_id"] == rid][0]
    assert all(saved["day_flags"][d] == fid for d in ("sat", "sun", "mon", "tue", "wed", "thu", "fri"))
    assert client.put(f"/api/tracking/{rid}", headers=admin_headers, json={"WedStatusFlagID": 99999}).status_code == 422
    assert client.put(f"/api/tracking/{rid}", headers=admin_headers,
                      json={k: None for k in body}).status_code == 200
    # the Access grid order: rows grouped by project (site name)
    jobs = [r["job"] for r in again["rows"]]
    assert jobs == sorted(jobs, key=lambda j: (j or "")), "rows are ordered by project like FillTrackingEditHolding"


def test_edit_screen_reports_locked_weeks(client, admin_headers):
    week = _friday(70)  # a far-future week no other test locks
    assert client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": True}).status_code == 200
    assert client.get(f"/api/tracking/edit-screen?week={week}", headers=admin_headers).json()["locked"] is True
    assert client.put(f"/api/menu/locks/{week}", headers=admin_headers, json={"locked": False}).status_code == 200
    assert client.get(f"/api/tracking/edit-screen?week={week}", headers=admin_headers).json()["locked"] is False


def test_mirror_bootstrap_adds_newly_approved_columns(tmp_path):
    """The add-only mirror migration: a mirror created before a column was approved gains it on the
    next bootstrap (never drops, never alters existing columns)."""
    from sqlalchemy import create_engine, inspect, text

    from app import syncmirror, syncspec

    eng = create_engine(f"sqlite:///{(tmp_path / 'mirror.db').as_posix()}")
    md = syncspec.mirror_metadata()
    tbl = md.tables["tblTracking"]
    cols = ", ".join(f'"{c.name}" {c.type.compile(eng.dialect)}' for c in tbl.columns if c.name != "FriStatusFlagID")
    with eng.begin() as conn:
        conn.execute(text(f'CREATE TABLE "tblTracking" ({cols})'))
    assert "FriStatusFlagID" not in {c["name"] for c in inspect(eng).get_columns("tblTracking")}
    syncmirror.bootstrap(eng)
    after = {c["name"] for c in inspect(eng).get_columns("tblTracking")}
    assert "FriStatusFlagID" in after, "the missing approved column was added"
    eng.dispose()
