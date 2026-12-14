"""Round 35: frmSickHoursSearch and frmIAndTSearch over the website data; expectations from plain SQL (independent of app/search_forms.py)."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app import search_forms as sf


def _ensure_hours_usage(engine, year=None):
    """The shared test database may have been seeded before the round-36 usage data existed: add deterministic usage rows (isolated test data) when none are there."""
    with Session(engine) as s:
        if not s.execute(text("SELECT COUNT(*) FROM tblEmployeeSickHours")).scalar():
            pairs = s.execute(text("SELECT DISTINCT EmployeeID, PayrollCoOnSiteID, AssignYear FROM tblTracking WHERE EmployeeID IS NOT NULL AND PayrollCoOnSiteID IS NOT NULL ORDER BY 1, 2, 3 LIMIT 60")).all()
            for i, (e, p, y) in enumerate(pairs):
                s.execute(text("INSERT INTO tblEmployeeSickHours (EmployeeID, EmployeeSickHoursPayrollCoOnSiteID, EmployeeSickHoursAssignYear, EmployeeSickHoursQuantity, EmployeeSickHoursZeroOut) "
                               "VALUES (:e, :p, :y, :q, :z)"), {"e": e, "p": p, "y": y, "q": 8.0, "z": 1 if i % 7 == 0 else 0})
        if year is not None and not s.execute(text("SELECT COUNT(*) FROM tblEmployeeSickHours WHERE EmployeeSickHoursAssignYear = :y"), {"y": year}).scalar():
            for i, (e, p) in enumerate(s.execute(text("SELECT DISTINCT EmployeeID, PayrollCoOnSiteID FROM tblTracking WHERE AssignYear = :y AND EmployeeID IS NOT NULL AND PayrollCoOnSiteID IS NOT NULL "
                                                      "ORDER BY 1, 2 LIMIT 40"), {"y": year}).all()):
                s.execute(text("INSERT INTO tblEmployeeSickHours (EmployeeID, EmployeeSickHoursPayrollCoOnSiteID, EmployeeSickHoursAssignYear, EmployeeSickHoursQuantity, EmployeeSickHoursZeroOut) "
                               "VALUES (:e, :p, :y, 8.0, :z)"), {"e": e, "p": p, "y": year, "z": 1 if i % 5 == 0 else 0})
        if not s.execute(text("SELECT COUNT(*) FROM tblEmployee WHERE VacationHoursStartDate IS NOT NULL")).scalar():
            ids = [r[0] for r in s.execute(text("SELECT EmployeeID FROM tblEmployee ORDER BY EmployeeID LIMIT 40")).all()]
            for i, e in enumerate(ids):
                s.execute(text("UPDATE tblEmployee SET VacationHoursStartDate = '2026-01-01', VacationHours = 40, VacationHoursBlock = :b WHERE EmployeeID = :e"), {"b": 25 + 5 * (i % 3), "e": e})
        if not s.execute(text("SELECT COUNT(*) FROM tblEmployeeVacationHours")).scalar():
            for e, p in s.execute(text("SELECT DISTINCT EmployeeID, PayrollCoOnSiteID FROM tblTracking WHERE EmployeeID IN (SELECT EmployeeID FROM tblEmployee WHERE VacationHoursStartDate IS NOT NULL) "
                                       "AND PayrollCoOnSiteID IS NOT NULL LIMIT 30")).all():
                s.execute(text("INSERT INTO tblEmployeeVacationHours (EmployeeID, EmployeeVacationHoursPayrollCoOnSiteID, EmployeeVacationHoursQuantity, EmployeeVacationHoursDate) "
                               "VALUES (:e, :p, 16, '2026-03-10 00:00:00')"), {"e": e, "p": p})
        s.commit()


def test_sick_hours_sums_and_earned_hours_follow_the_access_queries(client, admin_headers, engine):
    j = client.get("/api/tracking/sick-hours?year=*", headers=admin_headers).json()
    with Session(engine) as s:
        exp = s.execute(text("SELECT EmployeeID, PayrollCoOnSiteID, AssignYear, SUM(TotalHours), SUM(RegularHours), SUM(OvertimeHours) FROM tblTracking "
                             "WHERE WeekEndingDate >= '2015-07-01' AND ExpenseTypeID IS NULL GROUP BY EmployeeID, PayrollCoOnSiteID, AssignYear")).all()
    got = {(r["EmployeeID"], r["PayrollCoOnSiteID"], r["AssignYear"]): r for r in j["rows"]}
    assert j["rows"] and 0 < len(got) <= len(exp)
    for eid, pid, ay, tot, reg, ot in exp:
        r = got.get((eid, pid, ay))
        if r is None:      # dropped only by the INNER JOINs (no employee / payroll company record)
            continue
        assert abs(r["TotalHoursToDate"] - float(tot or 0)) < 1e-6 and abs(r["RegularHoursToDate"] - float(reg or 0)) < 1e-6 and abs(r["OvertimeHoursToDate"] - float(ot or 0)) < 1e-6
        assert r["SickHoursEarned"] == int(float(reg or 0) * (1 / 30))                  # Int(Regular * (1 / 30))
    # isolated test data maps the usage table; on real data it is not mapped (test_this_week_round16 checks config.UNAUTHORIZED_TABLES) and the columns are None
    assert j["unavailable_columns"] == [] and all(r["SickHoursUsed"] is not None for r in j["rows"])
    # restricted fields are never part of the answer
    assert all("EmAddress" not in r and "EmDOB" not in r for r in j["rows"])


def test_sick_hours_year_filter_and_fill_filters(client, admin_headers, engine):
    base = client.get("/api/tracking/sick-hours?year=*", headers=admin_headers).json()
    years = sorted({r["AssignYear"] for r in base["rows"]})
    assert [y["label"] for y in base["years"]][0] == "<ALL>" and len(years) >= 1
    y = years[0]
    one = client.get(f"/api/tracking/sick-hours?year={y}", headers=admin_headers).json()["rows"]
    assert one and all(r["AssignYear"] == y for r in one) and len(one) <= len(base["rows"])
    # Days Worked: weeks with hours on how many days, summed by year
    d = client.get(f"/api/tracking/sick-hours?year={y}&fill=Days%20Worked", headers=admin_headers).json()["rows"]
    with Session(engine) as s:
        wk = s.execute(text("SELECT EmployeeID, PayrollCoOnSiteID, AssignWeek, SUM(COALESCE(SatHours,0)), SUM(COALESCE(SunHours,0)), SUM(COALESCE(MonHours,0)), SUM(COALESCE(TueHours,0)), "
                            "SUM(COALESCE(WedHours,0)), SUM(COALESCE(ThuHours,0)), SUM(COALESCE(FriHours,0)) FROM tblTracking WHERE WeekEndingDate >= '2015-07-01' AND ExpenseTypeID IS NULL "
                            "AND AssignYear = :y GROUP BY EmployeeID, PayrollCoOnSiteID, AssignWeek"), {"y": y}).all()
    want: dict = {}
    for eid, pid, _w, *days in wk:
        want[(eid, pid)] = want.get((eid, pid), 0) + sum(1 for h in days if (h or 0) > 0)
    assert all(r["DaysWorked"] == want.get((r["EmployeeID"], r["PayrollCoOnSiteID"]), 0) for r in d)
    # First Date on Job is a date on or after 7/1/2015 (or Null when no day has hours)
    f = client.get(f"/api/tracking/sick-hours?year={y}&fill=First%20Date%20on%20Job", headers=admin_headers).json()["rows"]
    assert any(r["FirstDateOnJob"] for r in f)
    assert all(r["FirstDateOnJob"] is None or str(r["FirstDateOnJob"]) >= "2015-07-01" for r in f)
    # the payroll company filter keeps one company
    pc = one[0]["PayrollCoOnSiteID"]
    assert all(r["PayrollCoOnSiteID"] == pc for r in client.get(f"/api/tracking/sick-hours?year={y}&payroll_co_id={pc}", headers=admin_headers).json()["rows"])
    assert client.get("/api/tracking/sick-hours?year=abc", headers=admin_headers).status_code == 422


def test_tracking_search_is_one_row_per_customer_week(client, admin_headers, engine):
    with Session(engine) as s:
        wk, cust = s.execute(text("SELECT cw.WeekEndingDate, cw.CustomerID FROM tblCustomerWeeks cw JOIN tblTracking t ON t.CustomerID = cw.CustomerID "
                                  "AND t.AssignWeek = cw.AssignWeek AND t.AssignYear = cw.AssignYear GROUP BY cw.WeekEndingDate, cw.CustomerID LIMIT 1")).first()
    week = str(wk)[:10]
    j = client.get(f"/api/tracking/tracking-search?week={week}", headers=admin_headers).json()
    with Session(engine) as s:
        n = s.execute(text("SELECT COUNT(*) FROM (SELECT cw.CustomerWeekID FROM tblCustomerWeeks cw JOIN tblTracking t ON t.CustomerID = cw.CustomerID AND t.AssignWeek = cw.AssignWeek "
                           "AND t.AssignYear = cw.AssignYear WHERE cw.AssignWeek = (SELECT AssignWeek FROM tblCustomerWeeks WHERE CustomerID = :c AND WeekEndingDate LIKE :w) "
                           "AND cw.AssignYear = (SELECT AssignYear FROM tblCustomerWeeks WHERE CustomerID = :c AND WeekEndingDate LIKE :w) GROUP BY cw.CustomerWeekID)"),
                         {"c": cust, "w": f"{week}%"}).scalar()
        tot = s.execute(text("SELECT SUM(t.InvoiceAmount), SUM(t.WccTrackingProfit) FROM tblTracking t JOIN tblCustomerWeeks cw ON t.CustomerID = cw.CustomerID AND t.AssignWeek = cw.AssignWeek "
                             "AND t.AssignYear = cw.AssignYear WHERE cw.CustomerID = :c AND cw.WeekEndingDate LIKE :w"), {"c": cust, "w": f"{week}%"}).first()
    assert len(j["rows"]) == n > 0
    r = next(x for x in j["rows"] if x["CustomerID"] == cust)
    assert abs(r["Total"] - float(tot[0] or 0)) < 0.01
    assert (r["Margin"] is None) if r["Total"] == 0 else abs(r["Margin"] - float(tot[1] or 0) / r["Total"]) < 1e-6
    byc = client.get(f"/api/tracking/tracking-search?customer_id={cust}", headers=admin_headers).json()["rows"]
    assert byc and all(x["CustomerID"] == cust for x in byc)


# ---- round 36: usage tables (isolated test data only) -----------------------------------------------------------------
def test_sick_hours_usage_columns_follow_the_update_query(client, admin_headers, engine):
    y = sorted({r["AssignYear"] for r in client.get("/api/tracking/sick-hours?year=*", headers=admin_headers).json()["rows"]})[-1]
    _ensure_hours_usage(engine, y)
    j = client.get(f"/api/tracking/sick-hours?year={y}", headers=admin_headers).json()
    assert j["unavailable_columns"] == []
    with Session(engine) as s:
        used = {(e, p): (float(q or 0), float(z or 0)) for e, p, q, z in s.execute(text(
            "SELECT EmployeeID, EmployeeSickHoursPayrollCoOnSiteID, SUM(EmployeeSickHoursQuantity), SUM(CASE WHEN EmployeeSickHoursZeroOut THEN EmployeeSickHoursQuantity ELSE 0 END) "
            "FROM tblEmployeeSickHours WHERE EmployeeSickHoursAssignYear = :y GROUP BY 1, 2"), {"y": y}).all()}
    assert used and any(v[0] > 0 for v in used.values())
    for r in j["rows"]:
        u, z = used.get((r["EmployeeID"], r["PayrollCoOnSiteID"]), (0.0, 0.0))
        assert r["SickHoursUsed"] == u and r["ZeroOutHours"] == z
        assert r["SickHoursBalance"] == r["SickHoursEarned"] - u
        assert r["OpenSickHours"] == ("Yes" if u > 0 else "No")
        assert abs(r["TotalDollars"] - ((r["PayRate"] or 0) + (r["TravelRate"] or 0)) * (r["SickHoursEarned"] - u)) < 1e-6
    assert any(r["OpenSickHours"] == "Yes" for r in j["rows"])        # zero-out equality is checked per row above (a zero-out row needs a counted assignment, which the year may not have)


def test_vacation_hours_employees_are_those_with_a_start_date(client, admin_headers, engine):
    _ensure_hours_usage(engine)
    j = client.get("/api/tracking/vacation-hours?year=*", headers=admin_headers).json()
    assert j["blocked"] is None and j["rows"]
    with Session(engine) as s:
        starts = {e: (d, b) for e, d, b in s.execute(text("SELECT EmployeeID, VacationHoursStartDate, VacationHoursBlock FROM tblEmployee WHERE VacationHoursStartDate IS NOT NULL")).all()}
        used = {(e, p, int(str(d)[:4])): float(q or 0) for e, p, d, q in s.execute(text(
            "SELECT EmployeeID, EmployeeVacationHoursPayrollCoOnSiteID, EmployeeVacationHoursDate, SUM(EmployeeVacationHoursQuantity) FROM tblEmployeeVacationHours GROUP BY 1, 2, 3")).all()}
    assert {r["EmployeeID"] for r in j["rows"]} <= set(starts)
    tot: dict = {}
    for (e, p, y), q in used.items():
        tot[(e, p, y)] = tot.get((e, p, y), 0.0) + q
    for r in j["rows"]:
        block = starts[r["EmployeeID"]][1]
        assert r["VacationHoursEarned"] == int(r["RegularHoursToDate"] * (1 / block))
        assert r["VacationHoursUsed"] == tot.get((r["EmployeeID"], r["PayrollCoOnSiteID"], r["AssignYear"]), 0.0)
        assert r["VacationHoursBalance"] == r["VacationHoursEarned"] - r["VacationHoursUsed"]
    only = j["rows"][0]["PayrollCoOnSiteID"]
    assert all(r["PayrollCoOnSiteID"] == only for r in client.get(f"/api/tracking/vacation-hours?payroll_co_id={only}", headers=admin_headers).json()["rows"])


def test_invoice_search_customer_mode_has_contacts_and_flagship_contacts(client, admin_headers, engine):
    with Session(engine) as s:
        cid = s.execute(text("SELECT CustomerID FROM tblCustomerContacts GROUP BY CustomerID ORDER BY COUNT(*) DESC LIMIT 1")).scalar()
        want = s.execute(text("SELECT COUNT(*) FROM tblCustomerContacts WHERE CustomerID = :c"), {"c": cid}).scalar()
        fl = s.execute(text("SELECT CustomerID, FlagshipCustomerID FROM tblCustomer WHERE FlagshipCustomerID IS NOT NULL LIMIT 1")).first()
    j = client.get(f"/api/tracking/tracking-search?customer_id={cid}", headers=admin_headers).json()
    owner = [c for c in j["contacts"]]
    if fl is None or fl[0] != cid:
        assert len(owner) == want
    f = client.get(f"/api/tracking/tracking-search?customer_id={fl[0]}", headers=admin_headers).json()
    with Session(engine) as s:
        n = s.execute(text("SELECT COUNT(*) FROM tblCustomerContacts WHERE CustomerID = :c"), {"c": fl[1]}).scalar()
    assert len(f["contacts"]) == n
    assert client.get("/api/tracking/tracking-search/customers", headers=admin_headers).json()["customers"]


# ---- round 37: invoice View / Print / PDF in read-only mode ------------------------------------------------------------------
def test_invoice_search_invoices_are_read_only_and_refuse_bad_input(client, admin_headers, engine):
    with Session(engine) as s:
        cid, wk = s.execute(text("SELECT cw.CustomerID, cw.WeekEndingDate FROM tblCustomerWeeks cw JOIN tblTracking t ON t.CustomerID = cw.CustomerID AND t.AssignWeek = cw.AssignWeek "
                                 "AND t.AssignYear = cw.AssignYear GROUP BY cw.CustomerID, cw.WeekEndingDate LIMIT 1")).first()
        before = [s.execute(text(f"SELECT COUNT(*), COALESCE(SUM(InvoiceAmount), 0) FROM {t}")).first() if t == "tblTracking" else s.execute(text(f"SELECT COUNT(*), 0 FROM {t}")).first()
                  for t in ("tblTracking", "tblCustomerWeeks", "tblCustomer")]
        stamps = s.execute(text("SELECT COUNT(*) FROM tblCustomerWeeks WHERE InvoiceSentTimestamp IS NOT NULL")).scalar()
    items = f"{cid}:{str(wk)[:10]}"
    r = client.get(f"/api/tracking/invoice-search/invoices?items={items}", headers=admin_headers)
    assert r.status_code == 200 and "text/html" in r.headers["content-type"] and "Invoice" in r.text
    both = client.get(f"/api/tracking/invoice-search/invoices?items={items},{items}&mode=print", headers=admin_headers)
    assert both.status_code == 200 and "window.print()" in both.text and both.text.count("page-break-after:always") >= 1
    assert client.get(f"/api/tracking/invoice-search/invoices?items={items}&by_job=true", headers=admin_headers).status_code == 200
    from app import pdf
    p = client.get(f"/api/tracking/invoice-search/invoices?items={items}&mode=pdf", headers=admin_headers)
    assert (p.status_code == 200 and p.content[:4] == b"%PDF") if pdf.available() else (p.status_code == 503 and "PDF output is not available" in p.text)
    for bad in ("", "abc", "x:y"):
        assert client.get(f"/api/tracking/invoice-search/invoices?items={bad}", headers=admin_headers).status_code == 422
    assert client.get(f"/api/tracking/invoice-search/invoices?items={items}&mode=zip", headers=admin_headers).status_code == 422
    assert client.get(f"/api/tracking/invoice-search/invoices?items={items}").status_code in (401, 403)
    with Session(engine) as s:       # nothing was written to the office tables
        after = [s.execute(text(f"SELECT COUNT(*), COALESCE(SUM(InvoiceAmount), 0) FROM {t}")).first() if t == "tblTracking" else s.execute(text(f"SELECT COUNT(*), 0 FROM {t}")).first()
                 for t in ("tblTracking", "tblCustomerWeeks", "tblCustomer")]
        assert after == before and s.execute(text("SELECT COUNT(*) FROM tblCustomerWeeks WHERE InvoiceSentTimestamp IS NOT NULL")).scalar() == stamps
