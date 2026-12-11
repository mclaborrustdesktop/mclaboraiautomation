"""Build the upload list (docs.csv) for tools/office-docs/upload_docs.py from an approved office export.

The Access This Week screen opens the file named in tblCustomer.HLink<doc><suffix> (Open Contract / W-9 / WC / GL). This
tool reads those link columns from an export written by tools/access-export/Export-ApprovedTables.ps1 (approved columns
only), turns each link into a file path, checks that the file exists and is within the website's limits, and writes

    docs.csv         entity,entity_id,kind,path      - the files that are ready to upload
    docs-report.csv  every link with its outcome     - missing file, too large, unsupported type, no link target

Nothing is uploaded here and no file content is read (existence and size only). Run it ON THE OFFICE PC, where the paths
in the links resolve.

    python build_docs_csv.py --export <export folder> --out <folder> [--customers this-week|all] [--limit N]

--customers this-week (default) keeps the customers that have assignments in the newest week of the export and the
customers they point to as flagship: those are the documents the screen can ask for today. `all` takes every customer
with a link.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

DOCS = {"contract": "HLinkSalesContract", "w9": "HLinkW9", "wc": "HLinkWCxDate", "gl": "HLinkGLxDate"}
SUFFIXES = ("", "AMP", "HDE", "HSG", "IPG", "ISG", "MLS", "T_R")
MAX_BYTES = 10 * 1024 * 1024
TYPES = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif", ".doc", ".docx", ".xls", ".xlsx", ".msg", ".txt", ".htm", ".html"}


def link_target(value: str | None) -> str | None:
    """An Access Hyperlink value is  display#address#subaddress#screentip ; a plain path is taken as it is.
    (HLink* are text columns here, written by the Hyperlinks button: the address part is the file.)"""
    v = (value or "").strip()
    if not v:
        return None
    if "#" in v:
        parts = v.split("#")
        addr = parts[1].strip() if len(parts) > 1 else ""
        v = addr or parts[0].strip()
    v = v.strip().strip('"')
    if v.lower().startswith("file:"):
        v = v[5:].lstrip("/").replace("/", "\\")
        if not v.startswith("\\\\") and not (len(v) > 1 and v[1] == ":"):
            v = "\\\\" + v
    return v or None


def read_table(export: Path, name: str):
    f = export / "tables" / f"{name}.jsonl.gz"
    with gzip.open(f, "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def root_of(path: str) -> str:
    p = path.replace("/", "\\")
    if p.startswith("\\\\"):
        bits = p[2:].split("\\")
        return "\\\\" + "\\".join(bits[:2])
    return p[:3] if len(p) > 2 and p[1] == ":" else "(relative)"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--customers", choices=("this-week", "all"), default="this-week")
    ap.add_argument("--limit", type=int, default=0, help="stop after N ready files (a first small batch)")
    ap.add_argument("--show-roots", action="store_true", help="print the share roots the links point to (names of shares only)")
    ap.add_argument("--face-sheets", action="store_true",
                    help="ALSO list the Employee Face Sheet of each employee assigned in the newest week (personal documents: "
                         "the website accepts them only where face sheets are enabled with individual staff sign-in)")
    a = ap.parse_args(argv)
    export = a.export
    if (export / "latest.txt").exists():
        export = export / (export / "latest.txt").read_text(encoding="utf-8-sig").strip()
    man = json.loads((export / "manifest.json").read_text(encoding="utf-8-sig"))
    a.out.mkdir(parents=True, exist_ok=True)

    wanted: set[int] | None = None
    if a.customers == "this-week":
        newest, ids = None, set()
        for t in read_table(export, "tblTracking"):
            w = (t.get("WeekEndingDate") or "")[:10]
            if not w:
                continue
            if newest is None or w > newest:
                newest, ids = w, set()
            if w == newest and t.get("CustomerID") is not None:
                ids.add(t["CustomerID"])
        wanted = ids
        print(f"newest week in the export: {newest}; customers with assignments: {len(ids)}")

    customers = list(read_table(export, "tblCustomer"))
    if wanted is not None:
        flag = {c["CustomerID"]: c.get("FlagshipCustomerID") for c in customers}
        wanted |= {flag[i] for i in list(wanted) if flag.get(i)}
    ready, report, outcome, roots, exts = [], [], Counter(), Counter(), Counter()
    for c in customers:
        if wanted is not None and c["CustomerID"] not in wanted:
            continue
        for kind, col in DOCS.items():
            for sx in SUFFIXES:
                raw = c.get(f"{col}{sx}")
                if raw is None or not str(raw).strip():
                    continue
                k = kind + (f"-{sx}" if sx else "")
                path = link_target(str(raw))
                if not path:
                    res = "no link target"
                else:
                    roots[root_of(path)] += 1
                    p = Path(path)
                    exts[p.suffix.lower() or "(none)"] += 1
                    try:
                        if not p.is_file():
                            res = "file not found from this PC"
                        elif p.suffix.lower() not in TYPES:
                            res = "unsupported file type"
                        elif p.stat().st_size > MAX_BYTES:
                            res = "larger than 10 MB"
                        elif p.stat().st_size == 0:
                            res = "empty file"
                        else:
                            res = "ready"
                    except OSError as exc:
                        res = f"cannot be checked ({type(exc).__name__})"
                outcome[res] += 1
                report.append({"entity": "customer", "entity_id": c["CustomerID"], "kind": k, "path": path or "", "result": res})
                if res == "ready" and (not a.limit or len(ready) < a.limit):
                    ready.append({"entity": "customer", "entity_id": c["CustomerID"], "kind": k, "path": path})
    if a.face_sheets:
        # basMcLabor.PopulateFileReplaceEmployee on tblPopulateFile 'Employee Face Sheet':
        #   <EmployeeFolder>\09 <EmployeeFullName> Employee Face Sheet.xlsx ; full name = Trim(First & " " & Last & " " & Middle)
        newest, emp_ids = None, set()
        for t in read_table(export, "tblTracking"):
            w = (t.get("WeekEndingDate") or "")[:10]
            if w and (newest is None or w > newest):
                newest, emp_ids = w, set()
            if w == newest and t.get("EmployeeID") is not None:
                emp_ids.add(t["EmployeeID"])
        fs = Counter()
        for e in read_table(export, "tblEmployee"):
            if e["EmployeeID"] not in emp_ids:
                continue
            folder = e.get("EmployeeFolder")
            if folder is None:
                fs["no employee folder"] += 1
                continue
            full = f"{e.get('EmFirstName') or ''} {e.get('EmLastName') or ''} {e.get('EmMiddle') or ''}".strip()
            path = f"{folder}\\09 {full} Employee Face Sheet.xlsx"
            try:
                p = Path(path)
                res = "ready" if p.is_file() and 0 < p.stat().st_size <= MAX_BYTES else ("file not found from this PC" if not p.is_file() else "empty or larger than 10 MB")
            except OSError as exc:
                res = f"cannot be checked ({type(exc).__name__})"
            fs[res] += 1
            report.append({"entity": "employee", "entity_id": e["EmployeeID"], "kind": "facesheet", "path": path, "result": res})
            if res == "ready":
                ready.append({"entity": "employee", "entity_id": e["EmployeeID"], "kind": "facesheet", "path": path})
        print(f"employee face sheets (assigned in {newest}: {len(emp_ids)} employees): {dict(fs)}")
    for name, rows, cols in (("docs.csv", ready, ["entity", "entity_id", "kind", "path"]), ("docs-report.csv", report, ["entity", "entity_id", "kind", "path", "result"])):
        with (a.out / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    print(f"export {export.name} ({man.get('source_label')}); customers considered: {len(wanted) if wanted is not None else len(customers)}")
    print(f"links found: {len(report)}; outcome: {dict(outcome)}")
    print(f"file types: {dict(exts.most_common(8))}")
    if a.show_roots:
        print(f"share roots: {dict(roots.most_common(8))}")
    print(f"docs.csv: {len(ready)} file(s) ready -> {a.out / 'docs.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
