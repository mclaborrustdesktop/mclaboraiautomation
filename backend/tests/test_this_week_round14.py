"""This Week round 14: the per-user customer permissions (FillCustomerSelectDropDown / SetCustomerID / FillCustomerMenu / the
job drop-down) and basMcLabor.SetEmployeeMaxFields on the assignment paths that call it in Access."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app import models as m
from app.seed import access_week_year
from app.routers.tracking import set_employee_max_fields

REFUSAL = "The logged in user is not set up as a salesman and cannot view Tracking records."


def _me(client, h):
    return client.get("/api/auth/me", headers=h).json()["OfficeStaffID"]


def _busy_week(s: Session) -> str:
    """The demo week with the most assignments (it has customer weeks for the Customer Menu)."""
    from sqlalchemy import func
    return s.query(m.Tracking.WeekEndingDate).group_by(m.Tracking.WeekEndingDate).order_by(func.count().desc()).first()[0].isoformat()


def _fri(weeks_ahead: int) -> date:
    d = date.today() + timedelta(weeks=weeks_ahead)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _new_employee(s: Session, pcos: list[int]) -> int:
    e = m.Employee(EmFirstName="Maxfield", EmLastName=f"Test{datetime.now().microsecond}")
    s.add(e)
    s.flush()
    for p in pcos:
        s.add(m.EmployeePayrollCoOnSite(EmployeeID=e.EmployeeID, PayrollCoOnSiteID=p))
    return e.EmployeeID


def _row(s: Session, eid: int, pco: int | None, we: date, project: m.Project, expense: int | None = None) -> int:
    aw, ay = access_week_year(we)
    t = m.Tracking(CustomerID=project.CustomerID, ProjectID=project.ProjectID, EmployeeID=eid, PayrollCoOnSiteID=pco,
                   AssignWeek=aw, AssignYear=ay, WeekEndingDate=we, ExpenseTypeID=expense)
    s.add(t)
    s.flush()
    return t.TrackingID


def test_set_employee_max_fields_matches_access(engine):
    with Session(engine) as s:
        pcs = [p.PullDownPayrollCoOnSiteID for p in s.query(m.PullDownPayrollCoOnSite).order_by(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteID)][:2]
        proj = s.query(m.Project).filter(m.Project.ExpenseTypeID.is_(None)).first()
        eid = _new_employee(s, pcs)
        w1, w2, w3 = _fri(80), _fri(81), _fri(82)
        a1 = _row(s, eid, pcs[0], w1, proj)
        a2a = _row(s, eid, pcs[0], w2, proj)
        a2b = _row(s, eid, pcs[0], w2, proj)          # same date: the higher TrackingID wins
        _row(s, eid, pcs[0], w3, proj, expense=1)     # an expense row is not in qryTracking_WeekEndingDate
        b3 = _row(s, eid, pcs[1], w3, proj)
        set_employee_max_fields(s, [(eid, pcs[0])])   # only the listed pair counts for the employee
        e = s.get(m.Employee, eid)
        assert (e.MaxWeekEndingDate.date(), e.MaxTrackingID) == (w2, max(a2a, a2b))
        ep = {x.PayrollCoOnSiteID: x for x in s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=eid)}
        assert (ep[pcs[0]].EmployeePayrollCoOnSiteMaxWeekEndingDate.date(), ep[pcs[0]].EmployeePayrollCoOnSiteMaxTrackingID) == (w2, max(a2a, a2b))
        assert ep[pcs[1]].EmployeePayrollCoOnSiteMaxTrackingID is None       # not listed: untouched
        set_employee_max_fields(s, [(eid, pcs[0]), (eid, pcs[1])])
        assert (e.MaxWeekEndingDate.date(), e.MaxTrackingID) == (w3, b3)
        assert ep[pcs[1]].EmployeePayrollCoOnSiteMaxTrackingID == b3
        # a Null payroll company never matches: the employee is nulled (Step C) and nothing sets it again
        set_employee_max_fields(s, [(eid, None)])
        assert (e.MaxWeekEndingDate, e.MaxTrackingID) == (None, None)
        # a listed pair with no rows left stays Null even though the other pair still has rows
        for t in s.query(m.Tracking).filter_by(EmployeeID=eid, PayrollCoOnSiteID=pcs[0]):
            s.delete(t)
        set_employee_max_fields(s, [(eid, pcs[0])])
        assert (e.MaxWeekEndingDate, e.MaxTrackingID) == (None, None) and ep[pcs[0]].EmployeePayrollCoOnSiteMaxTrackingID is None
        assert a1 not in {t.TrackingID for t in s.query(m.Tracking).filter_by(EmployeeID=eid)}
        s.rollback()


def test_max_fields_follow_new_assignment_delete_and_transfer(client, admin_headers, engine):
    week = _fri(70)
    with Session(engine) as s:
        ps = [p for p in s.query(m.Project).filter(m.Project.ExpenseTypeID.is_(None)).order_by(m.Project.ProjectID)
              if p.customer and not p.customer.FutureSales and p.customer.CustStatusID != 2 and p.customer.CustContractWith_PayrollCoID != 8]
        p1 = ps[0]
        p2 = next(p for p in ps if p.CustomerID != p1.CustomerID)
        pco = s.query(m.PullDownPayrollCoOnSite).first().PullDownPayrollCoOnSiteID
        eid = _new_employee(s, [pco])
        earlier = _row(s, eid, pco, week - timedelta(days=14), p1)
        s.commit()
        ids = dict(c1=p1.CustomerID, p1=p1.ProjectID, c2=p2.CustomerID, p2=p2.ProjectID)

    def mx():
        with Session(engine) as s:
            e = s.get(m.Employee, eid)
            ep = s.query(m.EmployeePayrollCoOnSite).filter_by(EmployeeID=eid, PayrollCoOnSiteID=pco).one()
            return (e.MaxWeekEndingDate.date() if e.MaxWeekEndingDate else None, e.MaxTrackingID,
                    ep.EmployeePayrollCoOnSiteMaxTrackingID)

    # New Assignment (cmdCreateJobAssignment_Click -> SetEmployeeMaxFields)
    body = {"week": week.isoformat(), "customer_id": ids["c1"], "project_id": ids["p1"], "start_day": 1,
            "employees": [{"employee_id": eid, "payroll_co_on_site_id": pco}], "confirm_no_wcc": True}
    r = client.post("/api/tracking/new-assignment", headers=admin_headers, json=body)
    assert r.status_code == 200, r.text
    new_id = r.json()["created"][0]
    assert mx() == (week, new_id, new_id)
    # Add Future Assignments reuses the New Assignment's pairs
    fut_week = week + timedelta(days=7)
    r = client.post("/api/tracking/future-assignments", headers=admin_headers,
                    json={"picks": [{"tracking_id": new_id, "week_ending": fut_week.isoformat()}], "new_assignment_ids": [new_id]})
    assert r.status_code == 200, r.text
    fut_id = r.json()["created"][0]
    assert mx() == (fut_week, fut_id, fut_id)
    # Delete Future Assignments: per row, back to the New Assignment's week
    assert client.post("/api/tracking/delete-future", headers=admin_headers, json={"ids": [fut_id]}).status_code == 200
    assert mx() == (week, new_id, new_id)
    # Transfer Employee: the 'X' pair -> the new row
    base = {"week": week.isoformat(), "from_customer_id": ids["c1"], "from_project_id": ids["p1"], "end_day": 3,
            "employees": [{"employee_id": eid, "payroll_co_on_site_id": pco}], "to_customer_id": ids["c2"], "to_project_id": ids["p2"], "start_day": 4}
    r = client.post("/api/tracking/transfer", headers=admin_headers, json=base).json()
    assert r["message"] == "The employees were transferred.", r
    moved = r["created"][0]
    assert mx() == (week, moved, moved)          # same week: the higher TrackingID
    # Delete (SaveData with Selected rows): the remaining latest row
    r = client.post("/api/tracking/delete-selected", headers=admin_headers, json={"ids": [moved, new_id], "week": week.isoformat()})
    assert r.status_code == 200, r.text
    assert mx() == (week - timedelta(days=14), earlier, earlier)


def _cw_perms(s: Session, me: int):
    return (s.query(m.OfficeStaffPermission).join(m.Feature, m.Feature.FeatureID == m.OfficeStaffPermission.FeatureID)
            .filter(m.OfficeStaffPermission.OfficeStaffID == me, m.Feature.ObjectName == "Contract With"))


def _set_scope(engine, me: int, see: int | None, *, pcos: list[int] | None = None):
    """Changes the test user's see-customers value / 'Contract With' features; returns the previous state for _restore."""
    with Session(engine) as s:
        row = s.query(m.PullDownSalesman).filter_by(OfficeStaffID=me).order_by(m.PullDownSalesman.PullDownSalesmanID).first()
        prev = (row.PullDownSalesmanID, row.PullDownSalesmanSeeCustomersID, [p.FeatureID for p in _cw_perms(s, me)])
        row.PullDownSalesmanSeeCustomersID = see
        if pcos is not None:
            for p in _cw_perms(s, me).all():
                s.delete(p)
            feats = s.query(m.Feature).filter(m.Feature.ObjectName == "Contract With", m.Feature.ControlName.in_([str(p) for p in pcos]))
            s.add_all([m.OfficeStaffPermission(OfficeStaffID=me, FeatureID=f.FeatureID) for f in feats])
        s.commit()
        return prev


