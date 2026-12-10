"use client";

/* frmContractReportSearch, opened by This Week's cmdContractReport (OpenAForm "frmContractReportSearch", Null,
 * "Contract Report"). Drawn from the form's SaveAsText geometry; the datasheet (sfrContractReportSearchHolding)
 * uses the office's saved views View 01..07 (one per payroll company). Form_Load, SetFilter / SetFilterSearch,
 * fraAlarms, fraViewName, fraUseButton, Select / All / Clear, Open Current Contract, Save / Delete / Export View,
 * Clear Filters, Zero and the subform events (Select, Contract Report Note, Customer Folder, Week Ending
 * double-click) are ported. */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Ask = { title: string; text: string; onYes: () => void; onNo?: () => void };

const FORM = FORMS.frmContractReportSearch;
const HOLD = FORMS.frmContractReportSearchHolding;
const HOLD_FORM = "frmContractReportSearchHolding";
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
// ConditionalFormat "True=True", back color #FFF200, on the WC / GL dates and the GS WC / GL links
const YELLOW = new Set(["txtWCxDate", "txtGLxDate", "txtHLinkWCxDate", "txtHLinkGLxDate",
  ...["IPG", "MLS", "ISG", "HSG", "AMP"].flatMap((s) => [`txtWCxDate${s}`, `txtGLxDate${s}`])]);
const ALARM_TGL: [string, string][] = [["tglView01", "GSAlarm"], ["tglView02", "HSGAlarm"], ["tglView03", "IPGAlarm"], ["tglView04", "ISGAlarm"],
  ["tglView05", "MLSAlarm"], ["tglView06", "T_RAlarm"], ["tglView07", "AMPAlarm"]];
const USE_BUTTON_KEY = "frmContractReportSearch.UseSearchButton";   // GetUserSetting / SetUserSetting (per user)

