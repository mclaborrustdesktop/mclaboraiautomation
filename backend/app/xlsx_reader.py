"""Minimal .xlsx reader (standard library only): the FIRST worksheet as rows of cell values, like Access
DoCmd.TransferSpreadsheet acImport ... HasFieldNames:=True reads it. Numbers come back as float, text as str, booleans as
bool, empty cells as None. Used by the This Week imports (Import Hours, Import to Update Hunter)."""
from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "pr": "http://schemas.openxmlformats.org/package/2006/relationships"}


class XlsxError(ValueError):
    pass


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def first_sheet_rows(data: bytes) -> list[list]:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise XlsxError("The file is not an Excel workbook (.xlsx).") from e
    sheet = wb.find("m:sheets/m:sheet", NS)
    if sheet is None:
        raise XlsxError("The workbook has no worksheet.")
    rid = sheet.get(f"{{{NS['r']}}}id")
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = next((r.get("Target") for r in rels.findall("pr:Relationship", NS) if r.get("Id") == rid), None)
    if target is None:
        raise XlsxError("The workbook has no worksheet.")
    path = target.lstrip("/") if target.startswith("/") else "xl/" + target
    shared: list[str] = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    ws = ET.fromstring(z.read(path))
    rows: dict[int, dict[int, object]] = {}
    for r in ws.iter(f"{{{NS['m']}}}row"):
        rn = int(r.get("r")) - 1
        for c in r.findall("m:c", NS):
            t, v = c.get("t"), c.find("m:v", NS)
            if t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
            elif v is None or v.text is None:
                continue
            elif t == "s":
                val = shared[int(v.text)]
            elif t == "b":
                val = v.text == "1"
            elif t in ("str", "e"):
                val = v.text
            else:
                try:
                    val = float(v.text)
                except ValueError:
                    val = v.text
            rows.setdefault(rn, {})[_col(c.get("r"))] = val
    if not rows:
        return []
    width = max(max(r) for r in rows.values()) + 1
    return [[rows.get(i, {}).get(j) for j in range(width)] for i in range(max(rows) + 1)]