def _restore(engine, me, prev):
    sid, see, fids = prev
    with Session(engine) as s:
        s.get(m.PullDownSalesman, sid).PullDownSalesmanSeeCustomersID = see
        for p in _cw_perms(s, me).all():
            s.delete(p)
        s.add_all([m.OfficeStaffPermission(OfficeStaffID=me, FeatureID=f) for f in fids])
        s.commit()


def test_per_user_customer_permissions(client, admin_headers, engine):
    me = _me(client, admin_headers)
    with Session(engine) as s:
        wk = _busy_week(s)
        my_sm = s.query(m.PullDownSalesman).filter_by(OfficeStaffID=me).order_by(m.PullDownSalesman.PullDownSalesmanID).first().PullDownSalesmanID
        listed = {c.CustomerID: c for c in s.query(m.Customer).filter(m.Customer.CustomerProfileTypeID == 1, m.Customer.CustomerShowInTracking.is_(True))}
        own = {c for c, x in listed.items() if my_sm in (x.SalesmanID, x.ContractSalesmanID) or (x.SalesmanID is None and x.ContractSalesmanID is None)}
        other = next(c for c in listed if c not in own)
        pc_all = [p.PullDownContractWith_PayrollCoID for p in s.query(m.PullDownContractWithPayrollCo)]
        some_pc = next(x.CustContractWith_PayrollCoID for x in listed.values() if x.CustContractWith_PayrollCoID is not None)
    scr = lambda q="": client.get(f"/api/tracking/edit-screen?week={wk}{q}", headers=admin_headers).json()  # noqa: E731
    # the website's sign-in (administrator) sees every customer, editable (see-customers 3)
    d = scr()
    assert {c["CustomerID"] for c in d["customers"]} == set(listed) and all(c["see_customer"] for c in d["customers"])
    assert d["customer_refusal"] is None
    prev = _set_scope(engine, me, 1)
    try:
        assert {c["CustomerID"] for c in scr()["customers"]} == own                     # case 1: own + no salesman at all
        _set_scope(engine, me, 2)
        d = scr(f"&customer_id={other}")
        assert {c["CustomerID"] for c in d["customers"]} == set(listed)
        assert {c["CustomerID"] for c in d["customers"] if not c["see_customer"]} == set(listed) - own
        assert d["see_customer"] is False                                              # ControlsReadOnly True
        _set_scope(engine, me, 7)                                                      # no Case Else: everyone read-only
        assert not any(c["see_customer"] for c in scr()["customers"])
        # qryContractWithPermissions: a payroll company the user may not see drops its customers (and the arrows' list)
        _set_scope(engine, me, 3, pcos=[p for p in pc_all if p != some_pc])
        d = scr()
        assert {c["CustomerID"] for c in d["customers"]} == {c for c, x in listed.items() if x.CustContractWith_PayrollCoID != some_pc}
        with Session(engine) as s:
            bad = {c.CustomerID for c in s.query(m.Customer).filter_by(CustContractWith_PayrollCoID=some_pc)}
        assert not bad & {a["CustomerID"] for a in d["assigned_customers"]}
        menu = client.get(f"/api/tracking/customer-menu?week={wk}", headers=admin_headers).json()
        assert menu["ok"] and menu["customers"] and not bad & {c["CustomerID"] for c in menu["customers"]}
        # not a salesman: the drop-down is empty with the Assign Cust message; the Customer Menu does not open
        _set_scope(engine, me, None)
        d = scr()
        assert d["customers"] == [] and d["customer_refusal"] == {"title": "Assign Cust", "message": REFUSAL}
        assert client.get(f"/api/tracking/customer-menu?week={wk}", headers=admin_headers).json() == \
            {"ok": False, "title": "Customer Menu", "message": REFUSAL}
    finally:
        _restore(engine, me, prev)


