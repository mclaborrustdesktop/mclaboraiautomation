"""The This Week Refresh / Refresh Job / Refresh Employee buttons (frmTrackingEdit DoRefresh, DoRefreshJob,
DoRefreshEmployee): the office update queries, in their original order, over the website database, then
DoCalculations for every refreshed row.

  qryCustomerWeeks_UpdateCustomer_Refresh       customer-week <- customer (salesman, invoicing company, multipliers)
  qryTracking_UpdateEmployee_Refresh            row <- employee profile (pay = BaseSalary, OT = x1.5, rates, grade ...)
  qryTracking_UpdateCustomerBillRates_Refresh   Bill Rate from the X1-X3 multiplier or tblCustomerBillRates[GradeChange]
  qryTracking_UpdateProject_Refresh             job flags, shift differential (x1.1), expense type, WCC
  qryTracking_UpdateWCCRates_RefreshA/B/C       WCC overhead rates (1 when ExcludeWorkersComp, else the rate table)
  qryTracking_UpdateExpense_Refresh             expense jobs: expense pay/bill rates, no benefits

The customer / job / employee NAME and address columns the office copies into tblTracking are read live
from the profiles on the website, so they need no copy step here."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m

BENEFIT_COLS = ("AgencyReferralRatePerHr", "EmployeeReferralRatePerHr", "CoExpHealthInsPerHr", "AccumulatedReferral",
                "AccumulatedReferralStartDate", "AccumulatedReferralEmployeeID", "CoExpTravelPerHr", "CoExpHolidaysPerHr",
                "CoExpVacationPerHr", "CoExpOther3PerHr", "CoExpSchoolingPerHr", "CoExpToolsPerHr", "CoExpSpare1PerHr",
                "CoExpSpare2PerHr", "CoExpParkingPerHr")


def _f(v):
    return None if v is None else float(v)


def _mul(v, k):
    return None if v is None else float(v) * k


def refresh(db: Session, *, customer_id: int, aw: int, ay: int, scope: str, project_id: int | None = None,
            tracking_id: int | None = None, recalc=None, rows: list | None = None) -> int:
    """rows: run the same steps on these records only (CreateJobAssignment's qryTrackingNewAssignment_Update*
    sequence, which is the Refresh sequence over the new assignments)."""
    if rows is None:
        q = select(m.Tracking).where(m.Tracking.CustomerID == customer_id, m.Tracking.AssignWeek == aw, m.Tracking.AssignYear == ay)
        if scope == "job":
            q = q.where(m.Tracking.ProjectID == project_id)
        elif scope == "employee":
            q = q.where(m.Tracking.TrackingID == tracking_id)
        rows = list(db.execute(q).scalars())
    cust = db.get(m.Customer, customer_id)
    cw = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.CustomerID == customer_id, m.CustomerWeek.AssignWeek == aw,
                                                 m.CustomerWeek.AssignYear == ay)).scalars().first()

    # qryCustomerWeeks_UpdateCustomer_Refresh (Refresh and Refresh Job)
    if scope in ("all", "job") and cw is not None and cust is not None:
        cw.CustomerWeekSalesmanID = cust.SalesmanID
        cw.CustomerWeekContractWith_PayrollCoID = cust.CustContractWith_PayrollCoID
        cw.CustomerWeekBillRateOTMultiplier = cust.BillRateOTMultiplier
        cw.CustomerWeekPayRateToBillRateMultiplierX1 = cust.PayRateToBillRateMultiplierX1
        cw.CustomerWeekPayRateToBillRateMultiplierX2 = cust.PayRateToBillRateMultiplierX2
        cw.CustomerWeekPayRateToBillRateMultiplierX3 = cust.PayRateToBillRateMultiplierX3

    grades = {g.PullDownGradeID: g.PullDownGrade for g in db.execute(select(m.PullDownGrade)).scalars()}
    osha = {o.PullDownOSHA10StatusID: o.PullDownOSHA10StatusDesc for o in db.execute(select(m.PullDownOSHA10Status)).scalars()}
    jas = {j.PullDownJobApplicationStatusID: j.PullDownJobApplicationStatusDesc
           for j in db.execute(select(m.PullDownJobApplicationStatus)).scalars()}
    epcos = {(x.EmployeeID, x.PayrollCoOnSiteID): x for x in db.execute(select(m.EmployeePayrollCoOnSite)).scalars()}
    pcos = {x.PullDownPayrollCoOnSiteID: x for x in db.execute(select(m.PullDownPayrollCoOnSite)).scalars()}

    # qryTracking_UpdateEmployee_Refresh: INNER JOIN tblEmployeePayrollCoOnSite on (PayrollCoOnSiteID, EmployeeID),
    # INNER JOIN tblPullDownPayrollCoOnSite and INNER JOIN tblEmployeeB (rows missing any of them are not updated).
    # tblTracking.HealthInsuranceDesc (from EmployeePayrollCoOnSiteHealthInsuranceID) is NOT written: health
    # information is excluded from the website by decision (the column stays as synchronized from the office).
    for t in rows:
        e = t.employee
        epc = epcos.get((t.EmployeeID, t.PayrollCoOnSiteID))
        pco = pcos.get(t.PayrollCoOnSiteID)
        if e is None or epc is None or pco is None or e.EmPlaceholder is None:   # EmPlaceholder Null = no tblEmployeeB row
            continue
        # tblTracking.PayrollCoOnSiteInitials is read live from the payroll company on the website; the colour is stored
        t.PayrollCoOnSiteColorID = pco.PullDownPayrollCoOnSiteColorID
        t.Placeholder = bool(e.EmPlaceholder)
        t.S2ID, t.S2IDUserName, t.S2IDTimestamp = e.EmS2ID, e.EmS2IDUserName, e.EmS2IDTimestamp
        t.PayRate = _f(e.BaseSalary)
        t.OTPayRate = _mul(e.BaseSalary, 1.5)
        t.ReferralAgencyID = e.ReferralAgencyID
        t.ReferrerEmployeeID = e.ReferrerEmployeeID
        for k in BENEFIT_COLS:
            if hasattr(t, k):
                setattr(t, k, getattr(e, k))
        t.Grade = grades.get(e.EmGradeID)
        t.JobApplicationStatusDesc = jas.get(epc.EmployeePayrollCoOnSiteJobApplicationStatusID)
        t.OSHA10StatusDesc = osha.get(e.OSHA10StatusID)
        t.FaceMeeting = e.FaceMeeting
        t.PayrollInfoSent = epc.EmployeePayrollCoOnSitePayrollInfoSent
        t.TextVerified = "T" if e.TextVerifiedUserName is not None else ("N" if e.DoesNotTextUserName is not None else "X")
        t.SmartPhone = e.EmSmartPhone

    if scope in ("all", "job") and cw is not None:
        # qryTracking_UpdateCustomerBillRates_Refresh (LEFT JOIN tblCustomerBillRates on GradeChange)
        rates = {b.BillRateGrade: _f(b.BillRate) for b in db.execute(
            select(m.CustomerBillRate).where(m.CustomerBillRate.CustomerID == customer_id)).scalars()}
        mult = {"X1": cw.CustomerWeekPayRateToBillRateMultiplierX1, "X2": cw.CustomerWeekPayRateToBillRateMultiplierX2,
                "X3": cw.CustomerWeekPayRateToBillRateMultiplierX3}
        for t in rows:
            g = t.GradeChange or ""
            if g[:1] == "X":
                mx = mult.get(g)
                bill = None if mx is None or t.PayRate is None else float(mx) * float(t.PayRate)
            else:
                bill = rates.get(t.GradeChange) if t.GradeChange is not None else None
            t.BillRate = bill
            ot = cw.CustomerWeekBillRateOTMultiplier
            t.BillRateOT = None if bill is None or ot is None else float(ot) * bill

        # qryTracking_UpdateProject_Refresh: shift differential x1.1, expense type, WCC = qryWCC_UniqueWCC
        for t in rows:
            p = t.project
            if p is None:
                continue
            k = 1.1 if p.ShiftDifferential else 1
            t.JobBeingManned = p.JobBeingManned
            t.BillRate, t.BillRateOT = _mul(t.BillRate, k), _mul(t.BillRateOT, k)
            t.AgencyReferralRatePerHr = _mul(t.AgencyReferralRatePerHr, k)
            t.PayRate, t.OTPayRate = _mul(t.PayRate, k), _mul(t.OTPayRate, k)
            t.ExpenseTypeID = p.ExpenseTypeID
            w = p.wcc
            t.WCC = w.PullDownWCC if w else None
            t.WCCDesc = f"{w.PullDownWCCDesc} {w.PullDownWCC}" if w else None
            st = db.execute(select(m.PullDownState).where(m.PullDownState.PullDownState == p.SiteState)).scalars().first()
            t.SiteStateID = st.PullDownStateID if st else t.SiteStateID

    # qryTracking_UpdateWCCRates_RefreshA/B/C
    pc = cw.CustomerWeekContractWith_PayrollCoID if cw else None
    wcc_ids = {w.PullDownWCC: w.PullDownWCCID for w in db.execute(select(m.PullDownWCC)).scalars()}

    def rate(kind, t):
        wid = wcc_ids.get(t.WCC)
        if wid is None or pc is None or t.SiteStateID is None:
            return None
        r = db.execute(select(m.WccRate.WccRate).where(m.WccRate.WCCID == wid, m.WccRate.WccRateType == kind,
                                                       m.WccRate.WccStateID == t.SiteStateID,
                                                       m.WccRate.WccContractWith_PayrollCoID == pc)).scalars().first()
        return None if r is None else float(r) / 100 + 1

    for t in rows:
        e = t.employee
        if e is None:
            continue
        excl = bool(e.ExcludeWorkersComp)
        t.WccCode = 1 if excl else None
        t.WccTracking = 1 if excl else None
        if t.WccCode is None:
            t.WccCode = rate("Code", t)
        if t.WccTracking is None:
            t.WccTracking = rate("Tracking", t)

    # qryTracking_UpdateExpense_Refresh: jobs with an expense type
    if scope in ("all", "job"):
        exp = {x.PullDownExpenseTypeID: x.PullDownExpenseType for x in db.execute(select(m.PullDownExpenseType)).scalars()}
        for t in rows:
            p = t.project
            if p is None or p.ExpenseTypeID is None or p.ExpenseTypeID not in exp:
                continue
            t.ExpenseType = exp[p.ExpenseTypeID]
            t.PayRate, t.OTPayRate = _f(p.ExpensePayRate), None
            t.BillRate, t.BillRateOT = _f(p.ExpenseBillRate), None
            t.WccCode = t.WccTracking = 1
            for k in BENEFIT_COLS:
                if hasattr(t, k):
                    setattr(t, k, None)

    # DoCalculationsRefresh
    for t in rows:
        if recalc:
            recalc(db, t)
    return len(rows)
