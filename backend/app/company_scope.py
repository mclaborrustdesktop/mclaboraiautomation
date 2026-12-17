"""Company scope of one request, enforced on the SERVER for every ORM query of the request's database session (round 59).

Why here: the website has ~300 routes (the This Week screens, the older Employees / Projects / Tracking / Customers pages, the dashboard, the reports, the documents, the exports). A filter
written route by route was shown (round 58 audit) to miss routes. This module attaches ONE scope to the request's session when the caller is resolved (security.get_current_user) and a
`do_orm_execute` hook adds loader criteria to every SELECT on the company-keyed tables, so a route cannot forget it and a route added later is covered. Raw SQL (`text()`) is not used on
these tables (checked), and the tests assert it.

Two company relationships, never inferred from each other:
* PAYROLL COMPANY ON SITE (tblPullDownPayrollCoOnSite; tblTracking.PayrollCoOnSiteID, tblEmployeePayrollCoOnSite) - the assignment and the employee. Shared password: SHARED_PAYROLL_COMPANIES.
* CONTRACT WITH (tblPullDownContractWith_PayrollCo; tblCustomer.CustContractWith_PayrollCoID, Access's qryContractWithPermissions) - the customer and its jobs. Shared password: SHARED_CONTRACT_WITH.

Rules (a record whose scope cannot be verified is NOT shown - fail closed):
* assignment (tblTracking): its PayrollCoOnSiteID is allowed AND its customer is visible; no company = hidden;
* employee: has a tblEmployeePayrollCoOnSite row of an allowed company (the Employee Quick Search rule); every table keyed by EmployeeID (notes, licenses, sick / vacation hours, adjustments,
  contacts ...) follows its employee; the company memberships shown are only the allowed ones;
* customer: its Contract With company is allowed; a customer WITHOUT one is visible only to individual identities (the existing Access rule), never to the shared password; every table keyed
  by CustomerID (weeks, notes, permits, foremen ...) follows its customer; a job (tblProject) and its weeks follow the customer.
Demo data (not real data / production) is not restricted. An individual identity (Cloudflare Access, dormant) keeps its own per-window permission rules and prepared guards (unchanged); the
SHARED password gets this session filter: what the owner approved (empty = nothing) and never beyond the SITE_DEFAULT_USER record's own permissions.
"""
from __future__ import annotations

from fastapi import Request
from sqlalchemy import event, or_, select
from sqlalchemy.orm import Session, with_loader_criteria

from . import models as m
from .config import settings
from .database import Base

_NOT_COMPANY_KEYED = {"Employee", "Tracking", "EmployeePayrollCoOnSite", "Customer", "ConcurrentOfficeStaff", "Project", "ProjectWeek", "ProjectGeneralContractor", "PayrollCoOnSitePermission"}


def _parse(value: str | None):
    """"" -> None (nothing approved); "default-user"; or (set of ids, unassigned_allowed) for "3,5,unassigned"."""
    v = (value or "").strip().lower()
    if not v:
        return None
    if v == "default-user":
        return "default-user"
    parts = [x.strip() for x in v.split(",") if x.strip()]
    return ({int(x) for x in parts if x.isdigit()}, "unassigned" in parts)


def shared_payroll_companies():
    """SHARED_PAYROLL_COMPANIES: None = nothing approved, "default-user", or (ids, unassigned_allowed)."""
    return _parse(settings.shared_payroll_companies)


def shared_contract_companies():
    """SHARED_CONTRACT_WITH: None = nothing approved, "default-user", or (ids, unassigned_allowed)."""
    return _parse(settings.shared_contract_with)


def restricted() -> bool:
    return bool(settings.is_real_data or settings.is_production or settings.require_individual_identity)


def build(request: Request, db: Session, user) -> dict | None:
    """The scope of this request, or None when the data is not restricted (demo)."""
    if not restricted():
        return None
    from .report_forms import permitted_pcos
    from .routers.tracking import user_scope
    from .security import individual_identity

    own_companies = set(permitted_pcos(db, user))
    own_contract = set(user_scope(db, user)["pcos"])
    if individual_identity(request, user):           # a person (Cloudflare Access / per-user sign-in, dormant): their own per-window rules and prepared guards apply exactly as before; no session filter
        return None
    if settings.require_individual_identity:        # strict (prepared) mode: a session that is not a person sees nothing
        return {"companies": set(), "contract": set(), "shared": True, "unassigned_employees": False, "unassigned_customers": False}
    sp, sc = shared_payroll_companies(), shared_contract_companies()
    # "default-user" = the default user's own permissions WITH Access's rule for records that have no company (an employee without a tblEmployeePayrollCoOnSite row, a customer without a
    # Contract With): they are listed for everyone in Access, so they stay listed. An explicit list shows them only when it contains the word "unassigned". Nothing approved = nothing.
    if sp is None:
        companies, un_emp = set(), False
    elif sp == "default-user":
        companies, un_emp = own_companies, True
    else:
        companies, un_emp = own_companies & sp[0], bool(sp[1])
    if sc is None:
        contract, un_cust = set(), False
    elif sc == "default-user":
        contract, un_cust = own_contract, True
    else:
        contract, un_cust = own_contract & sc[0], bool(sc[1])
    return {"companies": companies, "contract": contract, "shared": True, "unassigned_employees": un_emp, "unassigned_customers": un_cust}


