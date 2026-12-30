"""Round 72 (2026-12-28): financial values and employee contact data approved for the shared password. Each test asserts the
Access behaviour: the five stored money columns of the datasheet, an empty Invoice Amount, the saved City / Cell #, the
Calculations boxes (qryTrackingEditHolding_Calculations), the margin list (qryTracking_Margin), the Bill Rates subform
(BillRateActive, BillRateSort) and the QuickBooks boxes (tblQBOpenInvoices: DMax Aging, DLookup OpenBalance)."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app import financial_policy, syncagent, syncspec
from app import models as m


def _friday(weeks_ahead: int) -> date:
    d = date.today() + timedelta(weeks=weeks_ahead)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _stage(client, headers, week: date, n: int):
    emps = client.get("/api/employees?page=1&page_size=80", headers=headers).json()["items"]
    proj = client.get("/api/projects?page=1&page_size=1", headers=headers).json()["items"][0]
    made = []
    for emp in emps:
        r = client.post("/api/tracking", headers=headers, json={"EmployeeID": emp["EmployeeID"], "ProjectID": proj["ProjectID"],
                                                               "CustomerID": proj["CustomerID"], "WeekEndingDate": week.isoformat(),
                                                               "PayRate": 20, "BillRate": 40})
        if r.status_code == 201:
            made.append(r.json()["TrackingID"])
        if len(made) == n:
            break
    assert len(made) == n, "could not stage assignments"
    return made, proj


def _sheet(client, headers, week, cust):
    r = client.get(f"/api/tracking/edit-screen?week={week}&customer_id={cust}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _cleanup(client, headers, ids):
    for t in ids:
        client.delete(f"/api/tracking/{t}", headers=headers)


FIVE = ("OTPayRate", "EmGrossPayroll", "WccCode_WccTracking", "CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax",
        "EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax")


def test_round72_scope_additions_are_approved_and_nothing_else_of_the_qb_table():
    t = syncspec.approved_tables()
    assert {"EmCity", "EmMobilePhone"} <= set(t["tblTracking"])
    s = syncspec.screen_tables()                                                                                # what the screens read (round 72) is unchanged
    assert s["tblQBOpenInvoices"] == ["Aging", "CustomerID", "OpenBalance", "QBOpenInvoicesID", "TotalDesc"]      # five columns, no notes, no names
    assert syncspec.primary_key("tblQBOpenInvoices") == "QBOpenInvoicesID"
    assert len(s) == 86 and sum(len(c) for c in s.values()) == 977
    emp = set(s["tblEmployee"])
    assert not ({"SSNum", "BankName", "BankRoutingNumber", "BankAccountNumber", "EmDOB"} & emp)
    assert "OfficeStaffPassword" not in s["tblOfficeStaff"]
    # full mirror (2026-12-29): the sync copies every column; SSN, bank account / routing number and passwords are held (empty until switched on)
    assert len(t) == 298 and set(s["tblQBOpenInvoices"]) < set(t["tblQBOpenInvoices"])
    held = syncspec.held_columns()
    assert {"SSNum", "BankRoutingNumber", "BankAccountNumber"} == set(held["tblEmployee"]) and held["tblOfficeStaff"] == ["OfficeStaffPassword"]
    assert {"tblAlerts", "tblQBOpenInvoices"} <= syncagent.REBUILD_TABLES


def test_the_five_money_columns_are_sent_and_are_on_the_financial_list(client, admin_headers, engine):
    assert all(financial_policy.is_financial_key(k) for k in FIVE)            # withheld again the moment SHARED_FINANCIALS is switched off
    week = _friday(81)
    made, proj = _stage(client, admin_headers, week, 1)
    try:
        with Session(engine) as s:
            t = s.get(m.Tracking, made[0])
            t.OTPayRate, t.EmGrossPayroll, t.WccCode_WccTracking = 30, 812.5, -12.25
            t.CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax, t.EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax = 41.5, 7.75
            s.commit()
        row = _sheet(client, admin_headers, week, proj["CustomerID"])["rows"][0]
        got = {k: float(row["extra"][k]) for k in FIVE}
        assert got == {"OTPayRate": 30.0, "EmGrossPayroll": 812.5, "WccCode_WccTracking": -12.25,
                       "CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax": 41.5, "EmReferralRatePerHrXWorkHoursPaidToReferrerEmployeeNoTax": 7.75}
        assert financial_policy.strip({"extra": dict(row["extra"])})["extra"]["EmGrossPayroll"] is None
    finally:
        _cleanup(client, admin_headers, made)


def test_an_empty_invoice_amount_stays_empty_and_city_and_cell_come_from_the_assignment(client, admin_headers, engine):
    week = _friday(82)
    made, proj = _stage(client, admin_headers, week, 2)
    try:
        with Session(engine) as s:
            a, b = s.get(m.Tracking, made[0]), s.get(m.Tracking, made[1])
            a.InvoiceAmount, a.EmCity, a.EmMobilePhone = None, "Saved City R72", "(555) 010-0072"
            b.InvoiceAmount, b.EmCity, b.EmMobilePhone = 0, None, None
            s.commit()
        rows = {r["tracking_id"]: r for r in _sheet(client, admin_headers, week, proj["CustomerID"])["rows"]}
        assert rows[made[0]]["invoice_amount"] is None                     # Access: a Null amount is a blank cell
        assert rows[made[1]]["invoice_amount"] == 0                        # a stored zero is $0.00
        assert (rows[made[0]]["city"], rows[made[0]]["cell"]) == ("Saved City R72", "(555) 010-0072")
        assert (rows[made[1]]["city"], rows[made[1]]["cell"]) == (None, None)   # nothing saved on the assignment: blank, as in Access (no fallback to the employee record)
    finally:
        _cleanup(client, admin_headers, made)


def test_calculation_boxes_follow_the_access_query(client, admin_headers, engine):
    week = _friday(83)
    made, proj = _stage(client, admin_headers, week, 3)
    cust = proj["CustomerID"]
    try:
        def put(vals):
            with Session(engine) as s:
                for tid, (inv, prof) in zip(made, vals):
                    t = s.get(m.Tracking, tid)
                    t.InvoiceAmount, t.WccTrackingProfit = inv, prof
                s.commit()

        # Sum over Currency: exact. 0.1 + 0.2 + 1000.105 = 1000.405 ; profit 250.1013
        put([(Decimal("0.1"), 100.0001), (Decimal("0.2"), 150.0002), (Decimal("1000.105"), 0.101)])
        tot = _sheet(client, admin_headers, week, cust)["totals"]
        assert tot["total_invoice"] == 1000.405 and tot["total_wcc_tracking_profit"] == 250.1013
        assert abs(tot["cpm"] - 250.1013 / 1000.405) < 1e-12                       # Sum(profit) / Sum(invoice)
        # Sum = 0 -> CompanyProfitMargin Null ; the two sums still show (0)
        put([(Decimal("5"), 1.0), (Decimal("-5"), 2.0), (None, None)])
        tot = _sheet(client, admin_headers, week, cust)["totals"]
        assert tot["total_invoice"] == 0 and tot["total_wcc_tracking_profit"] == 3.0 and tot["cpm"] is None
        # nothing but Null -> every box Null (empty), not $0.00
        put([(None, None), (None, None), (None, None)])
        tot = _sheet(client, admin_headers, week, cust)["totals"]
        assert tot["total_invoice"] is None and tot["total_wcc_tracking_profit"] is None and tot["cpm"] is None
    finally:
        _cleanup(client, admin_headers, made)


def test_margin_list_is_qrytracking_margin(client, admin_headers, engine):
    week = _friday(84)
    made, proj = _stage(client, admin_headers, week, 2)
    cust = proj["CustomerID"]
    try:
        with Session(engine) as s:
            a, b = s.get(m.Tracking, made[0]), s.get(m.Tracking, made[1])
            a.InvoiceAmount, a.WccTrackingProfit = Decimal("1000"), 234.55       # 0.23455 -> RoundToLarger(.., 4) = 0.2346 (half up)
            b.InvoiceAmount, b.WccTrackingProfit = None, None
            s.commit()
        mh = {x["week_ending"][:10]: x for x in _sheet(client, admin_headers, week, cust)["margin_history"]}
        assert mh[week.isoformat()]["total"] == 1000 and mh[week.isoformat()]["margin"] == 0.2346
        with Session(engine) as s:
            s.get(m.Tracking, made[0]).InvoiceAmount = None
            s.commit()
        mh = {x["week_ending"][:10]: x for x in _sheet(client, admin_headers, week, cust)["margin_history"]}
        assert mh[week.isoformat()]["total"] is None and mh[week.isoformat()]["margin"] is None      # Sum of Nulls is Null: both boxes empty
    finally:
        _cleanup(client, admin_headers, made)


def test_bill_rates_subform_shows_active_rates_by_sort(client, admin_headers, engine):
    week = _friday(85)
    made, proj = _stage(client, admin_headers, week, 1)
    cust = proj["CustomerID"]
    with Session(engine) as s:
        before = [b.CustomerBillRateID for b in s.query(m.CustomerBillRate).filter_by(CustomerID=cust)]
        for b in s.query(m.CustomerBillRate).filter_by(CustomerID=cust):
            b.BillRateActive = False
        rows = [m.CustomerBillRate(CustomerID=cust, BillRateGrade=g, BillRate=r, BillRateSort=srt, BillRateActive=act)
                for g, r, srt, act in (("R72-B", 50, 2, True), ("R72-A", 60, 1, True), ("R72-OFF", 70, 0, False), ("R72-C", 55, 2, True), ("R72-NULL", 1, 3, None))]
        s.add_all(rows)
        s.commit()
        ids = [r.CustomerBillRateID for r in rows]
    try:
        got = [b["grade"] for b in _sheet(client, admin_headers, week, cust)["bill_rates"]]
        assert got == ["R72-A", "R72-B", "R72-C"]          # BillRateActive = True only; ORDER BY BillRateSort, equal Sort in key order
    finally:
        with Session(engine) as s:
            for i in ids:
                s.delete(s.get(m.CustomerBillRate, i))
            for b in s.query(m.CustomerBillRate).filter(m.CustomerBillRate.CustomerBillRateID.in_(before)):
                b.BillRateActive = True
            s.commit()
        _cleanup(client, admin_headers, made)


def test_total_owed_and_oldest_invoice_read_the_qb_table_like_the_vba(client, admin_headers, engine):
    week = _friday(86)
    made, proj = _stage(client, admin_headers, week, 1)
    cust = proj["CustomerID"]
    base = 9_720_000
    with Session(engine) as s:
        s.add_all([m.QBOpenInvoice(QBOpenInvoicesID=base + 1, CustomerID=cust, TotalDesc=None, Aging=12, OpenBalance=Decimal("100.10")),
                   m.QBOpenInvoice(QBOpenInvoicesID=base + 2, CustomerID=cust, TotalDesc=None, Aging=95, OpenBalance=Decimal("200.20")),
                   m.QBOpenInvoice(QBOpenInvoicesID=base + 3, CustomerID=cust, TotalDesc="Total R72 Customer", Aging=None, OpenBalance=Decimal("300.30")),
                   m.QBOpenInvoice(QBOpenInvoicesID=base + 4, CustomerID=None, TotalDesc="TOTAL", Aging=None, OpenBalance=Decimal("999999")),
                   m.QBOpenInvoice(QBOpenInvoicesID=base + 5, CustomerID=cust + 1, TotalDesc="Total other", Aging=400, OpenBalance=Decimal("5"))])
        s.commit()
    try:
        info = _sheet(client, admin_headers, week, cust)["customer_info"]
        assert info["qb_available"] is True
        assert info["oldest_invoice_aging"] == 95                         # DMax("Aging", ..., "CustomerID=" & id)
        assert info["total_owed"] == 300.30                               # the customer's summary row, never the grand TOTAL
        assert financial_policy.is_financial_key("total_owed")
        with Session(engine) as s:
            for i in (1, 2, 3):
                s.delete(s.get(m.QBOpenInvoice, base + i))
            s.commit()
        info = _sheet(client, admin_headers, week, cust)["customer_info"]
        assert info["oldest_invoice_aging"] is None and info["total_owed"] is None      # no row for the customer: both boxes stay empty
    finally:
        with Session(engine) as s:
            for i in range(1, 6):
                o = s.get(m.QBOpenInvoice, base + i)
                if o is not None:
                    s.delete(o)
            s.commit()
        _cleanup(client, admin_headers, made)
