"""Round 25: the employee face sheet (frmTrackingEditHolding.txtEmLastName_DblClick -> OpenEmployeeFaceSheet), the Health Ins
alarm (Form_Load: DCount of qryEmployeeHealthInsuranceAlarm), the document store rules, and the office summaries."""
from __future__ import annotations

import importlib.util
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import models as m
from app import webstore
from app.config import settings
from app.routers import tracking as tr

UP = {"X-Upload-Key": "u" * 48}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _keys(monkeypatch):
    monkeypatch.setattr(settings, "sync_api_key", "s" * 48)
    monkeypatch.setattr(settings, "upload_api_key", "u" * 48)


def _friday() -> str:
    d = date.today()
    return (d + timedelta(days=(4 - d.weekday()) % 7)).isoformat()


def test_face_sheet_follows_access_and_is_guarded(client, admin_headers, engine, monkeypatch):
    _keys(monkeypatch)
    with Session(engine) as s:
        e = s.execute(select(m.Employee).order_by(m.Employee.EmployeeID)).scalars().first()
        eid, before = e.EmployeeID, e.EmployeeFolder
        e.EmployeeFolder = None
        s.commit()
    title = "Open Employee Face Sheet Failed"
    try:
        # EmployeeFolder Null -> the first Access message
        r = client.get(f"/api/tracking/employee-face-sheet/{eid}?check=true", headers=admin_headers).json()
        assert r == {"ok": False, "title": title, "message": "The folder path has not been created.  Please use the Create Employee Folder button first."}
        with Session(engine) as s:
            s.get(m.Employee, eid).EmployeeFolder = r"X:\isolated-test\employee-folder"
            s.commit()
        # folder set, file not there -> the second Access message
        r = client.get(f"/api/tracking/employee-face-sheet/{eid}?check=true", headers=admin_headers).json()
        assert r["ok"] is False and r["title"] == title
        assert r["message"] == "An Employee Face Sheet has not been populated yet for this employee.  Please use the Populate Employee Face Sheet button first."
        # the office uploads it (isolated test bytes), then it opens
        data = b"PK\x03\x04 isolated test face sheet"
        up = client.put(f"/api/sync/documents/employee/{eid}/facesheet?filename=09%20Test%20Person%20Employee%20Face%20Sheet.xlsx", content=data,
                        headers={**UP, "Content-Type": XLSX})
        assert up.status_code == 200 and up.json()["ok"] is True
        r = client.get(f"/api/tracking/employee-face-sheet/{eid}?check=true", headers=admin_headers).json()
        assert r == {"ok": True, "filename": "09 Test Person Employee Face Sheet.xlsx"}
        f = client.get(f"/api/tracking/employee-face-sheet/{eid}", headers=admin_headers)
        assert f.status_code == 200 and f.content == data and f.headers["content-type"].startswith(XLSX)
        assert client.get(f"/api/tracking/employee-face-sheet/{eid}").status_code in (401, 403)              # never anonymous
        # an employee document is served by its guarded route only, and kinds stay with their owner
        assert client.get(f"/api/menu/documents/employee/{eid}/facesheet", headers=admin_headers).status_code == 404
        assert client.get(f"/api/menu/documents/employee/{eid}", headers=admin_headers).status_code == 404
        assert client.put("/api/sync/documents/customer/1/facesheet?filename=x.xlsx", content=data, headers=UP).status_code == 422
        assert client.put(f"/api/sync/documents/employee/{eid}/w9?filename=x.pdf", content=data, headers=UP).status_code == 422
        assert client.put(f"/api/sync/documents/employee/{eid}/facesheet-IPG?filename=x.xlsx", content=data, headers=UP).status_code == 422
        assert client.put("/api/sync/documents/tracking/1/contract?filename=x.pdf", content=data, headers=UP).status_code == 422
        assert client.put(f"/api/sync/documents/employee/{eid}/facesheet?filename=x.xlsx", content=data, headers={"X-Upload-Key": "wrong"}).status_code == 401
        # a site that cannot tell its visitors apart: nothing is served and nothing is stored
        monkeypatch.setattr(type(settings), "face_sheets_allowed", property(lambda self: False))
        r = client.get(f"/api/tracking/employee-face-sheet/{eid}?check=true", headers=admin_headers).json()
        assert r["ok"] is False and r["restricted"] is True and "not available on this website" in r["message"]
        r = client.get(f"/api/tracking/employee-face-sheet/{eid}", headers=admin_headers)
        assert r.headers["content-type"].startswith("application/json") and r.json()["ok"] is False                   # no bytes
        assert client.put(f"/api/sync/documents/employee/{eid}/facesheet?filename=x.xlsx", content=data, headers=UP).status_code == 403
    finally:
        with Session(engine) as s:
            s.get(m.Employee, eid).EmployeeFolder = before
            s.commit()


