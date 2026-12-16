"use client";

/* The single-week-ending search forms of the Reports / Admin menus (Class B), drawn from their SaveAsText geometry with the office saved views of their holding datasheet:
 *   frmActiveCustomersSearch  ("Active Customers", cboReports):  the customers with a customer week ending that Friday, New / Existing / Returning  (cmdRefresh_Click)
 *   frmWCCOnSiteSearch        ("WCC On Site", cboReports):       number of assignments per WCC description for the week; opens with NO data until a refresh (Form_Load)
 * Ported: the ReportDateWE block (week ending Friday, report / payroll-check days, Previous / Now / Next, Refresh), Clear Filters, Zero (= Clear Filters + Form_Load),
 * the five view toggles (fraViewName), Save / Delete / Export View. Backend: app/search_forms.py. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

export type WeekKind = "Active Customers" | "WCC On Site" | "Check Weekly Rates";
type Extra = { salesmen: { id: number; name: string }[]; payroll_cos: { id: number; initials: string | null }[] };
type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };

const CFG = {
  "Active Customers": { form: FORMS.frmActiveCustomersSearch, hold: FORMS.frmActiveCustomersSearchHolding, holdName: "frmActiveCustomersSearchHolding", sub: "sfrActiveCustomersSearchHolding",
    order: ["CustBusName"], autoLoad: true, defaultView: "View 01", search: "", load: (w: string) => api.activeCustomers(w) },
  "WCC On Site": { form: FORMS.frmWCCOnSiteSearch, hold: FORMS.frmWCCOnSiteSearchHolding, holdName: "frmWCCOnSiteSearchHolding", sub: "sfrWCCOnSiteSearchHolding",
    order: ["WCCDesc"], autoLoad: false, defaultView: "View 01", search: "", load: (w: string) => api.wccOnSite(w) },
  "Check Weekly Rates": { form: FORMS.frmCheckWeeklyRatesSearch, hold: FORMS.frmCheckWeeklyRatesSearchHolding, holdName: "frmCheckWeeklyRatesSearchHolding", sub: "sfrCheckWeeklyRatesSearchHolding",
    order: [], autoLoad: true, defaultView: "01 Default Check Weekly Rates", search: "CustomerBusName", load: (w: string) => api.checkWeeklyRates(w) },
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

export default function WeekSearch({ kind, week, onClose, msg, onGoTo, ask }: { kind: WeekKind; week: string; onClose: () => void; msg: (t: string, title?: string) => void;
  ask?: (a: { title: string; text: string; onYes: () => void; onNo?: () => void }) => void;
  onGoTo?: (to: { type: "customer" | "employee" | "week"; id?: number; week?: string; customerId?: number }) => void }) {
  const C = CFG[kind];
  const det = C.hold.sections.find((s) => s.kind === "Section")!;
  const label = useMemo(() => new Map(det.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""])), [det]);
  const ctl = useMemo(() => new Map(det.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c])), [det]);
  const [we, setWe] = useState(friday(week));              // txtWeekEndingDate
  const [weTxt, setWeTxt] = useState(us(friday(week)));
  const [rows, setRows] = useState<Row[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState<string>(C.defaultView);
  const [viewDraft, setViewDraft] = useState<string>(C.defaultView);
  const [extra, setExtra] = useState<Extra>({ salesmen: [], payroll_cos: [] });
  const [pco, setPco] = useState("0");                       // cboPayrollCoOnSiteIDFilter ("<Payroll Co>" = no filter)
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<string | null>(null);
  const [sel, setSel] = useState<Set<string>>(new Set());     // ActionSelect = 'X'
  const [filter, setFilter] = useState("");                // the datasheet filter (Clear Filters empties it)

  const loadedWe = useRef(we);                             // the week the rows on screen were loaded for (the Check Weekly Rates export is revalidated against it)
  const refresh = useCallback(async (w: string) => {      // cmdRefresh_Click: the holding rows for the week ending
    try { const d = await C.load(w); loadedWe.current = w; setRows(d.rows.map((r) => r as Row)); setLoaded(true); setExtra({ salesmen: (d as Partial<Extra>).salesmen ?? [], payroll_cos: (d as Partial<Extra>).payroll_cos ?? [] }); } catch (e) { msg(describeError(e)); }
  }, [C, msg]);
  useEffect(() => { if (C.autoLoad) void refresh(we); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const loadViews = useCallback(() => { api.datasheetViews(C.holdName).then(setViews).catch(() => {}); }, [C.holdName]);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => {
    api.datasheetView(C.holdName, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(C.hold), c)); setViewDraft(viewName); }).catch(() => { setLayout(designLayout(C.hold)); setViewDraft(viewName); });   // a view nobody saved yet shows the design layout
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewName]);
  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && ctl.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const k = ctl.get(c.column)!;
    return { ctl: c.column, src: k.src ?? "", cap: c.label ?? label.get(c.column) ?? k.src ?? c.column, fmt: k.fmt, chk: k.t === "CheckBox", w: c.width < 0 ? k.w : Math.round(c.width / 15) };
  }), [layout, ctl, label]);
  const shown = useMemo(() => {
    const f = filter.trim().toLowerCase();
    let rs = f ? rows.filter((r) => (C.search ? String(r[C.search] ?? "").toLowerCase().includes(f) : Object.values(r).some((v) => String(v ?? "").toLowerCase().includes(f)))) : rows;   // SetFilter: CustomerBusName Like '*text*'
    if (C.search && pco !== "0") rs = rs.filter((r) => String(r.PayrollCoOnSiteID) === pco);                                                                                    // SetFilter: PayrollCoOnSiteID=n
    const cmp = (a: unknown, b: unknown) => a == null ? (b == null ? 0 : -1) : b == null ? 1 : String(a).localeCompare(String(b), undefined, { sensitivity: "accent" });
    return C.order.length ? [...rs].sort((a, b) => { for (const k of C.order) { const c = cmp(a[k], b[k]); if (c) return c; } return 0; }) : rs;   // no ORDER BY = the holding's insertion order
  }, [rows, filter, pco, C]);

  const setDate = (d: string) => { setWe(d); setWeTxt(us(d)); };
  const dateChange = (dir: -1 | 0 | 1) => {   // ReportDateWE_DateChange: Previous / This week / Next, then the refresh
    const d = dir === 0 ? friday(new Date()) : addDays(we, 7 * dir);
    setDate(d); void refresh(d);
  };
  const doRefresh = () => {   // cmdWeekEndingDateRefresh / cmdRefresh: the week ending is snapped to its Friday first
    const p = parse(weTxt);
    if (!p) { msg("Please enter a value for Week Ending Friday."); return; }
    const f = friday(p); setDate(f); void refresh(f);
  };
  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(C.holdName, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click: Save View, then ExportView
    await saveView();
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, preamble: [[C.form.caption ?? kind], [`Week Ending: ${axFormat(we, "Long Date")}`], []], headers: cols.map((c) => c.cap),
        rows: shown.map((r) => cols.map((c) => { const v = c.src ? r[c.src] : null; return typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
        ...(kind === "Check Weekly Rates" ? { scope: { form: "Check Weekly Rates", args: { week: loadedWe.current }, keys: shown.map((r) => String(r.key)) } } : {}),   // payroll-company scoped: revalidated on the server
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };
  const zero = () => {   // cmdZero_Click: Clear Filters, then Form_Load (the form starts again: Active Customers reloads, WCC On Site is emptied)
    setFilter(""); setPco("0"); setViewName(C.defaultView);
    if (C.autoLoad) void refresh(we); else { setRows([]); setLoaded(false); }
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label={C.holdName}>
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} data-key={r.key} onClick={() => setCur(r.key)}>
              <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
              {cols.map((c) => { const v = r[c.src];
                if (c.src === "ActionSelect")   // txtActionSelect_Click
                  return <td key={c.ctl} data-col={c.ctl} role="checkbox" aria-checked={sel.has(r.key)} aria-label={`Select ${String(r.CustomerBusName ?? r.key)}`} style={{ width: c.w, maxWidth: c.w, textAlign: "center", cursor: "pointer" }}
                    onClick={(e) => { e.stopPropagation(); setSel((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; }); }}>{sel.has(r.key) ? "X" : ""}</td>;
                if (c.src === "SalesmanID" && kind === "Check Weekly Rates")   // cboSalesmanID_AfterUpdate: tblCustomer.SalesmanID and the customer weeks from this week on (a write: refused while the site is search-only)
                  return (<td key={c.ctl} data-col={c.ctl} style={{ width: c.w, maxWidth: c.w }}>
                    <select aria-label="cboSalesmanID" value={v == null ? "" : String(v)} style={{ width: "100%", font: "inherit" }} onChange={async (e) => {
                      try { await api.checkRatesSalesman(Number(r.CustomerID), String(r.WeekEndingDate).slice(0, 10), e.target.value ? Number(e.target.value) : null); await refresh(we); }
                      catch (x) { msg(describeError(x)); await refresh(we); } }}>
                      <option value="" />{extra.salesmen.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></td>);
                const dbl = () => {   // txtCustomerBusName_DblClick / txtEmFirstName_DblClick / txtWeekEndingDate_DblClick
                  if (kind !== "Check Weekly Rates") return;
                  if (c.src === "CustomerBusName") onGoTo?.({ type: "customer", id: Number(r.CustomerID) });
                  else if (c.src === "EmFirstName") onGoTo?.({ type: "employee", id: Number(r.EmployeeID) });
                  else if (c.src === "WeekEndingDate") onGoTo?.({ type: "week", week: String(r.WeekEndingDate).slice(0, 10), customerId: Number(r.CustomerID) });
                };
                return (
                <td key={c.ctl} data-col={c.ctl} onDoubleClick={dbl} style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : undefined }}>
                  {axFormat(v, c.fmt)}</td>); })}
            </tr>))}
          {loaded && shown.length === 0 && <tr><td className="axf-sel" /><td colSpan={Math.max(cols.length, 1)} style={{ color: "#7f7f7f" }}>No records.</td></tr>}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.key === cur) + 1) : shown.length ? 1 : 0} of {shown.length}{filter ? " (Filtered)" : ""}</div>
    </div>
  );
  const viewOptions = views.map((v) => v.view);
  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true },   // Access: cmdAction.Visible = False in the form design
    cmdCancel: { onClick: onClose },
    cboViewName: { node: (<><input list="ws-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
      onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (viewOptions.includes(viewDraft)) setViewName(viewDraft); }}
      onKeyDown={(e) => { if (e.key === "Enter" && viewOptions.includes(viewDraft)) setViewName(viewDraft); }} />
      <datalist id="ws-view-list">{viewOptions.map((o) => <option key={o} value={o} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { if (!viewName) return; try { await api.deleteDatasheetView(C.holdName, viewName); loadViews(); setViewName("View 01"); } catch (e) { msg(describeError(e)); } } },
    cmdRefresh: { onClick: doRefresh },
    cmdWeekEndingDateRefresh: { onClick: doRefresh },
    cmdExportView: { onClick: exportView },
    cmdClearFilters: { onClick: () => { setFilter(""); setPco("0"); } },
    txtSearchFor: C.search ? { input: { value: filter, onChange: setFilter } } : undefined,
    cboPayrollCoOnSiteIDFilter: C.search ? { shown: true, selected: pco, onSelect: setPco,
      options: [{ value: "0", label: "<Payroll Co>" }, ...extra.payroll_cos.map((p) => ({ value: String(p.id), label: p.initials ?? "" }))] } : undefined,
    cmdZero: { onClick: zero },
    cmdHelp: { onClick: () => openHelp(kind) },
    txtWeekEndingDate: { input: { value: weTxt, onChange: setWeTxt, onCommit: () => { const p = parse(weTxt); if (p) { const f = friday(p); setDate(f); void refresh(f); } } } },
    txtStartReportDate: { value: addDays(we, -6) },
    txtPayrollDate: { value: addDays(we, 6) },
    txtEndReportDate: { value: we },
    cmdReportDateChangePrevious: { onClick: () => dateChange(-1), title: "Previous week" },
    cmdReportDateChangeNow: { onClick: () => dateChange(0), title: "This week" },
    cmdReportDateChangeNext: { onClick: () => dateChange(1), title: "Next week" },
    [C.sub]: { node: grid },
    ...Object.fromEntries([1, 2, 3, 4, 5].map((n) => [`tglView0${n}`, { checked: viewName === `View 0${n}`, onClick: () => { setViewName(`View 0${n}`); setViewDraft(`View 0${n}`); } } as Bind])),   // fraViewName_AfterUpdate
  };
  return <AccessWindow form={C.form} binds={binds} onClose={onClose} title={kind} sections={["FormHeader", "Section"]} />;
}
