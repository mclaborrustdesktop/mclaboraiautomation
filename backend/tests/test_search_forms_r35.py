"""Round 35: frmSickHoursSearch and frmIAndTSearch over the website data; expectations from plain SQL (independent of app/search_forms.py)."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app import search_forms as sf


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
    # the columns that need tblEmployeeSickHours are unavailable (None), never 0
    assert set(j["unavailable_columns"]) == set(sf.SICK_UNAVAILABLE)
    assert all(r[c] is None for r in j["rows"] for c in sf.SICK_UNAVAILABLE)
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