def test_face_sheet_switch_and_path_rule():
    allowed = type(settings).face_sheets_allowed.fget
    ns = lambda **k: SimpleNamespace(**{"is_real_data": True, "face_sheet_enabled": True, "access_mode": "login", **k})  # noqa: E731
    assert allowed(ns()) is True
    assert allowed(ns(access_mode="passcode")) is False            # the shared password does not identify anyone
    assert allowed(ns(access_mode=None)) is False
    assert allowed(ns(face_sheet_enabled=False)) is False          # off unless switched on
    assert allowed(ns(is_real_data=False, face_sheet_enabled=False, access_mode="passcode")) is True   # the isolated demo
    assert settings.face_sheet_enabled is False                    # the default
    # PopulateFileReplaceEmployee on tblPopulateFile 'Employee Face Sheet'
    assert tr.face_sheet_path(r"\\srv\emp\A", "Ann", "Lee", "Q") == r"\\srv\emp\A\09 Ann Lee Q Employee Face Sheet.xlsx"
    assert tr.face_sheet_path(r"\\srv\emp\A", "Ann", "Lee", None) == r"\\srv\emp\A\09 Ann Lee Employee Face Sheet.xlsx"
    assert tr.face_sheet_path(None, "Ann", "Lee", None) is None


def test_health_ins_alarm_is_the_access_query(client, admin_headers, engine):
    H = m.EmployeeHealthInsurance
    wk = _friday()
    get = lambda: client.get(f"/api/tracking/edit-screen?week={wk}", headers=admin_headers).json()["health_ins_alarm"]  # noqa: E731
    with Session(engine) as s:
        e = s.execute(select(m.Employee).order_by(m.Employee.EmployeeID)).scalars().first()
        eid, max_before, off_before = e.EmployeeID, e.MaxWeekEndingDate, e.HealthInsuranceTurnOffAlarm
        s.execute(delete(H))
        e.MaxWeekEndingDate, e.HealthInsuranceTurnOffAlarm = datetime(2026, 6, 5), False
        s.commit()
    try:
        assert get() is False                                                       # no health rows -> DCount = 0 -> black
        with Session(engine) as s:   # a paid row dated AFTER the employee's last tracking week -> alarm
            s.add(H(EmployeeID=eid, EmployeeHealthInsuranceDate=datetime(2026, 7, 1), EmployeeHealthInsuranceCost=100, EmployeeHealthInsuranceCostEmployee=0))
            s.commit()
        assert get() is True
        with Session(engine) as s:   # the employee's alarm switched off
            s.get(m.Employee, eid).HealthInsuranceTurnOffAlarm = True
            s.commit()
        assert get() is False
        with Session(engine) as s:   # back on, but the last tracking week is not earlier than the newest paid row
            x = s.get(m.Employee, eid)
            x.HealthInsuranceTurnOffAlarm, x.MaxWeekEndingDate = False, datetime(2026, 7, 1)
            s.commit()
        assert get() is False                                                       # ">" not ">="
        with Session(engine) as s:   # a later row WITHOUT any cost does not count (Cost > 0 Or CostEmployee > 0)
            s.add(H(EmployeeID=eid, EmployeeHealthInsuranceDate=datetime(2026, 9, 1), EmployeeHealthInsuranceCost=0, EmployeeHealthInsuranceCostEmployee=0))
            s.commit()
        assert get() is False
        with Session(engine) as s:   # the employee's own share alone counts
            s.add(H(EmployeeID=eid, EmployeeHealthInsuranceDate=datetime(2026, 9, 2), EmployeeHealthInsuranceCost=None, EmployeeHealthInsuranceCostEmployee=25))
            s.commit()
        assert get() is True
    finally:
        with Session(engine) as s:
            s.execute(delete(H))
            x = s.get(m.Employee, eid)
            x.MaxWeekEndingDate, x.HealthInsuranceTurnOffAlarm = max_before, off_before
            s.commit()


