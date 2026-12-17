"""Round 58: company restriction of by-id routes and EXPORTS on the real-data mirror, shared password only, SHARED_PAYROLL_COMPANIES = <one company>.
    python r58_export_probe.py <backend url> <key dir> <out.json> <allowed company initials as shown on the main screen, e.g. MLS>
Forged / foreign requests must be refused; the authorized ones must work. Statuses only."""
import json, sys
from pathlib import Path
import httpx
BASE, KEY, OUT, CO = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4]
PW = (KEY / "settings.txt").read_text(encoding="utf-8").split()[0]
c = httpx.Client(base_url=BASE, timeout=240)
H = {"Authorization": "Bearer " + c.post("/api/auth/unlock", json={"password": PW}, headers={"X-Forwarded-For": "198.51.100.150"}).json()["access_token"]}
R, RES = {}, []
def chk(name, ok, detail=""):
    RES.append(bool(ok)); R[name] = {"ok": bool(ok), "detail": detail}; print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}")
weeks = c.get("/api/tracking/weeks", headers=H).json()["weeks"]
own, foreign = None, None
for wk in weeks[:40]:
    for x in c.get(f"/api/tracking/edit-screen?week={wk}", headers=H).json().get("rows", []):
        if x.get("payroll_initials") == CO and own is None: own = x
        if x.get("payroll_initials") not in (CO, None, "") and foreign is None: foreign = x
    if own and foreign: break
chk("sample records found (one of the allowed company, one of another)", own and foreign, f"{CO} / {foreign and foreign.get('payroll_initials')}")
g = lambda p: c.get(p, headers=H).status_code
qs = c.get("/api/tracking/empl-quick-search", headers=H).json()
rows_ = qs if isinstance(qs, list) else qs.get("rows", [])
ids = {r.get("EmployeeID") for r in rows_}
chk("quick search lists only employees of the allowed company (not the foreign sample)", foreign["employee_id"] not in ids, f"{len(ids)} rows")
for label, emp in (("foreign", foreign["employee_id"]),):
    chk(f"by-id {label} employee: data entry 404", g(f"/api/tracking/employee-data-entry/{emp}") == 404)
    chk(f"by-id {label} employee: work history 404", g(f"/api/tracking/employee-work-history/{emp}?adjustments=2") == 404)
    chk(f"by-id {label} employee: duplicate mobile phone 404", g(f"/api/tracking/duplicate-mobile-phone/{emp}") in (404, 422))
    chk(f"by-id {label} employee: quick-search folder 404", g(f"/api/tracking/empl-quick-search/folder/{emp}") == 404)
    rr = c.get(f"/api/tracking/empl-quick-search/pcos/{emp}", headers=H)
    chk(f"by-id {label} employee: company list is empty (looks like an employee without company records - no existence oracle)", rr.status_code == 200 and rr.json() == [], rr.status_code)
if own:
    chk("by-id allowed-company employee opens (no unexpected 403)", g(f"/api/tracking/employee-work-history/{own['employee_id']}?adjustments=2") == 200)
    chk("allowed-company data entry opens", g(f"/api/tracking/employee-data-entry/{own['employee_id']}") == 200)
# exports: every scoped form with a forged key (foreign id) is refused; the rows are re-derived on the server, never taken from the client
forms = [("Employee Quick Search", {}), ("Assigned Employee Search", {"mode": "Email Addresses", "week": weeks[1]}), ("Employee Work History", {"employee_id": foreign["employee_id"], "adjustments": 2}),
         ("Sick Hours Report", {"year": "*"}), ("Employees On Site", {"start": weeks[1], "end": weeks[0]}), ("Multiple Jobs", {"week": weeks[0]}), ("Check Weekly Rates", {"week": weeks[0]})]
for form, args in forms:
    r = c.post("/api/tracking/assigned-search/export", headers=H, json={"view": "V", "headers": ["A"], "rows": [["x"]], "scope": {"form": form, "args": args, "keys": [str(foreign["employee_id"]), str(foreign["tracking_id"])]}})
    chk(f"export '{form}' with a foreign record key never returns a file (423 = every POST is refused by the search-only rule; 403 = refused by the company check)", r.status_code in (403, 404, 409, 422, 423), r.status_code)
    r = c.post("/api/tracking/assigned-search/export", headers=H, json={"view": "V", "headers": ["A"], "rows": [["x"]], "scope": {"form": form, "args": args, "keys": []}})
    R[f"export '{form}' without keys"] = r.status_code
for path in ("/api/tracking/assigned-search/mls-report", f"/api/tracking/assigned-search/deleted-report?week={weeks[1]}"):
    r = c.get(path, headers=H)
    R[path] = {"status": r.status_code, "html_bytes": len(r.content)}
Path(OUT).write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
