"""Round 66: what the website's customer screens show as "Contract: On file".

tblCustomer.ContractOnFile is a flag that the office never maintained (false for every customer of the mirror), while 5,092 customers carry a contract date and many carry a contract
file link (This Week reads those, so it is right). The customer screens now say "On file" when the flag is set OR a contract date exists OR a contract file link exists. Display only:
no data changes, and the Access Contracts check on This Week keeps reading the flag itself (tblCustomer.ContractOnFile), like Access.
"""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy import inspect

from . import models as m


@lru_cache(maxsize=1)
def _link_columns() -> tuple[str, ...]:
    return tuple(c.key for c in inspect(m.Customer).mapper.column_attrs if c.key.startswith("HLinkSalesContract"))


def contract_on_file_display(c) -> bool:
    if getattr(c, "ContractOnFile", None):
        return True
    if getattr(c, "ContractDate", None) is not None:
        return True
    return any(isinstance(v, str) and v.strip() for v in (getattr(c, k, None) for k in _link_columns()))