def test_office_summary_is_the_only_health_information_on_real_data(engine, monkeypatch):
    # Real data has no health table at all: the rule reads the single count the office sent.
    monkeypatch.setattr(m, "EmployeeHealthInsurance", None)
    try:
        webstore.set_summaries({}, "test")
        with Session(engine) as s:
            assert tr.health_ins_alarm(s) is None                                   # nothing sent -> unknown -> the no-alarm state
            webstore.set_summaries({"health_insurance_alarm": 0, "anything_else": 5}, "COMP-TEST/McLabor via Access export / x")
            assert tr.health_ins_alarm(s) is False and webstore.get_summary("anything_else") is None   # unknown keys are not kept
            webstore.set_summaries({"health_insurance_alarm": 3}, "src")
            assert tr.health_ins_alarm(s) is True and webstore.get_summary("health_insurance_alarm")["value"] == 3
            for bad in (-1, True, "3", 2.5, None):                                  # not a whole number >= 0 -> treated as absent
                webstore.set_summaries({"health_insurance_alarm": bad}, "src")
                assert webstore.get_summary("health_insurance_alarm") is None and tr.health_ins_alarm(s) is None
            webstore.set_summaries({"health_insurance_alarm": 2}, "src")
            webstore.set_summaries(None, "an export without summaries")             # an old number never passes for a current one
            assert tr.health_ins_alarm(s) is None
    finally:
        webstore.set_summaries({}, "test")


def test_health_data_is_never_requested_from_the_office():
    import json

    from app.config import UNAUTHORIZED_FIELDS, UNAUTHORIZED_TABLES

    root = Path(__file__).resolve().parents[2]
    req = json.loads((root / "backend" / "app" / "_data" / "required_schema.json").read_text(encoding="utf-8"))["tables"]
    spec = (root / "tools" / "local-sync" / "extra-columns.json").read_text(encoding="utf-8")                     # two lanes (2026-12-30): the extra lane carries the tables the screens do not read
    core = (root / "tools" / "access-export" / "approved-columns.json").read_text(encoding="utf-8")
    mirror = (root / "tools" / "prod-check" / "mirror_schema.json").read_text(encoding="utf-8")
    assert "tblEmployeeHealthInsurance" in UNAUTHORIZED_TABLES and "HealthInsuranceTurnOffAlarm" in UNAUTHORIZED_FIELDS["tblEmployee"]
    assert "tblEmployeeHealthInsurance" not in req and "HealthInsuranceTurnOffAlarm" not in req["tblEmployee"]
    assert '"tblEmployeeHealthInsurance"' in spec and '"tblEmployeeHealthInsurance"' not in core
    assert '"HealthInsuranceTurnOffAlarm"' in mirror and '"HealthInsuranceTurnOffAlarm"' not in core     # a column of a core table beyond the approved ones: not sent until tblEmployee is widened  # full mirror (owner's decision of 2026-12-29): the sync copies every table and column; the screens still cannot read health data (line above)
    assert len(req) == 86 and sum(len(v) for v in req.values()) == 977             # the approved set (round 72: +tblQBOpenInvoices, +2 tblTracking columns; round 71: +CustomerContactSort; round 67: +11 tblTracking columns approved)
    ps = (root / "tools" / "access-export" / "Export-ApprovedTables.ps1").read_text(encoding="utf-8-sig")
    assert "SELECT Count(*) AS n FROM [qryEmployeeHealthInsuranceAlarm]" in ps and "summaries = $summaries" in ps   # one count, nothing else


