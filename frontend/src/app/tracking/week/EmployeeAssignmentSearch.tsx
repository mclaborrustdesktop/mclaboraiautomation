"use client";

/* frmEmployeeAssignmentSearch opened by frmNewAssignment's Select Employees ("New Assignment" mode), drawn from its
 * SaveAsText geometry with the holding datasheet in the office's saved views. Ported: Form_Load (fraEmployeeStatus = 2,
 * the filters shown, ORDER BY WeekEndingDate DESC, names), cmdRefresh, SetFilter (Name / Cell # / Email / Text, Trade incl.
 * sub-trades, Job App Status, Payroll Co, Placeholder grade), fraUseButton + Search, Clear Filters, Zero, the Assign column
 * and SetSelected, the three Fill buttons, View toggles, Save / Delete / Export View, Go To, New, and cmdAction's checks
 * (selected twice, payroll company, Job App Status / Assigned -> the Employee Issues box with OK / Cancel / Override). */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
export type Picked = { employee_id: number; payroll_co_on_site_id: number | null; name: string; payroll: string | null; city?: string | null; cell?: string | null };

const FORM = FORMS.frmEmployeeAssignmentSearch;
const HOLD = FORMS.frmEmployeeAssignmentSearchHolding;
const HOLD_FORM = "frmEmployeeAssignmentSearchHolding";
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
const DEFAULT_VIEW = "01 Default New Assignment";            // mstrcDefaultViewNewAssignment
const USE_BUTTON_KEY = "frmEmployeeAssignmentSearch.UseSearchButton";
const digits = (s: string) => s.replace(/\D/g, "");

