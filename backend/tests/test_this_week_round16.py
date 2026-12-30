"""Round 16: the six remaining This Week imports (app/routers/tracking_imports.py). The office field catalogues
(tbl<X>Fields) are not in the demo, so each test adds test-only catalogue rows shaped like the office table and removes
everything it created (the test database is shared)."""
import base64

from sqlalchemy.orm import Session

from app import models as m
from app.config import settings
from app.xlsx_writer import workbook

A = "/api/tracking/imports"
EMP = {"First Name": "EmFirstName", "MI": "EmMiddle", "Last Name": "EmLastName", "Cell #": "EmMobilePhone", "City": "ImportCity", "State": "ImportState",
       "Pay": "BaseSalary", "Trade": "ImportTrade", "Qualification": "ImportQualification", "Email": "EmEmail", "Employee Status": "ImportEmployeeStatus",
       "How Referred": "ImportHowReferred", "Other Desc/Employee": "ImportOtherDescEmployee"}
ADDR = {"EmployeeID": "EmployeeID", "First Name": "EmFirstName", "MI": "EmMiddle", "Last Name": "EmLastName", "Street": "EmStreet", "City": "ImportCity",
        "State": "ImportState", "Zip": "EmZip", "Lic Number": "LicenseNumber"}
CUST = {"Company Name": "CustBusName", "Mailing Address": "MailStreet", "Mailing City": "ImportMailingAddressCity", "Mailing State": "ImportMailingAddressState",
        "Mailing Zip Code": "MailZip", "Web Site Address": "CustWebSiteHLink", "Fax Number Combined": "CustFaxNum", "Phone Number Combined": "Phone",
        "Revenue/Yr": "RevenuePerYear", "Employee Size": "EmployeeSize", "Import Note": "ImportNote"}
C1 = {**CUST, "Email Address 1": "CustomerContactEmail1", "Executive Last Name 2": "CustomerContactLName2", "Executive First Name 2": "CustomerContactFName2",
      "Email Address 2": "CustomerContactEmail2"}
C2 = {**C1, "CustomerID": "CustomerID", "Executive Last Name 1": "CustomerContactLName1", "Executive First Name 1": "CustomerContactFName1"}
C3 = {**CUST, "CustomerID": "CustomerID", "Customer Description": "CustomerDescription", "PPE Loan Amount": "PPELoanAmount", "Jobs Saved": "JobsSaved",
      "Industry": "Industry", **{f"{t} {p}": f"CustomerContact{f}{n}" for n, t in ((1, "Key Principle"), (2, "Info"), (3, "B2B"))
                                 for p, f in (("Last Name", "LName"), ("First Name", "FName"), ("Email", "Email"))}}
CN = {**{k: v for k, v in C3.items() if k != "CustomerID"}, "Customer Type": "ImportCustomerType", "Permit Date": "PermitDate", "Permit Street": "PermitStreet",
      "Permit City": "ImportPermitCity", "Permit State": "ImportPermitState", "Permit Fee": "PermitFee", "Permit Value": "PermitValue",
      "Company LinkedIn Profile": "CustomerLinkedInProfile", "License Number": "CustomerLicenseNumber", "License Issue Date": "CustomerLicenseIssueDate",
      "License Expire Date": "CustomerLicenseExpDate", **{f"{t} {p}": f"CustomerContact{f}{n}" for n, t in ((1, "Key Principle"), (2, "Info"), (3, "B2B"))
                                                          for p, f in (("Cell", "Cell"), ("LinkedIn Profile", "LinkedInProfile"), ("Notes", "Notes"))}}
CATS = {"employees": (m.EmployeeImportField, "EmployeeImportFieldID", EMP, ("EmFirstName", "EmLastName", "ImportEmployeeStatus")),
        "new-addresses": (m.EmployeeImportNewAddressesField, "EmployeeImportNewAddressesFieldID", ADDR, ("EmployeeID", "EmStreet")),
        "customers": (m.CustomerImportField, "CustomerImportFieldID", C1, ("CustBusName", "Phone")),
        "customers-2c": (m.CustomerImport2CField, "CustomerImport2CFieldID", C2, ("CustBusName",)),
        "customers-3c": (m.CustomerImport3CField, "CustomerImport3CFieldID", C3, ("CustBusName",)),
        "customers-3cnew": (m.CustomerImport3CNewField, "CustomerImport3CNewFieldID", CN, ("CustBusName",))}


def _catalogue(engine, kind):
    model, pk, mapping, required = CATS[kind]
    with Session(engine) as s:
        s.query(model).delete()
        s.add_all([model(**{pk: i}, DatabaseFieldDescription=hdr, DatabaseFieldSort=i, DefaultImportField=hdr, MatchField=True, FieldName=fld,
                         ControlName="txt" + fld, ControlRequired=fld in required, ControlHidden=False) for i, (hdr, fld) in enumerate(mapping.items(), 1)])
        s.commit()


def _drop_catalogue(engine, kind):
    with Session(engine) as s:
        s.query(CATS[kind][0]).delete()
        s.commit()


def _run(client, H, kind, headers, data, params=None, hold=None, next_id=1):
    r = client.post(f"{A}/{kind}/read", headers=H, json={"filename": "t.xlsx", "data_b64": base64.b64encode(workbook("Sheet1", headers, data)).decode()}).json()
    a = client.post(f"{A}/{kind}/analyze", headers=H, json={"rows": r["rows"], "match": r["match"], "hold": hold or [], "next_id": next_id}).json()
    return r, a


def _check(client, H, kind, rows, params=None):
    c = client.post(f"{A}/{kind}/check", headers=H, json={"hold": rows, "params": params or {}}).json()
    pk = next(k for k in rows[0] if k.endswith("ID") and k.replace("ID", "") in ("EmployeeImport", "EmployeeImportNewAddresses", "CustomerImport",
                                                                              "CustomerImport2C", "CustomerImport3C", "CustomerImport3CNew"))
    for h in rows:
        h["ImportStatus"] = c["status"][str(h[pk])]
    return c


def _state(engine):
    with Session(engine) as s:
        sc = s.query(m.PullDownStateCity).join(m.PullDownState).filter(m.PullDownStateCity.City != "<UNKNOWN>").first()
        return sc.PullDownStateCityID, sc.City, sc.state.PullDownState, sc.StateID


