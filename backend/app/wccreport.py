"""frmWCCPayrollReportByCustomerSearch ("WCC Payroll / Sales Report by Customer", This Week's cmdWCCPayrollSalesReportByCustomer)
- cmdRefresh_Click ported statement by statement. Access fills local working tables; here the same steps run in memory, in
the same order, with the same joins:

   1 Tracking data        tblTracking in the week range INNER JOIN tblPullDownWCC (code), qryPayrollCoOnSitePermissions,
                          tblEmployee -> tblPullDownStateCities (EmMailStateCityID); + the Employee Referral rows (the referrer's
                          default payroll company, qryEmployeePayrollCoOnSite_Customer); then the rows outside the Payroll Co /
                          State filters are deleted; Adjust NY (append NY, NY -> MA, delete MA); employee exclusions
   2 Payroll              Reg = Sum(Nz(RegularHours*PayRate)), OT = Sum(Nz(OvertimeHours*OTPayRate)), OT for WC = 2/3 of OT
   3 Per Diem  4 Travel  5 Parking  6 Commissions (Employee Referral)        - Update the row, else Append one
   7 Non Tracking data    tblPayrollAdjustments in the range, placed on the employee's last assignment on or before that week
   8 Commissions (adjustment type 12)   9 Sick  10 Vacation (ParseSickTime: "Pay .. at a rate .. travel")
  11 Misc                 customer name, salesman, SortValue, one blank row per SortValue, CountOfSortValue, Contract With /
                          State when a single one is chosen
  then the selected Additional Updates (tblUpdateLogic 184 "Total Sales", 185 "Costs").

The report reads fields that are NOT approved for the website (config.UNAUTHORIZED_FIELDS / _TABLES): tblEmployeeAdjustments,
tblPayrollAdjustments.EmployeeAdjustmentID, tblEmployee.EmMailStateCityID, tblEmployeeB.EmployeeExcludeFromReports and
SettingsBE.MAOthersWCReportStates. On real data those are not mapped, so `available()` is False and nothing is computed."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m

SCREEN = "WCC Payroll / Sales Report by Customer"
ADJUST_NY_START, ADJUST_NY_END = date(2024, 8, 9), date(2024, 10, 18)   # basGlobal gdtecAdjustNYRangeStart / End
MA, NY = 3, 7
UPDATE_LOGIC = [   # tblUpdateLogic rows of this screen (front-end table), by UpdateLogicSort
    {"id": 184, "name": "Total Sales", "desc": "Total Sales"},
    {"id": 185, "name": "Costs", "desc": "State Rate, Penalty, MLS Cost, and other Costs columns."},
]
NEEDS = ("tblEmployeeAdjustments (employee pay adjustments)", "tblPayrollAdjustments.EmployeeAdjustmentID",
         "tblEmployee.EmMailStateCityID (employee mailing state)", "tblEmployeeB.EmployeeExcludeFromReports",
         "SettingsBE.MAOthersWCReportStates / MAOthersWCReportStateIDs")
MONEY = ("TotalRegPayroll", "TotalOTPayroll", "TotalGrossPayroll", "TotalOTPayrollWC", "TotalPayroll", "TotalSick", "TotalVacation",
         "TotalCommissions", "TotalPerDiem", "TotalTravel", "TotalParking", "TotalInvoiceAmount", "TotalInvoiceAmountSUB",
         "TotalInvoiceAmountEmployee", "TotalSickCost", "TotalVacationCost", "TotalCommissionsCost", "TotalPerDiemCost",
         "TotalTravelCost", "TotalCost", "TotalRegPayrollCost", "TotalOTPayrollCost", "PolicyCost")
FIELDS = ("CustomerID", "CustBusName", "WCC", "WccDescription", "WccSort", *MONEY[:14], "WccStateRate", "WccPenalty", "WccMLSCost", *MONEY[14:],
          "ContractWith_PayrollCoID", "StateID", "Salesman", "SortValue", "CountOfSortValue", "ActionSelect")


def available() -> bool:
    """False on real data: the unapproved tables / columns are not mapped there."""
    return (getattr(m, "EmployeeAdjustment", None) is not None and getattr(m, "EmployeeBRow", None) is not None
            and getattr(m.PayrollAdjustment, "EmployeeAdjustmentID", None) is not None and getattr(m.Employee, "EmMailStateCityID", None) is not None)


def _d(v):
    return v.date() if isinstance(v, datetime) else v


def _f(v) -> float | None:
    return None if v is None else float(v)


def _nz(v) -> float:
    return 0.0 if v is None else float(v)


def _mul(*xs):
    """Access arithmetic: Null if any operand is Null."""
    out = 1.0
    for x in xs:
        if x is None:
            return None
        out *= float(x)
    return out


def _cur(v):
    """A value stored into a Currency column (4 decimal places)."""
    return None if v is None else round(float(v), 4)


def round_to_larger(v, decimals: int = 2):
    """basRoundToLarger.RoundToLarger: Format(v, "#.##") - half away from zero; Null stays Null."""
    if v is None:
        return None
    if v == 0:
        return 0.0
    d = Decimal(format(float(v), ".15g"))   # Format() works from the 15 significant digits of the Double
    return float(d.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP))


def parse_sick_time(note: str | None, adjustments) -> tuple[float | None, float | None, float | None]:
    """basMcLabor.ParseSickTime for one row -> (Adjustments, GrossPayroll, ReferralsAndTravel). Only notes
    Like "Pay*at a rate*travel" are converted (Option Compare Database: not case sensitive):
        Pay 6 hrs Sick Time at a rate of $41.25 per hour and $0.00 travel
        Pay -5 hrs Retro at a rate of $18.00 per hour and -$10.00 travel AND pay -2 hrs at a rate of $27.00 per hour and -$6.00 travel"""
    n = note or ""
    low = n.lower()
    i = low.find("at a rate", 3)
    if not (low.startswith("pay") and i >= 0 and low.endswith("travel") and len(low) >= i + 9 + 6):
        return adjustments, None, None
    pos = low.find(" and pay")
    parts = [n[:pos], n[pos + 6:]] if pos >= 0 else [n]
    travel = Decimal(0)
    for part in parts:
        if not part:
            continue
        j = part.rfind("$")
        txt = part[j + 1:][:-7]                       # Right(.., Len - posDollar), then Left(.., Len - 7): drops " travel"
        if txt == "0.00":
            continue
        amount = Decimal(txt.replace(",", "").strip())   # CCur
        travel += -amount if j > 0 and part[j - 1] == "-" else amount
    adj = Decimal(str(adjustments)) if adjustments is not None else None
    if travel == 0:
        return None, _f(adj), None
    return None, (None if adj is None else float(adj - travel)), float(travel)


class _Holding:
    """tblWCCPayrollReportByCustomerSearchHolding. The Update queries join on CustomerID AND WCC (a Null never joins)."""

    def __init__(self):
        self.rows: list[dict] = []

    def add(self, key: tuple, **vals):
        r = dict.fromkeys(FIELDS)
        r.update(CustomerID=key[0], WCC=key[1], WccDescription=key[2], WccSort=key[3], **vals)
        self.rows.append(r)
        return r

    def matching(self, key: tuple) -> list[dict]:
        if key[0] is None or key[1] is None:
            return []
        return [r for r in self.rows if r["CustomerID"] == key[0] and r["WCC"] is not None and str(r["WCC"]).lower() == str(key[1]).lower()]

    def merge(self, sums: dict[tuple, dict], update, append):
        """qry..._UpdateX (every joined row), then qry..._AppendX (the sums that still join nothing)."""
        for key, s in sums.items():
            for r in self.matching(key):
                update(r, s)
        for key, s in sums.items():
            if not self.matching(key):
                self.add(key, **append(s))


def _group(rows, value) -> dict[tuple, float | None]:
    """GROUP BY CustomerID, WCC, WccDescription, WccSort with Sum(value) - Sum skips Nulls, all-Null stays Null."""
    out: dict[tuple, float | None] = {}
    for r in rows:
        k = (r["CustomerID"], r["WCC"], r["WccDescription"], r["WccSort"])
        v = value(r)
        if k not in out:
            out[k] = None
        if v is not None:
            out[k] = (out[k] or 0.0) + float(v)
    return out


def refresh(db: Session, user, *, start: date, end: date, state_ids: list[int], payroll_co_ids: list[int], address_state_type: int = 2,
            adjust_ny: bool = False, no_employee_exclusions: bool = False, updates: list[int] | None = None, permitted: set | None = None) -> list[dict]:
    if not available():
        raise RuntimeError("the report's fields are not approved on real data")
    T = m.Tracking
    # ---- the filters, as the VBA builds them
    pcos = list(payroll_co_ids)
    if 1 in pcos and 8 not in pcos:                 # "Replace 1 with a combination of 1 & 8 (IPG + HDE)"
        pcos.insert(pcos.index(1) + 1, 8)
    has_ma, has_ny = MA in state_ids, NY in state_ids
    append_ny = update_ny_to_ma = delete_ma = False
    if adjust_ny:
        if has_ma and not has_ny:
            append_ny = update_ny_to_ma = True
        elif has_ma and has_ny:
            update_ny_to_ma = True
        elif has_ny:
            update_ny_to_ma = delete_ma = True
    ny_start, ny_end = max(start, ADJUST_NY_START), min(end, ADJUST_NY_END)
    state_key = "EmMailStateID" if address_state_type == 1 else "SiteStateID"

    def outside(r) -> bool:   # the DELETE: (PayrollCoOnSiteID Not In (..)) OR (state Not In (..)); a Null is never "Not In"
        if pcos and r.get("PayrollCoOnSiteID") is not None and r["PayrollCoOnSiteID"] not in pcos:
            return True
        return r.get(state_key) is not None and r[state_key] not in state_ids

    # ---- lookups
    if permitted is None:      # the caller (the route) passes the request's scope: tblPayrollCoOnSitePermissions INTERSECT the FeaturePermission pick-list model
        permitted = {p for (p,) in db.execute(select(m.PayrollCoOnSitePermission.PayrollCoOnSiteID)
                                              .where(m.PayrollCoOnSitePermission.OfficeStaffID == user.OfficeStaffID)).all()}   # qryPayrollCoOnSitePermissions
    wcc_by_code: dict[str, list] = defaultdict(list)
    for w in db.execute(select(m.PullDownWCC).order_by(m.PullDownWCC.PullDownWCCID)).scalars():
        if w.PullDownWCC is not None:
            wcc_by_code[str(w.PullDownWCC).lower()].append(w)
    city_state = {c.PullDownStateCityID: c.StateID for c in db.execute(select(m.PullDownStateCity)).scalars()}
    mail_city = dict(db.execute(select(m.Employee.EmployeeID, m.Employee.EmMailStateCityID)).all())

    def mail_state(eid):   # tblEmployee INNER JOIN tblPullDownStateCities ON EmMailStateCityID -> (joined?, StateID)
        cid = mail_city.get(eid)
        return (cid is not None and cid in city_state), city_state.get(cid)

    def wdesc(w):
        return f"{w.PullDownWCC} {w.PullDownWCCDesc or ''}"

    # ---- 1 Tracking data
    def tracking_rows(d1: date, d2: date, where=None) -> list[dict]:
        out = []
        q = select(T).where(T.WeekEndingDate >= d1, T.WeekEndingDate <= d2).order_by(T.TrackingID)
        for t in db.execute(q).scalars():
            if t.PayrollCoOnSiteID not in permitted or t.WCC is None:
                continue
            ok, st = mail_state(t.EmployeeID)
            if not ok:
                continue
            for w in wcc_by_code.get(str(t.WCC).lower(), []):
                r = {"EmployeeID": t.EmployeeID, "CustomerID": t.CustomerID, "WCC": w.PullDownWCC, "WccDescription": wdesc(w), "WccSort": w.PullDownWCCSort,
                     "CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax": _f(t.CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax),
                     "CoExpParkingPerHr": _f(t.CoExpParkingPerHr), "EmGrossPayroll": _f(t.EmGrossPayroll), "ExpenseTypeID": t.ExpenseTypeID,
                     "OTPayRate": _f(t.OTPayRate), "OvertimeHours": _f(t.OvertimeHours), "PayrollCoOnSiteID": t.PayrollCoOnSiteID, "PayRate": _f(t.PayRate),
                     "RegularHours": _f(t.RegularHours), "InvoiceAmount": _f(t.InvoiceAmount), "SiteStateID": t.SiteStateID, "EmMailStateID": st,
                     "WeekEndingDate": _d(t.WeekEndingDate), "JobApplicationStatusDesc": t.JobApplicationStatusDesc,
                     "EmployeeReferralAmount": None, "ReferrerEmployeeID": None}
                if where is None or where(r):
                    out.append(r)
        return out

    E = m.EmployeePayrollCoOnSite
    pco_ids = {p for (p,) in db.execute(select(m.PullDownPayrollCoOnSite.PullDownPayrollCoOnSiteID)).all()}

    def referral_rows(d1: date, d2: date, where=None) -> list[dict]:
        """Employee Referral rows: the REFERRER's default payroll company row and the assignment it points to."""
        out = []
        q = select(T).where(T.WeekEndingDate >= d1, T.WeekEndingDate <= d2, T.ReferrerEmployeeID.is_not(None)).order_by(T.TrackingID)
        for t in db.execute(q).scalars():
            rate = _nz(t.EmployeeReferralRatePerHr)
            if rate == 0:
                continue
            ok, st = mail_state(t.ReferrerEmployeeID)
            if not ok:
                continue
            eps = db.execute(select(E).where(E.EmployeeID == t.ReferrerEmployeeID, E.EmployeePayrollCoOnSiteDefault.is_(True))
                             .order_by(E.EmployeePayrollCoOnSiteID)).scalars().all()
            for ep in eps:
                if ep.PayrollCoOnSiteID not in pco_ids or ep.PayrollCoOnSiteID not in permitted:
                    continue
                last = db.get(T, ep.EmployeePayrollCoOnSiteMaxTrackingID) if ep.EmployeePayrollCoOnSiteMaxTrackingID else None
                if last is None or last.WCC is None:
                    continue
                for w in wcc_by_code.get(str(last.WCC).lower(), []):
                    r = {"EmployeeID": t.ReferrerEmployeeID, "CustomerID": last.CustomerID, "WCC": w.PullDownWCC, "WccDescription": wdesc(w),
                         "WccSort": w.PullDownWCCSort, "PayrollCoOnSiteID": ep.PayrollCoOnSiteID, "SiteStateID": last.SiteStateID, "EmMailStateID": st,
                         "WeekEndingDate": _d(t.WeekEndingDate), "EmployeeReferralRatePerHr": rate,
                         "EmployeeReferralAmount": _nz(t.RegularHours) * rate + _nz(t.OvertimeHours) * rate * 1.5,
                         "ReferrerEmployeeID": t.ReferrerEmployeeID, "CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax": None, "CoExpParkingPerHr": None,
                         "EmGrossPayroll": None, "ExpenseTypeID": None, "OTPayRate": None, "OvertimeHours": None, "PayRate": None, "RegularHours": None,
                         "InvoiceAmount": None, "JobApplicationStatusDesc": None}
                    if where is None or where(r):
                        out.append(r)
        return out

    data = [r for r in tracking_rows(start, end) + referral_rows(start, end) if not outside(r)]
    if append_ny and ny_start <= ny_end:
        def ny_only(r):
            return (not pcos or r["PayrollCoOnSiteID"] in pcos) and r[state_key] == NY
        data += tracking_rows(ny_start, ny_end, ny_only) + referral_rows(ny_start, ny_end, ny_only)
    excluded: set[int] = set()
    if not no_employee_exclusions:   # EmployeeExcludeFromReports_Fill / _DeleteData
        B = m.EmployeeBRow
        excluded = {e for (e,) in db.execute(select(B.EmployeeID).where(B.EmployeeExcludeFromReports.is_(True))).all()}
        data = [r for r in data if r["EmployeeID"] not in excluded]

    def ny_adjust(rows: list[dict]) -> list[dict]:
        if update_ny_to_ma:
            for r in rows:
                if r.get("SiteStateID") == NY and r["WeekEndingDate"] is not None and ny_start <= r["WeekEndingDate"] <= ny_end:
                    r["SiteStateID"] = MA
        return [r for r in rows if r.get("SiteStateID") != MA] if delete_ma else rows

    data = ny_adjust(data)

    # ---- 2 Payroll - from Tracking
    hold = _Holding()
    plain = [r for r in data if r["ExpenseTypeID"] is None]
    reg = _group(plain, lambda r: _nz(_mul(r["RegularHours"], r["PayRate"])))
    ot = _group(plain, lambda r: _nz(_mul(r["OvertimeHours"], r["OTPayRate"])))
    for key in reg:
        r_, o_ = reg[key] or 0.0, ot[key] or 0.0
        hold.add(key, TotalRegPayroll=_cur(r_), TotalOTPayroll=_cur(o_), TotalOTPayrollWC=_cur(o_ * (2 / 3)), TotalGrossPayroll=_cur(r_ + o_),
                 TotalPayroll=_cur(r_ + o_ * (2 / 3)))

    def add_payroll(r, v):
        r["TotalPayroll"] = _cur(_nz(r["TotalPayroll"]) + _nz(v))

    # ---- 3 Per Diem
    s = _group([r for r in data if r["ExpenseTypeID"] is not None and r["EmGrossPayroll"] not in (None, 0)], lambda r: r["EmGrossPayroll"])
    hold.merge({k: {"v": _cur(v)} for k, v in s.items()},
               lambda r, x: (r.update(TotalPerDiem=x["v"]), add_payroll(r, x["v"])), lambda x: {"TotalPerDiem": x["v"], "TotalPayroll": x["v"]})
    # ---- 4 Travel
    s = _group([r for r in data if (r["CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax"] or 0) > 0], lambda r: r["CoExpTravelPerHrXworkHoursPaidToEmployeeNoTax"])
    hold.merge({k: {"v": _cur(v)} for k, v in s.items()}, lambda r, x: r.update(TotalTravel=x["v"]), lambda x: {"TotalTravel": x["v"]})
    # ---- 5 Parking
    s = _group([r for r in data if (r["CoExpParkingPerHr"] or 0) > 0],
               lambda r: _nz(_mul(r["RegularHours"], r["CoExpParkingPerHr"])) + _nz(_mul(r["OvertimeHours"], r["CoExpParkingPerHr"], 1.5)))
    hold.merge({k: {"v": _cur(v)} for k, v in s.items()}, lambda r, x: r.update(TotalParking=x["v"]), lambda x: {"TotalParking": x["v"]})

    # ---- 6 Commissions - from Tracking (Employee Referral)
    def commissions(sums):
        hold.merge({k: {"v": _cur(v)} for k, v in sums.items()},
                   lambda r, x: (r.update(TotalCommissions=_cur(_nz(r["TotalCommissions"]) + _nz(x["v"]))), add_payroll(r, x["v"])),
                   lambda x: {"TotalCommissions": x["v"], "TotalPayroll": x["v"]})

    commissions(_group([r for r in data if r["ReferrerEmployeeID"] is not None], lambda r: r["EmployeeReferralAmount"]))

    # ---- 7 Non Tracking data
    P = m.PayrollAdjustment
    adj_type = dict(db.execute(select(m.EmployeeAdjustment.EmployeeAdjustmentID, m.EmployeeAdjustment.EmployeeAdjustmentTypeID)).all())
    wcc_local = {k: v[0] for k, v in wcc_by_code.items()}   # tblPullDownWCCLocal: the front end's copy of tblPullDownWCC

    def non_tracking(d1: date, d2: date, keep_states: list[int]) -> list[dict]:
        out = []
        q = select(P).where(P.WeekEndingDate >= d1, P.WeekEndingDate <= d2).order_by(P.PayrollAdjustmentID)
        if pcos:
            q = q.where(P.PayrollAdjustmentPayrollCoOnSiteID.in_(pcos))
        for a in db.execute(q).scalars():
            if a.PayrollAdjustmentPayrollCoOnSiteID not in permitted:
                continue
            ok, st = mail_state(a.EmployeeID)
            if not ok:
                continue
            r = {"PayrollAdjustmentID": a.PayrollAdjustmentID, "EmployeeAdjustmentID": a.EmployeeAdjustmentID,
                 "EmployeeAdjustmentTypeID": adj_type.get(a.EmployeeAdjustmentID) if a.EmployeeAdjustmentID is not None else None,
                 "EmployeeID": a.EmployeeID, "PayrollAdjustmentAmount": _f(a.PayrollAdjustmentAmount), "PayrollAdjustmentNote": a.PayrollAdjustmentNote,
                 "PayrollCoOnSiteID": a.PayrollAdjustmentPayrollCoOnSiteID, "WeekEndingDate": _d(a.WeekEndingDate), "EmMailStateID": st,
                 "CustomerID": None, "WCC": None, "WccDescription": None, "WccSort": None, "SiteStateID": None}
            # ..._UpdateData + _Las + _Append + _UpdateW: the employee's LAST non-expense assignment (Max TrackingID) at that payroll
            # company with a week ending on or before the adjustment's week
            last = db.execute(select(T).where(T.EmployeeID == a.EmployeeID, T.PayrollCoOnSiteID == a.PayrollAdjustmentPayrollCoOnSiteID,
                                              T.ExpenseTypeID.is_(None), T.WeekEndingDate <= a.WeekEndingDate)
                              .order_by(T.TrackingID.desc()).limit(1)).scalars().first() if a.EmployeeID is not None else None
            if last is not None:
                r.update(CustomerID=last.CustomerID, SiteStateID=last.SiteStateID)
                w = wcc_local.get(str(last.WCC).lower()) if last.WCC is not None else None
                if w is not None:
                    r.update(WCC=w.PullDownWCC, WccDescription=wdesc(w), WccSort=w.PullDownWCCSort)
            if r["WCC"] is None or (r[state_key] is not None and r[state_key] not in keep_states):   # the DELETE
                continue
            out.append(r)
        return out

    non = non_tracking(start, end, state_ids)
    if append_ny and ny_start <= ny_end:
        non += non_tracking(ny_start, ny_end, [NY])
    non = ny_adjust([r for r in non if r["EmployeeID"] not in excluded])

    # ---- 8 Commissions (tblEmployeeAdjustments type 12)
    commissions(_group([r for r in non if r["EmployeeAdjustmentTypeID"] == 12], lambda r: r["PayrollAdjustmentAmount"]))

    # ---- 9 Sick, 10 Vacation
    def time_off(word: str, field: str):
        rows = []
        for r in non:
            if word.lower() in (r["PayrollAdjustmentNote"] or "").lower() and r["EmployeeAdjustmentID"] is None:
                _, gross, travel = parse_sick_time(r["PayrollAdjustmentNote"], r["PayrollAdjustmentAmount"])
                rows.append({**r, "GrossPayroll": gross, "ReferralsAndTravel": travel})
        gross, travel = _group(rows, lambda r: r["GrossPayroll"]), _group(rows, lambda r: r["ReferralsAndTravel"])
        hold.merge({k: {"v": _cur(gross[k]), "t": _cur(travel[k])} for k in gross},
                   lambda r, x: (r.update({field: x["v"]}), add_payroll(r, x["v"]), r.update(TotalTravel=_cur(_nz(r["TotalTravel"]) + _nz(x["t"])))),
                   lambda x: {field: x["v"], "TotalPayroll": x["v"], "TotalTravel": x["t"]})

    time_off("Sick Time", "TotalSick")
    time_off("Vacation Time", "TotalVacation")

    # ---- 11 Misc
    cids = {r["CustomerID"] for r in hold.rows if r["CustomerID"] is not None}
    C = m.Customer
    cust = {c.CustomerID: c for c in db.execute(select(C).where(C.CustomerID.in_(cids))).scalars()} if cids else {}
    sms = {s_.PullDownSalesmanID: s_ for s_ in db.execute(select(m.PullDownSalesman)).scalars()}
    for r in hold.rows:
        c = cust.get(r["CustomerID"])
        if c is not None:
            r["CustBusName"] = c.CustBusName                                   # ..._UpdateCustBusName: the customer's CURRENT name
            sm = sms.get(c.SalesmanID)
            if sm is not None:                                                 # ..._UpdateSalesman (qryCustomer_Salesman)
                r["Salesman"] = f"{sm.PullDownSalesmanFName or ''} {sm.PullDownSalesmanLName or ''}"
        r["SortValue"] = r["CustBusName"]                                      # ..._UpdateMisc
    seen, blanks = set(), []
    for r in hold.rows:                                                        # ..._AppendBlankRows: DISTINCT SortValue, CustomerID 0
        k = None if r["SortValue"] is None else str(r["SortValue"]).lower()
        if k not in seen:
            seen.add(k)
            blanks.append(r["SortValue"])
    for sv in blanks:
        hold.add((0, None, None, None), SortValue=sv)
    count: dict[str, int] = defaultdict(int)
    for r in hold.rows:
        if r["SortValue"] is not None:
            count[str(r["SortValue"]).lower()] += 1
    for r in hold.rows:
        if r["SortValue"] is not None:
            r["CountOfSortValue"] = count[str(r["SortValue"]).lower()]
    if len(payroll_co_ids) == 1:   # qryPayrollCoOnSite_ConvertID_ContractWith: the Contract With company with the same initials
        p = db.get(m.PullDownPayrollCoOnSite, payroll_co_ids[0])
        cw = db.execute(select(m.PullDownContractWithPayrollCo.PullDownContractWith_PayrollCoID)
                        .where(m.PullDownContractWithPayrollCo.PullDownContractWith_PayrollCoInitials == p.PullDownPayrollCoOnSiteInitials)
                        .order_by(m.PullDownContractWithPayrollCo.PullDownContractWith_PayrollCoID).limit(1)).scalar() if p is not None else None
        for r in hold.rows:
            r["ContractWith_PayrollCoID"] = cw
    if len(state_ids) == 1:
        for r in hold.rows:
            r["StateID"] = state_ids[0]

    # ---- the selected Additional Updates, by UpdateLogicSort
    chosen = set(updates or [])
    if 184 in chosen:
        update_total_sales(hold, data)
    if 185 in chosen:
        update_costs(db, hold.rows, wcc_by_code)

    def order(r):   # OrderBy "SortValue, CustBusName, WccDescription" (Nulls first, not case sensitive)
        return tuple((0, "") if r[k] is None else (1, str(r[k]).lower()) for k in ("SortValue", "CustBusName", "WccDescription"))

    out = sorted(hold.rows, key=order)
    for i, r in enumerate(out, 1):
        r["key"] = str(i)
    return out


