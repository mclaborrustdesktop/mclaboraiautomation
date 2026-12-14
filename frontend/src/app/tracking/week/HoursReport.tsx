"use client";

/* frmEmployeeHoursByWeekSearch / frmEmployeeHoursByMonthSearch ("Employee Hours By Week Report" / "... By Month Report"), drawn from their SaveAsText geometry.
 * Filter 1 (Year) and Filter 2 (Quarter, Start / End date, Hours Type, Work Hours) re-run the Access fill (FillEmployeeHoursBy...NumData / ...SearchHolding: backend report_forms.employee_hours);
 * the red squares beside the two refresh buttons show a filter that changed and has not been run. Work Days / Days On Site / Payroll Co / the name search are the holding form's own
 * filter (SetFilter). Show Dates = the week / month captions, a single Week / Month filter shows that one column. The form opens with no data. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

export type HoursReportKind = "Employee Hours By Week Report" | "Employee Hours By Month Report";
type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };

const CFG = {
  "Employee Hours By Week Report": { kind: "week", form: FORMS.frmEmployeeHoursByWeekSearch, hold: FORMS.frmEmployeeHoursByWeekSearchHolding, holdName: "frmEmployeeHoursByWeekSearchHolding",
    sub: "sfrEmployeeHoursByWeekSearchHolding", pre: "WeekHours", colFilter: "cboWeekFilter", n: 53, hoursType: "Regular Hours" },
  "Employee Hours By Month Report": { kind: "month", form: FORMS.frmEmployeeHoursByMonthSearch, hold: FORMS.frmEmployeeHoursByMonthSearchHolding, holdName: "frmEmployeeHoursByMonthSearchHolding",
    sub: "sfrEmployeeHoursByMonthSearchHolding", pre: "MonthHours", colFilter: "cboMonthFilter", n: 12, hoursType: "Total Hours" },
} as const;
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const DAYS = ["<Work Days>", "Less than 130 Days", "130 Days or More"];
const two = (n: number) => String(n).padStart(2, "0");
const iso = (d: Date) => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
function parseDate(s: string): string | null {
  const m = s.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4}|\d{2})$/);
  return m ? iso(new Date(Number(m[3]) < 100 ? 2000 + Number(m[3]) : Number(m[3]), Number(m[1]) - 1, Number(m[2]))) : /^\d{4}-\d{2}-\d{2}$/.test(s.trim()) ? s.trim() : null;
}

export default function HoursReport({ kind, onClose, onGoTo, msg }: { kind: HoursReportKind; onClose: () => void; msg: (t: string) => void; onGoTo?: (employeeId: number) => void }) {
  const C = CFG[kind];
  const det = C.hold.sections.find((s) => s.kind === "Section")!;
  const label = useMemo(() => new Map(det.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""])), [det]);
  const ctl = useMemo(() => new Map(det.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c])), [det]);
  const optBtns = useMemo(() => C.form.sections.flatMap((s) => s.controls).filter((c) => c.t === "OptionButton" && c.parent === "fraShowDates"), [C]);
  const thisYear = String(new Date().getFullYear());
  const [year, setYear] = useState(thisYear);                 // "0" = <Select Year>
  const [quarter, setQuarter] = useState("<Quarter>");
  const [startTxt, setStartTxt] = useState("");
  const [endTxt, setEndTxt] = useState("");
  const [hoursType, setHoursType] = useState<string>(C.hoursType);
  const [workHours, setWorkHours] = useState("<Work Hours>");
  const [showDates, setShowDates] = useState(1);
  const [colSel, setColSel] = useState(C.kind === "week" ? "<Week>" : "<Month>");
  const [workDays, setWorkDays] = useState("<Work Days>");
  const [daysOnSite, setDaysOnSite] = useState("<Days On Site>");
  const [pco, setPco] = useState("0");
  const [search, setSearch] = useState("");
  const [red1, setRed1] = useState(true);                     // shpRunFilter1 / shpRunFilter2: a filter changed and has not been run
  const [red2, setRed2] = useState(false);
  const [years, setYears] = useState<number[]>([]);
  const [pcos, setPcos] = useState<{ id: number; initials: string | null }[]>([]);
  const [rows, setRows] = useState<Row[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [cur, setCur] = useState<string | null>(null);

  useEffect(() => {
    api.datasheetView(C.holdName, "View 01").then((c) => setLayout(applySavedView(designLayout(C.hold), c))).catch(() => setLayout(designLayout(C.hold)));
  }, [C]);
  const run = useCallback(async (which: 1 | 2) => {   // cmdRunFilter1_Click (Filter 1 then Filter 2) / cmdRunFilter2_Click
    const prompt = `Please select a Year filter.`;
    if (year === "0") { msg(prompt); return; }
    let ht = hoursType;
    if (ht === "<Hours Type>") { ht = "Regular Hours"; setHoursType(ht); }
    const s = startTxt ? parseDate(startTxt) : null, e = endTxt ? parseDate(endTxt) : null;
    try {
      const d = await api.employeeHours(C.kind, { year: Number(year), quarter: quarter !== "<Quarter>" ? quarter : undefined, start: s ?? undefined, end: e ?? undefined, hours_type: ht,
        work_hours: C.kind === "week" && workHours !== "<Work Hours>" ? workHours : undefined });
      setRows(d.rows.map((r) => r as Row)); setYears(d.years); setPcos(d.payroll_cos); setLoaded(true); setRed2(false); if (which === 1) setRed1(false); else setRed1((x) => x);
      if (which === 1) setRed1(false);
    } catch (x) { msg(describeError(x)); }
  }, [C, year, quarter, startTxt, endTxt, hoursType, workHours, msg]);
  useEffect(() => { api.employeeHours(C.kind, { year: Number(thisYear), hours_type: C.hoursType }).then((d) => { setYears(d.years); setPcos(d.payroll_cos); }).catch(() => {}); }, [C, thisYear]);

  const colCap = (n: number) => {   // SetControlLabels: Short = "NN", Long = week "NN mm/dd" (first of year + 7 days per week) / month "NN MonthName"
    const k = two(n);
    if (showDates === 1 || year === "0") return k;
    if (C.kind === "week") { const d = new Date(Number(year), 0, 1 + 7 * (n - 1)); return `${k} ${two(d.getMonth() + 1)}/${two(d.getDate())}`; }
    return `${k} ${MONTHS[n - 1]}`;
  };
  const single = colSel !== "<Week>" && colSel !== "<Month>";
  const cols = useMemo(() => (layout ?? []).filter((c) => ctl.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const k = ctl.get(c.column)!;
    const src = k.src ?? "";
    const m = src.match(new RegExp(`^${C.pre}(\\d\\d)$`));
    let hidden = c.hidden;
    if (m) hidden = single ? two(Number(m[1])) !== colSel.slice(0, 2) : false;                 // ShowWeekHours / ShowMonthHours: one column or all
    else if (single && ["WorkDays", "DaysOnSite", `${C.pre}Total`].includes(src)) hidden = true;
    return { ctl: c.column, src, hidden, cap: m ? colCap(Number(m[1])) : c.label ?? label.get(c.column) ?? src, fmt: k.fmt, w: c.width < 0 ? k.w : Math.round(c.width / 15) };
  }).filter((c) => !c.hidden), [layout, ctl, label, single, colSel, showDates, year, C]);   // eslint-disable-line react-hooks/exhaustive-deps
  const shown = useMemo(() => {
    const f = search.trim().toLowerCase();
    return rows.filter((r) => {
      if (f && !(String(r.EmFirstName ?? "").toLowerCase().includes(f) || String(r.EmLastName ?? "").toLowerCase().includes(f))) return false;     // EmFirstName Like '*t*' OR EmLastName Like '*t*'
      if (workDays === DAYS[1] && !(Number(r.WorkDays) < 130)) return false;
      if (workDays === DAYS[2] && !(Number(r.WorkDays) >= 130)) return false;
      if (daysOnSite === DAYS[1].replace("<Work Days>", "") && !(Number(r.DaysOnSite) < 130)) return false;
      if (daysOnSite === DAYS[2] && !(Number(r.DaysOnSite) >= 130)) return false;
      if (pco !== "0" && String(r.PayrollCoOnSiteID) !== pco) return false;
      return true;
    });
  }, [rows, search, workDays, daysOnSite, pco]);
  const zero = () => {   // cmdZero_Click = Form_Load
    setYear(thisYear); setQuarter("<Quarter>"); setStartTxt(""); setEndTxt(""); setHoursType(C.hoursType); setWorkHours("<Work Hours>"); setShowDates(1);
    setColSel(C.kind === "week" ? "<Week>" : "<Month>"); setWorkDays("<Work Days>"); setDaysOnSite("<Days On Site>"); setPco("0"); setSearch(""); setRows([]); setLoaded(false);
    setRed1(true); setRed2(false); setCur(null);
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
                <td key={c.ctl} data-col={c.ctl} onDoubleClick={() => { if (c.src === "EmFirstName") onGoTo?.(Number(r.EmployeeID)); }}   // txtEmFirstName_DblClick: the employee
                    style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : undefined }}>{axFormat(v, c.fmt)}</td>); })}
            </tr>))}
          {loaded && shown.length === 0 && <tr><td className="axf-sel" /><td colSpan={Math.max(cols.length, 1)} style={{ color: "#7f7f7f" }}>No records.</td></tr>}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.key === cur) + 1) : shown.length ? 1 : 0} of {shown.length}</div>
    </div>
  );
  const yearOpts = [{ value: "0", label: "<Select Year>" }, ...[...new Set([...years.map(String), year !== "0" ? year : ""])].filter(Boolean).sort().reverse().map((y) => ({ value: y, label: y }))];
  const list = (vals: string[]) => vals.map((v) => ({ value: v, label: v }));
  const colOpts = C.kind === "week" ? list(["<Week>", ...Array.from({ length: 53 }, (_, i) => two(i + 1))]) : list(["<Month>", ...MONTHS.map((m, i) => `${two(i + 1)} ${m}`)]);
  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true }, cmdCancel: { onClick: onClose }, cmdHelp: { onClick: () => openHelp(kind) },
    cmdRefresh: { onClick: () => void run(1) }, cmdRunFilter1: { onClick: () => void run(1) }, cmdRunFilter2: { onClick: () => void run(2) }, cmdZero: { onClick: zero },
    shpRunFilter1: { shown: red1 }, shpRunFilter2: { shown: red2 },
    cboYearNumFilter: { shown: true, options: yearOpts, selected: year, onSelect: (v) => { setYear(v); setRed1(true); } },
    cboQuarterFilter: { shown: true, options: list(["<Quarter>", "Q1", "Q2", "Q3", "Q4"]), selected: quarter, onSelect: (v) => { setQuarter(v); setRed2(true); } },
    txtStartDateFilter: { input: { value: startTxt, onChange: setStartTxt, onCommit: () => setRed2(true) } },
    txtEndDateFilter: { input: { value: endTxt, onChange: setEndTxt, onCommit: () => setRed2(true) } },
    cboHoursTypeFilter: { shown: true, disabled: C.kind === "month", options: list(["<Hours Type>", "Regular Hours", "Total Hours"]), selected: hoursType, onSelect: (v) => { setHoursType(v); setRed2(true); } },
    cboWorkHoursFilter: C.kind === "week" ? { shown: true, options: list(["<Work Hours>", "Less than 30", "30 or More"]), selected: workHours, onSelect: (v) => { setWorkHours(v); setRed2(true); } } : undefined,
    [C.colFilter]: { shown: true, options: colOpts, selected: colSel, onSelect: setColSel },
    cboWorkDaysFilter: { shown: true, options: list(DAYS), selected: workDays, onSelect: setWorkDays },
    cboDaysOnSiteFilter: { shown: true, options: list(["<Days On Site>", DAYS[1], DAYS[2]]), selected: daysOnSite, onSelect: setDaysOnSite },
    cboPayrollCoOnSiteIDFilter: { shown: true, selected: pco, onSelect: setPco, options: [{ value: "0", label: "<Payroll Co>" }, ...pcos.map((p) => ({ value: String(p.id), label: p.initials ?? "" }))] },
    txtSearchFor: { input: { value: search, onChange: setSearch } },
    lblColumnDate: { shown: showDates === 2 },
    ...Object.fromEntries(optBtns.map((o) => { const v = Number(o.ov); return [o.n, { checked: showDates === v, onCheck: () => {   // fraShowDates_BeforeUpdate: Show Dates needs a year
      if (v === 2 && year === "0") { msg("Please choose a value from the Select Year filter before trying to Show Dates."); return; } setShowDates(v); } } as Bind]; })),
    [C.sub]: { node: grid },
  };
  return <AccessWindow form={C.form} binds={binds} onClose={onClose} title={kind} sections={["FormHeader", "Section", "FormFooter"]} />;
}