def test_customer_menu_case1_and_setup_list(client, admin_headers, engine):
    me = _me(client, admin_headers)
    with Session(engine) as s:
        wk = _busy_week(s)
    full = client.get(f"/api/tracking/customer-menu?week={wk}", headers=admin_headers).json()
    assert full["ok"] and full["customers"]
    with Session(engine) as s:
        my_sm = s.query(m.PullDownSalesman).filter_by(OfficeStaffID=me).order_by(m.PullDownSalesman.PullDownSalesmanID).first().PullDownSalesmanID
        cust = {c["CustomerID"]: s.get(m.Customer, c["CustomerID"]) for c in full["customers"]}
        # the setup list: the menu customers whose stored CustomerIsSetUp is not true
        assert {r["CustomerID"] for r in full["setup"]} == {c for c, x in cust.items() if not x.CustomerIsSetUp}
        # give the user one of them; case 1 has no "both Null" clause on the menu
        target = next(iter(cust))
        old = cust[target].SalesmanID
        s.get(m.Customer, target).SalesmanID = my_sm
        s.commit()
    prev = _set_scope(engine, me, 1)
    try:
        menu = client.get(f"/api/tracking/customer-menu?week={wk}", headers=admin_headers).json()
        with Session(engine) as s:
            expect = {c for c in cust if my_sm in (s.get(m.Customer, c).SalesmanID, s.get(m.Customer, c).ContractSalesmanID)}
        assert {c["CustomerID"] for c in menu["customers"]} == expect and target in expect
        assert menu["all_placeholders"] == full["all_placeholders"]       # the header total keeps every permitted customer
    finally:
        _restore(engine, me, prev)
        with Session(engine) as s:
            s.get(m.Customer, target).SalesmanID = old
            s.commit()