def update_total_sales(hold: _Holding, data: list[dict]) -> None:
    """WCCPayrollReportByCustomerSearchHolding_UpdateTotalInvoiceAmount: Total / SUB / Employee sales by CustomerID and WCC."""
    for r in hold.rows:
        r.update(TotalInvoiceAmount=None, TotalInvoiceAmountSUB=None, TotalInvoiceAmountEmployee=None)

    def by(rows):
        out: dict[tuple, float | None] = {}
        for r in rows:
            k = (r["CustomerID"], r["WCC"])
            out.setdefault(k, None)
            if r["InvoiceAmount"] is not None:
                out[k] = (out[k] or 0.0) + r["InvoiceAmount"]
        return out

    plain = [r for r in data if r["ExpenseTypeID"] is None]
    for field, sums in (("TotalInvoiceAmount", by(data)),
                        ("TotalInvoiceAmountSUB", by([r for r in plain if (r["JobApplicationStatusDesc"] or "").lower() == "sub"])),
                        ("TotalInvoiceAmountEmployee", by([r for r in plain if (r["JobApplicationStatusDesc"] or "").lower() != "sub"]))):
        for (cid, wcc), v in sums.items():
            for r in hold.matching((cid, wcc)):
                r[field] = _cur(v)


def costs(r: dict) -> None:
    """qry..._UpdateCosts, _UpdateTotalCost, _UpdatePolicyCost for one row."""
    for total, cost in (("TotalSick", "TotalSickCost"), ("TotalVacation", "TotalVacationCost"), ("TotalCommissions", "TotalCommissionsCost"),
                        ("TotalPerDiem", "TotalPerDiemCost"), ("TotalTravel", "TotalTravelCost"), ("TotalRegPayroll", "TotalRegPayrollCost"),
                        ("TotalOTPayroll", "TotalOTPayrollCost")):
        v = _mul(r["WccMLSCost"], r[total])
        r[cost] = round_to_larger(None if v is None else v / 100, 2)
    r["TotalCost"] = _cur(sum(_nz(r[k]) for k in ("TotalSickCost", "TotalVacationCost", "TotalCommissionsCost", "TotalPerDiemCost", "TotalTravelCost")))
    r["PolicyCost"] = _cur(_nz(r["TotalCost"]) + _nz(r["TotalRegPayrollCost"]) + _nz(r["TotalOTPayrollCost"]))


