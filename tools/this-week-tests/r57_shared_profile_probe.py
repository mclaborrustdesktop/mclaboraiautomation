"""Round 57: the shared-password profile on the real-data staging stack (no company identity). Statuses and counts only.
    python r57_shared_profile_probe.py <key dir> <out.json> <label>      run once per SHARED_PAYROLL_COMPANIES / SHARED_FINANCIALS setting of the stack"""
import json, sys
from pathlib import Path
import httpx
KEY, OUT, LABEL = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
PW = (KEY / "settings.txt").read_text(encoding="utf-8").split()[0]
S = "http://localhost:3000"
r = httpx.post(S + "/api/auth/unlock", json={"password": PW}, headers={"X-Forwarded-For": "198.51.100.77"}, timeout=60)
H = {"Authorization": "Bearer " + r.json()["access_token"]}
g = lambda p: httpx.get(S + p, headers=H, timeout=180)
out = {"label": LABEL, "unlock": r.status_code}
wk = g("/api/tracking/weeks").json()["weeks"][1]
em = g(f"/api/tracking/assigned-search/mode?mode=Email%20Addresses&week={wk}")
rows = em.json().get("rows", []) if em.status_code == 200 else []
out["email_addresses"] = {"status": em.status_code, "rows": len(rows), "companies": sorted({x.get("PayrollCoOnSiteID") for x in rows if x.get("PayrollCoOnSiteID") is not None})}
qs = g("/api/tracking/empl-quick-search")
out["quick_search"] = qs.status_code
sh = g("/api/tracking/sick-hours?year=*")
sj = sh.json() if sh.status_code == 200 else {}
out["sick_hours"] = {"status": sh.status_code, "rows": len(sj.get("rows", [])), "pay_columns_present": any(k in (sj.get("rows") or [{}])[0] for k in ("PayRate", "BillRate", "Pay", "Rate")) if sj.get("rows") else None}
emp = None
if rows:
    emp = rows[0].get("EmployeeID")
if emp:
    wh = g(f"/api/tracking/employee-work-history/{emp}?adjustments=2")
    wj = wh.json() if wh.status_code == 200 else {}
    wr = wj.get("rows", [])
    out["work_history"] = {"status": wh.status_code, "rows": len(wr), "pay_or_bill_values_shown": sum(1 for x in wr if x.get("PayRate") not in (None, "") or x.get("BillRate") not in (None, ""))}
    out["duplicate_phone"] = g(f"/api/tracking/duplicate-mobile-phone/{emp}").status_code
    out["employee_data_entry"] = g(f"/api/tracking/employee-data-entry/{emp}").status_code
out["wcc_report"] = g("/api/tracking/wcc-payroll-report/init").status_code
v = g("/api/tracking/vacation-hours?year=2026")
out["vacation_hours"] = {"status": v.status_code, "rows": len((v.json() or {}).get("rows", [])) if v.status_code == 200 else None, "blocked_notice": bool(v.status_code == 200 and v.json().get("blocked"))}
out["write_refused"] = httpx.post(S + "/api/tracking/save", headers=H, json={}, timeout=60).status_code
Path(OUT).write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out))
