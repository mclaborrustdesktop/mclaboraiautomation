"""This Week round 11: blocked controls made buildable - Compare Tracking Weeks (cboAdmin), ..."""
from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models as m
from app.seed import access_week_year


def test_compare_tracking_weeks(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    we = date.fromisoformat(scr["week_ending"])
    r = client.get(f"/api/tracking/compare-weeks?week={we}", headers=admin_headers)
    assert r.status_code == 200 and "Compare Company Tracking Weeks" in r.text
    with Session(engine) as s:
        def custs(d):
            aw, ay = access_week_year(d)
            cw = {w.CustomerID for w in s.query(m.CustomerWeek).filter_by(AssignWeek=aw, AssignYear=ay)}
            return {t.CustomerID for t in s.query(m.Tracking).filter_by(AssignWeek=aw, AssignYear=ay)} & cw
        last, this = custs(we - timedelta(days=7)), custs(we)
    from app.routers.tracking import compare_weeks_rows
    with Session(engine) as s:
        rows = compare_weeks_rows(s, we)
    assert {x["CustomerIDLastWeek"] for x in rows} - {None} == last
    assert {x["CustomerIDThisWeek"] for x in rows} - {None} == this
    assert len(rows) == len(last | this)                       # one row per customer (last-week rows updated, this-only appended)
    names = [x["CustBusName"] or "" for x in rows]
    assert names == sorted(names, key=str.lower)
    # report footer: =Count([CustomerIDLastWeek]) / =Count([CustomerIDThisWeek])
    assert "Last Week Count:" in r.text and "This Week Count:" in r.text


def test_edit_salesman_report(client, admin_headers, engine):
    with Session(engine) as s:   # the demo seeds no contract salesman: give one customer a contract salesman
        c0 = s.query(m.Customer).first()
        c0.ContractSalesmanID = s.query(m.PullDownSalesman).first().PullDownSalesmanID
        s.commit()
    d = client.get("/api/tracking/edit-salesman-report", headers=admin_headers).json()
    with Session(engine) as s:
        assert len(d["rows"]) == s.query(m.Customer).count()                         # every customer
        names = [r["CustBusName"] or "" for r in d["rows"]]
        assert names == sorted(names, key=str.lower)                                # ORDER BY CustBusName
        c = s.query(m.Customer).filter(m.Customer.ContractSalesmanID.is_not(None)).first()
        sm = s.get(m.PullDownSalesman, c.ContractSalesmanID)
        row = next(r for r in d["rows"] if r["CustomerID"] == c.CustomerID)
        assert row["ContractSalesmanFullName"] == f"{sm.PullDownSalesmanFName} {sm.PullDownSalesmanLName}"
        other = s.query(m.PullDownSalesman).filter(m.PullDownSalesman.PullDownSalesmanID != (c.SalesmanID or 0)).first()
        cid, sid, old = c.CustomerID, other.PullDownSalesmanID, c.SalesmanID
    sal = [x["name"] for x in d["salesmen"]]
    assert len(sal) == len(set(x["id"] for x in d["salesmen"]))
    r = client.put(f"/api/tracking/edit-salesman-report/{cid}", headers=admin_headers, json={"salesman_id": sid})
    assert r.status_code == 200
    with Session(engine) as s:
        assert s.get(m.Customer, cid).SalesmanID == sid                             # UPDATE tblCustomer SET SalesmanID
    client.put(f"/api/tracking/edit-salesman-report/{cid}", headers=admin_headers, json={"salesman_id": None})
    with Session(engine) as s:
        assert s.get(m.Customer, cid).SalesmanID is None                            # Null when cleared
    client.put(f"/api/tracking/edit-salesman-report/{cid}", headers=admin_headers, json={"salesman_id": old})


def _mail(monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda rec, sub, body, attachment=None, html=None, sender=None, cc=None: sent.append((rec, sub, body)))
    return sent


def test_referral_agencies_tab(client, admin_headers, engine, monkeypatch):
    sent = _mail(monkeypatch)
    ags = client.get("/api/tracking/referral-agencies", headers=admin_headers).json()
    with Session(engine) as s:
        want = [a.PullDownReferralAgencyID for a in s.query(m.PullDownReferralAgency).order_by(m.PullDownReferralAgency.PullDownReferralAgencyID)
                if a.PullDownReferralAgencyActive and a.PullDownReferralAgencyTextMsgAddress]
        c = s.query(m.Customer).first()
        cid, cname = c.CustomerID, c.CustBusName
    assert [a["id"] for a in ags] == want and want                                  # active agencies with a text address
    r = client.post("/api/tracking/referral-send-text", headers=admin_headers, json={"agency_ids": want, "text": None})
    assert r.json()["message"] == "Please enter a text message to send."
    r = client.post("/api/tracking/referral-send-text", headers=admin_headers, json={"agency_ids": [], "text": "x"})
    assert r.json()["message"] == "Please select some referral agencies using the Select column.  Each agency must have a text address."
    r = client.post("/api/tracking/referral-send-text", headers=admin_headers, json={"agency_ids": want[:1], "text": "hello", "customer_id": cid})
    assert r.json() == {"ok": True, "title": "Send as Text", "message": "Texts were sent."}
    assert sent[0][1] == f"{ags[0]['name']}: {cname[:7]}" and sent[0][2] == "hello"
    scr = client.get(f"/api/tracking/edit-screen?customer_id={cid}", headers=admin_headers).json()
    if scr["rows"]:
        pid = scr["rows"][0]["project_id"]
        ids = [x["tracking_id"] for x in scr["rows"] if x["project_id"] == pid]
        sent.clear()
        r = client.post("/api/tracking/referral-text-directions", headers=admin_headers,
                        json={"agency_ids": want[:1], "customer_id": cid, "project_id": pid, "tracking_ids": ids})
        assert r.json()["message"] == "Texts were sent." and sent[0][2].startswith("Co Name: ")


def test_ts_history(client, admin_headers, engine):
    scr = client.get("/api/tracking/edit-screen", headers=admin_headers).json()
    cid = scr["customers"][0]["CustomerID"]
    row = client.get(f"/api/tracking/edit-screen?week={scr['week_ending']}&customer_id={cid}", headers=admin_headers).json()["rows"][0]
    eid = row["employee_id"]
    d = client.get(f"/api/tracking/ts-history/{eid}", headers=admin_headers).json()
    with Session(engine) as s:
        e = s.get(m.Employee, eid)
        assert d["employee"]["FullName"] == f"{((e.EmFirstName or '') + ' ' + (e.EmMiddle or '')).strip()} {e.EmLastName}"
        all_rows = s.query(m.Tracking).filter_by(EmployeeID=eid).count()
    weeks = [r["WeekEndingDate"] for r in d["rows"]]
    assert weeks == sorted(weeks, reverse=True)                                       # ORDER BY WeekEndingDate DESC
    lim = date.fromisoformat(scr["week_ending"]) - timedelta(weeks=7)
    assert all(date.fromisoformat(w[:10]) >= lim for w in weeks)                      # Last 8 Weeks
    d_all = client.get(f"/api/tracking/ts-history/{eid}?all_weeks=true", headers=admin_headers).json()
    assert len({r["TrackingID"] for r in d_all["rows"]}) == all_rows
    att = next(c for c in d["carriers"] if c["carrier"] == "AT&T")
    r = client.put(f"/api/tracking/ts-history/{eid}", headers=admin_headers, json={"EmMobilePhone": "(508) 423-3276", "EmCellCarrierID": att["id"]})
    assert r.json()["TextMsgAddress"] == "5084233276@txt.att.net"                     # BuildTextMsgAddress
    r = client.put(f"/api/tracking/ts-history/hours-note/{row['tracking_id']}", headers=admin_headers, json={"note": "late Tue"})
    assert re.fullmatch(r"late Tue \S+ \d{1,2}/\d{1,2}/\d{4}", r.json()["HoursNote"])  # & " " & GetInitials & " " & Short Date
    r = client.put(f"/api/tracking/ts-history/hours-note/{row['tracking_id']}", headers=admin_headers, json={"note": "  "})
    assert r.json()["HoursNote"] is None
