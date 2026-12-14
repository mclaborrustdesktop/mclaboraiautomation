"""Class B menu forms rebuilt over approved data: frmActiveCustomersSearch and frmWCCOnSiteSearch; expectations from plain SQL, independent of app/search_forms.py."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session


def _a_week_with_data(engine):
    with Session(engine) as s:
        wk = s.execute(text("SELECT cw.WeekEndingDate FROM tblCustomerWeeks cw GROUP BY cw.WeekEndingDate ORDER BY COUNT(*) DESC LIMIT 1")).scalar()
    return str(wk)[:10]


def test_active_customers_follow_the_access_refresh(client, admin_headers, engine):
    week = _a_week_with_data(engine)
    j = client.get(f"/api/tracking/active-customers?week={week}", headers=admin_headers).json()
    with Session(engine) as s:
        exp = s.execute(text("SELECT cw.CustomerID, c.CustBusName FROM tblCustomerWeeks cw JOIN tblCustomer c ON c.CustomerID = cw.CustomerID "
                             "WHERE substr(cw.WeekEndingDate, 1, 10) = :w GROUP BY cw.CustomerID, c.CustBusName"), {"w": week}).all()
        prev = {r[0]: str(r[1])[:10] for r in s.execute(text("SELECT CustomerID, MAX(substr(WeekEndingDate, 1, 10)) FROM tblCustomerWeeks WHERE substr(WeekEndingDate, 1, 10) < :w GROUP BY CustomerID"), {"w": week}).all()}
    assert j["rows"] and {r["CustomerID"] for r in j["rows"]} == {e[0] for e in exp}
    names = [r["CustBusName"].lower() for r in j["rows"]]
    assert names == sorted(names)                                              # the form's default sort: CustBusName
    w = date.fromisoformat(week)
    for r in j["rows"]:
        p = prev.get(r["CustomerID"])
        want = "New" if p is None else "Existing" if date.fromisoformat(p) == w - timedelta(days=7) else "Returning"
        assert r["TrackingStatus"] == want and (str(r["WeekEndingDatePrevious"])[:10] if r["WeekEndingDatePrevious"] else None) == p
    assert {r["TrackingStatus"] for r in j["rows"]} <= {"New", "Existing", "Returning"}
    snapped = client.get(f"/api/tracking/active-customers?week={(w - timedelta(days=3)).isoformat()}", headers=admin_headers).json()   # any day: snapped to its week-ending Friday
    assert snapped["week_ending"] == week or snapped["week_ending"] == (w).isoformat()


def test_wcc_on_site_counts_assignments_per_wcc(client, admin_headers, engine):
    week = _a_week_with_data(engine)
    j = client.get(f"/api/tracking/wcc-on-site?week={week}", headers=admin_headers).json()
    with Session(engine) as s:
        exp = {r[0]: r[1] for r in s.execute(text("SELECT WCCDesc, COUNT(TrackingID) FROM tblTracking WHERE substr(WeekEndingDate, 1, 10) = :w GROUP BY WCCDesc"), {"w": week}).all()}
    got = {r["WCCDesc"]: r["CountOfTrackingID"] for r in j["rows"]}
    assert got == exp and j["rows"]
    descs = [r["WCCDesc"] for r in j["rows"] if r["WCCDesc"] is not None]
    assert descs == sorted(descs, key=str.lower)                               # the form's default sort: WCCDesc
    assert client.get("/api/tracking/wcc-on-site", headers=admin_headers).status_code == 200


def _start_week(engine):
    with Session(engine) as s:
        # the newest week that has billed amounts (future assignment weeks carry zero invoice amounts and would give an empty report in Access as well)
        return str(s.execute(text("SELECT MAX(w) FROM (SELECT substr(WeekEndingDate, 1, 10) AS w, SUM(InvoiceAmount) AS t FROM tblTracking GROUP BY w) WHERE t > 0")).scalar())


def test_invoices_by_week_follow_the_access_fill(client, admin_headers, engine):
    start = _start_week(engine)
    j = client.get(f"/api/tracking/invoices-by-week?start={start}", headers=admin_headers).json()
    weeks = [str(w)[:10] for w in j["weeks"]]
    assert len(weeks) == 14 and weeks[0] == start and weeks[1] == (date.fromisoformat(start) - timedelta(days=7)).isoformat()      # column 1 = the Start (latest) week
    with Session(engine) as s:
        raw = s.execute(text("SELECT CustomerID, substr(WeekEndingDate, 1, 10), SUM(InvoiceAmount) FROM tblTracking WHERE substr(WeekEndingDate, 1, 10) BETWEEN :a AND :b "
                             "GROUP BY CustomerID, substr(WeekEndingDate, 1, 10)"), {"a": weeks[-1], "b": weeks[0]}).all()
        names = {r[0]: r[1] for r in s.execute(text("SELECT CustomerID, CustBusName FROM tblCustomer")).all()}
    exp: dict = {}
    for cid, we, tot in raw:
        exp.setdefault(cid, {})[we] = round(float(tot or 0) + 1e-9, 4)
    exp = {c: v for c, v in exp.items() if c in names and sum(v.values()) != 0}
    got = {r["CustomerID"]: r for r in j["rows"]}
    assert j["rows"] and set(got) == set(exp)                                    # the customers with a non-zero total, nobody else
    for cid, r in got.items():
        for n, w in enumerate(weeks, 1):
            assert (r[f"WeekInvoices{n:02d}"] or 0) == (exp[cid].get(w) or 0) or abs((r[f"WeekInvoices{n:02d}"] or 0) - exp[cid].get(w, 0)) < 1e-3
        assert abs(r["WeekInvoicesTotal"] - sum(v for v in exp[cid].values())) < 1e-2
    n = [r["CustBusName"].lower() for r in j["rows"]]
    assert n == sorted(n)                                                         # default sort CustBusName
    assert any(r["Salesman"] for r in j["rows"]) and any(r["CustomerType"] for r in j["rows"])


def test_margin_by_week_keeps_only_customers_with_a_week_one_margin(client, admin_headers, engine):
    start = _start_week(engine)
    j = client.get(f"/api/tracking/margin-by-week?start={start}", headers=admin_headers).json()
    weeks = [str(w)[:10] for w in j["weeks"]]
    with Session(engine) as s:
        raw = s.execute(text("SELECT CustomerID, substr(WeekEndingDate, 1, 10), SUM(InvoiceAmount), SUM(WccTrackingProfit) FROM tblTracking "
                             "WHERE substr(WeekEndingDate, 1, 10) BETWEEN :a AND :b GROUP BY CustomerID, substr(WeekEndingDate, 1, 10)"), {"a": weeks[-1], "b": weeks[0]}).all()
    exp: dict = {}
    for cid, we, inv, prof in raw:
        exp.setdefault(cid, {})[we] = None if not inv else float(prof or 0) / float(inv)
    keep = {c for c, v in exp.items() if v.get(weeks[0]) is not None}
    got = {r["CustomerID"]: r for r in j["rows"]}
    assert got and set(got) == {c for c in keep if c in got} and len(got) >= 1
    assert all(c in keep for c in got)
    for cid, r in got.items():
        assert abs(r["WeekMargin01"] - exp[cid][weeks[0]]) < 1e-3
        for n, w in enumerate(weeks, 1):
            e = exp[cid].get(w)
            assert (r[f"WeekMargin{n:02d}"] is None) == (e is None) and (e is None or abs(r[f"WeekMargin{n:02d}"] - e) < 1e-3)


def test_check_weekly_rates_rows_and_margin_dollars(client, admin_headers, engine):
    week = _start_week(engine)
    j = client.get(f"/api/tracking/check-weekly-rates?week={week}", headers=admin_headers).json()
    with Session(engine) as s:
        exp = s.execute(text("SELECT t.TrackingID, c.CustBusName, e.EmFirstName, t.BillRate, t.TrackMargin FROM tblTracking t JOIN tblCustomer c ON c.CustomerID = t.CustomerID "
                             "JOIN tblEmployee e ON e.EmployeeID = t.EmployeeID WHERE substr(t.WeekEndingDate, 1, 10) = :w"), {"w": week}).all()
    got = {r["TrackingID"]: r for r in j["rows"]}
    assert j["rows"] and {e[0] for e in exp} <= set(got)
    for tid, name, first, bill, margin in exp:
        r = got[tid]
        assert r["CustomerBusName"] == name and r["EmFirstName"] == first
        want = None if bill is None or margin is None else round(float(bill) * float(margin) / 100 + 1e-9, 2)
        assert (r["MarginDollars"] is None) == (want is None) and (want is None or abs(r["MarginDollars"] - want) < 0.006)
    keys = [((r["CustomerBusName"] or "").lower(), str(r["WeekEndingDate"]), (r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower(), (r["EmMiddle"] or "").lower()) for r in j["rows"]]
    assert keys == sorted(keys)                                   # the INSERT's ORDER BY = the default order (CheckWeeklyRatesSearchHoldingID)
    assert j["salesmen"] and j["payroll_cos"]


def test_check_weekly_rates_salesman_change_updates_customer_and_later_weeks_in_the_isolated_db(client, admin_headers, engine):
    week = _start_week(engine)
    j = client.get(f"/api/tracking/check-weekly-rates?week={week}", headers=admin_headers).json()
    r = j["rows"][0]
    sid = j["salesmen"][-1]["id"]
    out = client.post("/api/tracking/check-weekly-rates/salesman", headers=admin_headers, json={"customer_id": r["CustomerID"], "week_ending": week, "salesman_id": sid})
    assert out.status_code == 200, out.text
    with Session(engine) as s:
        assert s.execute(text("SELECT SalesmanID FROM tblCustomer WHERE CustomerID = :c"), {"c": r["CustomerID"]}).scalar() == sid
        later = s.execute(text("SELECT CustomerWeekSalesmanID FROM tblCustomerWeeks WHERE CustomerID = :c AND substr(WeekEndingDate, 1, 10) >= :w"), {"c": r["CustomerID"], "w": week}).all()
        earlier = s.execute(text("SELECT CustomerWeekSalesmanID FROM tblCustomerWeeks WHERE CustomerID = :c AND substr(WeekEndingDate, 1, 10) < :w"), {"c": r["CustomerID"], "w": week}).all()
    assert later and all(x[0] == sid for x in later) and out.json()["customer_weeks_updated"] == len(later)
    assert any(x[0] != sid for x in earlier) or not earlier                 # earlier weeks are untouched
    assert client.post("/api/tracking/check-weekly-rates/salesman", headers=admin_headers, json={"customer_id": r["CustomerID"], "week_ending": week, "salesman_id": 999999}).status_code == 422