def test_all_six_imports_empty_catalogue_and_helpers(client, admin_headers):
    from app.routers.tracking_imports import clean_phone, full_address
    for kind in CATS:
        meta = client.get(f"{A}/{kind}/meta", headers=admin_headers).json()
        assert meta["fields"] == [], kind                      # the office catalogue is not in the demo
        a = client.post(f"{A}/{kind}/analyze", headers=admin_headers, json={"rows": [{"x": 1}], "match": [{"ImportField": "x", "FieldID": None}]}).json()
        assert (a["title"], a["message"]) == ("Cannot Analyze", "Please match some Import Fields with Database Fields before attempting to Analyze.")
        assert client.post(f"{A}/{kind}/check", headers=admin_headers, json={"hold": []}).json()["message"] == "There is no import data to check."
        t = client.get(f"{A}/{kind}/template", headers=admin_headers)
        assert t.status_code == 200 and ".xlsx" in t.headers["content-disposition"]
    assert client.get(f"{A}/nothing/meta", headers=admin_headers).status_code == 404
    assert full_address(None, "1 Main St", "Boston", "MA", "02110") == "1 Main St, Boston, MA 02110"
    assert full_address(None, None, "Boston", "MA", "021101234") == "Boston, MA 02110-1234"
    assert full_address(None, None, "", "", None) == "," and full_address(None, None, None, None, None) is None   # the carried-over '' quirk
    assert clean_phone("+1 617-555-0199") == "(617) 555-0199" and clean_phone("555-0199") is None and clean_phone(None) is None


def test_imports_are_refused_where_writes_are_not_enabled(client, admin_headers, monkeypatch):
    """Production / staging read-only: the middleware answers 423 before any import code runs, for every step of every import."""
    monkeypatch.setattr(settings, "data_source", "staging")
    for kind in CATS:
        for step, body in (("read", {"filename": "x.xlsx", "data_b64": ""}), ("analyze", {"rows": [], "match": []}), ("check", {"hold": []}),
                           ("import", {"hold": [], "params": {}})):
            r = client.post(f"{A}/{kind}/{step}", headers=admin_headers, json=body)
            assert r.status_code == 423, (kind, step, r.status_code)
    assert client.post(f"{A}/state-city", headers=admin_headers, json={"state_id": 1, "city": "X", "create": True}).status_code == 423


def test_import_employees(client, admin_headers, engine):
    kind = "employees"
    _catalogue(engine, kind)
    scid, city, st, _ = _state(engine)
    with Session(engine) as s:
        trade = s.query(m.PullDownTrade).first().PullDownTrade
        status_ = s.query(m.PullDownEmployeeStatus).first().PullDownEmployeeStatus
        grade = s.query(m.PullDownGrade).first().PullDownGradeID
        existing = s.query(m.Employee).filter(m.Employee.EmMobilePhone.isnot(None)).first()
        ex_last, ex_phone = existing.EmLastName, existing.EmMobilePhone
        cities_before = s.query(m.PullDownStateCity).count()
    hdr = list(EMP)
    data = [["Zed", "Q", "Importone", "617.555.0171", city, st, 21.5, trade, "No Such Qual", "ZED@X.COM", status_, "Other", "a friend"],
            ["Yan", None, "Importtwo", "bad phone", "Newtown Roundsixteen", st, None, None, None, None, status_, "Indeed", "ignored"],
            ["Zed", "Q", "Importone", None, None, None, None, None, None, None, None, None, None],
            [None, None, "NoFirstName", None, None, None, None, None, None, None, None, None, None]]
    r, a = _run(client, admin_headers, kind, hdr, data)
    assert [x["FieldID"] for x in r["match"]] == list(range(1, 14)) and a["ok"] and a["message"] == "The records from the data file have been analyzed."
    rows = a["rows"]
    assert len(rows) == 3 and a["next_id"] == 5                                 # the blank first name is deleted; the AutoNumber keeps counting
    one, two, three = rows
    assert (one["EmStateCityID"], one["EmCity"], one["EmState"], one["EmMailStateCityID"]) == (scid, city, st, scid)
    assert one["EmAddress"] == f"{city}, {st}" and one["EmMobilePhone"] == "(617) 555-0171" and one["EmEmail"] == "zed@x.com"
    assert one["EmTradeID"] is not None and one["EmQualificationID"] is None and (one["EmHowReferredID"], one["EmReferredBy"]) == (4, "a friend")
    assert two["EmMobilePhone"] is None and two["EmHowReferredID"] == 6 and two["EmReferredBy"] is None
    assert two["EmStateCityID"] is not None and two["EmCity"] == "Newtown Roundsixteen"      # Analyze added the new city to the master list
    assert three["EmAddress"] is None and three["EmMailAddress"] == f"Newtown Roundsixteen, {st}"   # strCity / strState carried over (the VBA quirk)
    with Session(engine) as s:
        assert s.query(m.PullDownStateCity).count() == cities_before + 1
    c = _check(client, admin_headers, kind, rows)
    assert one["ImportStatus"] == "Repeated import Employee Name (ID:3);"
    assert two["ImportStatus"] == "OK to import"
    assert three["ImportStatus"] == "Repeated import Employee Name (ID:1);" and c["message"].startswith("There are 2 import records")
    dup = dict(two, EmLastName=ex_last, EmMobilePhone=ex_phone, EmployeeImportID=9)
    assert client.post(f"{A}/{kind}/check", headers=admin_headers, json={"hold": [dup]}).json()["status"]["9"] == "Duplicate Last Name/Cell # in database;"
    solo = dict(one, EmployeeImportID=7)
    assert client.post(f"{A}/{kind}/check", headers=admin_headers, json={"hold": [solo]}).json()["status"]["7"] == "Missing Qualification (Database);"
    miss = dict(two, ImportEmployeeStatus=None, EmployeeImportID=8)
    assert client.post(f"{A}/{kind}/check", headers=admin_headers, json={"hold": [miss]}).json()["status"]["8"] == "Missing Employee Status;"
    bad = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows, "params": {}}).json()
    assert bad["title"] == "Import Failed" and bad["message"].startswith("There are 2 import records that have not been Checked")
    good = [dict(one, EmQualificationID=None, ImportQualification=None, ImportStatus="OK to import"), two]
    res = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": good, "params": {"cboEmGradeID": str(grade)}}).json()
    assert (res["title"], res["message"], res["employees"]) == ("Import", "The import was successful.", 2), res
    with Session(engine) as s:
        e1, e2 = [s.get(m.Employee, i) for i in res["ids"]]
        assert (e1.EmFirstName, e1.EmMiddle, e1.EmLastName, e1.EmMobilePhone, e1.EmCellCarrierID) == ("Zed", "Q", "Importone", "(617) 555-0171", 17)
        assert e1.EmMobilePhoneUserName == e1.EmEntryUserName and e1.EmMobilePhoneTimestamp == e1.EmEntryTimestamp and e1.EmGradeID == grade
        assert float(e1.BaseSalary) == 21.5 and e1.EmStateCityID == scid and e1.EmAddress == f"{city}, {st}" and e1.EmHowReferredID == 4
        assert (e2.EmMobilePhone, e2.EmCellCarrierID, e2.EmMobilePhoneUserName, e2.TextMsgAddress) == (None, None, None, None)
        assert s.query(m.EmployeeBRow).filter_by(EmployeeID=e1.EmployeeID, EmployeeBCreate=True).count() == 1
        c1 = s.query(m.EmployeeContact).filter_by(EmployeeID=e1.EmployeeID).one()
        assert (c1.EmployeeContactTitleID, c1.EmployeeContactFName, c1.EmployeeContactCell, c1.EmployeeContactCellCarrierID) == (0, "Zed", "(617) 555-0171", 17)
        assert c1.EmployeeContactTextMsgAddress == e1.TextMsgAddress
        for e in (e1, e2):                                                         # put the shared database back
            s.query(m.EmployeeContact).filter_by(EmployeeID=e.EmployeeID).delete()
            s.query(m.EmployeeBRow).filter_by(EmployeeID=e.EmployeeID).delete()
            s.delete(e)
        s.query(m.PullDownStateCity).filter_by(City="Newtown Roundsixteen").delete()
        s.commit()
    _drop_catalogue(engine, kind)


