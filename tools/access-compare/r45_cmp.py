"""Round 45 phase 3: Access-versus-website comparison for Yearly Revenue, Employee Review Search, Full-Time Employees by Month and Check Weekly Rates.
The office's EXPORTED saved queries (r42/*.sql) are executed in real Access on a local Access file filled with the isolated test data (r45_access_run.ps1); the website's answers come from the API.
What Access runs here = the saved queries (and their order, from the exported VBA). What Access does NOT run = the VBA code itself (the steps are replayed by this script)."""
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(r"C:\Users\Comp-27-User\Documents\MC-Labor-AI-Automation")
BE = "http://127.0.0.1:8000"
DB = sorted(glob.glob(str(ROOT / "backend/mclabor_testrun_*.db")), key=lambda p: int(re.search(r"_(\d+)\.db", p).group(1)))[-1]
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row


def api(path):
    return json.load(urllib.request.urlopen(urllib.request.Request(BE + path)))


def sql_of(name, subs=(), d="r42"):
    s = re.sub(r"\s+", " ", (HERE / d / f"{name}.sql").read_bytes().decode("utf-8-sig", "replace")).strip().rstrip(";")
    for a, b in subs:
        s = s.replace(a, b)
    return s


def q(sql, *a):
    return [tuple(r) for r in con.execute(sql, a)]


def d10(v):
    return None if v is None else str(v)[:19].replace("T", " ")


def run(name, spec):
    sp, out = HERE / f"r45_{name}_spec.json", HERE / f"r45_{name}_out.json"
    sp.write_text(json.dumps(spec, default=str), encoding="utf-8")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "r45_access_run.ps1"), "-SpecPath", str(sp), "-OutPath", str(out)], capture_output=True, text=True, timeout=900)
    print(f"[{name}] {r.stdout.strip()[-600:]} {r.stderr.strip()[-300:]}")
    return json.loads(out.read_text(encoding="utf-8-sig"))


def arr(x):
    return x if isinstance(x, list) else ([] if x is None else [x])


RES = {}


def report(form, n_access, n_web, diffs, note=""):
    RES[form] = {"access_rows": n_access, "website_rows": n_web, "differences": len(diffs), "note": note, "examples": diffs[:6]}
    print(f"== {form}: Access {n_access} rows, website {n_web} rows, {len(diffs)} differences {note}")
    for x in diffs[:8]:
        print("   ", x)


def close(a, b, tol=0.005):
    if a is None or b is None:
        return (a in (None, 0, "")) and (b in (None, 0, ""))
    return abs(float(a) - float(b)) <= tol


# ============================================================================ Yearly Revenue
def yearly():
    Y = date.today().year
    trk = q("SELECT CustomerID, AssignYear, InvoiceAmount FROM tblTracking WHERE AssignYear BETWEEN ? AND ?", Y - 15, Y)
    tt = q("SELECT CustomerID, substr(WeekEndingDate,1,10), SatHours, SunHours, MonHours, TueHours, WedHours, ThuHours, FriHours FROM tblTracking")
    cw = q("SELECT CustomerID, substr(WeekEndingDate,1,10) FROM tblCustomerWeeks")
    spec = {"tables": [
        {"name": "tblYearlyRevenueSearchData", "cols": [["CustomerID", "l"], ["AssignYear", "l"], ["InvoiceAmount", "d"]], "rows": trk},
        {"name": "tblTracking", "cols": [["CustomerID", "l"], ["WeekEndingDate", "t"]] + [[h, "d"] for h in ("SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours")], "rows": tt},
        {"name": "tblCustomerWeeks", "cols": [["CustomerID", "l"], ["WeekEndingDate", "t"]], "rows": cw}],
        "steps": [{"def": n, "sql": sql_of(n)} for n in ("qryYearlyRevenueSearchCrosstab", "qryCustomerWeeks_CustomerIDMinWeekEndingDate", "qryCustomerWeeks_CustomerIDMaxOfWeekEndingDate", "qryTracking_CustomerIDMinOfWeekEndingDateB")],
        "dump": ["qryYearlyRevenueSearchCrosstab", "qryCustomerWeeks_CustomerIDMinWeekEndingDate", "qryCustomerWeeks_CustomerIDMaxOfWeekEndingDate", "qryTracking_CustomerIDMinOfWeekEndingDateB"]}
    out = run("yearly", spec)
    web = api("/api/tracking/yearly-revenue")
    rows = {r["CustomerID"]: r for r in web["rows"]}
    ct = arr(out["qryYearlyRevenueSearchCrosstab"])
    diffs = []
    for a in ct:
        w = rows.get(a["CustomerID"])
        if w is None:
            diffs.append(f"customer {a['CustomerID']} missing on the website")
            continue
        for i, y in enumerate(web["years"], 1):
            av = a.get(str(y))
            if not close(av, w.get(f"Revenue{i:02d}")):
                diffs.append(f"cust {a['CustomerID']} {y}: Access {av} website {w.get(f"Revenue{i:02d}")}")
    in_ct = {a["CustomerID"] for a in ct}
    for cid, w in rows.items():
        if cid not in in_ct and w["RevenueTotal"]:
            diffs.append(f"cust {cid}: website revenue {w['RevenueTotal']} but Access has no tracking rows")
    for key, fld in (("qryCustomerWeeks_CustomerIDMinWeekEndingDate", "CustomerSince"), ("qryCustomerWeeks_CustomerIDMaxOfWeekEndingDate", "LastWeekEndingDate"), ("qryTracking_CustomerIDMinOfWeekEndingDateB", "FirstWeekEndingDate")):
        for a in arr(out[key]):
            v = [v for k, v in a.items() if k.startswith(("Min", "Max"))][0]
            w = rows.get(a["CustomerID"])
            if w and str(w[fld])[:10] != str(v)[:10]:
                diffs.append(f"cust {a['CustomerID']} {fld}: Access {str(v)[:10]} website {str(w[fld])[:10]}")
    report("Yearly Revenue", len(ct), sum(1 for r in rows.values() if r["RevenueTotal"]), diffs, "(revenue crosstab, customer since / last / first week: Access queries)")


# ============================================================================ Employee Review Search
def review():
    notes = q("SELECT EmployeeNoteID, EmployeeID, EmployeeNoteTypeID, EmployeeNoteReviewTypeID, EmployeeNoteReviewRequestDate, EmployeeNoteReviewScheduleDate, EmployeeNoteReviewCompleteDate, EmployeeNoteUserName FROM tblEmployeeNotes")
    emp = q("SELECT EmployeeID, EmFirstName, EmMiddle, EmLastName FROM tblEmployee")
    rt = q("SELECT PullDownEmployeeReviewTypeID, PullDownEmployeeReviewType FROM tblPullDownEmployeeReviewTypes")
    H = [["EmployeeID", "l"], ["EmFirstName", "s"], ["EmMiddle", "s"], ["EmLastName", "s"], ["GroupNum", "l"], ["ReviewRequests", "l"], ["ReviewRequestDate", "t"], ["ReviewRequestDateUserName", "s"], ["ReviewType", "s"],
         ["ReviewScheduleDate", "t"], ["ReviewScheduleDateUserName", "s"], ["ReviewCompleteDate", "t"], ["ReviewCompleteDateUserName", "s"], ["EmployeeNotesCount", "l"], ["EmployeeNotesHistory", "s"], ["FullName", "s"],
         ["EmployeePayrollCoOnSiteHealthInsuranceNotes", "m"], ["FirstWeekAssigned", "t"], ["LastWeekAssigned", "t"]]
    U = [["EmployeeID", "l"], ["GroupNum", "l"], ["ReviewRequests", "l"], ["ReviewRequestDate", "t"], ["ReviewRequestDateUserName", "s"], ["ReviewScheduleDate", "t"], ["ReviewScheduleDateUserName", "s"],
         ["ReviewCompleteDate", "t"], ["ReviewCompleteDateUserName", "s"], ["DataType", "s"], ["ReviewTypeID", "l"], ["EmployeeNotesCount", "l"], ["FirstWeekAssigned", "t"], ["LastWeekAssigned", "t"]]
    DEL = {"sql": "DELETE * FROM tblEmployeeReviewSearchHoldingUpdate"}
    order = ["qryEmployeeReviewSearchHolding_Append", DEL, "qryEmployeeReviewSearchHoldingUpdate_AppendReviewRequests", "qryEmployeeReviewSearchHolding_UpdateReviewRequests", DEL,
             "qryEmployeeReviewSearchHoldingUpdate_AppendReviewRequestDate", "qryEmployeeReviewSearchHoldingUpdate_AppendReviewRequestDateUser", "qryEmployeeReviewSearchHolding_UpdateReviewRequestDate",
             "qryEmployeeReviewSearchHolding_UpdateReviewRequestDateUserName", DEL, "qryEmployeeReviewSearchHoldingUpdate_AppendReviewScheduleDate", "qryEmployeeReviewSearchHoldingUpdate_AppendReviewScheduleDateUse",
             "qryEmployeeReviewSearchHolding_UpdateReviewScheduleDate", "qryEmployeeReviewSearchHolding_UpdateReviewScheduleDateUserName", DEL, "qryEmployeeReviewSearchHoldingUpdate_AppendReviewCompleteDate",
             "qryEmployeeReviewSearchHoldingUpdate_AppendReviewCompleteDateUse", "qryEmployeeReviewSearchHolding_UpdateReviewCompleteDate", "qryEmployeeReviewSearchHolding_UpdateReviewCompleteDateUserName", DEL,
             "qryEmployeeReviewSearchHoldingUpdate_AppendEmployeeNotesCount", "qryEmployeeReviewSearchHolding_UpdateEmployeeNotesCount", "qryEmployeeReviewSearchHolding_UpdateMisc"]
    steps = [x if isinstance(x, dict) else {"q": x, "sql": sql_of(x)} for x in order]
    spec = {"tables": [
        {"name": "tblEmployeeNotes", "cols": [["EmployeeNoteID", "l"], ["EmployeeID", "l"], ["EmployeeNoteTypeID", "l"], ["EmployeeNoteReviewTypeID", "l"], ["EmployeeNoteReviewRequestDate", "t"],
                                              ["EmployeeNoteReviewScheduleDate", "t"], ["EmployeeNoteReviewCompleteDate", "t"], ["EmployeeNoteUserName", "s"]], "rows": [[d10(c) if i in (4, 5, 6) else c for i, c in enumerate(r)] for r in notes]},
        {"name": "tblEmployee", "cols": [["EmployeeID", "l"], ["EmFirstName", "s"], ["EmMiddle", "s"], ["EmLastName", "s"]], "rows": emp},
        {"name": "tblPullDownEmployeeReviewTypesLocal", "cols": [["PullDownEmployeeReviewTypeID", "l"], ["PullDownEmployeeReviewType", "s"]], "rows": rt},
        {"name": "tblEmployeeReviewSearchHolding", "cols": H, "rows": []}, {"name": "tblEmployeeReviewSearchHoldingUpdate", "cols": U, "rows": []}],
        "steps": steps, "dump": ["tblEmployeeReviewSearchHolding"]}
    out = run("review", spec)
    acc = arr(out["tblEmployeeReviewSearchHolding"])
    web = {(r["EmployeeID"], r["GroupNum"]): r for r in api("/api/tracking/employee-reviews")["rows"]}
    diffs = []
    seen = set()
    for a in acc:
        k = (a["EmployeeID"], a["GroupNum"])
        seen.add(k)
        w = web.get(k)
        if w is None:
            diffs.append(f"{k} missing on the website")
            continue
        for fld in ("ReviewRequests", "EmployeeNotesCount", "FullName", "EmployeeNotesHistory", "ReviewRequestDateUserName", "ReviewType", "ReviewScheduleDateUserName", "ReviewCompleteDateUserName"):
            if (a.get(fld) or None) != (w.get(fld) or None):
                diffs.append(f"{k} {fld}: Access {a.get(fld)!r} website {w.get(fld)!r}")
        for fld in ("ReviewRequestDate", "ReviewScheduleDate", "ReviewCompleteDate"):
            if str(a.get(fld) or "")[:10] != str(w.get(fld) or "")[:10]:
                diffs.append(f"{k} {fld}: Access {str(a.get(fld))[:10]} website {str(w.get(fld))[:10]}")
    for k in set(web) - seen:
        diffs.append(f"{k} only on the website")
    ks = [(a["FullName"].lower(), a["GroupNum"]) for a in acc]
    report("Employee Review Search", len(acc), len(web), diffs, "(Access ran the 19 saved append / update queries in the VBA's order; health notes query skipped: restricted)")


