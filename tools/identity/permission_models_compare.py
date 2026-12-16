"""Round 50: how the two payroll-company permission models relate on the real-data mirror (counts only; no names, no amounts).
Model A = tblPayrollCoOnSitePermissions (qryPayrollCoOnSitePermissions).  Model F = tblOfficeStaffPermission x tblFeature (ObjectName 'Payroll Company On Site', ControlName = company id,
FeatureActive) = FeaturePermission(GetOfficeStaffID(), "Payroll Company On Site", id) used by qryPullDownPayrollCoOnSite_Permissions (Employee Quick Search, WCC pick-list)."""
import json
import logging
import sys
from pathlib import Path

import pgserver
import sqlalchemy as sa

HERE = Path(__file__).resolve().parent
lg = logging.getLogger("pgserver")
lg.handlers, lg.propagate = [logging.NullHandler()], False
server = pgserver.get_server(str(HERE / sys.argv[1] / "data"))
eng = sa.create_engine((server.get_uri().rsplit("/", 1)[0] + "/mirror_real_rehearsal").replace("postgresql://", "postgresql+psycopg://", 1))
out = {}
with eng.connect() as c:
    q = lambda s: c.execute(sa.text(s)).all()   # noqa: E731
    out["tables"] = {t: q(f'SELECT COUNT(*) FROM "{t}"')[0][0] for t in ("tblOfficeStaff", "tblPayrollCoOnSitePermissions", "tblFeature", "tblOfficeStaffPermission", "tblPullDownPayrollCoOnSite")}
    staff = {r[0]: r[1] for r in q('SELECT "OfficeStaffID", "Initials" FROM "tblOfficeStaff" WHERE "OfficeStaffActive" = true')}
    A = {}
    for sid, co in q('SELECT "OfficeStaffID", "PayrollCoOnSiteID" FROM "tblPayrollCoOnSitePermissions"'):
        A.setdefault(sid, set()).add(co)
    F = {}
    for sid, cn in q('SELECT p."OfficeStaffID", f."ControlName" FROM "tblOfficeStaffPermission" p JOIN "tblFeature" f ON f."FeatureID" = p."FeatureID" WHERE f."ObjectName" = \'Payroll Company On Site\' AND f."FeatureActive" = true'):
        if cn is not None and str(cn).isdigit():
            F.setdefault(sid, set()).add(int(cn))
    feat = q('SELECT COUNT(*), COUNT(DISTINCT "ControlName") FROM "tblFeature" WHERE "ObjectName" = \'Payroll Company On Site\'')
    out["features_payroll_company_on_site"] = {"rows": feat[0][0], "distinct_control_names": feat[0][1]}
    rel = {"identical": 0, "A_only_more": 0, "F_only_more": 0, "differ_both": 0, "neither": 0, "A_only_has": 0, "F_only_has": 0}
    detail = []
    for sid in sorted(staff):
        a, f = A.get(sid, set()), F.get(sid, set())
        if not a and not f:
            rel["neither"] += 1
        elif a == f:
            rel["identical"] += 1
        elif a > f:
            rel["A_only_more"] += 1
        elif f > a:
            rel["F_only_more"] += 1
        else:
            rel["differ_both"] += 1
        if a and not f:
            rel["A_only_has"] += 1
        if f and not a:
            rel["F_only_has"] += 1
        detail.append({"staff": sid, "A": sorted(a), "F": sorted(f)})
    out["active_staff"] = len(staff)
    out["relationship"] = rel
    out["staff_detail"] = detail
print(json.dumps(out, indent=1, default=str))
