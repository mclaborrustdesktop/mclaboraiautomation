"""The export-folder source of the sync agent (tools/access-export): the format the staff-PC utility writes, and the
agent's refusals (foreign column, sensitive column, missing table, stale export, altered file, partial export) plus the
"nothing new" outcome when the same export is offered twice. The export here is produced in Python from a small
synthetic database, in exactly the shape Export-ApprovedTables.ps1 writes."""
from __future__ import annotations

import gzip
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app import syncagent, syncspec, synthdb


@pytest.fixture(autouse=True)
def clean_runs(client):
    """The mirror's run history (shared test store) must not carry this module's source label into other tests."""
    from app import syncmirror

    def wipe():
        with syncmirror._session() as s:
            s.query(syncmirror.SyncRun).delete()
            s.commit()

    wipe()
    yield
    wipe()


@pytest.fixture(scope="module")
def source_url(tmp_path_factory):
    url = f"sqlite:///{tmp_path_factory.mktemp('src') / 'synthetic.db'}"
    synthdb.build(url, scale=0.01, quiet=True)
    return url


def write_export(folder: Path, source_url: str, *, when: datetime | None = None, tweak=None, partial: bool = False, latest_activity: str | None = "auto",
                 lane: str = "core", only: list[str] | None = None) -> Path:
    """Write <folder>/export-<stamp>/ like the PowerShell utility does, and point latest.txt at it. ``tweak(table, rows,
    columns)`` may alter one table's rows/columns before writing (to build the refused cases)."""
    when = when or datetime.now(timezone.utc)
    stamp = when.strftime("%Y%m%d-%H%M%S")
    out = folder / f"export-{stamp}"
    while out.exists():  # two test exports within the same second: keep the names distinct, as a later second would
        when = when + timedelta(seconds=1)
        stamp = when.strftime("%Y%m%d-%H%M%S")
        out = folder / f"export-{stamp}"
    (out / "tables").mkdir(parents=True)
    eng = create_engine(source_url)
    tables = {}
    total = 0
    with eng.connect() as conn:
        for table, cols in syncspec.lane_tables(lane).items():      # a core export carries every core table; an extra export the tables asked for
            if only is not None and table not in only:
                continue
            rows = [dict(r._mapping) for r in conn.execute(text(f'SELECT {", ".join(f"[{c}]" for c in cols)} FROM [{table}]'))]
            columns = list(cols)
            if tweak:
                rows, columns = tweak(table, rows, columns)
            path = out / "tables" / f"{table}.jsonl.gz"
            with gzip.open(path, "wt", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps({c: syncagent._canon(r.get(c)) for c in columns}, separators=(",", ":")) + "\n")
            tables[table] = {"file": f"tables/{table}.jsonl.gz", "rows": len(rows), "duplicate_keys": 0, "key": syncspec.primary_key(table),
                             "columns": columns, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
            total += len(rows)
    manifest = {"format": "mclabor-access-export/1", "export_id": f"{stamp}-STAFF-PC" + ("-x" if lane == "extra" else ""), "exported_at": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "pc": "STAFF-PC", "access_file": "MLS.accdb", "server": "<live-host-ip>", "server_name": "LIVE-HOST", "server_reported": "LIVE-HOST\\SQLEXPRESS", "database_reported": "McLabor", "database": "McLabor",
                "driver": "SQL Server Native Client 11.0", "source_label": "LIVE-HOST/McLabor via Access export", "spec_hash": "test",
                "partial": partial, "row_total": total, "duplicate_keys_total": 0, "seconds": 0.1, "tables": tables}
    if lane != "core":
        manifest["lane"] = lane
    if latest_activity == "auto":      # the newest assignment time stamp the real utility reads from the database behind the links
        manifest["latest_activity"] = (when - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
    elif latest_activity:
        manifest["latest_activity"] = latest_activity
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (folder / "latest.txt").write_text(out.name, encoding="ascii")
    return out


def _count(url: str, table: str) -> int:
    with create_engine(url).connect() as conn:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM [{table}]")).scalar())


def _sync(folder: Path, mirror_url: str, state_path: Path, **kw) -> syncagent.SyncReport:
    source = syncagent.ExportSource(folder, **kw)
    target = syncagent.DirectTarget(mirror_url)
    state = syncagent.State(state_path)
    try:
        target.bootstrap()
        rep = syncagent.run(source, target, state)
        state.set_meta("last_export_id", source.export_id)
        return rep
    finally:
        target.close()
        state.close()


def test_the_approved_columns_file_matches_the_agents_spec():
    spec = json.loads((Path(__file__).resolve().parents[2] / "tools" / "access-export" / "approved-columns.json").read_text(encoding="utf-8"))
    local = Path(__file__).resolve().parents[2] / "tools" / "local-sync"
    extra = json.loads((local / "extra-columns.json").read_text(encoding="utf-8"))       # two lanes (2026-12-30): the core list and the extra list together are the whole database
    assert spec.get("lane") == "core" and extra["lane"] == "extra"
    for lane, listed in (("core", spec), ("extra", extra)):
        names = {t["name"]: t for t in listed["tables"]}
        assert set(names) == set(syncspec.lane_tables(lane))
        for table, cols in syncspec.lane_tables(lane).items():
            assert names[table]["columns"] == cols
            assert names[table]["key"] == syncspec.primary_key(table)
    by_name = {t["name"]: t for t in spec["tables"] + extra["tables"]}
    assert set(by_name) == set(syncspec.approved_tables())
    assert len(spec["tables"]) == 86 and sum(len(t["columns"]) for t in spec["tables"]) == 977 and spec["spec_hash"] == "7fd5f1463f70c6cc"      # the core lane is exactly the list of round 72
    assert len(extra["tables"]) == 212 and sum(len(t["columns"]) for t in extra["tables"]) == 1662  # the 212 other tables (1,659 columns of the server + 3 row-number keys); the 760 extra columns of the core tables wait for the widening  # full mirror 2026-12-29 (3,396 columns of the server + 3 row-number keys); before: 977  # round 72: +tblTracking.EmCity, EmMobilePhone and the 5 tblQBOpenInvoices columns; round 71: +1 tblCustomerContacts.CustomerContactSort approved; round 67: +11 tblTracking columns approved (saved names, job, flags); round 21: the pending round-16 items are out of the schema again; round 18: the items needing separate authorization left out (-1 table, -22 columns); round 17: +3 city validation columns PENDING; round 16: +9 tables, +35 columns PENDING; round 15: +tblEmployeeImportCarriersFields (11); round 14: +tblCustomerImportUpdateFields, tblPullDownSalesmanSeeOtherSalesmen, tblPullDownHealthInsurancePolicies, tblEmailTemplates, tblEmailTemplateReports + SettingsBE.BCCEmail, PullDownSalesmanSeeCustomersID, CustomerIsSetUp, DoNotShowInTracking - PENDING approval; round 13: +tblWccRatesAudit, tblPullDownResearch, SettingsBE (2 Wcc Rates texts only), 23 tblWccRates columns, tblHelpTopics, tblReferralAgencyWeeks, 3 kickback tables, tblCustomerInvoicePayments, tblPayrollCoOnSitePermissions, tblPullDownEmployeeProfileTypes, tblOfficeStaffNotes + 26 columns on existing tables - PENDING approval; round 12: +tblPullDownTrackingReports (7), tblConcurrentOfficeStaff (6), tblShortcuts (7), CustomerProfileTypeID, CustomerShowInTracking, EmployeeContactTitleID - approved by Ray 2026-12-09; round 11: +tblPullDownCellCarriers (7), EmCellCarrierID, PullDownReferralAgencyEmail / TextMsgAddress - approved by Ray 2026-12-09; the This Week parity set (round 10: tblCustomer.MailAddress + tblCustomerForeman.CustomerForemanEmail for the TrackingExport, approved by Ray 2026-12-09; HLink*HDE header links + health columns withheld 2026-12-08; acceptance audit: tblPullDownCustPaymentStatus, tblCustomerCustPaymentStatusNotes, CustPaymentStatusID, SegmentNumber; pass 5: tblPayrollAdjustments, tblPullDownTimeTexts, tblPullDownEmailUsers, SendLiveCheckColor, CustPhone, UseTextA, contract report, sent-form, per diem, employee search and notes columns) approved 2026-12
    held = syncspec.held_columns()
    assert spec["held_until_switched_on"] == {} and extra["held_until_switched_on"] == {t: c for t, c in held.items() if t in syncspec.lane_tables("extra")}
    assert json.loads((local / "approved-columns.json").read_text(encoding="utf-8")) == spec                      # the office job reads the same list
    assert json.loads((local / "held-columns.json").read_text(encoding="utf-8"))["tables"] == syncspec.held_columns()
    assert {t["name"]: t["rowKey"] for t in extra["tables"] if t.get("rowKey")} == {t: syncspec.row_key(t) for t in by_name if syncspec.row_key(t)}


def test_a_full_export_lands_completely_and_the_label_names_the_server(tmp_path, source_url):
    folder = tmp_path / "exports"
    write_export(folder, source_url)
    mirror = f"sqlite:///{tmp_path / 'mirror.db'}"
    rep = _sync(folder, mirror, tmp_path / "state.db")
    assert rep["mode"] == "full" and not rep["warnings"]
    assert rep["tables"] == len(syncspec.lane_tables("core"))
    for table in ("tblEmployee", "tblCustomer", "tblProject", "tblTracking"):
        assert _count(mirror, table) == _count(source_url, table) == rep["per_table"][table]["source_rows"]
    assert syncagent.ExportSource(folder).label == "LIVE-HOST/McLabor via Access export"


def test_the_same_export_twice_is_nothing_new_and_a_newer_one_is_incremental(tmp_path, source_url):
    folder = tmp_path / "exports"
    write_export(folder, source_url, when=datetime.now(timezone.utc) - timedelta(minutes=5))
    mirror = f"sqlite:///{tmp_path / 'mirror.db'}"
    _sync(folder, mirror, tmp_path / "state.db")
    with pytest.raises(syncagent.NothingNew):
        _sync(folder, mirror, tmp_path / "state.db")
    # a newer export with one changed and one removed employee: only those move
    emp = syncspec.primary_key("tblEmployee")

    def tweak(table, rows, columns):
        if table == "tblEmployee":
            rows = sorted(rows, key=lambda r: r[emp])
            rows[0]["EmLastName"] = "Changed"
            rows = rows[:-1]
        return rows, columns

    write_export(folder, source_url, tweak=tweak)
    rep = _sync(folder, mirror, tmp_path / "state.db")
    assert rep["mode"] == "incremental"
    assert rep["per_table"]["tblEmployee"]["upserted"] == 1 and rep["per_table"]["tblEmployee"]["to_delete"] == 1
    assert rep["per_table"]["tblCustomer"]["upserted"] == 0
    assert _count(mirror, "tblEmployee") == _count(source_url, "tblEmployee") - 1


def test_duplicate_keys_in_an_export_do_not_duplicate_rows(tmp_path, source_url):
    folder = tmp_path / "exports"

    def tweak(table, rows, columns):
        if table == "tblProject" and rows:
            rows = rows + [dict(rows[0])]
        return rows, columns

    write_export(folder, source_url, tweak=tweak)
    mirror = f"sqlite:///{tmp_path / 'mirror.db'}"
    rep = _sync(folder, mirror, tmp_path / "state.db")
    assert _count(mirror, "tblProject") == _count(source_url, "tblProject") == rep["per_table"]["tblProject"]["source_rows"]


@pytest.mark.parametrize("case", ["extra", "sensitive", "missing_column", "missing_table"])
def test_an_export_outside_the_approved_columns_is_refused(tmp_path, source_url, case):
    folder = tmp_path / "exports"

    def tweak(table, rows, columns):
        if table != "tblEmployee":
            return rows, columns
        if case == "extra":
            columns = columns + ["EmployeeNickname"]
        elif case == "sensitive":      # a column that is not in the office database's schema at all (every real column is part of the mirror now)
            columns = columns + ["SSNumCopy"]
            for r in rows:
                r["SSNumCopy"] = "000-00-0000"
        elif case == "missing_column":
            columns = [c for c in columns if c != "EmLastName"]
        return rows, columns

    out = write_export(folder, source_url, tweak=tweak)
    if case == "missing_table":
        m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        del m["tables"]["tblTracking"]
        (out / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(ValueError):
        syncagent.ExportSource(folder)


def test_stale_partial_and_altered_exports_are_refused(tmp_path, source_url):
    folder = tmp_path / "exports"
    write_export(folder, source_url, when=datetime.now(timezone.utc) - timedelta(hours=40))
    with pytest.raises(ValueError, match="hours old"):
        syncagent.ExportSource(folder)
    syncagent.ExportSource(folder, max_age_hours=48)  # the limit is a setting

    out = write_export(folder, source_url, partial=True)
    with pytest.raises(ValueError, match="partial"):
        syncagent.ExportSource(folder)

    out = write_export(folder, source_url)
    path = out / "tables" / "tblFeature.jsonl.gz"
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write(json.dumps({"FeatureID": 999999}) + "\n")
    source = syncagent.ExportSource(folder)
    with pytest.raises(ValueError, match="checksum"):
        list(source.read("tblFeature", syncspec.approved_tables()["tblFeature"]))


def test_the_command_line_reports_nothing_new_with_exit_code_3(tmp_path, source_url, monkeypatch):
    folder = tmp_path / "exports"
    write_export(folder, source_url)
    mirror = f"sqlite:///{tmp_path / 'mirror.db'}"
    state = str(tmp_path / "state.db")
    argv = ["syncagent", "run", "--source-export", str(folder), "--target-url", mirror, "--state", state, "--bootstrap"]
    assert syncagent.main(argv) == 0
    assert syncagent.main(argv) == 3
    assert syncagent.main(argv + ["--full"]) == 0