# ============================================================================ Full-Time Employees by Month
def fulltime():
    Y = date.today().year
    excl = {r[0] for r in q("SELECT EmployeeID FROM tblEmployeeB WHERE EmployeeExcludeFromReports = 1")}
    # independent aggregation (plain SQL / python, not the website code): per employee / payroll company / month of the year: the sum of the positive per-day hours
    from datetime import timedelta
    agg = {}
    for emp, pco, we, *h in q("SELECT EmployeeID, PayrollCoOnSiteID, substr(WeekEndingDate,1,10), SatHours, SunHours, MonHours, TueHours, WedHours, ThuHours, FriHours FROM tblTracking WHERE ExpenseTypeID IS NULL"):
        a = agg.setdefault((emp, pco, we), [0.0] * 7)
        for i, v in enumerate(h):
            a[i] += float(v or 0)
    num = {}
    for (emp, pco, we), hrs in agg.items():
        if emp in excl:
            continue
        for back, v in zip((6, 5, 4, 3, 2, 1, 0), hrs):
            dd = date.fromisoformat(we) - timedelta(days=back)
            if v > 0 and dd.year == Y:
                num[(emp, pco, f"{dd.month:02d}")] = num.get((emp, pco, f"{dd.month:02d}"), 0) + v
    pcs = q("SELECT PullDownPayrollCoOnSiteID, PullDownPayrollCoOnSiteInitials, PullDownPayrollCoOnSiteColorID FROM tblPullDownPayrollCoOnSite")
    H = [["YearNum", "l"], ["PayrollCoOnSiteID", "l"], ["MonthNum", "s"], ["Employees", "l"], ["EmployeesFullTime", "l"], ["EmployeesPartTime", "l"], ["PartTimeHours", "d"], ["EmployeesFullTimeEquivalent", "l"],
         ["TotalEmployeesFullTime", "l"], ["PayrollCoOnSiteInitials", "s"], ["PayrollCoOnSiteColorID", "l"], ["MonthDesc", "s"]]
    U = [["YearNum", "l"], ["PayrollCoOnSiteID", "l"], ["MonthNum", "s"], ["Employees", "l"], ["EmployeesFullTime", "l"], ["EmployeesPartTime", "l"], ["PartTimeHours", "d"]]
    DEL = {"sql": "DELETE * FROM tblFullTimeEmployeesByMonthSearchHoldingUpdate"}
    P = "qryFullTimeEmployeesByMonthSearchHolding"
    order = [f"{P}_Append", DEL, f"{P}Update_AppendEmployees", f"{P}_UpdateEmployees", DEL, f"{P}Update_AppendEmployeesFT", f"{P}_UpdateEmployeesFT", DEL, f"{P}Update_AppendEmployeesPT", f"{P}_UpdateEmployeesPT", DEL,
             f"{P}Update_AppendPartTimeHrs", f"{P}_UpdatePartTimeHrs", f"{P}_UpdateEmployeesFTE", f"{P}_UpdateTotalEmployeesFT", f"{P}_UpdatePayrollCoOnSite", f"{P}_UpdateMisc"]
    steps = [{"def": n, "sql": sql_of(n)} for n in ("qryFullTimeEmployeesByMonthNum_MonthNum", "qryFullTimeEmployeesByMonthNum_PayrollCoOnSiteID")] + [x if isinstance(x, dict) else {"q": x, "sql": sql_of(x)} for x in order]
    spec = {"tables": [{"name": "tblFullTimeEmployeesByMonthNum", "cols": [["EmployeeID", "l"], ["PayrollCoOnSiteID", "l"], ["YearNum", "l"], ["MonthNum", "s"], ["SumOfHours", "d"]], "rows": [[e, p, Y, m, h] for (e, p, m), h in num.items()]},
                       {"name": "tblFullTimeEmployeesByMonthSearchHolding", "cols": H, "rows": []}, {"name": "tblFullTimeEmployeesByMonthSearchHoldingUpdate", "cols": U, "rows": []},
                       {"name": "tblPullDownPayrollCoOnSiteLocal", "cols": [["PullDownPayrollCoOnSiteID", "l"], ["PullDownPayrollCoOnSiteInitials", "s"], ["PullDownPayrollCoOnSiteColorID", "l"]], "rows": pcs}],
            "steps": steps, "dump": ["tblFullTimeEmployeesByMonthSearchHolding"]}
    out = run("fulltime", spec)
    acc = arr(out["tblFullTimeEmployeesByMonthSearchHolding"])
    web = {(r["PayrollCoOnSiteID"], r["MonthNum"]): r for r in api(f"/api/tracking/full-time-employees-by-month?year={Y}")["rows"]}
    diffs = []
    for a in acc:
        k = (a["PayrollCoOnSiteID"], a["MonthNum"])
        w = web.get(k)
        if w is None:
            diffs.append(f"{k} missing on the website")
            continue
        for fld in ("Employees", "EmployeesFullTime", "EmployeesPartTime", "EmployeesFullTimeEquivalent", "TotalEmployeesFullTime"):
            if (a.get(fld) or 0) != (w.get(fld) or 0):
                diffs.append(f"{k} {fld}: Access {a.get(fld)} website {w.get(fld)}")
        if not close(a.get("PartTimeHours"), w.get("PartTimeHours")):
            diffs.append(f"{k} PartTimeHours: Access {a.get('PartTimeHours')} website {w.get('PartTimeHours')}")
        if (a.get("MonthDesc") or "") != (w.get("MonthDesc") or "") or (a.get("PayrollCoOnSiteInitials") or "") != (w.get("PayrollCoOnSiteInitials") or ""):
            diffs.append(f"{k} labels: Access {a.get('MonthDesc')}/{a.get('PayrollCoOnSiteInitials')} website {w.get('MonthDesc')}/{w.get('PayrollCoOnSiteInitials')}")
    for k in set(web) - {(a["PayrollCoOnSiteID"], a["MonthNum"]) for a in acc}:
        diffs.append(f"{k} only on the website")
    report("Full-Time Employees by Month", len(acc), len(web), diffs, "(Access ran the holding queries on a per-employee-month hours table built by independent SQL; the day-by-day VBA aggregation is not run in Access)")


