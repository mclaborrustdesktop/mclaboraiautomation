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
                monkeypatch.setattr(security, "gateway_identity", lambda request: ("person@mclabor.example", None))   # a verified gateway identity names the person
                assert security.payroll_scope(Req(), s, user) is not None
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
