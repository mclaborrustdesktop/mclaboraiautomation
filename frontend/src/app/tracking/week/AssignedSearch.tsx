"use client";

/* frmAssignedEmployeeSearch in the three modes This Week opens it in (OpenAForm "frmAssignedEmployeeSearch",
 * Null, <mode>): "Job App Problems" (cmdJobAppProblems), "MLS Job App Problems" (cmdMLSJobAppProblems) and
 * "T Sheets HL Tracking" (cmdTSheetsHL). The window is drawn from the form's SaveAsText geometry; the datasheet
 * (sfrAssignedEmployeeSearchHolding) uses the office's saved views (tblDatasheetColumnInfo). Form_Load, SetFilter,
 * SetRecNum, fraSortBy / fraWeekHrs / fraWeekEndingDate / fraViewName and every button are ported below; the
 * holding table is the page state, as tblAssignedEmployeeSearchHolding is local to each Access front end. */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import EmployeeNotesEdit from "./EmployeeNotesEdit";

export type AesMode = "Job App Problems" | "MLS Job App Problems" | "T Sheets HL Tracking" | "Employee Licenses" | "Email Addresses" | "Smart Phone" | "Face Meeting" | "OSHA"
  | "Attendance" | "Deleted Employees Tracking" | "Employee Work History";
/** the modes opened from the cboAdmin / cboReports menus (rows from /assigned-search/mode, see backend app/assigned_modes.py) */
const MENU_MODES = ["Employee Licenses", "Email Addresses", "Smart Phone", "Face Meeting", "OSHA", "Attendance", "Deleted Employees Tracking"];
const FILTER_COMBO_MODES = ["Employee Licenses", "Smart Phone", "Face Meeting", "OSHA", "Attendance"];   // Form_Load: Me.cboFilterID.Visible = True
const MENU_SORT: Record<string, string> = {   // Form_Load: sfrAssignedEmployeeSearchHolding.Form.OrderBy
  "Employee Licenses": "EmFirstName, EmLastName, EmMiddle", "Email Addresses": "EmFirstName, EmLastName, EmMiddle", "Smart Phone": "EmFirstName, EmLastName, EmMiddle",
  "Face Meeting": "EmFirstName, EmLastName, EmMiddle", OSHA: "EmFirstName, EmLastName, EmMiddle", Attendance: "CustomerBusName, EmFirstName, EmLastName, EmMiddle",
  "Deleted Employees Tracking": "WeekEndingDate DESC, EmFirstName, EmLastName, EmMiddle" };
const MENU_TITLE: Record<string, string> = { "Deleted Employees Tracking": "Deleted Employees" };
const MENU_FILTER_CAPTION: Record<string, string> = { "Employee Licenses": "Status", "Smart Phone": "Smart Phone", "Face Meeting": "Face Meeting", OSHA: "OSHA", Attendance: "Attendance" };
type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Filter = { fn: (r: Row) => boolean; text: string } | null;
type Ask = { title: string; text: string; onYes: () => void; onNo?: () => void };

const FORM = FORMS.frmAssignedEmployeeSearch;
const HOLD = FORMS.frmAssignedEmployeeSearchHolding;
const HOLD_FORM = "frmAssignedEmployeeSearchHolding";
const DEFAULT_VIEW: Record<AesMode, string> = {           // mstrcDefaultView*
  "Job App Problems": "01 Default Job App Problems", "MLS Job App Problems": "01 Default Job App Problems MLS",
  "T Sheets HL Tracking": "View 01",
  "Employee Licenses": "01 Default Employee Licenses", "Email Addresses": "01 Default Email Addresses", "Smart Phone": "01 Default Smart Phone",
  "Face Meeting": "01 Default Face Meeting", OSHA: "01 Default OSHA", Attendance: "01 Default Attendance", "Deleted Employees Tracking": "View 13", "Employee Work History": "View 07",
};
const HL_COLORS: Record<string, string> = { White: "#ffffff", Yellow: "#ffff66", Green: "#5dff5d", Orange: "#ffb84f", Purple: "#d4b6e8", Blue: "#53b9ff", Red: "#f68a8f" };
const DAYS = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"];
const SORT_EMP = "WeekEndingDate, EmFirstName, EmLastName, EmMiddle";
const SORT_CUST = "CustomerBusName, WeekEndingDate, EmFirstName, EmLastName, EmMiddle";

// the holding subform's controls: Name -> ControlSource / Format / attached label caption / design width
const HOLD_DET = HOLD.sections.find((s) => s.kind === "Section")!;
const HOLD_LABEL = new Map(HOLD_DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const HOLD_CTL = new Map(HOLD_DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));

function friday(d: Date): string {   // ThisWeekDayDate(date, 7)
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  x.setDate(x.getDate() + ((5 - x.getDay() + 7) % 7));
  return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
}
function addDays(iso: string, n: number): string { const d = new Date(`${iso}T00:00:00`); d.setDate(d.getDate() + n); return friday(d); }
function usDate(iso: string): string { const [y, m, d] = iso.split("-").map(Number); return `${m}/${d}/${y}`; }
function parseUs(s: string): string | null {
  const m = s.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/) ?? null;
  if (m) { const y = Number(m[3]) < 100 ? 2000 + Number(m[3]) : Number(m[3]); return friday(new Date(y, Number(m[1]) - 1, Number(m[2]))); }
  return /^\d{4}-\d{2}-\d{2}$/.test(s.trim()) ? friday(new Date(`${s.trim()}T00:00:00`)) : null;
}

/** Access ORDER BY over the holding rows ("A DESC, B, C"): Nulls first ascending, text compared without case. */
function orderRows(rows: Row[], orderBy: string): Row[] {
  const keys = orderBy.split(",").map((k) => k.trim()).filter(Boolean).map((k) => ({ f: k.replace(/\s+DESC$/i, ""), desc: /\s+DESC$/i.test(k) }));
  const cmp = (a: unknown, b: unknown) => {
    if (a === b) return 0;
    if (a === null || a === undefined || a === "") return -1;
    if (b === null || b === undefined || b === "") return 1;
    if (typeof a === "number" && typeof b === "number") return a - b;
    return String(a).localeCompare(String(b), undefined, { sensitivity: "accent" });
  };
  return [...rows].sort((x, y) => { for (const k of keys) { const c = cmp(x[k.f], y[k.f]); if (c) return k.desc ? -c : c; } return 0; });
}