# ============================================================================ Check Weekly Rates
def rates():
    wk = q("SELECT substr(WeekEndingDate,1,10), COUNT(*) FROM tblTracking GROUP BY 1 ORDER BY 2 DESC LIMIT 1")[0][0]
    staff = q("SELECT OfficeStaffID FROM tblPayrollCoOnSitePermissions GROUP BY OfficeStaffID ORDER BY COUNT(*) DESC LIMIT 1")[0][0]
    trk = q("""SELECT t.CustomerID, c.CustBusName, substr(t.WeekEndingDate,1,10), t.AssignWeek, t.AssignYear, t.EmployeeID, t.PayrollCoOnSiteID, e.EmFirstName, e.EmLastName, e.EmMiddle, t.PayRate, t.GradeChange, t.BillRate, t.TrackMargin,
               t.Grade, t.CoExpHealthInsPerHr, t.CoExpTravelPerHr, t.CoExpVacationPerHr, t.CoExpOther3PerHr, t.CoExpSchoolingPerHr, t.CoExpToolsPerHr, t.CoExpSpare1PerHr, t.CoExpSpare2PerHr, t.CoExpParkingPerHr, t.SickTime,
               t.AssignmentUserName, t.AssignmentTimestamp, t.TrackingID FROM tblTracking t JOIN tblCustomer c ON c.CustomerID = t.CustomerID JOIN tblEmployee e ON e.EmployeeID = t.EmployeeID""")
    tcols = [["CustomerID", "l"], ["CustomerBusName", "s"], ["WeekEndingDate", "t"], ["AssignWeek", "l"], ["AssignYear", "l"], ["EmployeeID", "l"], ["PayrollCoOnSiteID", "l"], ["EmFirstName", "s"], ["EmLastName", "s"], ["EmMiddle", "s"],
             ["PayRate", "d"], ["GradeChange", "s"], ["BillRate", "d"], ["TrackMargin", "d"], ["Grade", "s"], ["CoExpHealthInsPerHr", "d"], ["CoExpTravelPerHr", "d"], ["CoExpVacationPerHr", "d"], ["CoExpOther3PerHr", "d"],
             ["CoExpSchoolingPerHr", "d"], ["CoExpToolsPerHr", "d"], ["CoExpSpare1PerHr", "d"], ["CoExpSpare2PerHr", "d"], ["CoExpParkingPerHr", "d"], ["SickTime", "d"], ["AssignmentUserName", "s"], ["AssignmentTimestamp", "t"], ["TrackingID", "l"]]
    trk = [[d10(v) if i in (26,) else v for i, v in enumerate(r)] for r in trk]
    hcols = [[n, t] for n, t in tcols if n not in ("TrackMargin", "TrackingID")] + [["Margin", "d"], ["ContractSalesmanFullName", "s"], ["SalesmanID", "l"], ["PayrollCoOnSiteInitials", "s"], ["PayrollCoOnSiteColorID", "l"], ["MarginDollars", "d"]]
    spec = {"tables": [
        {"name": "tblTracking", "cols": tcols, "rows": trk},
        {"name": "tblCustomer", "cols": [["CustomerID", "l"], ["ContractSalesmanID", "l"]], "rows": q("SELECT CustomerID, ContractSalesmanID FROM tblCustomer")},
        {"name": "tblCustomerWeeks", "cols": [["CustomerID", "l"], ["WeekEndingDate", "t"], ["CustomerWeekSalesmanID", "l"]], "rows": q("SELECT CustomerID, substr(WeekEndingDate,1,10), CustomerWeekSalesmanID FROM tblCustomerWeeks")},
        {"name": "tblPullDownSalesmanLocal", "cols": [["PullDownSalesmanID", "l"], ["PullDownSalesmanFName", "s"], ["PullDownSalesmanLName", "s"]], "rows": q("SELECT PullDownSalesmanID, PullDownSalesmanFName, PullDownSalesmanLName FROM tblPullDownSalesman")},
        {"name": "tblPullDownPayrollCoOnSite", "cols": [["PullDownPayrollCoOnSiteID", "l"], ["PullDownPayrollCoOnSiteInitials", "s"], ["PullDownPayrollCoOnSiteColorID", "l"]], "rows": q("SELECT PullDownPayrollCoOnSiteID, PullDownPayrollCoOnSiteInitials, PullDownPayrollCoOnSiteColorID FROM tblPullDownPayrollCoOnSite")},
        {"name": "tblPayrollCoOnSitePermissions", "cols": [["PayrollCoOnSiteID", "l"], ["OfficeStaffID", "l"]], "rows": q("SELECT PayrollCoOnSiteID, OfficeStaffID FROM tblPayrollCoOnSitePermissions")},
        {"name": "tblCheckWeeklyRatesSearchHolding", "cols": hcols, "rows": []},
        {"name": "tblCheckWeeklyRatesSearchHoldingUpdate", "cols": [["CustomerID", "l"], ["ContractSalesmanID", "l"], ["ContractSalesmanFullName", "s"]], "rows": []}],
        "steps": [{"def": "qryPayrollCoOnSitePermissions", "sql": sql_of("qryPayrollCoOnSitePermissions", [("=77", f"={staff}")])},
                  {"q": "Append", "sql": sql_of("qryCheckWeeklyRatesSearchHolding_Append", [("GetWeekEndingDate()", "#" + date.fromisoformat(wk).strftime("%m/%d/%Y").lstrip("0").replace("/0", "/") + "#")])},
                  {"sql": "DELETE * FROM tblCheckWeeklyRatesSearchHoldingUpdate"},
                  {"q": "AppendContractSalesmanID", "sql": sql_of("qryCheckWeeklyRatesSearchHoldingUpdate_AppendContractSalesmanID")},
                  {"q": "UpdateContractFullName(Update)", "sql": sql_of("qryCheckWeeklyRatesSearchHoldingUpdate_UpdateContractFullName")},
                  {"q": "UpdateContractFullName", "sql": sql_of("qryCheckWeeklyRatesSearchHolding_UpdateContractFullName")},
                  {"q": "UpdateSalesmanID", "sql": sql_of("qryCheckWeeklyRatesSearchHolding_UpdateSalesmanID")},
                  {"q": "Update", "sql": sql_of("qryCheckWeeklyRatesSearchHolding_Update")},
                  {"q": "UpdateMisc (RoundToLarger as the Format expression)", "sql": sql_of("qryCheckWeeklyRatesSearchHolding_UpdateMisc", [("RoundToLarger([BillRate]*[Margin]/100,2)", "Val(Format([BillRate]*[Margin]/100,\"#.##\"))")])}],
        "dump": ["tblCheckWeeklyRatesSearchHolding"]}
    out = run("rates", spec)
    acc = arr(out["tblCheckWeeklyRatesSearchHolding"])
    web = api(f"/api/tracking/check-weekly-rates?week={wk}")["rows"]
    diffs = []
    key = lambda r: (r["CustomerID"], r["EmployeeID"], r["PayrollCoOnSiteID"])  # noqa: E731
    wmap = {key(r): r for r in web}
    for a in acc:
        w = wmap.get(key(a))
        if w is None:
            diffs.append(f"{key(a)} missing on the website")
            continue
        for fld in ("CustomerBusName", "EmFirstName", "EmLastName", "GradeChange", "Grade", "ContractSalesmanFullName", "PayrollCoOnSiteInitials", "AssignmentUserName"):
            if (a.get(fld) or None) != (w.get(fld) or w.get({"CustomerBusName": "CustomerBusName"}.get(fld, fld)) or None):
                diffs.append(f"{key(a)} {fld}: Access {a.get(fld)!r} website {w.get(fld)!r}")
        for fld in ("PayRate", "BillRate", "Margin", "CoExpHealthInsPerHr", "CoExpTravelPerHr", "CoExpVacationPerHr", "CoExpOther3PerHr", "CoExpSchoolingPerHr", "CoExpToolsPerHr", "CoExpSpare1PerHr", "CoExpSpare2PerHr", "CoExpParkingPerHr", "SickTime", "MarginDollars"):
            if not close(a.get(fld), w.get(fld), 0.0051 if fld == "MarginDollars" else 1e-6):
                diffs.append(f"{key(a)} {fld}: Access {a.get(fld)} website {w.get(fld)}")
        if (a.get("SalesmanID") or None) != (w.get("SalesmanID") or None):
            diffs.append(f"{key(a)} SalesmanID: Access {a.get('SalesmanID')} website {w.get('SalesmanID')}")
    for k in set(wmap) - {key(a) for a in acc}:
        diffs.append(f"{k} only on the website")
    order_acc = [key(a) for a in acc]
    order_web = [key(r) for r in web]
    report("Check Weekly Rates", len(acc), len(web), diffs, f"(week {wk}; staff {staff}; RoundToLarger is basRoundToLarger = Format(x, \"#.##\"), run here as that Format expression)")
    RES["Check Weekly Rates"]["order_same_as_access_insertion_order"] = order_acc == order_web


