"""Round 58: audit of what the SHARED PASSWORD session can see (real-data staging stack, no company identity) - every GET route of the API, every write route, documents and exports.
Statuses, counts and field NAMES only; no names, amounts or contact values are written.

    python r58_shared_audit.py <backend base url> <key dir> <out.json> <allowed payroll company ids, comma separated (the SHARED_PAYROLL_COMPANIES list of the stack)>

For every GET route (from /openapi.json) with parameters filled from real sample records:
* status and number of rows;
* which financial / employee-personal / customer fields carry a non-empty value (so the owner sees what stays visible with SHARED_FINANCIALS=false);
* company check: any record carrying a payroll company (PayrollCoOnSiteID / payroll initials) outside the allowed list is a VIOLATION.
Every POST / PUT / PATCH / DELETE is called with an empty body: the search-only mirror must refuse it (no 200).
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import httpx

BASE, KEY, OUT = sys.argv[1].rstrip("/"), Path(sys.argv[2]), sys.argv[3]
ALLOWED = {int(x) for x in sys.argv[4].split(",") if x.strip()}
PW = (KEY / "settings.txt").read_text(encoding="utf-8").split()[0]
FIN = re.compile(r"(pay|bill|rate|margin|invoice|amount|gross|profit|revenue|salary|wage|cost|price|balance|total_due|commission|referral|advance|adjust|\bot\b)", re.I)
EMP = re.compile(r"(phone|cell|mobile|email|address|street|zip|birth|dob|ssn|social|license|emergency|em[A-Z]\w*Note|city|first|last|middle|name)", re.I)
IDS_ONLY = re.compile(r"(^id$|_id$|id$)", re.I)
PCO_KEYS = ("PayrollCoOnSiteID", "payroll_co_id", "payroll_co_on_site_id")

VISIBLE = json.loads(Path(sys.argv[5]).read_text(encoding="utf-8")) if len(sys.argv) > 5 else None   # {"customers": [...], "employees": [...], "tracking": [...]} computed from the database
VIS = {k: set(v) for k, v in VISIBLE.items()} if VISIBLE else None
ID_KEYS = {"CustomerID": "customers", "customer_id": "customers", "EmployeeID": "employees", "employee_id": "employees", "TrackingID": "tracking", "tracking_id": "tracking"}
c = httpx.Client(base_url=BASE, timeout=240)
r = c.post("/api/auth/unlock", json={"password": PW}, headers={"X-Forwarded-For": "198.51.100.120"})
assert r.status_code == 200, r.text
H = {"Authorization": "Bearer " + r.json()["access_token"]}
get = lambda p, **k: c.get(p, headers=H, **k)

pull = {p["PullDownPayrollCoOnSiteInitials"]: p["PullDownPayrollCoOnSiteID"] for p in []}  # filled below when the lookup is available


def nonempty(v):
    return v not in (None, "", " ", 0, 0.0, False, [], {}) and not (isinstance(v, str) and not v.strip())


ALLKEYS = set()
LEAKS = defaultdict(set)


def walk(o, keys, pcos, depth=0):
    if depth > 6:
        return
    if isinstance(o, list):
        for x in o[:200000]:
            walk(x, keys, pcos, depth + 1)
    elif isinstance(o, dict):
        for k, v in o.items():
            ALLKEYS.add(k)
            if VIS is not None and k in ID_KEYS and isinstance(v, int) and v not in VIS[ID_KEYS[k]]:
                LEAKS[ID_KEYS[k]].add(v)
            if isinstance(v, (dict, list)):
                walk(v, keys, pcos, depth + 1)
            else:
                if nonempty(v):
                    keys[k] += 1
                if k in PCO_KEYS and isinstance(v, int):
                    pcos.add(v)


# ---- sample records (several weeks, so more than one payroll company appears)
weeks = get("/api/tracking/weeks").json()["weeks"]
sample, rows_by_week = [], {}
for wk in weeks[:10]:
    rows = get(f"/api/tracking/edit-screen?week={wk}").json().get("rows", [])
    rows_by_week[wk] = len(rows)
    sample += rows[:60]
wk = next((w for w, n in rows_by_week.items() if n), weeks[0])
S0 = sample[0]
ctx = {"employee_id": S0["employee_id"], "customer_id": S0["customer_id"], "project_id": S0["project_id"], "tracking_id": S0["tracking_id"], "week": wk, "year": "2026", "field": "HLinkTimesheet",
       "entity": "customer", "entity_id": S0["customer_id"], "id": S0["employee_id"]}
OUTJ = {"allowed_companies": sorted(ALLOWED), "main_screen": {}, "get_routes": {}, "writes": {}, "documents": {}, "violations": []}

# ---- the main This Week screen (not company-limited by design: customer / salesman scope of the default user) - which companies and fields does it show?
fs = defaultdict(int)
pc = defaultdict(int)
tot = 0
for w in [w for w, n in rows_by_week.items() if n][:4]:
    rows = get(f"/api/tracking/edit-screen?week={w}").json().get("rows", [])
    for x in rows:
        tot += 1
        pc[x.get("payroll_initials") or "(none)"] += 1
        for k, v in x.items():
            if nonempty(v) and not isinstance(v, (dict, list)):
                fs[k] += 1
OUTJ["main_screen"] = {"rows_sampled": tot, "by_payroll_company_initials": dict(pc), "fields_with_values": {k: n for k, n in fs.items() if FIN.search(k) or EMP.search(k)}}

spec = get("/openapi.json").json()["paths"]


def fill(path, params):
    p = path
    for prm in params:
        if prm["in"] == "path":
            p = p.replace("{" + prm["name"] + "}", str(ctx.get(prm["name"], ctx["employee_id"])))
    q = {}
    for prm in params:
        if prm["in"] == "query" and prm.get("required"):
            n = prm["name"]
            q[n] = wk if n in ("week", "week_ending", "we", "start", "end", "work_date", "as_of") else ctx.get(n, "2026" if "year" in n else "1")
    return p, q


EXTRA = ["/api/tracking/assigned-search?mode=job_app", "/api/tracking/assigned-search?mode=mls", f"/api/tracking/assigned-search?mode=tsheets&start={wk}&end={wk}",
         f"/api/tracking/project-search/jobs?mode=Job%20Employees", f"/api/tracking/project-search/jobs?mode=All%20Jobs",
         ] + [f"/api/tracking/assigned-search/mode?mode={m.replace(' ', '%20')}&week={wk}&work_date={wk}&current_week_vs=Last%2012%20Months" for m in
              ("Employee Licenses", "Email Addresses", "Smart Phone", "Face Meeting", "OSHA", "Attendance", "Deleted Employees Tracking")] + [
         f"/api/tracking/employee-hours?kind=week&year=2026", f"/api/tracking/employee-hours?kind=month&year=2026", "/api/tracking/vacation-hours?year=2026", "/api/tracking/sick-hours?year=*",
         f"/api/tracking/employee-work-history/{ctx['employee_id']}?adjustments=1", f"/api/tracking/employee-work-history/{ctx['employee_id']}?adjustments=3"]
todo = []
for path, ops in spec.items():
    g = ops.get("get")
    if g and path.startswith("/api/") and "{path:path}" not in path:
        p, q = fill(path, g.get("parameters", []))
        todo.append((path, p, q))
for e in EXTRA:
    todo.append((e.split("?")[0] + " [" + e.split("?")[1][:40] + "]", e, {}))

status_count = defaultdict(int)
for label, url, q in todo:
    try:
        resp = get(url, params=q)
    except Exception as ex:                                             # a timeout etc. is reported, never hidden
        OUTJ["get_routes"][label] = {"error": type(ex).__name__}
        continue
    entry = {"status": resp.status_code}
    status_count[resp.status_code] += 1
    ct = resp.headers.get("content-type", "")
    if resp.status_code == 200 and ct.startswith("application/json"):
        j = resp.json()
        keys, pcos = defaultdict(int), set()
        ALLKEYS.clear()
        LEAKS.clear()
        walk(j, keys, pcos)
        if LEAKS:
            entry["ID_OUTSIDE_SCOPE"] = {k: sorted(v)[:5] + (["..."] if len(v) > 5 else []) for k, v in LEAKS.items()}
            OUTJ["violations"].append({"route": label, "ids_outside_scope": {k: len(v) for k, v in LEAKS.items()}})
        entry["all_keys"] = sorted(ALLKEYS)
        n = len(j.get("rows")) if isinstance(j, dict) and isinstance(j.get("rows"), list) else (len(j) if isinstance(j, list) else None)
        entry["rows"] = n
        fin = {k: v for k, v in keys.items() if FIN.search(k) and not IDS_ONLY.search(k)}
        emp = {k: v for k, v in keys.items() if EMP.search(k) and not IDS_ONLY.search(k)}
        if fin:
            entry["financial_fields_with_values"] = dict(sorted(fin.items(), key=lambda kv: -kv[1])[:14])
        if emp:
            entry["employee_fields_with_values"] = dict(sorted(emp.items(), key=lambda kv: -kv[1])[:14])
        if pcos:
            entry["payroll_companies_in_rows"] = sorted(pcos)
            if not pcos <= ALLOWED:
                entry["VIOLATION"] = sorted(pcos - ALLOWED)
                OUTJ["violations"].append({"route": label, "companies": sorted(pcos - ALLOWED)})
    elif resp.status_code == 200:
        entry["content_type"] = ct.split(";")[0]
        entry["bytes"] = len(resp.content)
    OUTJ["get_routes"][label] = entry
OUTJ["get_status_counts"] = dict(status_count)

# ---- every write route must be refused by the search-only mirror
wcount = defaultdict(int)
for path, ops in spec.items():
    for m, op in ops.items():
        if m in ("post", "put", "patch", "delete") and path.startswith("/api/") and not path.startswith(("/api/auth", "/api/sync")):
            p, q = fill(path, op.get("parameters", []))
            try:
                resp = c.request(m.upper(), p, params=q, headers=H, json={})
            except Exception as ex:
                OUTJ["writes"][f"{m.upper()} {path}"] = type(ex).__name__
                continue
            wcount[resp.status_code] += 1
            OUTJ["writes"][f"{m.upper()} {path}"] = resp.status_code
OUTJ["write_status_counts"] = dict(wcount)
OUTJ["writes_answered_200"] = [k for k, v in OUTJ["writes"].items() if v == 200]

# ---- documents of records of EVERY company that appears in the sample
seen = set()
for x in sample:
    co = x.get("payroll_initials")
    if co in seen and len(seen) > 6:
        continue
    seen.add(co)
    d = {}
    for label, url in (("customer documents", f"/api/menu/documents/customer/{x['customer_id']}"), ("tracking documents", f"/api/menu/documents/tracking/{x['tracking_id']}"),
                       ("timesheet file", f"/api/tracking/timesheet-file/{x['tracking_id']}/HLinkTimesheet"), ("customer contract", f"/api/tracking/customer-document/contract?customer_id={x['customer_id']}"),
                       ("face sheet", f"/api/tracking/employee-face-sheet/{x['employee_id']}?check=true"), ("employee quick-search entry", f"/api/tracking/employee-data-entry/{x['employee_id']}")):
        d[label] = get(url).status_code
    OUTJ["documents"][co or "(none)"] = d
Path(OUT).write_text(json.dumps(OUTJ, indent=1, default=str), encoding="utf-8")
print("GET routes:", len(OUTJ["get_routes"]), dict(status_count), "| writes:", dict(wcount), "| writes answered 200:", OUTJ["writes_answered_200"], "| company violations:", OUTJ["violations"])
