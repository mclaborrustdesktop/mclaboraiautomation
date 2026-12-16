"use client";

/* frmEmployeesOnSitePerWeekSearch ("Employees On Site Per Week Report", This Week's cmdOnSite: SetPayrollCoOnSiteID 1,
 * Start = End = txtAssignDate). Drawn from the form's SaveAsText geometry, with the holding datasheet in the office
 * saved view and the Employee Counts subform. Ported: Form_Load, cmdRefresh (ReportDateSE_Valid), SetFilter (Payroll Co),
 * Clear Filters, the ReportDateSE date block (Assign Year, Start / End, Previous / Now / Next, report and payroll-check
 * days), Save / Delete / Export View (with the ReportDateSE export titles). */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };

const FORM = FORMS.frmEmployeesOnSitePerWeekSearch;
const HOLD = FORMS.frmEmployeesOnSitePerWeekSearchHolding;
const HOLD_FORM = "frmEmployeesOnSitePerWeekSearchHolding";
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
const ORDER = ["WeekEndingDate", "PayrollCoOnSiteInitials", "EmFirstName", "EmLastName", "EmMiddle"];

function iso(d: Date) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; }
function friday(s: string | Date): string {   // ThisWeekDayDate(date, 7)
  const d = typeof s === "string" ? new Date(`${s}T00:00:00`) : new Date(s);
  d.setDate(d.getDate() + ((5 - d.getDay() + 7) % 7));
  return iso(d);
}
function addDays(s: string, n: number) { const d = new Date(`${s}T00:00:00`); d.setDate(d.getDate() + n); return iso(d); }
function us(s: string) { const [y, m, d] = s.split("-").map(Number); return `${m}/${d}/${y}`; }
function parse(s: string): string | null {
  const m = s.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/);
  if (m) return iso(new Date(Number(m[3]) < 100 ? 2000 + Number(m[3]) : Number(m[3]), Number(m[1]) - 1, Number(m[2])));
  return /^\d{4}-\d{2}-\d{2}$/.test(s.trim()) ? s.trim() : null;
}
const LONG = (s: string) => axFormat(s, "Long Date");

