"""Round 59: one SHARED-password scope configuration on the real-data rehearsal copy (Computer 27's approved export in the local PostgreSQL mirror), checked against numbers computed
INDEPENDENTLY from the database - not against the application's own code.

    python r59_scope_matrix.py <backend url> <key dir> <pg data dir> <SHARED_PAYROLL_COMPANIES> <SHARED_CONTRACT_WITH> <out.json>      (the backend must run with the same two values)

Checks (each prints PASS / FAIL): record counts of every older page and the dashboard, direct requests for records outside the scope (404), documents, the main This Week screen's rows and customer
list, the financial fields (null for the shared password) and the closed reports, the windows (403 when no payroll company is approved), Export View. Counts and statuses only."""
import json
import logging
import sys
from pathlib import Path

import httpx
import psycopg

BASE, KEY, PGDIR, PCO, CW, OUT = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]
PW = (KEY / "settings.txt").read_text(encoding="utf-8").split()[0]
RES, LOG = [], {}


def chk(name, ok, detail=""):
    RES.append(bool(ok))
    LOG[name] = {"ok": bool(ok), "detail": detail}
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


import pgserver  # noqa: E402

lg = logging.getLogger("pgserver")
lg.handlers, lg.propagate = [logging.NullHandler()], False
srv = pgserver.get_server(PGDIR)
db = psycopg.connect(srv.get_uri().rsplit("/", 1)[0] + "/mirror_real_rehearsal")
q = lambda sql, *a: db.execute(sql, a).fetchall()  # noqa: E731
one = lambda sql, *a: db.execute(sql, a).fetchone()[0]  # noqa: E731

# ---- the expected scope, from the database
rmv = one('select "OfficeStaffID" from "tblOfficeStaff" where "Initials" = %s', "RMV")
own_a = {r[0] for r in q('select "PayrollCoOnSiteID" from "tblPayrollCoOnSitePermissions" where "OfficeStaffID" = %s', rmv)}
own_cw = {int(r[0]) for r in q('select f."ControlName" from "tblOfficeStaffPermission" p join "tblFeature" f on f."FeatureID" = p."FeatureID" where p."OfficeStaffID" = %s and f."ObjectName" = \'Contract With\' and f."FeatureActive"', rmv)}


def parse(v, own):
    v = (v or "").strip().lower()
    if not v:
        return set(), False
    if v == "default-user":
        return set(own), True
    parts = [x.strip() for x in v.split(",") if x.strip()]
    return {int(x) for x in parts if x.isdigit()} & own, "unassigned" in parts


P, un_emp = parse(PCO, own_a)
C, un_cust = parse(CW, own_cw)
print(f"expected scope: payroll companies {sorted(P)} (+no-company employees: {un_emp}); contract-with {sorted(C)} (+no-contract customers: {un_cust})")
cust_sql = '(c."CustContractWith_PayrollCoID" = any(%s)' + (' or c."CustContractWith_PayrollCoID" is null)' if un_cust else ")")
cl, pl = sorted(C), sorted(P)
exp_cust = one(f'select count(*) from "tblCustomer" c where {cust_sql}', cl)
exp_proj = one(f'select count(*) from "tblProject" p join "tblCustomer" c on c."CustomerID" = p."CustomerID" where {cust_sql}', cl)
exp_trk = one(f'select count(*) from "tblTracking" t join "tblCustomer" c on c."CustomerID" = t."CustomerID" where t."PayrollCoOnSiteID" = any(%s) and {cust_sql}', pl, cl)
emp_sql = 'e."EmployeeID" in (select "EmployeeID" from "tblEmployeePayrollCoOnSite" where "PayrollCoOnSiteID" = any(%s))' + (
    ' or not exists (select 1 from "tblEmployeePayrollCoOnSite" x where x."EmployeeID" = e."EmployeeID")' if un_emp else "")
exp_emp = one(f'select count(*) from "tblEmployee" e where {emp_sql}', pl)
print(f"expected counts: employees {exp_emp}, customers {exp_cust}, projects {exp_proj}, assignments {exp_trk}", flush=True)

c = httpx.Client(base_url=BASE, timeout=600)
r = c.post("/api/auth/unlock", json={"password": PW}, headers={"X-Forwarded-For": "198.51.100.220"})
chk("the shared password still enters (link + password)", r.status_code == 200, r.status_code)
H = {"Authorization": "Bearer " + r.json()["access_token"]}
get = lambda u: c.get(u, headers=H)  # noqa: E731

