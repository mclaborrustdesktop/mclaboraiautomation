"""Developer tool: turn Access SaveAsText report exports into the JSON layouts the website's report
engine renders (backend/app/_data/reports/<report>.json).

    backend\\.venv\\Scripts\\python.exe tools\\access-export\\build_report_layouts.py <export-dir> rptInvoice rptTimesheet ...

The exports come from a private copy of the office front end (SaveAsText acReport, design only - no
data). Geometry is converted from twips to CSS pixels (1 px = 15 twips); colors from Access BGR longs.
Only layout/design properties are kept; the VBA code-behind is ported by hand in app/access_reports.py.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "backend" / "app" / "_data" / "reports"

CONTROL_TYPES = {"Label", "TextBox", "Line", "Rectangle", "CheckBox", "Subreport", "Image", "PageBreak", "ComboBox"}
SECTION_TYPES = {"Section", "PageHeader", "PageFooter", "FormHeader", "FormFooter", "BreakHeader", "BreakFooter"}
KEEP = ("Name", "Caption", "ControlSource", "Format", "DecimalPlaces", "FontSize", "FontWeight", "FontItalic",
        "FontUnderline", "FontName", "TextAlign", "BackStyle", "BorderStyle", "BorderWidth", "CanGrow", "CanShrink",
        "HideDuplicates", "RunningSum", "SourceObject", "LinkChildFields", "LinkMasterFields", "LineSlant", "Visible",
        "SpecialEffect", "OldBorderStyle", "Vertical", "ForeColor", "BackColor", "BorderColor")


# Access system / theme pseudo-colors seen in the office reports
SYSTEM_COLORS = {-2147483607: "#ffffff", -2147483640: "#000000", -2147483643: "#ffffff", -2147483630: "#000000"}


def color(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    if n < 0:
        return SYSTEM_COLORS.get(n)  # other system colors: the renderer uses its default
    return "#%02x%02x%02x" % (n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF)


def parse(path: Path) -> dict:
    raw_bytes = path.read_bytes()
    text = raw_bytes.decode("utf-16") if raw_bytes[:2] in (bytes([0xFF, 0xFE]), bytes([0xFE, 0xFF])) else raw_bytes.decode("utf-8", errors="replace")
    lines = text.splitlines()
    root = {"type": "Root", "props": {}, "children": []}
    stack = [root]
    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        if line.startswith("CodeBehindForm"):
            break
        m = re.match(r"Begin\s*(\w*)$", line)
        if m:
            node = {"type": m.group(1) or "?", "props": {}, "children": []}
            stack[-1]["children"].append(node)
            stack.append(node)
            i += 1
            continue
        if line == "End":
            if len(stack) > 1:
                stack.pop()
            i += 1
            continue
        m = re.match(r"(\w+)\s*=\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2)
            if val == "Begin":  # a binary property block
                depth = 1
                i += 1
                while i < len(lines) and depth:
                    t = lines[i].strip()
                    if t == "End":
                        depth -= 1
                    elif t.endswith("= Begin"):
                        depth += 1
                    i += 1
                continue
            if val.startswith('"'):
                val = val[1:-1] if val.endswith('"') and len(val) > 1 else val[1:]
                while i + 1 < len(lines) and lines[i + 1].strip().startswith('"'):
                    i += 1
                    val += lines[i].strip()[1:-1] if lines[i].strip().endswith('"') else lines[i].strip()[1:]
                val = val.replace('\\"', '"')
                val = val.replace("\\015\\012", "\n").replace("\\012", "\n")  # SaveAsText writes CR LF as \015\012
            stack[-1]["props"][key] = val
        i += 1
    return root


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def px(props: dict, key: str) -> int:
    """Left/Top/Width/Height in px. SaveAsText omits a property left at its default; the
    LayoutCached* values are then used - LayoutCachedWidth/Height are the RIGHT/BOTTOM edges."""
    v = _int(props.get(key))
    if v is None:
        cached = _int(props.get("LayoutCached" + key))
        if cached is not None and key in ("Width", "Height"):
            start = _int(props.get("LayoutCached" + ("Left" if key == "Width" else "Top"))) or 0
            v = cached - start
        else:
            v = cached if cached is not None else 0
    return round(v / 15)


def build(path: Path) -> dict:
    root = parse(path)
    rep = next(c for c in root["children"] if c["type"] == "Report")
    p = rep["props"]
    out = {"name": path.name.split(".")[0], "record_source": p.get("RecordSource"), "width": px(p, "Width"),
           "groups": [], "sections": []}
    def find(node, types):
        for ch in node["children"]:
            if ch["type"] in types:
                yield ch
            elif ch["type"] not in SECTION_TYPES and ch["type"] not in CONTROL_TYPES:
                yield from find(ch, types)

    for c in find(rep, {"BreakLevel"}):
        if c["type"] == "BreakLevel":
            g = c["props"]
            out["groups"].append({"source": g.get("ControlSource"), "header": g.get("GroupHeader") == "NotDefault",
                                  "footer": g.get("GroupFooter") == "NotDefault", "desc": g.get("SortOrder") == "NotDefault",
                                  "group_on": g.get("GroupOn"), "interval": g.get("GroupInterval")})
    # per-type control defaults (the report-level "Begin Label ... End" blocks outside any section)
    out["defaults"] = {}
    for c in find(rep, CONTROL_TYPES):
        d = {k: c["props"][k] for k in KEEP if k in c["props"]}
        for k in ("ForeColor", "BackColor", "BorderColor"):
            if k in d:
                d[k.replace("Color", "").lower()] = color(d.pop(k))
        out["defaults"][c["type"]] = d
    for c in find(rep, SECTION_TYPES):
        sp = c["props"]
        sec = {"kind": c["type"], "name": sp.get("Name"), "h": px(sp, "Height"), "visible": sp.get("Visible") != "NotDefault",
               "level": int(sp.get("BreakLevel", 0) or 0), "force_new_page": int(sp.get("ForceNewPage", 0) or 0),
               "can_grow": sp.get("CanGrow") == "NotDefault", "back": color(sp.get("BackColor")), "controls": []}

        def walk(node, parent=None):
            for ch in node["children"]:
                if ch["type"] in CONTROL_TYPES:
                    cp = ch["props"]
                    ctl = {"t": ch["type"], "x": px(cp, "Left"), "y": px(cp, "Top"), "w": px(cp, "Width"), "h": px(cp, "Height"),
                           "fore": color(cp.get("ForeColor")), "back": color(cp.get("BackColor")), "border": color(cp.get("BorderColor"))}
                    for k in KEEP:
                        if k in cp and k not in ("ForeColor", "BackColor", "BorderColor"):
                            ctl[k] = cp[k]
                    for k in ("fore", "back", "border"):
                        if ctl[k] is None:
                            del ctl[k]
                    if parent:
                        ctl["parent"] = parent   # an attached label: shown/hidden with its control
                    sec["controls"].append(ctl)
                    walk(ch, cp.get("Name"))
                else:
                    walk(ch, parent)
        walk(c)
        out["sections"].append(sec)
    return out


def main(argv: list[str]) -> int:
    src = Path(argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    for name in argv[2:]:
        f = next((x for x in (src / f"{name}.rpt.u8.txt", src / f"{name}.rpt.txt") if x.exists()), None)
        if f is None:
            print(f"MISSING {name}")
            continue
        lay = build(f)
        (OUT / f"{name}.json").write_text(json.dumps(lay, indent=1), encoding="utf-8")
        n = sum(len(s["controls"]) for s in lay["sections"])
        print(f"{name}: {len(lay['sections'])} sections, {len(lay['groups'])} group levels, {n} controls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
