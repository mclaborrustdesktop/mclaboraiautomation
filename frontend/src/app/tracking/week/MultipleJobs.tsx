"use client";

/* frmMultipleJobsPerEmployeeSearch ("Multiple Jobs per Employee", Reports): the employees assigned to more than one job in the chosen week (qryMultipleJobsPerEmployeeSearchHolding_Append), drawn from its
 * SaveAsText geometry with the office saved views of its holding datasheet. Ported: the ReportDateWE block (week ending Friday, Previous / Now / Next, Refresh), Search by name (live, or by the Search
 * button when "Use Button" is Yes), Clear Filters, Zero (= Clear Filters + Form_Load), the Select column with All / Clear, Delete Assignments (prompts of cmdDelete_Click; the deletes are website writes:
 * refused while the site is search-only), Add Spacers (two blank rows between employees), the five view toggles, Save / Delete / Export View. Backend: report_forms.multiple_jobs. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
const HOLD = FORMS.frmMultipleJobsPerEmployeeSearchHolding, FORM = FORMS.frmMultipleJobsPerEmployeeSearch, HOLD_NAME = "frmMultipleJobsPerEmployeeSearchHolding";

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function friday(s: string | Date): string { const d = typeof s === "string" ? new Date(`${s}T00:00:00`) : new Date(s); d.setDate(d.getDate() + ((5 - d.getDay() + 7) % 7)); return iso(d); }
const addDays = (s: string, n: number) => { const d = new Date(`${s}T00:00:00`); d.setDate(d.getDate() + n); return iso(d); };
const us = (s: string) => { const [y, m, d] = s.split("-").map(Number); return `${m}/${d}/${y}`; };
function parse(s: string): string | null {
  const m = s.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4}|\d{2})(?!\d)/);
  if (m) return iso(new Date(Number(m[3]) < 100 ? 2000 + Number(m[3]) : Number(m[3]), Number(m[1]) - 1, Number(m[2])));
  return /^\d{4}-\d{2}-\d{2}$/.test(s.trim()) ? s.trim() : null;
}

export default function MultipleJobs({ week, onClose, msg, ask }: { week: string; onClose: () => void; msg: (t: string, title?: string) => void;
  ask: (a: { title: string; text: string; onYes: () => void; onNo?: () => void }) => void }) {
  const det = HOLD.sections.find((s) => s.kind === "Section")!;
  const label = useMemo(() => new Map(det.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""])), [det]);
  const ctl = useMemo(() => new Map(det.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c])), [det]);
  const [we, setWe] = useState(friday(week));
  const [weTxt, setWeTxt] = useState(us(friday(week)));
  const [rows, setRows] = useState<Row[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [search, setSearch] = useState("");                  // txtSearch
  const [applied, setApplied] = useState("");                // the text the datasheet is filtered by
  const [useButton, setUseButton] = useState(false);         // fraUseButton
  const [sel, setSel] = useState<Set<string>>(new Set());    // ActionSelect = 'X'
  const [spacers, setSpacers] = useState(false);             // cmdAddSpacers was pressed (cleared by the next refresh: the holding table is refilled)
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState("View 01");
  const [viewDraft, setViewDraft] = useState("View 01");
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<string | null>(null);

  const loadedWe = useRef(we);                             // the week the rows on screen were loaded for (the export is revalidated against it)
  const refresh = useCallback(async (w: string) => {      // cmdRefresh_Click: the holding rows of the week (and SetNotMostRecent)
    try { const d = await api.multipleJobs(w); loadedWe.current = w; setRows(d.rows.map((r) => r as Row)); setLoaded(true); setSel(new Set()); setSpacers(false); } catch (e) { msg(describeError(e)); }
  }, [msg]);
  useEffect(() => { void refresh(we); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_NAME).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => {
    api.datasheetView(HOLD_NAME, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); }).catch(() => { setLayout(designLayout(HOLD)); setViewDraft(viewName); });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewName]);

  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && ctl.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const k = ctl.get(c.column)!;
    return { ctl: c.column, src: k.src ?? "", cap: c.label ?? label.get(c.column) ?? k.src ?? c.column, fmt: k.fmt, w: c.width < 0 ? k.w : Math.round(c.width / 15) };
  }), [layout, ctl, label]);
  const filtered = useMemo(() => {
    const f = applied.trim().toLowerCase();
    const rs = f ? rows.filter((r) => String(r.FullName ?? "").toLowerCase().includes(f)) : rows;                    // SetFilter: FullName Like '*text*'
    const cmp = (a: unknown, b: unknown) => a == null ? (b == null ? 0 : -1) : b == null ? 1 : String(a).localeCompare(String(b), undefined, { sensitivity: "accent" });
    return [...rs].sort((a, b) => cmp(a.EmFirstName, b.EmFirstName) || cmp(a.EmLastName, b.EmLastName) || cmp(a.EmMiddle, b.EmMiddle) || cmp(a.CustomerBusName, b.CustomerBusName) || cmp(a.SiteName, b.SiteName));
  }, [rows, applied]);
  const shown = useMemo<Row[]>(() => {   // cmdAddSpacers: two empty rows (EmployeeID Null) wherever the employee changes
    if (!spacers) return filtered;
    const out: Row[] = [];
    filtered.forEach((r, i) => { if (i > 0 && r.EmployeeID !== filtered[i - 1].EmployeeID) { out.push({ key: `sp${i}a`, spacer: true } as Row, { key: `sp${i}b`, spacer: true } as Row); } out.push(r); });
    return out;
  }, [filtered, spacers]);
  const data = shown.filter((r) => !r.spacer);

  const setDate = (d: string) => { setWe(d); setWeTxt(us(d)); };
  const dateChange = (dir: -1 | 0 | 1) => { const d = dir === 0 ? friday(new Date()) : addDays(we, 7 * dir); setDate(d); void refresh(d); };
  const doRefresh = () => {
    const p = parse(weTxt);
    if (!p) { msg("Please enter a value for Week Ending Friday."); return; }
    const f = friday(p); setDate(f); void refresh(f);
  };
  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(HOLD_NAME, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {
    await saveView();
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, preamble: [[FORM.caption ?? "Multiple Jobs per Employee Search"], [`Week Ending: ${axFormat(we, "Long Date")}`], []], headers: cols.map((c) => c.cap),
        rows: shown.map((r) => cols.map((c) => { const v = c.src ? r[c.src] : null; return typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
        scope: { form: "Multiple Jobs", args: { week: loadedWe.current }, keys: shown.map((r) => String(r.key)) },      // the server re-derives the permitted rows and refuses anything else
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };
  const clearFilters = () => { setSearch(""); setApplied(""); };       // cmdClearFilters_Click: txtSearch = Null, no filter
  const zero = () => { clearFilters(); setViewName("View 01"); void refresh(we); };   // cmdZero_Click: Clear Filters, then Form_Load (this week's Friday is kept: the form reloads the holding rows)
  const selectAll = () => setSel(new Set(data.map((r) => r.key)));      // ActionSelect = 'X' for the filtered rows (EmployeeID Is Not Null)
  const deleteSelected = () => {   // cmdDelete_Click
    const ids = data.filter((r) => sel.has(r.key)).map((r) => r.key);
    if (!ids.length) { msg("Please select one or more assignments by clicking in the Select column.", "Delete Assignments"); return; }
    ask({ title: "Delete Assignments(s)?", text: `This will delete the ${ids.length} selected assignment(s).\n\nContinue?`, onYes: async () => {
      try {
        await api.deleteAssignments(ids.map(Number));        // one request: the server checks every record's payroll company
        await refresh(we);
        msg(ids.length === 1 ? "1 assignment has been deleted." : `${ids.length} assignments have been deleted.`, "Delete Assignments");
      } catch (e) { msg(describeError(e)); await refresh(we); }
    } });
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label={HOLD_NAME}>
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => r.spacer ? (
            <tr key={r.key} data-spacer="1"><td className="axf-sel" />{cols.map((c) => <td key={c.ctl} />)}</tr>
          ) : (
            <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} data-key={r.key} onClick={() => setCur(r.key)}>
              <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
              {cols.map((c) => { const v = r[c.src];
                if (c.src === "ActionSelect")   // txtActionSelect_Click
                  return <td key={c.ctl} data-col={c.ctl} role="checkbox" aria-checked={sel.has(r.key)} aria-label={`Select ${String(r.FullName ?? r.key)}`} style={{ width: c.w, maxWidth: c.w, textAlign: "center", cursor: "pointer" }}
                    onClick={(e) => { e.stopPropagation(); setSel((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; }); }}>{sel.has(r.key) ? "X" : ""}</td>;
                return <td key={c.ctl} data-col={c.ctl} style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : undefined }}>{axFormat(v, c.fmt)}</td>; })}
            </tr>))}
          {loaded && data.length === 0 && <tr><td className="axf-sel" /><td colSpan={Math.max(cols.length, 1)} style={{ color: "#7f7f7f" }}>No records.</td></tr>}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, data.findIndex((r) => r.key === cur) + 1) : data.length ? 1 : 0} of {data.length}{applied ? " (Filtered)" : ""}</div>
    </div>
  );
  const viewOptions = views.map((v) => v.view);
  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true }, cmdCancel: { onClick: onClose }, cmdHelp: { onClick: () => openHelp("Multiple Jobs per Employee Search") },
    cboViewName: { node: (<><input list="mj-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
      onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (viewOptions.includes(viewDraft)) setViewName(viewDraft); }}
      onKeyDown={(e) => { if (e.key === "Enter" && viewOptions.includes(viewDraft)) setViewName(viewDraft); }} />
      <datalist id="mj-view-list">{viewOptions.map((o) => <option key={o} value={o} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { if (!viewName) return; try { await api.deleteDatasheetView(HOLD_NAME, viewName); loadViews(); setViewName("View 01"); } catch (e) { msg(describeError(e)); } } },
    cmdRefresh: { onClick: doRefresh }, cmdRefreshWeekEndingDate: { onClick: doRefresh },
    cmdExportView: { onClick: exportView }, cmdClearFilters: { onClick: clearFilters }, cmdZero: { onClick: zero },
    txtSearch: { input: { value: search, onChange: (v) => { setSearch(v); if (!useButton) setApplied(v); } } },
    cmdSearch: { disabled: !useButton, onClick: () => setApplied(search) },
    Option135: { checked: useButton, onClick: () => setUseButton(true), onCheck: () => setUseButton(true) },
    Option138: { checked: !useButton, onClick: () => { setUseButton(false); setApplied(search); }, onCheck: () => { setUseButton(false); setApplied(search); } },
    cmdSelectAll: { onClick: selectAll }, cmdClearSelect: { onClick: () => setSel(new Set()) }, cmdDelete: { onClick: deleteSelected }, cmdAddSpacers: { onClick: () => setSpacers(true) },
    txtWeekEndingDate: { input: { value: weTxt, onChange: setWeTxt, onCommit: () => { const p = parse(weTxt); if (p) { const f = friday(p); setDate(f); void refresh(f); } } } },
    txtStartReportDate: { value: addDays(we, -6) }, txtPayrollDate: { value: addDays(we, 6) }, txtEndReportDate: { value: we },
    cmdReportDateChangePrevious: { onClick: () => dateChange(-1), title: "Previous week" }, cmdReportDateChangeNow: { onClick: () => dateChange(0), title: "This week" },
    cmdReportDateChangeNext: { onClick: () => dateChange(1), title: "Next week" },
    ...Object.fromEntries([1, 2, 3, 4, 5].map((n) => [`tglView0${n}`, { checked: viewName === `View 0${n}`, onClick: () => { setViewName(`View 0${n}`); setViewDraft(`View 0${n}`); } } as Bind])),
    sfrMultipleJobsPerEmployeeSearchHolding: { node: grid },
  };
  return <AccessWindow form={FORM} binds={binds} onClose={onClose} title="Multiple Jobs per Employee" sections={["FormHeader", "Section"]} />;
}
