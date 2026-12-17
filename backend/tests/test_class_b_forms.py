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


def _year(client, headers):
    """the newest year up to today that has hours (other test modules create assignments in far-future years)"""
    from datetime import date as _d

    return max(y for y in client.get("/api/tracking/employee-hours?kind=month&year=2026", headers=headers).json()["years"] if y <= _d.today().year)


def _start_week(engine):
    with Session(engine) as s:
        # the newest real week that has billed amounts: future assignment weeks carry zero invoice amounts, and rows without a payroll company (rows other test modules create in
        # far-future weeks) are outside qryPayrollCoOnSitePermissions' INNER JOIN, so they would give an empty report in Access as well
        return str(s.execute(text("SELECT MAX(w) FROM (SELECT substr(WeekEndingDate, 1, 10) AS w, SUM(InvoiceAmount) AS t FROM tblTracking WHERE PayrollCoOnSiteID IS NOT NULL "
                                  "AND substr(WeekEndingDate, 1, 10) <= date('now', '+14 day') GROUP BY w) WHERE t > 0")).scalar())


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
        # Access's Format(x, "#.##"): the Double's 15 significant digits, half away from zero (an independent calculation, not the application's helper) - verified against real Access in round 59
        from decimal import ROUND_HALF_UP, Decimal
        want = None if bill is None or margin is None else float(Decimal(format(float(bill) * float(margin) / 100, ".15g")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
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


def _hours_expected(engine, year):
    """Independent SQL: per employee/payco the sum of positive day hours (per week-ending, per day) of the year, no filters."""
    from datetime import date as D, timedelta as TD
    tot = {}
    with Session(engine) as s:
        rs = s.execute(text("SELECT EmployeeID, PayrollCoOnSiteID, substr(WeekEndingDate,1,10), SatHours,SunHours,MonHours,TueHours,WedHours,ThuHours,FriHours FROM tblTracking WHERE ExpenseTypeID IS NULL "
                             "AND PayrollCoOnSiteID IN (SELECT PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = 1)")).all()   # the INNER JOIN qryPayrollCoOnSitePermissions of the ADMIN staff member
    agg = {}
    for r in rs:
        a = agg.setdefault((r[0], r[1], r[2]), [0.0] * 7)
        for i in range(7):
            a[i] += float(r[3 + i] or 0)
    for (e, p, we), h in agg.items():
        for back, v in zip((6, 5, 4, 3, 2, 1, 0), h):
            d = D.fromisoformat(we) - TD(days=back)
            if v > 0 and d.year == year:
                tot[(e, p)] = tot.get((e, p), 0) + v
    return tot


def test_employee_hours_by_month_matches_independent_sql(client, admin_headers, engine):
    years = client.get("/api/tracking/employee-hours?kind=month&year=2026", headers=admin_headers).json()["years"]
    assert years
    for y in years[:2]:
        j = client.get(f"/api/tracking/employee-hours?kind=month&year={y}", headers=admin_headers).json()
        exp = {k: v for k, v in _hours_expected(engine, y).items() if v}
        got = {(r["EmployeeID"], r["PayrollCoOnSiteID"]): r for r in j["rows"]}
        assert set(got) == set(exp)
        for k, r in got.items():
            assert abs(r["MonthHoursTotal"] - exp[k]) < 1e-6 and abs(sum(r[f"MonthHours{i:02d}"] or 0 for i in range(1, 13)) - exp[k]) < 1e-6
            assert r["DaysOnSite"] >= 1 and r["WorkDays"] == int(exp[k] // 8)
        keys = [((r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower()) for r in j["rows"]]
        assert keys == sorted(keys)


def test_employee_hours_by_week_caps_regular_hours_and_filters(client, admin_headers, engine):
    y = _year(client, admin_headers)
    base = f"/api/tracking/employee-hours?kind=week&year={y}"
    tot = client.get(base + "&hours_type=Total Hours", headers=admin_headers).json()["rows"]
    reg = client.get(base + "&hours_type=Regular Hours", headers=admin_headers).json()["rows"]
    assert tot and "WeekHours53" in tot[0]
    assert all((r[f"WeekHours{i:02d}"] or 0) <= 40 for r in reg for i in range(1, 54))
    rt = {r["key"]: r for r in tot}
    exp = _hours_expected(engine, y)
    for r in tot:
        assert abs(r["WeekHoursTotal"] - exp[(r["EmployeeID"], r["PayrollCoOnSiteID"])]) < 1e-6
    for r in reg:
        t = rt[r["key"]]
        assert r["DaysOnSite"] == t["DaysOnSite"]
        assert r["WorkDays"] == int(sum(min(t[f"WeekHours{i:02d}"] or 0, 40) for i in range(1, 54)) // 8)
    lt = client.get(base + "&hours_type=Total Hours&work_hours=Less than 30", headers=admin_headers).json()["rows"]
    ge = client.get(base + "&hours_type=Total Hours&work_hours=30 or More", headers=admin_headers).json()["rows"]
    assert all((r[f"WeekHours{i:02d}"] or 0) < 30 for r in lt for i in range(1, 54))
    assert all((r[f"WeekHours{i:02d}"] or 0) == 0 or r[f"WeekHours{i:02d}"] >= 30 for r in ge for i in range(1, 54))
    q1 = client.get(base + "&hours_type=Total Hours&quarter=Q1", headers=admin_headers).json()["rows"]
    assert sum(r["WeekHoursTotal"] for r in q1) <= sum(r["WeekHoursTotal"] for r in tot) + 1e-9


def test_full_time_employees_by_month_counts_match_independent_sql(client, admin_headers, engine):
    y = _year(client, admin_headers)
    j = client.get(f"/api/tracking/full-time-employees-by-month?year={y}", headers=admin_headers).json()
    assert j["rows"] and not j.get("blocked")
    month = client.get(f"/api/tracking/employee-hours?kind=month&year={y}&hours_type=Total Hours", headers=admin_headers).json()["rows"]
    with Session(engine) as s:
        excl = {r[0] for r in s.execute(text("SELECT EmployeeID FROM tblEmployeeB WHERE EmployeeExcludeFromReports = 1")).all()}
    for r in j["rows"]:
        mo = int(r["MonthNum"])
        hrs = [x[f"MonthHours{mo:02d}"] for x in month if x["PayrollCoOnSiteID"] == r["PayrollCoOnSiteID"] and x["EmployeeID"] not in excl and x[f"MonthHours{mo:02d}"]]
        ft = [h for h in hrs if h >= 130]
        pt = [h for h in hrs if h < 130]
        assert (r["Employees"] or 0) == len(hrs) and (r["EmployeesFullTime"] or 0) == len(ft) and (r["EmployeesPartTime"] or 0) == len(pt)
        assert (r["PartTimeHours"] or 0) == sum(pt)
        assert r["EmployeesFullTimeEquivalent"] == (int(sum(pt) // 130) if pt else None)
        assert r["TotalEmployeesFullTime"] == len(ft) + int(sum(pt) // 130)
    keys = [(r["YearNum"], (r["PayrollCoOnSiteInitials"] or "").lower(), r["MonthNum"]) for r in j["rows"]]
    assert keys == sorted(keys)


def test_yearly_revenue_matches_independent_sql(client, admin_headers, engine):
    j = client.get("/api/tracking/yearly-revenue", headers=admin_headers).json()
    assert j["years"] and j["captions"][-1] == f"YTD {j['years'][-1]}"
    with Session(engine) as s:
        n_cust = s.execute(text("SELECT COUNT(*) FROM tblCustomer")).scalar()
        exp = {}
        for cid, ay, tot in s.execute(text("SELECT CustomerID, AssignYear, SUM(InvoiceAmount) FROM tblTracking GROUP BY CustomerID, AssignYear")).all():
            if ay in j["years"]:
                exp.setdefault(cid, {})[ay] = tot
        since = dict(s.execute(text("SELECT CustomerID, MIN(substr(WeekEndingDate,1,10)) FROM tblCustomerWeeks GROUP BY CustomerID")).all())
    assert len(j["rows"]) == n_cust                                  # every customer, with or without revenue
    for r in j["rows"]:
        e = exp.get(r["CustomerID"], {})
        for i, y in enumerate(j["years"], 1):
            assert abs((r.get(f"Revenue{i:02d}") or 0) - (e.get(y) or 0)) < 0.005
        for i in range(len(j["years"]) + 1, 17):
            assert r.get(f"Revenue{i:02d}") is None
        tot = sum(e.get(y) or 0 for y in j["years"])
        assert (r["RevenueTotal"] is None) == (tot == 0) and (tot == 0 or abs(r["RevenueTotal"] - tot) < 0.005)
        assert (str(r["CustomerSince"]) if r["CustomerSince"] else None) == since.get(r["CustomerID"])
    names = [(r["CustBusName"] or "").lower() for r in j["rows"]]
    assert names == sorted(names)


def test_employee_reviews_groups_match_independent_sql(client, admin_headers, engine):
    j = client.get("/api/tracking/employee-reviews", headers=admin_headers).json()
    with Session(engine) as s:
        notes = s.execute(text("SELECT EmployeeID, EmployeeNoteReviewRequestDate, EmployeeNoteReviewScheduleDate, EmployeeNoteReviewCompleteDate FROM tblEmployeeNotes WHERE EmployeeNoteTypeID = 7")).all()
        allc = dict(s.execute(text("SELECT EmployeeID, COUNT(*) FROM tblEmployeeNotes GROUP BY EmployeeID")).all())
    groups = {}
    for e, rq, sc, cd in notes:
        gn = 99999999 if cd is None else int(str(cd)[:10].replace("-", ""))
        groups.setdefault((e, gn), []).append((rq, sc))
    assert len(j["rows"]) == len(groups) > 0
    for r in j["rows"]:
        g = groups[(r["EmployeeID"], r["GroupNum"])]
        assert (r["ReviewRequests"] or 0) == sum(1 for rq, _ in g if rq is not None)
        assert r["EmployeeNotesCount"] == allc[r["EmployeeID"]] and r["EmployeeNotesHistory"] == "Notes"
        assert (r["ReviewCompleteDate"] is None) == (r["GroupNum"] == 99999999)
        assert r["EmployeePayrollCoOnSiteHealthInsuranceNotes"] is None and r["FirstWeekAssigned"] is None
    keys = [(r["FullName"].lower(), r["GroupNum"]) for r in j["rows"]]
    assert keys == sorted(keys)
    w = client.get("/api/tracking/employee-reviews?weeks_assigned=true", headers=admin_headers).json()["rows"]
    assert any(r["FirstWeekAssigned"] and r["LastWeekAssigned"] >= r["FirstWeekAssigned"] for r in w)


def test_payroll_company_permissions_limit_the_hours_rates_and_full_time_forms(client, admin_headers, engine):
    """qryPayrollCoOnSitePermissions: only the payroll companies in the signed-in staff member's tblPayrollCoOnSitePermissions reach these screens; no rows = no data.
    The session-shared test database is restored in `finally`, even when an assertion fails."""
    week = _start_week(engine)
    y = _year(client, admin_headers)
    base = {"rates": f"/api/tracking/check-weekly-rates?week={week}", "hours": f"/api/tracking/employee-hours?kind=month&year={y}", "ft": f"/api/tracking/full-time-employees-by-month?year={y}"}
    full = {k: client.get(u, headers=admin_headers).json() for k, u in base.items()}
    assert all(full[k]["rows"] for k in full)
    with Session(engine) as s:
        saved = [tuple(r) for r in s.execute(text("SELECT PayrollCoOnSitePermissionID, OfficeStaffID, PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions")).all()]
    assert saved
    try:
        with Session(engine) as s:   # drop one payroll company from every permission row
            s.execute(text("DELETE FROM tblPayrollCoOnSitePermissions WHERE PayrollCoOnSiteID = 2"))
            s.commit()
        cut = {k: client.get(u, headers=admin_headers).json() for k, u in base.items()}
        for k in full:
            assert all(r["PayrollCoOnSiteID"] != 2 for r in cut[k]["rows"])
            assert {r["PayrollCoOnSiteID"] for r in full[k]["rows"]} - {2} == {r["PayrollCoOnSiteID"] for r in cut[k]["rows"]}
        assert 2 not in {p["id"] for p in cut["hours"]["payroll_cos"]} and 2 not in {p["id"] for p in cut["rates"]["payroll_cos"]}
        with Session(engine) as s:   # then every row: no row = no data
            s.execute(text("DELETE FROM tblPayrollCoOnSitePermissions"))
            s.commit()
        none = {k: client.get(u, headers=admin_headers).json() for k, u in base.items()}
        assert all(not none[k]["rows"] for k in none)
    finally:
        with Session(engine) as s:
            s.execute(text("DELETE FROM tblPayrollCoOnSitePermissions"))
            for pid, staff, pco in saved:
                s.execute(text("INSERT INTO tblPayrollCoOnSitePermissions (PayrollCoOnSitePermissionID, OfficeStaffID, PayrollCoOnSiteID) VALUES (:a, :b, :c)"), {"a": pid, "b": staff, "c": pco})
            s.commit()
    with Session(engine) as s:
        assert [tuple(r) for r in s.execute(text("SELECT PayrollCoOnSitePermissionID, OfficeStaffID, PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions")).all()] == saved
    again = {k: client.get(u, headers=admin_headers).json() for k, u in base.items()}
    assert all(again[k]["rows"] for k in again)


def _two_jobs_week(engine):
    """Rows for ONE employee on TWO jobs in an otherwise empty past week (the demo data has none); returns (week, [tracking ids], cleanup)."""
    from datetime import datetime as _dt

    from app import models as _m
    from app.seed import access_week_year

    week = date(2025, 3, 7)
    aw, ay = access_week_year(week)
    with Session(engine) as s:
        base = s.execute(text("SELECT t.CustomerID, t.EmployeeID, t.PayrollCoOnSiteID, t.ProjectID FROM tblTracking t WHERE t.ProjectID IS NOT NULL AND t.PayrollCoOnSiteID IS NOT NULL LIMIT 1")).one()
        other = s.execute(text("SELECT ProjectID FROM tblProject WHERE ProjectID <> :p AND CustomerID = :c LIMIT 1"), {"p": base[3], "c": base[0]}).scalar() or s.execute(text("SELECT ProjectID FROM tblProject WHERE ProjectID <> :p LIMIT 1"), {"p": base[3]}).scalar()
        cw = _m.CustomerWeek(CustomerID=base[0], WeekEndingDate=week, AssignWeek=aw, AssignYear=ay)
        s.add(cw)
        ids = []
        for k, pid in enumerate((base[3], other)):
            t = _m.Tracking(CustomerID=base[0], EmployeeID=base[1], ProjectID=pid, PayrollCoOnSiteID=base[2], WeekEndingDate=week, AssignWeek=aw, AssignYear=ay,
                            AssignmentTimestamp=_dt(2025, 3, 3, 8, k, 0), TotalHours=0, InvoiceAmount=0)
            s.add(t)
            s.flush()
            ids.append(t.TrackingID)
        s.commit()
        cwid = cw.CustomerWeekID

    def cleanup():
        with Session(engine) as s2:
            s2.execute(text("DELETE FROM tblTracking WHERE TrackingID IN (%s)" % ",".join(str(i) for i in ids)))
            s2.execute(text("DELETE FROM tblCustomerWeeks WHERE CustomerWeekID = :i"), {"i": cwid})
            s2.commit()
    return week, ids, cleanup


def test_multiple_jobs_per_employee_matches_independent_sql(client, admin_headers, engine):
    wk, ids, cleanup = _two_jobs_week(engine)
    try:
        j = client.get(f"/api/tracking/multiple-jobs?week={wk}", headers=admin_headers).json()
        with Session(engine) as s:
            exp = s.execute(text("""SELECT t.TrackingID, t.EmployeeID, t.ProjectID, c.CustBusName, p.SiteName FROM tblTracking t
                JOIN tblCustomerWeeks w ON w.CustomerID = t.CustomerID AND w.AssignYear = t.AssignYear AND w.AssignWeek = t.AssignWeek
                JOIN tblEmployee e ON e.EmployeeID = t.EmployeeID LEFT JOIN tblCustomer c ON c.CustomerID = t.CustomerID LEFT JOIN tblProject p ON p.ProjectID = t.ProjectID
                WHERE substr(t.WeekEndingDate, 1, 10) = :w AND t.EmployeeID IN (SELECT EmployeeID FROM tblTracking WHERE substr(WeekEndingDate, 1, 10) = :w GROUP BY EmployeeID HAVING COUNT(ProjectID) > 1)"""), {"w": str(wk)}).all()
        assert {r[0] for r in exp} == set(ids), "two jobs for one employee"
        got = {int(r["TrackingID"]): r for r in j["rows"]}
        assert set(got) == set(ids)
        for tid, eid, pid, cust, site in exp:
            assert got[tid]["EmployeeID"] == eid and got[tid]["CustomerBusName"] == cust and got[tid]["SiteName"] == site
        newest = max(j["rows"], key=lambda r: r["AssignmentTimestamp"] or "")
        assert [r["NotMostRecent"] for r in j["rows"] if r is not newest] == ["X"] and newest["NotMostRecent"] is None
        assert client.get("/api/tracking/multiple-jobs?week=2024-01-05", headers=admin_headers).json()["rows"] == []
    finally:
        cleanup()


def test_assigned_search_reports_render_the_datasheet_rows(client, admin_headers, engine):
    """cmdReport_Click of frmAssignedEmployeeSearch: rptDeletedEmployees (Deleted Employees modes) and rptJobAppProblemsMLS (MLS Job App Problems) over the grid's rows."""
    wk = _start_week(engine)
    rows = client.get(f"/api/tracking/assigned-search/mode?mode=Deleted%20Employees%20Tracking&week={wk}&current_week_vs=Last%2012%20Months", headers=admin_headers).json()["rows"]
    html = client.get(f"/api/tracking/assigned-search/deleted-report?week={wk}&current_week_vs=Last%2012%20Months", headers=admin_headers)
    assert html.status_code == 200 and "text/html" in html.headers["content-type"]
    if rows:
        assert all(r["EmFirstName"] in html.text for r in rows[:5])
        one = str(rows[0]["key"])
        only = client.get(f"/api/tracking/assigned-search/deleted-report?week={wk}&current_week_vs=Last%2012%20Months&keys={one}", headers=admin_headers).text
        assert len(only) < len(html.text) or len(rows) == 1                              # the form's filter limits the report to the filtered rows
    none = client.get(f"/api/tracking/assigned-search/deleted-report?week={wk}&keys=-1", headers=admin_headers)
    assert none.status_code == 200 and "<html" in none.text.lower()
    mls = client.get("/api/tracking/assigned-search/mls-report", headers=admin_headers)
    assert mls.status_code == 200 and "text/html" in mls.headers["content-type"]


def test_current_jobs_match_independent_sql(client, admin_headers, engine):
    wk = _start_week(engine)
    j = client.get(f"/api/tracking/project-search/current-jobs?week={wk}", headers=admin_headers).json()
    with Session(engine) as s:
        exp = s.execute(text("""SELECT DISTINCT t.ProjectID, c.CustBusName, p.SiteName, p.SiteStreet, ps.PullDownProjStatus, et.PullDownExpenseType, f.CustomerForeman, sc.City, st.PullDownState,
                (sm.PullDownSalesmanFName || ' ' || sm.PullDownSalesmanLName)
            FROM tblTracking t JOIN tblProject p ON p.ProjectID = t.ProjectID
            JOIN tblCustomerWeeks w ON w.CustomerID = t.CustomerID AND w.AssignYear = t.AssignYear AND w.AssignWeek = t.AssignWeek
            LEFT JOIN tblCustomer c ON c.CustomerID = t.CustomerID LEFT JOIN tblPullDownProjStatus ps ON ps.PullDownProjStatusID = p.ProjStatusID
            LEFT JOIN tblPullDownExpenseTypes et ON et.PullDownExpenseTypeID = p.ExpenseTypeID LEFT JOIN tblCustomerForeman f ON f.CustomerForemanID = p.SiteForemanID
            LEFT JOIN tblPullDownStateCities sc ON sc.PullDownStateCityID = p.SiteStateCityID LEFT JOIN tblPullDownStates st ON st.PullDownStateID = sc.StateID
            LEFT JOIN tblPullDownSalesman sm ON sm.PullDownSalesmanID = w.CustomerWeekSalesmanID
            WHERE substr(t.WeekEndingDate, 1, 10) = :w AND t.ProjectID IS NOT NULL"""), {"w": wk}).all()
    assert exp and len(j["rows"]) == len(exp)
    got = {r["ProjectID"]: r for r in j["rows"]}
    for pid, cust, site, street, status, expt, foreman, city, state, sman in exp:
        r = got[pid]
        assert (r["CustBusName"], r["SiteName"], r["SiteStreet"], r["PullDownProjStatus"], r["PullDownExpenseType"], r["SiteForemanName"], r["SiteCity"], r["PullDownState"], r["Salesman"]) == (
            cust, site, street, status, expt, foreman, city, state, sman)
    assert all(r[k] is None for r in j["rows"] for k in j["unavailable"])           # the unapproved columns are empty, never invented
    keys = [((r["CustBusName"] or "").lower(), str(r["WeekEndingDate"]), (r["SiteName"] or "").lower()) for r in j["rows"]]
    assert keys == sorted(keys)


def test_current_jobs_all_weeks_is_the_union_of_the_weeks(client, admin_headers, engine):
    wk = _start_week(engine)
    one = client.get(f"/api/tracking/project-search/current-jobs?week={wk}", headers=admin_headers).json()["rows"]
    allw = client.get("/api/tracking/project-search/current-jobs?all_weeks=true", headers=admin_headers).json()["rows"]
    assert len(allw) > len(one) and {r["key"] for r in one} <= {r["key"] for r in allw}


def test_project_search_modes_match_independent_sql(client, admin_headers, engine):
    from sqlalchemy import text as _t

    def jobs(mode):
        r = client.get("/api/tracking/project-search/jobs", params={"mode": mode}, headers=admin_headers)
        assert r.status_code == 200, r.text
        return r.json()
    assert client.get("/api/tracking/project-search/jobs", params={"mode": "Nope"}, headers=admin_headers).status_code == 400
    with Session(engine) as s:
        n_all = s.execute(_t("SELECT COUNT(*) FROM tblProject p JOIN tblCustomer c ON c.CustomerID = p.CustomerID")).scalar()
        exp_ocip = s.execute(_t("""SELECT COUNT(*) FROM (SELECT DISTINCT t.ProjectID, substr(t.WeekEndingDate,1,10) FROM tblTracking t JOIN tblProject p ON p.ProjectID = t.ProjectID
            JOIN tblCustomerWeeks w ON w.CustomerID = t.CustomerID AND w.AssignYear = t.AssignYear AND w.AssignWeek = t.AssignWeek WHERE p.OCIPJob = 1)""")).scalar()
        exp_shift = s.execute(_t("""SELECT COUNT(*) FROM (SELECT DISTINCT t.ProjectID, substr(t.WeekEndingDate,1,10) FROM tblTracking t JOIN tblProject p ON p.ProjectID = t.ProjectID
            JOIN tblCustomerWeeks w ON w.CustomerID = t.CustomerID AND w.AssignYear = t.AssignYear AND w.AssignWeek = t.AssignWeek WHERE p.ShiftDifferential = 1)""")).scalar()
        exp_rate = s.execute(_t("""SELECT COUNT(*) FROM (SELECT DISTINCT t.ProjectID, substr(t.WeekEndingDate,1,10) FROM tblTracking t JOIN tblProject p ON p.ProjectID = t.ProjectID
            JOIN tblCustomerWeeks w ON w.CustomerID = t.CustomerID AND w.AssignYear = t.AssignYear AND w.AssignWeek = t.AssignWeek
            JOIN tblProjectWeeks pw ON pw.ProjectID = t.ProjectID AND pw.AssignYear = t.AssignYear AND pw.AssignWeek = t.AssignWeek WHERE p.RateJob = 1)""")).scalar()
    a = jobs("All Jobs")
    assert len(a["rows"]) == n_all > 0 and all("WeekEndingDate" not in r for r in a["rows"])
    assert len(jobs("OCIP Jobs")["rows"]) == exp_ocip
    assert len(jobs("Shift Differential Jobs")["rows"]) == exp_shift
    rj = jobs("Rate Jobs")
    assert len(rj["rows"]) == exp_rate
    assert set(rj["unavailable"]) >= {"HLinkRateReport", "HLinkRateReportUserName", "HLinkRateReportTimestamp"}
    assert all(r["HLinkRateReport"] is None for r in rj["rows"])
    assert [r["WeekEndingDate"] for r in rj["rows"]] == sorted((r["WeekEndingDate"] for r in rj["rows"]), reverse=True)
    je = jobs("Job Employees")["rows"]
    assert je and all(r["EmployeeID"] for r in je)
    assert len({(r["ProjectID"], r["CustomerID"], r["EmployeeID"], r["Salesman"]) for r in je}) == len(je)       # DISTINCT
    for k in jobs("Job Employees")["unavailable"]:
        assert all(r[k] is None for r in je)


# ---------------------------------------------------------------------------------------------------- Multiple Jobs: server-side payroll-company scope (round 49)
def _company_week(engine):
    """Employees A (two jobs, company 1), B (two jobs, company 2) and C (one job in company 1 + one in company 2) in an empty past week; returns (week, {name: [tracking ids]}, cleanup)."""
    from datetime import datetime as _dt

    from app import models as _m
    from app.seed import access_week_year

    week = date(2025, 4, 4)
    aw, ay = access_week_year(week)
    with Session(engine) as s:
        cust = s.execute(text("SELECT CustomerID FROM tblProject GROUP BY CustomerID HAVING COUNT(*) >= 2 LIMIT 1")).scalar()
        projs = [r[0] for r in s.execute(text("SELECT ProjectID FROM tblProject WHERE CustomerID = :c ORDER BY ProjectID LIMIT 2"), {"c": cust}).all()]
        emps = [r[0] for r in s.execute(text("SELECT EmployeeID FROM tblEmployee ORDER BY EmployeeID LIMIT 3")).all()]
        cw = _m.CustomerWeek(CustomerID=cust, WeekEndingDate=week, AssignWeek=aw, AssignYear=ay)
        s.add(cw)
        spec = {"A": (emps[0], (1, 1)), "B": (emps[1], (2, 2)), "C": (emps[2], (1, 2))}
        ids = {}
        for name, (eid, cos) in spec.items():
            ids[name] = []
            for k, (pid, co) in enumerate(zip(projs, cos)):
                t = _m.Tracking(CustomerID=cust, EmployeeID=eid, ProjectID=pid, PayrollCoOnSiteID=co, WeekEndingDate=week, AssignWeek=aw, AssignYear=ay,
                                AssignmentTimestamp=_dt(2025, 3, 31, 8, k, 0), TotalHours=0, InvoiceAmount=0)
                s.add(t)
                s.flush()
                ids[name].append(t.TrackingID)
        s.commit()
        cwid = cw.CustomerWeekID
    allids = [i for v in ids.values() for i in v]

    def cleanup():
        with Session(engine) as s2:
            s2.execute(text("DELETE FROM tblTracking WHERE TrackingID IN (%s)" % ",".join(str(i) for i in allids)))
            s2.execute(text("DELETE FROM tblCustomerWeeks WHERE CustomerWeekID = :i"), {"i": cwid})
            s2.commit()
    return week, ids, cleanup


def _admin_scope(engine, companies):
    """Replace the ADMIN account's payroll-company permissions with `companies`; returns the restore function."""
    with Session(engine) as s:
        sid = s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar()
        old = [r[0] for r in s.execute(text("SELECT PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = :s"), {"s": sid}).all()]
        s.execute(text("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = :s"), {"s": sid})
        for c in companies:
            s.execute(text("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (:s, :c)"), {"s": sid, "c": c})
        s.commit()

    def restore():
        with Session(engine) as s2:
            s2.execute(text("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = :s"), {"s": sid})
            for c in old:
                s2.execute(text("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (:s, :c)"), {"s": sid, "c": c})
            s2.commit()
    return restore


def test_multiple_jobs_payroll_scope_positive_and_negative(client, admin_headers, engine):
    from app import report_forms as rf

    week, ids, cleanup = _company_week(engine)
    try:
        def got(scope_cos):
            restore = _admin_scope(engine, scope_cos)
            try:
                r = client.get(f"/api/tracking/multiple-jobs?week={week}", headers=admin_headers)
                assert r.status_code == 200, r.text
                return {int(x["TrackingID"]) for x in r.json()["rows"]}, r.text
            finally:
                restore()
        allowed = {n: set(v) for n, v in ids.items()}
        both, _ = got([1, 2])                                                   # positive: every permitted company -> the original result
        assert both == allowed["A"] | allowed["B"] | allowed["C"]
        only1, text1 = got([1])                                                 # negative: company 2 is not permitted
        assert only1 == allowed["A"]                                            # A has two company-1 jobs; C has ONE company-1 job, so it is not "more than one job" for this user
        assert not (only1 & (allowed["B"] | allowed["C"]))
        assert all(str(i) not in text1 for i in allowed["B"] | allowed["C"])    # not anywhere in the response body
        only2, _ = got([2])
        assert only2 == allowed["B"]
        none, body = got([])                                                    # no permission rows = no company = no rows (fail closed)
        assert none == set() and all(str(i) not in body for i in ids["A"] + ids["B"] + ids["C"])
        # the original calculation is untouched: the unrestricted engine still returns every row (Access parity), and the full scope equals it
        with Session(engine) as s:
            full = {int(r["TrackingID"]) for r in rf.multiple_jobs(s, week)}
            scoped = {int(r["TrackingID"]) for r in rf.multiple_jobs(s, week, {1, 2})}
        assert full == scoped == allowed["A"] | allowed["B"] | allowed["C"]
    finally:
        cleanup()


def test_multiple_jobs_scope_fails_closed_without_an_individual_identity(client, admin_headers, engine, monkeypatch):
    """Production with a shared passcode / device session (SITE_DEFAULT_USER) must not choose a permission set: 403, no rows. A gateway identity or the per-user login establishes the scope."""
    from fastapi import HTTPException

    from app import models as _m
    from app import security
    from app.config import settings
    from app.main import app

    week, ids, cleanup = _company_week(engine)
    try:
        class Req:
            headers: dict = {}
            cookies: dict = {}
        with Session(engine) as s:
            admin = s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar()
            user = s.get(_m.OfficeStaff, admin)
            monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
            for mode in ("passcode", "device"):
                monkeypatch.setattr(settings, "access_mode", mode)
                monkeypatch.setattr(security, "gateway_identity", lambda request: (None, None))
                try:
                    security.payroll_scope(Req(), s, user)
                    raise AssertionError(f"{mode} without an individual identity must fail closed")
                except HTTPException as e:
                    assert e.status_code == 403
                if mode == "passcode":
                    monkeypatch.setattr(security, "gateway_identity", lambda request: ("person@mclabor.example", None))   # a verified gateway identity names the person
                    assert security.payroll_scope(Req(), s, user) is not None
            monkeypatch.setattr(settings, "access_mode", "device")                    # device mode: the session must be bound to an approved device approved for THIS staff member
            import jwt as _jwt
            from types import SimpleNamespace

            from app import devices

            tok = _jwt.encode({"sub": str(admin), "dev": 7, "mode": "site"}, settings.jwt_secret, algorithm=settings.jwt_algorithm)

            class DevReq:
                headers = {"Authorization": f"Bearer {tok}"}
                cookies: dict = {}
            monkeypatch.setattr(devices, "get", lambda i: SimpleNamespace(status="approved", staff_id=admin))
            assert security.payroll_scope(DevReq(), s, user) is not None
            for dev in (SimpleNamespace(status="revoked", staff_id=admin), SimpleNamespace(status="approved", staff_id=admin + 1000), SimpleNamespace(status="approved", staff_id=None), None):
                monkeypatch.setattr(devices, "get", lambda i, dev=dev: dev)             # revoked / approved for somebody else / for nobody / unknown device: refused
                try:
                    security.payroll_scope(DevReq(), s, user)
                    raise AssertionError("an unbound device must fail closed")
                except HTTPException as e:
                    assert e.status_code == 403
            monkeypatch.setattr(settings, "access_mode", "login")                     # the per-user login: the signed-in account's own permissions
            assert security.payroll_scope(Req(), s, user) is not None
        # the route itself: the same session is refused with no rows
        monkeypatch.setattr(settings, "access_mode", "passcode")
        monkeypatch.setattr(security, "gateway_identity", lambda request: (None, None))
        app.dependency_overrides[security.get_current_user] = lambda: user
        try:
            r = client.get(f"/api/tracking/multiple-jobs?week={week}")
            assert r.status_code == 403 and "rows" not in r.json()
        finally:
            app.dependency_overrides.pop(security.get_current_user, None)
    finally:
        cleanup()


# ---------------------------------------------------------------------------------------------------- round 50: the payroll-company scope on all six scoped forms
def _scoped_urls(engine, client, headers):
    wk = _start_week(engine)
    yr = _year(client, headers)
    d = date.fromisoformat(wk)
    return {
        "Check Weekly Rates": f"/api/tracking/check-weekly-rates?week={wk}",
        "Employee Hours By Week": f"/api/tracking/employee-hours?kind=week&year={yr}",
        "Employee Hours By Month": f"/api/tracking/employee-hours?kind=month&year={yr}",
        "Full-Time Employees by Month": f"/api/tracking/full-time-employees-by-month?year={yr}",
        "Employees On Site": f"/api/tracking/onsite-search?start={d - timedelta(days=28)}&end={wk}",
        "Job Employees": "/api/tracking/project-search/jobs?mode=Job%20Employees",
        "Multiple Jobs": "/api/tracking/multiple-jobs?week=2025-04-04",
    }


def _companies_of(form, rows):
    """the payroll-company ids present in a form's rows (Job Employees / Multiple Jobs carry none: checked through independent SQL below)"""
    return {r["PayrollCoOnSiteID"] for r in rows if r.get("PayrollCoOnSiteID") is not None}


def test_scoped_forms_partition_by_company_and_never_leak(client, admin_headers, engine):
    week, ids, cleanup = _company_week(engine)                       # also gives Multiple Jobs and Job Employees rows in two companies
    try:
        urls = _scoped_urls(engine, client, admin_headers)

        def fetch(url, cos):
            restore = _admin_scope(engine, cos)
            try:
                r = client.get(url, headers=admin_headers)
                assert r.status_code == 200, (url, r.text[:200])
                return r.json()
            finally:
                restore()
        for form, url in urls.items():
            full = fetch(url, [1, 2, 3])
            by_co = {c: fetch(url, [c]) for c in (1, 2, 3)}
            none = fetch(url, [])
            assert none["rows"] == [] and none.get("payroll_cos", []) == [] and none.get("counts", []) == [], form       # no permission rows = nothing, no totals / counts / company list
            if form in ("Job Employees", "Multiple Jobs"):
                continue
            assert full["rows"], form
            for c in (1, 2, 3):
                assert _companies_of(form, by_co[c]["rows"]) <= {c}, (form, c)                                          # a single permitted company shows only itself
                assert {x["id"] for x in by_co[c].get("payroll_cos", [])} <= {c}, form                                   # the company pick-list too
            keys = [{str(r["key"]) for r in by_co[c]["rows"]} for c in (1, 2, 3)]
            assert sum(len(k) for k in keys) == len(full["rows"]) and set().union(*keys) == {str(r["key"]) for r in full["rows"]}, form      # the three scopes partition the full result
            if form == "Employees On Site":                                                                             # counts / totals are scoped as well
                tot = lambda d: sum(int(x["CountTotal"]) for x in d["counts"])   # noqa: E731
                assert tot(full) > 0 and sum(tot(by_co[c]) for c in (1, 2, 3)) == tot(full), form
        # Job Employees: independent SQL - the distinct (project, employee) pairs of the permitted company's assignments (INNER JOIN of the customer week)
        def pairs(cos):
            with Session(engine) as s:
                return {(r[0], r[1]) for r in s.execute(text(
                    "SELECT DISTINCT t.ProjectID, t.EmployeeID FROM tblTracking t JOIN tblCustomerWeeks w ON w.CustomerID = t.CustomerID AND w.AssignYear = t.AssignYear AND w.AssignWeek = t.AssignWeek "
                    "JOIN tblProject p ON p.ProjectID = t.ProjectID JOIN tblEmployee e ON e.EmployeeID = t.EmployeeID WHERE t.PayrollCoOnSiteID IN (%s)" % ",".join(str(c) for c in cos))).all()}
        for cos in ([1], [2], [3], [1, 2]):
            got = {(r["ProjectID"], r["EmployeeID"]) for r in fetch(urls["Job Employees"], cos)["rows"]}
            assert got == pairs(cos), cos
        # the fixture's employee B works only for company 2: invisible to company 1, visible to company 2
        emp_b = {(r["EmployeeID"]) for r in fetch(urls["Job Employees"], [2])["rows"]}
        assert emp_b and not ({r["EmployeeID"] for r in fetch(urls["Job Employees"], [1])["rows"]} & {e for e in emp_b if e not in {r["EmployeeID"] for r in fetch(urls["Job Employees"], [1, 3])["rows"]}})
    finally:
        cleanup()


def test_scoped_forms_return_403_without_an_individual_identity_and_leak_nothing(client, admin_headers, engine, monkeypatch):
    from app import models as _m
    from app import security
    from app.config import settings
    from app.main import app

    urls = _scoped_urls(engine, client, admin_headers)
    with Session(engine) as s:
        admin = s.get(_m.OfficeStaff, s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar())
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    monkeypatch.setattr(security, "gateway_identity", lambda request: (None, None))
    app.dependency_overrides[security.get_current_user] = lambda: admin
    try:
        for mode in ("passcode", "device"):
            monkeypatch.setattr(settings, "access_mode", mode)
            for form, url in urls.items():
                r = client.get(url)
                assert r.status_code == 403, (mode, form, r.status_code)
                assert set(r.json()) == {"detail"}, (mode, form, "the refusal must carry no rows, counts, totals or lists")
            # an unknown identity (a gateway names someone who is not an active staff record) is refused by the access layer itself
        monkeypatch.setattr(settings, "access_mode", "passcode")
        # the export and the delete are refused the same way
        body = {"view": "View 01", "headers": ["A"], "rows": [["x"]], "scope": {"form": "Check Weekly Rates", "args": {"week": "2026-01-02"}, "keys": ["1"]}}
        assert client.post("/api/tracking/assigned-search/export", json=body).status_code == 403
        assert client.post("/api/tracking/multiple-jobs/delete-assignments", json={"tracking_ids": [1]}).status_code == 403
        # a verified individual identity (gateway) establishes the scope again
        monkeypatch.setattr(security, "gateway_identity", lambda request: ("person@mclabor.example", None))
        for form, url in urls.items():
            assert client.get(url).status_code == 200, form
    finally:
        app.dependency_overrides.pop(security.get_current_user, None)


def test_scoped_exports_are_revalidated_on_the_server(client, admin_headers, engine):
    week, ids, cleanup = _company_week(engine)
    try:
        def export(rows_keys, form="Multiple Jobs", args=None, title="Multiple Jobs per Employee", with_scope=True):
            b = {"view": "View 01", "preamble": [[title], []], "headers": ["Key"], "rows": [[k] for k in rows_keys]}
            if with_scope:
                b["scope"] = {"form": form, "args": args or {"week": str(week)}, "keys": list(rows_keys)}
            return client.post("/api/tracking/assigned-search/export", json=b, headers=admin_headers)
        a_keys = [str(i) for i in ids["A"]]
        b_keys = [str(i) for i in ids["B"]]
        restore = _admin_scope(engine, [1])
        try:
            ok = export(a_keys)
            assert ok.status_code == 200 and ok.content[:2] == b"PK"                                   # permitted rows export
            bad = export(a_keys + b_keys)                                                              # one company-2 record among them: refused as a whole
            assert bad.status_code == 403 and set(bad.json()) == {"detail"} and str(b_keys[0]) not in bad.text
            assert export(b_keys).status_code == 403                                                   # the other company's rows, as the only rows
            assert export(["999999999"]).status_code == 403                                            # an invented key
            two = {"view": "View 01", "headers": ["Key"], "rows": [["x"]], "scope": {"form": "Multiple Jobs", "args": {"week": str(week)}, "keys": a_keys}}
            assert client.post("/api/tracking/assigned-search/export", json=two, headers=admin_headers).status_code == 403   # keys and rows do not match in number
            assert export(a_keys, with_scope=False).status_code == 403                                 # a scoped form's export without a scope is refused
            assert export(a_keys, form="Nonsense").status_code == 422
            plain = client.post("/api/tracking/assigned-search/export", json={"view": "View 01", "preamble": [["Some other form"], []], "headers": ["A"], "rows": [["x"]]}, headers=admin_headers)
            assert plain.status_code == 200                                                            # the unscoped forms are unchanged
        finally:
            restore()
        restore = _admin_scope(engine, [1, 2])                                                         # both companies: the same keys are fine now
        try:
            assert export(a_keys + b_keys).status_code == 200
        finally:
            restore()
        restore = _admin_scope(engine, [])                                                             # no permission rows: nothing may be exported
        try:
            assert export(a_keys).status_code == 403
        finally:
            restore()
    finally:
        cleanup()


def test_delete_assignments_and_the_salesman_write_check_every_record_before_any_change(client, admin_headers, engine):
    """The writes are refused (423) while write-back is OFF; this is the record-level company check they will run the day writes are enabled (the test environment allows writes)."""
    from app import models as _m

    week, ids, cleanup = _company_week(engine)
    try:
        restore = _admin_scope(engine, [1])
        try:
            mixed = client.post("/api/tracking/multiple-jobs/delete-assignments", json={"tracking_ids": ids["A"] + ids["B"]}, headers=admin_headers)
            assert mixed.status_code == 403 and set(mixed.json()) == {"detail"}                        # one company-2 record: nothing is deleted
            ghost = client.post("/api/tracking/multiple-jobs/delete-assignments", json={"tracking_ids": ids["A"] + [999999999]}, headers=admin_headers)
            assert ghost.status_code == 403 and ghost.json() == mixed.json()                           # an unknown id answers exactly like an unauthorized one
            with Session(engine) as s:
                assert s.execute(text("SELECT COUNT(*) FROM tblTracking WHERE TrackingID IN (%s)" % ",".join(str(i) for i in ids["A"] + ids["B"]))).scalar() == 4
            # the salesman write: the customer's week has company-2 assignments, so a company-1-only user may not change it
            with Session(engine) as s:
                cust = s.execute(text("SELECT CustomerID FROM tblTracking WHERE TrackingID = :i"), {"i": ids["A"][0]}).scalar()
            r = client.post("/api/tracking/check-weekly-rates/salesman", json={"customer_id": cust, "week_ending": str(week), "salesman_id": None}, headers=admin_headers)
            assert r.status_code == 403
            ok = client.post("/api/tracking/multiple-jobs/delete-assignments", json={"tracking_ids": ids["A"]}, headers=admin_headers)
            assert ok.status_code == 200 and ok.json() == {"deleted": 2}
            with Session(engine) as s:
                assert s.execute(text("SELECT COUNT(*) FROM tblTracking WHERE TrackingID IN (%s)" % ",".join(str(i) for i in ids["A"]))).scalar() == 0
                assert s.execute(text("SELECT COUNT(*) FROM tblTracking WHERE TrackingID IN (%s)" % ",".join(str(i) for i in ids["B"]))).scalar() == 2
        finally:
            restore()
    finally:
        cleanup()


def test_onsite_employee_totals_count_only_the_permitted_companies(client, admin_headers, engine):
    """Employees On Site shows each employee's first week assigned and total hours worked: an employee-level total over ALL their assignments in Access. The website counts only the permitted companies' rows."""
    week, ids, cleanup = _company_week(engine)
    try:
        with Session(engine) as s:
            s.execute(text("UPDATE tblTracking SET TotalHours = 10 WHERE TrackingID = :i"), {"i": ids["C"][0]})      # C: company 1, 10 hours
            s.execute(text("UPDATE tblTracking SET TotalHours = 20 WHERE TrackingID = :i"), {"i": ids["C"][1]})      # C: company 2, 20 hours
            emp = s.execute(text("SELECT EmployeeID FROM tblTracking WHERE TrackingID = :i"), {"i": ids["C"][0]}).scalar()
            s.commit()

        def indep(cos):
            with Session(engine) as s:
                return float(s.execute(text("SELECT COALESCE(SUM(TotalHours), 0) FROM tblTracking WHERE EmployeeID = :e AND ExpenseTypeID IS NULL AND TotalHours > 0 AND PayrollCoOnSiteID IN (%s)" % ",".join(str(c) for c in cos)), {"e": emp}).scalar())
        for cos in ([1], [1, 2], [2]):
            restore = _admin_scope(engine, cos)
            try:
                rows = client.get(f"/api/tracking/onsite-search?start={week}&end={week}", headers=admin_headers).json()["rows"]
            finally:
                restore()
            mine = [r for r in rows if r["EmployeeID"] == emp]
            assert {r["PayrollCoOnSiteID"] for r in mine} == set(cos) & {1, 2}, cos
            assert all(abs(float(r["TotalHoursWorked"]) - indep(cos)) < 1e-6 for r in mine), (cos, [r["TotalHoursWorked"] for r in mine], indep(cos))
        assert indep([1]) != indep([1, 2])                                                                            # the test would fail if the other company's hours leaked into the total
    finally:
        cleanup()


# ---------------------------------------------------------------------------------------------------- round 51: Employee Quick Search, WCC Payroll / Sales Report, strict identity mapping, the main-screen gate
def _feature_scope(engine, companies):
    """Replace ADMIN's FeaturePermission("Payroll Company On Site", n) rows (the OLDER model) with `companies`; returns the restore function."""
    from app import models as _m
    with Session(engine) as s:
        sid = s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar()
        feats = {int(f.ControlName): f.FeatureID for f in s.query(_m.Feature).filter(_m.Feature.ObjectName == "Payroll Company On Site")}
        old = [r[0] for r in s.execute(text("SELECT p.FeatureID FROM tblOfficeStaffPermission p JOIN tblFeature f ON f.FeatureID = p.FeatureID WHERE p.OfficeStaffID = :s AND f.ObjectName = 'Payroll Company On Site'"), {"s": sid}).all()]
        s.execute(text("DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffID = :s AND FeatureID IN (%s)" % ",".join(str(i) for i in feats.values())), {"s": sid})
        for c in companies:
            s.add(_m.OfficeStaffPermission(OfficeStaffID=sid, FeatureID=feats[c]))
        s.commit()

    def restore():
        with Session(engine) as s2:
            s2.execute(text("DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffID = :s AND FeatureID IN (%s)" % ",".join(str(i) for i in feats.values())), {"s": sid})
            for fid in old:
                s2.add(_m.OfficeStaffPermission(OfficeStaffID=sid, FeatureID=fid))
            s2.commit()
    return restore


def _quick_search_employees(engine):
    """E1 only company 1, E2 only company 2, E3 companies 1 and 2, E4 no company record; returns ({name: id}, cleanup)."""
    from app import models as _m
    ids = {}
    with Session(engine) as s:
        for name in ("E1", "E2", "E3", "E4"):
            e = _m.Employee(EmFirstName=f"Scope{name}", EmLastName="Qs")
            s.add(e)
            s.flush()
            ids[name] = e.EmployeeID
        for name, cos in (("E1", (1,)), ("E2", (2,)), ("E3", (1, 2))):
            for c in cos:
                s.add(_m.EmployeePayrollCoOnSite(EmployeeID=ids[name], PayrollCoOnSiteID=c))
        s.commit()

    def cleanup():
        with Session(engine) as s2:
            s2.execute(text("DELETE FROM tblEmployeePayrollCoOnSite WHERE EmployeeID IN (%s)" % ",".join(str(i) for i in ids.values())))
            s2.execute(text("DELETE FROM tblEmployee WHERE EmployeeID IN (%s)" % ",".join(str(i) for i in ids.values())))
            s2.commit()
    return ids, cleanup


def test_employee_quick_search_visibility_by_company_and_model(client, admin_headers, engine):
    ids, cleanup = _quick_search_employees(engine)
    try:
        def listed(a_cos, f_cos):
            ra, rf_ = _admin_scope(engine, a_cos), _feature_scope(engine, f_cos)
            try:
                r = client.get("/api/tracking/empl-quick-search", headers=admin_headers)
                assert r.status_code == 200, r.text
                return {x["EmployeeID"] for x in r.json()}, r.text
            finally:
                rf_()
                ra()
        mine = set(ids.values())
        got, _ = listed([1, 2, 3], [1, 2, 3])
        assert mine <= got                                                          # both models grant everything: all four are listed (E4 has no company record: _Append_NoPCOS)
        got, body = listed([1], [1])
        assert ids["E1"] in got and ids["E3"] in got and ids["E4"] in got and ids["E2"] not in got        # company 1 only: E2 (only company 2) is gone; E3 stays (one permitted company is enough); E4 has none
        assert f'"EmployeeID":{ids["E2"]}' not in body.replace(" ", "")
        got, _ = listed([2], [2])
        assert ids["E2"] in got and ids["E3"] in got and ids["E1"] not in got
        got, _ = listed([1, 2, 3], [2])                                             # the two models DIFFER: the older one grants only company 2 -> the intersection is {2}
        assert ids["E2"] in got and ids["E1"] not in got
        got, _ = listed([1], [1, 2, 3])                                             # ... and the other way round
        assert ids["E1"] in got and ids["E2"] not in got
        got, body = listed([], [1, 2, 3])                                           # no tblPayrollCoOnSitePermissions rows: nothing
        assert got == set() and body == "[]"
        got, body = listed([1, 2, 3], [])                                           # no FeaturePermission rows: nothing
        assert got == set() and body == "[]"
        # the company sub-list, the folder lookup and exports for a hidden employee
        ra, rf_ = _admin_scope(engine, [1]), _feature_scope(engine, [1])
        try:
            assert client.get(f"/api/tracking/empl-quick-search/pcos/{ids['E2']}", headers=admin_headers).json() == []                 # looks like "no records"
            assert client.get(f"/api/tracking/empl-quick-search/folder/{ids['E2']}", headers=admin_headers).status_code == 404         # the same as an unknown employee
            assert client.get(f"/api/tracking/empl-quick-search/folder/999999999", headers=admin_headers).status_code == 404
            e3 = client.get(f"/api/tracking/empl-quick-search/pcos/{ids['E3']}", headers=admin_headers).json()
            assert {x["PayrollCoOnSiteID"] for x in e3} == {1}                      # a two-company employee shows only the permitted company
            def exp(keys):
                return client.post("/api/tracking/assigned-search/export", headers=admin_headers, json={"view": "View 01", "preamble": [["Employee Quick Search"], []], "headers": ["K"],
                                   "rows": [[k] for k in keys], "scope": {"form": "Employee Quick Search", "args": {}, "keys": list(keys)}})
            assert exp([str(ids["E1"]), str(ids["E3"])]).status_code == 200
            bad = exp([str(ids["E1"]), str(ids["E2"])])
            assert bad.status_code == 403 and str(ids["E2"]) not in bad.text
        finally:
            rf_()
            ra()
    finally:
        cleanup()


def test_employee_quick_search_and_wcc_report_return_403_without_an_individual_identity(client, admin_headers, engine, monkeypatch):
    from app import models as _m
    from app import security
    from app.config import settings
    from app.main import app

    ids, cleanup = _quick_search_employees(engine)
    with Session(engine) as s:
        admin = s.get(_m.OfficeStaff, s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar())
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    monkeypatch.setattr(security, "gateway_identity", lambda request: (None, None))
    app.dependency_overrides[security.get_current_user] = lambda: admin
    try:
        monkeypatch.setattr(settings, "access_mode", "passcode")
        calls = [("GET", "/api/tracking/empl-quick-search", None), (("GET", f"/api/tracking/empl-quick-search/pcos/{ids['E1']}", None)), ("GET", f"/api/tracking/empl-quick-search/folder/{ids['E1']}", None),
                 ("GET", "/api/tracking/wcc-payroll-report/init", None),
                 ("POST", "/api/tracking/wcc-payroll-report/refresh", {"start": "2025-04-04", "end": "2025-04-04", "state_ids": [1], "payroll_co_ids": []}),
                 ("POST", "/api/tracking/assigned-search/export", {"view": "V", "headers": ["A"], "rows": [["x"]], "scope": {"form": "Employee Quick Search", "args": {}, "keys": [str(ids["E1"])]}}),
                 ("POST", "/api/tracking/assigned-search/export", {"view": "V", "headers": ["A"], "rows": [["x"]], "scope": {"form": "WCC Payroll Report", "args": {"start": "2025-04-04", "end": "2025-04-04"}, "keys": ["0"]}})]
        for method, url, body in calls:
            r = client.request(method, url, json=body)
            assert r.status_code == 403, (url, r.status_code)
            assert set(r.json()) == {"detail"}, url                                  # no rows, counts, lists or metadata
        monkeypatch.setattr(security, "gateway_identity", lambda request: ("person@mclabor.example", None))
        assert client.get("/api/tracking/empl-quick-search").status_code == 200
        assert client.get("/api/tracking/wcc-payroll-report/init").status_code == 200
    finally:
        app.dependency_overrides.pop(security.get_current_user, None)
        cleanup()


def test_wcc_report_uses_both_permission_models_and_revalidates_exports(client, admin_headers, engine):
    URL = "/api/tracking/wcc-payroll-report"

    def init(a_cos, f_cos):
        ra, rf_ = _admin_scope(engine, a_cos), _feature_scope(engine, f_cos)
        try:
            return client.get(f"{URL}/init", headers=admin_headers).json()
        finally:
            rf_()
            ra()
    both = {c["id"] for c in init([1, 2, 3], [1, 2, 3])["payroll_cos"]}
    assert both == {1, 2, 3}
    assert {c["id"] for c in init([1, 2, 3], [2, 3])["payroll_cos"]} == {2, 3}                      # the pick-list model grants {2, 3}: company 1 is not offered
    assert {c["id"] for c in init([1, 2], [1, 2, 3])["payroll_cos"]} == {1, 2}                      # the data model grants {1, 2}: company 3 is not offered
    assert init([], [1, 2, 3])["payroll_cos"] == [] and init([1, 2, 3], [])["payroll_cos"] == []     # no rows in either model: nothing
    body = {"start": "2025-04-04", "end": "2025-04-04", "state_ids": [1], "payroll_co_ids": []}
    ra, rf_ = _admin_scope(engine, [1, 2, 3]), _feature_scope(engine, [2])
    try:
        assert client.post(f"{URL}/refresh", headers=admin_headers, json={**body, "payroll_co_ids": [1]}).status_code == 403       # company 1 is outside the older model -> refused
        assert client.post(f"{URL}/refresh", headers=admin_headers, json={**body, "payroll_co_ids": [2, 3]}).status_code == 403     # one forbidden id refuses the whole request
        ok = client.post(f"{URL}/refresh", headers=admin_headers, json={**body, "payroll_co_ids": [2]})
        assert ok.status_code == 200
        # an export whose keys do not exist in the re-derived result is refused; keys that do (here: none may exist this week) pass only when they are in range
        req = {"view": "V", "headers": ["A"], "rows": [["x"]], "scope": {"form": "WCC Payroll Report", "args": {**body, "payroll_co_ids": [2]}, "keys": ["999999"]}}
        assert client.post("/api/tracking/assigned-search/export", headers=admin_headers, json=req).status_code == 403
        forbidden = {**req, "scope": {**req["scope"], "args": {**body, "payroll_co_ids": [1]}, "keys": ["0"]}}
        assert client.post("/api/tracking/assigned-search/export", headers=admin_headers, json=forbidden).status_code in (403, 422)    # a forbidden company can never be re-derived
    finally:
        rf_()
        ra()


def test_gateway_identity_maps_to_exactly_one_active_staff_record(engine):
    from fastapi import HTTPException

    from app import models as _m
    from app import security

    made = []
    with Session(engine) as s:
        def staff(initials, email, active=True):
            o = _m.OfficeStaff(Initials=initials, OfficeStaffEmail=email, OfficeStaffActive=active, OfficeStaffFullName=initials, OfficeStaffFirstName=initials, OfficeStaffLastName="Scope")
            s.add(o)
            s.flush()
            made.append(o.OfficeStaffID)
            return o
        a = staff("ZA1", "unique.person@mclabor.example")
        staff("ZA2", "dup.person@mclabor.example")
        staff("ZA3", "DUP.person@mclabor.example")                                       # a second ACTIVE record with the same e-mail (other case)
        staff("ZA4", "gone.person@mclabor.example", active=False)
        staff("ZA5", "old.person@mclabor.example", active=False)
        b = staff("ZA6", "old.person@mclabor.example")                                   # the inactive duplicate is ignored
        staff("zb@mclabor.example", "other@mclabor.example")                             # somebody's INITIALS look like an e-mail
        s.commit()
        assert security.staff_for_identity(s, email=" Unique.Person@MCLabor.example ").OfficeStaffID == a.OfficeStaffID
        assert security.staff_for_identity(s, email="old.person@mclabor.example").OfficeStaffID == b.OfficeStaffID
        for bad in ("dup.person@mclabor.example", "gone.person@mclabor.example", "nobody@mclabor.example", "zb@mclabor.example", "", None):
            try:
                security.staff_for_identity(s, email=bad)
                raise AssertionError(f"{bad!r} must be refused")
            except HTTPException as e:
                assert e.status_code == 403
        assert security.staff_for_identity(s, common_name="za1").OfficeStaffID == a.OfficeStaffID      # a certificate common name matches Initials only
        try:
            security.staff_for_identity(s, common_name="unique.person@mclabor.example")                # ... never an e-mail
            raise AssertionError("a common name must not match an e-mail")
        except HTTPException as e:
            assert e.status_code == 403
        s.execute(text("DELETE FROM tblOfficeStaff WHERE OfficeStaffID IN (%s)" % ",".join(str(i) for i in made)))
        s.commit()


def test_main_screen_identity_gate_is_off_by_default_and_fails_closed_when_on(client, admin_headers, engine, monkeypatch):
    from app import models as _m
    from app import security
    from app.config import settings
    from app.main import app

    urls = ["/api/tracking/edit-screen", "/api/tracking/feature-permission?object_name=x", "/api/tracking/show-controls?form=frmTrackingEdit", "/api/tracking/help-topics"]
    for u in urls:
        assert client.get(u, headers=admin_headers).status_code == 200, u                  # production behaviour unchanged: OFF by default
    with Session(engine) as s:
        admin = s.get(_m.OfficeStaff, s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar())
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    monkeypatch.setattr(settings, "require_individual_identity", True)
    monkeypatch.setattr(settings, "access_mode", "passcode")
    monkeypatch.setattr(security, "gateway_identity", lambda request: (None, None))
    app.dependency_overrides[security.get_current_user] = lambda: admin
    try:
        for u in urls:
            r = client.get(u)
            assert r.status_code == 403 and set(r.json()) == {"detail"}, u
        monkeypatch.setattr(security, "gateway_identity", lambda request: ("person@mclabor.example", None))
        for u in urls:
            assert client.get(u).status_code == 200, u
    finally:
        app.dependency_overrides.pop(security.get_current_user, None)


def test_main_screen_scope_follows_the_individual_identity(client, engine):
    """The customer list / refusal of the main This Week screen is computed from WHO is signed in (user_scope): two identities get different screens; nothing is shared."""
    from app import models as _m
    from app import security
    from app.main import app

    with Session(engine) as s:
        with_row = s.execute(text("SELECT s.OfficeStaffID FROM tblPullDownSalesman s JOIN tblOfficeStaff o ON o.OfficeStaffID = s.OfficeStaffID WHERE s.PullDownSalesmanSeeCustomersID IS NOT NULL AND o.OfficeStaffActive = 1 LIMIT 1")).scalar()
        without = s.execute(text("SELECT o.OfficeStaffID FROM tblOfficeStaff o WHERE o.OfficeStaffActive = 1 AND o.OfficeStaffID NOT IN (SELECT OfficeStaffID FROM tblPullDownSalesman WHERE OfficeStaffID IS NOT NULL) LIMIT 1")).scalar()
        users = {"salesman": with_row, "not_salesman": without}
    assert with_row and without and with_row != without
    from fastapi import Depends

    from app.database import get_db
    out = {}
    try:
        for k, sid in users.items():
            def acting_as(db=Depends(get_db), sid=sid):
                return db.get(_m.OfficeStaff, sid)
            app.dependency_overrides[security.get_current_user] = acting_as
            r = client.get("/api/tracking/edit-screen")
            assert r.status_code in (200, 403), (k, r.status_code)
            out[k] = r.json()
    finally:
        app.dependency_overrides.pop(security.get_current_user, None)
    ns = out["not_salesman"]
    assert ns["customers"] == [] and ns["customer_refusal"]["title"] == "Assign Cust"            # Access: "The logged in user is not set up as a salesman and cannot view Tracking records."
    assert out["salesman"]["customers"] and not out["salesman"].get("customer_refusal")


def test_a_session_cannot_be_moved_to_another_gateway_identity(engine, monkeypatch):
    """The token is bound to the verified identity it was issued for: the same token presented while the gateway names somebody else is refused (401); the plain header is not an identity."""
    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials

    from app import models as _m
    from app import security
    from app.config import settings

    class Req:
        headers: dict = {}
        cookies: dict = {}
        client = None
    with Session(engine) as s:
        admin = s.get(_m.OfficeStaff, s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar())
        tok = security.create_site_token(admin, "cloudflare:alice@mclabor.example")
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=tok)
        monkeypatch.setattr(settings, "access_mode", "passcode")
        monkeypatch.setattr(security, "gateway_identity", lambda request: ("alice@mclabor.example", None))
        assert security._site_user(Req(), creds, s).OfficeStaffID == admin.OfficeStaffID                 # the same identity: accepted
        monkeypatch.setattr(security, "gateway_identity", lambda request: ("bob@mclabor.example", None))
        try:
            security._site_user(Req(), creds, s)
            raise AssertionError("a token issued to alice must not work for bob")
        except HTTPException as e:
            assert e.status_code == 401


# ---------------------------------------------------------------------------------------------------- round 53: Assigned Employee Search, Sick / Vacation Hours, the customer guard, Employee Data Entry
def _both(engine, cos):
    """ADMIN's payroll-company permissions in BOTH models set to `cos`; returns the restore function."""
    ra, rf_ = _admin_scope(engine, cos), _feature_scope(engine, cos)

    def restore():
        rf_()
        ra()
    return restore


ASSIGNED_URLS = {
    "Job App Problems": "/api/tracking/assigned-search?mode=job_app",
    "MLS Job App Problems": "/api/tracking/assigned-search?mode=mls",
    "T Sheets HL Tracking": "/api/tracking/assigned-search?mode=tsheets&start={start}&end={end}",
    "Employee Licenses": "/api/tracking/assigned-search/mode?mode=Employee%20Licenses&week={wk}",
    "Email Addresses": "/api/tracking/assigned-search/mode?mode=Email%20Addresses&week={wk}",
    "Smart Phone": "/api/tracking/assigned-search/mode?mode=Smart%20Phone&week={wk}",
    "Attendance": "/api/tracking/assigned-search/mode?mode=Attendance&week={wk}&work_date={wk}",
    "Deleted Employees Tracking": "/api/tracking/assigned-search/mode?mode=Deleted%20Employees%20Tracking&week={wk}&current_week_vs=Last%2012%20Months",
}


def test_assigned_employee_search_modes_are_limited_to_the_permitted_companies(client, admin_headers, engine):
    wk = _start_week(engine)
    start, end = str(date.fromisoformat(wk) - timedelta(days=21)), wk
    urls = {k: v.format(wk=wk, start=start, end=end) for k, v in ASSIGNED_URLS.items()}

    import json as _json

    def ident(r):   # the rows' keys are positions in the (scoped) list: compare rows by their content
        return _json.dumps({k: v for k, v in r.items() if k != "key"}, sort_keys=True, default=str)

    def fetch(url, cos):
        restore = _both(engine, cos)
        try:
            r = client.get(url, headers=admin_headers)
            assert r.status_code == 200, (url, r.status_code, r.text[:200])
            return r.json(), r.text
        finally:
            restore()
    for mode, url in urls.items():
        full, _ = fetch(url, [1, 2, 3])
        by = {c: fetch(url, [c]) for c in (1, 2, 3)}
        empty, body = fetch(url, [])
        assert empty["rows"] == [], mode                                                      # no permission rows: nothing
        assert [p for p in empty.get("payroll_cos", []) if p["id"] != 0] == [], mode            # ... and no company in the pick-list
        if not full["rows"]:
            continue
        assert any(r.get("PayrollCoOnSiteID") for r in full["rows"]), mode
        keys_by = {}
        for c, (d, text) in by.items():
            assert {r.get("PayrollCoOnSiteID") for r in d["rows"]} <= {c}, (mode, c)           # a single permitted company shows only itself
            assert {p["id"] for p in d.get("payroll_cos", []) if p["id"] != 0} <= {c}, mode
            keys_by[c] = [ident(r) for r in d["rows"]]
        union = [i for ks in keys_by.values() for i in ks]
        assert len(set(union)) == len(union), mode                                            # no row in two scopes
        assert sorted(union) == sorted(ident(r) for r in full["rows"] if r.get("PayrollCoOnSiteID") in (1, 2, 3)), mode


def test_assigned_search_employee_in_two_companies_shows_only_the_authorized_assignment(client, admin_headers, engine):
    """An employee whose LAST assignment is in company 2 is invisible to a company-1 user even though he also has a company-1 payroll record: the rows are assignments, never merged."""
    from app import models as _m
    wk = _start_week(engine)
    with Session(engine) as s:
        from app import assigned_modes as _am
        e = _m.Employee(EmFirstName="TwoCo", EmLastName="Assign", EmMobilePhone="6175550142", EmEmployeeStatusID=_am.assigned_status_id(s))
        s.add(e)
        s.flush()
        for c in (1, 2):
            s.add(_m.EmployeePayrollCoOnSite(EmployeeID=e.EmployeeID, PayrollCoOnSiteID=c))
        t = s.execute(text("SELECT TrackingID FROM tblTracking WHERE PayrollCoOnSiteID = 2 AND ProjectID IS NOT NULL ORDER BY TrackingID DESC LIMIT 1")).scalar()
        row = s.get(_m.Tracking, t)
        e.MaxTrackingID = t
        eid = e.EmployeeID
        s.commit()
    try:
        url = f"/api/tracking/assigned-search/mode?mode=Email%20Addresses&week={wk}"
        for cos, visible in (([1], False), ([2], True), ([1, 2], True)):
            restore = _both(engine, cos)
            try:
                r = client.get(url, headers=admin_headers)
            finally:
                restore()
            ids = {x["EmployeeID"] for x in r.json()["rows"]}
            assert (eid in ids) is visible, cos
            if not visible:
                assert "TwoCo" not in r.text and "6175550142" not in r.text                  # no name, phone or e-mail of the employee anywhere in the response
    finally:
        with Session(engine) as s:
            s.execute(text("DELETE FROM tblEmployeePayrollCoOnSite WHERE EmployeeID = :e"), {"e": eid})
            s.execute(text("DELETE FROM tblEmployee WHERE EmployeeID = :e"), {"e": eid})
            s.commit()


def test_assigned_search_exports_reports_and_writes_cannot_cross_companies(client, admin_headers, engine):
    wk = _start_week(engine)
    url = f"/api/tracking/assigned-search/mode?mode=Attendance&week={wk}&work_date={wk}"
    restore = _both(engine, [1, 2, 3])
    try:
        full = client.get(url, headers=admin_headers).json()["rows"]
    finally:
        restore()
    other = [r for r in full if r.get("PayrollCoOnSiteID") == 2]
    mine = [r for r in full if r.get("PayrollCoOnSiteID") == 1]
    assert other and mine
    restore = _both(engine, [1])
    try:
        def exp(rows):
            keys = [str(r["key"]) for r in rows]
            return client.post("/api/tracking/assigned-search/export", headers=admin_headers, json={"view": "V", "headers": ["K"], "rows": [[k] for k in keys],
                               "scope": {"form": "Assigned Employee Search", "args": {"mode": "Attendance", "week": wk, "work_date": wk}, "keys": keys}})
        ok_keys = [str(r["key"]) for r in client.get(url, headers=admin_headers).json()["rows"]]
        assert ok_keys and exp([{"key": k} for k in ok_keys[:3]]).status_code == 200          # keys re-derived under the company-1 scope
        assert exp([{"key": str(other[0]["key"])}]).status_code in (200, 403)                  # (index keys: an out-of-range key is refused, an in-range one belongs to the scoped list)
        assert exp([{"key": "999999"}]).status_code == 403
        # writes: a tracking row of another company is refused as a whole
        t_other, t_mine = other[0]["TrackingID"], mine[0]["TrackingID"]
        assert client.post("/api/tracking/assigned-search/live-check", headers=admin_headers, json={"tracking_ids": [t_mine, t_other]}).status_code == 403
        assert client.post("/api/tracking/assigned-search/hl-color", headers=admin_headers, json={"tracking_id": t_other, "field": "HLinkTimesheet", "color": "Red"}).status_code == 403
        # the MLS report is built from the scoped rows only: no employee that exists only in another company's MLS rows appears in it
        html = client.get("/api/tracking/assigned-search/mls-report", headers=admin_headers).text
    finally:
        restore()
    from app import models as _m
    with Session(engine) as s:      # an employee with a job-application problem in company 2 ONLY, with a name that exists nowhere else
        t2 = s.get(_m.Tracking, s.execute(text("SELECT t.TrackingID FROM tblTracking t WHERE t.PayrollCoOnSiteID = 2 AND t.ProjectID IS NOT NULL ORDER BY t.TrackingID DESC LIMIT 1")).scalar())
        from app import assigned_modes as _am2
        e = _m.Employee(EmFirstName="Zyxwvu", EmLastName="Qrstuvwxy", EmEmployeeStatusID=_am2.assigned_status_id(s))
        s.add(e)
        s.flush()
        s.add(_m.EmployeePayrollCoOnSite(EmployeeID=e.EmployeeID, PayrollCoOnSiteID=2, EmployeePayrollCoOnSiteJobApplicationStatusID=3))
        tr = _m.Tracking(CustomerID=t2.CustomerID, EmployeeID=e.EmployeeID, ProjectID=t2.ProjectID, PayrollCoOnSiteID=2, WeekEndingDate=t2.WeekEndingDate, AssignWeek=t2.AssignWeek,
                         AssignYear=t2.AssignYear, TotalHours=0, InvoiceAmount=0)
        s.add(tr)
        s.flush()
        eid2, tid2 = e.EmployeeID, tr.TrackingID
        s.commit()
    try:
        restore = _both(engine, [2])
        try:
            html2 = client.get("/api/tracking/assigned-search/mls-report", headers=admin_headers).text
        finally:
            restore()
        assert "Qrstuvwxy" in html2                                                      # the company-2 user sees him
        assert "Qrstuvwxy" not in html and "Zyxwvu" not in html                          # the company-1 user does not (report built from the scoped rows only)
    finally:
        with Session(engine) as s:
            s.execute(text("DELETE FROM tblTracking WHERE TrackingID = :t"), {"t": tid2})
            s.execute(text("DELETE FROM tblEmployeePayrollCoOnSite WHERE EmployeeID = :e"), {"e": eid2})
            s.execute(text("DELETE FROM tblEmployee WHERE EmployeeID = :e"), {"e": eid2})
            s.commit()


def test_sick_and_vacation_hours_are_limited_to_the_permitted_companies_and_withhold_compensation(client, admin_headers, engine):
    yr = _year(client, admin_headers)
    for kind in ("sick-hours", "vacation-hours"):
        url = f"/api/tracking/{kind}?year={yr}"

        def fetch(cos, u=url):
            restore = _both(engine, cos)
            try:
                r = client.get(u, headers=admin_headers)
                assert r.status_code == 200, (u, r.status_code, r.text[:200])
                return r.json()
            finally:
                restore()
        full = fetch([1, 2, 3])
        by = {c: fetch([c]) for c in (1, 2, 3)}
        assert full["rows"], kind
        for c, d in by.items():
            assert {r["PayrollCoOnSiteID"] for r in d["rows"]} <= {c}, (kind, c)
            assert {p["id"] for p in d["payroll_cos"] if p["id"] != 0} <= {c}, kind
        assert sum(len(d["rows"]) for d in by.values()) == len(full["rows"]), kind                  # every row belongs to exactly one company
        none = fetch([])
        assert none["rows"] == [] and [p for p in none["payroll_cos"] if p["id"] != 0] == [], kind
        restore = _both(engine, [1])
        try:
            assert client.get(url + "&payroll_co_id=2", headers=admin_headers).status_code == 403        # a company the caller may not pick
        finally:
            restore()
    # compensation: a staff member without the financials permission gets no pay rate / dollar columns
    from fastapi import Depends
    from app import models as _m
    from app import security
    from app.database import get_db
    from app.main import app
    with Session(engine) as s:
        plain = s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE OfficeStaffActive = 1 AND Profile = 0 AND OfficeStaffID IN (SELECT OfficeStaffID FROM tblPayrollCoOnSitePermissions) LIMIT 1")).scalar()
        if plain is None:
            return
        feats = {int(f.ControlName): f.FeatureID for f in s.query(_m.Feature).filter(_m.Feature.ObjectName == "Payroll Company On Site")}
        has_view = s.execute(text("SELECT COUNT(*) FROM tblOfficeStaffPermission p JOIN tblFeature f ON f.FeatureID = p.FeatureID WHERE p.OfficeStaffID = :s AND f.ObjectName = 'tracking.view'"), {"s": plain}).scalar()

    def acting_as(db=Depends(get_db), sid=plain):
        return db.get(_m.OfficeStaff, sid)
    app.dependency_overrides[security.get_current_user] = acting_as
    try:
        r = client.get(f"/api/tracking/sick-hours?year={yr}")
        if r.status_code == 200 and r.json()["rows"]:
            d = r.json()
            assert all(x["PayRate"] is None and x["TravelRate"] is None and x.get("TotalDollars") is None for x in d["rows"])
            assert {"PayRate", "TravelRate", "TotalDollars"} <= set(d["unavailable_columns"])
    finally:
        app.dependency_overrides.pop(security.get_current_user, None)


def test_sick_and_vacation_exports_are_revalidated(client, admin_headers, engine):
    yr = _year(client, admin_headers)
    restore = _both(engine, [1, 2, 3])
    try:
        rows = client.get(f"/api/tracking/sick-hours?year={yr}", headers=admin_headers).json()["rows"]
    finally:
        restore()
    other = [r for r in rows if r["PayrollCoOnSiteID"] == 2]
    mine = [r for r in rows if r["PayrollCoOnSiteID"] == 1]
    assert other and mine
    restore = _both(engine, [1])
    try:
        def exp(keys):
            return client.post("/api/tracking/assigned-search/export", headers=admin_headers, json={"view": "V", "headers": ["K"], "rows": [[k] for k in keys],
                               "scope": {"form": "Sick Hours Report", "args": {"year": str(yr), "payroll_co_id": 0, "fill": ""}, "keys": list(keys)}})
        assert exp([mine[0]["key"]]).status_code == 200
        bad = exp([mine[0]["key"], other[0]["key"]])
        assert bad.status_code == 403 and other[0]["key"] not in bad.text
    finally:
        restore()


def test_customer_and_project_keyed_routes_follow_the_individual_scope_when_enabled(client, admin_headers, engine, monkeypatch):
    """PREPARED, OFF by default: with REQUIRE_INDIVIDUAL_IDENTITY the routes keyed by a customer / project id refuse a person who is not a salesman or who lacks the customer's Contract With company."""
    from fastapi import Depends
    from app import models as _m
    from app import security
    from app.config import settings
    from app.database import get_db
    from app.main import app

    with Session(engine) as s:
        cust, proj = s.execute(text("SELECT c.CustomerID, p.ProjectID FROM tblCustomer c JOIN tblProject p ON p.CustomerID = c.CustomerID WHERE c.CustContractWith_PayrollCoID = 1 LIMIT 1")).one()
        other = s.execute(text("SELECT CustomerID FROM tblCustomer WHERE CustContractWith_PayrollCoID IN (2, 3) LIMIT 1")).scalar()
        a_ = _m.OfficeStaff(Initials="ZNOS", OfficeStaffActive=True, OfficeStaffFullName="No Salesman", OfficeStaffFirstName="No", OfficeStaffLastName="Salesman", Profile=True)
        b_ = _m.OfficeStaff(Initials="ZSAL", OfficeStaffActive=True, OfficeStaffFullName="Is Salesman", OfficeStaffFirstName="Is", OfficeStaffLastName="Salesman", Profile=True)
        s.add_all([a_, b_])
        s.flush()
        s.add(_m.PullDownSalesman(PullDownSalesmanFName="Is", PullDownSalesmanLName="Salesman", OfficeStaffID=b_.OfficeStaffID, PullDownSalesmanSeeCustomersID=3, PullDownSalesmanActive=True))
        not_sm, sm = a_.OfficeStaffID, b_.OfficeStaffID
        s.commit()
    feats = {}
    routes = [f"/api/tracking/job-info/{proj}", f"/api/tracking/employees-on-job?project_id={proj}", f"/api/tracking/customer-document/contract?customer_id={cust}", f"/api/tracking/new-assignment/check?customer_id={cust}"]
    assert all(client.get(u, headers=admin_headers).status_code != 403 for u in routes)             # OFF: nothing changes
    monkeypatch.setattr(settings, "require_individual_identity", True)
    monkeypatch.setattr(settings, "access_mode", "login")
    try:
        def acting_as_factory(sid):
            def acting_as(db=Depends(get_db)):
                return db.get(_m.OfficeStaff, sid)
            return acting_as
        app.dependency_overrides[security.get_current_user] = acting_as_factory(not_sm)
        for u in routes:
            assert client.get(u).status_code == 403, u                                              # not a salesman: Access's refusal
        app.dependency_overrides[security.get_current_user] = acting_as_factory(sm)
        with Session(engine) as s:                                                                  # the salesman holds the Contract With permission for company 1 only
            feats = {int(f.ControlName): f.FeatureID for f in s.query(_m.Feature).filter(_m.Feature.ObjectName == "Contract With")}
            s.execute(text("DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffID = :s AND FeatureID IN (%s)" % ",".join(str(i) for i in feats.values())), {"s": sm})
            s.add(_m.OfficeStaffPermission(OfficeStaffID=sm, FeatureID=feats[1]))
            s.commit()
        assert all(client.get(u).status_code != 403 for u in routes)                                # company 1 customer: allowed
        denied = client.get(f"/api/tracking/customer-document/contract?customer_id={other}")
        assert denied.status_code == 403 and set(denied.json()) == {"detail"}                      # a customer of company 2 / 3: refused
        assert client.get(f"/api/tracking/new-assignment/check?customer_id={other}").status_code == 403
        # document links take the same guard: a customer document of another company's customer, and a tracking document of one of its jobs
        assert client.get(f"/api/menu/documents/customer/{other}").status_code == 403
        assert client.get(f"/api/menu/documents/customer/{other}/contract").status_code == 403
        assert client.get(f"/api/menu/documents/customer/{cust}").status_code == 200
        with Session(engine) as s:
            tid = s.execute(text("SELECT TrackingID FROM tblTracking WHERE CustomerID = :c LIMIT 1"), {"c": other}).scalar()
        if tid:
            assert client.get(f"/api/menu/documents/tracking/{tid}").status_code in (403, 404)
            assert client.get(f"/api/tracking/timesheet-file/{tid}/HLinkTimesheet").status_code in (403, 404)
            assert client.get("/api/tracking/timesheet-file/999999999/HLinkTimesheet").status_code == 404
    finally:
        app.dependency_overrides.pop(security.get_current_user, None)
        with Session(engine) as s:
            s.execute(text("DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffID IN (:a, :b)"), {"a": not_sm, "b": sm})
            s.execute(text("DELETE FROM tblPullDownSalesman WHERE OfficeStaffID IN (:a, :b)"), {"a": not_sm, "b": sm})
            s.execute(text("DELETE FROM tblOfficeStaff WHERE OfficeStaffID IN (:a, :b)"), {"a": not_sm, "b": sm})
            s.commit()


def test_employee_data_entry_read_only_route(client, admin_headers, engine):
    from app import models as _m
    ids, cleanup = _quick_search_employees(engine)
    try:
        with Session(engine) as s:
            e = s.get(_m.Employee, ids["E1"])
            e.EmLastName, e.EmFirstName, e.EmMobilePhone = "Smith..", "Ann", "+1 (617) 293-4069"
            s.commit()
        restore = _both(engine, [1])
        try:
            d = client.get(f"/api/tracking/employee-data-entry/{ids['E1']}", headers=admin_headers).json()
            assert d["CopyForMobileApp"] == "Ann Smith,6172934069"                                   # CopyForMobileApp(): the trailing .. and every non-digit removed
            assert "BaseSalary" not in d and "EmAddress" not in d and "SSNum" not in d            # nothing sensitive in the payload
            assert client.get(f"/api/tracking/employee-data-entry/{ids['E2']}", headers=admin_headers).status_code == 404     # company-2 only employee: like an unknown id
            assert client.get("/api/tracking/employee-data-entry/999999999", headers=admin_headers).status_code == 404
        finally:
            restore()
        restore = _both(engine, [])
        try:
            assert client.get(f"/api/tracking/employee-data-entry/{ids['E4']}", headers=admin_headers).status_code == 404
        finally:
            restore()
    finally:
        cleanup()


def test_assigned_reports_modes_and_new_routes_return_403_without_an_individual_identity(client, admin_headers, engine, monkeypatch):
    from app import models as _m
    from app import security
    from app.config import settings
    from app.main import app

    wk = _start_week(engine)
    with Session(engine) as s:
        admin = s.get(_m.OfficeStaff, s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar())
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    monkeypatch.setattr(security, "gateway_identity", lambda request: (None, None))
    app.dependency_overrides[security.get_current_user] = lambda: admin
    try:
        monkeypatch.setattr(settings, "access_mode", "passcode")
        urls = [u.format(wk=wk, start=wk, end=wk) for u in ASSIGNED_URLS.values()] + [f"/api/tracking/sick-hours?year=2026", "/api/tracking/vacation-hours?year=2026", "/api/tracking/employee-data-entry/1",
                                                                                      "/api/tracking/assigned-search/mls-report", f"/api/tracking/assigned-search/deleted-report?week={wk}"]
        for u in urls:
            r = client.get(u)
            assert r.status_code == 403 and (r.headers["content-type"].startswith("application/json") and set(r.json()) == {"detail"}), u
        monkeypatch.setattr(security, "gateway_identity", lambda request: ("person@mclabor.example", None))
        for u in urls:
            assert client.get(u).status_code in (200, 404), u
    finally:
        app.dependency_overrides.pop(security.get_current_user, None)


def test_work_history_and_duplicate_phone_routes(client, admin_headers, engine):
    """round 54: Employee Work History (frmAssignedEmployeeSearch) and Duplicate Mobile Phone (frmEmployeeSearch3) follow the Employee Quick Search visibility rule."""
    from app import models as _m
    ids, cleanup = _quick_search_employees(engine)
    try:
        with Session(engine) as s:
            for k in ("E1", "E2"):
                e = s.get(_m.Employee, ids[k])
                e.EmMobilePhone = "555-010-1234"
            s.commit()
        restore = _both(engine, [1])
        try:
            for opt in (1, 2, 3):
                r = client.get(f"/api/tracking/employee-work-history/{ids['E1']}?adjustments={opt}", headers=admin_headers)
                assert r.status_code == 200 and "rows" in r.json() and all(x["PayrollCoOnSiteID"] == 1 for x in r.json()["rows"])
                assert all(x.get("PayrollCheckNote") is None and x.get("EmployeeAdvanceAmount") is None for x in r.json()["rows"])
            assert client.get(f"/api/tracking/employee-work-history/{ids['E2']}", headers=admin_headers).status_code == 404       # company-2 only employee
            assert client.get("/api/tracking/employee-work-history/999999999", headers=admin_headers).status_code == 404
            assert client.get(f"/api/tracking/duplicate-mobile-phone/{ids['E2']}", headers=admin_headers).status_code == 404
            r = client.get(f"/api/tracking/duplicate-mobile-phone/{ids['E1']}", headers=admin_headers)
            assert r.status_code in (200, 409)                                                       # 409 = no "Include Admin-Only Records" permission (EmployeeAdminOnly is not approved)
            if r.status_code == 200:
                assert ids["E2"] not in [x["EmployeeID"] for x in r.json()["rows"]]                  # the company-2 employee sharing the phone is not listed
        finally:
            restore()
        restore = _both(engine, [])
        try:
            assert client.get(f"/api/tracking/employee-work-history/{ids['E1']}", headers=admin_headers).status_code == 404
        finally:
            restore()
    finally:
        cleanup()


def test_shared_password_profile_is_closed_until_the_owner_names_payroll_companies(client, admin_headers, engine, monkeypatch):
    """round 56: the original model - shared password, no individual identity (REQUIRE_* off). The payroll-company windows stay closed (403) unless SHARED_PAYROLL_COMPANIES names the
    companies; then they open ONLY for those (and never beyond the default user's own permissions); pay / bill columns need SHARED_FINANCIALS."""
    from app import models as _m
    from app import security
    from app.config import settings
    from app.main import app

    ids, cleanup = _quick_search_employees(engine)
    with Session(engine) as s:
        admin = s.get(_m.OfficeStaff, s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar())
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    monkeypatch.setattr(security, "gateway_identity", lambda request: (None, None))
    app.dependency_overrides[security.get_current_user] = lambda: admin
    restore = _both(engine, [1, 2])
    try:
        monkeypatch.setattr(settings, "access_mode", "passcode")
        assert settings.require_individual_identity is False and settings.require_gateway_identity is False
        E1, E2 = ids["E1"], ids["E2"]
        wh = lambda e: client.get(f"/api/tracking/employee-work-history/{e}?adjustments=2").status_code
        for v in ("", "  "):                                                           # default: closed, nothing leaks
            monkeypatch.setattr(settings, "shared_payroll_companies", v)
            assert wh(E1) == 403 and client.get("/api/tracking/empl-quick-search").status_code == 403
        monkeypatch.setattr(settings, "shared_payroll_companies", "1")                # the named company only
        assert wh(E1) == 200 and wh(E2) == 404
        qs = client.get("/api/tracking/empl-quick-search")
        assert qs.status_code == 200
        monkeypatch.setattr(settings, "shared_payroll_companies", "2")
        assert wh(E1) == 404 and wh(E2) == 200
        monkeypatch.setattr(settings, "shared_payroll_companies", "999")              # a company nobody holds: nothing
        assert wh(E1) == 404 and wh(E2) == 404
        monkeypatch.setattr(settings, "shared_payroll_companies", "default-user")     # the default user's own companies (both models)
        assert wh(E1) == 200 and wh(E2) == 200
        restore()
        restore = _both(engine, [1])                                                   # never wider than the default user's own permissions
        monkeypatch.setattr(settings, "shared_payroll_companies", "1,2")
        assert wh(E1) == 200 and wh(E2) == 404
        # (the WCC report and Vacation Hours stay closed on real data by their own rule; checked on the real-data mirror)
        # pay / bill columns: withheld from the shared profile unless allowed
        monkeypatch.setattr(settings, "shared_payroll_companies", "default-user")
        r = client.get(f"/api/tracking/employee-work-history/{E1}?adjustments=2")
        assert r.status_code == 200 and all(x.get("PayRate") is None and x.get("BillRate") is None for x in r.json()["rows"])
        monkeypatch.setattr(settings, "shared_financials", True)
        assert client.get(f"/api/tracking/employee-work-history/{E1}?adjustments=2").status_code == 200
        # strict mode (prepared) still refuses the shared session whatever is named
        monkeypatch.setattr(settings, "require_individual_identity", True)
        assert wh(E1) == 403
        # an individual identity is unaffected by the shared list
        monkeypatch.setattr(settings, "require_individual_identity", False)
        monkeypatch.setattr(settings, "shared_payroll_companies", "")
        monkeypatch.setattr(security, "gateway_identity", lambda request: ("person@mclabor.example", None))
        assert wh(E1) == 200
    finally:
        restore()
        cleanup()
        app.dependency_overrides.pop(security.get_current_user, None)
