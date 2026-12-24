"""Round 71: the Round 70 audit findings, each asserted against the Access behaviour."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app import models as m
from app.routers.customers import _project_date, contact_order_key
from app.routers.tracking import access_text_key, salesman_order_key


def _friday(weeks_ahead: int) -> date:
    d = date.today() + timedelta(weeks=weeks_ahead)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def test_the_customer_record_loads_when_start_dates_mix_dates_and_date_times():
    """#4: on office data StartDate can arrive as a date-time and ProjectEntryTimestamp can be empty; GET /api/customers/{id}
    sorted them together and failed with HTTP 500 for some customers."""
    ps = [SimpleNamespace(StartDate=datetime(2026, 3, 1, 0, 0), ProjectEntryTimestamp=None),
          SimpleNamespace(StartDate=None, ProjectEntryTimestamp=datetime(2026, 5, 2, 9, 30)),
          SimpleNamespace(StartDate=date(2025, 1, 1), ProjectEntryTimestamp=datetime(2024, 1, 1)),
          SimpleNamespace(StartDate=None, ProjectEntryTimestamp=None)]
    got = sorted(ps, key=_project_date, reverse=True)
    assert [_project_date(p) for p in got] == [date(2026, 5, 2), date(2026, 3, 1), date(2025, 1, 1), date.min]


def test_customer_contacts_in_access_order_and_a_contact_without_names_reads(client, admin_headers, engine):
    """#5: ORDER BY CustomerContactSort, FName, LName (a blank Sort first, Access text order); Access allows a contact without
    first / last name and reading it must not fail."""
    with Session(engine) as s:
        cid = s.query(m.Customer.CustomerID).first()[0]
        made = [m.CustomerContact(CustomerID=cid, CustomerContactFName=f, CustomerContactLName=l, CustomerContactSort=srt, CustomerContactEmail="r71@test.invalid")
                for f, l, srt in (("Zed", "R71", 2), ("amy", "R71", 2), ("Bob", "R71", None), (None, None, 1))]
        s.add_all(made)
        s.commit()
        ids = [c.CustomerContactID for c in made]
    try:
        r = client.get(f"/api/customers/{cid}", headers=admin_headers)
        assert r.status_code == 200, r.text
        mine = [c for c in r.json()["contacts"] if c["CustomerContactID"] in ids]
        assert [c["CustomerContactID"] for c in mine] == [ids[2], ids[3], ids[1], ids[0]]   # blank Sort, Sort 1, then 2: amy before Zed
        assert [c["CustomerContactSort"] for c in mine] == [None, 1, 2, 2]
    finally:
        with Session(engine) as s:
            for i in ids:
                s.delete(s.get(m.CustomerContact, i))
            s.commit()


def test_contact_order_key_matches_access():
    cs = [SimpleNamespace(CustomerContactSort=1, CustomerContactFName="b", CustomerContactLName="x", CustomerContactID=1),
          SimpleNamespace(CustomerContactSort=None, CustomerContactFName="z", CustomerContactLName="x", CustomerContactID=2),
          SimpleNamespace(CustomerContactSort=1, CustomerContactFName="A", CustomerContactLName="x", CustomerContactID=3)]
    assert [c.CustomerContactID for c in sorted(cs, key=contact_order_key)] == [2, 3, 1]


def test_salesmen_with_no_sort_value_come_first():
    """#7: Access (Jet) sorts a Null PullDownSalesmanSort first; Postgres put it last."""
    ss = [SimpleNamespace(PullDownSalesmanSort=1, PullDownSalesmanFName="Al", PullDownSalesmanLName="A", PullDownSalesmanID=1),
          SimpleNamespace(PullDownSalesmanSort=None, PullDownSalesmanFName="Zoe", PullDownSalesmanLName="Z", PullDownSalesmanID=2),
          SimpleNamespace(PullDownSalesmanSort=None, PullDownSalesmanFName="bea", PullDownSalesmanLName="B", PullDownSalesmanID=3),
          SimpleNamespace(PullDownSalesmanSort=0, PullDownSalesmanFName="Cy", PullDownSalesmanLName="C", PullDownSalesmanID=4)]
    assert [s.PullDownSalesmanID for s in sorted(ss, key=salesman_order_key)] == [3, 2, 4, 1]