export default function AssignedSearch({ mode, assignDate, onClose, onGoTo, msg, ask, hidden, employeeId }: {
  mode: AesMode; assignDate: string; employeeId?: number; onClose: () => void; onGoTo: (week: string, customerId: number) => void;
  msg: (text: string, title?: string) => void; ask: (a: Ask) => void; hidden?: boolean;   // title = the MsgBox title argument ("" = Microsoft Access)
}) {
  const tsheets = mode === "T Sheets HL Tracking";
  const wh = mode === "Employee Work History";                               // opened by frmEmployeeDataEntry (GetEmployeeID)
  const menuMode = MENU_MODES.includes(mode);
  const deleted = mode === "Deleted Employees Tracking";
  const attendance = mode === "Attendance";
  const [filterId, setFilterId] = useState("");                                // cboFilterID ("" = Null: no filter; "0" = <Blank>)
  const [workDate, setWorkDate] = useState("");                                // txtWeekEndingDate (Attendance: Work Date)
  const [weekVs, setWeekVs] = useState("Last Week");                           // cboCurrentWeekVs
  const [unavail, setUnavail] = useState<string[]>([]);                        // columns the website is not approved to read
  const ctx = useRef({ workDate: "", weekVs: "Last Week" });
  const loaded = useRef<Record<string, string | number | null>>({});   // the request the rows on screen came from: the export is revalidated against it on the server
  ctx.current = { workDate, weekVs };
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [aux, setAux] = useState<Awaited<ReturnType<typeof api.assignedSearch>> | null>(null);
  const [orderBy, setOrderBy] = useState("");
  const [filter, setFilter] = useState<Filter>(null);
  const [recNum, setRecNum] = useState<Map<string, number>>(new Map());
  const [select, setSelect] = useState<Set<string>>(new Set());               // ActionSelect = 'X'
  const [cur, setCur] = useState<{ key: string; field?: string } | null>(null);
  // header controls
  const [search, setSearch] = useState("");                                    // txtSearchFor
  const [weekSel, setWeekSel] = useState(2);                                   // fraWeekEndingDate
  const [sortBy, setSortBy] = useState(2);                                     // fraSortBy
  const [multi, setMulti] = useState(0);                                       // fraFilterToMultipleEntries
  const [linked, setLinked] = useState(1);                                     // fraViewsTSheetsLinked
  const [weekHrs, setWeekHrs] = useState(1);                                   // fraWeekHrs
  const [range, setRange] = useState("<ALL>");                                 // cboRecordRange
  const [viewTgl, setViewTgl] = useState(0);                                   // fraViewName
  const [sendMode, setSendMode] = useState(1);                                 // fraSendAsText
  const [sendText, setSendText] = useState("");                                // txtSendAsText
  const [timeText, setTimeText] = useState("");                                // cboTimeText
  const [salesman, setSalesman] = useState("");                                // cboSelectSalesmanID
  const WH_START = "2000-01-07";                                           // cboStartYear = <ALL>: ThisWeekDayDate(1/1/2000, 7)
  const [startWe, setStartWe] = useState(usDate(wh ? WH_START : assignDate));  // txtStartWeekEndingDate
  const [endWe, setEndWe] = useState(usDate(wh ? friday(new Date()) : assignDate));   // txtEndWeekEndingDate (Work History: this week's Friday)
  const [dates, setDates] = useState<{ start: string; end: string }>({ start: wh ? WH_START : assignDate, end: wh ? friday(new Date()) : assignDate });
  const [whAdj, setWhAdj] = useState(1);                                       // fraAdjustments: 1 With Adjustments, 2 Just Work Hours, 3 By Week
  const [whPco, setWhPco] = useState("0");                                     // cboPayrollCoOnSiteIDFilter
  const [whYear, setWhYear] = useState("<ALL>");                               // cboStartYear
  const [whInfo, setWhInfo] = useState<{ name: string; years: number[]; pcos: { id: number; initials: string | null; name: string | null; active: string; sort: number }[] }>({ name: "", years: [], pcos: [] });
  // saved views
  const [viewName, setViewName] = useState(DEFAULT_VIEW[mode]);
  const [viewDraft, setViewDraft] = useState(DEFAULT_VIEW[mode]);
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [goTo, setGoTo] = useState("");
  const [edit, setEdit] = useState<{ key: string; field: string; value: string } | null>(null);
  const gridRef = useRef<HTMLDivElement | null>(null);
  const [loadNo, setLoadNo] = useState(0);                                     // cmdZero re-runs Form_Load
  const [notesFor, setNotesFor] = useState<number | null>(null);               // frmEmployeeNotesEdit (txtEmployeeNotesHistory_Click)

  const thisWeek = aux?.this_week ?? friday(new Date());

  // --- SetFilter (and the frames that replace the form filter outright) -------------------------------
  const setFilterFrom = useCallback((o: { search?: string; linked?: number; multi?: number; range?: string; order?: string; base?: Row[]; fid?: string; pco?: string }) => {
    const s = (o.search ?? search).trim().toLowerCase();
    const lk = o.linked ?? linked;
    const mu = o.multi ?? multi;
    const parts: ((r: Row) => boolean)[] = [];
    const text: string[] = [];
    const fid = o.fid ?? filterId;
    const wp = o.pco ?? whPco;
    if (wh && wp !== "0") { parts.push((r) => String(r.PayrollCoOnSiteID) === wp); text.push(`PayrollCoOnSiteID=${wp}`); }   // SetFilter: the payroll company
    if (menuMode && fid !== "") {   // SetFilter: cboFilterID = 0 -> "FilterID Is Null", else "FilterID=<id>"
      if (fid === "0") { parts.push((r) => r.FilterID === null || r.FilterID === undefined); text.push("FilterID Is Null"); }
      else { parts.push((r) => r.FilterID !== null && r.FilterID !== undefined && Number(r.FilterID) === Number(fid)); text.push(`FilterID=${fid}`); }
    }
    if (s) { parts.push((r) => String(r.EmFirstName ?? "").toLowerCase().includes(s) || String(r.EmLastName ?? "").toLowerCase().includes(s)); text.push(`(EmFirstName Like '*${s}*' OR EmLastName Like '*${s}*')`); }
    if (tsheets) {   // fraViewsTSheetsLinked.Visible
      const none = (r: Row) => DAYS.every((d) => r[`${d}Hours`] === null || r[`${d}Hours`] === undefined);
      const f: Record<number, [(r: Row) => boolean, string]> = {
        1: [none, "all day hours Is Null"], 2: [(r) => !none(r), "any day hours Is Not Null"],
        3: [(r) => r.FilterID === 0, "FilterID=False"], 4: [(r) => r.FilterID === -1, "FilterID=True"],
        5: [(r) => r.VerifySent == null, "VerifySent Is Null"], 6: [(r) => r.VerifySent != null, "VerifySent Is Not Null"],
        7: [(r) => r.HLinkTimesheetCV == null && r.HLinkTimesheetColorCV == null, "(HLinkTimesheetCV Is Null AND HLinkTimesheetColorCV Is Null)"],
        8: [(r) => r.HLinkTimesheetCV != null || r.HLinkTimesheetColorCV != null, "(HLinkTimesheetCV Is Not Null OR HLinkTimesheetColorCV Is Not Null)"],
      };
      if (f[lk]) { parts.push(f[lk][0]); text.push(f[lk][1]); }
      if (mu === -1) { parts.push((r) => r.MultipleEntries === true); text.push("MultipleEntries = True"); }
    }
    const fn = (r: Row) => parts.every((p) => p(r));
    if (tsheets) {   // cboRecordRange.Visible: SetRecNum numbers the filtered, sorted records 1..n
      const base = orderRows((o.base ?? rows).filter(fn), o.order ?? orderBy);
      const nums = new Map(base.map((r, i) => [r.key, i + 1]));
      setRecNum(nums);
      const rg = o.range ?? range;
      if (rg !== "<ALL>") {
        const [a, b] = rg.split("-").map((x) => Number(x.trim()));
        setFilter({ fn: (r) => fn(r) && (nums.get(r.key) ?? 0) >= a && (nums.get(r.key) ?? 0) <= b, text: [...text, `(RecNum Between ${a} AND ${b})`].join(" AND ") });
        return;
      }
    }
    setFilter(parts.length ? { fn, text: text.join(" AND ") } : null);
  }, [search, linked, multi, range, orderBy, rows, tsheets, filterId, menuMode]);

  const weekFilter = (v: number, tw: string) => {   // fraWeekEndingDate_AfterUpdate
    const we = v === 1 ? addDays(tw, -7) : v === 3 ? addDays(tw, 7) : tw;
    setFilter({ fn: (r) => ![7, 15].includes(Number(r.FilterID ?? 0)) && r.WeekEndingDate === we, text: `Nz(FilterID,0) Not In(7,15) AND WeekEndingDate=#${usDate(we)}#` });
  };

  // --- Form_Load ------------------------------------------------------------------------------------
  const load = useCallback(async (start?: string, end?: string, keepState = false) => {
    setLoading(true);
    try {
      if (wh) {   // Form_Load / cmdRefresh_Click of Employee Work History: the option picked in fraAdjustments, for the Start .. End week ending dates
        const d = await api.employeeWorkHistory(employeeId ?? 0, { start, end, adjustments: whAdj });
        loaded.current = { employee_id: employeeId ?? 0, start: start ?? null, end: end ?? null, adjustments: whAdj };
        const rs = d.rows.map((r, i) => ({ ...r, key: String(r.key ?? i) }) as Row);
        setRows(rs); setAux(null); setSelect(new Set()); setUnavail(d.unavailable_columns);
        setWhInfo({ name: d.full_name, years: d.years, pcos: d.payroll_cos });
        if (keepState) return rs;
        setOrderBy("WeekEndingDate, CustomerBusName, SiteName");
        setFilterId(""); setSearch("");
        setFilterFrom({ search: "", base: rs, pco: whPco });
        setViewName(DEFAULT_VIEW[mode]);
        return rs;
      }
      if (menuMode) {   // Form_Load / cmdRefresh_Click of the menu modes: the mode's append query over the website data
        const wd = ctx.current.workDate ? (parseUs(ctx.current.workDate) ?? undefined) : undefined;
        const d = await api.assignedSearchMode(mode, { week: assignDate, work_date: attendance ? wd : undefined, current_week_vs: deleted ? ctx.current.weekVs : undefined });
        loaded.current = { mode, week: assignDate, work_date: attendance ? wd ?? null : null, current_week_vs: deleted ? ctx.current.weekVs : null };
        const rs = d.rows.map((r, i) => ({ ...r, key: String(r.key ?? i) }) as Row);
        setRows(rs); setAux(null); setSelect(new Set()); setUnavail(d.unavailable_columns);
        if (attendance && !ctx.current.workDate) setWorkDate(usDate(d.work_date));
        if (keepState) return rs;
        setOrderBy(MENU_SORT[mode]);
        const f0 = mode === "Employee Licenses" ? String(d.assigned_status_id) : "";   // Form_Load: Me.cboFilterID = 17 (Assigned), then cboFilterID_AfterUpdate
        setFilterId(f0); setSearch("");
        setFilterFrom({ search: "", fid: f0, base: rs });
        setViewName(DEFAULT_VIEW[mode]);
        return rs;
      }
      const d = await api.assignedSearch(tsheets ? "tsheets" : mode === "MLS Job App Problems" ? "mls" : "job_app", start, end);
      loaded.current = { mode: tsheets ? "tsheets" : mode === "MLS Job App Problems" ? "mls" : "job_app", start: start ?? null, end: end ?? null };
      const rs = d.rows.map((r) => r as Row);
      setRows(rs);
      setAux(d);
      setSelect(new Set());
      if (keepState) return rs;
      if (mode === "Job App Problems") {
        setOrderBy("WeekEndingDate DESC, EmFirstName, EmLastName, EmMiddle");
        setWeekSel(2); weekFilter(2, d.this_week);
      } else if (mode === "MLS Job App Problems") {
        setOrderBy("EmFirstName, EmLastName, EmMiddle");
        setFilter({ fn: (r) => ![7, 15].includes(Number(r.FilterID ?? 0)), text: "Nz(FilterID,0) Not In(7,15)" });
      } else {
        setSortBy(2); setOrderBy(SORT_CUST);
        setMulti(0); setLinked(1); setRange("<ALL>"); setWeekHrs(1); setViewTgl(0); setSendMode(1); setSendText(""); setTimeText(""); setSearch("");
        setFilterFrom({ search: "", linked: 1, multi: 0, range: "<ALL>", order: SORT_CUST, base: rs });
      }
      setViewName(DEFAULT_VIEW[mode]);
      return rs;
    } catch (e) { msg(describeError(e)); return null; } finally { setLoading(false); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, tsheets, menuMode, whAdj]);
  useEffect(() => { load(dates.start, dates.end); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadNo]);

  // --- saved views (cboViewName_AfterUpdate -> RestoreDatasheetColumnInfo) ---------------------------------
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => {
    api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); }).catch(() => { setLayout(designLayout(HOLD)); setViewDraft(viewName); });
  }, [viewName]);
  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && HOLD_CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = HOLD_CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? HOLD_LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt, chk: ctl.t === "CheckBox",
             w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);

  const shown = useMemo(() => orderRows(filter ? rows.filter(filter.fn) : rows, orderBy), [rows, filter, orderBy]);
  const curRow = cur ? rows.find((r) => r.key === cur.key) : undefined;
  const selectedRows = rows.filter((r) => select.has(r.key));

  // --- actions ---------------------------------------------------------------------------------------
  const refresh = async () => {   // cmdRefresh_Click: rebuild the holding rows, keep the frames' state, re-apply the filter
    const rs = await load(dates.start, dates.end, true);
    if (rs && (tsheets || wh)) setFilterFrom({ base: rs });
  };
  const quickRefresh = refresh;   // cmdQuickRefresh_Click: hours, flags, HL, texts re-read from tblTracking
  const weekRefresh = async () => {   // cmdWeekEndingDateRefresh_Click
    const a = parseUs(startWe), b = parseUs(endWe);
    if (!a || !b) { ask({ title: "Cannot Refresh", text: "Please enter dates for both Start Week Ending and End Week Ending.", onYes: () => {} }); return; }
    setStartWe(usDate(a)); setEndWe(usDate(b)); setDates({ start: a, end: b });
    const rs = await load(a, b, true);
    if (rs) setFilterFrom({ base: rs });
  };
  const report = async () => {   // cmdReport_Click: MLS Job App Problems -> rptJobAppProblemsMLS, Deleted Employees -> rptDeletedEmployees, both with the form filter
    try {
      const keys = filter ? shown.map((r) => r.key).join(",") : undefined;
      const path = deleted ? `/api/tracking/assigned-search/deleted-report?week=${assignDate}&current_week_vs=${encodeURIComponent(weekVs)}${keys !== undefined ? `&keys=${encodeURIComponent(keys)}` : ""}`
        : `/api/tracking/assigned-search/mls-report${keys !== undefined ? `?keys=${encodeURIComponent(keys)}` : ""}`;
      const { blob } = await downloadFile(path);
      const url = URL.createObjectURL(new Blob([await blob.text()], { type: "text/html" }));
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 120_000);
    } catch (e) { msg(describeError(e)); }
  };
  const saveView = async (name = viewDraft.trim()) => {   // cmdSaveView_Click -> SaveDatasheetColumnInfo
    if (!name || !layout) return;
    try { await api.saveDatasheetView(HOLD_FORM, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const deleteView = async () => {   // cmdDeleteView_Click: back to mstrcDefaultView ("01 Default")
    if (!viewName) return;
    try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName("01 Default"); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click: Save View, then ExportView to ExportView.xlsx
    await saveView();
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, headers: cols.map((c) => c.cap),
        rows: shown.map((r) => cols.map((c) => { const v = c.src ? r[c.src] : null; return c.chk ? !!v : typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
        ...(wh ? { preamble: [[whInfo.name], ["Employee Work History"], [`From: ${usDate(addDays(dates.start, -6))}`, null, "Start Payroll Chk:", usDate(addDays(dates.start, 6))],
                                [`To: ${usDate(dates.end)}`, null, "End Payroll Chk:", usDate(addDays(dates.end, 6))], []].map((r) => cols.map((_, i) => r[i] ?? null)) } : {}),
        scope: { form: wh ? "Employee Work History" : "Assigned Employee Search", args: { ...loaded.current }, keys: shown.map((r) => String(r.key)) },   // payroll-company scoped: revalidated on the server
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };
  const ids = (rs: Row[]) => rs.map((r) => Number(r.TrackingID)).filter((n) => !isNaN(n));
  const liveCheck = async (send: boolean) => {   // cmdSendLiveCheck_Click / cmdNoLiveCheck_Click
    try {
      const r = await api.assignedLiveCheck(ids(selectedRows), send);
      msg(r.message, r.title);
      await refresh();
    } catch (e) { msg(describeError(e)); }
  };
  const sendAsText = async (confirm = false) => {   // cmdSendAsText_Click -> FreeHandText / TimeText, then cmdClearSelect_Click
    if (sendMode === 1 && !sendText.trim()) { msg("Please enter a text message to send.", "Send as Text Failed"); return; }   // FreeHandText: txtSendAsText Is Null
    try {
      const r = await api.assignedSendText(sendMode === 1, sendMode === 1
        ? { tracking_ids: ids(selectedRows), freehand: sendText || null }
        : { tracking_ids: ids(selectedRows), time_text_id: timeText ? Number(timeText) : null, confirm });
      if (r.needs_confirm) { ask({ title: r.title, text: r.prompt ?? "", onYes: () => sendAsText(true) }); return; }
      msg(r.message ?? "", r.title);
      if (sendMode === 1) setSendText(""); else setTimeText("");
      setSelect(new Set());
      await refresh();
    } catch (e) { msg(describeError(e)); }
  };
  const textVerify = () => {   // cmdTextVerifyOnJob_Click (hidden in these modes; the holding TextMsgAddress is not loaded by them)
    const n = selectedRows.filter((r) => r.TextMsgAddress).length;
    if (!n) msg("Please select some employees using the Select column.  Each employee must have a text address.", "Text Verify on Job Failed");
  };
  const emailSalesman = async (report: "hours" | "tsheets") => {   // EmailReportToSalesman
    if (!salesman) { msg("Please select a Salesperson.", "Email Salesperson"); return; }
    const sm = aux?.salesmen.find((s) => String(s.id) === salesman);
    if (sm && !sm.email) { msg(`${sm.name ?? ""} does not have an email address.  The report cannot be emailed.`, "Email Salesperson"); return; }
    try { const r = await api.assignedEmailSalesman({ report, salesman_id: Number(salesman), start: dates.start, end: dates.end }); msg(r.message); }
    catch (e) { msg(describeError(e)); }
  };
  const hlField = () => (cur?.field === "HLinkTimesheet" || cur?.field === "HLinkTimesheetCV" ? cur.field : null) as "HLinkTimesheet" | "HLinkTimesheetCV" | null;
  const setColor = async (color: string | null) => {   // SetHLinkTimesheetColor("<color>" | "Blank")
    if (!curRow || curRow.EmLastName == null) return;
    const f = hlField();
    if (!f) { msg("Please place your cursor on the HL or HL CV field that you would like to select a color for."); return; }
    try {
      const r = await api.assignedHLColor(Number(curRow.TrackingID), f, color);
      setRows((rs) => rs.map((x) => x.key === curRow.key ? { ...x, [f === "HLinkTimesheet" ? "HLinkTimesheetColor" : "HLinkTimesheetColorCV"]: color } : x));
      if (r.auto_text) {
        const go = async (confirm: boolean) => {
          const t = await api.assignedAutoText(Number(curRow.TrackingID), confirm);
          if (t.needs_confirm) { ask({ title: t.title, text: t.prompt ?? "", onYes: () => go(true).catch((e) => msg(describeError(e))) }); return; }
          msg(t.message ?? "");
          refresh();
        };
        await go(false);
      }
    } catch (e) { msg(describeError(e)); }
  };
  const clearHL = () => {   // cmdClearHL_Click
    if (!curRow || curRow.EmLastName == null) return;
    const f = hlField();
    if (!f) { msg("Please place your cursor on the HL or HL CV field that you would like to clear.", "Clear Hyperlink"); return; }
    if (curRow[f] == null) return;
    ask({ title: "Clear HL?", text: "This will remove the hyperlink value that you have selected.\n\nContinue?", onYes: async () => {
      try { await api.assignedClearHL(Number(curRow.TrackingID), f); setRows((rs) => rs.map((x) => x.key === curRow.key ? { ...x, [f]: null } : x)); }
      catch (e) { msg(describeError(e)); }
    } });
  };
  const goToColumn = (ctl: string) => {   // cboGoToViewColumn_AfterUpdate
    const c = layout?.find((x) => x.column === ctl);
    if (!c) return;
    const focus = () => setTimeout(() => gridRef.current?.querySelector(`th[data-col="${ctl}"]`)?.scrollIntoView({ inline: "center", block: "nearest" }), 50);
    if (c.hidden) {
      ask({ title: "Show Column?", text: `The column '${c.label ?? HOLD_LABEL.get(ctl) ?? ctl}' is hidden.  Would you like to make it visible?`,
            onYes: () => { setLayout((l) => l?.map((x) => x.column === ctl ? { ...x, hidden: false } : x) ?? l); focus(); } });
    } else focus();
    setGoTo("");
  };
  const saveCell = async (r: Row, field: string, value: string) => {   // the datasheet's editable fields (Form_AfterUpdate / txtHoursNote_AfterUpdate)
    if (field === "EmNote5") {   // txtEmNote5_AfterUpdate
      try { await api.assignedEmNote5(Number(r.EmployeeID), value || null); await refresh(); } catch (e) { msg(describeError(e)); }
      return;
    }
    if (field === "HealthInsuranceNotes") {   // txtHealthInsuranceNotes_AfterUpdate
      if (r.PayrollCoOnSiteID == null) return;
      try { await api.assignedHealthNotes(Number(r.EmployeeID), Number(r.PayrollCoOnSiteID), value || null); await refresh(); } catch (e) { msg(describeError(e)); }
      return;
    }
    const id = Number(r.TrackingID);
    if (isNaN(id)) return;
    let v: number | string | null = value.trim() === "" ? null : value;
    if (field.endsWith("Hours") && v !== null) { v = Number(v); if (isNaN(v)) { msg("The value you entered isn't valid for this field."); return; } }
    try { await api.updateTracking(id, { [field]: v }); await refresh(); } catch (e) { msg(describeError(e)); }
  };

  // --- the datasheet ---------------------------------------------------------------------------------------
  const EDITABLE = new Set([...DAYS.map((d) => `${d}Hours`), "HoursNote"]);
  const NOTE_EDIT = new Set(["EmNote5", "HealthInsuranceNotes"]);   // employee-level notes: editable in every mode
  const dblClick = (r: Row, src: string) => {
    if (src === "WeekEndingDate" && r.WeekEndingDate && r.CustomerID) onGoTo(String(r.WeekEndingDate), Number(r.CustomerID));   // txtWeekEndingDate_DblClick
    else if (src === "CustomerBusName" && r.CustomerID) window.open(`/customers/${r.CustomerID}`, "_blank");          // frmCustomerDataEntry
    else if (src === "EmFirstName" && r.EmployeeID) window.open(`/employees/${r.EmployeeID}`, "_blank");              // frmEmployeeDataEntry
    else if (src === "EmLastName" && r.EmployeeID)                                                                   // OpenEmployeeFaceSheet
      msg("The employee face sheet is a file in the employee's folder on the office drives; it is opened from Microsoft Access.");
    else if ((src === "HLinkTimesheet" || src === "HLinkTimesheetCV") && r[src]) {                                    // Application.FollowHyperlink
      const link = String(r[src]).split("#").find((p) => /^https?:\/\//i.test(p));
      if (link) window.open(link, "_blank");
      else msg("This timesheet link points to a file on the office drives; it is opened from Microsoft Access.");
    } else if (src === "EmEmployeeNotesHistory") { /* frmEmployeeNotesEdit */ }
  };
  const grid = (
    <div ref={gridRef} className="axf-ds" style={{ height: "100%" }} aria-label="sfrAssignedEmployeeSearchHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />
          {cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.key} className={cur?.key === r.key ? "axf-cur" : undefined} data-key={r.key}>
              <td className="axf-sel" onClick={() => setCur({ key: r.key })}>{cur?.key === r.key ? "▶" : ""}</td>
              {cols.map((c) => {
                const v = c.src === "RecNum" ? (recNum.get(r.key) ?? null) : c.src === "ActionSelect" ? (select.has(r.key) ? "X" : null) : r[c.src];
                const isCur = cur?.key === r.key && cur.field === c.src;
                const base = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const, textOverflow: "clip",
                  outline: isCur ? "2px solid #000" : undefined, outlineOffset: -2 };
                if (c.src === "ActionSelect")   // txtActionSelect_Click toggles 'X'
                  return <td key={c.ctl} role="checkbox" aria-checked={select.has(r.key)} aria-label={`Select ${r.EmFirstName ?? ""} ${r.EmLastName ?? ""}`}
                             style={{ ...base, textAlign: "center", cursor: "pointer" }}
                             onClick={() => { setCur({ key: r.key, field: c.src }); setSelect((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; }); }}>{v as string}</td>;
                if (edit && edit.key === r.key && edit.field === c.src)
                  return <td key={c.ctl} style={base}><input autoFocus aria-label={c.cap} value={edit.value} style={{ width: "100%", border: 0, font: "inherit" }}
                    onChange={(e) => setEdit({ ...edit, value: e.target.value })}
                    onBlur={() => { const e2 = edit; setEdit(null); if (e2.value !== String(r[c.src] ?? "")) saveCell(r, c.src, e2.value); }}
                    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") setEdit(null); }} /></td>;
                if (c.src.endsWith("StatusFlagID") && tsheets && r.TrackingID != null)   // cbo<Day>StatusFlagID: StatusFlag_BeforeUpdate / AfterUpdate
                  return <td key={c.ctl} style={base}><select aria-label={`${c.src.slice(0, 3)} status flag`} value={v == null ? "" : String(v)} style={{ width: "100%", font: "inherit" }}
                    onChange={async (e) => {
                      try { await api.updateTracking(Number(r.TrackingID), { [c.src]: e.target.value ? Number(e.target.value) : null }); await refresh(); }
                      catch (x) { msg(describeError(x)); await refresh(); }
                    }}>
                    <option value=""> </option>{(aux?.flags ?? []).map((f) => <option key={f.id} value={f.id} title={f.desc ?? ""}>{f.flag}</option>)}</select></td>;
                if (c.src === "EmployeeNotesHistory")   // txtEmployeeNotesHistory_Click
                  return <td key={c.ctl} style={{ ...base, color: "#0563c1", textDecoration: "underline", cursor: "pointer" }}
                             title={`${String(r.EmployeeNotesCount ?? 0)} note(s)`} onClick={() => setNotesFor(Number(r.EmployeeID))}>{String(v ?? "Notes")}</td>;
                const hl = c.src === "HLinkTimesheet" ? r.HLinkTimesheetColor : c.src === "HLinkTimesheetCV" ? r.HLinkTimesheetColorCV : null;
                const txt = c.chk ? (v ? "☑" : "☐") : (c.src === "HLinkTimesheet" || c.src === "HLinkTimesheetCV") ? (v ? String(v).split("#")[0] || "#" : "") : axFormat(v, c.fmt);
                return (
                  <td key={c.ctl} title={c.src === "HLinkTimesheet" || c.src === "HLinkTimesheetCV" ? String(v ?? "") : undefined}
                      style={{ ...base, textAlign: typeof v === "number" || c.chk ? (c.chk ? "center" : "right") : undefined,
                               background: hl ? HL_COLORS[String(hl)] : undefined, color: hl === "Red" || hl === "Blue" ? undefined : undefined }}
                      onClick={() => setCur({ key: r.key, field: c.src })}
                      onDoubleClick={() => { if ((tsheets && EDITABLE.has(c.src)) || NOTE_EDIT.has(c.src)) setEdit({ key: r.key, field: c.src, value: String(r[c.src] ?? "") }); else dblClick(r, c.src); }}>
                    {txt}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.key === cur.key) + 1) : shown.length ? 1 : 0} of {shown.length}
        {filter ? " (Filtered)" : ""}{loading ? " — loading…" : ""}</div>
    </div>
  );

  // --- binds -----------------------------------------------------------------------------------------
  const opt = (frame: number, value: number, set: (v: number) => void): Bind => ({ checked: frame === value, onClick: () => set(value), onCheck: () => set(value) });
  const viewOptions = [{ value: "", label: "" }, ...views.map((v) => ({ value: v.view, label: v.view }))];
  const goToOptions = [{ value: "", label: "" }, ...[...(layout ?? [])].map((c) => ({ ctl: c.column, cap: c.label ?? HOLD_LABEL.get(c.column) ?? c.column, hidden: c.hidden }))
    .filter((c) => HOLD_CTL.has(c.ctl)).sort((a, b) => (a.cap === "" ? 1 : 0) - (b.cap === "" ? 1 : 0) || a.cap.localeCompare(b.cap))
    .map((c) => ({ value: c.ctl, label: c.hidden ? `${c.cap} (hidden)` : c.cap }))];
  const caption = wh ? "Employee Work History" : menuMode ? (MENU_TITLE[mode] ?? mode) : mode === "Job App Problems" ? "Job App Problems" : mode === "MLS Job App Problems" ? "MLS Job App Problems" : "T Sheets Linked";
  const filterCaption = menuMode ? (MENU_FILTER_CAPTION[mode] ?? "") : tsheets ? "T Sheets Linked" : "Job App Status";
  // cboFilterID RowSource: SELECT DISTINCT IIf(IsNull(FilterID),0,FilterID), IIf(IsNull(FilterText),"<Blank>",FilterText) ... ORDER BY the text
  const filterOptions = useMemo(() => {
    const m2 = new Map<string, string>();
    for (const r of rows) m2.set(String(r.FilterID === null || r.FilterID === undefined ? 0 : r.FilterID), r.FilterText === null || r.FilterText === undefined ? "<Blank>" : String(r.FilterText));
    return [{ value: "", label: "" }, ...[...m2.entries()].sort((a, b) => a[1].localeCompare(b[1])).map(([value, label]) => ({ value, label }))];
  }, [rows]);
  const okAction = () => {   // cmdAction_Click: the selected records are counted; nothing selected -> message; then Yes / No; then the form closes
    const n = select.size;
    if (n === 0) { ask({ title: "OK Failed", text: "Please click the Select column for the records that you wish to select.", onYes: () => {} }); return; }
    ask({ title: "OK", text: `${n} Invoice/Tracking records have been selected.  Continue?`, onYes: onClose });
  };
  const weekHrsSet = (v: number) => {   // fraWeekHrs_AfterUpdate replaces the form filter
    setWeekHrs(v);
    if (v === 0) setFilter(null);
    else if (v < 400) setFilter({ fn: (r) => Number(r.EmployeeWeekTotalHours ?? 0) < v, text: `Nz([EmployeeWeekTotalHours],0)<${v}` });
    else { const n = Number(String(v).slice(0, 2)); setFilter({ fn: (r) => Number(r.EmployeeWeekTotalHours ?? 0) >= n, text: `Nz([EmployeeWeekTotalHours],0)>=${n}` }); }
  };
  const ranges = useMemo(() => {   // tblPullDownRecordRanges, "Groups of 50"
    const n = Math.max(rows.length, 50);
    return ["<ALL>", ...Array.from({ length: Math.ceil(n / 50) }, (_, i) => `${i * 50 + 1} - ${(i + 1) * 50}`)];
  }, [rows.length]);
  const colorBinds: Record<string, Bind> = {};
  for (const c of ["White", "Yellow", "Green", "Orange", "Purple", "Blue", "Red"])
    colorBinds[`shp${c}`] = { shown: tsheets, title: `${c} (Set Color for Timesheet Link)`, node: <button type="button" aria-label={`HL color ${c}`}
      onClick={() => setColor(c === "White" ? null : c)} style={{ width: "100%", height: "100%", border: "1px solid #7f7f7f", background: HL_COLORS[c], cursor: "pointer" }} /> };

  const binds: Record<string, Bind | undefined> = {
    lblTitle: { cap: caption, title: unavail.length ? `${unavail.join(", ")}: the website is not approved to read this column, so it is shown empty` : undefined },
    cmdCancel: { onClick: onClose },
    cmdAction: { cap: "OK", onClick: okAction },
    cboViewName: { node: (
      <><input list="aes-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)}
               onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }}
               onKeyDown={(e) => { if (e.key === "Enter" && views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="aes-view-list">{viewOptions.slice(1).map((o) => <option key={o.value} value={o.value} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() },
    cmdDeleteView: { onClick: deleteView },
    cmdRefresh: { onClick: refresh },
    cboGoToViewColumn: { options: goToOptions, selected: goTo, onSelect: (v) => { setGoTo(v); if (v) goToColumn(v); } },
    cmdHelp: { onClick: () => openHelp("Assigned Employee Search") },
    cmdTextVerifyOnJob: { hidden: true, onClick: textVerify },
    cmdReport: { shown: mode === "MLS Job App Problems" || deleted, onClick: report },
    // Job App Problems: fraWeekEndingDate (Last / This / Next Week)
    fraWeekEndingDate: { shown: mode === "Job App Problems" },
    Toggle20: { checked: weekSel === 1, onClick: () => { setWeekSel(1); weekFilter(1, thisWeek); } },
    Toggle21: { checked: weekSel === 2, onClick: () => { setWeekSel(2); weekFilter(2, thisWeek); } },
    Toggle22: { checked: weekSel === 3, onClick: () => { setWeekSel(3); weekFilter(3, thisWeek); } },
    txtSearchFor: { input: { value: search, onChange: (v) => { setSearch(v); setFilterFrom({ search: v }); } } },
    lblFilter: { cap: filterCaption },
    cboFilterID: FILTER_COMBO_MODES.includes(mode) ? { shown: true, selected: filterId, options: filterOptions,
      onSelect: (v) => { setFilterId(v); setFilterFrom({ fid: v }); } } : { hidden: true },
    lblWeekEndingDate: attendance ? { shown: true, cap: "Work Date" } : { hidden: true },
    // T Sheets HL Tracking
    txtStartWeekEndingDate: { shown: tsheets || wh, input: { value: startWe, onChange: setStartWe } },
    txtEndWeekEndingDate: { shown: tsheets || wh, input: { value: endWe, onChange: setEndWe } },
    cmdWeekEndingDateRefresh: { shown: tsheets || wh, onClick: weekRefresh },
    cmdQuickRefresh: { shown: tsheets, onClick: quickRefresh },
    fraSortBy: { shown: tsheets },
    Option44: opt(sortBy, 1, (v) => { setSortBy(v); setOrderBy(SORT_EMP); }),
    Option46: opt(sortBy, 2, (v) => { setSortBy(v); setOrderBy(SORT_CUST); }),
    fraFilterToMultipleEntries: { shown: tsheets },
    Option32: opt(multi, -1, (v) => { setMulti(v); setFilterFrom({ multi: v }); }),
    Option34: opt(multi, 0, (v) => { setMulti(v); setFilterFrom({ multi: v }); }),
    fraViewsTSheetsLinked: { shown: tsheets },
    ...Object.fromEntries([["Toggle10", 1], ["Toggle27", 2], ["Toggle11", 3], ["Toggle25", 4], ["Toggle39", 5], ["Toggle38", 6], ["Toggle48", 7], ["Toggle49", 8], ["Toggle26", 9]]
      .map(([n, v]) => [n, { checked: linked === v, onClick: () => { setLinked(v as number); setFilterFrom({ linked: v as number }); } } as Bind])),
    fraSendAsText: { shown: tsheets },
    Option54: opt(sendMode, 1, (v) => { setSendMode(v); setTimeText(""); }),
    Option56: opt(sendMode, 2, (v) => { setSendMode(v); setSendText(""); }),
    txtSendAsText: { shown: tsheets && sendMode === 1, hidden: !(tsheets && sendMode === 1), node: (
      <textarea aria-label="txtSendAsText" value={sendText} onChange={(e) => setSendText(e.target.value)} style={{ width: "100%", height: "100%", boxSizing: "border-box", font: "inherit", resize: "none" }} />) },
    cboTimeText: { shown: tsheets && sendMode === 2, hidden: !(tsheets && sendMode === 2), selected: timeText, onSelect: setTimeText,
      options: [{ value: "", label: "" }, ...(aux?.time_texts ?? []).map((t) => ({ value: String(t.id), label: t.display ?? "" }))] },
    cmdSendAsText: { shown: tsheets, onClick: () => sendAsText(false) },
    cmdClearSelect: { shown: tsheets || attendance, onClick: () => setSelect(new Set()) },
    cmdSelectAll: { onClick: () => setSelect((s) => new Set([...s, ...shown.map((r) => r.key)])) },   // cmdSelectAll_Click: ActionSelect='X' WHERE <filter>
    cboSelectSalesmanID: { shown: tsheets, selected: salesman, onSelect: setSalesman,
      options: [{ value: "", label: "" }, ...(aux?.salesmen ?? []).map((s) => ({ value: String(s.id), label: s.name ?? "" }))] },
    cmdEmailAllHoursNotIn: { shown: tsheets, onClick: () => emailSalesman("hours") },
    cmdEmailAllTSheetsNotIn: { shown: tsheets, onClick: () => emailSalesman("tsheets") },
    fraViewName: { shown: tsheets || deleted },
    ...Object.fromEntries(Array.from({ length: 18 }, (_, i) => i + 1).map((n) => [`tglView${String(n).padStart(2, "0")}`, {
      shown: (tsheets && n <= 6) || (deleted && n >= 13), hidden: !((tsheets && n <= 6) || (deleted && n >= 13)), checked: viewTgl === n,
      onClick: () => {   // fraViewName_AfterUpdate: cboViewName = "View nn"; View 06 (40 Hours) also sorts by employee
        setViewTgl(n); setViewName(`View ${String(n).padStart(2, "0")}`);
        if (n === 6) { setSortBy(1); setOrderBy(SORT_EMP); }
      } } as Bind])),
    cmdZero: { shown: tsheets, onClick: () => { setDates({ start: assignDate, end: assignDate }); setStartWe(usDate(assignDate)); setEndWe(usDate(assignDate)); setLoadNo((n) => n + 1); } },
    cmdExportView: { shown: tsheets || wh, onClick: exportView },
    cmdTSHistory: { shown: tsheets, onClick: () => { if (!curRow?.EmployeeID) return; msg("frmEmployeeTimesheetHistory lists the employee's timesheet files on the office drives; it is opened from Microsoft Access."); } },
    cboRecordRange: { shown: tsheets, selected: range, onSelect: (v) => { setRange(v); setFilterFrom({ range: v }); }, options: ranges.map((x) => ({ value: x, label: x })) },
    fraWeekHrs: { shown: tsheets },
    lblWeekHrsAtLeast: { shown: tsheets }, lblWeekHrsLessThan: { shown: tsheets },
    ...Object.fromEntries([["Option105", 0], ["Option112", 8], ["Option114", 16], ["Option116", 24], ["Option118", 32], ["Option107", 40], ["Option109", 401]]
      .map(([n, v]) => [n, opt(weekHrs, v as number, weekHrsSet)])),
    cmdSendLiveCheck: { shown: tsheets, onClick: () => liveCheck(true) },
    cmdNoLiveCheck: { shown: tsheets, onClick: () => liveCheck(false) },
    shpHLinkTimesheet: { shown: tsheets, hidden: !tsheets },
    cmdHLinkTimesheetBrowse: { shown: tsheets, hidden: !tsheets,
      onClick: () => msg("Browse picks a timesheet file on the office drives and links it to the HL field; it is done from Microsoft Access.") },
    cmdClearHL: { shown: tsheets, hidden: !tsheets, onClick: clearHL },
    ...colorBinds,
    // frames hidden in these modes by Form_Load
    cboCurrentWeekVs: deleted ? { shown: true, selected: weekVs, onSelect: (v) => { if (!v) { msg("Please select a value for Current Week vs."); return; } setWeekVs(v); },
      options: ["Last Week", "Last 1 Month", "Last 2 Months", "Last 4 Months", "Last 6 Months", "Last 12 Months"].map((x) => ({ value: x, label: x })) } : { hidden: true },
    cmdCurrentWeekVsRefresh: deleted ? { shown: true, onClick: refresh } : { hidden: true },   // cmdCurrentWeekVsRefresh_Click -> cmdRefresh_Click
    // Employee Work History: fraAdjustments (re-runs the refresh), the company filter, the year that sets the Start week ending
    fraAdjustments: wh ? { shown: true } : { hidden: true },
    Option126: wh ? opt(whAdj, 1, setWhAdj) : { hidden: true }, Option128: wh ? opt(whAdj, 2, setWhAdj) : { hidden: true }, Option130: wh ? opt(whAdj, 3, setWhAdj) : { hidden: true },
    cboPayrollCoOnSiteIDFilter: wh ? { shown: true, selected: whPco, onSelect: (v) => { setWhPco(v); setFilterFrom({ pco: v }); },
      options: [{ value: "0", label: "<Payroll Co>" }, ...[...whInfo.pcos].sort((a, b) => (a.active + String(a.sort).padStart(5, "0") + (a.initials ?? "")).localeCompare(b.active + String(b.sort).padStart(5, "0") + (b.initials ?? "")))
        .map((p) => ({ value: String(p.id), label: p.initials ?? "" }))] } : { hidden: true },
    cboStartYear: wh ? { shown: true, selected: whYear, onSelect: (v) => {   // cboStartYear_AfterUpdate: <ALL> = the first Friday of 2000, else the first Friday of the year, then the Start week ending update
      setWhYear(v); const a = v === "<ALL>" ? WH_START : friday(new Date(Number(v), 0, 1)); setStartWe(usDate(a)); }, options: [{ value: "<ALL>", label: "<ALL>" }, ...whInfo.years.map((y) => ({ value: String(y), label: String(y) }))] } : { hidden: true },
    txtWeekEndingDate: attendance ? { shown: true, input: { value: workDate, onChange: setWorkDate,   // AfterUpdate: ThisWeekDayDate(date, 7), then cmdRefresh_Click
      onCommit: () => { const f = parseUs(workDate); if (f) { setWorkDate(usDate(f)); ctx.current.workDate = usDate(f); void refresh(); } } } } : { hidden: true },
    shpSelectSalesman: { hidden: true }, lblFullName: wh ? { shown: true, cap: whInfo.name } : { hidden: true },
    sfrAssignedEmployeeSearchHolding: { node: grid },
  };

  if (hidden) return null;
  return (
    <>
      <AccessWindow form={FORM} binds={binds} onClose={onClose} title={caption} sections={["FormHeader", "Section"]} />
      {notesFor != null && <EmployeeNotesEdit employeeId={notesFor} callingForm="frmAssignedEmployeeSearchHolding" msg={msg} ask={ask}
        onClose={(edited) => { setNotesFor(null); if (edited) refresh(); }} />}
    </>
  );
}
