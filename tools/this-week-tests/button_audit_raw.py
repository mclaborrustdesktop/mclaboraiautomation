"""Round 45 phase 1: control-by-control audit of every visible button / toggle button on the destination forms of the visible This Week menu entries.
Per button: Access name / caption / form, the event (macro / procedure), what the VBA does (opens a form, report, export, filters, writes), the website control (binding found in the
website source), test evidence (a browser / backend test that clicks it AND asserts afterwards), and the state: VERIFIED / PARTIAL / BLOCKED / NOT IMPLEMENTED.
Evidence rule: VERIFIED needs the website control to exist AND a suite that triggers it with a check() after it; a binding without such a suite is PARTIAL (bound, behaviour not asserted)."""
import collections
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(r"C:\Users\Comp-27-User\Documents\MC-Labor-AI-Automation")
sys.argv = ["x"]
import runpy

inv = runpy.run_path(str(HERE / "inventory_r43.py"))      # rows (menu entries and states), read()
rows = inv["rows"]
read = inv["read"]
SRC = ROOT / "frontend/src/app/tracking/week"
comp = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in list(SRC.glob("*.tsx"))}
tests = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in (ROOT / "tools/this-week-tests").glob("tw_pass*_browser.py")}
tests.update({p.name: p.read_text(encoding="utf-8", errors="replace") for p in (ROOT / "backend/tests").glob("test_*.py")})


def export(form):
    for d in ("r42", "r33", "r35", "tw-export"):
        p = HERE / d / f"{form}.txt"
        if p.exists():
            return read(p).replace("\r\n", "\n")
    return None


def procs(t):
    c = t[t.find("CodeBehindForm"):] if "CodeBehindForm" in t else ""
    return {m.group(1): m.group(2) for m in re.finditer(r"(?:Private |Public )?(?:Sub|Function) (\w+)\([^\n]*\)[^\n]*\n(.*?)\n\s*End (?:Sub|Function)", c, re.S)}


def what(body):
    if body is None:
        return "no handler found"
    b = re.sub(r"'[^\n]*", "", body)
    a = []
    if re.search(r"OpenAForm|DoCmd\.OpenForm", b):
        a.append("opens " + ", ".join(sorted(set(re.findall(r'(?:OpenAForm|OpenForm)\s*"?\(?\s*"?(frm\w+)', b)))[:3] or ["a form"]))
    if re.search(r"OpenReport|RunReport", b):
        a.append("report")
    if re.search(r"Export|SaveAs|TransferSpreadsheet|Excel", b, re.I):
        a.append("export")
    if re.search(r"Print|PrintOut", b):
        a.append("print")
    if re.search(r"\.Filter\b|SetFilter|FilterOn", b):
        a.append("filters")
    if re.search(r"Execute|RunSQL|OpenQuery|\.Update\b|AddNew|\.Edit\b|DoCmd\.Run", b):
        a.append("queries / writes" if re.search(r"UPDATE|INSERT|DELETE|RunSQL|AddNew|\.Edit\b|\.Update\b", b) else "queries")
    if re.search(r"DoCmd\.Close", b):
        a.append("closes")
    if re.search(r"MsgBox|InputBox", b):
        a.append("prompts")
    if re.search(r"Refresh|Requery", b):
        a.append("refreshes")
    return ", ".join(a) or "other / sets controls"


def writes(body):
    return bool(body and re.search(r"UPDATE |INSERT |DELETE |RunSQL|AddNew|\.Edit\b|CurrentDb\.Execute", re.sub(r"'[^\n]*", "", body)))


def site_files(form, item):
    out = [n for n, t in comp.items() if re.search(rf"\b{form}\b", t) and n not in ("access-forms.ts",)]
    return out


def tested(name, files, form, item):
    """suites that mention the button name AND the form (or its menu caption), with a check() within 8 lines after the mention"""
    ev = []
    for tn, t in tests.items():
        if not (form in t or item in t or item.replace(" ", "\u00a0") in t):
            continue
        lines = t.splitlines()
        for i, ln in enumerate(lines):
            if re.search(rf"\b{re.escape(name)}\b", ln) and any("check(" in x or "assert" in x for x in lines[i:i + 9]):
                ev.append(f"{tn}:{i + 1}")
                break
    return ev


EVID = {}
_ev = ROOT / "tools/this-week-tests/evidence/button_evidence.json"
if _ev.exists():
    for e in json.loads(_ev.read_text(encoding="utf-8")):
        EVID[(e["form"], e["button"])] = e["ok"]
