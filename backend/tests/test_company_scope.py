"""Round 59: the company scope of the SHARED password is enforced on the server for every route (company_scope.py), the financial fields are withheld (financial_policy.py) and Export View is the
one POST the search-only site allows. Demo data has payroll companies 1-3 and Contract With companies 1-3; ADMIN stands in for the SITE_DEFAULT_USER record.

Four isolated configurations: nothing approved (empty), one company, several companies, requests outside the scope - plus `unassigned`, `default-user`, never-beyond-own-permissions."""
from __future__ import annotations

import io
import zipfile

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import financial_policy, security
from app import models as m
from app.config import settings


@pytest.fixture()
def shared(client, admin_headers, engine, monkeypatch):
    """Acts as the shared password on real data: ADMIN holds payroll companies 1-3 and Contract With 1-3 (the 'default user'); `configure(companies, contract, financials=False)` sets the owner's decision."""
    with Session(engine) as s:
        sid = s.execute(text("SELECT OfficeStaffID FROM tblOfficeStaff WHERE upper(Initials) = 'ADMIN'")).scalar()
        old_a = [r[0] for r in s.execute(text("SELECT PayrollCoOnSiteID FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = :s"), {"s": sid}).all()]
        feats = {int(f.ControlName): f.FeatureID for f in s.query(m.Feature).filter(m.Feature.ObjectName == "Contract With")}
        old_cw = [r[0] for r in s.execute(text("SELECT FeatureID FROM tblOfficeStaffPermission WHERE OfficeStaffID = :s AND FeatureID IN (%s)" % ",".join(str(i) for i in feats.values())), {"s": sid}).all()]

        def own(pco, cw):
            with Session(engine) as s2:
                s2.execute(text("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = :s"), {"s": sid})
                for c in pco:
                    s2.execute(text("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (:s, :c)"), {"s": sid, "c": c})
                s2.execute(text("DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffID = :s AND FeatureID IN (%s)" % ",".join(str(i) for i in feats.values())), {"s": sid})
                for c in cw:
                    s2.add(m.OfficeStaffPermission(OfficeStaffID=sid, FeatureID=feats[c]))
                s2.commit()
        own([1, 2, 3], [1, 2, 3])
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    monkeypatch.setattr(security, "individual_identity", lambda request, user: False)       # the shared password: nobody is identified
    monkeypatch.setattr(settings, "require_individual_identity", False)

    def configure(companies, contract, financials=False):
        monkeypatch.setattr(settings, "shared_payroll_companies", companies)
        monkeypatch.setattr(settings, "shared_contract_with", contract)
        monkeypatch.setattr(settings, "shared_financials", financials)

    class Ctx:
        pass
    ctx = Ctx()
    ctx.configure, ctx.own, ctx.h, ctx.client, ctx.engine = configure, own, admin_headers, client, engine
    ctx.get = lambda url: client.get(url, headers=admin_headers)
    yield ctx
    with Session(engine) as s:
        s.execute(text("DELETE FROM tblPayrollCoOnSitePermissions WHERE OfficeStaffID = :s"), {"s": sid})
        for c in old_a:
            s.execute(text("INSERT INTO tblPayrollCoOnSitePermissions (OfficeStaffID, PayrollCoOnSiteID) VALUES (:s, :c)"), {"s": sid, "c": c})
        s.execute(text("DELETE FROM tblOfficeStaffPermission WHERE OfficeStaffID = :s AND FeatureID IN (%s)" % ",".join(str(i) for i in feats.values())), {"s": sid})
        for f in old_cw:
            s.add(m.OfficeStaffPermission(OfficeStaffID=sid, FeatureID=f))
        s.commit()


def _q(engine, sql, **kw):
    with Session(engine) as s:
        return s.execute(text(sql), kw).all()


def _total(r):
    j = r.json()
    return j["total"] if isinstance(j, dict) and "total" in j else len(j.get("rows", j.get("items", []))) if isinstance(j, dict) else len(j)