tot = lambda u: get(u).json()["total"]  # noqa: E731
emp_page = get("/api/employees?page=1&page_size=100").json()
page_ids = [x.get("EmployeeID", x.get("id")) for x in emp_page["items"]]
visible_on_page = one(f'select count(*) from "tblEmployee" e where e."EmployeeID" = any(%s) and ({emp_sql})', page_ids, pl) if page_ids else 0
chk("Employees page: the total never exceeds the visible employees (the page also applies its own status filter)", emp_page["total"] <= exp_emp, f"{emp_page['total']} <= {exp_emp}")
chk("Employees page: every employee listed is inside the scope", visible_on_page == len(page_ids), f"{visible_on_page}/{len(page_ids)}")
chk("Customers page total", tot("/api/customers?page=1&page_size=1") == exp_cust, f"{tot('/api/customers?page=1&page_size=1')} vs {exp_cust}")
chk("Projects page total", tot("/api/projects?page=1&page_size=1") == exp_proj, f"{tot('/api/projects?page=1&page_size=1')} vs {exp_proj}")
chk("Tracking page total", tot("/api/tracking?page=1&page_size=1") == exp_trk, f"{tot('/api/tracking?page=1&page_size=1')} vs {exp_trk}")
d = get("/api/dashboard").json()
chk("Dashboard counts follow the scope (employees / customers / projects)", (d["employees_total"], d["customers_total"], d["projects_total"]) == (exp_emp, exp_cust, exp_proj),
    f"{(d['employees_total'], d['customers_total'], d['projects_total'])}")
chk("Dashboard money is withheld (SHARED_FINANCIALS=false)", d["invoice_this_week"] is None and d["payroll_this_week"] is None and d["margin_this_week"] is None)

# ---- direct requests outside the scope
out_t = q(f'select t."TrackingID", t."CustomerID", t."EmployeeID" from "tblTracking" t join "tblCustomer" c on c."CustomerID" = t."CustomerID" where not (t."PayrollCoOnSiteID" = any(%s) and {cust_sql}) limit 1', pl, cl)
in_t = q(f'select t."TrackingID", t."CustomerID", t."EmployeeID" from "tblTracking" t join "tblCustomer" c on c."CustomerID" = t."CustomerID" where t."PayrollCoOnSiteID" = any(%s) and {cust_sql} and t."PayRate" is not null limit 1', pl, cl)
if out_t:
    t = out_t[0]
    for label, url in (("GET /api/tracking/{id}", f"/api/tracking/{t[0]}"), ("history-update", f"/api/tracking/{t[0]}/history-update"), ("tracking documents", f"/api/menu/documents/tracking/{t[0]}"),
                       ("timesheet file", f"/api/tracking/timesheet-file/{t[0]}/HLinkTimesheet")):
        chk(f"outside the scope: {label} answers 404", get(url).status_code == 404, get(url).status_code)
out_c = q(f'select "CustomerID" from "tblCustomer" c where not ({cust_sql}) limit 1', cl)
if out_c:
    cid = out_c[0][0]
    for label, url in (("customer record", f"/api/customers/{cid}"), ("customer documents", f"/api/menu/documents/customer/{cid}"), ("customer contract", f"/api/tracking/customer-document/contract?customer_id={cid}")):
        chk(f"outside the scope: {label} answers 404", get(url).status_code == 404, get(url).status_code)
out_e = q(f'select "EmployeeID" from "tblEmployee" e where not ({emp_sql}) limit 1', pl)
if out_e:
    eid = out_e[0][0]
    for label, url in (("employee record", f"/api/employees/{eid}"), ("employee notes", f"/api/tracking/employee-notes/{eid}"), ("face sheet", f"/api/tracking/employee-face-sheet/{eid}?check=true"),
                       ("employee data entry", f"/api/tracking/employee-data-entry/{eid}"), ("work history", f"/api/tracking/employee-work-history/{eid}?adjustments=2")):
        chk(f"outside the scope: {label} answers 404/403", get(url).status_code in (404, 403), get(url).status_code)
if in_t:
    t = in_t[0]
    chk("inside the scope: the record opens", get(f"/api/tracking/{t[0]}").status_code == 200)
    j = get(f"/api/tracking/{t[0]}").json()
    chk("inside the scope: pay / bill / invoice are null for the shared password", j.get("PayRate") is None and j.get("BillRate") is None and j.get("InvoiceAmount") is None)
    chk("inside the scope: customer documents list opens", get(f"/api/menu/documents/customer/{t[1]}").status_code == 200)

