"""Office-side document synchronization for the MC Labor website.

The Access Weekly Tracking screen opens office files: the customer's W-9, WC and GL certificates
and contract (the HLink columns and the per-customer folders), and timesheet files per assignment.
This tool uploads those files to the website's protected document store (webstore.WebDocument)
over the same staff upload key the sync agent uses, so the website's Open W-9 / Open WC / Open GL /
Open Contract buttons serve the real documents to signed-in staff.

Run it ON THE OFFICE PC next to the files. Dry-run by default; nothing is sent without --apply.

Input: a CSV mapping with the columns  entity,entity_id,kind,path
    entity    customer | tracking
    entity_id the CustomerID or TrackingID the document belongs to
    kind      w9 | wc | gl | contract | timesheet; a customer kind may carry the payroll-company suffix
              of the office HLink column (w9-IPG, contract-T_R, ...); GS = no suffix
    path      the file on the office drive

Example:
    python upload_docs.py --site https://<site> --key-file upload.key --csv docs.csv          # plan only
    python upload_docs.py --site https://<site> --key-file upload.key --csv docs.csv --apply  # upload

The CSV can be exported from Access (the HLink columns) or written by hand. Files over 10 MB are
refused by the website; PDFs and images pass through unchanged.
"""
from __future__ import annotations

import argparse
import csv
import mimetypes
import sys
import urllib.parse
import urllib.request
from pathlib import Path

KINDS = ("w9", "wc", "gl", "contract", "timesheet", "timesheetcv", "facesheet")
ENTITY_KINDS = {"customer": ("w9", "wc", "gl", "contract"), "tracking": ("timesheet", "timesheetcv"), "employee": ("facesheet",)}
SUFFIXES = ("AMP", "HDE", "HSG", "IPG", "ISG", "MLS", "T_R")


def load_rows(csv_path: Path) -> list[dict]:
    rows = []
    with csv_path.open(newline="", encoding="utf-8-sig") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=2):
            entity = (row.get("entity") or "").strip().lower()
            kind = (row.get("kind") or "").strip()
            kind = kind.split("-")[0].lower() + ("-" + kind.split("-", 1)[1].upper() if "-" in kind else "")
            path = Path((row.get("path") or "").strip())
            try:
                entity_id = int((row.get("entity_id") or "").strip())
            except ValueError:
                print(f"  line {i}: entity_id is not a number - skipped"); continue
            base, _, sfx = kind.partition("-")   # customer documents per payroll-company suffix: w9-IPG, contract-T_R ...
            if base not in ENTITY_KINDS.get(entity, ()) or (sfx and (entity != "customer" or sfx.upper() not in SUFFIXES)):
                print(f"  line {i}: unknown entity/kind {entity}/{kind} - skipped"); continue
            rows.append({"entity": entity, "entity_id": entity_id, "kind": kind, "path": path, "line": i})
    return rows


def saved_upload_key() -> str:
    """The key saved by Upload-Export.ps1 -SaveKey: %LOCALAPPDATA%\\MCLabor\\upload-key.bin, Windows DPAPI (machine scope)
    with the PC-bound entropy that script uses. Decrypted in memory only."""
    import ctypes
    import ctypes.wintypes as wt
    import os

    path = Path(os.environ["LOCALAPPDATA"]) / "MCLabor" / "upload-key.bin"
    if not path.exists():
        raise SystemExit("No upload key saved on this PC yet: run 0-Save-upload-key.cmd first.")

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(b: bytes) -> BLOB:
        buf = ctypes.create_string_buffer(b, len(b))
        return BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))

    data = path.read_bytes()
    entropy = ("MC Labor export upload key for " + os.environ["COMPUTERNAME"].upper()).encode("utf-8")
    src, ent, out = blob(data), blob(entropy), BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0, ctypes.byref(out)):
        raise SystemExit("The saved upload key could not be read on this PC (it only works on the PC and account that saved it).")
    try:
        return ctypes.string_at(out.pbData, out.cbData).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", required=True, help="The website, e.g. https://frontend-production-....up.railway.app")
    ap.add_argument("--key-file", help="File holding the staff upload key (same as the sync agent)")
    ap.add_argument("--saved-key", action="store_true",
                    help="Use the key this PC already saved for the export upload (0-Save-upload-key.cmd); it is never shown")
    ap.add_argument("--csv", required=True, help="The mapping CSV (entity,entity_id,kind,path)")
    ap.add_argument("--apply", action="store_true", help="Actually upload. Without it: plan only.")
    args = ap.parse_args()

    if args.saved_key:
        key = saved_upload_key()
    elif args.key_file:
        key = Path(args.key_file).read_text(encoding="utf-8").strip()
    else:
        ap.error("give --key-file or --saved-key")
    rows = load_rows(Path(args.csv))
    print(f"{len(rows)} document(s) in the plan; {'UPLOADING' if args.apply else 'DRY RUN - nothing is sent'}")

    ok = missing = failed = 0
    for r in rows:
        if not r["path"].is_file():
            print(f"  line {r['line']}: MISSING file {r['path']}"); missing += 1; continue
        size = r["path"].stat().st_size
        if size > 10 * 1024 * 1024:
            print(f"  line {r['line']}: {r['path'].name} is over 10 MB - skipped"); failed += 1; continue
        url = (f"{args.site.rstrip('/')}/api/sync/documents/{r['entity']}/{r['entity_id']}/{r['kind']}"
               f"?filename={urllib.parse.quote(r['path'].name)}")
        if not args.apply:
            print(f"  would upload {r['path'].name} ({size} bytes) -> {r['entity']}/{r['entity_id']}/{r['kind']}")
            ok += 1
            continue
        ctype = mimetypes.guess_type(r["path"].name)[0] or "application/octet-stream"
        req = urllib.request.Request(url, data=r["path"].read_bytes(), method="PUT",
                                     headers={"X-Upload-Key": key, "Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                print(f"  uploaded {r['path'].name} -> {r['entity']}/{r['entity_id']}/{r['kind']} ({resp.status})")
                ok += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  FAILED {r['path'].name}: {exc}"); failed += 1
    print(f"done: {ok} ok, {missing} missing, {failed} failed")
    return 0 if failed == 0 and missing == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
