"use client";

/* frmEmployeeMenuSearch ("Employee Menu"): opened by This Week's cmdCellNumberSearch (cursor in Cell #) and by the
 * cboSearch item "Employees in Tracking" (EmployeesInTracking). Drawn from the form's SaveAsText geometry with the
 * frmEmployeeMenuSearchHolding datasheet in the office saved views. Ported: Form_Load (Week Ending = This Week's date,
 * Refresh, OrderBy First / Last / Customer, View 01), cmdRefresh ("Please enter a date for Week Ending." /
 * "Missing Information"), SetFilter (Customer / Employee contains, Cell # via ModifyPhoneNumber, all Like '*...*'),
 * SetFilterSearch (live unless Use Button = Yes), Search, Clear Filters, Zero, the view toggles, Save / Delete /
 * Export View (rows 1-3: "Employee Menu" / "Week Ending" + date), and the holding double-clicks: Assigned Customer opens
 * the customer in This Week for that Week Ending (OpenTracking); Employee opens the employee record. */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type Row = Record<string, unknown> & { key: string; CustomerID: number; EmployeeID: number; WeekEndingDate: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };

const FORM = FORMS.frmEmployeeMenuSearch;
const HOLD = FORMS.frmEmployeeMenuSearchHolding;
const HOLD_FORM = "frmEmployeeMenuSearchHolding";
const DEFAULT_VIEW = "View 01";
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
const USE_BUTTON_KEY = "frmEmployeeMenuSearch.UseSearchButton";   // GetUserSetting(Me.Name, "UseSearchButton")

/** basMcLabor.ModifyPhoneNumber: typed digits -> the stored (999) 999-9999 shape, up to what has been typed. */
export function modifyPhoneNumber(s: string): string {
  let out = "(";
  [...s].forEach((ch, i) => { out += i + 1 === 4 ? `) ${ch}` : i + 1 === 7 ? `-${ch}` : ch; });
  return out;
}
/** Access Like '*text*' (Option Compare Database: not case sensitive). */
const like = (v: unknown, t: string) => String(v ?? "").toLowerCase().includes(t.toLowerCase());

function us(s: string) { const [y, m, d] = s.slice(0, 10).split("-").map(Number); return `${m}/${d}/${y}`; }
function parse(s: string): string | null {
  const m = s.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/);
  if (m) { const y = Number(m[3]) < 100 ? 2000 + Number(m[3]) : Number(m[3]); return `${y}-${m[1].padStart(2, "0")}-${m[2].padStart(2, "0")}`; }
  return /^\d{4}-\d{2}-\d{2}$/.test(s.trim()) ? s.trim() : null;
}