def update_costs(db: Session, rows: list[dict], wcc_by_code=None) -> None:
    """WCCPayrollReportByCustomerSearchHolding_UpdateCosts: _UpdateNull, _UpdateWccStateRate (the 'Tracking' rate of the WCC, the
    row's State and Contract With), _UpdateWccStateRate_IP (Contract With 4 without a rate takes 7's and becomes 7), costs."""
    if wcc_by_code is None:
        wcc_by_code = defaultdict(list)
        for w in db.execute(select(m.PullDownWCC).order_by(m.PullDownWCC.PullDownWCCID)).scalars():
            if w.PullDownWCC is not None:
                wcc_by_code[str(w.PullDownWCC).lower()].append(w)
    W = m.WccRate
    rates: dict[tuple, list] = defaultdict(list)
    for x in db.execute(select(W).where(W.WccRateType == "Tracking").order_by(W.WccRateID)).scalars():
        rates[(x.WCCID, x.WccStateID, x.WccContractWith_PayrollCoID)].append(x)

    def find(r, cw):
        if r["WCC"] is None or r["StateID"] is None or cw is None:
            return None
        for w in wcc_by_code.get(str(r["WCC"]).lower(), []):
            got = rates.get((w.PullDownWCCID, r["StateID"], cw))
            if got:
                return got[-1]
        return None

    for r in rows:
        for k in ("WccStateRate", "WccPenalty", "WccMLSCost", "TotalSickCost", "TotalVacationCost", "TotalCommissionsCost", "TotalPerDiemCost",
                  "TotalTravelCost", "TotalCost", "TotalRegPayrollCost", "TotalOTPayrollCost", "PolicyCost"):
            r[k] = None
        x = find(r, r["ContractWith_PayrollCoID"])
        if x is not None:
            r.update(WccStateRate=_f(x.WccStateRate), WccPenalty=_f(x.WccPenalty), WccMLSCost=_f(x.WccMLSCost))
        if r["WccStateRate"] is None and r["ContractWith_PayrollCoID"] == 4:
            x = find(r, 7)
            if x is not None:
                r.update(WccStateRate=_f(x.WccStateRate), WccPenalty=_f(x.WccPenalty), WccMLSCost=_f(x.WccMLSCost), ContractWith_PayrollCoID=7)
        costs(r)