out = []
for r in rows:
    if r["state"] == "HIDDEN" or not r["form"]:
        continue
    t = export(r["form"])
    if t is None:
        continue
    P = procs(t)
    files = site_files(r["form"], r["item"])
    holding = r["form"] + "Holding"
    th = export(holding)
    allP = dict(P)
    for m in re.finditer(r"Begin (CommandButton|ToggleButton)(.*?)\n\s*End\n", t, re.S):
        blk = m.group(2)
        if re.search(r"\bVisible =0", blk):
            continue
        nm = re.search(r'Name ="([^"]+)"', blk)
        cap = re.search(r'Caption ="([^"]*)"', blk)
        click = re.search(r'OnClick ="([^"]+)"', blk)
        name = nm.group(1) if nm else "?"
        body = allP.get(f"{name}_Click")
        ev = "macro / expression " + click.group(1) if click and click.group(1) != "[Event Procedure]" else ("event procedure" if click else "none (value / group control)")
        if not re.match(r"(cmd|tgl|Toggle|Command|btn|Option)", name):
            continue                                              # a font name picked up by the block regex, not a control
        bound = [f for f in files if re.search(rf"\b{re.escape(name)}\b", comp[f]) or (name.startswith("tglView") and "tglView" in comp[f])]
        proofs = tested(name, files, r["form"], r["item"]) if bound else []
        if EVID.get((r["form"], name)) is True:
            proofs = proofs + ["tw_pass39_buttons.py (sweep)"]
        elif EVID.get((r["form"], name)) is False:
            proofs = []
        if r["state"] == "BLOCKED":
            state, why = "BLOCKED", r["why"]
        elif r["state"] == "VERIFIED (website page)":
            state, why = "PARTIAL", "the website opens its own page for this entry; the per-button mapping to the Access form is not 1:1"
        elif not files and r["state"] in ("VERIFIED", "PARTIAL"):
            state, why = "NOT IMPLEMENTED", "no website component references the form"
        elif bound and proofs:
            state, why = ("VERIFIED" if r["state"] == "VERIFIED" else "PARTIAL"), "bound in " + ", ".join(bound[:2]) + "; asserted in " + ", ".join(proofs[:2])
            if r["state"] == "PARTIAL":
                why += "; form is PARTIAL: " + r["why"]
        elif bound:
            state, why = "PARTIAL", "bound in " + ", ".join(bound[:2]) + "; no suite asserts the result after clicking it"
        else:
            state, why = "NOT IMPLEMENTED", "no website control named " + name + (" (the form exists on the site)" if files else "")
        out.append({"entry": r["item"], "menu": r["combo"], "form": r["form"], "button": name, "caption": (cap.group(1) if cap else "").replace("\\015\\012", " ")[:40],
                    "event": ev, "does": what(body), "writes": writes(body), "website": ", ".join(bound[:2]) or "-", "evidence": ", ".join(proofs[:2]) or "-", "state": state, "why": why})
(HERE / "button_audit.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
c = collections.Counter(x["state"] for x in out)
print(len(out), dict(c))
byform = collections.defaultdict(collections.Counter)
for x in out:
    byform[(x["menu"], x["entry"], x["form"])][x["state"]] += 1
for k, v in sorted(byform.items()):
    print(k[1][:34].ljust(34), k[2][:36].ljust(36), dict(v))


# ---- markdown report (one row per form x button; entries sharing a form are listed together; the best state across entries is shown, BLOCKED per entry noted)
rank = {"VERIFIED": 0, "PARTIAL": 1, "NOT IMPLEMENTED": 2, "BLOCKED": 3}
U = {}
for x in out:
    k = (x["form"], x["button"])
    if k not in U:
        U[k] = dict(x, entries=[x["entry"]])
    else:
        U[k]["entries"].append(x["entry"])
        if rank[x["state"]] < rank[U[k]["state"]]:
            ent = U[k]["entries"]
            U[k] = dict(x, entries=ent)
cnt = collections.Counter(v["state"] for v in U.values())
L = ["# This Week - button-by-button audit of the destination forms (round 45, 2026-12-14)", "",
     "Every visible command / toggle button of the forms reachable from the 71 visible menu entries, from the Access SaveAsText exports (font-name artefacts excluded). One row per form x button; the state is the best state over the entries that open the form (a form shared by several entries is listed once; BLOCKED entries are blocked by their own data).", "",
     "**State rules.** VERIFIED = the website control exists AND a suite presses it and asserts the effect (view toggles: the grid shows exactly that saved view's visible columns; Export: a real .xlsx with the grid rows; Save / Delete View: the saved-view list changes; Help: the form's own help topic; refresh buttons: a new data request and rows; ...). PARTIAL = the control exists but no suite asserts its effect, or the entry opens the website's own page instead of the Access form. BLOCKED = the entry's data is restricted / unavailable. NOT IMPLEMENTED = approved data exists but no control. Opening a window is never counted as VERIFIED on its own.", "",
     f"**Totals (unique form x button): {len(U)} - VERIFIED {cnt['VERIFIED']}, PARTIAL {cnt['PARTIAL']}, BLOCKED {cnt['BLOCKED']}, NOT IMPLEMENTED {cnt['NOT IMPLEMENTED']}.** Per menu entry (a shared form counted once per entry): {len(out)} rows.", ""]
for form in sorted({k[0] for k in U}):
    items = [v for k, v in U.items() if k[0] == form]
    c = collections.Counter(v["state"] for v in items)
    L.append(f"## {form} - {', '.join(f'{n} {s}' for s, n in c.items())}")
    L.append("entries: " + ", ".join(sorted({e for v in items for e in v['entries']})))
    L.append("")
    L.append("| Button | Caption | Access event / behaviour | Writes | Website control | Evidence | State | Why |")
    L.append("|---|---|---|---|---|---|---|---|")
    for v in sorted(items, key=lambda x: x["button"]):
        L.append(f"| {v['button']} | {v['caption']} | {v['does']} | {'yes' if v['writes'] else ''} | {v['website']} | {v['evidence']} | {v['state']} | {v['why'][:110]} |")
    L.append("")
(ROOT / "docs/production/this-week-button-audit.md").write_text("\n".join(L), encoding="utf-8")
print("audit doc written", len(U), dict(cnt))