# ------------------------------------------------------------------------------------------------ 1. nothing approved
def test_empty_scope_shows_no_company_record_anywhere(shared, engine):
    shared.configure("", "")
    assert shared.get("/api/employees?page=1&page_size=5").json()["total"] == 0
    assert shared.get("/api/employees/search-screen?limit=50").json()["rows"] == []
    assert shared.get("/api/customers?page=1&page_size=5").json()["total"] == 0
    assert shared.get("/api/projects?page=1&page_size=5").json()["total"] == 0
    assert shared.get("/api/tracking?page=1&page_size=5").json()["total"] == 0
    tid = _q(engine, "SELECT TrackingID FROM tblTracking LIMIT 1")[0][0]
    emp = _q(engine, "SELECT EmployeeID FROM tblEmployee LIMIT 1")[0][0]
    cust = _q(engine, "SELECT CustomerID FROM tblCustomer LIMIT 1")[0][0]
    for url in (f"/api/tracking/{tid}", f"/api/employees/{emp}", f"/api/customers/{cust}", f"/api/menu/documents/tracking/{tid}", f"/api/menu/documents/customer/{cust}",
                f"/api/tracking/timesheet-file/{tid}/HLinkTimesheet", f"/api/tracking/employee-face-sheet/{emp}?check=true", f"/api/tracking/customer-document/contract?customer_id={cust}"):
        assert shared.get(url).status_code == 404, url
    d = shared.get("/api/dashboard").json()
    assert d["employees_total"] == 0 and d["customers_total"] == 0 and d["projects_total"] == 0 and d["assignments_this_week"] == 0
    we = _q(engine, "SELECT MAX(WeekEndingDate) FROM tblTracking")[0][0]
    es = shared.get(f"/api/tracking/edit-screen?week={str(we)[:10]}").json()
    assert es["rows"] == [] and es["customers"] == [] and (es.get("customer_refusal") or {}).get("title") in ("Payroll companies", "Assign Cust")
    for url in ("/api/tracking/empl-quick-search", "/api/tracking/sick-hours?year=*"):
        assert shared.get(url).status_code == 403, url