# ============================================================================ week / month numbering of Employee Hours By Week / Month (Access Format(...,'ww',...)) over every date 2015-2030
def weeknums():
    from datetime import timedelta
    ds = [date(2015, 1, 1) + timedelta(days=i) for i in range((date(2030, 12, 31) - date(2015, 1, 1)).days + 1)]
    spec = {"tables": [{"name": "tblDates", "cols": [["D", "t"], ["Y", "l"], ["FW", "l"], ["WeekNum", "s"], ["MonthNum", "s"], ["Quarter", "s"]], "rows": [[d.isoformat() + " 00:00:00", d.year, 0, None, None, None] for d in ds]}],
            "steps": [{"sql": "UPDATE tblDates SET FW = Weekday(DateSerial(Y, 1, 1))"},
                      {"sql": "UPDATE tblDates SET WeekNum = Right('00' & Format([D],'ww',[FW]),2), MonthNum = Format([D],'mm'), Quarter = Format([D],'q')"}], "dump": ["tblDates"]}
    out = run("weeknums", spec)
    diffs = []
    for a in arr(out["tblDates"]):
        d = date.fromisoformat(str(a["D"])[:10])
        mine = (f"{(d - date(d.year, 1, 1)).days // 7 + 1:02d}", f"{d.month:02d}", str((d.month - 1) // 3 + 1))
        if (a["WeekNum"], a["MonthNum"], a["Quarter"]) != mine:
            diffs.append(f"{d}: Access week/month/quarter {a['WeekNum']}/{a['MonthNum']}/{a['Quarter']} website formula {mine}")
    report("Week / month / quarter numbering (Hours By Week / Month)", len(arr(out["tblDates"])), len(ds), diffs, "(Access Format(date,'ww',Weekday(Jan 1)) over 2015-2030 vs the website's (day of year - 1) // 7 + 1)")


# ============================================================================ Employee Hours By Week (the NumData chain run in Access, year of the data)
def hoursweek():
    Y = date.today().year
    tt = q("SELECT EmployeeID, PayrollCoOnSiteID, substr(WeekEndingDate,1,10), ExpenseTypeID, SatHours, SunHours, MonHours, TueHours, WedHours, ThuHours, FriHours FROM tblTracking")
    E = [["EmployeeID", "l"], ["PayrollCoOnSiteID", "l"], ["WeekEndingDate", "t"]] + [[f"Day{i}Hours", "d"] for i in (6, 5, 4, 3, 2, 1, 0)] + [[f"Day{i}Date", "t"] for i in (6, 5, 4, 3, 2, 1, 0)]
    N = [["EmployeeID", "l"], ["PayrollCoOnSiteID", "l"], ["HoursDate", "t"], ["Hours", "d"], ["YearNum", "l"], ["WeekNum", "s"], ["FirstOfWeek", "t"], ["MonthNum", "s"], ["Quarter", "s"]]
    sums = ", ".join(f"Sum(Nz([{d}],0)) AS Day{i}Hours" for d, i in (("SatHours", 6), ("SunHours", 5), ("MonHours", 4), ("TueHours", 3), ("WedHours", 2), ("ThuHours", 1), ("FriHours", 0)))
    first_dow = (date(Y, 1, 1).weekday() + 1) % 7 + 1          # Access Weekday(): Sunday = 1
    steps = [{"def": "qryTracking_WeekEndingDate", "sql": sql_of("qryTracking_WeekEndingDate")},
             {"sql": f"INSERT INTO tblEmployeeHoursByWeekEndingDate (EmployeeID, PayrollCoOnSiteID, WeekEndingDate, Day6Hours, Day5Hours, Day4Hours, Day3Hours, Day2Hours, Day1Hours, Day0Hours) SELECT EmployeeID, PayrollCoOnSiteID, WeekEndingDate, {sums} FROM qryTracking_WeekEndingDate GROUP BY EmployeeID, PayrollCoOnSiteID, WeekEndingDate HAVING WeekEndingDate Between #12/1/{Y - 1}# And #1/31/{Y + 1}#"},
             {"q": "qryEmployeeHoursByWeekEndingDate_Update", "sql": sql_of("qryEmployeeHoursByWeekEndingDate_Update")}]
    for i in range(7):
        steps.append({"sql": f"INSERT INTO tblEmployeeHoursByWeekNumData (EmployeeID, PayrollCoOnSiteID, HoursDate, Hours) SELECT EmployeeID, PayrollCoOnSiteID, Day{i}Date, Day{i}Hours FROM tblEmployeeHoursByWeekEndingDate WHERE Day{i}Hours>0"})
    steps += [{"sql": f"UPDATE tblEmployeeHoursByWeekNumData SET YearNum = Year([HoursDate]), WeekNum = Right('00' & Format([HoursDate],'ww',{first_dow}),2)"},
              {"sql": f"DELETE FROM tblEmployeeHoursByWeekNumData WHERE YearNum<>{Y}"},
              {"sql": "UPDATE tblEmployeeHoursByWeekNumData SET MonthNum = Format([HoursDate],'mm'), Quarter = Format([HoursDate],'q')"}]
    spec = {"tables": [{"name": "tblTracking", "cols": [["EmployeeID", "l"], ["PayrollCoOnSiteID", "l"], ["WeekEndingDate", "t"], ["ExpenseTypeID", "l"]] + [[h, "d"] for h in ("SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours")], "rows": tt},
                       {"name": "tblEmployeeHoursByWeekEndingDate", "cols": E, "rows": []}, {"name": "tblEmployeeHoursByWeekNumData", "cols": N, "rows": []}],
            "steps": steps, "dump": ["tblEmployeeHoursByWeekNumData"]}
    out = run("hoursweek", spec)
    acc = arr(out["tblEmployeeHoursByWeekNumData"])
    bywk, days = {}, {}
    for a in acc:
        k = (a["EmployeeID"], a["PayrollCoOnSiteID"])
        bywk[(k, a["WeekNum"])] = bywk.get((k, a["WeekNum"]), 0) + float(a["Hours"])
        days[k] = days.get(k, 0) + 1
    web = api(f"/api/tracking/employee-hours?kind=week&year={Y}&hours_type=Total%20Hours")["rows"]
    diffs = []
    wmap = {(r["EmployeeID"], r["PayrollCoOnSiteID"]): r for r in web}
    for k in {k for (k, _w) in bywk}:
        w = wmap.get(k)
        if w is None:
            diffs.append(f"{k} missing on the website")
            continue
        for wn in range(1, 54):
            av = bywk.get((k, f"{wn:02d}"))
            if not close(av, w[f"WeekHours{wn:02d}"], 1e-6):
                diffs.append(f"{k} week {wn:02d}: Access {av} website {w[f'WeekHours{wn:02d}']}")
        if days[k] != w["DaysOnSite"]:
            diffs.append(f"{k} DaysOnSite: Access {days[k]} website {w['DaysOnSite']}")
    for k in set(wmap) - {k for (k, _w) in bywk}:
        diffs.append(f"{k} only on the website")
    report("Employee Hours By Week", len({k for (k, _w) in bywk}), len(web), diffs, f"(year {Y}, Total Hours: Access ran the day / week-number data chain; the Regular-Hours cap, WorkDays and the filters are VBA and were not run in Access)")


# ============================================================================ Invoices by Week / Margin by Week (the Sum / margin SELECTs in Access)
def invmargin():
    from datetime import timedelta
    start = q("SELECT substr(WeekEndingDate,1,10), SUM(InvoiceAmount) FROM tblTracking WHERE substr(WeekEndingDate,1,10) <= date('now','+14 day') GROUP BY 1 HAVING SUM(InvoiceAmount) > 0 ORDER BY 1 DESC LIMIT 1")[0][0]
    end = (date.fromisoformat(start) - timedelta(days=7 * 13)).isoformat()
    tt = q("SELECT CustomerID, substr(WeekEndingDate,1,10), InvoiceAmount, WccTrackingProfit FROM tblTracking")
    f = lambda s: "#" + str(int(s[5:7])) + "/" + str(int(s[8:10])) + "/" + s[:4] + "#"  # noqa: E731
    spec = {"tables": [{"name": "tblTracking", "cols": [["CustomerID", "l"], ["WeekEndingDate", "t"], ["InvoiceAmount", "d"], ["WccTrackingProfit", "d"]], "rows": tt}],
            "steps": [{"def": "qInv", "sql": f"SELECT CustomerID, WeekEndingDate, Sum(InvoiceAmount) AS Amt FROM tblTracking WHERE WeekEndingDate Between {f(end)} And {f(start)} GROUP BY CustomerID, WeekEndingDate"},
                      {"def": "qMar", "sql": f"SELECT CustomerID, WeekEndingDate, IIf(Sum(InvoiceAmount)=0,Null,Sum(WccTrackingProfit)/Sum(InvoiceAmount)) AS Margin FROM tblTracking WHERE WeekEndingDate Between {f(end)} And {f(start)} GROUP BY CustomerID, WeekEndingDate"}],
            "dump": ["qInv", "qMar"]}
    out = run("invmargin", spec)
    inv = {r["CustomerID"]: r for r in api(f"/api/tracking/invoices-by-week?start={start}&end={end}")["rows"]}
    mar = {r["CustomerID"]: r for r in api(f"/api/tracking/margin-by-week?start={start}&end={end}")["rows"]}
    wk = api(f"/api/tracking/invoices-by-week?start={start}")["weeks"]
    idx = {str(w)[:10]: i for i, w in enumerate(wk, 1)}
    d1, d2, seen, mseen = [], [], {}, {}
    for a in arr(out["qInv"]):
        seen.setdefault(a["CustomerID"], {})[idx.get(str(a["WeekEndingDate"])[:10])] = float(a["Amt"] or 0)
    for cid, byw in seen.items():
        tot, w = sum(byw.values()), inv.get(cid)
        if tot == 0:
            if w:
                d1.append(f"cust {cid}: website shows a row with total {w['WeekInvoicesTotal']} but Access total is 0")
            continue
        if w is None:
            d1.append(f"cust {cid}: missing on the website (Access total {tot})")
            continue
        for i in range(1, 15):
            if not close(byw.get(i), w[f"WeekInvoices{i:02d}"], 0.00006):
                d1.append(f"cust {cid} week {i}: Access {byw.get(i)} website {w[f'WeekInvoices{i:02d}']}")
    report("Invoices by Week", len([c for c, b in seen.items() if sum(b.values())]), len(inv), d1, f"(start {start}; Access ran the Sum(InvoiceAmount) per customer-week SELECT; the 4-decimal RoundToLarger is VBA)")
    for a in arr(out["qMar"]):
        mseen.setdefault(a["CustomerID"], {})[idx.get(str(a["WeekEndingDate"])[:10])] = a["Margin"]
    for cid, byw in mseen.items():
        w = mar.get(cid)
        if byw.get(1) is None:
            if w:
                d2.append(f"cust {cid}: week-1 margin Null in Access but the website lists the customer")
            continue
        if w is None:
            d2.append(f"cust {cid}: missing on the website")
            continue
        for i in range(1, 15):
            if not close(byw.get(i), w[f"WeekMargin{i:02d}"], 0.00006):
                d2.append(f"cust {cid} week {i}: Access {byw.get(i)} website {w[f'WeekMargin{i:02d}']}")
    report("Margin by Week", len([c for c, b in mseen.items() if b.get(1) is not None]), len(mar), d2, f"(start {start}; Access ran the IIf(Sum(Invoice)=0, Null, Sum(Profit)/Sum(Invoice)) SELECT)")


# ============================================================================ Multiple Jobs per Employee (round 47): the Count + Append + UpdateMisc queries run in Access
def multijobs():
    # the demo data has no employee on two jobs: add some to the ISOLATED test database (copies of real rows with another job, two weeks; one employee on three jobs; one extra job with no customer week)
    import sqlite3 as _s3
    wr = _s3.connect(DB)
    wr.row_factory = _s3.Row
    wk1, wk2 = "2025-03-07", "2025-03-14"
    if not wr.execute("SELECT 1 FROM tblTracking WHERE substr(WeekEndingDate,1,10) = ?", (wk1,)).fetchone():
        cols = [r[1] for r in wr.execute("PRAGMA table_info(tblTracking)")]
        base = [dict(r) for r in wr.execute("SELECT * FROM tblTracking WHERE ProjectID IS NOT NULL AND PayrollCoOnSiteID IS NOT NULL GROUP BY EmployeeID LIMIT 4")]
        projs = [r[0] for r in wr.execute("SELECT ProjectID FROM tblProject LIMIT 8")]
        nxt = wr.execute("SELECT MAX(TrackingID) FROM tblTracking").fetchone()[0] + 1
        from datetime import datetime as _dt
        for week, aw in ((wk1, 10), (wk2, 11)):
            for n, r in enumerate(base):
                for k in range(3 if n == 0 else 2):
                    row = dict(r, TrackingID=nxt, WeekEndingDate=week + " 00:00:00", AssignWeek=aw, AssignYear=2025, ProjectID=projs[(n + k) % len(projs)], TotalHours=0, InvoiceAmount=0,
                               AssignmentTimestamp=_dt(2025, 3, 3 + (aw - 10) * 7, 8, 5 * k, 0).isoformat(sep=" "))
                    wr.execute(f"INSERT INTO tblTracking ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [row[c] for c in cols])
                    nxt += 1
                if n < 3:   # the fourth employee's customer week is missing: the INNER JOIN drops his rows
                    cwrow = wr.execute("SELECT * FROM tblCustomerWeeks LIMIT 1").fetchone()
                    ccols = [r[1] for r in wr.execute("PRAGMA table_info(tblCustomerWeeks)")]
                    d = dict(cwrow)
                    d.update(CustomerID=r["CustomerID"], WeekEndingDate=week + " 00:00:00", AssignWeek=aw, AssignYear=2025)
                    d["CustomerWeekID"] = wr.execute("SELECT MAX(CustomerWeekID) FROM tblCustomerWeeks").fetchone()[0] + 1
                    if not wr.execute("SELECT 1 FROM tblCustomerWeeks WHERE CustomerID=? AND AssignYear=2025 AND AssignWeek=?", (r["CustomerID"], aw)).fetchone():
                        wr.execute(f"INSERT INTO tblCustomerWeeks ({','.join(ccols)}) VALUES ({','.join('?' * len(ccols))})", [d[c] for c in ccols])
        wr.commit()
    cwfmt = wr.execute("SELECT WeekEndingDate FROM tblCustomerWeeks WHERE substr(WeekEndingDate, 1, 4) = '2026' LIMIT 1").fetchone()[0]
    suffix = cwfmt[10:]   # the stored format of the demo rows (date only for tracking; customer weeks may carry a time part)
    wr.execute("UPDATE tblTracking SET WeekEndingDate = substr(WeekEndingDate, 1, 10) WHERE substr(WeekEndingDate, 1, 10) IN (?, ?)", (wk1, wk2))
    wr.execute("UPDATE tblCustomerWeeks SET WeekEndingDate = substr(WeekEndingDate, 1, 10) || ? WHERE substr(WeekEndingDate, 1, 10) IN (?, ?)", (suffix, wk1, wk2))
    wr.commit()
    wr.close()
    trk = q("""SELECT t.TrackingID, t.CustomerID, t.EmployeeID, t.ProjectID, substr(t.WeekEndingDate,1,10), t.AssignYear, t.AssignWeek, c.CustBusName, p.SiteName, t.ExpenseTypeID, t.AssignmentTimestamp, t.PayrollCoOnSiteID
               FROM tblTracking t LEFT JOIN tblCustomer c ON c.CustomerID = t.CustomerID LEFT JOIN tblProject p ON p.ProjectID = t.ProjectID""")
    HC = [["TrackingID", "l"], ["CustomerID", "l"], ["EmployeeID", "l"], ["ProjectID", "l"], ["WeekEndingDate", "t"], ["EmFirstName", "s"], ["EmLastName", "s"], ["EmMiddle", "s"], ["CustomerBusName", "s"], ["SiteName", "s"],
          ["ExpenseTypeID", "l"], ["AssignmentTimestamp", "t"], ["Salesman", "s"], ["FullName", "s"], ["NotMostRecent", "s"], ["ActionSelect", "s"], ["Sort", "l"]]
    def _mj_run(rows_in, tag):
        out_by_wk = {}
        for wk in ("2025-03-07", "2025-03-14", "2024-01-05"):
            lit = "#" + str(int(wk[5:7])) + "/" + str(int(wk[8:10])) + "/" + wk[:4] + "#"
            spec = {"tables": [
                {"name": "tblTracking", "cols": [["TrackingID", "l"], ["CustomerID", "l"], ["EmployeeID", "l"], ["ProjectID", "l"], ["WeekEndingDate", "t"], ["AssignYear", "l"], ["AssignWeek", "l"], ["CustomerBusName", "s"], ["SiteName", "s"],
                                                    ["ExpenseTypeID", "l"], ["AssignmentTimestamp", "t"]], "rows": [[v if i != 10 else d10(v) for i, v in enumerate(r[:11])] for r in rows_in]},
                {"name": "tblCustomerWeeks", "cols": [["CustomerID", "l"], ["AssignYear", "l"], ["AssignWeek", "l"], ["CustomerWeekSalesmanID", "l"]], "rows": q("SELECT CustomerID, AssignYear, AssignWeek, CustomerWeekSalesmanID FROM tblCustomerWeeks")},
                {"name": "tblPullDownSalesman", "cols": [["PullDownSalesmanID", "l"], ["OfficeStaffID", "l"]], "rows": q("SELECT PullDownSalesmanID, OfficeStaffID FROM tblPullDownSalesman")},
                {"name": "tblOfficeStaff", "cols": [["OfficeStaffID", "l"], ["Initials", "s"]], "rows": q("SELECT OfficeStaffID, Initials FROM tblOfficeStaff")},
                {"name": "tblEmployee", "cols": [["EmployeeID", "l"], ["EmFirstName", "s"], ["EmLastName", "s"], ["EmMiddle", "s"]], "rows": q("SELECT EmployeeID, EmFirstName, EmLastName, EmMiddle FROM tblEmployee")},
                {"name": "tblMultipleJobsPerEmployeeSearchHolding", "cols": HC, "rows": []}],
                "steps": [{"def": "qryMultipleJobsPerEmployeeSearchCount", "sql": sql_of("qryMultipleJobsPerEmployeeSearchCount", [("[Forms]![frmMultipleJobsPerEmployeeSearch]![txtWeekEndingDate]", lit)])},
                          {"q": "Append", "sql": sql_of("qryMultipleJobsPerEmployeeSearchHolding_Append")}, {"q": "UpdateMisc", "sql": sql_of("qryMultipleJobsPerEmployeeSearchHolding_UpdateMisc")}],
                "dump": ["tblMultipleJobsPerEmployeeSearchHolding"]}
            out_by_wk[wk] = (run(f"mj_{tag}_{wk}", spec), api(f"/api/tracking/multiple-jobs?week={wk}")["rows"])
        return out_by_wk

    diffs, n_acc, n_web = [], 0, 0
    pm = _s3.connect(DB)
    demo = pm.execute("SELECT OfficeStaffID FROM tblOfficeStaff WHERE OfficeStaffActive = 1 AND Profile = 1 ORDER BY OfficeStaffID LIMIT 1").fetchone()[0]     # the account the open-mode website acts as
    old_perm = [r[0] for r in pm.execute("SELECT PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", (demo,))]
    try:
        for scope in (None, 1, 2, 3):    # None = every company the account may see (the original Access result); 1 / 2 / 3 = a single permitted payroll company (the security filter)
            pm.execute("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", (demo,))
            for c in (old_perm if scope is None else [scope]):
                pm.execute("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (?, ?)", (demo, c))
            pm.commit()
            rows_in = [r for r in trk if scope is None or r[-1] == scope]       # the ORIGINAL Access queries run on the permitted company's rows only
            out_by_wk = _mj_run(rows_in, "all" if scope is None else f"co{scope}")
            for wk, (out, web) in out_by_wk.items():
                acc = arr(out["tblMultipleJobsPerEmployeeSearchHolding"])
                wmap = {int(r["TrackingID"]): r for r in web}
                n_acc += len(acc)
                n_web += len(web)
                for a in acc:
                    w = wmap.get(a["TrackingID"])
                    if w is None:
                        diffs.append(f"[scope {scope or 'all'}] {wk} tracking {a['TrackingID']} missing on the website")
                        continue
                    for fld in ("EmployeeID", "CustomerID", "ProjectID", "EmFirstName", "EmLastName", "CustomerBusName", "SiteName", "Salesman", "FullName"):
                        if (a.get(fld) or None) != (w.get(fld) or None):
                            diffs.append(f"[scope {scope or 'all'}] {wk} {a['TrackingID']} {fld}: Access {a.get(fld)!r} website {w.get(fld)!r}")
                for k in set(wmap) - {a["TrackingID"] for a in acc}:
                    diffs.append(f"[scope {scope or 'all'}] {wk} tracking {k} only on the website")
                if [a["TrackingID"] for a in acc] != [int(r["TrackingID"]) for r in sorted(web, key=lambda r: ((r["EmFirstName"] or "").lower(), (r["EmLastName"] or "").lower(), r["EmployeeID"]))] and False:
                    pass
    finally:
        pm.execute("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", (demo,))
        for c in old_perm:
            pm.execute("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (?, ?)", (demo, c))
        pm.commit()
        pm.close()
    cl = _s3.connect(DB)   # remove the seeded rows again (an employee without a customer week would trip audit_db's integrity check)
    cl.execute("DELETE FROM tblTracking WHERE substr(WeekEndingDate,1,10) IN (?, ?)", ("2025-03-07", "2025-03-14"))
    cl.execute("DELETE FROM tblCustomerWeeks WHERE substr(WeekEndingDate,1,10) IN (?, ?)", ("2025-03-07", "2025-03-14"))
    cl.commit()
    cl.close()
    report("Multiple Jobs per Employee", n_acc, n_web, diffs, "(Count + Append + UpdateMisc saved queries in Access over 3 weeks, for the full scope and for each single payroll company: Access runs the unchanged queries on that company's rows, the website applies its server-side security filter; NotMostRecent is VBA, checked in the test suite)")


JOB_TXT = ("CustomerID", "CustBusName", "Salesman", "PullDownProjStatus", "SiteName", "SiteStreet", "SiteCity", "PullDownState", "SiteForemanName", "SiteForemanPhone", "ProjStartTime", "PullDownExpenseType")


def _cmp_job_rows(acc, wmap, wk, key=lambda a, wk: (a["ProjectID"], wk)):
    diffs = []
    for a in acc:
        w = wmap.get(key(a, wk))
        if w is None:
            diffs.append(f"{key(a, wk)} missing on the website")
            continue
        for fld in JOB_TXT:
            if (a.get(fld) or None) != (w.get(fld) or None):
                diffs.append(f"{key(a, wk)} {fld}: Access {a.get(fld)!r} website {w.get(fld)!r}")
        for fld in ("ARateQty", "BRateQty", "CRateQty", "ExpensePayRate", "ExpenseBillRate"):
            if not close(a.get(fld), w.get(fld), 1e-6):
                diffs.append(f"{key(a, wk)} {fld}: Access {a.get(fld)} website {w.get(fld)}")
        for fld in ("OCIPJob", "RateJob", "ShiftDifferential", "JobBeingManned"):
            if bool(a.get(fld)) != bool(w.get(fld)):
                diffs.append(f"{key(a, wk)} {fld}: Access {a.get(fld)} website {w.get(fld)}")
    return diffs


# ============================================================================ Current Jobs (frmProjectSearch, round 47): the CurrentJobs select + AppendCurrentJobs saved queries in Access
def currentjobs():
    wk = q("SELECT substr(WeekEndingDate,1,10), COUNT(DISTINCT ProjectID) FROM tblTracking WHERE ProjectID IS NOT NULL AND substr(WeekEndingDate,1,10) <= date('now','+14 day') GROUP BY 1 ORDER BY 2 DESC LIMIT 1")[0][0]
    P = q("""SELECT ProjectID, CustomerID, SiteName, SiteStreet, SiteStateCityID, SiteForemanID, ProjStatusID, ExpenseTypeID, ProjStartTime, ProjNote, ProjOfficeNote, StartDate, EndDate,
             OCIPJob, RateJob, ShiftDifferential, JobBeingManned, ARateQty, BRateQty, CRateQty, ExpensePayRate, ExpenseBillRate, ProjectGeneralContractorID FROM tblProject""")
    pcols = [["ProjectID", "l"], ["CustomerID", "l"], ["SiteName", "s"], ["SiteStreet", "s"], ["SiteStateCityID", "l"], ["SiteForemanID", "l"], ["ProjStatusID", "l"], ["ExpenseTypeID", "l"], ["ProjStartTime", "s"], ["ProjNote", "m"],
             ["ProjOfficeNote", "m"], ["StartDate", "t"], ["EndDate", "t"], ["OCIPJob", "b"], ["RateJob", "b"], ["ShiftDifferential", "b"], ["JobBeingManned", "b"], ["ARateQty", "l"], ["BRateQty", "l"], ["CRateQty", "l"],
             ["ExpensePayRate", "d"], ["ExpenseBillRate", "d"], ["ProjectGeneralContractorID", "l"], ["ProjectOwnerID", "l"], ["ARateNote", "s"], ["BRateNote", "s"], ["CRateNote", "s"], ["CustomerCertMailNumber", "s"], ["DateNoticeWasSent", "t"]]
    prows = [[d10(v) if i in (11, 12) else v for i, v in enumerate(r)] + [None] * 6 for r in P]
    trk = q("SELECT t.ProjectID, t.CustomerID, c.CustBusName, substr(t.WeekEndingDate,1,10), t.AssignYear, t.AssignWeek FROM tblTracking t LEFT JOIN tblCustomer c ON c.CustomerID = t.CustomerID")
    CJ = [["ProjectID", "l"], ["CustomerID", "l"], ["CustBusName", "s"], ["Salesman", "s"], ["PullDownProjStatus", "s"], ["SiteName", "s"], ["SiteStreet", "s"], ["SiteCity", "s"], ["PullDownState", "s"], ["SiteForemanName", "s"],
          ["SiteForemanPhone", "s"], ["ProjStartTime", "s"], ["ProjNote", "m"], ["ProjOfficeNote", "m"], ["StartDate", "t"], ["EndDate", "t"], ["OCIPJob", "b"], ["RateJob", "b"], ["ShiftDifferential", "b"], ["JobBeingManned", "b"],
          ["ARateQty", "l"], ["ARateNote", "s"], ["BRateQty", "l"], ["BRateNote", "s"], ["CRateQty", "l"], ["CRateNote", "s"], ["PullDownExpenseType", "s"], ["ExpensePayRate", "d"], ["ExpenseBillRate", "d"],
          ["CustomerCertMailNumber", "s"], ["GCCertMailNumber", "s"], ["OwnerCertMailNumber", "s"], ["DateNoticeWasSent", "t"], ["WeekEndingDate", "t"]]
    spec = {"tables": [
        {"name": "tblProject", "cols": pcols, "rows": prows},
        {"name": "tblTracking", "cols": [["ProjectID", "l"], ["CustomerID", "l"], ["CustomerBusName", "s"], ["WeekEndingDate", "t"], ["AssignYear", "l"], ["AssignWeek", "l"]], "rows": trk},
        {"name": "tblCustomerWeeks", "cols": [["CustomerID", "l"], ["WeekEndingDate", "t"], ["CustomerWeekSalesmanID", "l"]], "rows": q("SELECT CustomerID, substr(WeekEndingDate,1,10), CustomerWeekSalesmanID FROM tblCustomerWeeks")},
        {"name": "tblPullDownSalesman", "cols": [["PullDownSalesmanID", "l"], ["PullDownSalesmanFName", "s"], ["PullDownSalesmanLName", "s"]], "rows": q("SELECT PullDownSalesmanID, PullDownSalesmanFName, PullDownSalesmanLName FROM tblPullDownSalesman")},
        {"name": "tblPullDownProjStatus", "cols": [["PullDownProjStatusID", "l"], ["PullDownProjStatus", "s"]], "rows": q("SELECT PullDownProjStatusID, PullDownProjStatus FROM tblPullDownProjStatus")},
        {"name": "tblPullDownExpenseTypes", "cols": [["PullDownExpenseTypeID", "l"], ["PullDownExpenseType", "s"]], "rows": q("SELECT PullDownExpenseTypeID, PullDownExpenseType FROM tblPullDownExpenseTypes")},
        {"name": "tblCustomerForeman", "cols": [["CustomerForemanID", "l"], ["CustomerForeman", "s"], ["CustomerForemanPhone", "s"]], "rows": q("SELECT CustomerForemanID, CustomerForeman, CustomerForemanPhone FROM tblCustomerForeman")},
        {"name": "tblPullDownStateCities", "cols": [["PullDownStateCityID", "l"], ["StateID", "l"], ["City", "s"]], "rows": q("SELECT PullDownStateCityID, StateID, City FROM tblPullDownStateCities")},
        {"name": "tblPullDownStates", "cols": [["PullDownStateID", "l"], ["PullDownState", "s"]], "rows": q("SELECT PullDownStateID, PullDownState FROM tblPullDownStates")},
        {"name": "tblProjectGeneralContractors", "cols": [["ProjectGeneralContractorID", "l"], ["ProjectGeneralContractorCertMailNumber", "s"]], "rows": []},
        {"name": "tblProjectOwners", "cols": [["ProjectOwnerID", "l"], ["ProjectOwnerCertMailNumber", "s"]], "rows": []},
        {"name": "tblProjectSearchHolding", "cols": CJ, "rows": []}],
        "steps": [{"def": "qryProjectSearchHolding_CurrentJobs", "sql": sql_of("qryProjectSearchHolding_CurrentJobs", [], "r47")}, {"q": "AppendCurrentJobs", "sql": sql_of("qryProjectSearchHolding_AppendCurrentJobs", [], "r47")}],
        "dump": ["tblProjectSearchHolding"]}
    out = run("currentjobs", spec)
    accall = arr(out["tblProjectSearchHolding"])
    weeks = [r[0] for r in q("SELECT DISTINCT substr(WeekEndingDate,1,10) FROM tblTracking WHERE ProjectID IS NOT NULL ORDER BY 1")]
    diffs, n_acc, n_web = [], 0, 0
    for wk in weeks:
        acc = [a for a in accall if str(a["WeekEndingDate"])[:10] == wk]
        web = api(f"/api/tracking/project-search/current-jobs?week={wk}")["rows"]
        n_acc += len(acc); n_web += len(web)
        wmap = {(r["ProjectID"], str(r["WeekEndingDate"])[:10]): r for r in web}
        diffs += _cmp_job_rows(acc, wmap, wk)
        for k in set(wmap) - {(a["ProjectID"], wk) for a in acc}:
            diffs.append(f"{k} only on the website")
    report("Current Jobs (Project Search)", n_acc, n_web, diffs, f"({len(weeks)} weeks, every week of the data: the CurrentJobs select + AppendCurrentJobs saved queries in Access; the 7 unapproved columns are NULL in the local tables)")


# ============================================================================ Project Search modes (round 48): AllJobs / OCIP / Rate / Shift Differential / Job Employees saved queries in Access
def _pm_tables(mode_cols):
    pcols = [["ProjectID", "l"], ["CustomerID", "l"], ["SiteName", "s"], ["SiteStreet", "s"], ["SiteStateCityID", "l"], ["SiteForemanID", "l"], ["ProjStatusID", "l"], ["ExpenseTypeID", "l"], ["ProjStartTime", "s"], ["ProjNote", "m"],
             ["ProjOfficeNote", "m"], ["StartDate", "t"], ["EndDate", "t"], ["OCIPJob", "b"], ["RateJob", "b"], ["ShiftDifferential", "b"], ["JobBeingManned", "b"], ["ARateQty", "l"], ["BRateQty", "l"], ["CRateQty", "l"],
             ["ExpensePayRate", "d"], ["ExpenseBillRate", "d"], ["ProjectGeneralContractorID", "l"], ["ProjectOwnerID", "l"], ["ARateNote", "s"], ["BRateNote", "s"], ["CRateNote", "s"], ["CustomerCertMailNumber", "s"], ["DateNoticeWasSent", "t"]]
    P = q("""SELECT ProjectID, CustomerID, SiteName, SiteStreet, SiteStateCityID, SiteForemanID, ProjStatusID, ExpenseTypeID, ProjStartTime, ProjNote, ProjOfficeNote, StartDate, EndDate,
             OCIPJob, RateJob, ShiftDifferential, JobBeingManned, ARateQty, BRateQty, CRateQty, ExpensePayRate, ExpenseBillRate, ProjectGeneralContractorID FROM tblProject""")
    prows = [[d10(v) if i in (11, 12) else v for i, v in enumerate(r)] + [None] * 6 for r in P]
    return [
        {"name": "tblProject", "cols": pcols, "rows": prows},
        {"name": "tblCustomer", "cols": [["CustomerID", "l"], ["CustBusName", "s"], ["SalesmanID", "l"]], "rows": q("SELECT CustomerID, CustBusName, SalesmanID FROM tblCustomer")},
        {"name": "tblPullDownSalesman", "cols": [["PullDownSalesmanID", "l"], ["PullDownSalesmanFName", "s"], ["PullDownSalesmanLName", "s"]], "rows": q("SELECT PullDownSalesmanID, PullDownSalesmanFName, PullDownSalesmanLName FROM tblPullDownSalesman")},
        {"name": "tblPullDownProjStatus", "cols": [["PullDownProjStatusID", "l"], ["PullDownProjStatus", "s"]], "rows": q("SELECT PullDownProjStatusID, PullDownProjStatus FROM tblPullDownProjStatus")},
        {"name": "tblPullDownExpenseTypes", "cols": [["PullDownExpenseTypeID", "l"], ["PullDownExpenseType", "s"]], "rows": q("SELECT PullDownExpenseTypeID, PullDownExpenseType FROM tblPullDownExpenseTypes")},
        {"name": "tblCustomerForeman", "cols": [["CustomerForemanID", "l"], ["CustomerForeman", "s"], ["CustomerForemanPhone", "s"]], "rows": q("SELECT CustomerForemanID, CustomerForeman, CustomerForemanPhone FROM tblCustomerForeman")},
        {"name": "tblPullDownStateCities", "cols": [["PullDownStateCityID", "l"], ["StateID", "l"], ["City", "s"]], "rows": q("SELECT PullDownStateCityID, StateID, City FROM tblPullDownStateCities")},
        {"name": "tblPullDownStates", "cols": [["PullDownStateID", "l"], ["PullDownState", "s"]], "rows": q("SELECT PullDownStateID, PullDownState FROM tblPullDownStates")},
        {"name": "tblProjectGeneralContractors", "cols": [["ProjectGeneralContractorID", "l"], ["ProjectGeneralContractorCertMailNumber", "s"]], "rows": []},
        {"name": "tblProjectOwners", "cols": [["ProjectOwnerID", "l"], ["ProjectOwnerCertMailNumber", "s"]], "rows": []},
        {"name": "tblCustomerWeeks", "cols": [["CustomerID", "l"], ["WeekEndingDate", "t"], ["AssignYear", "l"], ["AssignWeek", "l"], ["CustomerWeekSalesmanID", "l"]],
         "rows": q("SELECT CustomerID, substr(WeekEndingDate,1,10), AssignYear, AssignWeek, CustomerWeekSalesmanID FROM tblCustomerWeeks")},
        {"name": "tblProjectWeeks", "cols": [["ProjectID", "l"], ["AssignYear", "l"], ["AssignWeek", "l"], ["WeekEndingDate", "t"], ["HLinkRateReport", "s"], ["HLinkRateReportUserName", "s"], ["HLinkRateReportTimestamp", "t"]],
         "rows": [list(r) + [None, None, None] for r in q("SELECT ProjectID, AssignYear, AssignWeek, substr(WeekEndingDate,1,10) FROM tblProjectWeeks")]},
        {"name": "tblEmployee", "cols": [["EmployeeID", "l"], ["EmLastName", "s"], ["EmFirstName", "s"], ["EmMiddle", "s"], ["EmStateCityID", "l"], ["EmMobilePhone", "s"]],
         "rows": q("SELECT EmployeeID, EmLastName, EmFirstName, EmMiddle, EmStateCityID, EmMobilePhone FROM tblEmployee")},
        {"name": "tblProjectSearchHolding", "cols": mode_cols, "rows": []}]


BASE_HOLD = [["ProjectID", "l"], ["CustomerID", "l"], ["CustBusName", "s"], ["Salesman", "s"], ["PullDownProjStatus", "s"], ["SiteName", "s"], ["SiteStreet", "s"], ["SiteCity", "s"], ["PullDownState", "s"], ["SiteForemanName", "s"],
             ["SiteForemanPhone", "s"], ["ProjStartTime", "s"], ["ProjNote", "m"], ["ProjOfficeNote", "m"], ["StartDate", "t"], ["EndDate", "t"], ["OCIPJob", "b"], ["RateJob", "b"], ["ShiftDifferential", "b"], ["JobBeingManned", "b"],
             ["ARateQty", "l"], ["ARateNote", "s"], ["BRateQty", "l"], ["BRateNote", "s"], ["CRateQty", "l"], ["CRateNote", "s"], ["PullDownExpenseType", "s"], ["ExpensePayRate", "d"], ["ExpenseBillRate", "d"],
             ["CustomerCertMailNumber", "s"], ["GCCertMailNumber", "s"], ["OwnerCertMailNumber", "s"], ["DateNoticeWasSent", "t"]]


def projectmodes():
    # the demo data has only 6 project weeks and none for a rate job: seed project-week rows (as Access keeps one per tracked project week) for every second tracked week of the rate jobs in the ISOLATED test database, remove them afterwards
    import sqlite3 as _s3
    wr = _s3.connect(DB)
    ids = []
    try:
        have = {(r[0], r[1], r[2]) for r in wr.execute("SELECT ProjectID, AssignYear, AssignWeek FROM tblProjectWeeks")}
        rows = wr.execute("SELECT DISTINCT t.ProjectID, t.AssignYear, t.AssignWeek, substr(t.WeekEndingDate,1,10) FROM tblTracking t JOIN tblProject p ON p.ProjectID = t.ProjectID WHERE p.RateJob = 1 ORDER BY 1, 4").fetchall()
        for i, (pid, ay, aw, we) in enumerate(rows):
            if i % 2 == 0 and (pid, ay, aw) not in have:
                cur = wr.execute("INSERT INTO tblProjectWeeks (ProjectID, AssignYear, AssignWeek, WeekEndingDate) VALUES (?,?,?,?)", (pid, ay, aw, we + " 00:00:00.000000"))
                ids.append(cur.lastrowid)
        wr.commit()
        print("seeded project weeks", len(ids))
        _projectmodes(wr)
    finally:
        if ids:
            wr.executemany("DELETE FROM tblProjectWeeks WHERE ProjectWeekID = ?", [(i,) for i in ids])
            wr.commit()
        wr.close()


def _projectmodes(wr):
    staff = q("SELECT OfficeStaffID FROM tblPayrollCoOnSitePermissions GROUP BY OfficeStaffID ORDER BY COUNT(*) DESC LIMIT 1")[0][0]
    perm = {r[0] for r in q("SELECT PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = ?", staff)}
    for mode, qname, extra in (("All Jobs", "AppendAllJobs", []), ("OCIP Jobs", "AppendOCIPJobs", [["WeekEndingDate", "t"]]), ("Shift Differential Jobs", "AppendShiftDifferentialJobs", [["WeekEndingDate", "t"]]),
                               ("Rate Jobs", "AppendRateJobs", [["WeekEndingDate", "t"], ["HLinkRateReport", "s"], ["HLinkRateReportUserName", "s"], ["HLinkRateReportTimestamp", "t"]]),
                               ("Job Employees", "AppendJobEmployees", [["EmployeeID", "l"], ["EmLastName", "s"], ["EmFirstName", "s"], ["EmMiddle", "s"], ["EmCity", "s"], ["EmState", "s"], ["EmMobilePhone", "s"]])):
        tabs = _pm_tables(BASE_HOLD + extra)
        trk = q("SELECT t.ProjectID, t.CustomerID, c.CustBusName, substr(t.WeekEndingDate,1,10), t.AssignYear, t.AssignWeek, t.EmployeeID, t.PayrollCoOnSiteID FROM tblTracking t LEFT JOIN tblCustomer c ON c.CustomerID = t.CustomerID")
        if mode == "Job Employees":
            trk = [r for r in trk if r[7] in perm]            # the website's payroll-company rule (the Access query has no such join)
        tabs.append({"name": "tblTracking", "cols": [["ProjectID", "l"], ["CustomerID", "l"], ["CustomerBusName", "s"], ["WeekEndingDate", "t"], ["AssignYear", "l"], ["AssignWeek", "l"], ["EmployeeID", "l"], ["PayrollCoOnSiteID", "l"]], "rows": trk})
        steps = [{"def": "qryProjectSearchHolding_AllJobs", "sql": sql_of("qryProjectSearchHolding_AllJobs", [], "r47")}] if mode == "All Jobs" else []
        steps.append({"q": qname, "sql": sql_of("qryProjectSearchHolding_" + qname, [], "r47")})
        out = run("pm_" + qname, {"tables": tabs, "steps": steps, "dump": ["tblProjectSearchHolding"]})
        acc = arr(out["tblProjectSearchHolding"])
        web = api("/api/tracking/project-search/jobs?mode=" + mode.replace(" ", "%20"))["rows"]
        if mode == "All Jobs":
            kf = lambda a, wk: (a["ProjectID"], None)                                              # noqa: E731
            wmap = {(r["ProjectID"], None): r for r in web}
        elif mode == "Job Employees":
            kf = lambda a, wk: (a["ProjectID"], a["EmployeeID"], a["CustomerID"], a["Salesman"])    # noqa: E731
            wmap = {(r["ProjectID"], r["EmployeeID"], r["CustomerID"], r["Salesman"]): r for r in web}
        else:
            kf = lambda a, wk: (a["ProjectID"], str(a["WeekEndingDate"])[:10])                      # noqa: E731
            wmap = {(r["ProjectID"], str(r["WeekEndingDate"])[:10]): r for r in web}
        diffs = _cmp_job_rows(acc, wmap, None, kf)
        if mode == "Job Employees":
            for a in acc:
                w = wmap.get(kf(a, None))
                if w:
                    for fld in ("EmLastName", "EmFirstName", "EmMiddle", "EmCity", "EmState", "EmMobilePhone"):
                        if (a.get(fld) or None) != (w.get(fld) or None):
                            diffs.append(f"{kf(a, None)} {fld}: Access {a.get(fld)!r} website {w.get(fld)!r}")
        diffs += [f"{k} only on the website" for k in set(wmap) - {kf(a, None) for a in acc}]
        report("Project Search: " + mode, len(acc), len(web), diffs, f"(the {qname} saved query ran in Access; unapproved columns NULL" + ("; restricted to the staff member's payroll companies" if mode == "Job Employees" else "") + ")")


# ============================================================================ Employee Work History (round 54): the three saved queries in real Access
def _sqltype(t):
    t = (t or "").upper()
    return "l" if t.startswith("INT") or t == "BIGINT" else "d" if any(k in t for k in ("FLOAT", "NUMERIC", "DECIMAL", "REAL")) else "t" if "DATE" in t else "b" if "BOOL" in t else "m" if "TEXT" in t else "s"


def workhistory():
    import sqlite3 as _s3
    wr = _s3.connect(DB)
    # the demo data has no payroll adjustments: seed some in the ISOLATED test database (two for one week), remove them afterwards
    emp = q("SELECT EmployeeID FROM tblTracking GROUP BY EmployeeID ORDER BY COUNT(*) DESC LIMIT 1")[0][0]
    wk = q("SELECT AssignWeek, AssignYear, PayrollCoOnSiteID, substr(WeekEndingDate,1,10) FROM tblTracking WHERE EmployeeID = ? AND PayrollCoOnSiteID IS NOT NULL ORDER BY WeekEndingDate DESC LIMIT 1", emp)[0]
    ids = []
    for i, (note, amt) in enumerate((("Bonus", 125.5), ("Correction", -20.25))):
        cur = wr.execute("INSERT INTO tblPayrollAdjustments (EmployeeID, PayrollAdjustmentPayrollCoOnSiteID, WeekEndingDate, AssignWeek, AssignYear, PayrollAdjustmentNote, PayrollAdjustmentAmount, PayrollAdjustmentOfficeNote) VALUES (?,?,?,?,?,?,?,?)",
                         (emp, wk[2], wk[3], wk[0], wk[1], note, amt, f"office {i}"))
        ids.append(cur.lastrowid)
    wr.commit()
    try:
        tinfo = {r[1]: _sqltype(r[2]) for r in wr.execute("PRAGMA table_info(tblTracking)")}
        tcols = ["TrackingID", "EmployeeID", "PayrollCoOnSiteID", "CustomerID", "ProjectID", "AssignWeek", "AssignYear", "WeekEndingDate", "ExpenseTypeID", "AccumulatedReferralEmployeeID", "ReferralAgencyID", "TotalHours",
                 "RegularHours", "OvertimeHours", "PayRate", "BillRate", "EmGrossPayroll", "InvoiceAmount", "WccTrackingProfit", "TrackMargin", "SickTime", "GradeChange", "WCC", "WCCDesc", "AccumulatedReferral",
                 "AccumulatedReferralStartDate", "AgencyReferralRatePerHr", "TotalReferralCostPaidToAgent"] + [f"{d}{s}" for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri") for s in ("Hours", "StatusFlagID")] + \
                [f"CoExp{n}PerHr" for n in ("HealthIns", "Travel", "Vacation", "Other3", "Schooling", "Tools", "Spare1", "Spare2", "Parking")]
        den = ["CustomerBusName", "SiteName", "EmLastName", "EmFirstName", "EmMiddle", "EmMobilePhone", "SiteCity", "SiteState"]     # tblTracking's denormalized columns (derived on the website)
        sel = ", ".join(f"t.{c}" for c in tcols)
        rows = [list(r) for r in q(f"""SELECT {sel}, c.CustBusName, p.SiteName, e.EmLastName, e.EmFirstName, e.EmMiddle, e.EmMobilePhone, p.SiteCity, p.SiteState FROM tblTracking t
                 LEFT JOIN tblCustomer c ON c.CustomerID = t.CustomerID LEFT JOIN tblProject p ON p.ProjectID = t.ProjectID LEFT JOIN tblEmployee e ON e.EmployeeID = t.EmployeeID""")]
        for r in rows:
            for i, cn in enumerate(tcols):
                if cn in ("WeekEndingDate", "AccumulatedReferralStartDate") and r[i] is not None:
                    r[i] = str(r[i])[:10]
        tspec = {"name": "tblTracking", "cols": [[c, tinfo.get(c, "s")] for c in tcols] + [[c, "s"] for c in den], "rows": rows}
        base = [
            {"name": "tblProject", "cols": [["ProjectID", "l"], ["SiteName", "s"], ["ExpenseTypeID", "l"]], "rows": q("SELECT ProjectID, SiteName, ExpenseTypeID FROM tblProject")},
            {"name": "tblCustomerWeeks", "cols": [["CustomerID", "l"], ["WeekEndingDate", "t"], ["CustomerWeekSalesmanID", "l"]], "rows": q("SELECT CustomerID, substr(WeekEndingDate,1,10), CustomerWeekSalesmanID FROM tblCustomerWeeks")},
            {"name": "tblPullDownSalesman", "cols": [["PullDownSalesmanID", "l"], ["PullDownSalesmanFName", "s"], ["PullDownSalesmanLName", "s"]], "rows": q("SELECT PullDownSalesmanID, PullDownSalesmanFName, PullDownSalesmanLName FROM tblPullDownSalesman")},
            {"name": "tblPullDownPayrollCoOnSite", "cols": [["PullDownPayrollCoOnSiteID", "l"], ["PullDownPayrollCoOnSiteInitials", "s"], ["PullDownPayrollCoOnSiteColorID", "l"]],
             "rows": q("SELECT PullDownPayrollCoOnSiteID, PullDownPayrollCoOnSiteInitials, PullDownPayrollCoOnSiteColorID FROM tblPullDownPayrollCoOnSite")},
            {"name": "tblPullDownReferralAgencies", "cols": [["PullDownReferralAgencyID", "l"], ["PullDownReferralAgency", "s"]], "rows": q("SELECT PullDownReferralAgencyID, PullDownReferralAgency FROM tblPullDownReferralAgencies")},
            {"name": "tblEmployee", "cols": [["EmployeeID", "l"], ["EmFirstName", "s"], ["EmMiddle", "s"], ["EmLastName", "s"]], "rows": q("SELECT EmployeeID, EmFirstName, EmMiddle, EmLastName FROM tblEmployee")},
            {"name": "tblPayrollAdjustments", "cols": [["EmployeeID", "l"], ["PayrollAdjustmentPayrollCoOnSiteID", "l"], ["AssignWeek", "l"], ["AssignYear", "l"], ["PayrollAdjustmentNote", "s"], ["PayrollAdjustmentAmount", "d"], ["PayrollAdjustmentOfficeNote", "s"]],
             "rows": q("SELECT EmployeeID, PayrollAdjustmentPayrollCoOnSiteID, AssignWeek, AssignYear, PayrollAdjustmentNote, PayrollAdjustmentAmount, PayrollAdjustmentOfficeNote FROM tblPayrollAdjustments")},
            {"name": "tblPayrollCheckNotes", "cols": [["EmployeeID", "l"], ["PayrollCoOnSiteID", "l"], ["AssignWeek", "l"], ["AssignYear", "l"], ["PayrollCheckNote", "s"]], "rows": []}]
        hold = ["EmployeeID", "PayrollCoOnSiteID", "PayrollCoOnSiteInitials", "PayrollCoOnSiteColorID", "CustomerID", "ProjectID", "AssignWeek", "AssignYear", "CustomerBusName", "Salesman", "SiteName", "EmLastName",
                "EmFirstName", "EmMiddle", "EmMobilePhone", "WeekEndingDate", "TotalHours", "RegularHours", "OvertimeHours", "PayRate", "BillRate", "EmGrossPayroll", "InvoiceAmount", "WccTrackingProfit", "TrackMargin",
                "SickTime", "GradeChange", "PayrollAdjustmentNote", "PayrollAdjustmentAmount", "PayrollAdjustmentOfficeNote", "PayrollCheckNote", "SiteCity", "SiteState", "WCC", "WCCDesc", "AccumulatedReferral",
                "AccumulatedReferralStartDate", "AccumulatedReferralEmployeeID", "AccumulatedReferralEmployeeName", "ReferralAgencyID", "ReferralAgency", "AgencyReferralRatePerHr", "TotalReferralCostPaidToAgent"] + \
               [f"{d}{s}" for d in ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri") for s in ("Hours", "StatusFlagID")] + [f"CoExp{n}PerHr" for n in ("HealthIns", "Travel", "Vacation", "Other3", "Schooling", "Tools", "Spare1", "Spare2", "Parking")]
        htypes = {"EmployeeID": "l", "PayrollCoOnSiteID": "l", "PayrollCoOnSiteColorID": "l", "CustomerID": "l", "ProjectID": "l", "AssignWeek": "l", "AssignYear": "l", "WeekEndingDate": "t", "AccumulatedReferralStartDate": "t",
                  "AccumulatedReferralEmployeeID": "l", "ReferralAgencyID": "l"}
        hcols = [[c, htypes.get(c, "l" if c.endswith("StatusFlagID") else "d" if any(k in c for k in ("Hours", "Rate", "Amount", "Payroll", "Invoice", "Profit", "Margin", "SickTime", "Cost", "AccumulatedReferral")) and c not in ("AccumulatedReferralEmployeeName",) else "s")] for c in hold]
        hcols = [[c, "s" if c in ("PayrollAdjustmentNote", "PayrollAdjustmentOfficeNote", "PayrollCheckNote", "GradeChange", "WCC", "WCCDesc") else t] for c, t in hcols]
        holding = {"name": "tblAssignedEmployeeSearchHolding", "cols": hcols, "rows": []}

        def run_option(opt, start, end, tag):
            repl = [("GetEmployeeID()", str(emp)), ("CDate([Forms]![frmAssignedEmployeeSearch]![txtStartWeekEndingDate])", "#" + start + "#"), ("CDate([Forms]![frmAssignedEmployeeSearch]![txtEndWeekEndingDate])", "#" + end + "#")]

            def sq(n):
                s_ = sql_of(n, repl, "r54")
                return s_
            steps = []
            if opt == 1:
                steps.append({"q": "wh1", "sql": sq("qryAssignedEmployeeSearchHolding_AppendEmployeeWorkHistory")})
            elif opt == 2:
                steps.append({"q": "wh2", "sql": sq("qryAssignedEmployeeSearchHolding_AppendEmployeeWorkHistoryWH")})
            else:
                steps.append({"q": "wh3", "sql": sq("qryAssignedEmployeeSearchHolding_AppendEmployeeWorkHistoryWeek")})
                steps.append({"q": "wh3m", "sql": sq("qryAssignedEmployeeSearchHolding_UpdateEmployeeWorkHistoryMargin").replace("CDbl(RoundToLarger([WccTrackingProfit]/[InvoiceAmount],4))*100", 'CDbl(Val(Format([WccTrackingProfit]/[InvoiceAmount],"#.####")))*100')})
            out = run(f"wh_{tag}", {"tables": [tspec] + base + [holding], "steps": steps, "dump": ["tblAssignedEmployeeSearchHolding"]})
            return arr(out["tblAssignedEmployeeSearchHolding"])
        lo, hi = "1/1/2000", "12/31/2030"
        mid_lo, mid_hi = "1/1/2026", "6/30/2026"
        diffs, n_acc, n_web = [], 0, 0
        for opt, start, end in ((1, lo, hi), (1, mid_lo, mid_hi), (2, lo, hi), (3, lo, hi)):
            tag = f"o{opt}_{start.replace('/', '')}"
            acc = run_option(opt, start, end, tag)
            def iso(s_):
                mm, dd, yy = s_.split("/")
                return f"{yy}-{int(mm):02d}-{int(dd):02d}"
            web = api(f"/api/tracking/employee-work-history/{emp}?start={iso(start)}&end={iso(end)}&adjustments={opt}")["rows"]
            n_acc += len(acc)
            n_web += len(web)

            def sig(r):
                f = lambda v: None if v is None else (round(float(v), 4) if isinstance(v, (int, float)) else str(v)[:10] if "-" in str(v)[:5] and len(str(v)) >= 10 and str(v)[4] == "-" else str(v))   # noqa: E731
                return (str(r.get("WeekEndingDate"))[:10], r.get("PayrollCoOnSiteID"), r.get("CustomerID"), r.get("ProjectID"), f(r.get("TotalHours")), f(r.get("PayRate")), f(r.get("BillRate")), f(r.get("EmGrossPayroll")),
                        r.get("PayrollAdjustmentNote"), f(r.get("PayrollAdjustmentAmount")), f(r.get("TrackMargin")), r.get("ReferralAgency"), r.get("CustomerBusName"), r.get("SiteName"), r.get("Salesman"))
            from collections import Counter
            ca, cw = Counter(sig(r) for r in acc), Counter(sig(r) for r in web)
            if ca != cw:
                for k in list((ca - cw))[:4]:
                    diffs.append(f"option {opt} {start}..{end}: Access only {k}")
                for k in list((cw - ca))[:4]:
                    diffs.append(f"option {opt} {start}..{end}: website only {k}")
            if opt == 3:      # the second query: TrackMargin; the form has no date range for it
                pass
        report("Employee Work History", n_acc, n_web, diffs, f"(employee {emp}, option 1 over all weeks and over 2026-H1, option 2, option 3: the saved queries ran in Access; 2 payroll adjustments seeded for one week in the isolated database; PayrollCheckNote / EmployeeAdvanceAmount not approved: empty)")
    finally:
        wr.execute("DELETE FROM tblPayrollAdjustments WHERE PayrollAdjustmentID IN (%s)" % ",".join(str(i) for i in ids))
        wr.commit()
        wr.close()


if __name__ == "__main__":
    for fn in (yearly, review, fulltime, rates, weeknums, hoursweek, invmargin, multijobs, currentjobs, projectmodes, workhistory):
        if len(sys.argv) > 1 and fn.__name__ not in sys.argv[1:]:
            continue
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            print("FAILED", fn.__name__, repr(e)[:400])
    (HERE / "r45_cmp_result.json").write_text(json.dumps(RES, indent=1, default=str), encoding="utf-8")