def test_import_employee_new_addresses(client, admin_headers, engine):
    kind = "new-addresses"
    _catalogue(engine, kind)
    scid, city, st, sid = _state(engine)
    with Session(engine) as s:
        e = s.query(m.Employee).order_by(m.Employee.EmployeeID.desc()).first()
        eid = e.EmployeeID
        keep = {k: getattr(e, k) for k in ("EmStreet", "EmStateCityID", "EmCity", "EmState", "EmZip", "EmAddress", "EmMailStreet", "EmMailStateCityID",
                                            "EmMailCity", "EmMailState", "EmMailZip", "EmMailAddress")}
    data = [[eid, "A", None, "B", "9 Import Way", city, st, "021101234", "LIC-1"], [99999999, "N", None, "O", "1 Nowhere", "Nocity", "ZZ", "00000", None],
            [None, "No", None, "Id", "x", city, st, "1", None]]
    r, a = _run(client, admin_headers, kind, list(ADDR), data)
    rows = a["rows"]
    assert a["ok"] and len(rows) == 2 and rows[0]["EmployeeID"] == eid and rows[0]["EmStateCityID"] == scid
    assert rows[0]["EmAddress"] == f"9 Import Way, {city}, {st} 02110-1234" and rows[1]["EmState"] is None and rows[1]["EmAddress"] == "1 Nowhere, 00000"
    c = _check(client, admin_headers, kind, rows)
    assert [h["ImportStatus"] for h in rows] == ["OK to import", "Missing State (Database);"] and c["message"].startswith("There are 1 import records")
    res = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": [rows[0], dict(rows[1], ImportStatus="OK to import")], "params": {}}).json()
    assert (res["message"], res["employees"]) == ("The address updates were successful.", 1)   # the unknown EmployeeID is skipped by the join
    sc = client.post(f"{A}/state-city", headers=admin_headers, json={"state_id": sid, "city": city.upper()}).json()
    assert sc["id"] == scid and client.post(f"{A}/state-city", headers=admin_headers, json={"state_id": sid, "city": "Not A City Xyz"}).json()["id"] is None
    lists = client.get(f"{A}/city-state/lists", headers=admin_headers).json()
    assert any(x["id"] == scid and x["active"] in ("Active", "Inactive") for x in lists["cities"]) and lists["states"]
    with Session(engine) as s:
        e = s.get(m.Employee, eid)
        assert (e.EmStreet, e.EmStateCityID, e.EmCity, e.EmState, e.EmZip) == ("9 Import Way", scid, city, st, "021101234")
        assert (e.EmMailStreet, e.EmMailStateCityID, e.EmMailCity, e.EmMailZip, e.EmMailAddress) == ("9 Import Way", scid, city, "021101234", e.EmAddress)
        for k, v in keep.items():
            setattr(e, k, v)
        s.commit()
    _drop_catalogue(engine, kind)


def _cleanup_customers(engine, ids):
    with Session(engine) as s:
        for cid in ids:
            s.query(m.CustomerContact).filter_by(CustomerID=cid).delete()
            s.query(m.CustomerPermit).filter_by(CustomerID=cid).delete()
            c = s.get(m.Customer, cid)
            if c is not None:
                s.delete(c)
        s.commit()


def _params(engine):
    with Session(engine) as s:
        return {"cboWhereCustomerFoundID": "3", "cboHunterID": str(s.query(m.PullDownSalesman).first().PullDownSalesmanID),
                "cboCustStatusID": str(s.query(m.PullDownCustStatus).first().PulldownCustStatusID), "cboCustomerUserFlag1": "R16"}