def test_customer_lists_follow_access_text_order(client, admin_headers, engine):
    """#1: the Assigned Customer drop-down and the Prev / Next list sort like Access: a hyphen is ignored first."""
    week = _friday(81)
    with Session(engine) as s:
        names = ["R71-B Corp", "R71 A Corp", "R71C Corp"]
        custs = [m.Customer(CustBusName=n, CustomerProfileTypeID=1, CustomerShowInTracking=True) for n in names]
        s.add_all(custs)
        s.commit()
        cids = [c.CustomerID for c in custs]
    try:
        es = client.get(f"/api/tracking/edit-screen?week={week.isoformat()}", headers=admin_headers).json()
        mine = [c["name"] for c in es["customers"] if c["CustomerID"] in cids]
        assert mine == sorted(names, key=access_text_key) == ["R71 A Corp", "R71-B Corp", "R71C Corp"]
        allnames = [c["name"] for c in es["customers"]]
        assert allnames == sorted(allnames, key=access_text_key)
    finally:
        with Session(engine) as s:
            for c in cids:
                s.delete(s.get(m.Customer, c))
            s.commit()


def test_assigned_job_list_is_in_projectid_order(client, admin_headers):
    """#2: the cboProjectSelectDropDown row source is SELECT DISTINCT ProjectID, ... with no ORDER BY: ProjectID order."""
    for k in range(-2, 3):
        week = _friday(k)
        es = client.get(f"/api/tracking/edit-screen?week={week.isoformat()}", headers=admin_headers).json()
        for c in es["assigned_customers"][:6]:
            one = client.get(f"/api/tracking/edit-screen?week={week.isoformat()}&customer_id={c['CustomerID']}", headers=admin_headers).json()
            ids = [p["ProjectID"] for p in one["projects"]]
            assert ids == sorted(ids)


def test_search_menu_adds_the_permitted_restricted_entries(client, admin_headers, engine):
    """#8: cboSearch's UNION adds a restricted entry ("Permits Search") for the staff member who has the "Tracking <Search>"
    feature for it, as Access does."""
    with Session(engine) as s:
        admin_id = s.query(m.OfficeStaff).filter_by(Initials="ADMIN").one().OfficeStaffID
        rep = s.query(m.PullDownTrackingReport).filter_by(PullDownTrackingReport="Permits Search", PullDownTrackingReportMenuID=6).first()
        made_rep = rep is None
        if made_rep:
            rep = m.PullDownTrackingReport(PullDownTrackingReport="Permits Search", PullDownTrackingReportMenuID=6, PullDownTrackingReportActive=True,
                                           PullDownTrackingReportSort=24)
            s.add(rep)
        rep.PullDownTrackingReportActive = True
        s.commit()
        rep_id = rep.PullDownTrackingReportID
    menu = lambda: [x["item"] for x in client.get("/api/tracking/menus", headers=admin_headers).json()["cboSearch"]]  # noqa: E731
    try:
        with Session(engine) as s:
            for p in s.query(m.OfficeStaffPermission).join(m.Feature).filter(m.Feature.ObjectName == "Tracking <Search>", m.Feature.ControlName == "Permits Search").all():
                s.delete(p)
            s.commit()
        assert "Permits Search" not in menu()
        with Session(engine) as s:
            f = m.Feature(ObjectName="Tracking <Search>", ControlName="Permits Search", FeatureTitle="Permits Search (r71 test)", FeatureActive=False)
            s.add(f)
            s.flush()
            s.add(m.OfficeStaffPermission(OfficeStaffID=admin_id, FeatureID=f.FeatureID))
            s.commit()
            fid = f.FeatureID
        assert "Permits Search" in menu()                     # the Access UNION has no FeatureActive condition
        with Session(engine) as s:
            for p in s.query(m.OfficeStaffPermission).filter_by(FeatureID=fid).all():
                s.delete(p)
            s.delete(s.get(m.Feature, fid))
            s.commit()
    finally:
        if made_rep:
            with Session(engine) as s:
                s.delete(s.get(m.PullDownTrackingReport, rep_id))
                s.commit()


def test_total_by_job_invoice_is_not_withheld_as_money():
    """The chkTotalByJobInvoice yes/no box is an invoice layout setting, not an amount; the amounts stay withheld."""
    from app.financial_policy import is_financial_key
    assert not is_financial_key("total_by_job_invoice") and not is_financial_key("TotalByJobInvoice")
    assert is_financial_key("total_invoice") and is_financial_key("InvoiceAmount") and is_financial_key("total_owed")