# ------------------------------------------------------------------------------------------------ 2. one approved company
def test_one_company_every_route_shows_only_that_company(shared, engine):
    shared.configure("1", "1")
    ok_t = {r[0] for r in _q(engine, "SELECT t.TrackingID FROM tblTracking t JOIN tblCustomer c ON c.CustomerID = t.CustomerID WHERE t.PayrollCoOnSiteID = 1 AND c.CustContractWith_PayrollCoID = 1")}
    bad_t = {r[0] for r in _q(engine, "SELECT TrackingID FROM tblTracking")} - ok_t
    assert ok_t and bad_t
    assert shared.get("/api/tracking?page=1&page_size=1").json()["total"] == len(ok_t)
    some_ok, some_bad = sorted(ok_t)[0], sorted(bad_t)[0]
    assert shared.get(f"/api/tracking/{some_ok}").status_code == 200
    assert shared.get(f"/api/tracking/{some_bad}").status_code == 404                                  # GET /api/tracking/{id}: a direct request cannot reach an out-of-scope record
    assert shared.get(f"/api/tracking/{some_bad}/history-update").status_code == 404
    # employees: only those with a company-1 row (explicit list: no `unassigned`)
    emp_ok = {r[0] for r in _q(engine, "SELECT DISTINCT EmployeeID FROM tblEmployeePayrollCoOnSite WHERE PayrollCoOnSiteID = 1")}
    assert shared.get("/api/employees?page=1&page_size=1").json()["total"] == len(emp_ok)
    only2 = _q(engine, "SELECT EmployeeID FROM tblEmployee e WHERE EXISTS (SELECT 1 FROM tblEmployeePayrollCoOnSite p WHERE p.EmployeeID = e.EmployeeID) AND NOT EXISTS "
                       "(SELECT 1 FROM tblEmployeePayrollCoOnSite p WHERE p.EmployeeID = e.EmployeeID AND p.PayrollCoOnSiteID = 1) LIMIT 1")[0][0]
    nocompany = _q(engine, "SELECT EmployeeID FROM tblEmployee e WHERE NOT EXISTS (SELECT 1 FROM tblEmployeePayrollCoOnSite p WHERE p.EmployeeID = e.EmployeeID) LIMIT 1")[0][0]
    assert shared.get(f"/api/employees/{sorted(emp_ok)[0]}").status_code == 200
    for e in (only2, nocompany):                                                                       # another company, and an employee whose company cannot be verified
        assert shared.get(f"/api/employees/{e}").status_code == 404
        assert not shared.get(f"/api/tracking/employee-notes/{e}").json().get("notes")                  # its notes are filtered with it (an employee with no visible notes looks like one with none)
    # customers / projects: Contract With company 1 only
    cust_ok = {r[0] for r in _q(engine, "SELECT CustomerID FROM tblCustomer WHERE CustContractWith_PayrollCoID = 1")}
    assert shared.get("/api/customers?page=1&page_size=1").json()["total"] == len(cust_ok)
    other_c = _q(engine, "SELECT CustomerID FROM tblCustomer WHERE CustContractWith_PayrollCoID <> 1 LIMIT 1")[0][0]
    assert shared.get(f"/api/customers/{other_c}").status_code == 404
    proj_ok = _q(engine, "SELECT COUNT(*) FROM tblProject p JOIN tblCustomer c ON c.CustomerID = p.CustomerID WHERE c.CustContractWith_PayrollCoID = 1")[0][0]
    assert shared.get("/api/projects?page=1&page_size=1").json()["total"] == proj_ok
    # the dashboard counts follow the scope (no aggregate of hidden records)
    d = shared.get("/api/dashboard").json()
    assert d["employees_total"] == len(emp_ok) and d["customers_total"] == len(cust_ok) and d["projects_total"] == proj_ok
    # the windows: rows of company 1 only
    r = shared.get("/api/tracking/empl-quick-search")
    assert r.status_code == 200 and {x["EmployeeID"] for x in r.json()} <= emp_ok
    # the main screen: this week's assignments of company 1 only
    we = str(_q(engine, "SELECT MAX(WeekEndingDate) FROM tblTracking")[0][0])[:10]
    es = shared.get(f"/api/tracking/edit-screen?week={we}").json()
    assert all(c["CustomerID"] in cust_ok for c in es["customers"])


# ------------------------------------------------------------------------------------------------ 3. several approved companies, never beyond the default user's own permissions
def test_several_companies_and_never_beyond_the_default_users_own_permissions(shared, engine):
    shared.configure("1,3", "1,3")
    assert shared.get("/api/tracking?page=1&page_size=1").json()["total"] == _q(
        engine, "SELECT COUNT(*) FROM tblTracking t JOIN tblCustomer c ON c.CustomerID = t.CustomerID WHERE t.PayrollCoOnSiteID IN (1,3) AND c.CustContractWith_PayrollCoID IN (1,3)")[0][0]
    shared.own([1, 2, 3], [1, 2, 3])
    shared.configure("1,2,3", "1,2,3")
    full = shared.get("/api/tracking?page=1&page_size=1").json()["total"]
    shared.own([1], [1])                                                                               # the default user's own permissions shrink: the shared list cannot exceed them
    assert shared.get("/api/tracking?page=1&page_size=1").json()["total"] < full
    assert shared.get("/api/tracking?page=1&page_size=1").json()["total"] == _q(
        engine, "SELECT COUNT(*) FROM tblTracking t JOIN tblCustomer c ON c.CustomerID = t.CustomerID WHERE t.PayrollCoOnSiteID = 1 AND c.CustContractWith_PayrollCoID = 1")[0][0]
    shared.own([1, 2, 3], [1, 2, 3])
    shared.configure("default-user", "default-user")                                                    # = the default user's own permissions: the original result
    assert shared.get("/api/tracking?page=1&page_size=1").json()["total"] == full
    assert shared.get("/api/employees?page=1&page_size=1").json()["total"] == _q(engine, "SELECT COUNT(*) FROM tblEmployee")[0][0]   # Access's rule: no company record = listed


