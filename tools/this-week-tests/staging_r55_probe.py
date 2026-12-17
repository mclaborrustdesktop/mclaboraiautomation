"""Round 55: release-candidate rehearsal on the ISOLATED real-data mirror (local PostgreSQL = Computer 27's approved 85-table export), production-shaped configuration.

    python staging_r55.py <pg run dir> <backend code dir> <shared|individual> <initials,initials | ALL | SAMPLE> <out.json>

shared     : ACCESS_MODE=passcode, the shared password, no gateway identity (what Ray has today) -> status of every probe route
individual : ACCESS_MODE=passcode + Cloudflare-style verified identity (local RSA keys replace Cloudflare's published keys; everything else is the production code path) with
             REQUIRE_GATEWAY_IDENTITY / REQUIRE_INDIVIDUAL_IDENTITY on -> every listed person unlocks as themselves and the probe routes are called with their own session
Counts and statuses only (no names, no amounts).
"""
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
run_dir = HERE / sys.argv[1]
CODE = Path(sys.argv[2])
MODE, PEOPLE, OUT = sys.argv[3], sys.argv[4], sys.argv[5]
import pgserver

lg = logging.getLogger("pgserver")
lg.handlers, lg.propagate = [logging.NullHandler()], False
server = pgserver.get_server(str(run_dir / "data"))
PG = (server.get_uri().rsplit("/", 1)[0] + "/mirror_real_rehearsal").replace("postgresql://", "postgresql+psycopg://", 1)
SCENARIO = r'''
import json, os, sys, time
sys.path.insert(0, os.getcwd())
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from app.main import app
from app import models as m, cloudflare_access, sitepass
from app.config import settings
from app.database import SessionLocal
from app.security import hash_password

MODE, PEOPLE = os.environ["R55_MODE"], os.environ["R55_PEOPLE"]
PW = "Staging-Rehearsal-Pass-2026"
settings.site_password_hash = hash_password(PW)
settings.site_lock_failures = 100000
TEAM, AUD = "mclabor.cloudflareaccess.com", "aud-staging-rehearsal"
tok = None
if MODE == "individual":
    import jwt as pyjwt
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    class Jw:
        def get_signing_key_from_jwt(self, t):
            return type("K", (), {"key": priv.public_key()})()
    cloudflare_access._jwk_client = lambda issuer: Jw()
    settings.gateway_platform = "cloudflare-access"; settings.cloudflare_access_team_domain = TEAM; settings.cloudflare_access_aud = AUD
    settings.require_gateway_identity = True; settings.require_individual_identity = True
    def tok(email):
        now = int(time.time())
        return pyjwt.encode({"email": email, "aud": AUD, "iss": "https://" + TEAM, "iat": now, "exp": now + 900}, pem, algorithm="RS256", headers={"kid": "k"})
with SessionLocal() as _s0:
    _ini = [i for (i,) in _s0.execute(select(m.OfficeStaff.Initials).where(m.OfficeStaff.OfficeStaffActive.is_(True))).all() if i]
settings.web_users = ",".join(_ini)                     # rehearsal: everyone active is on the access list (production's list is Ray's to confirm)
settings.access_seat_limit = 1000
sitepass.clear()
out = {"mode": MODE, "people": {}, "shared": {}}

def probes(c, h, ctx):
    wk, yr, cust, proj, trk, emp, hc = ctx["week"], ctx["year"], ctx["customer"], ctx["project"], ctx["tracking"], ctx["employee"], ctx["hdr"]
    d = date.fromisoformat(wk)
    return {
        "edit-screen (main screen)": f"/api/tracking/edit-screen?week={wk}",
        "weeks": "/api/tracking/weeks",
        "show-controls": "/api/tracking/show-controls?form=frmTrackingEdit",
        "job-info": f"/api/tracking/job-info/{proj}",
        "employees-on-job": f"/api/tracking/employees-on-job?project_id={proj}",
        "customer-document contract": f"/api/tracking/customer-document/contract?customer_id={cust}",
        "menu documents (customer)": f"/api/menu/documents/customer/{cust}",
        "menu documents (tracking)": f"/api/menu/documents/tracking/{trk}",
        "timesheet-file": f"/api/tracking/timesheet-file/{trk}/HLinkTimesheet",
        "face-sheet": f"/api/tracking/employee-face-sheet/{emp}?check=true",
        "check-weekly-rates": f"/api/tracking/check-weekly-rates?week={wk}",
        "employee-hours week": f"/api/tracking/employee-hours?kind=week&year={yr}",
        "employee-hours month": f"/api/tracking/employee-hours?kind=month&year={yr}",
        "full-time-by-month": f"/api/tracking/full-time-employees-by-month?year={yr}",
        "onsite-search": f"/api/tracking/onsite-search?start={d - timedelta(days=28)}&end={wk}",
        "job-employees": "/api/tracking/project-search/jobs?mode=Job%20Employees",
        "project-search all jobs": "/api/tracking/project-search/jobs?mode=All%20Jobs",
        "current-jobs": f"/api/tracking/project-search/current-jobs?week={wk}",
        "multiple-jobs": f"/api/tracking/multiple-jobs?week={wk}",
        "quick-search": "/api/tracking/empl-quick-search",
        "wcc-payroll-report init": "/api/tracking/wcc-payroll-report/init",
        "sick-hours": f"/api/tracking/sick-hours?year={yr}",
        "vacation-hours": f"/api/tracking/vacation-hours?year={yr}",
        "employee-data-entry": f"/api/tracking/employee-data-entry/{emp}",
        "employee-work-history": f"/api/tracking/employee-work-history/{emp}?adjustments=2",
        "duplicate-mobile-phone": f"/api/tracking/duplicate-mobile-phone/{emp}",
        "assigned-search attendance": f"/api/tracking/assigned-search/mode?mode=Attendance&week={wk}&work_date={wk}",
        "assigned-search email": f"/api/tracking/assigned-search/mode?mode=Email%20Addresses&week={wk}",
        "assigned-search job_app": "/api/tracking/assigned-search?mode=job_app",
        "assigned-search mls": "/api/tracking/assigned-search?mode=mls",
        "invoices-by-week": f"/api/tracking/invoices-by-week?start={wk}",
        "yearly-revenue": "/api/tracking/yearly-revenue",
        "active-customers": f"/api/tracking/active-customers?week={wk}",
        "employee-reviews": "/api/tracking/employee-reviews?weeks_assigned=true",
        "tracking list (unscoped)": "/api/tracking?page=1&size=5",
        "dashboard employees": "/api/employees?page=1&size=5",
        "customers": "/api/customers?page=1&size=5",
    }

with TestClient(app, raise_server_exceptions=False) as c:
    with SessionLocal() as s:
        staff = s.execute(select(m.OfficeStaff).where(m.OfficeStaff.OfficeStaffActive.is_(True))).scalars().all()
        emails = {}
        for o in staff:
            e = (o.OfficeStaffEmail or "").strip().lower()
            if e:
                emails.setdefault(e, []).append(o.OfficeStaffID)
        out["staff_active"] = len(staff)
        out["staff_with_unique_email"] = sum(1 for o in staff if (o.OfficeStaffEmail or "").strip() and len(emails[(o.OfficeStaffEmail or "").strip().lower()]) == 1)
        out["staff_without_email"] = sum(1 for o in staff if not (o.OfficeStaffEmail or "").strip())
        out["staff_shared_email"] = sum(1 for o in staff if (o.OfficeStaffEmail or "").strip() and len(emails[(o.OfficeStaffEmail or "").strip().lower()]) > 1)
        sm_staff = {x for (x,) in s.execute(select(m.PullDownSalesman.OfficeStaffID).where(m.PullDownSalesman.OfficeStaffID.isnot(None))).all()}
        A = {}
        for sid, pid in s.execute(select(m.PayrollCoOnSitePermission.OfficeStaffID, m.PayrollCoOnSitePermission.PayrollCoOnSiteID)).all():
            A.setdefault(sid, set()).add(pid)
        fe = {f.FeatureID: int(f.ControlName) for f in s.query(m.Feature).filter(m.Feature.ObjectName == "Payroll Company On Site") if f.ControlName and f.ControlName.isdigit()}
        F = {}
        for sid, fid in s.execute(select(m.OfficeStaffPermission.OfficeStaffID, m.OfficeStaffPermission.FeatureID)).all():
            if fid in fe:
                F.setdefault(sid, set()).add(fe[fid])
        fin = {f.FeatureID for f in s.query(m.Feature).filter(m.Feature.ObjectName.ilike("%financ%"))}
        people = []
        for o in staff:
            e = (o.OfficeStaffEmail or "").strip().lower()
            people.append({"id": o.OfficeStaffID, "initials": o.Initials, "email": e, "unique": bool(e) and len(emails[e]) == 1, "salesman": o.OfficeStaffID in sm_staff,
                           "A": sorted(A.get(o.OfficeStaffID, set())), "F": sorted(F.get(o.OfficeStaffID, set())), "effective": sorted(A.get(o.OfficeStaffID, set()) & F.get(o.OfficeStaffID, set()))})
        out["matrix"] = [{k: v for k, v in p.items() if k != "email"} for p in people]
        ridx = {p["initials"]: p for p in people}
    # shared-passcode session as it is today: the shared site record (SITE_DEFAULT_USER)
    def session(email=None, ip="203.0.113.7"):
        hdr = {"X-Forwarded-For": ip, "User-Agent": "r55"}
        if email:
            hdr["Cf-Access-Jwt-Assertion"] = tok(email)
        r = c.post("/api/auth/unlock", json={"password": PW}, headers=hdr)
        if r.status_code != 200:
            return None, r.status_code, hdr
        h = {"Authorization": "Bearer " + r.json()["access_token"]}
        if email:
            h["Cf-Access-Jwt-Assertion"] = tok(email)
        return h, 200, hdr
    base = None
    if MODE == "shared":
        h, st, _ = session()
        out["shared"]["unlock_status"] = st
        base = h
    else:
        first = next(p for p in people if p["unique"] and p["effective"])
        base, st, _ = session(first["email"])
    wk = None
    weeks = c.get("/api/tracking/weeks", headers=base).json()["weeks"]
    wk = next(w for w in weeks[:12] if c.get(f"/api/tracking/edit-screen?week={w}", headers=base).json().get("rows"))
    er = c.get(f"/api/tracking/edit-screen?week={wk}", headers=base).json()["rows"][0]
    with SessionLocal() as s:
        proj = s.execute(select(m.Tracking.ProjectID, m.Tracking.CustomerID, m.Tracking.TrackingID, m.Tracking.EmployeeID).where(m.Tracking.TrackingID == er["tracking_id"])).first()
        eid = s.execute(select(m.EmployeePayrollCoOnSite.EmployeeID).limit(1)).scalar()
    ctx = {"week": wk, "year": date.today().year, "project": proj[0], "customer": proj[1], "tracking": proj[2], "employee": proj[3] or eid, "hdr": None}
    plist = probes(c, base, ctx)
    out["probe_names"] = list(plist)
    SLOW = {"assigned-search job_app", "assigned-search mls", "quick-search", "employee-reviews", "yearly-revenue"}
    def run(h, only_fast):
        res = {}
        for name, path in plist.items():
            if only_fast and name in SLOW:
                continue
            t = time.time()
            r = c.get(path, headers=h)
            res[name] = {"status": r.status_code, "seconds": round(time.time() - t, 1)}
            try:
                j = r.json()
                if isinstance(j, dict) and "rows" in j and isinstance(j["rows"], list):
                    res[name]["rows"] = len(j["rows"])
            except Exception:
                pass
        return res
    if MODE == "shared":
        out["shared"]["routes"] = run(base, False)
    else:
        sel = [p for p in people if p["unique"]] if PEOPLE == "ALL" else [p for p in people if p["unique"] and (p["initials"] in PEOPLE.split(",") or PEOPLE == "SAMPLE")]
        if PEOPLE == "SAMPLE":
            sel = sel[:0] + [p for p in people if p["unique"]][:6]
        for p in sel:
            h, st, hdr = session(p["email"], ip="203.0.113.%d" % (10 + p["id"] % 200))
            rec = {"initials": p["initials"], "unlock": st}
            if h:
                full = p["initials"] in PEOPLE.split(",") or PEOPLE == "SAMPLE"
                rec["routes"] = run(h, not full)
            out["people"][p["initials"]] = rec
        # negative checks
        out["negative"] = {}
        r = c.post("/api/auth/unlock", json={"password": PW}, headers={"X-Forwarded-For": "198.51.100.1"})
        out["negative"]["no_token"] = r.status_code
        r = c.post("/api/auth/unlock", json={"password": "wrong"}, headers={"X-Forwarded-For": "198.51.100.2", "Cf-Access-Jwt-Assertion": tok(people[0]["email"] or "x@y.z")})
        out["negative"]["wrong_password"] = r.status_code
        r = c.post("/api/auth/unlock", json={"password": PW}, headers={"X-Forwarded-For": "198.51.100.3", "Cf-Access-Jwt-Assertion": tok("nobody@nowhere.example")})
        out["negative"]["unknown_email"] = r.status_code
        r = c.post("/api/auth/unlock", json={"password": PW}, headers={"X-Forwarded-For": "198.51.100.4", "Cf-Access-Jwt-Assertion": "not.a.token"})
        out["negative"]["forged_token"] = r.status_code
        # a shared session (no identity) must be refused on the protected routes
        first = next(p for p in people if p["unique"] and p["effective"])
        hs, st, _ = session(first["email"], ip="198.51.100.5")
        out["negative"]["session_without_gateway_header"] = {n: c.get(plist[n], headers={"Authorization": hs["Authorization"]}).status_code for n in ("edit-screen (main screen)", "check-weekly-rates", "multiple-jobs", "menu documents (customer)")}

        # document / customer-keyed guard on real data: one customer per Contract With company, one tracking record per payroll company, per person
        out["docs"] = {}
        with SessionLocal() as s:
            cw = {}
            for cid, pc in s.execute(select(m.Customer.CustomerID, m.Customer.CustContractWith_PayrollCoID).where(m.Customer.CustContractWith_PayrollCoID.isnot(None)).order_by(m.Customer.CustomerID)).all():
                cw.setdefault(pc, cid)
            tr = {}
            for tid, pc in s.execute(select(m.Tracking.TrackingID, m.Tracking.PayrollCoOnSiteID).where(m.Tracking.PayrollCoOnSiteID.isnot(None)).order_by(m.Tracking.TrackingID.desc()).limit(4000)).all():
                tr.setdefault(pc, tid)
            cfe = {f.FeatureID: int(f.ControlName) for f in s.query(m.Feature).filter(m.Feature.ObjectName == "Contract With") if f.ControlName and f.ControlName.isdigit()}
            cwp = {}
            for sid, fid in s.execute(select(m.OfficeStaffPermission.OfficeStaffID, m.OfficeStaffPermission.FeatureID)).all():
                if fid in cfe:
                    cwp.setdefault(sid, set()).add(cfe[fid])
        for p in [q for q in people if q["unique"] and q["initials"] in ("RMV", "EOH", "CB")]:
            h, st, _ = session(p["email"], ip="203.0.113.%d" % (100 + p["id"] % 100))
            rec = {"contract_with_perms": sorted(cwp.get(p["id"], set())), "payroll_scope": p["A"], "customers": {}, "tracking_docs": {}}
            for pc, cid in sorted(cw.items()):
                r1 = c.get(f"/api/menu/documents/customer/{cid}", headers=h).status_code
                r2 = c.get(f"/api/tracking/customer-document/contract?customer_id={cid}", headers=h).status_code
                r3 = c.get(f"/api/tracking/job-info/{c.get('/api/tracking/edit-screen?week=' + wk, headers=h).json()['rows'][0]['project_id']}", headers=h).status_code if False else None
                rec["customers"][str(pc)] = {"expected_allowed": pc in cwp.get(p["id"], set()) and p["salesman"], "menu_documents": r1, "customer_document": r2}
            for pc, tid in sorted(tr.items()):
                r1 = c.get(f"/api/menu/documents/tracking/{tid}", headers=h).status_code
                r2 = c.get(f"/api/tracking/timesheet-file/{tid}/HLinkTimesheet", headers=h).status_code
                rec["tracking_docs"][str(pc)] = {"in_payroll_scope": pc in p["A"], "menu_documents": r1, "timesheet_file": r2}
            out["docs"][p["initials"]] = rec
print("R55JSON" + json.dumps(out, default=str))
'''
env = {**os.environ, "DATA_SOURCE": "staging", "STAGING_DATABASE_URL": PG, "WEB_AUTH_DATABASE_URL": PG, "JWT_SECRET": "real-rehearsal-secret-not-the-demo-value",
       "ACCESS_MODE": "passcode", "ANTHROPIC_API_KEY": "", "MCLABOR_ENV_FILE": "none", "SEED_ON_STARTUP": "false", "SITE_MODE": "search-only",
       "SYNC_API_KEY": "q" * 48, "UPLOAD_API_KEY": "r" * 48, "SYNC_EXPECTED_SOURCE": "COMP-27/McLabor via Access export", "SITE_DEFAULT_USER": "RMV", "WEB_ADMINS": "RMV", "WEB_USERS": "RMV", "R55_MODE": MODE, "R55_PEOPLE": PEOPLE}
for k in ("DATABASE_URL", "STAGING_DB_SERVER", "DB_SHAPE", "REQUIRED_SCHEMA_JSON", "SCHEMA_CSV_DIR", "PYTHONPATH", "SITE_PASSWORD_HASH", "FACE_SHEET_ENABLED"):
    env.pop(k, None)
script = run_dir / f"staging_r55_{MODE}.py"
script.write_text(SCENARIO, encoding="utf-8")
p = subprocess.run([sys.executable, str(script)], cwd=CODE, env=env, capture_output=True, text=True, timeout=7000)
line = next((l for l in p.stdout.splitlines() if l.startswith("R55JSON")), None)
if line:
    Path(OUT).write_text(line[7:], encoding="utf-8")
    print("ok", OUT)
else:
    print("FAILED\n", p.stdout[-1500:], p.stderr[-3000:])