def test_import_customers(client, admin_headers, engine):
    kind = "customers"
    _catalogue(engine, kind)
    scid, city, st, _ = _state(engine)
    hdr = list(C1)
    row = {"Company Name": "Round16 Imports LLC", "Mailing Address": "5 Dock St", "Mailing City": city, "Mailing State": st, "Mailing Zip Code": "02110",
           "Web Site Address": "NO WEB SITE", "Fax Number Combined": "6175550172", "Phone Number Combined": "(617) 555-0173", "Revenue/Yr": 1250000,
           "Employee Size": "10-19", "Import Note": "from a list", "Email Address 1": "INFO@R16.COM", "Executive Last Name 2": "Stone",
           "Executive First Name 2": None, "Email Address 2": "B2B@R16.COM"}
    same = dict(row, **{"Company Name": "Round16 Same Emails", "Phone Number Combined": "6175550174", "Email Address 2": "info@r16.com"})
    r, a = _run(client, admin_headers, kind, hdr, [[row[h] for h in hdr], [same[h] for h in hdr]])
    rows = a["rows"]
    one = rows[0]
    assert a["ok"] and (one["MailStateCityID"], one["StateCityID"], one["City"], one["Street"], one["Zip"]) == (scid, scid, city, "5 Dock St", "02110")
    assert one["MailAddress"] == one["Address"] == f"5 Dock St, {city}, {st} 02110" and one["CustWebSiteHLink"] == "No Web Site"
    assert (one["CustFaxNum"], one["Phone"], one["CustomerContactEmail1"], one["RevenuePerYear"]) == ("(617) 555-0172", "(617) 555-0173", "info@r16.com", 1250000)
    _check(client, admin_headers, kind, rows)
    assert [h["ImportStatus"] for h in rows] == ["OK to import", "The same Email address may only have one of these titles: B2B, Info;"]
    no_where = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows[:1], "params": {}}).json()
    assert (no_where["title"], no_where["message"]) == ("Missing Information", "Please select a value for Where Found.")
    res = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows[:1], "params": _params(engine)}).json()
    assert res["ok"] and (res["new_customers"], res["contacts"]) == (1, 2), res
    cid = res["ids"][0]
    try:
        with Session(engine) as s:
            c = s.get(m.Customer, cid)
            assert (c.CustBusName, c.MailStreet, c.MailStateCityID, c.City, c.Address, c.WhereCustomerFoundID, c.LegalStatusID) == (
                "Round16 Imports LLC", "5 Dock St", scid, city, one["Address"], 3, 1)
            assert c.BillRateOTMultiplier == 1.5 and c.CustomerUserFlag1 == "R16" and c.ImportNote == "from a list" and c.HunterID is not None
            assert c.InternetSalesReadyID == 10 and c.InternetSalesReadyUserName == c.CustEntryUserName and c.CustomerIsSetUp is False   # B2B (26) before Info (22)
            cc = s.query(m.CustomerContact).filter_by(CustomerID=cid).order_by(m.CustomerContact.CustomerContactSort).all()
            assert [(x.CustomerContactTitleID, x.CustomerContactFName, x.CustomerContactLName, x.CustomerContactEmail, x.CustomerContactSort) for x in cc] == [
                (22, "Info", None, "info@r16.com", 1), (26, "B2B", "Stone", "b2b@r16.com", 2)]
        again = _run(client, admin_headers, kind, hdr, [[row[h] for h in hdr]])[1]["rows"]
        _check(client, admin_headers, kind, again)
        assert again[0]["ImportStatus"] == "OK to import"          # the duplicate checks only see profile type 1 / 5 (the office column default)
        with Session(engine) as s:
            s.get(m.Customer, cid).CustomerProfileTypeID = 1
            s.commit()
        _check(client, admin_headers, kind, again)
        assert again[0]["ImportStatus"] == "Duplicate Customer Name in database; Same Customer Phone as Round16 Imports LLC in database;"
    finally:
        _cleanup_customers(engine, [cid])
        _drop_catalogue(engine, kind)


def test_import_customers_2c(client, admin_headers, engine, monkeypatch):
    monkeypatch.setattr(settings, "import_access_parity", True)   # isolated parity mode: as_access imports exactly as Access does
    kind = "customers-2c"
    _catalogue(engine, kind)
    scid, city, st, _ = _state(engine)
    with Session(engine) as s:
        ex = m.Customer(CustBusName="Round16 Existing Co", Phone="(617) 555-0180", CustWebSiteHLink="keep.me", CustomerProfileTypeID=1)
        s.add(ex)
        s.flush()
        s.add_all([m.CustomerContact(CustomerID=ex.CustomerID, CustomerContactFName="Pat", CustomerContactLName="Old", CustomerContactEmail="pat@old.com",
                                     CustomerContactTitleID=22, CustomerContactSort=1),
                   m.CustomerContact(CustomerID=ex.CustomerID, CustomerContactFName="Mo", CustomerContactLName="Dup", CustomerContactEmail="dup@old.com",
                                     CustomerContactTitleID=8, CustomerContactSort=2)])
        s.commit()
        exid = ex.CustomerID
        pat = s.query(m.CustomerContact).filter_by(CustomerID=exid, CustomerContactFName="Pat").one().CustomerContactID
    hdr = list(C2)

    def line(**kw):
        base = dict.fromkeys(hdr)
        base.update(kw)
        return [base[h] for h in hdr]

    data = [line(**{"CustomerID": exid, "Company Name": "Round16 Existing Co", "Mailing Address": "7 New Rd", "Mailing City": city, "Mailing State": st,
                    "Executive First Name 1": "pat", "Executive Last Name 1": "old", "Email Address 1": "PAT@NEW.COM",
                    "Executive First Name 2": "New", "Executive Last Name 2": "Person", "Email Address 2": "dup@old.com"}),
            line(**{"Company Name": "Round16 Brand New 2C", "Phone Number Combined": "617-555-0181", "Executive First Name 1": "Ann", "Email Address 1": "ann@new.com",
                    "Email Address 2": "nofirst@new.com"})]
    r, a = _run(client, admin_headers, kind, hdr, data)
    rows = a["rows"]
    assert a["ok"] and rows[0]["CustomerContactID1"] == pat and rows[1]["CustomerID"] is None
    assert rows[0]["CustomerContactID2"] is not None          # contact 2 matched the existing contact with the same e-mail (the fourth rule)
    _check(client, admin_headers, kind, rows)
    assert rows[0]["ImportStatus"] == "OK to import"
    rows[0]["CustomerContactID2"] = None                       # treated as a new contact: its e-mail is already on a Manpower contact
    _check(client, admin_headers, kind, rows)
    assert rows[0]["ImportStatus"] == "There is already a duplicate of Contact Email 2 in the database with a title of: Manpower, B2B, or Info;"
    assert rows[1]["ImportStatus"] == "OK to import"
    rows[0]["CustomerContactEmail2"] = "fresh@new.com"
    _check(client, admin_headers, kind, rows)
    assert rows[0]["ImportStatus"] == "OK to import"
    no_where = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows, "params": {}}).json()
    assert no_where["message"] == "Please select a value for Where Found (used only for new customers)."
    guard = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows, "params": _params(engine)}).json()
    assert guard["guard"] and guard["title"] == "Import Safety Check" and "Street address does not match" in guard["findings"][0]   # website-only check
    res = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows, "params": _params(engine), "as_access": True}).json()
    assert res["ok"] and res["new_customers"] == 1 and res["contacts"] == 2, res        # existing: contact 2 (26); new: contact 1 (22) - contact 2 has no first name
    new = res["ids"][0]
    try:
        with Session(engine) as s:
            c = s.get(m.Customer, exid)
            assert (c.MailStreet, c.Street, c.StateCityID, c.CustWebSiteHLink, c.Phone, c.CustomerUserFlag1) == ("7 New Rd", "7 New Rd", scid, None, None, "R16")   # Nulls overwrite
            p = s.get(m.CustomerContact, pat)
            assert (p.CustomerContactFName, p.CustomerContactLName, p.CustomerContactEmail) == ("pat", "old", "pat@new.com")
            added = s.query(m.CustomerContact).filter_by(CustomerID=exid, CustomerContactEmail="fresh@new.com").one()
            assert (added.CustomerContactTitleID, added.CustomerContactSort, added.CustomerContactFName) == (26, 3, "New")
            nc = s.query(m.CustomerContact).filter_by(CustomerID=new).all()
            assert [(x.CustomerContactTitleID, x.CustomerContactEmail, x.CustomerContactSort) for x in nc] == [(22, "ann@new.com", 1)]
            assert s.get(m.Customer, new).WhereCustomerFoundID == 3 and s.get(m.Customer, exid).WhereCustomerFoundID is None
    finally:
        _cleanup_customers(engine, [exid, new])
        _drop_catalogue(engine, kind)


