"""Round 45 release check on the ISOLATED real-data rehearsal mirror (local PostgreSQL loaded with the approved 85-table / 958-column export of Computer 27's copy): the nine new forms in
real-data mode - production shape, writes refused, restricted columns never read, payroll-company permissions applied. Counts only (no names, no amounts).
python release_real_r45.py pg_real_1 RMV"""
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEW = Path(r"C:\Users\Comp-27-User\Documents\MC-Labor-AI-Automation\backend")
run_dir = HERE / sys.argv[1]
import pgserver

lg = logging.getLogger("pgserver")
lg.handlers, lg.propagate = [logging.NullHandler()], False
server = pgserver.get_server(str(run_dir / "data"))
PG = (server.get_uri().rsplit("/", 1)[0] + "/mirror_real_rehearsal").replace("postgresql://", "postgresql+psycopg://", 1)
SCENARIO = r'''
import json, os, re, sys, time
sys.path.insert(0, os.getcwd())
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app import models as m
from app.database import SessionLocal
out = {}
with TestClient(app, raise_server_exceptions=False) as c:
    r = c.post("/api/auth/login", json={"username": os.environ["REHEARSAL_INITIALS"], "password": "Local-Rehearsal-Pass-1"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    out["health"] = {k: v for k, v in c.get("/api/health").json().items() if k in ("writes", "site_mode", "schema_tables", "database")}
    out["mapped_on_real_data"] = {"EmployeeBRow(EmployeeExcludeFromReports)": m.EmployeeBRow is not None, "HealthInsuranceNotes column": getattr(m.EmployeePayrollCoOnSite, "EmployeePayrollCoOnSiteHealthInsuranceNotes", None) is not None}
    with SessionLocal() as s:
        me = s.execute(select(m.OfficeStaff).where(m.OfficeStaff.Initials == os.environ["REHEARSAL_INITIALS"])).scalars().first()
        permitted = {p for (p,) in s.execute(select(m.PayrollCoOnSitePermission.PayrollCoOnSiteID).where(m.PayrollCoOnSitePermission.OfficeStaffID == me.OfficeStaffID)).all()}
        all_pcos = {p for (p,) in s.execute(select(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteID)).all()}
    out["permissions"] = {"payroll_cos_total": len(all_pcos), "permitted_for_this_staff": len(permitted)}
    weeks = c.get("/api/tracking/weeks", headers=h).json()["weeks"]
    week = next(w for w in weeks[:12] if c.get(f"/api/tracking/edit-screen?week={w}", headers=h).json()["rows"])
    year = date.today().year

    def call(name, path, key="rows"):
        t = time.time()
        rr = c.get(path, headers=h)
        j = rr.json() if rr.headers.get("content-type", "").startswith("application/json") else {}
        out.setdefault("routes", {})[name] = {"status": rr.status_code, "rows": len(j.get(key, [])) if isinstance(j, dict) else None, "seconds": round(time.time() - t, 1), "kb_decoded": round(len(rr.content) / 1024), "content_encoding": rr.headers.get("content-encoding"), "blocked": bool(j.get("blocked")) if isinstance(j, dict) else None}
        return j
    inv = call("invoices-by-week", f"/api/tracking/invoices-by-week?start={week}")
    call("margin-by-week", f"/api/tracking/margin-by-week?start={week}")
    cw = call("check-weekly-rates", f"/api/tracking/check-weekly-rates?week={week}")
    hw = call("employee-hours week", f"/api/tracking/employee-hours?kind=week&year={year}")
    hm = call("employee-hours month", f"/api/tracking/employee-hours?kind=month&year={year}&hours_type=Total%20Hours")
    call("yearly-revenue", "/api/tracking/yearly-revenue")
    er = call("employee-reviews", "/api/tracking/employee-reviews?weeks_assigned=true")
    ft = call("full-time-employees-by-month", f"/api/tracking/full-time-employees-by-month?year={year}")
    call("active-customers", f"/api/tracking/active-customers?week={week}")
    call("wcc-on-site", f"/api/tracking/wcc-on-site?week={week}")
    call("multiple-jobs", f"/api/tracking/multiple-jobs?week={week}")
    for md in ("All Jobs", "OCIP Jobs", "Rate Jobs", "Shift Differential Jobs", "Job Employees"):
        t0 = time.time()
        pj = call("project-" + md.lower().replace(" ", "-"), "/api/tracking/project-search/jobs?mode=" + md.replace(" ", "%20"))
        out.setdefault("project_search_modes", {})[md] = {"rows": len(pj["rows"]), "unapproved_empty": all(r[k] is None for r in pj["rows"] for k in pj["unavailable"]), "seconds": round(time.time() - t0, 1)}
    for nm, path in (("onsite-search", f"/api/tracking/onsite-search?start={week}&end={week}"), ("employee-hours", "/api/tracking/employee-hours?kind=week&year=2026"),
                     ("full-time-by-month", "/api/tracking/full-time-employees-by-month?year=2026")):
        call(nm, path)
    qs = c.get("/api/tracking/empl-quick-search", headers=h)
    qrows = qs.json() if qs.status_code == 200 else []
    from app.report_forms import permitted_pcos as _A, feature_pcos as _F
    with SessionLocal() as _s:
        me = _s.execute(select(m.OfficeStaff).where(m.OfficeStaff.Initials == os.environ["REHEARSAL_INITIALS"])).scalars().first()
        eff = _A(_s, me) & _F(_s, me)
        comp = {}
        for e_, p_ in _s.execute(select(m.EmployeePayrollCoOnSite.EmployeeID, m.EmployeePayrollCoOnSite.PayrollCoOnSiteID)).all():
            comp.setdefault(e_, set()).add(p_)
    out["quick_search"] = {"status": qs.status_code, "rows": len(qrows), "effective_companies": sorted(eff),
                           "every_row_permitted_or_without_company": all(r["EmployeeID"] not in comp or comp[r["EmployeeID"]] & eff for r in qrows)}
    if qrows:
        pc = c.get(f"/api/tracking/empl-quick-search/pcos/{qrows[0]['EmployeeID']}", headers=h)
        out["quick_search"]["pcos_only_permitted"] = all(x["PayrollCoOnSiteID"] in eff for x in pc.json())
    from datetime import date as _dd, timedelta as _td
    wk53 = week
    ars = {}
    for nm, path in (("job_app", "/api/tracking/assigned-search?mode=job_app"), ("mls", "/api/tracking/assigned-search?mode=mls"),
                     ("email", f"/api/tracking/assigned-search/mode?mode=Email%20Addresses&week={wk53}"), ("licenses", f"/api/tracking/assigned-search/mode?mode=Employee%20Licenses&week={wk53}"),
                     ("smart_phone", f"/api/tracking/assigned-search/mode?mode=Smart%20Phone&week={wk53}"), ("attendance", f"/api/tracking/assigned-search/mode?mode=Attendance&week={wk53}&work_date={wk53}"),
                     ("deleted", f"/api/tracking/assigned-search/mode?mode=Deleted%20Employees%20Tracking&week={wk53}&current_week_vs=Last%2012%20Months")):
        t0 = time.time()
        r_ = c.get(path, headers=h)
        j_ = r_.json() if r_.status_code == 200 else {}
        rows_ = j_.get("rows", [])
        ars[nm] = {"status": r_.status_code, "rows": len(rows_), "only_permitted_companies": all(x.get("PayrollCoOnSiteID") in eff for x in rows_), "seconds": round(time.time() - t0, 1)}
    out["assigned_search_modes"] = ars
    lv = {}
    for nm, path in (("sick", "/api/tracking/sick-hours?year=2026"), ("vacation", "/api/tracking/vacation-hours?year=2026")):
        r_ = c.get(path, headers=h)
        j_ = r_.json() if r_.status_code == 200 else {}
        lv[nm] = {"status": r_.status_code, "rows": len(j_.get("rows", [])), "blocked": bool(j_.get("blocked")), "only_permitted_companies": all(x.get("PayrollCoOnSiteID") in eff for x in j_.get("rows", [])),
                  "unapproved_columns_empty": all(x.get(k) is None for x in j_.get("rows", []) for k in j_.get("unavailable_columns", []))}
    out["leave_reports"] = lv
    ed = c.get(f"/api/tracking/employee-data-entry/{qrows[0]['EmployeeID']}", headers=h) if qrows else None
    out["employee_data_entry"] = {"status": ed.status_code if ed else None, "no_sensitive_keys": bool(ed) and not any(k in ed.json() for k in ("SSNum", "EmAddress", "BaseSalary"))}
    wi = c.get("/api/tracking/wcc-payroll-report/init", headers=h)
    out["wcc_report_init"] = {"status": wi.status_code, "closed_on_real_data": wi.status_code == 403}
    cj = call("current-jobs", f"/api/tracking/project-search/current-jobs?week={week}")
    out["current_jobs_unapproved_columns_empty"] = all(r[k] is None for r in cj["rows"] for k in cj["unavailable"])
    t = time.time()
    dr = c.get(f"/api/tracking/assigned-search/deleted-report?week={week}&current_week_vs=Last%2012%20Months", headers=h)
    out["deleted_report"] = {"status": dr.status_code, "html": dr.headers.get("content-type", "").startswith("text/html"), "kb": round(len(dr.content) / 1024), "seconds": round(time.time() - t, 1)}
    ip = c.get("/api/tracking/tracking-search/customers", headers=h)
    out["invoice_payment_tables_mapped"] = {"tblCustomerPayments": any(getattr(m, n, None) is not None for n in ("CustomerPayment",)), "tblDeposits": getattr(m, "Deposit", None) is not None}
    out["permission_effect"] = {"check_rates_only_permitted": all(x["PayrollCoOnSiteID"] in permitted for x in cw["rows"]), "check_rates_combo_only_permitted": all(p["id"] in permitted for p in cw["payroll_cos"]),
                                "hours_only_permitted": all(x["PayrollCoOnSiteID"] in permitted for x in hw["rows"] + hm["rows"]), "hours_combo_only_permitted": all(p["id"] in permitted for p in hw["payroll_cos"])}
    out["full_time_blocked_message_present"] = bool(ft.get("blocked"))
    out["review_health_notes_all_empty"] = all(x["EmployeePayrollCoOnSiteHealthInsuranceNotes"] is None for x in er["rows"])
    out["review_weeks_assigned_filled"] = sum(1 for x in er["rows"] if x["FirstWeekAssigned"])
    wr = c.post("/api/tracking/check-weekly-rates/salesman", headers=h, json={"customer_id": 1, "week_ending": week, "salesman_id": None})
    out["salesman_write_refused"] = {"status": wr.status_code, "refused": wr.status_code in (403, 423)}
    bad = []
    for name, v in out["routes"].items():
        if v["status"] >= 500:
            bad.append(name)
    out["server_errors"] = bad
print(json.dumps(out, default=str))
'''
env = {**os.environ, "DATA_SOURCE": "staging", "STAGING_DATABASE_URL": PG, "WEB_AUTH_DATABASE_URL": PG, "JWT_SECRET": "real-rehearsal-secret-not-the-demo-value",
       "WEB_ADMINS": sys.argv[2], "REHEARSAL_INITIALS": sys.argv[2], "ACCESS_MODE": "login", "ANTHROPIC_API_KEY": "", "MCLABOR_ENV_FILE": "none", "SEED_ON_STARTUP": "false",
       "SITE_MODE": "search-only", "SYNC_API_KEY": "q" * 48, "UPLOAD_API_KEY": "r" * 48, "SYNC_EXPECTED_SOURCE": "COMP-27/McLabor via Access export"}
for k in ("DATABASE_URL", "STAGING_DB_SERVER", "DB_SHAPE", "REQUIRED_SCHEMA_JSON", "SCHEMA_CSV_DIR", "PYTHONPATH", "SITE_PASSWORD_HASH", "SITE_DEFAULT_USER", "FACE_SHEET_ENABLED"):
    env.pop(k, None)
script = run_dir / "release_r45.py"
script.write_text(SCENARIO, encoding="utf-8")
p = subprocess.run([sys.executable, str(script)], cwd=NEW, env=env, capture_output=True, text=True, timeout=3000)
print(json.dumps(json.loads(p.stdout.strip().splitlines()[-1]), indent=1) if p.returncode == 0 else "FAILED\n" + p.stderr[-3000:])