def test_job_dropdown_hides_do_not_show_in_tracking(client, admin_headers, engine):
    with Session(engine) as s:
        wk = _busy_week(s)
        t = s.query(m.Tracking).filter(m.Tracking.WeekEndingDate == date.fromisoformat(wk), m.Tracking.ProjectID.is_not(None)).first()
        cid, pid = t.CustomerID, t.ProjectID
        s.get(m.Project, pid).DoNotShowInTracking = True
        s.commit()
    try:
        jobs = client.get(f"/api/tracking/edit-screen?week={wk}&customer_id={cid}", headers=admin_headers).json()["projects"]
        assert pid not in {p["ProjectID"] for p in jobs}          # no "All Jobs in Tracking" feature in the demo
    finally:
        with Session(engine) as s:
            s.get(m.Project, pid).DoNotShowInTracking = None
            s.commit()
    jobs = client.get(f"/api/tracking/edit-screen?week={wk}&customer_id={cid}", headers=admin_headers).json()["projects"]
    assert pid in {p["ProjectID"] for p in jobs}


def test_health_insurance_calculator(client, admin_headers, engine):
    """frmHealthInsuranceCalculator over test-only policies (the demo holds no office price list)."""
    assert client.get("/api/tracking/margin-calc/health-policies", headers=admin_headers).json() == []
    with Session(engine) as s:
        pcs = sorted(s.query(m.PullDownContractWithPayrollCo).all(), key=lambda p: (p.PullDownContractWith_PayrollCoInitials or "").lower())
        a = m.PullDownHealthInsurancePolicy(PullDownHealthInsurancePolicyContractWith_PayrollCoID=pcs[-1].PullDownContractWith_PayrollCoID,
                                            PullDownHealthInsurancePolicyDesc="Zeta", PullDownHealthInsurancePolicyLegalName="Z plan",
                                            PullDownHealthInsurancePolicyCostFamily=1000, PullDownHealthInsurancePolicyCostIndividual=250.4,
                                            PullDownHealthInsurancePolicyCostIndividualAndSpouse=None, PullDownHealthInsurancePolicyCostIndividualAndChild=600)
        b = m.PullDownHealthInsurancePolicy(PullDownHealthInsurancePolicyContractWith_PayrollCoID=pcs[0].PullDownContractWith_PayrollCoID,
                                            PullDownHealthInsurancePolicyDesc="Alpha", PullDownHealthInsurancePolicyLegalName="A plan",
                                            PullDownHealthInsurancePolicyCostFamily=480)
        s.add_all([a, b])
        s.commit()
        ids = (a.PullDownHealthInsurancePolicyID, b.PullDownHealthInsurancePolicyID)
    try:
        lst = client.get("/api/tracking/margin-calc/health-policies", headers=admin_headers).json()
        assert [p["id"] for p in lst] == [ids[1], ids[0]]             # ORDER BY initials, desc, legal name; not filtered
        q = client.post("/api/tracking/margin-calc/health-quote", headers=admin_headers,
                        json={"pay_rate": 20, "wcc_tracking": 7.5, "policy_id": ids[0]}).json()
        assert q["overhead"] == 1.075
        f, i, sp, ch = (q["types"][t] for t in ("Family", "Individual", "IndividualAndSpouse", "IndividualAndChild"))
        assert (f["cost_per_hr"], f["deduction"], f["after"]) == (6.25, 5.81, 14.19)      # 1000/160; 6.25/1.075 = 5.8139 -> 5.81
        assert (i["cost_per_hr"], i["deduction"]) == (1.57, 1.46)                            # 250.4/160 = 1.565 -> 1.57 (away from zero)
        assert sp == {"cost": None, "cost_per_hr": None, "deduction": None, "before": 20, "after": None}   # Null carries through
        assert ch["cost_per_hr"] == 3.75 and ch["after"] == 16.51
        # no Wcc: deduction and pay-after Null; no pay rate: pay-after Null
        q = client.post("/api/tracking/margin-calc/health-quote", headers=admin_headers, json={"pay_rate": None, "wcc_tracking": None, "policy_id": ids[0]}).json()
        assert q["overhead"] is None and q["types"]["Family"]["cost_per_hr"] == 6.25 and q["types"]["Family"]["deduction"] is None
    finally:
        with Session(engine) as s:
            for pid in ids:
                s.delete(s.get(m.PullDownHealthInsurancePolicy, pid))
            s.commit()