export default function EmployeeMenu({ week, focusCell, onClose, msg, onOpenTracking, onOpenEmployee }: {
  week: string; focusCell?: boolean; onClose: () => void; msg: (t: string, title?: string) => void;
  onOpenTracking: (week: string, customerId: number) => void; onOpenEmployee: (employeeId: number) => void;
}) {
  const [weTxt, setWeTxt] = useState(us(week));               // txtWeekEndingDate = Forms!frmTrackingEdit!txtAssignDate
  const [data, setData] = useState<Awaited<ReturnType<typeof api.employeeMenu>> | null>(null);
  const [cust, setCust] = useState("");                       // txtSearchFor
  const [emp, setEmp] = useState("");                         // txtSearchForEmployee
  const [cell, setCell] = useState("");                       // txtSearchForCell
  const [applied, setApplied] = useState({ cust: "", emp: "", cell: "" });   // the holding form's Filter
  const [useButton, setUseButton] = useState<boolean>(() => {   // fraUseButton (default No)
    try { return localStorage.getItem(USE_BUTTON_KEY) === "Yes"; } catch { return false; }
  });
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState(DEFAULT_VIEW);
  const [viewDraft, setViewDraft] = useState(DEFAULT_VIEW);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<string | null>(null);
  const [marks, setMarks] = useState<Set<string>>(new Set());   // txtActionSelect

  const refresh = useCallback(async (txt = weTxt) => {   // cmdRefresh_Click
    const d = parse(txt);
    if (!d) { msg("Please enter a date for Week Ending.", "Missing Information"); return; }
    try { const r = await api.employeeMenu(d); setData(r); setWeTxt(us(String(r.week_ending))); } catch (x) { msg(describeError(x)); }
  }, [weTxt, msg]);
  useEffect(() => { refresh(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {   // cmdCellNumberSearch: Forms!frmEmployeeMenuSearch!txtSearchForCell.SetFocus
    if (!focusCell) return;
    const t = setTimeout(() => (document.querySelector('[data-ax="txtSearchForCell"]') as HTMLInputElement | null)?.focus(), 50);
    return () => clearTimeout(t);
  }, [focusCell]);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => { api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); }).catch(() => setLayout(null)); }, [viewName]);

  // SetFilterSearch: every keystroke runs SetFilter unless Use Button = Yes (then only the Search button does)
  useEffect(() => { if (!useButton) setApplied({ cust, emp, cell }); }, [cust, emp, cell, useButton]);

  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt,
             w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);
  const filtered = !!(applied.cust || applied.emp || applied.cell);
  const rows = useMemo(() => (data?.rows ?? []).filter((r) =>
    (!applied.cust || like(r.CustBusName, applied.cust)) && (!applied.emp || like(r.FullName, applied.emp))
    && (!applied.cell || like(r.EmMobilePhone, modifyPhoneNumber(applied.cell)))), [data, applied]);

  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(HOLD_FORM, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const clearFilters = () => { setCust(""); setEmp(""); setCell(""); setApplied({ cust: "", emp: "", cell: "" }); };
  const exportView = async () => {   // cmdExportView_Click: Rows("1:3").Insert, A1 = "Employee Menu", A2 = "Week Ending", B2 = date
    await saveView();
    if (!viewName) { msg("Please select a view before attempting to Export.", "Export View Failed"); return; }
    const pad = (r: (string | null)[]) => cols.map((_, i) => r[i] ?? null);
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName, preamble: [pad(["Employee Menu"]), pad(["Week Ending", weTxt]), pad([])], headers: cols.map((c) => c.cap),
        rows: rows.map((r) => cols.map((c) => { const v = r[c.src]; return typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };
  const viewNo = /^View (\d\d)$/.exec(viewName)?.[1];

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeeMenuSearchHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} onClick={() => setCur(r.key)}>
            <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
            {cols.map((c) => {
              const v = r[c.src];
              const dbl = c.ctl === "txtCustBusName" ? () => { if (r.CustBusName) { onOpenTracking(String(r.WeekEndingDate).slice(0, 10), r.CustomerID); onClose(); } }
                : c.ctl === "txtFullName" ? () => { if (r.FullName) onOpenEmployee(r.EmployeeID); }
                : undefined;
              const click = c.ctl === "txtActionSelect" ? () => setMarks((m0) => { const n = new Set(m0); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; }) : undefined;
              return (
                <td key={c.ctl} data-col={c.ctl} onDoubleClick={dbl} onClick={click}
                    style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : undefined }}>
                  {c.ctl === "txtActionSelect" ? (marks.has(r.key) ? "X" : "") : axFormat(v, c.fmt)}</td>);
            })}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, rows.findIndex((r) => r.key === cur) + 1) : rows.length ? 1 : 0} of {rows.length}{filtered ? " (Filtered)" : ""}</div>
    </div>
  );

  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true },
    cmdCancel: { onClick: onClose },
    cmdHelp: { onClick: () => openHelp("Employee Menu") },
    txtSearchFor: { input: { value: cust, onChange: setCust } },
    txtSearchForEmployee: { input: { value: emp, onChange: setEmp } },
    txtSearchForCell: { input: { value: cell, onChange: setCell }, title: "Enter like 1112223333, no ( ) or spaces" },
    cmdSearch: { disabled: !useButton, onClick: () => setApplied({ cust, emp, cell }) },   // =SetFilter()
    Option135: { checked: useButton, onCheck: () => { setUseButton(true); try { localStorage.setItem(USE_BUTTON_KEY, "Yes"); } catch { /* per-viewer setting */ } } },
    Option138: { checked: !useButton, onCheck: () => { setUseButton(false); try { localStorage.setItem(USE_BUTTON_KEY, "No"); } catch { /* per-viewer setting */ } } },
    txtWeekEndingDate: { input: { value: weTxt, onChange: setWeTxt, onCommit: () => {} } },
    cmdWeekEndingDateRefresh: { onClick: () => refresh() },
    cmdRefresh: { onClick: () => refresh() },
    cmdClearFilters: { onClick: clearFilters },
    cmdZero: { onClick: () => { clearFilters(); setWeTxt(us(week)); refresh(us(week)); setViewName(DEFAULT_VIEW); } },   // cmdClearFilters + Form_Load
    cboViewName: { node: (
      <><input list="ems-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="ems-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    ...Object.fromEntries([1, 2, 3, 4, 5].map((n) => [`tglView0${n}`, { checked: viewNo === `0${n}`, onClick: () => setViewName(`View 0${n}`) } as Bind])),
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName(DEFAULT_VIEW); } catch (e) { msg(describeError(e)); } } },
    cmdExportView: { onClick: exportView },
    lblControlTipText: { cap: "" },
    sfrEmployeeMenuSearchHolding: { node: grid },
  };

  return <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Employee Menu"} sections={["FormHeader", "Section"]} />;
}
