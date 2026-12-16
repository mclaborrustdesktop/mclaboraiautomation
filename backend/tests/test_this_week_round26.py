"""Round 26: frmWCCPayrollReportByCustomerSearch ("WCC Payroll / Sales Report by Customer") - cmdRefresh_Click and its
Additional Updates, checked against figures worked out by hand from the Access statements. Isolated demo data only: the
report's unapproved fields exist only there (config.UNAUTHORIZED_FIELDS / _TABLES)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import models as m
from app import wccreport as w

URL = "/api/tracking/wcc-payroll-report"
W1 = date(2031, 3, 7)            # a Friday far from the seeded weeks
W0 = W1 - timedelta(days=7)
NYW = date(2024, 9, 6)           # a Friday inside the Adjust NY range (8/9/2024 - 10/18/2024)
MA, NY, OTHER = 3, 7, 1          # the VBA's state IDs: 3 = MA, 7 = NY


def test_parse_sick_time_and_rounding():
    assert w.parse_sick_time("Pay 6 hrs Sick Time at a rate of $41.25 per hour and $0.00 travel", 247.5) == (None, 247.5, None)
    assert w.parse_sick_time("Pay 8 hrs Vacation Time at a rate of $16.00 per hour and $16.00 travel", 144) == (None, 128.0, 16.0)
    assert w.parse_sick_time("Pay -5 hrs Retro at a rate of $18.00 per hour and -$10.00 travel AND pay -2 hrs at a rate of $27.00 per hour and -$6.00 travel",
                             -160) == (None, -144.0, -16.0)
    assert w.parse_sick_time("Sick Time bonus", 50) == (50, None, None)          # not "Pay*at a rate*travel": left as it is
    assert w.round_to_larger(2.345, 2) == 2.35 and w.round_to_larger(-2.345, 2) == -2.35   # half away from zero, not to even
    assert w.round_to_larger(None, 2) is None and w.round_to_larger(0, 2) == 0 and w.round_to_larger(1.004, 2) == 1.0


@pytest.fixture()
def scenario(engine):
    """Hand-built assignments and payroll adjustments in weeks nothing else uses; everything is removed afterwards."""
    T = m.Tracking
    made: list = []
    restore: list = []
    with Session(engine) as s:
        admin = s.execute(select(m.OfficeStaff).where(m.OfficeStaff.Initials == "ADMIN")).scalars().first() or \
            s.execute(select(m.OfficeStaff).where(m.OfficeStaff.OfficeStaffTitle == "Administrator")).scalars().first()
        pco = s.execute(select(m.PayrollCoOnSitePermission.PayrollCoOnSiteID).where(m.PayrollCoOnSitePermission.OfficeStaffID == admin.OfficeStaffID,
                                                                                    m.PayrollCoOnSitePermission.PayrollCoOnSiteID.not_in([1, 8]))
                        .order_by(m.PayrollCoOnSitePermission.PayrollCoOnSiteID)).scalars().first()
        tpl = s.execute(select(T).order_by(T.TrackingID)).scalars().first()
        emps = s.execute(select(m.Employee).order_by(m.Employee.EmployeeID).limit(6)).scalars().all()
        e1, e2, e3, e_ex, e_nomail, e_ny = emps
        custs = s.execute(select(m.Customer).order_by(m.Customer.CustomerID).limit(2)).scalars().all()
        c1, c2 = custs
        city = {st: s.execute(select(m.PullDownStateCity.PullDownStateCityID).where(m.PullDownStateCity.StateID == st)).scalars().first() for st in (MA, NY, OTHER)}
        for e, st in ((e1, MA), (e2, MA), (e3, OTHER), (e_ex, MA), (e_nomail, None), (e_ny, NY)):
            restore.append((m.Employee, e.EmployeeID, "EmMailStateCityID", e.EmMailStateCityID))
            e.EmMailStateCityID = city[st] if st else None
        for code, desc, sort in (("T9001", "Test Carpentry", 5), ("T9002", "Test Labor", 6)):
            x = m.PullDownWCC(PullDownWCC=code, PullDownWCCDesc=desc, PullDownWCCSort=sort)
            s.add(x); made.append(x)
        s.flush()
        base = {c.key: getattr(tpl, c.key) for c in T.__table__.columns if c.key != "TrackingID"}
        blank = dict(RegularHours=None, OvertimeHours=None, PayRate=None, OTPayRate=None, InvoiceAmount=None, EmGrossPayroll=None, ExpenseTypeID=None,
                     CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax=None, CoExpParkingPerHr=None, ReferrerEmployeeID=None, EmployeeReferralRatePerHr=None,
                     JobApplicationStatusDesc=None, PayrollCoOnSiteID=pco, SiteStateID=MA, WeekEndingDate=W1, WCC="T9001", CustomerID=c1.CustomerID)

        def trk(emp, **kw):
            t = T(**{**base, **blank, "EmployeeID": emp.EmployeeID, **kw})
            s.add(t); made.append(t); s.flush()
            return t

        trk(e1, RegularHours=40, PayRate=20, OvertimeHours=10, OTPayRate=30, InvoiceAmount=1500, CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax=25, CoExpParkingPerHr=1)
        trk(e2, RegularHours=8, PayRate=25, InvoiceAmount=400, JobApplicationStatusDesc="SUB", ReferrerEmployeeID=e3.EmployeeID, EmployeeReferralRatePerHr=0.5)
        trk(e1, ExpenseTypeID=1, EmGrossPayroll=150, InvoiceAmount=150)                                    # per diem on an existing row
        trk(e1, ExpenseTypeID=2, EmGrossPayroll=60, CustomerID=c2.CustomerID, WCC="T9002")                # per diem that appends a row
        trk(e_ex, RegularHours=40, PayRate=100)                                                           # excluded employee
        trk(e_nomail, RegularHours=40, PayRate=100)                                                       # no mailing city: the INNER JOIN drops it
        trk(e1, RegularHours=40, PayRate=100, SiteStateID=OTHER)                                          # another job state: filtered out
        last3 = trk(e3, WeekEndingDate=W0, CustomerID=c2.CustomerID, WCC="T9002", RegularHours=1, PayRate=1)   # the referrer's last assignment
        trk(e_ny, WeekEndingDate=NYW, SiteStateID=NY, RegularHours=10, PayRate=30, InvoiceAmount=500)     # NY inside the Adjust NY range
        trk(e1, WeekEndingDate=NYW, RegularHours=10, PayRate=20)                                          # MA in the same week
        E = m.EmployeePayrollCoOnSite
        for ep in s.execute(select(E).where(E.EmployeeID == e3.EmployeeID)).scalars():
            restore.append((E, ep.EmployeePayrollCoOnSiteID, "EmployeePayrollCoOnSiteDefault", ep.EmployeePayrollCoOnSiteDefault))
            ep.EmployeePayrollCoOnSiteDefault = False
        ep = E(EmployeeID=e3.EmployeeID, PayrollCoOnSiteID=pco, EmployeePayrollCoOnSiteDefault=True, EmployeePayrollCoOnSiteMaxTrackingID=last3.TrackingID)
        s.add(ep); made.append(ep)
        b = m.EmployeeBRow(EmployeeID=e_ex.EmployeeID, EmployeeExcludeFromReports=True)
        s.add(b); made.append(b)
        ea = m.EmployeeAdjustment(EmployeeID=e1.EmployeeID, EmployeeAdjustmentTypeID=12)
        s.add(ea); made.append(ea); s.flush()

        def adj(emp, amount, note, week=W1, ea_id=None):
            a = m.PayrollAdjustment(EmployeeID=emp.EmployeeID, PayrollAdjustmentPayrollCoOnSiteID=pco, WeekEndingDate=week, PayrollAdjustmentAmount=amount,
                                    PayrollAdjustmentNote=note, EmployeeAdjustmentID=ea_id)
            s.add(a); made.append(a)

        adj(e1, 247.5, "Pay 6 hrs Sick Time at a rate of $41.25 per hour and $0.00 travel")              # c1 / T9001 (e1's last assignment)
        adj(e1, 144, "Pay 8 hrs Vacation Time at a rate of $16.00 per hour and $16.00 travel")
        adj(e1, 75, "Commission", ea_id=ea.EmployeeAdjustmentID)                                           # type 12
        adj(e3, 30, "Pay 2 hrs Sick Time at a rate of $15.00 per hour and $0.00 travel")                  # e3 mails from OTHER, job state MA
        adj(e_ex, 999, "Pay 9 hrs Sick Time at a rate of $111.00 per hour and $0.00 travel")              # excluded
        for wr in s.execute(select(m.WccRate)).scalars():   # a Tracking rate for T9001 in MA under every Contract With
            pass
        cw = s.execute(select(m.PullDownContractWithPayrollCo.PullDownContractWith_PayrollCoID)
                       .where(m.PullDownContractWithPayrollCo.PullDownContractWith_PayrollCoInitials ==
                              s.get(m.PullDownPayrollCoOnSite, pco).PullDownPayrollCoOnSiteInitials)).scalars().first()
        if cw is not None:
            r = m.WccRate(WCCID=made[0].PullDownWCCID, WccStateID=MA, WccContractWith_PayrollCoID=cw, WccRateType="Tracking", WccRate=9, WccStateRate=10,
                          WccPenalty=1.25, WccMLSCost=12.345, WccRateActive=True, WccRateHide=False)
            s.add(r); made.append(r)
        s.commit()
        ids = {"pco": pco, "c1": c1.CustomerID, "c2": c2.CustomerID, "c1name": c1.CustBusName, "cw": cw,
               "made": [(type(x), x.__mapper__.primary_key_from_instance(x)[0]) for x in made]}
    try:
        yield ids
    finally:
        with Session(engine) as s:
            for cls, pk in reversed(ids["made"]):
                s.execute(delete(cls).where(cls.__mapper__.primary_key[0] == pk))
            for cls, pk, attr, val in restore:
                setattr(s.get(cls, pk), attr, val)
            s.commit()


def _by(rows, cid, wcc):
    got = [r for r in rows if r["CustomerID"] == cid and r["WCC"] == wcc]
    assert len(got) == 1, got
    return got[0]


def _refresh(client, headers, **kw):
    body = {"start": W1.isoformat(), "end": W1.isoformat(), "state_ids": [MA], "payroll_co_ids": [], **kw}
    r = client.post(f"{URL}/refresh", headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_refresh_follows_cmdRefresh_Click(client, admin_headers, scenario):
    sc = scenario
    # the Access prompts
    assert _refresh(client, admin_headers, state_ids=[]) == {
        "title": "Refresh", "message": "Please select a value for State, and a Payroll Company (if needed).\r\n\r\nAnd then click the Refresh button.."}
    assert _refresh(client, admin_headers, state_ids=[], payroll_co_ids=[sc["pco"]])["message"].startswith("Please select a value for State.\r\n")
    assert _refresh(client, admin_headers, end=W0.isoformat())["title"] == "Check Dates"

    rows = _refresh(client, admin_headers)["rows"]
    a = _by(rows, sc["c1"], "T9001")
    # 2 Payroll: Reg 40*20 + 8*25; OT 10*30; OT for WC = 2/3
    assert (a["TotalRegPayroll"], a["TotalOTPayroll"], a["TotalOTPayrollWC"], a["TotalGrossPayroll"]) == (1000, 300, 200, 1300)
    # 3 Per Diem 150; 4 Travel 25 (+16 from the vacation note); 5 Parking 40*1 + 10*1*1.5
    assert (a["TotalPerDiem"], a["TotalTravel"], a["TotalParking"]) == (150, 41, 55)
    # 8 Commissions (type 12) 75; 9 Sick 247.50; 10 Vacation 144 - 16 travel
    assert (a["TotalCommissions"], a["TotalSick"], a["TotalVacation"]) == (75, 247.5, 128)
    # Total Payroll WC = Reg + OT for WC + Per Diem + Commissions + Sick + Vacation
    assert a["TotalPayroll"] == 1000 + 200 + 150 + 75 + 247.5 + 128
    assert a["WccDescription"] == "T9001 Test Carpentry" and a["WccSort"] == 5 and a["CustBusName"] == sc["c1name"] and a["SortValue"] == sc["c1name"]
    assert a["StateID"] == MA and a["ContractWith_PayrollCoID"] is None            # one state chosen, no single payroll company
    assert a["TotalInvoiceAmount"] is None and a["WccStateRate"] is None           # no Additional Update selected
    # c2 / T9002: the appended per diem (60), the Employee Referral commission 8 hrs * 0.50 on the REFERRER's last assignment, and
    # that referrer's sick pay (their job state is MA although they mail from another state)
    b = _by(rows, sc["c2"], "T9002")
    assert (b["TotalPerDiem"], b["TotalCommissions"], b["TotalSick"], b["TotalRegPayroll"]) == (60, 4, 30, 0)
    assert b["TotalPayroll"] == 60 + 4 + 30
    # 11 one blank row per SortValue (CustomerID 0) in front of the customer's rows; CountOfSortValue counts it
    blanks = [r for r in rows if r["CustomerID"] == 0]
    assert len(blanks) == len({r["SortValue"] for r in rows}) and all(r["WCC"] is None and r["TotalPayroll"] is None for r in blanks)
    i = rows.index(a)
    assert rows[i - 1]["CustomerID"] == 0 and rows[i - 1]["SortValue"] == a["SortValue"] and a["CountOfSortValue"] == rows[i - 1]["CountOfSortValue"] >= 2

    # No Employee Exclusions: the excluded employee's 40 * 100 and sick 999 come in
    n = _by(_refresh(client, admin_headers, no_employee_exclusions=True)["rows"], sc["c1"], "T9001")
    assert n["TotalRegPayroll"] == 5000 and n["TotalSick"] == 247.5 + 999
    # Address: Emp Mailing State - the referrer (mails from another state) drops out, the job-state-OTHER row of e1 comes in
    mail = _refresh(client, admin_headers, address_state_type=1)["rows"]
    assert _by(mail, sc["c1"], "T9001")["TotalRegPayroll"] == 5000
    assert _by(mail, sc["c2"], "T9002")["TotalCommissions"] is None and _by(mail, sc["c2"], "T9002")["TotalSick"] is None
    # a payroll company the rows do not belong to: nothing is left
    other = _refresh(client, admin_headers, payroll_co_ids=[next(c for c in (2, 3) if c != sc["pco"])])["rows"]
    assert [r for r in other if r["WCC"] in ("T9001", "T9002")] == []
    # round 51: a company the caller may not pick (not in the pick-list: id 8 is never offered, or outside either permission model) is refused, not silently emptied
    r = client.post(f"{URL}/refresh", headers=admin_headers, json={"start": W1.isoformat(), "end": W1.isoformat(), "state_ids": [MA], "payroll_co_ids": [8]})
    assert r.status_code == 403 and set(r.json()) == {"detail"}


def test_additional_updates_total_sales_and_costs(client, admin_headers, scenario):
    sc = scenario
    rows = _refresh(client, admin_headers, payroll_co_ids=[sc["pco"]], updates=[184, 185])["rows"]
    a = _by(rows, sc["c1"], "T9001")
    # Total Sales: every row 1500 + 400 + 150; SUB 400; Employee (not SUB, not an expense) 1500
    assert (a["TotalInvoiceAmount"], a["TotalInvoiceAmountSUB"], a["TotalInvoiceAmountEmployee"]) == (2050, 400, 1500)
    assert a["ContractWith_PayrollCoID"] == sc["cw"]
    if sc["cw"] is None:
        pytest.skip("the demo payroll company has no Contract With company of the same initials")
    # Costs: the 'Tracking' rate of T9001 / MA / that Contract With; cost = RoundToLarger(MLS Cost * total / 100, 2)
    assert (a["WccStateRate"], a["WccPenalty"], a["WccMLSCost"]) == (10, 1.25, 12.345)
    assert a["TotalRegPayrollCost"] == 123.45 and a["TotalOTPayrollCost"] == 37.04          # 12.345 * 300 / 100 = 37.035 -> 37.04
    assert a["TotalSickCost"] == w.round_to_larger(12.345 * 247.5 / 100, 2) == 30.55
    assert a["TotalVacationCost"] == 15.8 and a["TotalCommissionsCost"] == 9.26 and a["TotalPerDiemCost"] == 18.52 and a["TotalTravelCost"] == 5.06
    assert a["TotalCost"] == round(30.55 + 15.8 + 9.26 + 18.52 + 5.06, 2)
    assert a["PolicyCost"] == round(a["TotalCost"] + 123.45 + 37.04, 2)
    b = _by(rows, sc["c2"], "T9002")                                                         # no rate for T9002: Null costs, Nz totals
    assert b["WccMLSCost"] is None and b["TotalSickCost"] is None and b["TotalCost"] == 0 and b["PolicyCost"] == 0


def test_adjust_ny_decision_grid(client, admin_headers, scenario):
    sc = scenario
    rng = {"start": NYW.isoformat(), "end": NYW.isoformat()}

    def reg(state_ids, adjust):
        rows = _refresh(client, admin_headers, **rng, state_ids=state_ids, adjust_ny=adjust)["rows"]
        got = [r for r in rows if r["CustomerID"] == sc["c1"] and r["WCC"] == "T9001"]
        return got[0]["TotalRegPayroll"] if got else None

    assert reg([MA], False) == 200                 # MA only
    assert reg([MA], True) == 500                  # MA + Adjust NY: the NY rows of the range are appended and counted as MA
    assert reg([NY], False) == 300                 # NY only
    assert reg([NY], True) is None                 # NY + Adjust NY: NY becomes MA inside the range, then MA is deleted
    assert reg([MA, NY], True) == 500 and reg([MA, NY], False) == 500


def test_init_lists_and_real_data_stays_closed(client, admin_headers, monkeypatch):
    d = client.get(f"{URL}/init", headers=admin_headers).json()
    assert [u["id"] for u in d["update_logic"]] == [184, 185] and d["adjust_ny"] == {"start": "2024-08-09", "end": "2024-10-18"}
    assert d["states"] and all(c["id"] != 8 for c in d["payroll_cos"]) and all(c["initials"] == "IPG + HDE" for c in d["payroll_cos"] if c["id"] == 1)
    assert client.get(f"{URL}/init").status_code in (401, 403)
    # real data: the unapproved fields are not mapped, so nothing is computed
    monkeypatch.setattr(w, "available", lambda: False)
    for r in (client.get(f"{URL}/init", headers=admin_headers), client.post(f"{URL}/refresh", headers=admin_headers, json={"state_ids": [MA]})):
        assert r.status_code == 403 and "not been approved" in r.json()["detail"] and "tblEmployeeAdjustments" in r.json()["detail"]
    from app.config import UNAUTHORIZED_FIELDS, UNAUTHORIZED_TABLES

    assert "tblEmployeeAdjustments" in UNAUTHORIZED_TABLES and "EmployeeAdjustmentID" in UNAUTHORIZED_FIELDS["tblPayrollAdjustments"]
    assert "EmMailStateCityID" in UNAUTHORIZED_FIELDS["tblEmployee"] and "EmployeeExcludeFromReports" in UNAUTHORIZED_FIELDS["tblEmployeeB"]
