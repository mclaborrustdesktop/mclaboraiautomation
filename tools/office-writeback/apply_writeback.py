"""The office write-back applier - the authorized mechanism that applies website-queued tracking
changes to the office SQL Server. The WEBSITE never writes the office database; this tool runs ON
the office PC, under office control.

Flow (see backend/app/webstore.WebWriteQueue):
 1. The search-only website, with WRITEBACK_QUEUE=true, queues an administrator's tracking edit.
 2. This tool fetches the pending queue from the website with the staff PC's upload key.
 3. DRY-RUN by default: it prints exactly what each entry would change. With --apply it executes,
    one transaction per entry, writing a BACKUP of each touched row (JSON lines) before any change.
 4. Each entry is marked back on the website as applied / failed / skipped, with the result text.
 5. The next synchronization run brings the change into the website mirror.

Usage (office PC):
  python apply_writeback.py --site https://frontend-production-f142ea42.up.railway.app ^
      --conn "DSN=McLabor;Trusted_Connection=yes"            (dry-run: show only)
  ... --apply                                                 (execute + backup + mark)
The upload key comes from --key or the MCLABOR_UPLOAD_KEY environment variable.

Only tblTracking is accepted, and only plain field updates / inserts / deletes - anything else is
marked 'skipped'. Allowed columns are the approved sync columns for tblTracking.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.request

ALLOWED_TABLE = "tblTracking"
# the approved tracking columns an edit may touch (matches backend TrackingUpdate)
ALLOWED_FIELDS = {
    "CustomerID", "EmployeeID", "ProjectID", "WeekEndingDate", "PayrollCoOnSiteID",
    "PayRate", "OTPayRate", "BillRate", "BillRateOT",
    "SatHours", "SunHours", "MonHours", "TueHours", "WedHours", "ThuHours", "FriHours",
    "SatStatusFlagID", "SunStatusFlagID", "MonStatusFlagID", "TueStatusFlagID",
    "WedStatusFlagID", "ThuStatusFlagID", "FriStatusFlagID",
    "WCC", "Grade", "HoursNote", "DirectionsSentEmail", "DirectionsSentText",
    "DirVerified", "PayrollInfoSent", "Placeholder",
    "RegularHours", "PayrollChangeColor", "HLinkTimesheetColor", "HLinkTimesheetColorCV", "HLinkTimesheet", "HLinkTimesheetCV", "WCCDesc", "GradeChange", "WccCode", "WccTracking", "CoExpHealthInsPerHr", "CoExpTravelPerHr", "CoExpSchoolingPerHr", "CoExpToolsPerHr", "CoExpSpare1PerHr", "CoExpSpare2PerHr", "CoExpParkingPerHr", "AgencyReferralRatePerHr", "EmployeeReferralRatePerHr"
}


def http(site: str, key: str, path: str, method: str = "GET", body: dict | None = None) -> dict:
    req = urllib.request.Request(site.rstrip("/") + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-Upload-Key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode() or "{}")


def plan_entry(entry: dict) -> tuple[str, str, list] | tuple[None, str, None]:
    """Returns (sql, description, params) for one queue entry, or (None, reason, None) to skip."""
    if entry["table"] != ALLOWED_TABLE:
        return None, f"table {entry['table']} is not allowed", None
    payload = json.loads(entry["payload"]) if entry.get("payload") else {}
    payload.pop("expected_version", None)
    fields = {k: v for k, v in payload.items() if k in ALLOWED_FIELDS}
    unknown = set(payload) - set(fields)
    if unknown:
        return None, f"unknown fields refused: {sorted(unknown)}", None
    if entry["method"] in ("PUT", "PATCH"):
        if not entry.get("record_id"):
            return None, "update without a record id", None
        if not fields:
            return None, "nothing to update", None
        sets = ", ".join(f"[{k}] = ?" for k in fields)
        return (f"UPDATE {ALLOWED_TABLE} SET {sets} WHERE TrackingID = ?",
                f"update #{entry['record_id']}: {fields}", list(fields.values()) + [entry["record_id"]])
    if entry["method"] == "DELETE":
        if not entry.get("record_id"):
            return None, "delete without a record id", None
        return (f"DELETE FROM {ALLOWED_TABLE} WHERE TrackingID = ?",
                f"delete #{entry['record_id']}", [entry["record_id"]])
    if entry["method"] == "POST":
        if not fields:
            return None, "insert without fields", None
        cols = ", ".join(f"[{k}]" for k in fields)
        qs = ", ".join("?" for _ in fields)
        return (f"INSERT INTO {ALLOWED_TABLE} ({cols}) VALUES ({qs})",
                f"insert: {fields}", list(fields.values()))
    return None, f"method {entry['method']} is not allowed", None


def backup_row(conn, record_id: int, backup_path: str) -> None:
    cur = conn.cursor()
    cur.execute(f"SELECT * FROM {ALLOWED_TABLE} WHERE TrackingID = ?", (record_id,))
    row = cur.fetchone()
    if row is None:
        return
    cols = [d[0] for d in cur.description]
    with open(backup_path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "TrackingID": record_id,
                            "row": {c: str(v) for c, v in zip(cols, row)}}) + "\n")


def apply_entries(entries: list[dict], conn, apply: bool, backup_path: str,
                  mark=None) -> list[tuple[int, str, str]]:
    """Applies (or dry-runs) the entries against the given DB-API connection. Returns results.
    ``mark(id, status, result)`` reports each outcome; separated out so tests can pass their own."""
    results = []
    for e in entries:
        sql, desc, params = plan_entry(e)
        if sql is None:
            results.append((e["id"], "skipped", desc))
            if mark:
                mark(e["id"], "skipped", desc)
            continue
        print(f"  #{e['id']} {desc}")
        if not apply:
            results.append((e["id"], "dry-run", desc))
            continue
        try:
            if e.get("record_id") and e["method"] in ("PUT", "PATCH", "DELETE"):
                backup_row(conn, e["record_id"], backup_path)
            cur = conn.cursor()
            cur.execute(sql, params)
            conn.commit()
            results.append((e["id"], "applied", desc))
            if mark:
                mark(e["id"], "applied", desc[:300])
        except Exception as exc:  # noqa: BLE001 - one failure never stops the rest
            conn.rollback()
            results.append((e["id"], "failed", f"{type(exc).__name__}: {exc}"))
            if mark:
                mark(e["id"], "failed", f"{type(exc).__name__}: {str(exc)[:250]}")
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--site", required=True, help="the website address")
    ap.add_argument("--key", default=os.environ.get("MCLABOR_UPLOAD_KEY", ""), help="the staff PC's upload key")
    ap.add_argument("--conn", required=True, help="pyodbc connection string to the office SQL Server")
    ap.add_argument("--apply", action="store_true", help="execute the changes (default: dry-run, show only)")
    ap.add_argument("--backup", default="writeback-backup.jsonl", help="backup file for touched rows")
    ap.add_argument("--watch", type=int, metavar="SECONDS", default=0,
                    help="keep running: poll the queue every SECONDS (e.g. 60) instead of one pass")
    args = ap.parse_args()
    if not args.key:
        print("No upload key (--key or MCLABOR_UPLOAD_KEY).")
        return 2
    if args.watch:
        import time

        print(f"watch mode: polling every {args.watch}s (Ctrl+C stops; {'APPLYING' if args.apply else 'dry-run'})")
        while True:
            code = run_once(args)
            if code == 2:
                return code
            time.sleep(max(10, args.watch))
    return run_once(args)


def run_once(args) -> int:
    pending = http(args.site, args.key, "/api/sync/writeback")["items"]
    print(f"{len(pending)} pending write-back entr{'y' if len(pending) == 1 else 'ies'}"
          + ("" if args.apply else "  (DRY-RUN - nothing is changed; add --apply to execute)"))
    if not pending:
        return 0
    import pyodbc  # the office PC has the SQL Server ODBC driver

    conn = pyodbc.connect(args.conn)
    try:
        mark = (lambda i, st, res: http(args.site, args.key, f"/api/sync/writeback/{i}/mark", "POST",
                                        {"status": st, "result": res})) if args.apply else None
        results = apply_entries(pending, conn, args.apply, args.backup, mark)
    finally:
        conn.close()
    for rid, st, res in results:
        print(f"  #{rid}: {st} - {res[:120]}")
    return 0 if all(st != "failed" for _, st, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