function linkOf(v: unknown): string | null {
  return String(v ?? "").split("#").find((p) => /^https?:\/\//i.test(p)) ?? null;
}

export default function ContractSearch({ week, onClose, onGoTo, msg, ask, hidden }: {
  week: string; onClose: () => void; onGoTo: (week: string, customerId: number) => void;
  msg: (text: string) => void; ask: (a: Ask) => void; hidden?: boolean;
}) {
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");                 // txtSearchFor
  const [applied, setApplied] = useState("");               // the search text in the form filter
  const [alarms, setAlarms] = useState(1);                  // fraAlarms
  const [viewTgl, setViewTgl] = useState(3);                // fraViewName
  const [useButton, setUseButton] = useState(() => { try { return localStorage.getItem(USE_BUTTON_KEY) === "Yes"; } catch { return false; } });
  const [select, setSelect] = useState<Set<string>>(new Set());
  const [cur, setCur] = useState<{ key: string; field?: string } | null>(null);
  const [viewName, setViewName] = useState("View 03");
  const [viewDraft, setViewDraft] = useState("View 03");
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [goTo, setGoTo] = useState("");
  const [tip, setTip] = useState("Name");                   // lblControlTipText
  const [edit, setEdit] = useState<{ key: string; value: string } | null>(null);
  const gridRef = useRef<HTMLDivElement | null>(null);

  const refresh = useCallback(async () => {   // cmdRefresh_Click: rebuild the holding rows, keep the filter
    setLoading(true);
    try { const d = await api.contractReport(week); setRows(d.rows.map((r) => r as Row)); setSelect(new Set()); }
    catch (e) { msg(describeError(e)); } finally { setLoading(false); }
  }, [week, msg]);
  useEffect(() => { refresh(); }, [refresh]);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => { api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); }).catch(() => setLayout(null)); }, [viewName]);

  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt, chk: ctl.t === "CheckBox",
             w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);
  const shown = useMemo(() => {   // SetFilter: CustBusName Like '*x*' AND (fraAlarms = 1: AnyAlarm = True); OrderBy CustBusName
    const s = applied.trim().toLowerCase();
    return rows.filter((r) => (!s || String(r.CustBusName ?? "").toLowerCase().includes(s)) && (alarms !== 1 || r.AnyAlarm === true))
      .sort((a, b) => String(a.CustBusName ?? "").localeCompare(String(b.CustBusName ?? ""), undefined, { sensitivity: "accent" }));
  }, [rows, applied, alarms]);
  const filtered = applied.trim() !== "" || alarms === 1;

  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(HOLD_FORM, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click
    await saveView();
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, title: "Contract Report", headers: cols.map((c) => c.cap),
        rows: shown.map((r) => cols.map((c) => { const v = r[c.src]; return c.chk ? !!v : typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };
  const openContracts = () => {   // cmdAction_Click ("Open Current Contract")
    const ids = rows.filter((r) => select.has(r.key)).map((r) => Number(r.CustomerID));
    if (!ids.length) { msg("Please click the Select column for the Customers that you wish to select."); return; }
    ask({ title: "Open Current Contract", text: `${ids.length} Customers have been selected.  Continue?`, onYes: async () => {
      try {
        const r = await api.contractReportOpen(week, ids);
        const notes: string[] = [];
        for (const x of r.results) {
          if (x.message) notes.push(x.message);
          else { const l = linkOf(x.link); if (l) window.open(l, "_blank"); else notes.push(`The ${x.customer} contract link points to a file on the office drives; it is opened from Microsoft Access.`); }
        }
        if (notes.length) msg(notes.join("\n\n"));
      } catch (e) { msg(describeError(e)); }
    } });
  };
  const goToColumn = (ctl: string) => {
    const c = layout?.find((x) => x.column === ctl);
    if (!c) return;
    const focus = () => setTimeout(() => gridRef.current?.querySelector(`th[data-col="${ctl}"]`)?.scrollIntoView({ inline: "center", block: "nearest" }), 50);
    if (c.hidden) ask({ title: "Show Column?", text: `The column '${c.label ?? LABEL.get(ctl) ?? ctl}' is hidden.  Would you like to make it visible?`,
                        onYes: () => { setLayout((l) => l?.map((x) => x.column === ctl ? { ...x, hidden: false } : x) ?? l); focus(); } });
    else focus();
    setGoTo("");
  };
  const clearFilters = () => { setSearch(""); setApplied(""); setAlarms(2); };   // cmdClearFilters_Click
  const saveNote = async (r: Row, value: string) => {   // txtContractReportNote_AfterUpdate
    try { const x = await api.contractReportNote(Number(r.CustomerID), value || null); setRows((rs) => rs.map((y) => y.key === r.key ? { ...y, ContractReportNote: x.ContractReportNote } : y)); }
    catch (e) { msg(describeError(e)); }
  };

  const grid = (
    <div ref={gridRef} className="axf-ds" style={{ height: "100%" }} aria-label="sfrContractReportSearchHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.key} data-key={r.key} className={cur?.key === r.key ? "axf-cur" : undefined}>
              <td className="axf-sel" onClick={() => setCur({ key: r.key })}>{cur?.key === r.key ? "▶" : ""}</td>
              {cols.map((c) => {
                const v = c.src === "ActionSelect" ? (select.has(r.key) ? "X" : null) : r[c.src];
                const base = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const, background: YELLOW.has(c.ctl) ? "#fff200" : undefined,
                  outline: cur?.key === r.key && cur.field === c.src ? "2px solid #000" : undefined, outlineOffset: -2 };
                if (c.src === "ActionSelect")
                  return <td key={c.ctl} role="checkbox" aria-checked={select.has(r.key)} aria-label={`Select ${String(r.CustBusName ?? "")}`} style={{ ...base, textAlign: "center", cursor: "pointer" }}
                    onClick={() => { setCur({ key: r.key, field: c.src }); setSelect((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; }); }}>{v as string}</td>;
                if (c.src === "ContractReportNote" && edit?.key === r.key)
                  return <td key={c.ctl} style={base}><input autoFocus aria-label="Contract Report Note" value={edit.value} style={{ width: "100%", border: 0, font: "inherit" }}
                    onChange={(e) => setEdit({ ...edit, value: e.target.value })}
                    onBlur={() => { const e2 = edit; setEdit(null); if (e2.value !== String(r.ContractReportNote ?? "")) saveNote(r, e2.value); }}
                    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") setEdit(null); }} /></td>;
                const isLink = c.src.startsWith("HLink");
                const txt = c.chk ? (v ? "☑" : "☐") : isLink ? (v ? String(v).split("#")[0] || String(v) : "") : axFormat(v, c.fmt);
                return (
                  <td key={c.ctl} title={isLink ? String(v ?? "") : undefined} onMouseEnter={() => setTip(c.cap)}
                      style={{ ...base, textAlign: c.chk ? "center" : undefined, color: isLink && v ? "#0563c1" : undefined, textDecoration: isLink && v ? "underline" : undefined, cursor: isLink && v ? "pointer" : undefined }}
                      onClick={() => {
                        setCur({ key: r.key, field: c.src });
                        if (c.src === "ContractReportNote") setEdit({ key: r.key, value: String(r.ContractReportNote ?? "") });
                        else if (c.src === "CustomerFolder") {   // txtCustomerFolder_Click
                          if (r.CustomerFolder == null) msg("The folder path has not been created.  Please use the Create Company Folder button first.");
                          else msg("The customer folder is on the office drives; it is opened from Microsoft Access.");
                        } else if (isLink && v) {   // a hyperlink field follows its link
                          const l = linkOf(v); if (l) window.open(l, "_blank"); else msg("This link points to a file on the office drives; it is opened from Microsoft Access.");
                        }
                      }}
                      onDoubleClick={() => { if (c.src === "WeekEndingDate" && r.CustomerID) onGoTo(String(r.WeekEndingDate), Number(r.CustomerID)); }}>{txt}</td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.key === cur.key) + 1) : shown.length ? 1 : 0} of {shown.length}
        {filtered ? " (Filtered)" : ""}{loading ? " — loading…" : ""}</div>
    </div>
  );

  const anyAlarm = (col: string) => rows.some((r) => r[col] === true);
  const binds: Record<string, Bind | undefined> = {
    lblTitle: { cap: "Contract Report" },
    cmdAction: { cap: "Open Current Contract", onClick: openContracts },
    cmdCancel: { onClick: onClose },
    cboViewName: { node: (
      <><input list="crs-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)}
               onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }}
               onKeyDown={(e) => { if (e.key === "Enter" && views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="crs-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => {   // cmdDeleteView_Click -> mstrcDefaultView
      if (!viewName) return;
      try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName("01 Default"); } catch (e) { msg(describeError(e)); } } },
    cmdRefresh: { onClick: refresh },
    cmdZero: { onClick: () => { clearFilters(); setAlarms(1); setViewTgl(3); setViewName("View 03"); refresh(); } },   // cmdClearFilters + Form_Load
    cmdExportView: { onClick: exportView },
    cboGoToViewColumn: { selected: goTo, onSelect: (v) => { setGoTo(v); if (v) goToColumn(v); },
      options: [{ value: "", label: "" }, ...(layout ?? []).filter((c) => CTL.has(c.column)).map((c) => ({ value: c.column, label: (c.label ?? LABEL.get(c.column) ?? c.column) + (c.hidden ? " (hidden)" : "") }))] },
    cmdHelp: { onClick: () => openHelp("Contract Report") },
    ...Object.fromEntries(Array.from({ length: 8 }, (_, i) => i + 1).map((n) => {
      const tgl = `tglView${String(n).padStart(2, "0")}`;
      const alarm = ALARM_TGL.find(([t]) => t === tgl)?.[1];
      const red = alarm ? anyAlarm(alarm) : false;
      return [tgl, { checked: viewTgl === n, fg: red ? "#ff0000" : "#000000", fw: red ? 700 : 400,
                     onClick: () => { setViewTgl(n); setViewName(`View ${String(n).padStart(2, "0")}`); } } as Bind];   // fraViewName_AfterUpdate
    })),
    cmdClearFilters: { onClick: clearFilters },
    txtSearchFor: { input: { value: search, onChange: (v) => { setSearch(v); if (!useButton) setApplied(v); }, onCommit: () => { if (!useButton) setApplied(search); } } },
    cmdSearch: { disabled: !useButton, onClick: () => setApplied(search) },
    lblControlTipText: { cap: tip },
    Option135: { checked: useButton, onCheck: () => { setUseButton(true); try { localStorage.setItem(USE_BUTTON_KEY, "Yes"); } catch { /* per-user setting */ } } },
    Option138: { checked: !useButton, onCheck: () => { setUseButton(false); try { localStorage.setItem(USE_BUTTON_KEY, "No"); } catch { /* per-user setting */ } } },
    cmdClearSelect: { onClick: () => setSelect(new Set()) },
    cmdSelectAll: { onClick: () => setSelect(new Set(shown.map((r) => r.key))) },   // cmdSelectAll_Click: Null, then 'X' WHERE <filter>
    Option15: { checked: alarms === 1, onCheck: () => setAlarms(1) },
    Option17: { checked: alarms === 2, onCheck: () => setAlarms(2) },
    sfrContractReportSearchHolding: { node: grid },
  };

  if (hidden) return null;
  return <AccessWindow form={FORM} binds={binds} onClose={onClose} title="Contract Report" sections={["FormHeader", "Section"]} />;
}