def _tool(name: str):
    path = Path(__file__).resolve().parents[2] / "tools" / "office-docs" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_document_list_tool_reads_access_links(tmp_path):
    import gzip
    import json

    b = _tool("build_docs_csv")
    assert b.link_target(r"\\srv\share\a b.pdf") == r"\\srv\share\a b.pdf"
    assert b.link_target(r"W-9#\\srv\share\w9.pdf#") == r"\\srv\share\w9.pdf"          # Access hyperlink: display#address#
    assert b.link_target(r"#\\srv\share\w9.pdf#") == r"\\srv\share\w9.pdf"
    assert b.link_target("file://srv/share/w9.pdf") == r"\\srv\share\w9.pdf"
    assert b.link_target("   ") is None and b.link_target(None) is None
    # an isolated export with three links: one good file, one missing, one of a type the website does not take
    good, exe = tmp_path / "files" / "contract one.pdf", tmp_path / "files" / "tool.exe"
    good.parent.mkdir()
    good.write_bytes(b"%PDF-1.4 isolated")
    exe.write_bytes(b"MZ")
    exp = tmp_path / "export-20260101-000000"
    (exp / "tables").mkdir(parents=True)
    (exp / "manifest.json").write_text(json.dumps({"source_label": "TEST/McLabor via Access export"}), encoding="utf-8")
    cust = [{"CustomerID": 5, "FlagshipCustomerID": 7, "HLinkSalesContractIPG": str(good), "HLinkW9": None},
            {"CustomerID": 7, "FlagshipCustomerID": None, "HLinkW9": f"W-9#{tmp_path / 'files' / 'gone.pdf'}#", "HLinkGLxDateT_R": str(exe)},
            {"CustomerID": 9, "FlagshipCustomerID": None, "HLinkW9": str(good)}]                                  # not in the week
    track = [{"TrackingID": 1, "CustomerID": 5, "EmployeeID": 3, "WeekEndingDate": "2026-01-02T00:00:00"},
             {"TrackingID": 2, "CustomerID": 9, "EmployeeID": 4, "WeekEndingDate": "2025-12-26T00:00:00"}]
    for name, rows in (("tblCustomer", cust), ("tblTracking", track)):
        with gzip.open(exp / "tables" / f"{name}.jsonl.gz", "wt", encoding="utf-8") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows))
    out = tmp_path / "out"
    assert b.main(["--export", str(exp), "--out", str(out)]) == 0
    import csv

    ready = list(csv.DictReader((out / "docs.csv").open(encoding="utf-8")))
    rep = {(r["entity_id"], r["kind"]): r["result"] for r in csv.DictReader((out / "docs-report.csv").open(encoding="utf-8"))}
    assert ready == [{"entity": "customer", "entity_id": "5", "kind": "contract-IPG", "path": str(good)}]
    assert rep == {("5", "contract-IPG"): "ready", ("7", "w9"): "file not found from this PC", ("7", "gl-T_R"): "unsupported file type"}   # 7 = the flagship of 5
    assert b.main(["--export", str(exp), "--out", str(out), "--customers", "all"]) == 0
    assert len(list(csv.DictReader((out / "docs.csv").open(encoding="utf-8")))) == 2          # + customer 9's W-9
    # the upload tool takes that list, and knows the employee face sheet
    u = _tool("upload_docs")
    rows = u.load_rows(out / "docs.csv")
    assert [(r["entity"], r["entity_id"], r["kind"]) for r in rows] == [("customer", 5, "contract-IPG"), ("customer", 9, "w9")]
    mixed = tmp_path / "mixed.csv"
    mixed.write_text("entity,entity_id,kind,path\nemployee,3,facesheet,x.xlsx\nemployee,3,w9,x.pdf\ncustomer,5,facesheet,x.xlsx\ntracking,8,timesheetcv,t.pdf\n", encoding="utf-8")
    assert [(r["entity"], r["kind"]) for r in u.load_rows(mixed)] == [("employee", "facesheet"), ("tracking", "timesheetcv")]