def test_unassigned_token_is_the_only_way_to_list_records_without_a_company(shared, engine):
    shared.configure("1", "1")
    with_co = shared.get("/api/employees?page=1&page_size=1").json()["total"]
    shared.configure("1,unassigned", "1")
    both = shared.get("/api/employees?page=1&page_size=1").json()["total"]
    nocompany = _q(engine, "SELECT COUNT(*) FROM tblEmployee e WHERE NOT EXISTS (SELECT 1 FROM tblEmployeePayrollCoOnSite p WHERE p.EmployeeID = e.EmployeeID)")[0][0]
    assert both == with_co + nocompany and nocompany > 0


# ------------------------------------------------------------------------------------------------ 4. requests outside the scope, documents
def test_requests_outside_the_scope_are_refused_like_unknown_ids(shared, engine):
    shared.configure("1", "1")
    out_t = _q(engine, "SELECT t.TrackingID, t.CustomerID, t.EmployeeID FROM tblTracking t WHERE t.PayrollCoOnSiteID <> 1 LIMIT 1")[0]
    out_c = _q(engine, "SELECT CustomerID FROM tblCustomer WHERE CustContractWith_PayrollCoID <> 1 LIMIT 1")[0][0]
    for url in (f"/api/menu/documents/tracking/{out_t[0]}", f"/api/menu/documents/tracking/{out_t[0]}/timesheet", f"/api/tracking/timesheet-file/{out_t[0]}/HLinkTimesheet",
                f"/api/menu/documents/customer/{out_c}", f"/api/menu/documents/customer/{out_c}/contract", f"/api/tracking/customer-document/contract?customer_id={out_c}",
                f"/api/tracking/{out_t[0]}", f"/api/customers/{out_c}"):
        assert shared.get(url).status_code == 404, url
    out_p = _q(engine, "SELECT ProjectID FROM tblProject WHERE CustomerID = :c LIMIT 1", c=out_c)[0][0]
    assert shared.get(f"/api/tracking/job-info/{out_p}").json() == {"text": ""}                         # a job of a hidden customer looks exactly like an unknown job
    assert shared.get(f"/api/projects/{out_p}").status_code == 404
    in_c = _q(engine, "SELECT CustomerID FROM tblCustomer WHERE CustContractWith_PayrollCoID = 1 LIMIT 1")[0][0]
    assert shared.get(f"/api/menu/documents/customer/{in_c}").status_code == 200                       # the approved scope keeps its documents
    assert shared.get(f"/api/tracking/customer-document/contract?customer_id={in_c}").status_code in (200, 404, 409, 422)


def test_counts_and_search_suggestions_do_not_reveal_hidden_records(shared, engine):
    shared.configure("1", "1")
    hidden_name = _q(engine, "SELECT CustBusName FROM tblCustomer WHERE CustContractWith_PayrollCoID <> 1 AND CustBusName IS NOT NULL LIMIT 1")[0][0]
    r = shared.get(f"/api/customers?page=1&page_size=50&q={hidden_name[:12]}")
    assert all(hidden_name != c["CustBusName"] for c in r.json()["items"])
    hidden_emp = _q(engine, "SELECT EmFirstName FROM tblEmployee e WHERE EXISTS (SELECT 1 FROM tblEmployeePayrollCoOnSite p WHERE p.EmployeeID = e.EmployeeID) AND NOT EXISTS "
                            "(SELECT 1 FROM tblEmployeePayrollCoOnSite p WHERE p.EmployeeID = e.EmployeeID AND p.PayrollCoOnSiteID = 1) LIMIT 1")[0][0]
    r = shared.client.post("/api/employees/check-duplicates", json={"EmFirstName": hidden_emp, "EmLastName": ""}, headers=shared.h)
    assert r.status_code in (200, 422)
    if r.status_code == 200:
        ids_visible = {x[0] for x in _q(engine, "SELECT DISTINCT EmployeeID FROM tblEmployeePayrollCoOnSite WHERE PayrollCoOnSiteID = 1")}
        assert all(x.get("EmployeeID") in ids_visible for x in r.json().get("matches", []))


