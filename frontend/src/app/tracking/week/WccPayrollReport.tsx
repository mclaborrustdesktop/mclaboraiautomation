"use client";

/* frmWCCPayrollReportByCustomerSearch ("WCC Payroll / Sales Report By Customer", This Week's
 * cmdWCCPayrollSalesReportByCustomer: SetStateID Null, SetAddressStateType 2, SetPayrollCoOnSiteID Null, Start = End =
 * txtAssignDate). Drawn from the form's SaveAsText geometry with the holding datasheet in the office saved view.
 * Ported: Form_Load, cmdRefresh (the State prompt, ReportDateSE_Valid; the figures are app.wccreport on the server),
 * SetFilter (Show Customers: All / with 1 WCC / with >1 WCC), Clear Filters, Zero, the State and Payroll Company lists
 * (OpenEditListBox), MA/Others WC Report, Address state type, Adjust NY (ShowHideAdjustNY), No Employee Exclusions,
 * Additional Updates (UpdateLogicList), Change Penalty, the State Rate / Penalty % cells (CalcWccMLSCost), the Select
 * column, the ReportDateSE date block, the view toggles, Save / Delete / Export View and the column tip line. */
import { openHelp } from "./axHelp";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Init = Awaited<ReturnType<typeof api.wccPayrollReportInit>>;

const FORM = FORMS.frmWCCPayrollReportByCustomerSearch;
const HOLD = FORMS.frmWCCPayrollReportByCustomerSearchHolding;
const HOLD_FORM = "frmWCCPayrollReportByCustomerSearchHolding";
const SCREEN = "WCC Payroll / Sales Report by Customer";
const OPEN_ARGS = "WCC Payroll / Sales Report By Customer";   // the OpenArgs This Week passes (lblTitle and the export titles)
const DEFAULT_VIEW = "View 01";                                // mstrcDefaultView
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
/* ControlTipText of the datasheet controls: =ShowControlTipText([ctl], [Parent].[lblControlTipText]) on mouse move */
const TIPS: Record<string, string> = {
  txtActionSelect: "Select", txtWCCDescription: "WCC", txtTotalRegPayroll: "Regular Payroll = 40 Hrs", txtTotalOTPayroll: "OT Payroll = Hours > 40",
  txtTotalPayroll: "Total Payroll WC = Regular Payroll + Adjusted OT for WC + Sick + Vacation + Comm", txtTotalTravel: "Travel", txtTotalPerDiem: "Per Diem",
  txtTotalSick: "Sick", txtTotalVacation: "Vacation", txtTotalCommissions: "Commissions", txtTotalInvoiceAmount: "Total Sales", txtTotalParking: "Parking",
  txtWccStateRate: "State Rate", txtWccPenalty: "Penalty %", txtWccMLSCost: "MLS Cost per $100", txtTotalSickCost: "Sick Cost",
  txtTotalVacationCost: "Vacation Cost", txtTotalCommissionsCost: "Commissions Cost", txtTotalPerDiemCost: "Per Diem Cost", txtTotalTravelCost: "Travel Cost",
  txtTotalCost: "TOTAL COST", txtTotalRegPayrollCost: "Reg Payroll Cost", txtTotalOTPayrollCost: "OT Payroll Cost", txtPolicyCost: "Policy Cost",
  txtCustBusName: "Customer", txtTotalOTPayrollWC: "Adjusted OT for WC = 2/3 of OT Payroll", txtTotalGrossPayroll: "Gross Payroll = Regular Payroll + OT Payroll",
  txtSalesman: "Salesman", txtTotalInvoiceAmountSUB: "Sales for SUB Employees", txtTotalInvoiceAmountEmployee: "Sales for Regular Employees",
};
const COSTS: [string, string][] = [["TotalSick", "TotalSickCost"], ["TotalVacation", "TotalVacationCost"], ["TotalCommissions", "TotalCommissionsCost"],
  ["TotalPerDiem", "TotalPerDiemCost"], ["TotalTravel", "TotalTravelCost"]];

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
const DDDD = (s: string) => new Date(`${s}T00:00:00`).toLocaleDateString("en-US", { weekday: "long", month: "long", day: "2-digit", year: "numeric" }).replace(/,/g, "");
const num = (v: unknown): number | null => (v == null || v === "" ? null : Number(v));
const nz = (v: unknown) => num(v) ?? 0;
const cur4 = (v: number) => Math.round(v * 1e4) / 1e4;
/* basRoundToLarger.RoundToLarger: Format(v, "#.##") - half away from zero from the 15 significant digits; Null stays Null */
export function roundToLarger(v: number | null, decimals = 2): number | null {
  if (v == null) return null;
  if (v === 0) return 0;
  const x = Number(v.toPrecision(15)), f = 10 ** decimals;
  return (Math.sign(x) * Math.round(Number((Math.abs(x) * f).toPrecision(15)))) / f;
}
/* qry..._UpdateCosts + _UpdateTotalCost + _UpdatePolicyCost (rounded = the queries; unrounded = the subform's CalcWccMLSCost) */
function costs(r: Row, rounded: boolean): Row {
  const mls = num(r.WccMLSCost);
  const cost = (total: unknown) => { const t = num(total); if (mls == null || t == null) return null; const v = (mls * t) / 100; return rounded ? roundToLarger(v) : v; };
  const o: Row = { ...r };
  for (const [t, c] of COSTS) o[c] = cost(r[t]);
  o.TotalCost = cur4(COSTS.reduce((a, [, c]) => a + nz(o[c]), 0));
  o.TotalRegPayrollCost = cost(r.TotalRegPayroll);
  o.TotalOTPayrollCost = cost(r.TotalOTPayroll);
  o.PolicyCost = cur4(nz(o.TotalCost) + nz(o.TotalRegPayrollCost) + nz(o.TotalOTPayrollCost));
  return o;
}