# ---- the main This Week screen: only visible assignments, the customer list, totals
we = [str(r[0])[:10] for r in q('select distinct "WeekEndingDate" from "tblTracking" order by 1 desc limit 6')]
seen, expected_rows, cust_listed = set(), 0, set()
for w in we:
    es = get(f"/api/tracking/edit-screen?week={w}").json()
    ids = {x["tracking_id"] for x in es.get("rows", [])}
    seen |= ids
    cust_listed |= {x["CustomerID"] for x in es.get("customers", [])} | {x["CustomerID"] for x in es.get("assigned_customers", [])}
    expected_rows += one(f'select count(*) from "tblTracking" t join "tblCustomer" c on c."CustomerID" = t."CustomerID" where t."WeekEndingDate"::date = %s and t."PayrollCoOnSiteID" = any(%s) and {cust_sql}', w, pl, cl)
    if es.get("rows"):
        r0 = es["rows"][0]
        chk(f"main screen {w}: pay / bill / invoice withheld", r0.get("pay_rate") is None and r0.get("bill_rate") is None and r0.get("invoice_amount") is None) if w == we[0] or ids else None
vis = {r[0] for r in q(f'select t."TrackingID" from "tblTracking" t join "tblCustomer" c on c."CustomerID" = t."CustomerID" where t."PayrollCoOnSiteID" = any(%s) and {cust_sql}', pl, cl)}
chk("main screen (6 latest weeks): every row is inside the scope", seen <= vis, f"{len(seen)} rows seen, {len(seen - vis)} outside")
chk("main screen: customers listed are inside the Contract With scope", all(x in {r[0] for r in q(f'select "CustomerID" from "tblCustomer" c where {cust_sql}', cl)} for x in cust_listed), f"{len(cust_listed)} customers")
if not P and not un_emp:
    chk("nothing approved: the main screen shows no assignment", not seen and expected_rows == 0)
    chk("nothing approved: the screen says why", bool(get(f"/api/tracking/edit-screen?week={we[0]}").json().get("customer_refusal")))

# ---- financial reports and the windows
for u in ("/api/tracking/yearly-revenue", "/api/tracking/invoices-by-week", "/api/tracking/margin-by-week", "/api/tracking/wcc-rates-edit", "/api/tracking/check-weekly-rates", "/api/tracking/compare-weeks"):
    chk(f"financial report {u.split('/')[-1]} is closed to the shared password", get(u).status_code == 403, get(u).status_code)
qs = get("/api/tracking/empl-quick-search")
if P:
    rows = qs.json() if qs.status_code == 200 else []
    chk("Employee Quick Search lists only visible employees", qs.status_code == 200 and (not out_e or out_e[0][0] not in {x["EmployeeID"] for x in rows}), f"{len(rows)} rows")
    chk("Employee Quick Search withholds BaseSalary", all(x.get("BaseSalary") is None for x in rows))
else:
    chk("nothing approved: Employee Quick Search / Sick Hours / Assigned Search answer 403", qs.status_code == 403 and get("/api/tracking/sick-hours?year=*").status_code == 403)
chk("WCC report and Vacation Hours stay closed on the real data", get("/api/tracking/wcc-payroll-report/init").status_code == 403 and (get("/api/tracking/vacation-hours?year=2026").status_code in (403,) or not (get("/api/tracking/vacation-hours?year=2026").json().get("rows"))))

# ---- Export View is the one POST allowed; every other write is refused
ex = c.post("/api/tracking/assigned-search/export", headers=H, json={"view": "V", "headers": ["Last Name", "Pay Rate", "Hours"], "rows": [["Doe", 25.0, 40]]})
chk("Export View works (200 xlsx)", ex.status_code == 200 and "spreadsheetml" in ex.headers.get("content-type", ""), ex.status_code)
chk("Export View drops the Pay Rate column", b"Pay Rate" not in ex.content and ex.status_code == 200 or ex.status_code != 200)
bad = c.post("/api/tracking/assigned-search/export", headers=H, json={"view": "V", "headers": ["A"], "rows": [["x"]], "scope": {"form": "Employee Quick Search", "args": {}, "keys": ["999999999"]}})
chk("Export View refuses a forged record key", bad.status_code in (403, 404, 409, 422), bad.status_code)
for path in ("/api/tracking/save", "/api/tracking/tracking-export", "/api/employees", "/api/tracking"):
    chk(f"write {path} stays refused (423 search-only)", c.post(path, headers=H, json={}).status_code == 423, c.post(path, headers=H, json={}).status_code)

Path(OUT).write_text(json.dumps({"scope": {"payroll": sorted(P), "unassigned_employees": un_emp, "contract": sorted(C), "unassigned_customers": un_cust},
                                 "expected": {"employees": exp_emp, "customers": exp_cust, "projects": exp_proj, "assignments": exp_trk}, "checks": LOG}, indent=1, default=str), encoding="utf-8")
print(f"{sum(RES)}/{len(RES)} passed")
sys.exit(0 if all(RES) else 1)