def test_email_templates_editor(client, admin_headers, engine):
    """frmEmailTemplates: no invented templates; Valid, Save (insert / update), PlainText for Text, the list filter and sort,
    Up / Down / Delete with renumbering, the newsletter columns, the query field picker, Company Address and Preview."""
    B = "/api/tracking/email-templates"
    assert client.get(f"{B}?type=Customer", headers=admin_headers).json()["rows"] == []
    assert client.get(B, headers=admin_headers).json()["rows"] == []                  # a blank Type filter lists nothing
    base = {"EmailTemplate": "Welcome", "EmailTemplateType": "Customer", "EmailTemplateSendType": "Email", "EmailTemplateSort": 1,
            "EmailTemplateQuery": "qryEmailTemplates_Customer", "EmailTemplateSubject": "Hello [CustBusName]",
            "EmailTemplateBody": "<div>Dear [CustomerContactFName], from [OfficeStaffFullName] [Signature]</div>"}
    for k, msg in (("EmailTemplate", "Template"), ("EmailTemplateType", "Email Type"), ("EmailTemplateSendType", "Send Type"),
                   ("EmailTemplateSubject", "Subject"), ("EmailTemplateBody", "Body")):
        r = client.post(B, headers=admin_headers, json={**base, k: None}).json()
        assert (r["ok"], r["title"], r["message"]) == (False, "Missing Information", f"Please enter a value for {msg}.")
    # an Email with a Newsletter needs no Body
    assert client.post(B, headers=admin_headers, json={**base, "EmailTemplateBody": None, "EmailTemplateReportID": 1, "EmailTemplate": "N", "EmailTemplateType": "Newsletter"}).json()["ok"]
    a = client.post(B, headers=admin_headers, json=base).json()["template"]
    assert client.get(f"{B}/meta/name-check?name=Welcome", headers=admin_headers).json() == {"exists": True}
    assert client.get(f"{B}/meta/next-sort?type=Customer", headers=admin_headers).json() == {"sort": 2}
    t2 = client.post(B, headers=admin_headers, json={**base, "EmailTemplate": "Reminder", "EmailTemplateSort": 2, "EmailTemplateSendType": "Text",
                                                     "EmailTemplateBody": "<div>Hi&nbsp;[CustBusName]</div><div>See you</div>"}).json()["template"]
    assert t2["EmailTemplateBody"] == "Hi [CustBusName]\r\nSee you"                   # PlainText for a Text template
    t3 = client.post(B, headers=admin_headers, json={**base, "EmailTemplate": "Zeta", "EmailTemplateSort": 3}).json()["template"]
    names = lambda q="": [r["EmailTemplate"] for r in client.get(f"{B}?type=Customer{q}", headers=admin_headers).json()["rows"]]  # noqa: E731
    assert names() == ["Welcome", "Reminder", "Zeta"] and names("&send_type=Text") == ["Reminder"] and names("&search=MIN") == ["Reminder"]
    # Up / Down over the filtered list
    sel = {"type": "Customer", "sel_top": 1, "sel_height": 1}
    assert client.post(f"{B}/move?direction=up", headers=admin_headers, json=sel).json()["message"] == \
        "The selection of records is already as far up as it will go."
    assert client.post(f"{B}/move?direction=down", headers=admin_headers, json={**sel, "sel_height": 3}).json()["message"] == \
        "Rather than select all the records, select a subset of records that you wish to move."
    assert client.post(f"{B}/move?direction=down", headers=admin_headers, json=sel).json() == {"ok": True, "sel_top": 2}
    assert names() == ["Reminder", "Welcome", "Zeta"]
    # the newsletter columns go when the Newsletter selection is removed; a copy carries them
    with Session(engine) as s:
        s.get(m.EmailTemplate, a["EmailTemplateID"]).EmailTemplateText1 = "<b>news</b>"
        s.commit()
    cp = client.post(B, headers=admin_headers, json={**base, "EmailTemplate": "Welcome copy", "EmailTemplateSort": 4, "copy_from_id": a["EmailTemplateID"]}).json()
    with Session(engine) as s:
        assert s.get(m.EmailTemplate, cp["template"]["EmailTemplateID"]).EmailTemplateText1 == "<b>news</b>"
    client.post(B, headers=admin_headers, json={**base, "EmailTemplateID": a["EmailTemplateID"], "EmailTemplateSort": 2})
    with Session(engine) as s:
        assert s.get(m.EmailTemplate, a["EmailTemplateID"]).EmailTemplateText1 is None
    # Delete: a template used by a contact-history action type is kept ("CANNOT Delete")
    with Session(engine) as s:
        rem = s.get(m.EmailTemplate, t2["EmailTemplateID"])
        used = s.query(m.EmployeeContactHistory).filter_by(EmployeeContactHistoryActionTypeID=rem.EmailTemplateID).count()
        if not used:
            s.add(m.EmployeeContactHistory(EmployeeID=s.query(m.Employee).first().EmployeeID, EmployeeContactHistoryActionTypeID=rem.EmailTemplateID))
            s.commit()
            used = 1
        rem_id = rem.EmailTemplateID
    r = client.post(f"{B}/delete", headers=admin_headers, json={"type": "Customer", "sel_top": 1, "sel_height": 1}).json()
    crlf = chr(13) + chr(10)
    assert r["deleted"] == 0 and r["blocked"] == ["These tables contain the value that you are attempting to delete: " + crlf * 2 +
                                                   f"tblEmployeeContactHistory.EmployeeContactHistoryActionTypeID ({used})"]
    # an unused template goes, and the rows after it are renumbered from its Sort
    with Session(engine) as s:
        free = m.EmailTemplate(EmailTemplateID=990001, EmailTemplate="Unused", EmailTemplateType="Customer", EmailTemplateSendType="Email",
                               EmailTemplateSort=2, EmailTemplateSubject="x", EmailTemplateBody="x")
        s.add(free)
        for t in s.query(m.EmailTemplate).filter(m.EmailTemplate.EmailTemplateType == "Customer", m.EmailTemplate.EmailTemplateID != 990001):
            if t.EmailTemplateID != rem_id:
                t.EmailTemplateSort += 1
        s.commit()
    assert names() == ["Reminder", "Unused", "Welcome", "Zeta", "Welcome copy"]
    r = client.post(f"{B}/delete", headers=admin_headers, json={"type": "Customer", "sel_top": 2, "sel_height": 1}).json()
    assert r["deleted"] == 1 and names() == ["Reminder", "Welcome", "Zeta", "Welcome copy"]
    assert [x["EmailTemplateSort"] for x in client.get(f"{B}?type=Customer", headers=admin_headers).json()["rows"]] == [1, 2, 3, 4]
    # field picker (A-Z) without the excluded injury / emergency columns
    f = client.get(f"{B}/meta/query-fields?query=qryEmailTemplates_EmployeeContact", headers=admin_headers).json()
    assert f == sorted(f, key=str.lower) and "EmployeeContactRelationship" not in f and "EmployeeContactEmergency" not in f
    acc = client.get(f"{B}/meta/query-fields?query=qryEmailTemplates_Accident", headers=admin_headers).json()
    assert "ProjectAccidentReportDateOfInjury" not in acc and "ClaimNumber" not in acc
    addr = client.get(f"{B}/meta/company-addresses", headers=admin_headers).json()
    assert addr and all(x["modified"] is None or "(800) " not in x["modified"] for x in addr)
    # Preview: the office's default records do not exist in the demo -> "There is no ... query.", tokens stay literal
    p = client.get(f"{B}/{a['EmailTemplateID']}/preview", headers=admin_headers).json()
    assert (p["msg_title"], p["message"]) == ("Replacements Failed", "There is no qryEmailTemplates_Customer query.")
    with Session(engine) as s:
        cc = s.query(m.CustomerContact).filter(m.CustomerContact.CustomerContactFName.is_not(None)).first()
        cust = s.get(m.Customer, cc.CustomerID)
        cid, ccid, cname, fname = cust.CustomerID, cc.CustomerContactID, cust.CustBusName, cc.CustomerContactFName
    p = client.get(f"{B}/{a['EmailTemplateID']}/preview?customer_id={cid}&customer_contact_id={ccid}", headers=admin_headers).json()
    assert p["subject"] == f"Hello {cname}" and f"Dear {fname}, from Demo Administrator [Signature]" in p["body"] and "message" not in p
    p = client.get(f"{B}/{t2['EmailTemplateID']}/preview?customer_id={cid}", headers=admin_headers).json()
    assert (p["caption"], p["label"], p["subject_visible"]) == ("Preview Text", "Text", False)