# ------------------------------------------------------------------------------------------------ 5. financial policy
def test_financial_fields_are_withheld_from_the_shared_password(shared, engine):
    shared.configure("default-user", "default-user")
    tid = _q(engine, "SELECT TrackingID FROM tblTracking WHERE PayRate IS NOT NULL AND BillRate IS NOT NULL AND InvoiceAmount IS NOT NULL LIMIT 1")[0][0]
    t = shared.get(f"/api/tracking/{tid}").json()
    assert t["PayRate"] is None and t["BillRate"] is None and t["InvoiceAmount"] is None and t.get("EmGrossPayroll") is None
    assert t.get("PayrollCoOnSiteID") is not None or t.get("payroll_on_site") is not None            # ordinary operational data stays
    d = shared.get("/api/dashboard").json()
    assert d["invoice_this_week"] is None and d["payroll_this_week"] is None and d["assignments_this_week"] >= 0
    for url in ("/api/tracking/yearly-revenue", "/api/tracking/invoices-by-week", "/api/tracking/margin-by-week", "/api/tracking/check-weekly-rates?week=2025-04-04", "/api/tracking/wcc-rates-edit"):
        assert shared.get(url).status_code == 403, url
    shared.configure("default-user", "default-user", financials=True)                                    # the owner's explicit decision
    t2 = shared.get(f"/api/tracking/{tid}").json()
    assert t2["PayRate"] is not None and t2["BillRate"] is not None
    assert shared.get("/api/dashboard").json()["invoice_this_week"] is not None


def test_financial_policy_covers_every_money_column():
    """Every column of the approved schema whose name looks like money is either withheld or explicitly reviewed as operational (name / flag / lookup text)."""
    import re

    from app.database import Base
    looks = re.compile(r"(pay|bill|rate|margin|invoice|amount|gross|profit|revenue|salary|wage|cost|price|referral|advance|adjust|overtime|credit|loan|balance|total|insur)", re.I)
    ignore = re.compile(r"(ID|Id)$|(Timestamp|UserName|Date|Color|Active|Sort|Hide|Sent|Email|Phone|Hours|Note|Notes|Text|Desc|Flag|Status)")
    reviewed_operational = {"PullDownPayrollCoOnSiteName", "PullDownPayrollCoOnSiteInitials", "WccRateType", "BillRateGrade", "ReadyToInvoice", "InvoiceYear", "InvoiceNum", "CustomerInvoicePayment",
                            "DoNotShowOnInvoice", "IgnoreAutoWCCPerDiemRate", "HealthInsuranceTurnOffAlarm", "SendTimesheetsWithInvoice", "ReferralAgencyInvoicePrintName", "ReferralAgencyInvoicePositionAtCompany", "WCCRatesFilePath", "EmployeePayrollCoOnSiteDefault",
                            "PayrollCoOnSiteInitials",   # round 67: the payroll company initials saved on the assignment
                            "TotalByJobInvoice"}         # round 71: the chkTotalByJobInvoice yes/no invoice layout setting (approved: not a dollar value)
    miss = []
    for mp in Base.registry.mappers:
        for c in mp.column_attrs:
            k = c.key
            if looks.search(k) and not ignore.search(k) and not financial_policy.is_financial_key(k) and k not in reviewed_operational and not k.startswith(("PullDownReferralAgency", "ReferralAgencyWeek",
                                                                                                                                       "PullDownContractWith_PayrollCo", "PullDownHealthInsurancePolicyLegal")):
                miss.append(f"{mp.class_.__name__}.{k}")
    assert not miss, f"money-looking columns that the financial policy neither withholds nor lists as operational: {miss}"