export default function EmployeeAssignmentSearch({ customerId, projectId, onClose, onAssigned, msg, ask }: {
  customerId: number; projectId: number | null; onClose: () => void; onAssigned: (picked: Picked[], caption: string) => void;
  msg: (t: string) => void; ask: (a: { title: string; text: string; onYes: () => void; onNo?: () => void }) => void;
}) {
  const [statusMode, setStatusMode] = useState(2);                     // fraEmployeeStatus
  const [fill, setFill] = useState<string[]>([]);
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [sel, setSel] = useState<Set<string>>(new Set());              // ActionSelect ("Assign")
  const [caption, setCaption] = useState("0 employees are selected");  // lblSelected
  const [f, setF] = useState({ name: "", cell: "", email: "", text: "" });
  const [applied, setApplied] = useState({ name: "", cell: "", email: "", text: "" });
  const [trade, setTrade] = useState("0"), [japp, setJapp] = useState("0"), [pco, setPco] = useState("0"), [ph, setPh] = useState("0");
  const [useButton, setUseButton] = useState(() => { try { return localStorage.getItem(USE_BUTTON_KEY) === "Yes"; } catch { return false; } });
  const [viewName, setViewName] = useState(DEFAULT_VIEW), [viewDraft, setViewDraft] = useState(DEFAULT_VIEW), [viewTgl, setViewTgl] = useState(1);
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [issues, setIssues] = useState<{ text: string; confirm: string } | null>(null);   // frmMessageBox:EmployeeAssignment
  const [goTo, setGoTo] = useState("");

  const refresh = useCallback(async (mode = statusMode, fl = fill) => {   // cmdRefresh_Click
    setLoading(true);
    try { setRows((await api.employeeAssignmentSearch(mode, fl)).rows.map((r) => r as Row)); } catch (e) { msg(describeError(e)); } finally { setLoading(false); }
  }, [statusMode, fill, msg]);
  useEffect(() => { refresh(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => { api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); }).catch(() => setLayout(null)); }, [viewName]);

  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt, chk: ctl.t === "CheckBox",
             w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);
  const shown = useMemo(() => rows.filter((r) => {   // SetFilter
    const s = (k: string) => String(r[k] ?? "").toLowerCase();
    if (applied.name && !s("FullName").includes(applied.name.toLowerCase())) return false;
    if (applied.cell && !digits(String(r.EmMobilePhone ?? "")).startsWith(digits(applied.cell))) return false;
    if (applied.email && !s("EmEmail").includes(applied.email.toLowerCase())) return false;
    if (applied.text && !s("TextMsgAddress").includes(applied.text.toLowerCase())) return false;
    if (trade === "-1" && r.EmTradeID != null) return false;
    if (trade !== "0" && trade !== "-1" && ![r.EmTradeID, r.SubTrade1ID, r.SubTrade2ID, r.SubTrade3ID, r.SubTrade4ID].map(String).includes(trade)) return false;
    if (japp === "-1" && r.JobApplicationStatusID != null) return false;
    if (japp !== "0" && japp !== "-1" && String(r.JobApplicationStatusID) !== japp) return false;
    if (pco === "-1" && r.PayrollCoOnSiteID != null) return false;
    if (pco !== "0" && pco !== "-1" && String(r.PayrollCoOnSiteID) !== pco) return false;
    if (ph === "-1" && !r.Placeholder) return false;
    if (ph !== "0" && ph !== "-1" && !(r.Placeholder && String(r.EmGradeID) === ph)) return false;
    return true;
  }), [rows, applied, trade, japp, pco, ph]);
  const opts = (idKey: string, nameKey: string, first: string) => {
    const mm = new Map<string, string>();
    for (const r of rows) if (r[idKey] != null) mm.set(String(r[idKey]), String(r[nameKey] ?? r[idKey]));
    return [{ value: "0", label: first }, { value: "-1", label: "<Blank>" }, ...[...mm.entries()].sort((a, b) => a[1].localeCompare(b[1])).map(([v, l]) => ({ value: v, label: l }))];
  };
  const setFilterText = (k: keyof typeof f, v: string) => { const n = { ...f, [k]: v }; setF(n); if (!useButton) setApplied(n); };
  const clearFilters = () => { const z = { name: "", cell: "", email: "", text: "" }; setF(z); setApplied(z); setTrade("0"); setJapp("0"); setPco("0"); setPh("0"); };
  const updateCaption = async (keys: Set<string>) => {   // SetSelected
    try { const r = await api.employeeAssignmentCheck({ customer_id: customerId, project_id: projectId, keys: [...keys], status_mode: statusMode, fill: fill.join(",") }); setCaption(r.caption); }
    catch { /* caption only */ }
  };
  const toggle = (r: Row) => { const n = new Set(sel); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); setSel(n); updateCaption(n); };
  const finish = (r: Awaited<ReturnType<typeof api.employeeAssignmentCheck>>) => {
    const pick = [...sel].map((k) => rows.find((x) => x.key === k)).filter(Boolean).map((x) => ({ employee_id: Number(x!.EmployeeID),
      payroll_co_on_site_id: x!.PayrollCoOnSiteID == null ? null : Number(x!.PayrollCoOnSiteID), name: String(x!.FullName ?? "").trim(),
      payroll: (x!.PayrollCoOnSiteInitials as string | null) ?? null, city: (x!.EmCity as string | null) ?? null, cell: (x!.EmMobilePhone as string | null) ?? null }));
    onAssigned(pick, `${r.count} selected from Employee Search`);
  };
  const assign = async () => {   // cmdAction_Click ("Assign")
    try {
      const r = await api.employeeAssignmentCheck({ customer_id: customerId, project_id: projectId, keys: [...sel], status_mode: statusMode, fill: fill.join(",") });
      if (r.message) { msg(r.message); return; }
      if (r.issues) { setIssues({ text: r.issues, confirm: r.confirm ?? "" }); return; }
      ask({ title: "Assign", text: r.confirm ?? "", onYes: () => finish(r) });
    } catch (e) { msg(describeError(e)); }
  };
  const fillCol = (k: string) => { const n = fill.includes(k) ? fill : [...fill, k]; setFill(n); refresh(statusMode, n); };
  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(HOLD_FORM, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeeAssignmentSearchHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{shown.map((r) => (
          <tr key={r.key} data-key={r.key}>
            <td className="axf-sel" />
            {cols.map((c) => {
              const v = c.src === "ActionSelect" ? (sel.has(r.key) ? "X" : null) : r[c.src];
              const st = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const };
              if (c.src === "ActionSelect")
                return <td key={c.ctl} role="checkbox" aria-checked={sel.has(r.key)} aria-label={`Assign ${String(r.FullName ?? "")}`}
                           style={{ ...st, textAlign: "center", cursor: "pointer" }} onClick={() => toggle(r)}>{v as string}</td>;
              return <td key={c.ctl} style={{ ...st, textAlign: typeof v === "number" ? "right" : c.chk ? "center" : undefined }}
                         onDoubleClick={() => { if (c.src.startsWith("Em") && r.EmployeeID) window.open(`/employees/${r.EmployeeID}`, "_blank"); }}>
                {c.chk ? (v ? "☑" : "☐") : axFormat(v, c.fmt)}</td>;
            })}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {shown.length ? 1 : 0} of {shown.length}{shown.length !== rows.length ? " (Filtered)" : ""}{loading ? " — loading…" : ""}</div>
    </div>
  );

  const binds: Record<string, Bind | undefined> = {
    lblTitle: { cap: "New Assignment" }, cmdAction: { cap: "Assign", onClick: assign },
    cmdCancel: { onClick: onClose },   // cmdCancel_Click: lblEmployeeSearchResults = ""
    cmdAddNew: { onClick: () => window.open("/employees/new", "_blank") },
    cmdRefresh: { onClick: () => refresh() },
    cmdZero: { onClick: () => { clearFilters(); setStatusMode(2); setFill([]); setSel(new Set()); setCaption("0 employees are selected"); setViewName(DEFAULT_VIEW); refresh(2, []); } },
    cmdHelp: { onClick: () => openHelp("Employee Assignment Search") },
    lblSelected: { cap: caption },
    cboJobApplicationStatusIDFilter: { selected: japp, onSelect: setJapp, options: opts("JobApplicationStatusID", "JobApplicationStatusDesc", "<Job App Status>") },
    cboPayrollCoOnSiteIDFilter: { selected: pco, onSelect: setPco, options: opts("PayrollCoOnSiteID", "PayrollCoOnSiteInitials", "<Payroll Co>") },
    cboEmTradeIDFilter: { selected: trade, onSelect: setTrade, options: opts("EmTradeID", "PullDownTrade", "<Trade>") },
    cboPlaceholderFilter: { selected: ph, onSelect: setPh, options: [{ value: "0", label: "<Placeholder>" }, { value: "-1", label: "<All Placeholders>" },
      ...[...new Set(rows.filter((r) => r.Placeholder && r.EmGradeID != null).map((r) => String(r.EmGradeID)))].map((g) => ({ value: g, label: `Grade ${g}` }))] },
    txtSearchFor: { input: { value: f.name, onChange: (v) => setFilterText("name", v) } },
    txtSearchForCell: { input: { value: f.cell, onChange: (v) => setFilterText("cell", v) } },
    txtSearchForEmail: { input: { value: f.email, onChange: (v) => setFilterText("email", v) } },
    txtSearchForText: { input: { value: f.text, onChange: (v) => setFilterText("text", v) } },
    cmdSearch: { disabled: !useButton, onClick: () => setApplied(f) },
    Option135: { checked: useButton, onCheck: () => { setUseButton(true); try { localStorage.setItem(USE_BUTTON_KEY, "Yes"); } catch { /* per user */ } } },
    Option138: { checked: !useButton, onCheck: () => { setUseButton(false); setApplied(f); try { localStorage.setItem(USE_BUTTON_KEY, "No"); } catch { /* per user */ } } },
    cmdClearFilters: { onClick: clearFilters },
    Toggle75: { checked: statusMode === 1, onClick: () => { setStatusMode(1); refresh(1); } },   // fraEmployeeStatus_AfterUpdate -> cmdRefresh
    Toggle76: { checked: statusMode === 2, onClick: () => { setStatusMode(2); refresh(2); } },
    cmdFillFirstDateAssigned: { onClick: () => fillCol("first") },
    cmdFillTotalHoursWorked: { onClick: () => fillCol("hours") },
    cmdFillLastCustomer: { onClick: () => fillCol("last") },
    cboViewName: { node: (
      <><input list="eas-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="eas-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName("01 Default"); } catch (e) { msg(describeError(e)); } } },
    cmdExportView: { onClick: async () => {
      await saveView();
      try {
        const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", { view: viewName || null, headers: cols.map((c) => c.cap),
          rows: shown.map((r) => cols.map((c) => { const v = r[c.src]; return c.chk ? !!v : typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })) });
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
      } catch (e) { msg(describeError(e)); }
    } },
    cboGoToViewColumn: { selected: goTo, onSelect: (v) => {
      setGoTo("");
      const c = layout?.find((x) => x.column === v);
      if (!c) return;
      const go = () => setTimeout(() => document.querySelector(`[aria-label="sfrEmployeeAssignmentSearchHolding"] th[data-col="${v}"]`)?.scrollIntoView({ inline: "center", block: "nearest" }), 50);
      if (c.hidden) ask({ title: "Show Column?", text: `The column '${c.label ?? LABEL.get(v) ?? v}' is hidden.  Would you like to make it visible?`,
                          onYes: () => { setLayout((l) => l?.map((x) => x.column === v ? { ...x, hidden: false } : x) ?? l); go(); } });
      else go();
    }, options: [{ value: "", label: "" }, ...(layout ?? []).filter((c) => CTL.has(c.column)).map((c) => ({ value: c.column, label: (c.label ?? LABEL.get(c.column) ?? c.column) + (c.hidden ? " (hidden)" : "") }))] },
    ...Object.fromEntries(Array.from({ length: 24 }, (_, i) => i + 1).map((n) => [`tglView${String(n).padStart(2, "0")}`, {
      checked: viewTgl === n, onClick: () => { setViewTgl(n); setViewName(`View ${String(n).padStart(2, "0")}`); } } as Bind])),
    sfrEmployeeAssignmentSearchHolding: { node: grid },
  };

  return (
    <>
      <AccessWindow form={FORM} binds={binds} onClose={onClose} title="New Assignment" sections={["FormHeader", "Section"]} />
      {issues && (
        <div className="axs-overlay" style={{ zIndex: 1950 }}>
          <div className="axs-dialog" role="alertdialog" aria-label="Employee Issues" style={{ maxWidth: 720 }}>
            <div className="axs-dialogtitle">Employee Issues</div>
            <div className="axs-dialogbody" style={{ whiteSpace: "pre-line", maxHeight: 360, overflow: "auto" }}>{issues.text}</div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={() => setIssues(null)}>OK</button>
              <button type="button" className="axs-btn" onClick={() => setIssues(null)}>Cancel</button>
              <button type="button" className="axs-btn" onClick={() => {   // glngcMBOverride
                const c = issues.confirm; setIssues(null);
                ask({ title: "Assign", text: c, onYes: async () => {
                  try { finish(await api.employeeAssignmentCheck({ customer_id: customerId, project_id: projectId, keys: [...sel], status_mode: statusMode, fill: fill.join(",") })); }
                  catch (e) { msg(describeError(e)); }
                } });
              }}>Override</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