def test_import_customers_3c(client, admin_headers, engine, monkeypatch):
    monkeypatch.setattr(settings, "import_access_parity", True)   # isolated parity mode: as_access imports exactly as Access does
    kind = "customers-3c"
    _catalogue(engine, kind)
    with Session(engine) as s:
        twins = [m.Customer(CustBusName="Round16 Twin Co", CustomerProfileTypeID=p, Industry="keep", PPELoanAmount=5) for p in (1, 5)]
        other = m.Customer(CustBusName="Round16 Twin Co", CustomerProfileTypeID=2)          # not profile 1 / 5: not matched
        s.add_all(twins + [other])
        s.flush()
        s.add(m.CustomerContact(CustomerID=twins[0].CustomerID, CustomerContactFName="Kim", CustomerContactLName="Key", CustomerContactEmail="kim@twin.com",
                                CustomerContactTitleID=34, CustomerContactSort=4))
        s.commit()
        t1, t2, oth = twins[0].CustomerID, twins[1].CustomerID, other.CustomerID
        kim = s.query(m.CustomerContact).filter_by(CustomerID=t1).one().CustomerContactID
    hdr = list(C3)

    def line(**kw):
        base = dict.fromkeys(hdr)
        base.update(kw)
        return [base[h] for h in hdr]

    data = [line(**{"Company Name": "round16 twin co", "Key Principle First Name": "Kim", "Key Principle Last Name": "Key", "Key Principle Email": "kim@new.com",
                    "Info Email": "info@twin.com", "Customer Description": "described", "PPE Loan Amount": 100, "Jobs Saved": 7}),
            line(**{"Company Name": "Round16 Fresh 3C", "Key Principle Email": "a@fresh.com", "Info Email": "A@FRESH.COM", "B2B Email": "b@fresh.com"})]
    r, a = _run(client, admin_headers, kind, hdr, data)
    rows = a["rows"]
    assert a["ok"] and (rows[0]["CustomerID"], rows[0]["CustomerContactID1"]) == (0, 0)
    assert [(x["CustomerID"], x["CustomerContactID1"], x["CustomerContactID2"]) for x in rows[0]["_multi"]] == [(t1, kim, None), (t2, None, None)]
    assert rows[1]["CustomerID"] is None and rows[1]["_multi"] == []
    _check(client, admin_headers, kind, rows)
    assert rows[0]["ImportStatus"] == "OK to import"
    assert rows[1]["ImportStatus"] == "The same Email address may only have one of these titles: Key Principle, B2B, Info;"
    rows[1]["CustomerContactEmail2"] = None
    _check(client, admin_headers, kind, rows)
    guard = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows, "params": _params(engine)}).json()
    assert guard["guard"] and guard["title"] == "Import Safety Check" and "Street address does not match" in guard["findings"][0]   # website-only check
    res = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows, "params": _params(engine), "as_access": True}).json()
    assert res["ok"] and res["new_customers"] == 1 and res["contacts"] == 5, res     # twins: Info x2 + Key Principle on the second twin; fresh: 34 + 26
    new = res["ids"][0]
    try:
        with Session(engine) as s:
            a1, a2 = s.get(m.Customer, t1), s.get(m.Customer, t2)
            assert (a1.CustomerDescription, a1.JobsSaved, a1.Industry, float(a1.PPELoanAmount)) == ("described", 7, "keep", 5.0)   # Nulls keep; PPE never updated
            assert a2.CustomerDescription == "described" and s.get(m.Customer, oth).CustomerDescription is None
            k = s.get(m.CustomerContact, kim)
            assert (k.CustomerContactEmail, k.CustomerContactFName) == ("kim@new.com", "Kim")
            got = sorted((x.CustomerID == t1, x.CustomerContactTitleID, x.CustomerContactEmail, x.CustomerContactSort)
                         for x in s.query(m.CustomerContact).filter(m.CustomerContact.CustomerID.in_((t1, t2)), m.CustomerContact.CustomerContactID != kim))
            assert got == [(False, 22, "info@twin.com", 2), (False, 34, "kim@new.com", 1), (True, 22, "info@twin.com", 5)]
            assert a1.InternetSalesReadyID == 1 and s.get(m.Customer, new).InternetSalesReadyID == 10       # Info -> 1; B2B (26) -> 10
            assert float(s.get(m.Customer, new).BillRateOTMultiplier) == 1.5
    finally:
        _cleanup_customers(engine, [t1, t2, oth, new])
        _drop_catalogue(engine, kind)


