"""Round 65: values the This Week grid DERIVES from the pay rate are financial too.

The live site (shared password, SHARED_FINANCIALS=false) showed dollar values in Benefits > Sick Time (26 of 26 rows), $0.00 in the TIA box and the OH percentages, because the policy
list (financial_policy.py) was checked by NAME and SickTime / WccCode / WccTracking / cpm have no money word in their names.

These tests do not trust the list: test 1 changes every money input of Tracking.recompute and lists every column that moves - each of them must be withheld; test 2 asks the real
edit-screen endpoint as the shared password and requires null (never 0) for all of them, in the rows and in the totals box. Both fail on the policy of b8c8391.
"""
from __future__ import annotations

from sqlalchemy import inspect

from app import financial_policy
from app import models as m
from tests.test_company_scope import shared  # noqa: F401 - fixture: the shared password on real data (company scope of the default user)

MONEY_INPUTS = ("PayRate", "OTPayRate", "BillRate", "BillRateOT", "WccCode", "WccTracking", "CoExpTravelPerHr", "AgencyReferralRatePerHr", "CoExpHealthInsPerHr", "EmployeeReferralRatePerHr")
# columns that move with the hours or the company, not with money - none today (hours do not change here: only money inputs are varied)
OPERATIONAL_MOVERS: set[str] = set()


def _tracking(**kw) -> m.Tracking:
    t = m.Tracking()
    base = dict(MonHours=8, TueHours=8, WedHours=8, ThuHours=8, FriHours=10, PayRate=20, OTPayRate=30, BillRate=40, BillRateOT=60, WccCode=1.2, WccTracking=1.3,
                AgencyReferralRatePerHr=1, CoExpHealthInsPerHr=1, EmployeeReferralRatePerHr=1, AccumulatedReferral=1, CoExpTravelPerHr=1, CoExpHolidaysPerHr=1, CoExpVacationPerHr=1,
                CoExpSchoolingPerHr=1, CoExpToolsPerHr=1, CoExpSpare1PerHr=1, CoExpSpare2PerHr=1, CoExpParkingPerHr=1)
    base.update(kw)
    for k, v in base.items():
        setattr(t, k, v)
    t.recompute(sick_rate_hours=30, exclude_sick=False)
    return t


def moved_columns() -> set[str]:
    cols = [c.key for c in inspect(m.Tracking).mapper.column_attrs]
    base = _tracking()
    snap = {c: getattr(base, c) for c in cols}
    moved: set[str] = set()
    for field in MONEY_INPUTS:
        t = _tracking(**{field: float(getattr(base, field) or 0) * 2 + 1})
        moved |= {c for c in cols if getattr(t, c) != snap[c]}
    return moved


def test_every_column_that_moves_with_a_money_input_is_withheld():
    moved = moved_columns()
    assert {"SickTime", "WccCode", "WccTracking", "InvoiceAmount", "EmGrossPayroll"} <= moved          # the probe really sees the derived columns (guards against a vacuous test)
    leaks = sorted(c for c in moved if c not in OPERATIONAL_MOVERS and not financial_policy.is_financial_key(c))
    assert not leaks, f"columns derived from pay / bill / cost that the shared password would still see: {leaks}"


def test_the_totals_box_names_are_withheld():
    for key in ("cpm", "total_invoice", "total_payroll", "total_wcc_tracking_profit", "margin_history", "bill_rates"):
        assert financial_policy.is_financial_key(key), key
    out = financial_policy.strip_json_bytes(b'{"totals":{"total_hours":9,"cpm":0.21,"total_invoice":10.5},"rows":[{"extra":{"SickTime":1.5,"WccTracking":1.3,"HoursNote":"x"}}]}')
    assert b'"cpm":null' in out and b'"total_invoice":null' in out and b'"SickTime":null' in out and b'"WccTracking":null' in out
    assert b'"total_hours":9' in out and b'"HoursNote":"x"' in out                                       # ordinary operational data stays


def test_edit_screen_withholds_derived_values_from_the_shared_password(shared, engine):
    """Reads existing rows of the demo data (no writes): a (week, customer) the shared password can see, with real SickTime / OH / totals when the owner allows financials."""
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    with Session(engine) as s:
        cands = s.execute(text("SELECT DISTINCT WeekEndingDate, CustomerID FROM tblTracking WHERE PayRate IS NOT NULL AND WccTracking IS NOT NULL AND SickTime IS NOT NULL AND SickTime > 0 "
                               "ORDER BY WeekEndingDate DESC LIMIT 40")).all()
    shared.configure("default-user", "default-user", financials=True)
    chosen = None
    for wk, cid in cands:
        d = str(wk)[:10]
        full = shared.get(f"/api/tracking/edit-screen?week={d}&customer_id={cid}").json()
        rows = [r for r in full.get("rows", []) if (r.get("extra") or {}).get("SickTime") not in (None, 0)]
        if rows and full["totals"]["total_invoice"]:
            chosen = (d, cid, full)
            break
    assert chosen, "no (week, customer) of the demo data shows a real SickTime to the shared password with financials on - the probe would be vacuous"
    d, cid, full = chosen
    assert any((r["extra"].get("WccTracking") or 0) > 0 for r in full["rows"]) and full["totals"]["cpm"] is not None
    shared.configure("default-user", "default-user", financials=False)
    scr = shared.get(f"/api/tracking/edit-screen?week={d}&customer_id={cid}").json()
    assert len(scr["rows"]) == len(full["rows"]) > 0
    for r in scr["rows"]:
        for k in ("SickTime", "WccCode", "WccTracking", "WccCode_WccTracking"):
            assert r["extra"].get(k) is None, f"{k} must be withheld (null), got {r['extra'].get(k)!r}"
        assert r["invoice_amount"] is None and r["extra"].get("PayRate") is None
    t = scr["totals"]
    assert t["total_invoice"] is None and t["total_payroll"] is None and t["total_wcc_tracking_profit"] is None and t["cpm"] is None        # null, never 0
    assert t["total_hours"] == full["totals"]["total_hours"]                                                                               # hours are not money
