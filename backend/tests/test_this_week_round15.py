"""Round 15: Import Employee Carriers (frmEmployeeImportCarriersProcess), every rule from tblEmployeeImportCarriersFields."""


def _xlsx_b64(headers, rows):
    import base64

    from app.xlsx_writer import workbook
    return base64.b64encode(workbook("Sheet1", headers, rows)).decode()


FIELDS = [(1, "Cell #", "EmMobilePhone", "txtEmMobilePhone", True, False), (2, "Carrier", "ImportCarrier", "txtImportCarrier", False, False),
          (3, "Text Msg Address", "ImportTextMsgAddress", "txtImportTextMsgAddress", False, True),
          (4, "First Name", "EmFirstName", "txtEmFirstName", True, False), (5, "Last Name", "EmLastName", "txtEmLastName", True, False)]


def test_import_employee_carriers(client, admin_headers, engine):
    from sqlalchemy.orm import Session

    from app import models as m
    A = "/api/tracking/import-carriers"
    meta = client.get(f"{A}/meta", headers=admin_headers).json()
    assert meta["fields"] == []   # the office catalogue is not in the demo: nothing can be matched until it is
    r = client.post(f"{A}/analyze", headers=admin_headers, json={"rows": [{"Cell #": "x"}], "match": [{"ImportField": "Cell #", "FieldID": None}]}).json()
    assert (r["title"], r["message"]) == ("Cannot Analyze", "Please match some Import Fields with Database Fields before attempting to Analyze.")

    with Session(engine) as s:   # test-only rows shaped like the office table
        s.add_all([m.EmployeeImportCarriersField(EmployeeImportCarriersFieldID=i, DatabaseFieldDescription=d, DatabaseFieldSort=i, DefaultImportField=d,
                                                 MatchField=True, FieldName=f, ControlName=c, ControlRequired=req, ControlHidden=hid)
                   for i, d, f, c, req, hid in FIELDS])
        carriers = s.query(m.PullDownCellCarrier).order_by(m.PullDownCellCarrier.PullDownCellCarrierID).all()
        car = next(c for c in carriers if c.PullDownCellCarrierAddress)
        emps = s.query(m.Employee).order_by(m.Employee.EmployeeID).limit(3).all()
        saved = [(e.EmployeeID, e.EmMobilePhone, e.EmCellCarrierID, e.TextMsgAddress) for e in emps]   # the test database is shared
        for i, e in enumerate(emps):
            e.EmMobilePhone, e.EmCellCarrierID, e.TextMsgAddress = f"(617) 555-010{i}", None, None
        s.add(m.EmployeeContact(EmployeeContactID=991001, EmployeeID=emps[0].EmployeeID, EmployeeContactTitleID=0))
        s.add(m.EmployeeContact(EmployeeContactID=991002, EmployeeID=emps[0].EmployeeID, EmployeeContactTitleID=3, EmployeeContactTextMsgAddress="keep@x"))
        s.commit()
        e0, e1 = [(e.EmployeeID, e.EmFirstName, e.EmLastName, e.EmMobilePhone) for e in emps[:2]]
        cname, caddr, cpre, cid = car.PullDownCellCarrier, car.PullDownCellCarrierAddress, car.PullDownCellCarrierUsePrefixOne, car.PullDownCellCarrierID

    hdr = ["Cell #", "Carrier", "Text Msg Address", "First Name", "Last Name"]
    data = [[e0[3], cname.upper(), None, e0[1].upper(), e0[2]],          # Jet text compare ignores case
            [None, None, None, None, None],                             # a blank row inside the data keeps its Excel row number
            [e1[3], "No Such Carrier", None, e1[1], e1[2]],
            ["(000) 000-0000", cname, None, "Nobody", "Here"],
            ["(111) 111-1111", cname, None, None, "NoFirst"]]            # blank first name -> deleted
    r = client.post(f"{A}/read", headers=admin_headers, json={"filename": "c.xlsx", "data_b64": _xlsx_b64(hdr, data)}).json()
    assert r["fields"] == hdr and [x["FieldID"] for x in r["match"]] == [1, 2, 3, 4, 5] and len(r["rows"]) == 5

    dup = [dict(x) for x in r["match"]]
    dup[1]["FieldID"] = 1   # the repeats query counts the catalogue, so the INSERT fails instead
    d = client.post(f"{A}/analyze", headers=admin_headers, json={"rows": r["rows"], "match": dup}).json()
    assert (d["title"], d["message"], d["rows"]) == ("cmdAnalyze_Click()", "3063 Duplicate output destination 'EmMobilePhone'.", [])

    a = client.post(f"{A}/analyze", headers=admin_headers, json={"rows": r["rows"], "match": r["match"], "next_id": 10}).json()
    assert a["ok"] and a["message"] == "The records from the data file have been analyzed." and a["next_id"] == 15
    assert a["columns"]["txtImportTextMsgAddress"] is True and a["hide_problem"] is False
    rows = a["rows"]
    assert [(x["EmployeeImportCarriersID"], x["Row"]) for x in rows] == [(10, 2), (12, 4), (13, 5)]
    digits = "".join(ch for ch in e0[3] if ch.isdigit())
    assert rows[0]["EmployeeID"] == e0[0] and rows[0]["EmCellCarrierID"] == cid
    assert rows[0]["TextMsgAddress"] == ("1" if cpre else "") + digits + "@" + caddr
    assert rows[1]["EmployeeID"] == e1[0] and rows[1]["EmCellCarrierID"] is None and rows[1]["TextMsgAddress"] is None
    assert rows[2]["EmployeeID"] is None and rows[2]["EmCellCarrierID"] is None   # the carrier is only matched for matched employees

    assert client.post(f"{A}/analyze", headers=admin_headers, json={"rows": [], "match": r["match"]}).json()["message"] == "There are no rows of data to import."
    assert client.post(f"{A}/check", headers=admin_headers, json={"rows": []}).json()["message"] == "There is no import data to check."

    c = client.post(f"{A}/check", headers=admin_headers, json={"rows": rows, "carrier_text": None}).json()
    assert c["status"] == {"10": "OK to import", "12": "Missing Carrier (Database);", "13": "Missing Carrier (Database); No Match on Database Employee;"}
    assert c["message"] == "There are 2 import records that have a problem that will prevent them from being imported.  Please check the Import Status column."
    c = client.post(f"{A}/check", headers=admin_headers, json={"rows": rows, "carrier_text": cname}).json()   # a combo selection other than "No Carrier"
    assert c["status"]["12"] == "Missing Carrier (Database); Missing Text Msg Address (Database);"
    c = client.post(f"{A}/check", headers=admin_headers, json={"rows": rows, "carrier_text": "No Carrier"}).json()
    assert c["status"]["12"] == "Missing Carrier (Database);"
    miss = dict(rows[0], EmLastName=None)
    c = client.post(f"{A}/check", headers=admin_headers, json={"rows": [miss]}).json()
    assert c["status"] == {"10": "Missing Last Name;"}
    c = client.post(f"{A}/check", headers=admin_headers, json={"rows": rows[:1]}).json()
    assert c["message"] == "All of the import records are ready to import."

    u = client.post(f"{A}/import", headers=admin_headers, json={"rows": [{k: rows[0][k] for k in ("EmployeeID", "EmCellCarrierID", "TextMsgAddress")},
                                                                         {"EmployeeID": 99999999, "EmCellCarrierID": cid, "TextMsgAddress": "x"}]}).json()
    assert (u["title"], u["message"], u["updated"], u["contacts"]) == ("Update", "The update was successful.", 1, 1)
    with Session(engine) as s:
        e = s.get(m.Employee, e0[0])
        assert (e.EmCellCarrierID, e.TextMsgAddress) == (cid, rows[0]["TextMsgAddress"])
        same, other = s.get(m.EmployeeContact, 991001), s.get(m.EmployeeContact, 991002)
        assert (same.EmployeeContactCellCarrierID, same.EmployeeContactTextMsgAddress) == (cid, rows[0]["TextMsgAddress"])   # [SAME PERSON] only
        assert (other.EmployeeContactCellCarrierID, other.EmployeeContactTextMsgAddress) == (None, "keep@x")

    t = client.get(f"{A}/template", headers=admin_headers)
    assert t.status_code == 200 and "Employee Import Carriers Template (website substitute).xlsx" in t.headers["content-disposition"]
    with Session(engine) as s:   # put the shared demo employees back
        for eid, ph, cc, addr in saved:
            e = s.get(m.Employee, eid)
            e.EmMobilePhone, e.EmCellCarrierID, e.TextMsgAddress = ph, cc, addr
        for cid_ in (991001, 991002):
            s.delete(s.get(m.EmployeeContact, cid_))
        s.query(m.EmployeeImportCarriersField).delete()
        s.commit()