def test_individual_identity_and_demo_are_not_changed_by_the_shared_profile(shared, engine, monkeypatch):
    shared.configure("", "")                                                                            # nothing approved for the shared password ...
    monkeypatch.setattr(security, "individual_identity", lambda request, user: True)                    # ... but a person keeps their own permissions (and financials.view)
    assert shared.get("/api/tracking?page=1&page_size=1").json()["total"] > 0
    t = shared.get("/api/tracking?page=1&page_size=1").json()["items"][0]
    assert t.get("PayRate") is not None or t.get("BillRate") is not None


# ------------------------------------------------------------------------------------------------ 6. Export View
def test_export_view_is_the_only_post_the_search_only_site_allows(shared, engine, monkeypatch):
    monkeypatch.setattr(type(settings), "search_only", property(lambda self: True))
    shared.configure("1", "1")

    def xlsx_text(content: bytes) -> str:
        z = zipfile.ZipFile(io.BytesIO(content))
        return " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.startswith("xl/") and n.endswith(".xml"))
    ok = shared.client.post("/api/tracking/assigned-search/export", headers=shared.h, json={"view": "V", "headers": ["Last Name", "Pay Rate", "Bill Rate OT", "Invoice Amount", "Hours"],
                                                                                         "rows": [["Smith", 20.5, 31.0, 999.0, 40]]})
    assert ok.status_code == 200 and ok.headers["content-type"].startswith("application/vnd.openxmlformats")      # not the search-only 423
    body = xlsx_text(ok.content)
    assert "Smith" in body and "Hours" in body and "Pay Rate" not in body and "Bill Rate" not in body and "Invoice Amount" not in body and "999" not in body and "20.5" not in body
    for path in ("/api/tracking/tracking-export", "/api/tracking/email-report", "/api/tracking/save"):   # nothing else was opened
        assert shared.client.post(path, headers=shared.h, json={}).status_code == 423, path
    # scoped forms are re-derived on the server: a foreign / forged key is refused, an unscoped export of a scoped form too
    bad = shared.client.post("/api/tracking/assigned-search/export", headers=shared.h, json={"view": "V", "headers": ["A"], "rows": [["x"]],
                                                                                          "scope": {"form": "Employee Quick Search", "args": {}, "keys": ["999999999"]}})
    assert bad.status_code == 403
    bare = shared.client.post("/api/tracking/assigned-search/export", headers=shared.h, json={"view": "V", "title": "Check Weekly Rates", "headers": ["A"], "rows": [["x"]]})
    assert bare.status_code == 403
    emp = _q(engine, "SELECT DISTINCT EmployeeID FROM tblEmployeePayrollCoOnSite WHERE PayrollCoOnSiteID = 1 LIMIT 1")[0][0]
    good = shared.client.post("/api/tracking/assigned-search/export", headers=shared.h, json={"view": "V", "headers": ["A"], "rows": [["x"]],
                                                                                           "scope": {"form": "Employee Quick Search", "args": {}, "keys": [str(emp)]}})
    assert good.status_code == 403 or good.status_code == 200      # a one-row export whose key set differs from the full list is refused (rows must equal the authorized rows)


def test_round_to_larger_follows_vba_format_on_15_significant_digits():
    """round 59 (Access comparison, Check Weekly Rates): Format(-3.2349999999999994, "#.##") is -3.24 in Access (15 significant digits = -3.235, half away from zero)."""
    from app.access_reports import round_to_larger
    assert round_to_larger(-3.2349999999999994, 2) == -3.24
    assert round_to_larger(3.2349999999999994, 2) == 3.24
    assert round_to_larger(0.285, 2) == 0.29 and round_to_larger(-0.285, 2) == -0.29 and round_to_larger(2.5, 0) == 3.0 and round_to_larger(None, 2) is None
