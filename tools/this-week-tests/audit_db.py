"""Acceptance audit - database outcomes on the ISOLATED demo database (mclabor_audit_demo.db).
Each workflow is driven through the same backend calls the This Week screens make; the database file is then read
directly (read-only) and the rows are compared with the Access rules, computed here independently of the website code.
Writes audit_db.json next to this script."""
import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
import json
import sqlite3
import sys
import urllib.request
from datetime import date, timedelta

BE = "http://127.0.0.1:8000"
DB = sys.argv[1]
OUT = []


def rec(area, check, ok, detail="", finding=None):
    OUT.append({"area": area, "check": check, "result": "PASS" if ok else "FAIL", "detail": str(detail)[:300], "finding": finding})
    print(f"  [{'PASS' if ok else 'FAIL'}] {area}: {check} {str(detail)[:150]}")


def api(path, method="GET", body=None):
    req = urllib.request.Request(BE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            t = r.read().decode()
            return json.loads(t) if t else None
    except urllib.error.HTTPError as e:
        return {"_status": e.code, **(json.loads(e.read() or b"{}") or {})}


def q(sql, *a):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return con.execute(sql, a).fetchall()
    finally:
        con.close()


def one(sql, *a):
    r = q(sql, *a)
    return r[0][0] if r else None


def counts():
    return {t: one(f"SELECT COUNT(*) FROM {t}") for t in ("tblTracking", "tblAlerts", "tblCustomerWeeks", "tblProjectWeeks", "tblEmployeeNotes",
                                                         "tblPayrollAdjustments", "tblPullDownReferralAgencies")}


def delta(a, b):
    return {k: b[k] - a[k] for k in a if b[k] != a[k]}


def friday(d):
    return d + timedelta(days=(4 - d.weekday()) % 7)


def ww(d):
    from datetime import date as _d
    jan1 = _d(d.year, 1, 1)
    first_sat = jan1 - timedelta(days=(jan1.weekday() + 2) % 7)    # weeks start Saturday (DatePart ww, vbSaturday)
    return (d - first_sat).days // 7 + 1, d.year


def dups():
    return {
        "customer weeks": q("SELECT CustomerID, AssignWeek, AssignYear, COUNT(*) FROM tblCustomerWeeks GROUP BY 1,2,3 HAVING COUNT(*)>1"),
        "project weeks": q("SELECT ProjectID, AssignWeek, AssignYear, COUNT(*) FROM tblProjectWeeks GROUP BY 1,2,3 HAVING COUNT(*)>1"),
    }


# ------------------------------------------------------------------ fixtures from the seeded demo data
active = one("SELECT PullDownProjStatusID FROM tblPullDownProjStatus WHERE PullDownProjStatus='Active'")
cust_rows = q("""SELECT c.CustomerID, c.CustContractWith_PayrollCoID FROM tblCustomer c WHERE c.CustStatusID != 2 AND IFNULL(c.FutureSales,0)=0
                 AND c.CustContractWith_PayrollCoID IS NOT NULL
                 AND EXISTS (SELECT 1 FROM tblCustomerBillRates b WHERE b.CustomerID=c.CustomerID)
                 AND EXISTS (SELECT 1 FROM tblProject p WHERE p.CustomerID=c.CustomerID AND p.ExpenseTypeID IS NULL AND p.ProjStatusID=?)
                 ORDER BY c.CustomerID""", active)
(A, coA), (B, _) = cust_rows[0], cust_rows[1]
pA = one("SELECT ProjectID FROM tblProject WHERE CustomerID=? AND ExpenseTypeID IS NULL AND ProjStatusID=? ORDER BY SiteName LIMIT 1", A, active)
pB = one("SELECT ProjectID FROM tblProject WHERE CustomerID=? AND ExpenseTypeID IS NULL AND ProjStatusID=? ORDER BY SiteName LIMIT 1", B, active)
pco = one("SELECT PullDownPayrollCoOnSiteID FROM tblPullDownContractWith_PayrollCoOnSite WHERE PullDownContractWith_PayrollCoID=?", coA)
grades = {r[0]: r[1] for r in q("SELECT PullDownGradeID, PullDownGrade FROM tblPullDownGrades")}
rates = {r[0]: r[1] for r in q("SELECT BillRateGrade, BillRate FROM tblCustomerBillRates WHERE CustomerID=?", A)}
W = friday(date.today() + timedelta(weeks=80))
emp = one("""SELECT e.EmployeeID FROM tblEmployee e WHERE e.BaseSalary IS NOT NULL AND e.EmGradeID IS NOT NULL
             AND NOT EXISTS (SELECT 1 FROM tblTracking t WHERE t.EmployeeID=e.EmployeeID AND t.WeekEndingDate LIKE ?) ORDER BY e.EmployeeID""", f"{W.isoformat()}%")
e_sal, e_grade = q("SELECT BaseSalary, EmGradeID FROM tblEmployee WHERE EmployeeID=?", emp)[0]
gname = grades.get(e_grade)

# ================================================================== 1. New Assignment
c0 = counts()
r = api("/api/tracking/new-assignment", "POST", {"week": W.isoformat(), "customer_id": A, "project_id": pA, "start_day": 3,
                                                  "employees": [{"employee_id": emp, "payroll_co_on_site_id": pco}], "confirm_no_wcc": True, "isg_override": True})
c1 = counts()
tid = r["created"][0]
row = q("""SELECT SatStatusFlagID,SunStatusFlagID,MonStatusFlagID,TueStatusFlagID,SatHours,PayRate,OTPayRate,BillRate,Grade,GradeChange,WCC,
           CustomerID,ProjectID,AssignmentUserName FROM tblTracking WHERE TrackingID=?""", tid)[0]
pw = one("SELECT w.PullDownWCC FROM tblProject p LEFT JOIN tblPullDownWCC w ON w.PullDownWCCID=p.ProjectWCCID WHERE p.ProjectID=?", pA)
d = delta(c0, c1)
rec("New Assignment", "exactly one tblTracking row and one alert added (no extra rows)", d.get("tblTracking") == 1 and d.get("tblAlerts") == 1, d)
rec("New Assignment", "customer week + project week exist once for the week", one("SELECT COUNT(*) FROM tblCustomerWeeks WHERE CustomerID=? AND WeekEndingDate LIKE ?", A, f"{W.isoformat()}%") == 1
    and one("SELECT COUNT(*) FROM tblProjectWeeks WHERE ProjectID=? AND WeekEndingDate LIKE ?", pA, f"{W.isoformat()}%") == 1)
rec("New Assignment", "start Mon: Sat/Sun = 5, Mon = 1, Tue blank, hours Null", row[:5] == (5, 5, 1, None, None), row[:5])
rec("New Assignment", "PayRate = employee BaseSalary, OT = x1.5 (qryTrackingNewAssignment_UpdateEmployee)",
    abs(row[5] - e_sal) < 1e-9 and abs(row[6] - e_sal * 1.5) < 1e-6, (row[5], row[6], e_sal))
exp_bill = rates.get(gname)
rec("New Assignment", "Grade = GradeChange = employee grade; BillRate = customer bill rate for that grade (Null if none)",
    row[8] == gname == row[9] and ((row[7] is None and exp_bill is None) or (row[7] is not None and exp_bill is not None and abs(row[7] - exp_bill) < 1e-9)),
    (row[8], row[9], row[7], exp_bill))
rec("New Assignment", "WCC copied from the job", row[10] == pw, (row[10], pw))
rec("New Assignment", "employee status set to Assigned", one("SELECT s.PullDownEmployeeStatus FROM tblEmployee e JOIN tblPullDownEmployeeStatus s ON s.PullDownEmployeeStatusID=e.EmEmployeeStatusID WHERE e.EmployeeID=?", emp) in ("Assigned", "On Assignment"))
alert = one("SELECT Alert FROM tblAlerts ORDER BY AlertID DESC LIMIT 1")
mon = W - timedelta(days=4)
rec("New Assignment", "alert text 'Mon mm/dd/yyyy <name> at <job> for <customer>'", alert.startswith(f"Mon {mon:%m/%d/%Y} "), alert)

# same employee, same job, same week again (Access: the Assign checks warn 'already assigned', Override is allowed)
r2 = api("/api/tracking/new-assignment", "POST", {"week": W.isoformat(), "customer_id": A, "project_id": pA, "start_day": 3,
                                                   "employees": [{"employee_id": emp, "payroll_co_on_site_id": pco}], "confirm_no_wcc": True, "isg_override": True})
dupn = one("SELECT COUNT(*) FROM tblTracking WHERE EmployeeID=? AND ProjectID=? AND WeekEndingDate LIKE ?", emp, pA, f"{W.isoformat()}%")
chk = api("/api/tracking/employee-assignment-search/check", "POST", {"customer_id": A, "project_id": pA, "status_mode": 1,
                                                                      "keys": [f"{emp}-{pco}"]})
rec("New Assignment", "re-assigning the same employee/job/week: the Assign check warns 'already assigned' before it can happen",
    "already assigned" in (chk.get("issues") or ""), chk.get("issues", "")[-160:],
    finding="A second identical assignment IS created when the warning is overridden (Access behaves the same: CreateJobAssignment has no duplicate check). "
            f"Rows for that employee/job/week now: {dupn}.")
if "created" in r2:
    api(f"/api/tracking/{r2['created'][0]}", "DELETE")   # remove the audit's deliberate duplicate again

# ================================================================== 2. Add Future Assignments
fut = api(f"/api/tracking/future-assignments?week={W.isoformat()}&ids={tid}")["rows"]
offered = sorted({x["WeekEndingDate"] for x in fut})
unl = sorted({r[0][:10] for r in q("SELECT WeekEndingDate FROM tblCustomerWeeks WHERE IFNULL(WeekLocked,0)=0 AND WeekEndingDate > ?", W.isoformat() + " 23")})
rec("Add Future", "offers every later unlocked week (qryCustomerWeeks_Unlocked)", offered == unl, f"{len(offered)} offered vs {len(unl)} unlocked")
if not offered:   # make two later unlocked weeks (for this customer) so the flow can be exercised
    for k in (1, 2):
        fw = W + timedelta(weeks=k)
        aw, ay = ww(fw)
        api("/api/tracking/new-assignment", "POST", {"week": fw.isoformat(), "customer_id": B, "project_id": pB, "start_day": 1,
                                                    "employees": [{"employee_id": one("SELECT MIN(EmployeeID) FROM tblEmployee"), "payroll_co_on_site_id": pco}],
                                                    "confirm_no_wcc": True, "isg_override": True})
    fut = api(f"/api/tracking/future-assignments?week={W.isoformat()}&ids={tid}")["rows"]
    offered = sorted({x["WeekEndingDate"] for x in fut})
picks = [{"tracking_id": tid, "week_ending": w} for w in offered[:2]]
c2 = counts()
r3 = api("/api/tracking/future-assignments", "POST", {"picks": picks})
c3 = counts()
rec("Add Future", f"'{len(picks)} future assignments were added.' and exactly {len(picks)} rows", r3.get("message") == f"{len(picks)} future assignments were added."
    and delta(c2, c3).get("tblTracking") == len(picks), (r3.get("message"), delta(c2, c3)))
src = q("SELECT PayRate, OTPayRate, BillRate, BillRateOT, Grade, WCC, CustomerID, ProjectID, EmployeeID, PayrollCoOnSiteID FROM tblTracking WHERE TrackingID=?", tid)[0]
for nid, w in zip(r3.get("created", []), offered[:2]):
    nrow = q("""SELECT PayRate, OTPayRate, BillRate, BillRateOT, Grade, WCC, CustomerID, ProjectID, EmployeeID, PayrollCoOnSiteID,
                SatStatusFlagID, SunStatusFlagID, MonStatusFlagID, SatHours, WeekEndingDate FROM tblTracking WHERE TrackingID=?""", nid)[0]
    rec("Add Future", f"copy for {w}: same employee/job/payroll co/rates, Sat = 1, other days blank, no hours",
        nrow[:10] == src and nrow[10:14] == (1, None, None, None) and nrow[14][:10] == w, nrow)
again = {x["WeekEndingDate"] for x in api(f"/api/tracking/future-assignments?week={W.isoformat()}&ids={tid}")["rows"]}
rec("Add Future", "weeks already added are not offered again (no duplicates)", not (set(offered[:2]) & again))
rec("Add Future", "empty selection refused: 'Please select some assignments to add.'",
    api("/api/tracking/future-assignments", "POST", {"picks": []}).get("detail") == "Please select some assignments to add.")

# ================================================================== 3. Editing hours (DoCalculations)
v = api(f"/api/tracking/{tid}")
c4 = counts()
api(f"/api/tracking/{tid}", "PUT", {"MonHours": 8, "TueHours": 10, "WedHours": 12, "ThuHours": 12, "FriHours": 8})
h = q("SELECT TotalHours, RegularHours, OvertimeHours, PayRate, OTPayRate, BillRate, BillRateOT, InvoiceAmount, EmGrossPayroll FROM tblTracking WHERE TrackingID=?", tid)[0]
tot, reg, ot = 50.0, 40.0, 10.0
exp_inv = round(reg * (h[5] or 0) + ot * (h[6] or 0), 2) if h[5] is not None and h[6] is not None else (round(reg * h[5], 2) if h[5] is not None else 0)
exp_gross = round(reg * h[3] + ot * h[4], 2)
rec("Edit hours", "Total 50, Regular 40, Overtime 10 (DoCalculations)", (h[0], h[1], h[2]) == (tot, reg, ot), h[:3])
rec("Edit hours", "EmGrossPayroll = Reg x Pay + OT x OT pay", abs((h[8] or 0) - exp_gross) < 0.005, (h[8], exp_gross))
rec("Edit hours", "InvoiceAmount = Reg x Bill + OT x Bill OT (Null rate -> that part 0)", abs((h[7] or 0) - exp_inv) < 0.005, (h[7], exp_inv))
rec("Edit hours", "an edit changes no other table", delta(c4, counts()) == {}, delta(c4, counts()))
bad = api(f"/api/tracking/{tid}", "PUT", {"MonHours": 25})
rec("Edit hours", "25 hours in a day refused", bad.get("_status") == 422, bad.get("detail"))

# ================================================================== 4. Day status flags (StatusFlag_BeforeUpdate / AfterUpdate)
flags = {r[1]: r[0] for r in q("SELECT PullDownStatusFlagID, PullDownStatusFlag FROM tblPullDownStatusFlag")}
c5 = counts()
ns = flags.get("N")
if ns:
    api(f"/api/tracking/{tid}", "PUT", {"WedStatusFlagID": ns})
    note = q("SELECT EmployeeNoteTypeID, EmployeeNoteCustomerID FROM tblEmployeeNotes WHERE EmployeeID=? ORDER BY EmployeeNoteID DESC LIMIT 1", emp)
    rec("Day flags", "No Show (office flag 2) adds a Regular Day No Show note (type 4) for the customer",
        ns == 2 and note and note[0] == (4, A), (ns, note), finding=None if ns == 2 else "Demo flag IDs differ from the office's; checked by ID rule")
ld = api(f"/api/tracking/{tid}", "PUT", {"ThuStatusFlagID": 8})
rec("Day flags", "LD refused ('You may not change a status flag to LD.')", (ld.get("detail") or "").startswith("You may not change a status flag to LD."), ld.get("detail"))
rec("Day flags", "Access text is exactly 'You may not change a status flag to LD.'", ld.get("detail") == "You may not change a status flag to LD.", ld.get("detail"),
    finding="The website appends ' (Use End to set the Last Day.)' to the Access message")

# ================================================================== 5. History Update
hu = api(f"/api/tracking/{tid}/history-update")
c6 = counts()
api(f"/api/tracking/{tid}", "PUT", {"expected_version": hu["version"], "PayRate": 31.0, "OTPayRate": 46.5, "WccTracking": 1.4, "WccCode": 1.3})
h2 = q("SELECT PayRate, OTPayRate, WccTracking, WccCode, EmGrossPayroll, CostPerHrWithOhWccTracking FROM tblTracking WHERE TrackingID=?", tid)[0]
rec("History Update", "rates and WCC % saved to the assignment", h2[:4] == (31.0, 46.5, 1.4, 1.3), h2[:4])
rec("History Update", "recalculated: gross = 40 x 31 + 10 x 46.5; cost/hr = 31 x 1.4", abs(h2[4] - (40 * 31 + 10 * 46.5)) < 0.005 and abs(h2[5] - 31 * 1.4) < 1e-6, h2[4:])
rec("History Update", "changes only that assignment", delta(c6, counts()) == {}, delta(c6, counts()))

# ================================================================== 6. Transfer
cand = api(f"/api/tracking/transfer/candidates?week={W.isoformat()}&customer_id={A}&project_id={pA}")
c7 = counts()
tr = api("/api/tracking/transfer", "POST", {"week": W.isoformat(), "from_customer_id": A, "from_project_id": pA, "end_day": 4,
                                             "to_customer_id": B, "to_project_id": pB, "start_day": 5,
                                             "employees": [{"employee_id": emp, "payroll_co_on_site_id": pco}]})
c8 = counts()
old = q("SELECT TueStatusFlagID, WedStatusFlagID, ThuStatusFlagID, FriStatusFlagID FROM tblTracking WHERE TrackingID=?", tid)[0]
new = q("SELECT SatStatusFlagID, SunStatusFlagID, MonStatusFlagID, TueStatusFlagID, WedStatusFlagID, ThuStatusFlagID, CustomerID, ProjectID, PayRate, BillRate "
        "FROM tblTracking WHERE TrackingID=?", tr["created"][0])[0]
rec("Transfer", "candidate list holds the employee", any(c["EmployeeID"] == emp for c in cand))
rec("Transfer", "+1 assignment, +2 alerts, nothing else on tracking", delta(c7, c8).get("tblTracking") == 1 and delta(c7, c8).get("tblAlerts") == 2, delta(c7, c8))
rec("Transfer", "old row: Tue = LD 8, Wed-Fri = 5 (the Wed No Show is overwritten as in Access)", old == (8, 5, 5, 5), old)
rec("Transfer", "new row on B: Sat-Tue = 5, Wed = FD 1, Thu blank", new[:6] == (5, 5, 5, 5, 1, None) and new[6:8] == (B, pB), new)
# Access (frmTransferEmployee.cmdTransferEmployee_Click) inserts the new tblTracking row WITHOUT GradeChange, and
# qryTracking_UpdateCustomerBillRates_Refresh joins customer B's rates on GradeChange: so the new row's BillRate is the rate of
# its OWN GradeChange (Null -> Null), whatever rates customer B happens to hold for the employee's grade. (The earlier check compared
# the BillRate with B's rate for the employee's grade, which only held while B had no rate for that grade: an intermittent FAIL.)
new_gc = one("SELECT GradeChange FROM tblTracking WHERE TrackingID=?", tr["created"][0])
rates_b = {r[0]: r[1] for r in q("SELECT BillRateGrade, BillRate FROM tblCustomerBillRates WHERE CustomerID=?", B)}
eb = rates_b.get(new_gc) if new_gc is not None else None
rec("Transfer", "new row: PayRate from the employee, BillRate from customer B's rate for the row's own GradeChange", new[8] == e_sal and new[9] == eb, (new[8], e_sal, new[9], eb, new_gc))
rec("Transfer", "new row GradeChange is Null (the Access Transfer insert does not set it)", new_gc is None, new_gc)
rec("Transfer", "customer B Active, its week exists once", one("SELECT CustStatusID FROM tblCustomer WHERE CustomerID=?", B) == 1
    and one("SELECT COUNT(*) FROM tblCustomerWeeks WHERE CustomerID=? AND WeekEndingDate LIKE ?", B, f"{W.isoformat()}%") == 1)

# ================================================================== 7. Referral Agency rename
ra = q("SELECT TrackingID, ReferralAgencyID FROM tblTracking WHERE ReferralAgencyID IS NOT NULL LIMIT 1")
if ra:
    rt, aid = ra[0]
    users = one("SELECT COUNT(*) FROM tblTracking WHERE ReferralAgencyID=?", aid)
    c9 = counts()
    api(f"/api/tracking/{rt}/referral-agency-name", "PUT", {"name": "Audit Agency Name"})
    rec("Referral Agency", "the agency row is renamed; no row added; every assignment of that agency shows the new name",
        one("SELECT PullDownReferralAgency FROM tblPullDownReferralAgencies WHERE PullDownReferralAgencyID=?", aid) == "Audit Agency Name"
        and delta(c9, counts()) == {}, f"{users} assignments use it")

# ================================================================== 8. Notes, live check
c10 = counts()
nid = api(f"/api/tracking/employee-notes/{emp}", "POST", {"type_id": 5, "note": "Audit note"}).get("EmployeeNoteID")
nrow = q("SELECT EmployeeNoteTypeID, EmployeeNote, EmployeeNoteUserName, EmployeeNoteTimestamp FROM tblEmployeeNotes WHERE EmployeeNoteID=?", nid)[0]
rec("Notes", "a note row with type, text, initials and timestamp", nrow[0] == 5 and nrow[1] == "Audit note" and nrow[2] and nrow[3], nrow)
api(f"/api/tracking/employee-notes/{emp}/delete", "POST", {"ids": [nid]})
rec("Notes", "delete removes exactly that row", delta(c10, counts()) == {})
lc = api("/api/tracking/assigned-search/live-check?send=true", "POST", {"tracking_ids": [tr["created"][0]]})
adj = q("SELECT PayrollAdjustmentNote, PayrollAdjustmentAmount FROM tblPayrollAdjustments ORDER BY PayrollAdjustmentID DESC LIMIT 1")
rec("Send Live Check", "one 'Send Live Check' adjustment of 0 and SendLiveCheckColor Red on the employee's week",
    lc.get("message", "").startswith("Send Live Check has been set") and adj and adj[0] == ("Send Live Check", 0)
    and one("SELECT COUNT(*) FROM tblTracking WHERE EmployeeID=? AND AssignWeek=(SELECT AssignWeek FROM tblTracking WHERE TrackingID=?) AND IFNULL(SendLiveCheckColor,'')<>'Red'",
            emp, tr["created"][0]) == 0, (lc, adj))
api("/api/tracking/assigned-search/live-check?send=false", "POST", {"tracking_ids": [tr["created"][0]]})

# ================================================================== integrity
dd = dups()
rec("Integrity", "no duplicate customer weeks or project weeks anywhere", not dd["customer weeks"] and not dd["project weeks"], dd)
orph = one("SELECT COUNT(*) FROM tblTracking t WHERE NOT EXISTS (SELECT 1 FROM tblCustomerWeeks w WHERE w.CustomerID=t.CustomerID AND w.AssignWeek=t.AssignWeek AND w.AssignYear=t.AssignYear)")
rec("Integrity", "every assignment has its customer week", orph == 0, orph)

json.dump(OUT, open(sys.argv[2], "w", encoding="utf-8"), indent=1, default=str)
print(f"{sum(1 for o in OUT if o['result'] == 'PASS')}/{len(OUT)} passed")