def test_customer_setup_and_job_app_status(client, admin_headers, engine):
    """frmCustomerSetUpView (contact flags from own or flagship contacts, FirstCustomerWorkDate) and frmTrackingJobAppStatusView."""
    with Session(engine) as s:
        wk = _busy_week(s)
    menu = client.get(f"/api/tracking/customer-menu?week={wk}", headers=admin_headers).json()
    assert menu["show_setup"] is True and menu["show_job_app"] is True      # the demo administrator has both Show Screen features
    with Session(engine) as s:
        for r in menu["setup"]:
            c = s.get(m.Customer, r["CustomerID"])
            owners = [c.CustomerID] + ([c.FlagshipCustomerID] if c.FlagshipCustomerID else [])
            have = {x.CustomerContactTitleID for x in s.query(m.CustomerContact).filter(m.CustomerContact.CustomerID.in_(owners))}
            assert (r["AccountsReceivable"], r["Invoices"], r["VerifyHours"]) == tuple("X" if t in have else None for t in (7, 17, 18))
            if r["SalesmanID"]:
                sm = s.get(m.PullDownSalesman, r["SalesmanID"])
                assert r["Salesman"] == f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}"
        # FirstCustomerWorkDate: a customer whose first worked week has hours only on Tue and Wed -> the Tuesday
        proj = s.query(m.Project).filter(m.Project.ExpenseTypeID.is_(None)).first()
        cust = m.Customer(CustBusName="First Day Test Co")
        s.add(cust)
        s.flush()
        p2 = m.Project(CustomerID=cust.CustomerID, SiteName="First Day Site")
        s.add(p2)
        s.flush()
        we = _fri(-200)
        aw, ay = access_week_year(we)
        emp = s.query(m.Employee).first().EmployeeID
        s.add(m.Tracking(CustomerID=cust.CustomerID, ProjectID=p2.ProjectID, AssignWeek=aw, AssignYear=ay, WeekEndingDate=we - timedelta(days=7), EmployeeID=emp))   # no hours
        s.add(m.Tracking(CustomerID=cust.CustomerID, ProjectID=p2.ProjectID, AssignWeek=aw, AssignYear=ay, WeekEndingDate=we, TueHours=8, WedHours=4, EmployeeID=emp))
        s.add(m.Tracking(CustomerID=cust.CustomerID, ProjectID=p2.ProjectID, AssignWeek=aw, AssignYear=ay, WeekEndingDate=we + timedelta(days=7), SatHours=8, EmployeeID=emp))
        s.commit()
        cid = cust.CustomerID
        assert proj is not None
    r = client.get(f"/api/tracking/customer-menu/first-day?ids={cid},999999", headers=admin_headers).json()
    assert r == {str(cid): (we - timedelta(days=3)).isoformat(), "999999": None}       # Tue = Fri - 3
    # Job App Status: the week's "RTG - EP" assignments
    with Session(engine) as s:
        t = s.query(m.Tracking).filter(m.Tracking.WeekEndingDate == date.fromisoformat(wk), m.Tracking.EmployeeID.is_not(None)).first()
        old = t.JobApplicationStatusDesc
        t.JobApplicationStatusDesc = "RTG - EP"
        s.commit()
        tid, e = t.TrackingID, s.get(m.Employee, t.EmployeeID)
        first, last = e.EmFirstName, e.EmLastName
        n = s.query(m.Tracking).filter(m.Tracking.WeekEndingDate == date.fromisoformat(wk), m.Tracking.JobApplicationStatusDesc == "RTG - EP").count()
    try:
        rows = client.get(f"/api/tracking/job-app-status?week={wk}", headers=admin_headers).json()
        assert len(rows) == n and any((r["EmFirstName"], r["EmLastName"]) == (first, last) for r in rows)
        assert all(r["JobApplicationStatusDesc"] == "RTG - EP" for r in rows) and "HealthInsuranceDesc" not in rows[0]
    finally:
        with Session(engine) as s:
            s.get(m.Tracking, tid).JobApplicationStatusDesc = old
            s.commit()