def test_import_customers_3c_new(client, admin_headers, engine, monkeypatch):
    monkeypatch.setattr(settings, "import_access_parity", True)   # isolated parity mode: as_access imports exactly as Access does
    kind = "customers-3cnew"
    _catalogue(engine, kind)
    scid, city, st, _ = _state(engine)
    with Session(engine) as s:
        ct = s.query(m.PullDownCustomerType).first()
        ctid, ctname = ct.PullDownCustomerTypeID, ct.PullDownCustomerType
        staff = s.query(m.OfficeStaff).filter(m.OfficeStaff.Initials.isnot(None)).first().Initials
    hdr = list(CN)

    def line(**kw):
        base = dict.fromkeys(hdr)
        base.update(kw)
        return [base[h] for h in hdr]

    data = [line(**{"Company Name": "Round16 Permit Co", "Customer Type": ctname.upper(), "Permit Date": "03/15/2026", "Permit Street": "8 Site Rd",
                    "Permit City": city, "Permit State": st, "Permit Fee": 150, "Permit Value": 20000, "Key Principle First Name": "Kay",
                    "Key Principle Last Name": "Pea", "Key Principle Cell": "617 555 0190", "Key Principle Notes": "met at show", "Info First Name": "Ian",
                    "B2B Email": "b2b@permit.com", "License Number": "CS-1", "License Issue Date": "2026-01-02", "Company LinkedIn Profile": "linkedin/x"}),
            line(**{"Company Name": "Round16 No Date Co", "Permit Street": "1 Missing Date"})]
    r, a = _run(client, admin_headers, kind, hdr, data)
    rows = a["rows"]
    one = rows[0]
    assert a["ok"] and (one["PermitStateCityID"], one["PermitCity"], one["CustomerTypeID"], one["CustomerContactCell1"]) == (scid, city, ctid, "(617) 555-0190")
    assert one["PermitDate"].startswith("2026-03-15") and one["Address"] == f"{city}, {st}"      # Address takes the carried-over permit city (the VBA quirk)
    _check(client, admin_headers, kind, rows)
    assert [h["ImportStatus"] for h in rows] == ["OK to import", "There must be a Permit Date if there is any other permit information;"]
    params = dict(_params(engine), cboCustEntryUserName=staff, cboCustomerUserFlag8="F8", cboCustomerTypeID="")
    guard = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows[:1] + [dict(rows[0], CustomerImport3CNewID=77)], "params": params}).json()
    assert guard["guard"] and guard["hard"] and len(guard["findings"]) == 2 and guard["findings"][1].startswith("Identical rows") and guard["rows"]["77"] and "Nothing was imported" in guard["message"]
    res = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows[:1], "params": params, "as_access": True}).json()
    assert res["ok"] and (res["new_customers"], res["contacts"], res["permits"]) == (1, 2, 1), res      # B2B has no first name -> not added
    cid = res["ids"][0]
    try:
        with Session(engine) as s:
            c = s.get(m.Customer, cid)
            assert (c.CustomerTypeID, c.CustEntryUserName, c.CustomerUserFlag8, c.CustomerLicenseNumber, c.CustomerLinkedInProfile) == (ctid, staff, "F8", "CS-1", "linkedin/x")
            assert c.CustomerLicenseIssueDate.year == 2026 and c.InternetSalesReadyID == 1                 # Info (22) before Key Principle (34)
            kp = s.query(m.CustomerContact).filter_by(CustomerID=cid, CustomerContactTitleID=34).one()
            assert (kp.CustomerContactCell, kp.CustomerContactCellCarrierID, kp.CustomerContactTextMsgAddress, kp.CustomerContactNotes, kp.CustomerContactSort) == (
                "(617) 555-0190", 17, "6175550190@textmagic.com", "met at show", 1)
            info = s.query(m.CustomerContact).filter_by(CustomerID=cid, CustomerContactTitleID=22).one()
            assert (info.CustomerContactFName, info.CustomerContactSort, info.CustomerContactTextMsgAddress) == ("Ian", 2, None)
            p = s.query(m.CustomerPermit).filter_by(CustomerID=cid).one()
            assert (p.CustomerPermitStreet, p.CustomerPermitStateCityID, p.CustomerPermitCity, float(p.CustomerPermitFee), float(p.CustomerPermitValue)) == (
                "8 Site Rd", scid, city, 150.0, 20000.0) and p.CustomerPermitDate.month == 3
    finally:
        _cleanup_customers(engine, [cid])
        _drop_catalogue(engine, kind)


def test_round17_templates_validation_and_quirks(client, admin_headers, engine, tmp_path, monkeypatch):
    """The office template folder, Request City Validation, and two Access behaviors that are kept exactly (documented as
    risks in docs/production/this-week-import-quirks.md)."""
    # a generated workbook unless the office's own template file is in the template folder
    t = client.get(f"{A}/customers/template", headers=admin_headers)
    assert t.headers["x-template-source"] == "generated"
    (tmp_path / "Customer Import Template.xlsx").write_bytes(b"office-file-bytes")
    monkeypatch.setenv("IMPORT_TEMPLATE_DIR", str(tmp_path))
    t = client.get(f"{A}/customers/template", headers=admin_headers)
    assert t.headers["x-template-source"] == "office" and t.content == b"office-file-bytes"
    assert client.get("/api/tracking/import-carriers/template", headers=admin_headers).headers["x-template-source"] == "generated"
    monkeypatch.delenv("IMPORT_TEMPLATE_DIR")
    # frmCityAndState: Valid columns and the validation request note
    scid, city, st, sid = _state(engine)
    lists = client.get(f"{A}/city-state/lists", headers=admin_headers).json()
    assert next(x for x in lists["cities"] if x["id"] == scid)["valid"] == "" and "valid" in lists["states"][0]
    r1 = client.post(f"{A}/city-state/request-validation", headers=admin_headers, json={"state_city_id": scid}).json()
    r2 = client.post(f"{A}/city-state/request-validation", headers=admin_headers, json={"state_city_id": scid}).json()
    assert r1["notes"].startswith("Request validation ") and r2["notes"] == f"{r1['notes']}; {r1['notes']}"
    with Session(engine) as s:
        s.get(m.PullDownStateCity, scid).PullDownStateCityNotes = None
        s.commit()
    # QUIRK (kept): Analyze appends - pressing it twice doubles the rows
    kind = "new-addresses"
    _catalogue(engine, kind)
    r, a = _run(client, admin_headers, kind, list(ADDR), [[1, "A", None, "B", "1 St", city, st, "02110", None]])
    a2 = client.post(f"{A}/{kind}/analyze", headers=admin_headers, json={"rows": r["rows"], "match": r["match"], "hold": a["rows"], "next_id": a["next_id"]}).json()
    assert [h["EmployeeImportNewAddressesID"] for h in a2["rows"]] == [1, 2]
    _drop_catalogue(engine, kind)
    # QUIRK (kept): 3 Contacts [NR] never adds an unknown permit city to the city list, so the permit stays without a city
    kind = "customers-3cnew"
    _catalogue(engine, kind)
    hdr = list(CN)
    row = dict.fromkeys(hdr)
    row.update({"Company Name": "Round17 Permit Quirk", "Permit City": "Unknown Permit Town", "Permit State": st, "Permit Date": "2026-02-02"})
    with Session(engine) as s:
        before = s.query(m.PullDownStateCity).count()
    _, a = _run(client, admin_headers, kind, hdr, [[row[h] for h in hdr]])
    with Session(engine) as s:
        assert s.query(m.PullDownStateCity).count() == before
    assert a["rows"][0]["PermitStateCityID"] is None and a["rows"][0]["PermitCity"] is None
    assert a["rows"][0]["Address"] == f"Unknown Permit Town, {st}"      # and the customer's street Address takes the permit city
    _drop_catalogue(engine, kind)