type Pick = { title: string; items: { id: number; cells: string[] }[]; chosen: Set<number>; onOk: (ids: number[]) => void };

export default function WccPayrollReport({ week, onClose, msg, ask, hidden }: {
  week: string; onClose: () => void; msg: (text: string, title?: string) => void;
  ask: (a: { title: string; text: string; onYes: () => void; onNo?: () => void }) => void; hidden?: boolean;
}) {
  const [init, setInit] = useState<Init | null>(null);
  const [closed, setClosed] = useState<string | null>(null);   // real data: the report's fields are not approved
  const [start, setStart] = useState(friday(week));
  const [end, setEnd] = useState(friday(week));
  const [startTxt, setStartTxt] = useState(us(friday(week)));
  const [endTxt, setEndTxt] = useState(us(friday(week)));
  const [last, setLast] = useState<"start" | "end">("start");   // gvarReportDateSELastControl
  const [year, setYear] = useState("");
  const [stateIds, setStateIds] = useState<number[]>([]);       // txtStateIDFilter (Null on open)
  const [stateTxt, setStateTxt] = useState("<State>");          // txtStateFilter
  const [pcoIds, setPcoIds] = useState<number[]>([]);           // txtPayrollCoOnSiteIDFilter
  const [addr, setAddr] = useState<1 | 2>(2);                   // fraAddressStateType
  const [maOthers, setMaOthers] = useState(false);              // tglMAOthersWCReport
  const [showWcc, setShowWcc] = useState<0 | 1 | 2>(0);         // fraFilterCustomersWithWCC
  const [noExcl, setNoExcl] = useState(false);                  // chkNoEmployeeExclusions
  const [adjustNY, setAdjustNY] = useState(false);              // chkAdjustNY
  const [updates, setUpdates] = useState<number[]>([]);         // txtUpdateLogicID
  const [penalty, setPenalty] = useState("");                   // txtChangePenalty
  const [rows, setRows] = useState<Row[]>([]);
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState(DEFAULT_VIEW);
  const [viewDraft, setViewDraft] = useState(DEFAULT_VIEW);
  const [viewTgl, setViewTgl] = useState(0);                    // fraViewName
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<string | null>(null);
  const [tip, setTip] = useState("");                           // lblControlTipText
  const [pick, setPick] = useState<Pick | null>(null);
  const [busy, setBusy] = useState(false);

  const nyShown = useMemo(() => {   // ShowHideAdjustNY
    const a = init?.adjust_ny; if (!a) return false;
    return (start >= a.start && start <= a.end) || (end >= a.start && end <= a.end) || (start <= a.start && end >= a.end);
  }, [init, start, end]);
  useEffect(() => { if (!nyShown) setAdjustNY(false); }, [nyShown]);

  const lastReq = useRef<Parameters<typeof api.wccPayrollReportRefresh>[0] | null>(null);   // the request the rows on screen came from (the export is revalidated against it on the server)
  const refresh = useCallback(async (o?: { s?: string; e?: string; states?: number[]; upd?: number[] }) => {   // cmdRefresh_Click
    const s = o?.s ?? start, e = o?.e ?? end;
    setBusy(true);
    try {
      const req = { start: s, end: e, state_ids: o?.states ?? stateIds, payroll_co_ids: pcoIds, address_state_type: addr,
        adjust_ny: adjustNY && nyShown, no_employee_exclusions: noExcl, updates: o?.upd ?? updates };
      const r = await api.wccPayrollReportRefresh(req);
      if (r.message) { msg(r.message, r.title); return; }
      lastReq.current = req;
      setRows((r.rows ?? []) as Row[]);
    } catch (x) { msg(describeError(x)); } finally { setBusy(false); }
  }, [start, end, stateIds, pcoIds, addr, adjustNY, nyShown, noExcl, updates, msg]);

  useEffect(() => {   // Form_Load: the lists, View 01, then cmdRefresh_Click (State is Null, so it answers with the prompt)
    api.wccPayrollReportInit().then((d) => { setInit(d); refresh({ states: [] }); }).catch((x) => setClosed(describeError(x)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => { api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); }).catch(() => setLayout(null)); }, [viewName]);

  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt, w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);
  const shown = useMemo(() => rows.filter((r) => showWcc === 0 || (showWcc === 1 ? r.CountOfSortValue === 2 : Number(r.CountOfSortValue) > 2)), [rows, showWcc]);   // SetFilter

  const pcoTxt = pcoIds.length ? pcoIds.map((i) => init?.payroll_cos.find((c) => c.id === i)?.initials ?? "").join(", ") : "<Payroll Co>";
  const updTxt = updates.length ? (init?.update_logic ?? []).filter((u) => updates.includes(u.id)).map((u) => u.name).join(", ") : "<Additional Updates>";
  const setDates = (s: string, e: string) => { setStart(s); setEnd(e); setStartTxt(us(s)); setEndTxt(us(e)); };
  const dateChange = (dir: -1 | 0 | 1) => {   // ReportDateSE_DateChange (tglReportDateChangeLockStartEnd = False)
    const today = friday(new Date());
    if (last === "start") setDates(dir === 0 ? today : addDays(start, 7 * dir), end);
    else setDates(start, dir === 0 ? today : addDays(end, 7 * dir));
  };
  const doRefresh = () => {
    const s = parse(startTxt), e = parse(endTxt);
    if (stateIds.length && !s) { msg("Please enter a value for Start Week Ending Friday.", "Check Dates"); return; }
    if (stateIds.length && !e) { msg("Please enter a value for End Week Ending Friday.", "Check Dates"); return; }
    const sf = s ? friday(s) : start, ef = e ? friday(e) : end;
    setDates(sf, ef); refresh({ s: sf, e: ef });
  };
  const pickStates = () => setPick({ title: "<State>", chosen: new Set(stateIds), items: (init?.states ?? []).map((s) => ({ id: s.id, cells: [s.state] })),
    onOk: (ids) => {   // lblStateFilterSelect_Click: a changed list switches MA/Others WC Report off
      const txt = ids.length ? ids.map((i) => init?.states.find((s) => s.id === i)?.state ?? "").join(", ") : "<State>";
      setStateIds(ids); setStateTxt(txt);
      if (maOthers && txt !== (init?.ma_others.states ?? "")) setMaOthers(false);
    } });
  const pickPcos = () => setPick({ title: "<Payroll Co>", chosen: new Set(pcoIds), items: (init?.payroll_cos ?? []).map((c) => ({ id: c.id, cells: [c.initials ?? "", c.active, c.name ?? ""] })),
    onOk: setPcoIds });
  const pickUpdates = () => setPick({ title: "<Additional Updates>", chosen: new Set(updates), items: (init?.update_logic ?? []).map((u) => ({ id: u.id, cells: [u.name, u.desc] })),
    onOk: setUpdates });
  const toggleMa = () => {   // tglMAOthersWCReport_AfterUpdate
    if (!maOthers) {
      const ids = (init?.ma_others.ids ?? "").split(",").map((x) => Number(x.trim())).filter((x) => x > 0);
      setMaOthers(true); setStateTxt(init?.ma_others.states ?? "<State>"); setStateIds(ids);
    } else { setMaOthers(false); setStateTxt("<State>"); setStateIds([]); }
  };
  const changePenalty = () => {   // cmdChangePenalty_Click
    const p = penalty.trim() === "" ? null : Number(penalty);
    if (p == null || Number.isNaN(p)) { msg("Please enter a value for Change Penalty % to.", "Missing Information"); return; }
    ask({ title: "Change Penalty?", text: "This will change the Penalty % value for all records where State Rate is greater than 0.  Continue?",
      onYes: () => setRows((rs) => rs.map((r) => costs(nz(r.WccStateRate) > 0 ? { ...r, WccPenalty: p, WccMLSCost: nz(r.WccStateRate) * p } : r, true))) });
  };
  const editRate = (key: string, field: "WccStateRate" | "WccPenalty", text: string) => {   // AfterUpdate =CalcWccMLSCost()
    const v = text.trim() === "" ? null : Number(text);
    if (v != null && Number.isNaN(v)) return;
    setRows((rs) => rs.map((r) => {
      if (r.key !== key) return r;
      const o: Row = { ...r, [field]: v };
      const a = num(o.WccStateRate), b = num(o.WccPenalty);
      o.WccMLSCost = a == null || b == null ? null : a * b;
      return costs(o, false);
    }));
  };
  const zero = () => {   // cmdZero_Click: cmdClearFilters_Click, then Form_Load again
    setShowWcc(0); setStateIds([]); setStateTxt("<State>"); setPcoIds([]); setAddr(2); setMaOthers(false); setNoExcl(false); setAdjustNY(false); setUpdates([]);
    setDates(friday(week), friday(week)); setLast("start"); setViewName(DEFAULT_VIEW); setViewTgl(0); setRows([]);
    msg("Please select a value for State, and a Payroll Company (if needed).\r\n\r\nAnd then click the Refresh button..", "Refresh");
  };
  const saveView = async (name = viewDraft.trim()) => {
    if (!name || !layout) return;
    try { await api.saveDatasheetView(HOLD_FORM, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click: seven title rows above the view
    if (!viewName) { msg("Please select a view before attempting to Export.", "Export View Failed"); return; }
    await saveView();
    const type = addr === 1 ? "Emp Mailing" : "Job";
    const all = stateIds.length === 0;
    const pcoNames = pcoIds.length ? [...pcoIds].sort((a, b) => a - b).map((i) => init?.payroll_co_names[String(i)] ?? "").join(", ") : "All Payroll Companies";
    const title = all ? `${OPEN_ARGS}, All States (${type})` : `${OPEN_ARGS}, States (${type}): ${maOthers ? "CT, MA, ME, NY, RI" : stateTxt}`;
    const sum = `${OPEN_ARGS.replace(/\//g, "-")} - ${all ? "All States" : maOthers ? "MA" : stateTxt.replace(/,/g, "")}`;
    const pre: (string | null)[][] = [[pcoNames], [title],
      [`From: ${LONG(addDays(start, -6))}`, null, "Start Payroll Chk:", LONG(addDays(start, 6))], [`To: ${LONG(end)}`, null, "End Payroll Chk:", LONG(addDays(end, 6))],
      [`${sum} - Work Dates ${DDDD(addDays(start, -6))} - ${DDDD(end)}`], [`${sum} - Ck Dates ${DDDD(addDays(start, 6))} - ${DDDD(addDays(end, 6))}`], []];
    const FULL = "Total Payroll WC = Regular Payroll + Adjusted OT for WC + Sick + Vacation + Commission + Per Diem";
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, preamble: pre.map((r) => cols.map((_, i) => r[i] ?? null)),
        headers: cols.map((c) => (c.cap === "Total Payroll WC=Reg Payroll+Adj OT for WC+Sick+Vac+Comis+Per De" ? FULL : c.cap)),
        rows: shown.map((r) => cols.map((c) => { const v = r[c.src]; return typeof v === "number" ? v : v == null ? null : String(v); })),
        ...(lastReq.current ? { scope: { form: "WCC Payroll Report", args: { ...lastReq.current }, keys: shown.map((r) => String((r as { key?: unknown }).key)) } } : {}),   // payroll-company scoped: revalidated on the server
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrWCCPayrollReportByCustomerSearchHolding" onMouseLeave={() => setTip("")}>
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{shown.map((r) => (
          <tr key={r.key} data-customer={String(r.CustomerID)} className={cur === r.key ? "axf-cur" : undefined} onClick={() => setCur(r.key)}>
            <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
            {cols.map((c) => {
              const v = r[c.src];
              const st = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const, textAlign: typeof v === "number" ? "right" as const : undefined };
              if (c.ctl === "txtWccStateRate" || c.ctl === "txtWccPenalty") return (   // the two unlocked columns
                <td key={c.ctl} data-col={c.ctl} style={st} onMouseMove={() => setTip(TIPS[c.ctl] ?? "")}>
                  <input aria-label={c.ctl} defaultValue={v == null ? "" : String(v)} key={`${r.key}:${String(v)}`} style={{ width: "100%", border: 0, background: "transparent", textAlign: "right", font: "inherit" }}
                         onBlur={(e) => { if (e.target.value !== (v == null ? "" : String(v))) editRate(r.key, c.src as "WccStateRate" | "WccPenalty", e.target.value); }} /></td>);
              return (
                <td key={c.ctl} data-col={c.ctl} style={st} onMouseMove={() => setTip(TIPS[c.ctl] ?? "")}
                    onClick={c.ctl === "txtActionSelect" ? () => setRows((rs) => rs.map((x) => (x.key === r.key ? { ...x, ActionSelect: x.ActionSelect ? null : "X" } : x))) : undefined}>
                  {axFormat(v, c.fmt)}</td>);
            })}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.key === cur) + 1) : shown.length ? 1 : 0} of {shown.length}{showWcc !== 0 ? " (Filtered)" : ""}{busy ? "  Refreshing…" : ""}</div>
    </div>
  );

  const tgl = (n: number): Bind => ({ checked: viewTgl === n, onClick: () => { setViewTgl(n); setViewName(`View ${String(n).padStart(2, "0")}`); } });   // fraViewName_AfterUpdate
  const binds: Record<string, Bind | undefined> = {
    lblTitle: { cap: OPEN_ARGS },
    cmdAction: { hidden: true },
    cmdCancel: { onClick: onClose },
    cboViewName: { node: (
      <><input list="wpr-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="wpr-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: async () => { try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName(DEFAULT_VIEW); } catch (e) { msg(describeError(e)); } } },
    cmdRefresh: { onClick: doRefresh },
    cmdWeekEndingDateRefresh: { onClick: doRefresh },
    cmdExportView: { onClick: exportView },
    cmdZero: { onClick: zero },
    cmdHelp: { onClick: () => openHelp(SCREEN) },
    Option32: { checked: showWcc === 0, onCheck: () => setShowWcc(0) },
    Option34: { checked: showWcc === 1, onCheck: () => setShowWcc(1) },
    Option31: { checked: showWcc === 2, onCheck: () => setShowWcc(2) },
    cmdClearFilters: { onClick: () => setShowWcc(0) },
    txtStateFilter: { value: stateTxt },
    lblStateFilterSelect: { onClick: pickStates, title: "Select State" },
    txtPayrollCoOnSiteFilter: { value: pcoTxt },
    lblPayrollCoOnSiteFilterSelect: { onClick: pickPcos, title: "Select Payroll Company" },
    Toggle54: { checked: addr === 1, onClick: () => setAddr(1) },
    Toggle55: { checked: addr === 2, onClick: () => setAddr(2) },
    tglMAOthersWCReport: { checked: maOthers, onClick: toggleMa, fg: maOthers ? "#ff0000" : "#404040" },
    chkAdjustNY: { shown: nyShown, checked: adjustNY, onCheck: (v) => setAdjustNY(v) },
    chkNoEmployeeExclusions: { checked: noExcl, onCheck: (v) => setNoExcl(v) },
    txtUpdateLogic: { value: updTxt },
    lblUpdateLogicSelect: { onClick: pickUpdates, title: "Select Additional Updates" },
    txtChangePenalty: { input: { value: penalty, onChange: setPenalty } },
    cmdChangePenalty: { onClick: changePenalty },
    lblControlTipText: { cap: tip },
    tglView01: tgl(1), tglView02: tgl(2), tglView03: tgl(3), tglView04: tgl(4), tglView05: tgl(5), tglView06: tgl(6),
    cboAssignYear: { selected: year, onSelect: (v) => {   // cboAssignYear_AfterUpdate
      setYear(v); const y = init?.years.find((x) => String(x.year) === v); if (y) { setDates(friday(y.min.slice(0, 10)), friday(y.max.slice(0, 10))); setLast("start"); } },
      options: [{ value: "", label: "" }, ...(init?.years ?? []).map((y) => ({ value: String(y.year), label: String(y.year) }))] },
    txtStartWeekEndingDate: { input: { value: startTxt, onChange: (v) => { setStartTxt(v); setLast("start"); }, onCommit: () => { const s = parse(startTxt); if (s) setDates(friday(s), end); } } },
    txtEndWeekEndingDate: { input: { value: endTxt, onChange: (v) => { setEndTxt(v); setLast("end"); }, onCommit: () => { const e = parse(endTxt); if (e) setDates(start, friday(e)); } } },
    txtStartReportDate: { value: addDays(start, -6) },
    txtEndReportDate: { value: end },
    txtStartPayrollDate: { value: addDays(start, 6) },
    txtEndPayrollDate: { value: addDays(end, 6) },
    cmdReportDateChangePrevious: { onClick: () => dateChange(-1), title: "Previous week" },
    cmdReportDateChangeNow: { onClick: () => dateChange(0), title: "This week" },
    cmdReportDateChangeNext: { onClick: () => dateChange(1), title: "Next week" },
    sfrWCCPayrollReportByCustomerSearchHolding: { node: grid },
  };

  useEffect(() => { if (closed) { msg(closed, OPEN_ARGS); onClose(); } }, [closed, msg, onClose]);
  if (hidden || closed) return null;
  return (
    <AccessWindow form={FORM} binds={binds} onClose={onClose} title={OPEN_ARGS} sections={["FormHeader", "Section"]}>
      {pick && (   /* frmEditListBox (OpenEditListBox): a multi-select list, OK / Cancel */
        <div className="axs-overlay" style={{ zIndex: 1950 }} onClick={() => setPick(null)}>
          <div className="axs-dialog" role="dialog" aria-label={pick.title} onClick={(e) => e.stopPropagation()}>
            <div className="axs-dialogtitle">{pick.title}</div>
            <div className="axs-dialogbody" style={{ maxHeight: 360, overflow: "auto" }}>
              {pick.items.map((it) => (
                <label key={it.id} style={{ display: "block", whiteSpace: "nowrap" }}><input type="checkbox" checked={pick.chosen.has(it.id)} data-id={it.id}
                  onChange={() => setPick((p) => { if (!p) return p; const x = new Set(p.chosen); if (x.has(it.id)) x.delete(it.id); else x.add(it.id); return { ...p, chosen: x }; })} />{" "}
                  {it.cells.filter(Boolean).join("   ")}</label>))}
            </div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={() => { pick.onOk(pick.items.filter((i) => pick.chosen.has(i.id)).map((i) => i.id)); setPick(null); }}>OK</button>
              <button type="button" className="axs-btn" onClick={() => setPick(null)}>Cancel</button>
            </div>
          </div>
        </div>)}
    </AccessWindow>
  );
}