export default function OnSiteSearch({ week, onClose, msg, hidden }: { week: string; onClose: () => void; msg: (t: string) => void; hidden?: boolean }) {
  const [start, setStart] = useState(friday(week));          // txtStartWeekEndingDate
  const [end, setEnd] = useState(friday(week));              // txtEndWeekEndingDate
  const [startTxt, setStartTxt] = useState(us(friday(week)));
  const [endTxt, setEndTxt] = useState(us(friday(week)));
  const [last, setLast] = useState<"start" | "end">("start");   // gvarReportDateSELastControl
  const [year, setYear] = useState("");
  const [pco, setPco] = useState("1");                      // SetPayrollCoOnSiteID 1
  const [data, setData] = useState<Awaited<ReturnType<typeof api.onsiteSearch>> | null>(null);
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState("View 01");
  const [viewDraft, setViewDraft] = useState("View 01");
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<string | null>(null);

  const loadedArgs = useRef({ start, end });                // the weeks the rows on screen were loaded for (the export is revalidated against them)
  const refresh = useCallback(async (s = start, e = end) => {   // cmdRefresh_Click
    try { setData(await api.onsiteSearch(s, e)); loadedArgs.current = { start: s, end: e }; } catch (x) { msg(describeError(x)); }
  }, [start, end, msg]);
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
  const rows = useMemo(() => {
    const rs = (data?.rows ?? []).map((r) => r as Row).filter((r) => pco === "0" || String(r.PayrollCoOnSiteID) === pco);   // SetFilter
    const cmp = (a: unknown, b: unknown) => a == null ? (b == null ? 0 : -1) : b == null ? 1 : String(a).localeCompare(String(b));
    return rs.sort((a, b) => { for (const k of ORDER) { const c = cmp(a[k], b[k]); if (c) return c; } return 0; });
  }, [data, pco]);
  const pcoName = pco === "0" ? null : data?.payroll_cos.find((c) => String(c.id) === pco)?.name ?? null;   // cboPayrollCoOnSiteName

  const setDates = (s: string, e: string) => { setStart(s); setEnd(e); setStartTxt(us(s)); setEndTxt(us(e)); };
  const dateChange = (dir: -1 | 0 | 1) => {   // ReportDateSE_DateChange (tglReportDateChangeLockStartEnd = False)
    const today = friday(new Date());
    if (last === "start") { const s = dir === 0 ? today : addDays(start, 7 * dir); setDates(s, end); }
    else { const e = dir === 0 ? today : addDays(end, 7 * dir); setDates(start, e); }
  };
  const doRefresh = () => {   // ReportDateSE_Valid, then refresh
    const s = parse(startTxt), e = parse(endTxt);
    if (!s) { msg("Please enter a value for Start Week Ending Friday."); return; }
    if (!e) { msg("Please enter a value for End Week Ending Friday."); return; }
    const sf = friday(s), ef = friday(e);
    if (ef < sf) { msg("Please enter a value for End Week Ending Friday that is greater than or equal to Start Week Ending Friday."); return; }
    setDates(sf, ef); refresh(sf, ef);
  };
  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(HOLD_FORM, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click: Rows 1:4 = title + ReportDateSE titles (+ payroll co name above)
    await saveView();
    const pre: (string | null)[][] = [[FORM.caption ?? "Employees On Site Per Week Report"],
      [`From: ${LONG(addDays(start, -6))}`, null, "Start Payroll Chk:", LONG(addDays(start, 6))],
      [`To: ${LONG(end)}`, null, "End Payroll Chk:", LONG(addDays(end, 6))], []];
    if (pcoName) pre.unshift([pcoName]);
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, preamble: pre.map((r) => cols.map((_, i) => r[i] ?? null)), headers: cols.map((c) => c.cap),
        rows: rows.map((r) => cols.map((c) => { const v = r[c.src]; return c.chk ? !!v : typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
        scope: { form: "Employees On Site", args: { start: loadedArgs.current.start, end: loadedArgs.current.end }, keys: rows.map((r) => String(r.key)) },   // payroll-company scoped: revalidated on the server
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeesOnSitePerWeekSearchHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} onClick={() => setCur(r.key)}>
            <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
            {cols.map((c) => { const v = r[c.src]; return (
              <td key={c.ctl} style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : c.chk ? "center" : undefined }}>
                {c.chk ? (v ? "☑" : "☐") : axFormat(v, c.fmt)}</td>); })}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, rows.findIndex((r) => r.key === cur) + 1) : rows.length ? 1 : 0} of {rows.length}{pco !== "0" ? " (Filtered)" : ""}</div>
    </div>
  );
  const counts = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeesOnSitePerWeekSearchCounts">
      <table className="axf-dstable"><thead><tr><th>Week Ending </th><th>SUB</th><th>Other</th><th>Total</th></tr></thead>
        <tbody>{(data?.counts ?? []).map((c) => (
          <tr key={String(c.WeekEndingDate)}><td>{axFormat(c.WeekEndingDate, "Short Date")}</td><td style={{ textAlign: "right" }}>{c.CountSUB as number ?? ""}</td>
            <td style={{ textAlign: "right" }}>{c.CountOther as number ?? ""}</td><td style={{ textAlign: "right" }}>{c.CountTotal as number}</td></tr>))}</tbody></table>
    </div>
  );

  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true },
    cmdCancel: { onClick: onClose },
    cboViewName: { node: (
      <><input list="eos-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="eos-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName("01 Default"); } catch (e) { msg(describeError(e)); } } },
    cmdRefresh: { onClick: doRefresh },
    cmdWeekEndingDateRefresh: { onClick: doRefresh },
    cmdExportView: { onClick: exportView },
    cboPayrollCoOnSiteIDFilter: { selected: pco, onSelect: setPco,
      options: [{ value: "0", label: "<Payroll Co>" }, ...(data?.payroll_cos ?? []).map((c) => ({ value: String(c.id), label: `${c.initials ?? ""}${c.active === "Inactive" ? " (Inactive)" : ""}` }))] },
    cboPayrollCoOnSiteName: { options: [{ value: "", label: pcoName ?? "" }], selected: "" },
    cmdClearFilters: { onClick: () => setPco("0") },
    cmdHelp: { onClick: () => openHelp("Employees On Site Per Week Report") },
    cboAssignYear: { selected: year, onSelect: (v) => {   // cboAssignYear_AfterUpdate: Start = Min Week End, End = Max Week End
      setYear(v); const y = data?.years.find((x) => String(x.year) === v); if (y) { setDates(friday(y.min.slice(0, 10)), friday(y.max.slice(0, 10))); setLast("start"); } },
      options: [{ value: "", label: "" }, ...(data?.years ?? []).map((y) => ({ value: String(y.year), label: String(y.year) }))] },
    txtStartWeekEndingDate: { input: { value: startTxt, onChange: (v) => { setStartTxt(v); setLast("start"); },
      onCommit: () => { const s = parse(startTxt); if (s) setDates(friday(s), end); } } },
    txtEndWeekEndingDate: { input: { value: endTxt, onChange: (v) => { setEndTxt(v); setLast("end"); },
      onCommit: () => { const e = parse(endTxt); if (e) setDates(start, friday(e)); } } },
    txtStartReportDate: { value: addDays(start, -6) },
    txtEndReportDate: { value: end },
    txtStartPayrollDate: { value: addDays(start, 6) },
    txtEndPayrollDate: { value: addDays(end, 6) },
    cmdReportDateChangePrevious: { onClick: () => dateChange(-1), title: "Previous week" },
    cmdReportDateChangeNow: { onClick: () => dateChange(0), title: "This week" },
    cmdReportDateChangeNext: { onClick: () => dateChange(1), title: "Next week" },
    sfrEmployeesOnSitePerWeekSearchHolding: { node: grid },
    sfrEmployeesOnSitePerWeekSearchCounts: { node: counts },
  };

  if (hidden) return null;
  return <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Employees On Site Per Week Report"} sections={["FormHeader", "Section"]} />;
}
