"use client";

/* The Class B "XSearch" report forms (Reports / Admin menus), drawn from their SaveAsText geometry with the office saved views of their holding datasheet.
 * One component, one configuration per form (CFG): the form / holding names, how the rows are loaded, which holding columns carry the week captions, and which controls the
 * form really has. Controls the form does not have are simply not bound.
 * Week-range forms (Invoices by Week, Margin by Week): the ReportDateSE block with the lock ON (tglReportDateChangeLockStartEnd = True): Start Week Ending = the latest week = column 1,
 * End = Start - 13 weeks, Previous / Now / Next move both, report and payroll-check days, "Please enter a value for Start Week Ending Friday."; the form opens with NO data until
 * Refresh (Form_Load never fills); column captions are the week-ending dates (SetControlLabels). Backend: app/report_forms.py. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

export type ReportKind = "Invoices by Week Report" | "Margin by Week Report";
type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Loaded = { rows: Record<string, unknown>[]; weeks?: string[] };

const NUM_WEEKS = 14;
const CFG = {
  "Invoices by Week Report": { form: FORMS.frmInvoicesByWeekSearch, hold: FORMS.frmInvoicesByWeekSearchHolding, holdName: "frmInvoicesByWeekSearchHolding", sub: "sfrInvoicesByWeekSearchHolding",
    order: ["CustBusName"], weeks: "WeekInvoices", title: "Invoices By Week Report", defaultView: "View 01", views: true,
    load: (s: string, e: string): Promise<Loaded> => api.invoicesByWeek(s, e) },
  "Margin by Week Report": { form: FORMS.frmMarginByWeekSearch, hold: FORMS.frmMarginByWeekSearchHolding, holdName: "frmMarginByWeekSearchHolding", sub: "sfrMarginByWeekSearchHolding",
    order: ["CustBusName"], weeks: "WeekMargin", title: "Margin by Week Report", defaultView: "View 01", views: false,
    load: (s: string, e: string): Promise<Loaded> => api.marginByWeek(s, e) },
} as const;

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function friday(s: string | Date): string {   // ThisWeekDayDate(date, 7)
  const d = typeof s === "string" ? new Date(`${s}T00:00:00`) : new Date(s);
  d.setDate(d.getDate() + ((5 - d.getDay() + 7) % 7));
  return iso(d);
}
const addDays = (s: string, n: number) => { const d = new Date(`${s}T00:00:00`); d.setDate(d.getDate() + n); return iso(d); };
const us = (s: string) => { const [y, m, d] = s.split("-").map(Number); return `${m}/${d}/${y}`; };
function parse(s: string): string | null {
  const m = s.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4}|\d{2})(?!\d)/);
  if (m) return iso(new Date(Number(m[3]) < 100 ? 2000 + Number(m[3]) : Number(m[3]), Number(m[1]) - 1, Number(m[2])));
  return /^\d{4}-\d{2}-\d{2}$/.test(s.trim()) ? s.trim() : null;
}

export default function ReportSearch({ kind, onClose, onGoTo, msg }: { kind: ReportKind; onClose: () => void; onGoTo?: (kind: "customer" | "employee", id: number) => void; msg: (t: string) => void }) {
  const C = CFG[kind];
  const det = C.hold.sections.find((s) => s.kind === "Section")!;
  const label = useMemo(() => new Map(det.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""])), [det]);
  const ctl = useMemo(() => new Map(det.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c])), [det]);
  const [startTxt, setStartTxt] = useState("");            // txtStartWeekEndingDate (empty until entered: Form_Load does not initialise it)
  const [endTxt, setEndTxt] = useState("");
  const [start, setStart] = useState<string | null>(null);
  const [end, setEnd] = useState<string | null>(null);
  const [weeks, setWeeks] = useState<string[]>([]);        // the column captions (SetControlLabels)
  const [rows, setRows] = useState<Row[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [search, setSearch] = useState("");                // txtSearchFor
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState<string>(C.defaultView);
  const [viewDraft, setViewDraft] = useState<string>(C.defaultView);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<string | null>(null);

  const setDates = (s: string | null, e: string | null) => { setStart(s); setEnd(e); setStartTxt(s ? us(s) : ""); setEndTxt(e ? us(e) : ""); };
  const refresh = useCallback(async (s: string, e: string) => {   // cmdRefresh_Click -> Fill...SearchHolding, Requery, SetControlLabels
    try { const d = await C.load(s, e); setRows(d.rows.map((r) => r as Row)); setWeeks((d.weeks ?? []).map(String)); setLoaded(true); } catch (x) { msg(describeError(x)); }
  }, [C, msg]);
  const loadViews = useCallback(() => { api.datasheetViews(C.holdName).then(setViews).catch(() => {}); }, [C.holdName]);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => {
    api.datasheetView(C.holdName, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(C.hold), c)); setViewDraft(viewName); }).catch(() => { setLayout(designLayout(C.hold)); setViewDraft(viewName); });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewName]);

  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && ctl.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const k = ctl.get(c.column)!;
    const src = k.src ?? "";
    const m = src.match(new RegExp(`^${C.weeks}(\\d\\d)$`));
    // SetControlLabels: the week columns are captioned with their week-ending dates (a blank while there is no Start date)
    const cap = m ? (weeks[Number(m[1]) - 1] ? us(weeks[Number(m[1]) - 1].slice(0, 10)) : " ") : c.label ?? label.get(c.column) ?? src ?? c.column;
    return { ctl: c.column, src, cap, fmt: k.fmt, w: c.width < 0 ? k.w : Math.round(c.width / 15) };
  }), [layout, ctl, label, weeks, C]);
  const shown = useMemo(() => {
    const f = search.trim().toLowerCase();
    const rs = f ? rows.filter((r) => String(r.CustBusName ?? "").toLowerCase().includes(f)) : rows;       // txtSearchFor_Change: CustBusName Like '*text*'
    return [...rs].sort((a, b) => String(a.CustBusName ?? "").localeCompare(String(b.CustBusName ?? ""), undefined, { sensitivity: "accent" }));
  }, [rows, search]);

  // --- the ReportDateSE block (lock ON) -------------------------------------------------------------------------
  const startChanged = () => {   // txtStartWeekEndingDate_AfterUpdate: End = Start - 13 weeks; Start snapped to its Friday
    const p = parse(startTxt);
    if (!p) { setDates(null, null); return; }
    const s = friday(p); setDates(s, addDays(s, -7 * (NUM_WEEKS - 1)));
  };
  const endChanged = () => { const p = parse(endTxt); if (p && start) setDates(start, friday(p)); };      // ReportDateSE_AfterUpdateEnd
  const doRefresh = () => {   // cmdRefresh_Click / cmdWeekEndingDateRefresh_Click
    const p = parse(startTxt);
    if (!p) { msg("Please enter a value for Start Week Ending Friday."); return; }
    const s = friday(p), pe = parse(endTxt);
    const e = pe ? friday(pe) : addDays(s, -7 * (NUM_WEEKS - 1));
    setDates(s, e); void refresh(s, e);
  };
  const dateChange = (dir: -1 | 0 | 1) => {   // ReportDateSE_DateChange, lock = True: both dates move; "Now" = this week's Friday as the start, same span
    if (!start || !end) { if (dir !== 0) return; }
    const span = start && end ? Math.round((new Date(`${end}T00:00:00`).getTime() - new Date(`${start}T00:00:00`).getTime()) / 86400000) : -7 * (NUM_WEEKS - 1);
    const s = dir === 0 ? friday(new Date()) : addDays(start as string, 7 * dir);
    const e = dir === 0 ? addDays(s, span) : addDays(end as string, 7 * dir);
    setDates(s, e); void refresh(s, e);
  };
  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(C.holdName, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click: Save View, ExportView, 4 title rows (the form title and the ReportDateSE titles)
    if (C.views) await saveView();
    const long = (s: string | null) => (s ? axFormat(s, "Long Date") : "");
    const pre: (string | null)[][] = [[C.title], [`From: ${long(start ? addDays(start, -6) : null)}`, null, "Start Payroll Chk:", long(start ? addDays(start, 6) : null)],
      [`To: ${long(end)}`, null, "End Payroll Chk:", long(end ? addDays(end, 6) : null)], []];
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, preamble: pre, headers: cols.map((c) => c.cap),
        rows: shown.map((r) => cols.map((c) => { const v = c.src ? r[c.src] : null; return typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label={C.holdName}>
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} data-key={r.key} onClick={() => setCur(r.key)}>
              <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
              {cols.map((c) => { const v = r[c.src]; return (
                <td key={c.ctl} data-col={c.ctl} onDoubleClick={() => { if (c.src === "CustBusName" && r.CustomerID) onGoTo?.("customer", Number(r.CustomerID)); }}   // txtCustBusName_DblClick: the customer
                    style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : undefined }}>{axFormat(v, c.fmt)}</td>); })}
            </tr>))}
          {loaded && shown.length === 0 && <tr><td className="axf-sel" /><td colSpan={Math.max(cols.length, 1)} style={{ color: "#7f7f7f" }}>No records.</td></tr>}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.key === cur) + 1) : shown.length ? 1 : 0} of {shown.length}{search ? " (Filtered)" : ""}</div>
    </div>
  );
  const viewOptions = views.map((v) => v.view);
  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true }, tglReportDateChangeLockStartEnd: { hidden: true },
    cmdCancel: { onClick: onClose },
    cmdHelp: { onClick: () => openHelp(kind === "Invoices by Week Report" ? "Invoices By Week Report" : kind) },
    cmdRefresh: { onClick: doRefresh }, cmdWeekEndingDateRefresh: { onClick: doRefresh },
    cmdExportView: { onClick: exportView },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { if (!viewName) return; try { await api.deleteDatasheetView(C.holdName, viewName); loadViews(); setViewName(C.defaultView); } catch (e) { msg(describeError(e)); } } },
    cboViewName: { node: (<><input list="rs-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
      onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (viewOptions.includes(viewDraft)) setViewName(viewDraft); }}
      onKeyDown={(e) => { if (e.key === "Enter" && viewOptions.includes(viewDraft)) setViewName(viewDraft); }} />
      <datalist id="rs-view-list">{viewOptions.map((o) => <option key={o} value={o} />)}</datalist></>) },
    txtSearchFor: { input: { value: search, onChange: setSearch } },
    txtStartWeekEndingDate: { input: { value: startTxt, onChange: setStartTxt, onCommit: startChanged } },
    txtEndWeekEndingDate: { input: { value: endTxt, onChange: setEndTxt, onCommit: endChanged } },
    txtStartReportDate: { value: start ? addDays(start, -6) : "" }, txtEndReportDate: { value: end ?? "" },
    txtStartPayrollDate: { value: start ? addDays(start, 6) : "" }, txtEndPayrollDate: { value: end ? addDays(end, 6) : "" },
    cmdReportDateChangePrevious: { onClick: () => dateChange(-1), title: "Previous week" },
    cmdReportDateChangeNow: { onClick: () => dateChange(0), title: "This week" },
    cmdReportDateChangeNext: { onClick: () => dateChange(1), title: "Next week" },
    [C.sub]: { node: grid },
  };
  return <AccessWindow form={C.form} binds={binds} onClose={onClose} title={kind} sections={["FormHeader", "Section", "FormFooter"]} />;
}