def attach(request: Request, db: Session, user) -> dict | None:
    scope = build(request, db, user)
    db.info["company_scope"] = scope
    db.info.pop("_company_options", None)
    # the shared password never sees company financial figures unless the owner allowed it (SHARED_FINANCIALS): financial_policy.py, enforced on every response (main.py)
    request.state.strip_financial = bool(scope is not None and scope["shared"] and not settings.shared_financials)
    return scope


def current(db: Session) -> dict | None:
    return db.info.get("company_scope")


def _options(scope: dict) -> list:
    comp, cw, allow_null = tuple(sorted(scope["companies"])), tuple(sorted(scope["contract"])), bool(scope["unassigned_customers"])
    ct, ep, pj = m.Customer.__table__.c, m.EmployeePayrollCoOnSite.__table__.c, m.Project.__table__.c
    cust_cond = or_(ct.CustContractWith_PayrollCoID.in_(cw), ct.CustContractWith_PayrollCoID.is_(None)) if allow_null else ct.CustContractWith_PayrollCoID.in_(cw)
    vis_cust = select(ct.CustomerID).where(cust_cond)
    vis_emp = select(ep.EmployeeID).where(ep.PayrollCoOnSiteID.in_(comp))
    any_co = select(ep.EmployeeID).where(ep.EmployeeID.is_not(None))
    un_emp = bool(scope["unassigned_employees"])

    def emp_ok(col):
        return or_(col.in_(vis_emp), col.not_in(any_co)) if un_emp else col.in_(vis_emp)
    vis_proj = select(pj.ProjectID).where(pj.CustomerID.in_(vis_cust))
    opts = [
        with_loader_criteria(m.Customer, or_(m.Customer.CustContractWith_PayrollCoID.in_(cw), m.Customer.CustContractWith_PayrollCoID.is_(None)) if allow_null
                             else m.Customer.CustContractWith_PayrollCoID.in_(cw)),
        with_loader_criteria(m.Tracking, (m.Tracking.PayrollCoOnSiteID.in_(comp)) & (m.Tracking.CustomerID.in_(vis_cust))),
        with_loader_criteria(m.Employee, emp_ok(m.Employee.EmployeeID)),
        with_loader_criteria(m.EmployeePayrollCoOnSite, m.EmployeePayrollCoOnSite.PayrollCoOnSiteID.in_(comp)),
        with_loader_criteria(m.Project, m.Project.CustomerID.in_(vis_cust)),
        with_loader_criteria(m.ProjectWeek, m.ProjectWeek.ProjectID.in_(vis_proj)),
        with_loader_criteria(m.ProjectGeneralContractor, m.ProjectGeneralContractor.ProjectID.in_(vis_proj)),
    ]
    for mapper in Base.registry.mappers:
        cls, keys = mapper.class_, {c.key for c in mapper.column_attrs}
        if cls.__name__ in _NOT_COMPANY_KEYED:
            continue
        if "EmployeeID" in keys:
            opts.append(with_loader_criteria(cls, emp_ok(cls.EmployeeID)))
        elif "CustomerID" in keys:
            opts.append(with_loader_criteria(cls, cls.CustomerID.in_(vis_cust)))
    return opts


@event.listens_for(Session, "do_orm_execute")
def _apply_company_scope(state) -> None:
    scope = state.session.info.get("company_scope")
    if scope is None or not state.is_select or state.is_column_load:
        return
    opts = state.session.info.get("_company_options")
    if opts is None:
        opts = state.session.info["_company_options"] = _options(scope)
    state.statement = state.statement.options(*opts)


def describe(db: Session) -> dict:
    """What the scope of this session is (ids only) - for the audit trail and the tests."""
    s = current(db)
    return {"restricted": s is not None, "companies": sorted(s["companies"]) if s else None, "contract_with": sorted(s["contract"]) if s else None, "shared": s["shared"] if s else None}