def test_email_invoice_drafts_open_without_mail_account(client, admin_headers, engine, monkeypatch):
    """.Display opens the Outlook messages without sending, so creating them needs no mail account; Send does."""
    from app import mailer
    monkeypatch.setattr(mailer, "configured", lambda: False)
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    week, cid = scr["week_ending"], scr["assigned_customers"][0]["CustomerID"]
    aw, ay = access_week_year(date.fromisoformat(week))
    with Session(engine) as s:
        cw = s.query(m.CustomerWeek).filter_by(CustomerID=cid, AssignWeek=aw, AssignYear=ay).first()
        cw.ReadyToInvoice, cw.InvoiceSentUserName = True, None
        s.get(m.Customer, cid).SendTimesheetsWithInvoice = False
        s.commit()
    r = client.post("/api/tracking/email-invoice", headers=admin_headers,
                    json={"week": week, "customer_id": cid, "contacts": ["ap@example.invalid"], "due_date": week, "due_time": "3:00 PM", "comments_ok": True})
    assert r.status_code == 200, r.text
    d = r.json()["drafts"]
    assert len(d) == 1 and d[0]["to"] == "ap@example.invalid"
    s2 = client.post(f"/api/tracking/email-drafts/{d[0]['id']}/send", headers=admin_headers,
                     json={"to": "ap@example.invalid", "cc": None, "subject": d[0]["subject"], "html": d[0]["html"]})
    assert s2.status_code == 503 and s2.json()["detail"] == mailer.MISSING       # Send needs the mail account
    assert client.delete(f"/api/tracking/email-drafts/{d[0]['id']}", headers=admin_headers).status_code == 200
