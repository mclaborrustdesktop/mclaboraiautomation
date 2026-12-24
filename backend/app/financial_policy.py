"""Financial-field policy of the shared password (round 59). One reviewable list, enforced on every response.

Authorization to see an employee, an assignment or a customer is NOT authorization to see what the company pays, bills or earns. For the SHARED password (no individual identity) on real data
the fields below are withheld - the key stays, the value is null (never a zero, so a report cannot be mistaken for a real figure) - unless the owner sets SHARED_FINANCIALS=true. People with an
individual identity keep the existing rule (the `financials.view` feature).

The list is explicit (column names of the approved schema + the names the API gives derived values), not a fuzzy pattern, so Ray can read exactly what is withheld; the substring list only
catches the names of the same families (e.g. Revenue01..Revenue16, WeekInvoices01.., WccRate2015..). A new field is operational until it is added here; the regression test
`test_financial_policy_covers_every_money_column` fails when a money-looking column of the schema is neither listed nor explicitly declared operational.
"""
from __future__ import annotations

import json
import re

# exact names, lower case, underscores removed (the matcher also removes them from the key it tests)
EXACT = {
    # compensation rates and payroll (what the company pays the employee)
    "payrate", "otpayrate", "travelrate", "expensepayrate", "basesalary", "emgrosspayroll", "grosspayroll", "gradechange", "payrolladjustmentamount", "payrolladjustmentnote",
    "payrolladjustmentofficenote", "payrollchecknote", "employeeadvanceamount", "payrolladjustment",
    # billing rates and multipliers (what the customer is charged)
    "billrate", "billrateot", "billrateotmultiplier", "expensebillrate", "billrates", "customerweekbillrateotmultiplier", "ratejob", "laborrateato", "laborratebfrom", "laborratebto",
    "laborrateafrom", "arateqty", "brateqty", "crateqty", "shiftdifferential",
    "payratetobillratemultiplierx1", "payratetobillratemultiplierx2", "payratetobillratemultiplierx3", "customerweekpayratetobillratemultiplierx1", "customerweekpayratetobillratemultiplierx2",
    "customerweekpayratetobillratemultiplierx3",
    # invoices, revenue, margin, profit
    "invoiceamount", "invoicetotal", "invoiceadjustment", "invoiceadjustmentnote", "openbalance", "totalbyjobinvoice", "revenueperyear", "creditlimit", "ppeloanamount", "totaldollars",
    "invoice", "invoices", "invoicethisweek", "totalinvoice", "payroll", "payrollthisweek", "totalpayroll", "margin", "marginhistory", "marginthisweek", "calcprofitmargin", "companyprofitmargin",
    "trackmargin", "trackmargincostperhr", "totalwcctrackingprofit", "wcctrackingprofit", "wcccodeprofit", "contractamount", "contractbalanceowed", "contracttotalpayments",
    # referral money
    "accumulatedreferral", "agencyreferralrateperhr", "employeereferralrateperhr", "totalreferralcostpaidtoagent", "emreferralrateperhrxworkhourspaidtoreferreremployeenotax",
    # company expenses per hour, benefits, insurance and workers' compensation cost
    "wcccoexpperdiemperhr", "coexptravelperhrxworkhourspaidtoemployeenotax", "costperhrwithohwcccode", "costperhrwithohwcctracking", "totalbenperhr", "totalbenandreferralperhr",
    "totalbencostsperweek", "totalreferralandbencostperweek", "totalpayrollwcccode", "totalpayrollwcctracking", "employeehealthinsurancecost", "employeehealthinsurancecostemployee",
    "costfamily", "costindividual", "costindividualandchild", "costindividualandspouse", "wccstaterate", "wccmlscost", "wccrate", "wccratecode", "wccratetracking", "wccratetype2",
    # round 65: values the grid DERIVES from the pay rate (found by changing the money inputs of Tracking.recompute and listing every column that moved - tests/test_round65_financial_derived.py).
    # SickTime = (PayRate x WccTracking + benefits + 1) / sick-rate hours, shown with a $ format; WccCode / WccTracking = the OH multipliers applied to the pay rate (the workers'-comp / overhead cost);
    # WccCode_WccTracking = the profit difference between the two; cpm = WccTrackingProfit / InvoiceAmount, the "CPM" in the totals box.
    "sicktime", "wcccode", "wcctracking", "wcccodewcctracking", "cpm",
    # round 67: the grid's "Y" markers derived from the two billing columns above (RateJob, ShiftDifferential)
    "ratejobtext", "shiftdifferentialtext",
    # round 69: the QuickBooks open balance shown as "Total Owed" in the This Week header (blank today only because the QB table is not loaded)
    "totalowed",
}
# families: any key that CONTAINS one of these (after lower-casing and removing underscores)
SUBSTRINGS = ("insurancepolicycost", "revenue", "weekinvoices", "weekmargin", "coexp", "wccrate20", "payrolladjustment", "emgrosspayroll", "perhrwith", "referralrate")
# keys that look like money but are operational (checked by name, case-insensitive, underscores removed): the company / flag / hours / identifier fields
OPERATIONAL = {"payrollcoonsiteid", "payrollcoinitials", "payrollcocolor", "payrollcofore", "payrollcoonsite", "payrollcoonsitecolorid", "payrollco", "payrollconame", "payrollcompanies",
               "payrollcos", "payrollinitials", "payrollonsite", "payrollinfosent", "payrollchangecolor", "pulldownpayrollcoonsitename", "referralagency", "referralagencyid", "invoicenote",
               "invoicesent", "invoicenum", "invoiceyear", "invoicesenttake", "readytoinvoice", "sendtimesheetswithinvoice", "contractdate", "contractonfile", "contractlocation", "contractwith",
               "contractproblems", "contractsalesman", "contractsalesmanid", "contractsalesmanfullname", "contractreportnote", "accumulatedreferralemployeeid", "accumulatedreferralemployeename",
               "accumulatedreferralstartdate", "overtimehours", "overtimehourstodate", "totalhours", "totalhourstodate", "sickhoursbalance", "sickhoursbalancepy", "wccrateactive", "wccratehide",
               "wccrateidcode", "wccrateidtracking", "wccrateholdingid", "wcccontractwithpayrollco", "wcccontractwithpayrollcoid", "custinsurancenote", "total", "totals", "history",
               "totalbyjobinvoice"}   # round 71: chkTotalByJobInvoice is a yes/no invoice layout setting, not an amount

