"""Read-only readiness check for individual staff authentication (round 51). Counts only - no names, no e-mail addresses are printed.

Question answered: if the gateway (Cloudflare Access) names a person by e-mail, does that e-mail map to EXACTLY ONE active tblOfficeStaff record, and does that record have the
payroll-company permissions the person should have in BOTH permission models?

    python check_staff_mapping.py <SQLAlchemy URL>            (a staging / mirror database; never run it against production without approval)

Output (JSON): active staff, how many have no e-mail, how many share an e-mail with another ACTIVE record (ambiguous: the website refuses them), how many e-mails differ only by case /
spaces, how many have no company permission in tblPayrollCoOnSitePermissions, in the older FeaturePermission model, and how many have different company sets in the two models.
"""
import json
import sys

import sqlalchemy as sa


def main(url: str) -> dict:
    eng = sa.create_engine(url)
    with eng.connect() as c:
        q = lambda s: c.execute(sa.text(s)).all()   # noqa: E731
        staff = q('SELECT "OfficeStaffID", "OfficeStaffEmail", "Initials", "OfficeStaffActive" FROM "tblOfficeStaff"')
        act = [r for r in staff if r[3]]
        norm = lambda e: (e or "").strip().lower()   # noqa: E731
        emails = [norm(r[1]) for r in act]
        from collections import Counter

        cnt = Counter(e for e in emails if e)
        A, F = {}, {}
        for sid, co in q('SELECT "OfficeStaffID", "PayrollCoOnSiteID" FROM "tblPayrollCoOnSitePermissions"'):
            A.setdefault(sid, set()).add(co)
        for sid, cn in q('SELECT p."OfficeStaffID", f."ControlName" FROM "tblOfficeStaffPermission" p JOIN "tblFeature" f ON f."FeatureID" = p."FeatureID" '
                         "WHERE f.\"ObjectName\" = 'Payroll Company On Site' AND f.\"FeatureActive\" = true"):
            if cn is not None and str(cn).strip().isdigit():
                F.setdefault(sid, set()).add(int(str(cn).strip()))
        ids = [r[0] for r in act]
        out = {
            "active_staff": len(act),
            "inactive_staff": len(staff) - len(act),
            "active_without_email": sum(1 for e in emails if not e),
            "active_sharing_an_email_with_another_active_record (refused by the website: ambiguous)": sum(1 for e in emails if e and cnt[e] > 1),
            "active_emails_with_surrounding_spaces_or_capitals (matched case-insensitively)": sum(1 for r in act if r[1] and r[1] != norm(r[1])),
            "active_without_any_tblPayrollCoOnSitePermissions_row (would see no company data)": sum(1 for i in ids if not A.get(i)),
            "active_without_any_FeaturePermission_company_row (would see no company data)": sum(1 for i in ids if not F.get(i)),
            "active_whose_two_company_sets_differ (the website uses the intersection)": sum(1 for i in ids if A.get(i, set()) != F.get(i, set())),
        }
        return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1]), indent=1))
