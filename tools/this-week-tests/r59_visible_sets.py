"""Round 59: the ids a given shared configuration may see, computed from the database (for the generic leak detector of r58_shared_audit.py).
    python r59_visible_sets.py <pg data dir> <SHARED_PAYROLL_COMPANIES> <SHARED_CONTRACT_WITH> <out.json>"""
import json, logging, sys
import pgserver, psycopg
lg = logging.getLogger("pgserver"); lg.handlers, lg.propagate = [logging.NullHandler()], False
PGDIR, PCO, CW, OUT = sys.argv[1:5]
db = psycopg.connect(pgserver.get_server(PGDIR).get_uri().rsplit("/", 1)[0] + "/mirror_real_rehearsal")
q = lambda s, *a: db.execute(s, a).fetchall()
rmv = q('select "OfficeStaffID" from "tblOfficeStaff" where "Initials"=%s', "RMV")[0][0]
own_a = {r[0] for r in q('select "PayrollCoOnSiteID" from "tblPayrollCoOnSitePermissions" where "OfficeStaffID"=%s', rmv)}
own_cw = {int(r[0]) for r in q('select f."ControlName" from "tblOfficeStaffPermission" p join "tblFeature" f on f."FeatureID"=p."FeatureID" where p."OfficeStaffID"=%s and f."ObjectName"=\'Contract With\' and f."FeatureActive"', rmv)}
def parse(v, own):
    v = v.strip().lower()
    if not v: return set(), False
    if v == "default-user": return set(own), True
    parts = [x.strip() for x in v.split(",") if x.strip()]
    return {int(x) for x in parts if x.isdigit()} & own, "unassigned" in parts
P, ue = parse(PCO, own_a); C, uc = parse(CW, own_cw)
cs = '(c."CustContractWith_PayrollCoID" = any(%s)' + (' or c."CustContractWith_PayrollCoID" is null)' if uc else ')')
cust = [r[0] for r in q(f'select "CustomerID" from "tblCustomer" c where {cs}', sorted(C))]
trk = [r[0] for r in q(f'select t."TrackingID" from "tblTracking" t join "tblCustomer" c on c."CustomerID"=t."CustomerID" where t."PayrollCoOnSiteID"=any(%s) and {cs}', sorted(P), sorted(C))]
emp = [r[0] for r in q('select e."EmployeeID" from "tblEmployee" e where e."EmployeeID" in (select "EmployeeID" from "tblEmployeePayrollCoOnSite" where "PayrollCoOnSiteID"=any(%s))' + (' or not exists (select 1 from "tblEmployeePayrollCoOnSite" x where x."EmployeeID"=e."EmployeeID")' if ue else ""), sorted(P))]
json.dump({"customers": cust, "employees": emp, "tracking": trk}, open(OUT, "w"))
print(len(cust), len(emp), len(trk))