_TOKEN = re.compile(r"[^a-z0-9]")


def _norm(key: str) -> str:
    return _TOKEN.sub("", str(key).lower())


def is_financial_key(key: str) -> bool:
    n = _norm(key)
    if n in OPERATIONAL:
        return False
    return n in EXACT or any(s in n for s in SUBSTRINGS)


def strip(obj, counter: list | None = None):
    """Return `obj` with the value of every financial key set to null (recursively; lists keep their length and shape)."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if is_financial_key(k) and v is not None:
                out[k] = None
                if counter is not None:
                    counter[0] += 1
            else:
                out[k] = strip(v, counter) if isinstance(v, (dict, list)) else v
        return out
    if isinstance(obj, list):
        return [strip(x, counter) if isinstance(x, (dict, list)) else x for x in obj]
    return obj


def strip_json_bytes(body: bytes) -> bytes:
    """Fast path: bodies without a non-null value under a financial-looking key are returned untouched (no parse)."""
    if not _MAYBE.search(body):
        return body
    try:
        data = json.loads(body)
    except ValueError:
        return body
    return json.dumps(strip(data), separators=(",", ":"), default=str).encode("utf-8")


# bodies that cannot contain a financial value are returned untouched: a quoted key containing one of these fragments followed by a value that is not null
_FRAGMENTS = ("payrate", "pay_rate", "bill_rate", "billrate", "margin", "invoice", "revenue", "salary", "gross", "profit", "referral", "coexp", "wccrate", "wccstaterate", "wccmlscost", "payroll",
              "cost", "dollars", "adjust", "advance", "labor", "ratejob", "rate_job", "qty", "credit", "openbalance", "ppeloan", "contractamount", "contractbalance", "contracttotal", "benper", "perhr",
              "gradechange", "travelrate", "shiftdiff", "checknote", "sicktime", "sick_time", "wcccode", "wcctracking", "wcc_code", "wcc_tracking", "cpm")
_MAYBE = re.compile(rb'"[A-Za-z0-9_.]*(?i:' + "|".join(re.escape(f) for f in _FRAGMENTS).encode() + rb')[A-Za-z0-9_.]*"\s*:\s*(?!null)')

# export headers (display labels such as "Pay Rate", "Bill Rate OT", "Invoice Amount", "Margin %"): a column with one of these words is dropped from an Export View of the shared password
_HEADER = re.compile(r"(pay\s*rate|bill\s*rate|\bot\s*pay|\bgross\b|salary|margin|profit|revenue|invoice\s*(amount|total)|referral\s*(rate|cost)|\bpayroll\s*(amount|adjust|total|check)|adjustment\s*amount|"
                     r"\bco\s*exp|health\s*ins\w*\s*cost|\btotal\s*\$|\bcost\b|advance\s*amount|\bbase\s*sal|wcc\s*rate)", re.I)


def is_financial_header(label: str | None) -> bool:
    return bool(label) and bool(_HEADER.search(str(label)))
