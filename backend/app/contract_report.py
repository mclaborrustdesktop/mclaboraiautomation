"""frmContractReportSearch ("Contract Report", cmdContractReport on This Week): the tblContractReportSearchHolding
rows built by cmdRefresh_Click from the office queries.

  qryContractReportSearchHolding_Append      every customer with a tblCustomerWeeks row for This Week's
                                             txtAssignDate, except CustomerID 1277
  qryContractReportSearchHolding_Update*Alarm per contract payroll company: WC or GL date before today, or a
                                             missing WC / GL / sales-contract link -> <co>Alarm, AnyAlarm
  qryContractReportSearchHolding_UpdateSalesman / _UpdateContractSalesman   "First Last" from tblPullDownSalesman

The alarm queries hard-code the office payroll company IDs; they are kept exactly, including HSG and T&R
both testing CustContractWith_PayrollCoID = 5 (the office's own query text)."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m

# (alarm column, CustContractWith_PayrollCoID, field suffix) - qryContractReportSearchHolding_Update<co>Alarm
ALARMS = [("AMPAlarm", 11, "AMP"), ("GSAlarm", 3, ""), ("HSGAlarm", 5, "HSG"), ("IPGAlarm", 4, "IPG"),
          ("ISGAlarm", 8, "ISG"), ("MLSAlarm", 1, "MLS"), ("T_RAlarm", 5, "T_R")]
SUFFIXES = ["", "AMP", "HSG", "IPG", "ISG", "MLS", "T_R"]
EXCLUDED_CUSTOMER = 1277


def _d(v):
    if isinstance(v, datetime):
        return v.date()
    return v


def holding_rows(db: Session, week: date) -> list[dict]:
    sm = {s.PullDownSalesmanID: f"{s.PullDownSalesmanFName} {s.PullDownSalesmanLName}" for s in db.execute(select(m.PullDownSalesman)).scalars()}
    cos = {p.PullDownContractWith_PayrollCoID: p.PullDownContractWith_PayrollCoInitials
           for p in db.execute(select(m.PullDownContractWithPayrollCo)).scalars()}
    from .seed import access_week_year

    aw, ay = access_week_year(week)   # tblCustomerWeeks.WeekEndingDate = txtAssignDate (the week's AssignWeek / AssignYear)
    weeks = db.execute(select(m.CustomerWeek).where(m.CustomerWeek.AssignWeek == aw, m.CustomerWeek.AssignYear == ay)).scalars().all()
    today = date.today()
    out = []
    for cw in weeks:
        c = db.get(m.Customer, cw.CustomerID)
        if c is None or c.CustomerID == EXCLUDED_CUSTOMER:
            continue
        r = {"key": str(c.CustomerID), "CustomerID": c.CustomerID, "CustBusName": c.CustBusName, "WeekEndingDate": week,
             "ContractDate": _d(getattr(c, "ContractDate", None)), "ContractLocation": c.ContractLocation,
             "ContractOnFile": getattr(c, "ContractOnFile", None), "ContractReportNote": c.ContractReportNote,
             "ContractSalesmanID": c.ContractSalesmanID, "CustContractWith_PayrollCoID": c.CustContractWith_PayrollCoID,
             "ContractWith": cos.get(c.CustContractWith_PayrollCoID),
             "CustFaxNum": getattr(c, "CustFaxNum", None), "CustInsuranceNote": c.CustInsuranceNote, "CustomerFolder": c.CustomerFolder,
             "CustomerNote": getattr(c, "CustomerNote", None), "CustStatusID": getattr(c, "CustStatusID", None), "HunterID": c.HunterID,
             "Phone": getattr(c, "Phone", None), "SalesmanID": c.SalesmanID,
             "Salesman": sm.get(c.SalesmanID), "ContractSalesman": sm.get(c.ContractSalesmanID)}
        for sfx in SUFFIXES:
            r[f"WCxDate{sfx}"] = _d(getattr(c, f"WCxDate{sfx}", None))
            r[f"GLxDate{sfx}"] = _d(getattr(c, f"GLxDate{sfx}", None))
            for kind in ("SalesContract", "W9", "WCxDate", "GLxDate"):
                r[f"HLink{kind}{sfx}"] = getattr(c, f"HLink{kind}{sfx}", None)
        r["AnyAlarm"] = False
        for col, co_id, sfx in ALARMS:
            hit = r["CustContractWith_PayrollCoID"] == co_id and (
                (r[f"WCxDate{sfx}"] is not None and r[f"WCxDate{sfx}"] < today) or
                (r[f"GLxDate{sfx}"] is not None and r[f"GLxDate{sfx}"] < today) or
                r[f"HLinkWCxDate{sfx}"] is None or r[f"HLinkGLxDate{sfx}"] is None or r[f"HLinkSalesContract{sfx}"] is None)
            r[col] = bool(hit)
            r["AnyAlarm"] = r["AnyAlarm"] or bool(hit)
        out.append(r)
    return out


def contract_field(initials: str | None) -> str:
    """cmdAction_Click: GS -> HLinkSalesContract, T&R -> HLinkSalesContractT_R, else HLinkSalesContract<initials>."""
    if initials == "GS":
        return "HLinkSalesContract"
    if initials == "T&R":
        return "HLinkSalesContractT_R"
    return f"HLinkSalesContract{initials or ''}"