def test_round18_restricted_items_are_not_mapped_on_real_data(tmp_path):
    """Everything in the round-16 list is unavailable on real data until Ray approves it: the items that need separate
    authorization (I1, I7, I10, H9) AND the pending low-sensitivity ones (H1-H8, I2-I6, I8, I9, I11, J1, J2). In production
    shape none of them is mapped (no SQL can name them), none is in the required schema / sync spec, the imports that need
    them are refused, and the application still starts and builds its normal queries."""
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path
    code = """
import json
from sqlalchemy import select
from sqlalchemy.dialects import mssql
from app import models as m
from app.config import PENDING_FIELDS, PENDING_TABLES, UNAUTHORIZED_FIELDS, UNAUTHORIZED_TABLES
from app.database import Base
from app.routers import tracking_imports as ti
import app.main  # the application starts with every pending item unavailable
names = {"tblEmployee": m.Employee, "tblCustomer": m.Customer, "tblCustomerContacts": m.CustomerContact, "tblPullDownCustomerTypes": m.PullDownCustomerType,
         "tblPullDownStateCities": m.PullDownStateCity, "tblPullDownStates": m.PullDownState}
sql = "".join(str(select(c).compile(dialect=mssql.dialect())) for c in names.values())
both = {t: set(UNAUTHORIZED_FIELDS.get(t, ())) | set(PENDING_FIELDS.get(t, {})) for t in set(UNAUTHORIZED_FIELDS) | set(PENDING_FIELDS)}
mapped_tables = {t.name for t in Base.metadata.sorted_tables}
kinds = {}
for k, K in ti.KINDS.items():
    try:
        ti._kind(k); kinds[k] = "available"
    except Exception as e:
        kinds[k] = getattr(e, "status_code", str(e))
print(json.dumps({
    "in_sql": sorted(c for t, cs in both.items() if t in names for c in cs if f"[{c}]" in sql),
    "mapped_cols": sorted(c for t, cs in both.items() if t in names for c in cs if getattr(names[t], c, None) is not None),
    "mapped_tables": sorted((set(PENDING_TABLES) | set(UNAUTHORIZED_TABLES)) & mapped_tables),
    "employee_b_row": m.EmployeeBRow is None, "restricted_ok": ti.restricted_ok(), "kinds": kinds,
    "approved_still_mapped": all(getattr(m.Customer, c) is not None for c in ("CustBusName", "MailAddress", "HunterID", "CustomerIsSetUp", "CustomerProfileTypeID"))
        and m.EmployeeContact.EmployeeContactCellCarrierID is not None and m.EmployeeImportCarriersField is not None and m.CustomerImportUpdateField is not None}))
"""
    backend = Path(__file__).resolve().parents[1]
    env = {**os.environ, "DATA_SOURCE": "production", "PRODUCTION_DB_SERVER": "nonexistent-host.invalid", "PRODUCTION_DB_USER": "readonly_probe",
           "PRODUCTION_DB_PASSWORD": "s3cret-Pa55", "PRODUCTION_WRITES_ENABLED": "false", "PRODUCTION_DB_EXPECTED_SERVER_NAME": "NONEXISTENT-HOST",
           "JWT_SECRET": "a-real-secret-value", "ANTHROPIC_API_KEY": "", "WEB_AUTH_DATABASE_URL": f"sqlite:///{(tmp_path / 'auth.db').as_posix()}"}
    env.pop("DATABASE_URL", None)
    env["PYTHONPATH"] = str(backend)
    script = tmp_path / "probe.py"
    script.write_text(code)
    p = subprocess.run([sys.executable, str(script)], cwd=backend, env=env, capture_output=True, text=True, timeout=180)
    assert p.returncode == 0, p.stderr[-2000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["in_sql"] == [] and out["mapped_cols"] == [] and out["mapped_tables"] == [] and out["employee_b_row"] and out["restricted_ok"] is False
    assert out["kinds"] == {k: 403 for k in ("employees", "new-addresses", "customers", "customers-2c", "customers-3c", "customers-3cnew")}
    assert out["approved_still_mapped"]                                   # everything approved earlier keeps working
    from app.config import PENDING_FIELDS, PENDING_TABLES, UNAUTHORIZED_FIELDS
    req = json.loads((backend / "app" / "_data" / "required_schema.json").read_text(encoding="utf-8"))["tables"]
    spec_text = (backend.parent / "tools" / "local-sync" / "extra-columns.json").read_text(encoding="utf-8")       # two lanes (2026-12-30): the tables the screens do not read travel on the extra lane
    core_text = (backend.parent / "tools" / "access-export" / "approved-columns.json").read_text(encoding="utf-8")
    mirror_text = (backend.parent / "tools" / "prod-check" / "mirror_schema.json").read_text(encoding="utf-8")
    spec_text = core_text + spec_text                                     # what the office sends, on either lane
    assert "tblCustomerPermits" not in req and not set(PENDING_TABLES) & set(req)
    for src in (PENDING_FIELDS, UNAUTHORIZED_FIELDS):
        for t, cols in src.items():
            assert not set(cols) & set(req.get(t, {})), (t, set(cols) & set(req.get(t, {})))
    for t in PENDING_TABLES:
        assert f'"{t}"' in spec_text, t        # full mirror (owner's decision of 2026-12-29): the sync copies every table; still unmapped, so no screen reads them; before:                                 # the office sync never asks for them
    for col in ("EmployeeBCreate", "MailStateCityID"):                              # columns of core tables beyond the approved ones: part of the mirror, not sent until that table is widened
        assert col in mirror_text and col not in core_text
    assert "CustomerContactSort" in req["tblCustomerContacts"] and "CustomerContactSort" in spec_text   # round 71: item I9 approved (Co Contacts Sort)
    assert "tblEmployeeImportCarriersFields" in req and "CustomerIsSetUp" in req["tblCustomer"] and "EmployeeContactCellCarrierID" in req["tblEmployeeContacts"]


def test_round19_import_safety_check_is_a_hard_stop(client, admin_headers, engine):
    """Outside the isolated parity mode nothing can pass the Import Safety Check, not even a request that asks to."""
    kind = "customers-3c"
    _catalogue(engine, kind)
    hdr = list(C3)
    row = dict.fromkeys(hdr)
    row["Company Name"] = "Round19 Hard Stop Co"
    _, a = _run(client, admin_headers, kind, hdr, [[row[h] for h in hdr]])
    rows = a["rows"]
    assert rows[0]["Address"] == ","                                       # Access's address for a row with no city
    _check(client, admin_headers, kind, rows)
    for as_access in (False, True):
        r = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": rows, "params": _params(engine), "as_access": as_access}).json()
        assert r["guard"] and r["hard"] and not r["ok"]
        assert r["rows"] == {"1": ["Street address does not match the row's own city / state (it was carried over from another row or from the permit)"]}
    with Session(engine) as s:
        assert s.query(m.Customer).filter_by(CustBusName="Round19 Hard Stop Co").count() == 0
    fixed = dict(rows[0], Address=None)                                    # what the datasheet does when the city is cleared / the street retyped
    r = client.post(f"{A}/{kind}/import", headers=admin_headers, json={"hold": [fixed], "params": _params(engine)}).json()
    assert r["ok"], r
    _cleanup_customers(engine, r["ids"])
    _drop_catalogue(engine, kind)


def test_round19_carriers_safety_timesheet_upload_and_hyperlinks(client, admin_headers, engine):
    import base64 as b64
    with Session(engine) as s:
        emps = [e.EmployeeID for e in s.query(m.Employee).order_by(m.Employee.EmployeeID).limit(2)]
        keep = [(e.EmployeeID, e.EmCellCarrierID, e.TextMsgAddress) for e in s.query(m.Employee).filter(m.Employee.EmployeeID.in_(emps))]
        car = s.query(m.PullDownCellCarrier).filter(m.PullDownCellCarrier.PullDownCellCarrierAddress.isnot(None)).first().PullDownCellCarrierID
        t = s.query(m.Tracking).filter(m.Tracking.HLinkTimesheet.is_(None)).first()
        tid, cid = t.TrackingID, t.CustomerID
    # ---- Employee Carriers: the same hard stop
    bad = [{"EmployeeImportCarriersID": 5, "EmployeeID": emps[0], "EmCellCarrierID": None, "TextMsgAddress": None},
           {"EmployeeImportCarriersID": 6, "EmployeeID": emps[1], "EmCellCarrierID": car, "TextMsgAddress": None},
           {"EmployeeImportCarriersID": 7, "EmployeeID": emps[1], "EmCellCarrierID": car, "TextMsgAddress": "1@x"}]
    r = client.post("/api/tracking/import-carriers/import", headers=admin_headers, json={"rows": bad, "as_access": True}).json()
    assert r["guard"] and r["hard"] and len(r["findings"]) == 3 and set(r["rows"]) == {"5", "6", "7"} and "Nothing was updated" in r["message"]
    with Session(engine) as s:
        assert [(e.EmployeeID, e.EmCellCarrierID, e.TextMsgAddress) for e in s.query(m.Employee).filter(m.Employee.EmployeeID.in_(emps))] == keep
    # ---- Browse for Timesheet File: the chosen file goes to the website's document store, the HL field holds its name
    pdf = b64.b64encode(b"%PDF-1.4 test timesheet").decode()
    up = client.post("/api/tracking/timesheet-file", headers=admin_headers,
                     json={"tracking_id": tid, "field": "HLinkTimesheet", "filename": "C:\\fake\\path\\Week 12 Timesheet.pdf", "data_b64": pdf})
    assert up.status_code == 200 and up.json()["value"] == "Week 12 Timesheet.pdf", up.text
    got = client.get(f"/api/tracking/timesheet-file/{tid}/HLinkTimesheet", headers=admin_headers)
    assert got.status_code == 200 and got.content == b"%PDF-1.4 test timesheet" and got.headers["content-type"].startswith("application/pdf")
    assert client.get(f"/api/tracking/timesheet-file/{tid}/HLinkTimesheetCV", headers=admin_headers).status_code == 404
    for name in ("run.exe", "notes.txt"):
        assert client.post("/api/tracking/timesheet-file", headers=admin_headers,
                           json={"tracking_id": tid, "field": "HLinkTimesheet", "filename": name, "data_b64": pdf}).status_code == 422
    with Session(engine) as s:
        t = s.get(m.Tracking, tid)
        assert t.HLinkTimesheet == "Week 12 Timesheet.pdf"
        t.HLinkTimesheet = None
        c = s.get(m.Customer, cid)
        folder, links = c.CustomerFolder, (c.HLinkW9, c.HLinkSalesContract)
        c.CustomerFolder = None
        s.commit()
    # ---- Hyperlinks: the Access messages; the links follow the documents actually in the store
    r = client.post(f"/api/tracking/customer-hyperlinks/{cid}", headers=admin_headers).json()
    assert r["title"] == "Refresh of Hyperlinks Failed" and r["message"].startswith("This customer does not have a Customer Folder yet.  ")
    from app import webstore
    with Session(engine) as s:
        s.get(m.Customer, cid).CustomerFolder = "Round19 Folder"
        s.commit()
    had = {d["kind"]: d for d in webstore.list_documents("customer", cid)}
    prev_w9 = webstore.get_document("customer", cid, "w9")
    webstore.save_document("customer", cid, "w9", "Round19 W-9.PDF", "application/pdf", b"%PDF-1.4 w9")
    r = client.post(f"/api/tracking/customer-hyperlinks/{cid}", headers=admin_headers).json()
    assert (r["title"], r["message"]) == ("Hyperlinks", "The customer hyperlink refresh has completed.")
    with Session(engine) as s:
        c = s.get(m.Customer, cid)
        assert c.HLinkW9 == "Round19 W-9.PDF" and (c.HLinkSalesContract is None) == ("contract" not in had)
        c.CustomerFolder, c.HLinkW9, c.HLinkSalesContract = folder, links[0], links[1]
        s.commit()
    if prev_w9 is not None:                                                # put the shared demo document back
        webstore.save_document("customer", cid, "w9", prev_w9["filename"], prev_w9["content_type"], prev_w9["data"])


def test_round19_new_local_writes_are_refused_where_writes_are_off(client, admin_headers, monkeypatch):
    monkeypatch.setattr(settings, "data_source", "staging")
    body = {"tracking_id": 1, "field": "HLinkTimesheet", "filename": "a.pdf", "data_b64": "AA=="}
    assert client.post("/api/tracking/timesheet-file", headers=admin_headers, json=body).status_code == 423
    assert client.post("/api/tracking/customer-hyperlinks/1", headers=admin_headers).status_code == 423
    assert client.post("/api/tracking/import-carriers/import", headers=admin_headers, json={"rows": []}).status_code == 423
