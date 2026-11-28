"""Refresh the office PC's copy of McLabor from a NEWER backup file handed over by the client.

This is the receiving end of the one refresh channel this office has used so far without any server access:
a full backup of McLabor taken on the live server (the November 13 copy arrived this way). Running it:

  1. reads the backup header (database, origin server, backup time) and refuses anything that is not a full
     backup of McLabor from the same origin server as the current copy, or that is older than the current copy;
  2. RESTORE VERIFYONLY on the file;
  3. (only with --execute) restores it over the copy, then re-creates the read-only user, role, 288 column
     grants and 35 DENYs from tools/prod-check/proposed-grants.sql (STEP 2 onward; the login itself is server-level
     and survives), and checks the result (288/33 grants, 18 + 17 DENYs, no extra role);
  4. prints the row counts before and after and the agent command that brings the website up to date.

The restored data is REAL client data as of the backup time; the website's SYNC_SOURCE_LABEL should be updated to
the new snapshot date (docs/production/24 section 1). Nothing here contacts the live server.

    backend\\.venv\\Scripts\\python.exe tools\\staging\\refresh_copy_from_backup.py <file.bak>              (checks only)
    backend\\.venv\\Scripts\\python.exe tools\\staging\\refresh_copy_from_backup.py <file.bak> --execute    (restore)
Options: --server DEV-PC\\SQLEXPRESS (default: the local instance; or the value of the
environment variable MCLABOR_COPY_SERVER), --allow-older (re-restore the same or an older backup, e.g. a drill),
--expect-origin "LIVE-HOST\\SQLEXPRESS" (default: the origin of the current copy).
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[2]
GRANTS = ROOT / "tools" / "prod-check" / "proposed-grants.sql"
REPORTS = ROOT / "tools" / "prod-check" / "reports"
DATABASE = "McLabor"
KEY_TABLES = [("tblEmployee", "EmployeeID"), ("tblCustomer", "CustomerID"), ("tblProject", "ProjectID"),
              ("tblTracking", "TrackingID"), ("tblOfficeStaff", "OfficeStaffID")]
EXPECT_GRANTS, EXPECT_TABLES, EXPECT_DB_DENIES, EXPECT_COL_DENIES = 288, 33, 18, 17


class Log:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = path.open("w", encoding="utf-8")

    def __call__(self, line: str = "") -> None:
        print(line, flush=True)
        self.f.write(line + "\n"); self.f.flush()


def connect(server: str, database: str = "master") -> pyodbc.Connection:
    # Windows sign-in of the account running this script (an administrator of the office PC's own instance),
    # encrypted with the certificate verified: the copy's instance carries a certificate issued to the PC name.
    cs = (f"Driver={{ODBC Driver 17 for SQL Server}};Server={server};Database={database};Trusted_Connection=yes;"
          f"Encrypt=yes;TrustServerCertificate=no;Connection Timeout=15")
    return pyodbc.connect(cs, autocommit=True)


def header(cur: pyodbc.Cursor, bak: str) -> dict:
    cur.execute(f"RESTORE HEADERONLY FROM DISK = ?", bak)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    if len(rows) != 1:
        raise SystemExit(f"REFUSED: the file holds {len(rows)} backup sets; exactly one full backup is expected")
    return dict(zip(cols, rows[0]))


def lineage(cur: pyodbc.Cursor) -> tuple[dt.datetime | None, str | None, dt.datetime | None]:
    cur.execute("""SELECT TOP 1 bs.backup_start_date, bs.server_name, rh.restore_date
                   FROM msdb.dbo.restorehistory rh JOIN msdb.dbo.backupset bs ON bs.backup_set_id = rh.backup_set_id
                   WHERE rh.destination_database_name = ? ORDER BY rh.restore_date DESC""", DATABASE)
    row = cur.fetchone()
    return (row[0], row[1], row[2]) if row else (None, None, None)


def counts(server: str) -> dict[str, int]:
    out = {}
    with connect(server, DATABASE) as cn:
        cur = cn.cursor()
        for table, pk in KEY_TABLES:
            out[table] = cur.execute(f"SELECT COUNT([{pk}]) FROM dbo.[{table}]").fetchone()[0]
    return out


def grant_batches() -> list[str]:
    text = GRANTS.read_text(encoding="utf-8-sig")
    start = text.index(f"USE [{DATABASE}];")          # STEP 2: everything from the database user onward
    end = text.index("SET NOEXEC OFF;")
    body = text[start:end]
    batches = [b.strip() for b in re.split(r"(?im)^\s*GO\s*$", body)]
    return [b for b in batches if b and not re.fullmatch(r"(?s)(\s|--[^\n]*\n?)*", b)]


def check_grants(cur: pyodbc.Cursor) -> list[str]:
    problems = []
    g, t = cur.execute("""SELECT COUNT(*), COUNT(DISTINCT major_id) FROM sys.database_permissions
                          WHERE grantee_principal_id = DATABASE_PRINCIPAL_ID(N'mclabor_web_readonly')
                          AND class = 1 AND state = 'G' AND permission_name = 'SELECT'""").fetchone()
    if (g, t) != (EXPECT_GRANTS, EXPECT_TABLES):
        problems.append(f"SELECT grants {g} on {t} tables (expected {EXPECT_GRANTS} on {EXPECT_TABLES})")
    d0, d1 = cur.execute("""SELECT SUM(CASE WHEN class = 0 THEN 1 ELSE 0 END), SUM(CASE WHEN class = 1 THEN 1 ELSE 0 END)
                            FROM sys.database_permissions
                            WHERE grantee_principal_id = DATABASE_PRINCIPAL_ID(N'mclabor_web_readonly') AND state = 'D'""").fetchone()
    if (d0, d1) != (EXPECT_DB_DENIES, EXPECT_COL_DENIES):
        problems.append(f"DENYs {d0} database-level + {d1} column (expected {EXPECT_DB_DENIES} + {EXPECT_COL_DENIES})")
    extra = cur.execute("""SELECT r.name FROM sys.database_role_members rm JOIN sys.database_principals r ON r.principal_id = rm.role_principal_id
                           WHERE rm.member_principal_id = DATABASE_PRINCIPAL_ID(N'mclabor_web_read') AND r.name <> N'mclabor_web_readonly'""").fetchall()
    if extra:
        problems.append("unexpected roles: " + ", ".join(r[0] for r in extra))
    user_ok = cur.execute("SELECT COUNT(*) FROM sys.database_principals WHERE name = N'mclabor_web_read' AND type = 'S'").fetchone()[0]
    if user_ok != 1:
        problems.append("database user mclabor_web_read missing")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("backup", help="full path of the .bak file handed over by the client")
    ap.add_argument("--execute", action="store_true", help="actually restore (without it: checks only)")
    ap.add_argument("--allow-older", action="store_true", help="accept a backup not newer than the current copy")
    ap.add_argument("--server", default=os.environ.get("MCLABOR_COPY_SERVER") or f"{os.environ.get('COMPUTERNAME', '.')}\\SQLEXPRESS")
    ap.add_argument("--expect-origin", default=None, help="server name the backup must come from (default: the current copy's origin)")
    a = ap.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    log = Log(REPORTS / f"refresh-copy-{stamp}.txt")
    bak = str(Path(a.backup).resolve())
    log(f"Refresh of the office copy {a.server}/{DATABASE} from {bak}  ({'EXECUTE' if a.execute else 'CHECKS ONLY'})  {stamp}")
    if not Path(bak).is_file():
        log(f"REFUSED: file not found: {bak}"); return 2
    size_mb = Path(bak).stat().st_size / 1024 / 1024
    log(f"  file size: {size_mb:,.0f} MB")

    with connect(a.server) as cn:
        cur = cn.cursor()
        actual = cur.execute("SELECT @@SERVERNAME").fetchone()[0]
        if actual.lower() != a.server.lower():
            log(f"REFUSED: {a.server} answered as {actual}"); return 2
        edition, version = cur.execute("SELECT SERVERPROPERTY('Edition'), SERVERPROPERTY('ProductVersion')").fetchone()
        if "express" not in str(edition).lower():
            log(f"REFUSED: {actual} is {edition}; this script is for the office PC's Express copy only"); return 2
        cur_backup_date, cur_origin, cur_restore_date = lineage(cur)
        log(f"  current copy: data as of {cur_backup_date} from {cur_origin}, restored {cur_restore_date}")
        expect_origin = a.expect_origin or cur_origin
        if not expect_origin:
            log("REFUSED: the current copy has no restore lineage and --expect-origin was not given"); return 2

        h = header(cur, bak)
        log(f"  backup: database {h['DatabaseName']}, origin {h['ServerName']} ({h['MachineName']}), taken by {h['UserName']}, "
            f"{h['BackupStartDate']} -> {h['BackupFinishDate']}, type {h['BackupType']}, copy-only {h['IsCopyOnly']}, "
            f"checksums {h['HasBackupChecksums']}, SQL Server {h['SoftwareVersionMajor']}.{h['SoftwareVersionMinor']}.{h['SoftwareVersionBuild']}, "
            f"recovery model {h['RecoveryModel']}, compat {h['CompatibilityLevel']}")
        if h["DatabaseName"] != DATABASE:
            log(f"REFUSED: the backup is of database {h['DatabaseName']!r}, not {DATABASE}"); return 2
        if h["BackupType"] != 1:
            log("REFUSED: not a full database backup"); return 2
        if str(h["ServerName"]).lower() != expect_origin.lower():
            log(f"REFUSED: the backup comes from {h['ServerName']!r}; expected {expect_origin!r}"); return 2
        if int(h["SoftwareVersionMajor"]) > int(str(version).split(".")[0]):
            log(f"REFUSED: backup from SQL Server {h['SoftwareVersionMajor']}.x cannot be restored on {version}"); return 2
        newer = cur_backup_date is None or h["BackupStartDate"] > cur_backup_date
        if not newer and not a.allow_older:
            log(f"REFUSED: the backup ({h['BackupStartDate']}) is not newer than the current copy ({cur_backup_date}); "
                "use --allow-older only for a drill"); return 2
        if not newer:
            log("  NOTE: not newer than the current copy; proceeding because --allow-older was given (drill)")

        log("  RESTORE VERIFYONLY ...")
        cur.execute("RESTORE VERIFYONLY FROM DISK = ?", bak)
        while cur.nextset():
            pass
        log("  verify: the backup set is valid")

        cur.execute("SELECT name, physical_name FROM sys.master_files WHERE database_id = DB_ID(?)", DATABASE)
        files = {r[0]: r[1] for r in cur.fetchall()}
        cur.execute("RESTORE FILELISTONLY FROM DISK = ?", bak)
        bak_files = [(r[0], r[2]) for r in cur.fetchall()]
        moves = []
        for logical, kind in bak_files:
            target = files.get(logical)
            if not target:
                log(f"REFUSED: the backup's file {logical!r} has no counterpart in the current copy ({list(files)})"); return 2
            moves.append(f"MOVE N'{logical}' TO N'{target}'")
        log(f"  files: {', '.join(f'{l} -> {files[l]}' for l, _ in bak_files)}")

        before = counts(a.server)
        log("  row counts before: " + ", ".join(f"{t} {n:,}" for t, n in before.items()))

        if not a.execute:
            log()
            log("CHECKS PASSED. Nothing was changed. Re-run with --execute to restore this backup over the copy, re-apply the"
                " read-only grants and refresh the website through the agent.")
            return 0

        sessions = cur.execute("SELECT COUNT(*) FROM sys.dm_exec_sessions WHERE database_id = DB_ID(?) AND session_id <> @@SPID", DATABASE).fetchone()[0]
        log(f"  {sessions} other session(s) on the copy will be disconnected")
        t0 = time.time()
        cur.execute(f"ALTER DATABASE [{DATABASE}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
        try:
            sql = f"RESTORE DATABASE [{DATABASE}] FROM DISK = ? WITH REPLACE, RECOVERY, {', '.join(moves)}, STATS = 25"
            cur.execute(sql, bak)
            while cur.nextset():
                pass
        finally:
            try:
                cur.execute(f"ALTER DATABASE [{DATABASE}] SET MULTI_USER")
            except pyodbc.Error as e:
                log(f"  WARNING: could not set MULTI_USER: {e}")
        log(f"  restored in {time.time() - t0:.0f} s")

    with connect(a.server, DATABASE) as cn:
        cur = cn.cursor()
        batches = grant_batches()
        for b in batches:
            cur.execute(b)
            while cur.nextset():
                pass
        log(f"  read-only grants re-applied ({len(batches)} batches from {GRANTS.name}, STEP 2 onward)")
        problems = check_grants(cur)
        if problems:
            log("  GRANT CHECK FAILED: " + "; ".join(problems)); return 1
        log(f"  grant check: {EXPECT_GRANTS} SELECT column grants on {EXPECT_TABLES} tables, {EXPECT_DB_DENIES} + {EXPECT_COL_DENIES} DENYs, no extra role")

    after = counts(a.server)
    log("  row counts after:  " + ", ".join(f"{t} {n:,}" for t, n in after.items()))
    with connect(a.server) as cn:
        d, o, r = lineage(cn.cursor())
        log(f"  copy now: data as of {d} from {o}, restored {r}")
    log()
    log("DONE. Next: tools\\sync\\run-sync.ps1 -EnvFile <agent settings> (the agent updates only the rows that changed), then"
        " the reconcile; and set the website's SYNC_SOURCE_LABEL to the new snapshot date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
