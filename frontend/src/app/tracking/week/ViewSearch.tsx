"use client";

/* The search forms with saved datasheet views that are not tied to one week (Class B), drawn from their SaveAsText geometry:
 *   frmFullTimeEmployeesByMonthSearch ("Full-Time Employees by Month", Admin): opens with no data; Year filter + Run Filter / Refresh ("Please select a value for <Select Year> and refresh the screen.")
 *   frmYearlyRevenueSearch             ("Yearly Revenue", Reports):            opens loaded (Form_Load -> cmdRefresh); Name search (live, or by the Search button), Years of No Business
 *   frmEmployeeReviewSearch            ("Employee Review Search", Admin):      opens loaded; Name search, Show Completed Reviews (default No), First and Last Weeks Assigned
 * All three: the view toggles (fraViewName), view combo / Save / Delete / Export View, Clear Filters, Zero (= Clear Filters + Form_Load), Go To column. Backend: app/report_forms.py. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

export type ViewKind = "Full-Time Employees by Month" | "Yearly Revenue" | "Employee Review Search" | "Current Jobs" | "All Jobs" | "OCIP Jobs" | "Rate Jobs" | "Shift Differential Jobs" | "Job Employees";
const PROJECT_MODES = ["Current Jobs", "All Jobs", "OCIP Jobs", "Rate Jobs", "Shift Differential Jobs", "Job Employees"];   // frmProjectSearch OpenArgs
type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Loaded = { rows: Record<string, unknown>[]; years?: number[]; captions?: string[]; message?: string | null; blocked?: string; payroll_cos?: { id: number; initials: string | null }[] };

const CFG = {
  "Full-Time Employees by Month": { form: FORMS.frmFullTimeEmployeesByMonthSearch, hold: FORMS.frmFullTimeEmployeesByMonthSearchHolding, holdName: "frmFullTimeEmployeesByMonthSearchHolding",
    sub: "sfrFullTimeEmployeesByMonthSearchHolding", autoLoad: false, order: ["YearNum", "PayrollCoOnSiteInitials", "MonthNum"], nameField: "" },
  "Yearly Revenue": { form: FORMS.frmYearlyRevenueSearch, hold: FORMS.frmYearlyRevenueSearchHolding, holdName: "frmYearlyRevenueSearchHolding",
    sub: "sfrYearlyRevenueSearchHolding", autoLoad: true, order: ["CustBusName"], nameField: "CustBusName" },
  "Current Jobs": { form: FORMS.frmProjectSearch, hold: FORMS.frmProjectSearchHolding, holdName: "frmProjectSearchHolding",
    sub: "sfrProjectSearchHolding", autoLoad: true, order: ["CustBusName", "WeekEndingDate", "SiteName"], nameField: "CustBusName" },
  "All Jobs": { form: FORMS.frmProjectSearch, hold: FORMS.frmProjectSearchHolding, holdName: "frmProjectSearchHolding", sub: "sfrProjectSearchHolding", autoLoad: true, order: [], nameField: "CustBusName", defaultView: "01 Default All Jobs" },
  "OCIP Jobs": { form: FORMS.frmProjectSearch, hold: FORMS.frmProjectSearchHolding, holdName: "frmProjectSearchHolding", sub: "sfrProjectSearchHolding", autoLoad: true, order: ["CustBusName", "WeekEndingDate", "SiteName"], nameField: "CustBusName", defaultView: "01 Default OCIP Jobs" },
  "Rate Jobs": { form: FORMS.frmProjectSearch, hold: FORMS.frmProjectSearchHolding, holdName: "frmProjectSearchHolding", sub: "sfrProjectSearchHolding", autoLoad: true, order: ["WeekEndingDate DESC", "CustBusName", "SiteName"], nameField: "CustBusName", defaultView: "01 Default Rate Jobs" },
  "Shift Differential Jobs": { form: FORMS.frmProjectSearch, hold: FORMS.frmProjectSearchHolding, holdName: "frmProjectSearchHolding", sub: "sfrProjectSearchHolding", autoLoad: true, order: ["CustBusName", "WeekEndingDate", "SiteName"], nameField: "CustBusName", defaultView: "01 Default Shift Differential Jobs" },
  "Job Employees": { form: FORMS.frmProjectSearch, hold: FORMS.frmProjectSearchHolding, holdName: "frmProjectSearchHolding", sub: "sfrProjectSearchHolding", autoLoad: true, order: [], nameField: "CustBusName" },
  "Employee Review Search": { form: FORMS.frmEmployeeReviewSearch, hold: FORMS.frmEmployeeReviewSearchHolding, holdName: "frmEmployeeReviewSearchHolding",
    sub: "sfrEmployeeReviewSearchHolding", autoLoad: true, order: ["FullName", "GroupNum"], nameField: "FullName" },
} as const;
const ROW_H = 21;            // one datasheet row (px); beyond BIG_ROWS only the rows in view are drawn - Yearly Revenue lists EVERY customer (100,000+ on the real data)
const BIG_ROWS = 400;
const OFFICE_ONLY = "Restricted health information: its source column is not in the approved website mirror - never read, shown empty.";

export default function ViewSearch({ kind, onClose, onGoTo, onNotes, msg, ask, reloadTick, week }: { kind: ViewKind; week?: string; onClose: () => void; msg: (t: string, title?: string) => void;
  onGoTo?: (to: { type: "customer" | "employee"; id: number }) => void; onNotes?: (employeeId: number, history: boolean) => void; reloadTick?: number;
  ask?: (a: { title: string; text: string; onYes: () => void; onNo?: () => void }) => void }) {
  const C = CFG[kind];
  const det = C.hold.sections.find((s) => s.kind === "Section")!;
  const label = useMemo(() => new Map(det.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""])), [det]);
  const ctl = useMemo(() => new Map(det.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c])), [det]);
  const [rows, setRows] = useState<Row[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [captions, setCaptions] = useState<string[]>([]);
  const [blocked, setBlocked] = useState<string | null>(null);
  const [pcos, setPcos] = useState<{ id: number; initials: string | null }[]>([]);
  const [year, setYear] = useState("0");                       // cboYearNumFilter (Full-Time): "0" = <Select Year>
  const [years, setYears] = useState<number[]>([]);
  const [pco, setPco] = useState("0");
  const [search, setSearch] = useState("");                    // txtSearchFor
  const [job, setJob] = useState("");                        // txtSearchForJob (Current Jobs: SiteName Like)
  const [applied, setApplied] = useState("");                  // the text the datasheet is actually filtered by (the Search button commits it when "Use Button" is Yes)
  const [useButton, setUseButton] = useState(false);           // fraUseButton
  const [noBiz, setNoBiz] = useState(0);                       // fraYearsOfNoBusiness
  const [showCompleted, setShowCompleted] = useState(false);   // fraShowCompletedReviews
  const [weeksAssigned, setWeeksAssigned] = useState(false);   // cmdFirstAndLastWeeksAssigned was pressed
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const DEFAULT_VIEW = (C as { defaultView?: string }).defaultView ?? "View 01";   // the view Form_Load selects (mstrcDefaultView...)
  const [viewName, setViewName] = useState(DEFAULT_VIEW);
  const [viewDraft, setViewDraft] = useState("View 01");
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<string | null>(null);
  const [goTo, setGoTo] = useState("");
  const [scroll, setScroll] = useState({ top: 0, h: 600 });
  const [sel, setSel] = useState<Set<string>>(new Set());     // ActionSelect = 'X' (txtActionSelect_Click toggles it)

  const loadedYear = useRef(year);                          // the year the Full-Time rows on screen were loaded for (the export is revalidated against it)
  const fetchRows = useCallback(async (wa = weeksAssigned, yr = year): Promise<boolean> => {
    try {
      let d: Loaded;
      if (kind === "Yearly Revenue") d = await api.yearlyRevenue();
      else if (kind === "Current Jobs") d = await api.currentJobs(week ?? "");
      else if (PROJECT_MODES.includes(kind)) d = await api.projectJobs(kind);
      else if (kind === "Employee Review Search") d = await api.employeeReviews(wa);
      else d = await api.fullTimeByMonth(Number(yr));
      loadedYear.current = yr;
      setRows(d.rows.map((r) => r as Row)); setCaptions(d.captions ?? []); setBlocked(d.blocked ?? null); setLoaded(true);
      if (d.years) setYears(d.years);
      if (d.payroll_cos) setPcos(d.payroll_cos);
      if (d.message) msg(d.message);
      return true;
    } catch (e) { msg(describeError(e)); return false; }
  }, [kind, weeksAssigned, year, msg]);
  useEffect(() => { if (C.autoLoad) void fetchRows(false); else api.fullTimeByMonth(new Date().getFullYear()).then((d) => { setYears(d.years ?? []); setPcos(d.payroll_cos ?? []); }).catch(() => {});   // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { if (reloadTick) void fetchRows(weeksAssigned); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadTick]);
  const loadViews = useCallback(() => { api.datasheetViews(C.holdName).then(setViews).catch(() => {}); }, [C.holdName]);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => {
    api.datasheetView(C.holdName, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(C.hold), c)); setViewDraft(viewName); }).catch(() => { setLayout(designLayout(C.hold)); setViewDraft(viewName); });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewName]);

  const hiddenRev = (src: string) => { const m = src.match(/^Revenue(\d\d)$/); return !!m && kind === "Yearly Revenue" && loaded && Number(m[1]) > captions.length; };   // frm.Controls(...).ColumnHidden = True beyond the years found
  const cols = useMemo(() => (layout ?? []).filter((c) => ctl.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const k = ctl.get(c.column)!;
    const src = k.src ?? "";
    const rv = src.match(/^Revenue(\d\d)$/);
    const cap = rv && kind === "Yearly Revenue" && captions[Number(rv[1]) - 1] ? captions[Number(rv[1]) - 1] : c.label ?? label.get(c.column) ?? src ?? c.column;
    return { ctl: c.column, src, hidden: c.hidden || hiddenRev(src), cap, fmt: k.fmt, chk: k.t === "CheckBox", w: c.width < 0 ? k.w : Math.round(c.width / 15) };
  }), [layout, ctl, label, captions, kind, loaded]);   // eslint-disable-line react-hooks/exhaustive-deps
  const vis = cols.filter((c) => !c.hidden);

  const shown = useMemo(() => {
    let rs = rows;
    const f = applied.trim().toLowerCase();
    if (f && C.nameField) rs = rs.filter((r) => String(r[C.nameField] ?? "").toLowerCase().includes(f));
    if (PROJECT_MODES.includes(kind) && job.trim()) rs = rs.filter((r) => String(r.SiteName ?? "").toLowerCase().includes(job.trim().toLowerCase()));   // SetFilter: SiteName Like '*text*'                                      // SetFilter: CustBusName / Fullname Like '*text*'
    if (kind === "Full-Time Employees by Month" && pco !== "0") rs = rs.filter((r) => String(r.PayrollCoOnSiteID) === pco);                         // PayrollCoOnSiteID=n
    if (kind === "Yearly Revenue" && noBiz > 0) {                                                                                               // RevenueTotal Is Not Null AND Revenue(15-n)..Revenue(15) Is Null
      rs = rs.filter((r) => r.RevenueTotal != null && Array.from({ length: noBiz + 1 }, (_, i) => 15 - noBiz + i).every((n) => r[`Revenue${String(n).padStart(2, "0")}`] == null));
    }
    if (kind === "Employee Review Search" && !showCompleted) rs = rs.filter((r) => r.ReviewCompleteDate == null);                                  // ReviewCompleteDate Is Null
    const cmp = (a: unknown, b: unknown) => a == null ? (b == null ? 0 : -1) : b == null ? 1 : typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b), undefined, { sensitivity: "accent" });
    return [...rs].sort((a, b) => { for (const o of C.order) { const desc = o.endsWith(" DESC"); const k = desc ? o.slice(0, -5) : o; const c = cmp(a[k], b[k]); if (c) return desc ? -c : c; } return 0; });
  }, [rows, applied, job, pco, noBiz, showCompleted, kind, C]);
  const filtered = !!applied || !!job.trim() || pco !== "0" || noBiz > 0;

  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(C.holdName, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click: Save View, then ExportView
    await saveView();
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, preamble: [[C.form.caption ?? kind], []], headers: vis.map((c) => c.cap),
        rows: shown.map((r) => vis.map((c) => { const v = c.src ? r[c.src] : null; return typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
        ...(kind === "Full-Time Employees by Month" || kind === "Job Employees" ? { scope: { form: kind, args: kind === "Full-Time Employees by Month" ? { year: Number(loadedYear.current) } : {}, keys: shown.map((r) => String(r.key)) } } : {}),   // payroll-company scoped: revalidated on the server
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };
  const refresh = async () => {   // cmdRefresh_Click / cmdRunFilter1_Click
    if (kind === "Full-Time Employees by Month" && year === "0") { msg("Please select a value for <Select Year> and refresh the screen."); return; }
    await fetchRows(weeksAssigned, year);
  };
  const clearFilters = () => { setSearch(""); setApplied(""); setJob(""); setPco("0"); setNoBiz(0); };
  const zero = () => {   // cmdZero_Click = Clear Filters + Form_Load
    clearFilters(); setViewName(DEFAULT_VIEW); setShowCompleted(false); setWeeksAssigned(false); setYear("0"); setCur(null);
    if (C.autoLoad) void fetchRows(false); else { setRows([]); setLoaded(false); setBlocked(null); }
  };
  const goToColumn = (name: string) => {   // cboGoToViewColumn_AfterUpdate: a hidden column asks "Show Column?"
    const c = cols.find((x) => x.ctl === name);
    if (!c) return;
    const go = () => { document.querySelector(`[aria-label="${C.holdName}"] th[data-col="${name}"]`)?.scrollIntoView({ inline: "center", block: "nearest" }); };
    if (c.hidden) {
      const show = () => { setLayout((l) => (l ?? []).map((x) => x.column === name ? { ...x, hidden: false } : x)); setTimeout(go, 50); };
      if (ask) ask({ title: "Show Column?", text: `The column '${c.cap}' is hidden.  Would you like to make it visible?`, onYes: show }); else show();
    } else go();
    setGoTo("");
  };

  const dbl = (c: { src: string }, r: Row) => {
    if (kind === "Yearly Revenue" && c.src === "CustBusName") onGoTo?.({ type: "customer", id: Number(r.CustomerID) });                       // txtCustBusName_DblClick
    if (kind === "Employee Review Search") {
      if (c.src === "EmFirstName") onGoTo?.({ type: "employee", id: Number(r.EmployeeID) });                                                     // txtEmFirstName_DblClick
      if (c.src === "ReviewRequests") onNotes?.(Number(r.EmployeeID), false);                                                                           // txtReviewRequests_DblClick
    }
  };
  const big = shown.length > BIG_ROWS;
  const first = big ? Math.max(0, Math.floor(scroll.top / ROW_H) - 25) : 0;
  const last = big ? Math.min(shown.length, first + Math.ceil(scroll.h / ROW_H) + 60) : shown.length;
  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label={C.holdName} onScroll={big ? (e) => setScroll({ top: e.currentTarget.scrollTop, h: e.currentTarget.clientHeight }) : undefined}>
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{vis.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {big && first > 0 && <tr aria-hidden="true" style={{ height: first * ROW_H }}><td colSpan={Math.max(vis.length, 1) + 1} style={{ padding: 0, border: 0 }} /></tr>}
          {shown.slice(first, last).map((r) => (
            <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} data-key={r.key} onClick={() => setCur(r.key)} style={big ? { height: ROW_H } : undefined}>
              <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
              {vis.map((c) => { const v = r[c.src];
                if (kind === "Employee Review Search" && c.src === "EmployeeNotesHistory")        // txtEmployeeNotesHistory_Click: the employee's notes
                  return <td key={c.ctl} data-col={c.ctl} style={{ width: c.w, maxWidth: c.w }}><button type="button" className="axf-link" aria-label="Notes" onClick={() => onNotes?.(Number(r.EmployeeID), true)}
                    style={{ all: "unset", cursor: "pointer", color: "#0000ee", textDecoration: "underline" }}>{String(v ?? "")}</button></td>;
                if (c.src === "ActionSelect")   // txtActionSelect_Click: ActionSelect = 'X' / Null
                  return <td key={c.ctl} data-col={c.ctl} role="checkbox" aria-checked={sel.has(r.key)} aria-label={`Select ${String(r.FullName ?? r.MonthDesc ?? r.key)}`} style={{ width: c.w, maxWidth: c.w, textAlign: "center", cursor: "pointer" }}
                    onClick={(e) => { e.stopPropagation(); setSel((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; }); }}>{sel.has(r.key) ? "X" : ""}</td>;
                return (<td key={c.ctl} data-col={c.ctl} onDoubleClick={() => dbl(c, r)} title={c.src === "EmployeePayrollCoOnSiteHealthInsuranceNotes" ? OFFICE_ONLY : undefined}
                  style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : undefined }}>
                  {c.chk ? (v ? "☑" : "☐") : axFormat(v, c.fmt)}</td>); })}
            </tr>))}
          {big && last < shown.length && <tr aria-hidden="true" style={{ height: (shown.length - last) * ROW_H }}><td colSpan={Math.max(vis.length, 1) + 1} style={{ padding: 0, border: 0 }} /></tr>}
          {blocked && <tr><td className="axf-sel" /><td colSpan={Math.max(vis.length, 1)} style={{ color: "#a00000" }}>{blocked}</td></tr>}
          {loaded && !blocked && shown.length === 0 && <tr><td className="axf-sel" /><td colSpan={Math.max(vis.length, 1)} style={{ color: "#7f7f7f" }}>No records.</td></tr>}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.key === cur) + 1) : shown.length ? 1 : 0} of {shown.length}{filtered ? " (Filtered)" : ""}</div>
    </div>
  );
  const viewOptions = views.map((v) => v.view);
  const opt = (v: string, l = v) => ({ value: v, label: l });
  const radio = (names: string[], vals: number[], cur_: number, set: (n: number) => void) => Object.fromEntries(names.map((n, i) => [n, { checked: cur_ === vals[i], onCheck: () => set(vals[i]), onClick: () => set(vals[i]) } as Bind]));
  const fraOpts = (grp: string) => C.form.sections.flatMap((s) => s.controls).filter((c) => c.parent === grp && (c.t === "OptionButton" || c.t === "ToggleButton"));
  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true },   // Access: cmdAction.Visible = False in the form design (Yearly Revenue: in Form_Load); the selection mode that shows it is not used from the menu
    cmdCancel: { onClick: onClose }, cmdHelp: { onClick: () => openHelp(PROJECT_MODES.includes(kind) ? "Job Search" : kind) },
    cboViewName: { node: (<><input list="vs-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
      onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (viewOptions.includes(viewDraft)) setViewName(viewDraft); }}
      onKeyDown={(e) => { if (e.key === "Enter" && viewOptions.includes(viewDraft)) setViewName(viewDraft); }} />
      <datalist id="vs-view-list">{viewOptions.map((o) => <option key={o} value={o} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { if (!viewName) return; try { await api.deleteDatasheetView(C.holdName, viewName); loadViews(); setViewName(DEFAULT_VIEW); } catch (e) { msg(describeError(e)); } } },
    cmdRefresh: { onClick: () => void refresh() }, cmdRunFilter1: { onClick: () => void refresh() },
    cmdExportView: { onClick: exportView }, cmdClearFilters: { onClick: clearFilters }, cmdZero: { onClick: zero },
    cboGoToViewColumn: { shown: true, selected: goTo, onSelect: goToColumn, options: [opt(""), ...cols.map((c) => opt(c.ctl, c.cap))] },
    txtSearchFor: { input: { value: search, onChange: (v) => { setSearch(v); if (!useButton) setApplied(v); } } },      // txtSearchFor_Change -> SetFilter (unless "Use Button")
    cmdSearch: { disabled: !useButton, onClick: () => setApplied(search) },
    // frmProjectSearch: txtSearchForJob; Post a Job (frmPostAJob) writes the job posting (HidePost / PostType are not approved, write-back is OFF); the view toggles, Delete Post and the rate-report browse are hidden by Form_Load
    txtSearchForJob: { input: { value: job, onChange: setJob } },
    cmdPostAJob: { onClick: () => msg("Post a Job opens frmPostAJob, which writes the job posting (tblProject.HidePost / PostType are not in the approved mirror) - production write-back is OFF, so the website cannot post jobs.", "Post a Job") },
    // Rate Jobs shows the rate-report browse button (Form_Load); the link column it opens (tblProjectWeeks.HLinkRateReport) is not approved
    cmdHLinkRateReportBrowse: kind === "Rate Jobs" ? { shown: true, onClick: () => msg("The rate-report link (tblProjectWeeks.HLinkRateReport) is not in the approved website mirror, so the website cannot browse for or open a rate report.", "Rate Report") } : { hidden: true },
    cmdDeletePost: { hidden: true },
    ...(PROJECT_MODES.includes(kind) ? { fraViewName: { hidden: true } as Bind, lblTitle: { cap: kind === "Current Jobs" ? "Current Jobs" : kind } } : {}),
    ...radio(["Option135", "Option138"], [-1, 0], useButton ? -1 : 0, (n) => { setUseButton(n === -1); if (n === 0) setApplied(search); }),
    ...radio(fraOpts("fraYearsOfNoBusiness").map((o) => o.n), fraOpts("fraYearsOfNoBusiness").map((o) => Number(o.ov ?? 0)), noBiz, setNoBiz),
    cboYearNumFilter: { shown: true, selected: year, onSelect: setYear, options: [opt("0", "<Select Year>"), ...years.map((y) => opt(String(y)))] },
    cboPayrollCoOnSiteIDFilter: { shown: true, selected: pco, onSelect: setPco, options: [opt("0", "<Payroll Co>"), ...pcos.map((p) => opt(String(p.id), p.initials ?? ""))] },
    cmdFirstAndLastWeeksAssigned: { onClick: async () => { setWeeksAssigned(true); await fetchRows(true); } },
    ...radio(fraOpts("fraShowCompletedReviews").map((o) => o.n), fraOpts("fraShowCompletedReviews").map((o) => (o.ov === undefined ? -1 : Number(o.ov))), showCompleted ? -1 : 0, (n) => setShowCompleted(n === -1)),
    ...Object.fromEntries([1, 2, 3, 4, 5, 6].map((n) => [`tglView0${n}`, { checked: viewName === `View 0${n}`, onClick: () => { setViewName(`View 0${n}`); setViewDraft(`View 0${n}`); } } as Bind])),
    [C.sub]: { node: grid },
  };
  return <AccessWindow form={C.form} binds={binds} onClose={onClose} title={kind} sections={["FormHeader", "Section", "FormFooter"]} />;
}
