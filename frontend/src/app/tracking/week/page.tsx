"use client";

/* The Access Weekly Tracking screen ("This Week"), replicated FULL-SCREEN from the ORIGINAL
 * application: form definitions + VBA (SaveAsText), the saved datasheet views (tblDatasheetColumnInfo),
 * the secondary forms (frmNewAssignment / frmEndAssignment / frmTransferEmployee), and a window
 * capture of the real form on a fully disconnected copy.
 *
 * The bottom Tracking / Hours / Benefits / Hours 2 tabs are the form's own saved views ("01 Tracking",
 * "02 Hours", "03 Benefits", "05 Hours 2") with their exact columns (columns.ts). Functional where the
 * approved mirror supports it; office-side operations look identical and state their exact remaining
 * dependency when clicked - they never pretend.
 */
import { openHelp, openShortcuts } from "./axHelp";
import { SyncBanner } from "@/components/SyncBanner";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import { api, describeError, downloadFile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { richToText } from "@/lib/richtext";
import { ColSpec, VIEWS } from "./columns";
import { AccessHeader, Binds, PAGE_BY_CAPTION } from "./AccessHeader";
import { AccessWindow, Datasheet, applySavedView, axFormat } from "./AccessForm";
import { HOLDING_COLS } from "./holding-columns";
import { HOLDING_CAPTIONS, HOLDING_DESIGN } from "./holding-design";
import { SUBFORMS } from "./access-subforms";
import RecordWindow, { type RecordKind } from "./RecordWindow";
import { HEADER_W } from "./access-layout";
import { FORMS } from "./access-forms";
import AssignedSearch, { type AesMode } from "./AssignedSearch";
import HoursSearch, { type HoursKind } from "./HoursSearch";
import WeekSearch, { type WeekKind } from "./WeekSearch";
import ReportSearch, { type ReportKind } from "./ReportSearch";
import HoursReport, { type HoursReportKind } from "./HoursReport";
import ViewSearch, { type ViewKind } from "./ViewSearch";
import EmployeeDataEntry from "./EmployeeDataEntry";
import MultipleJobs from "./MultipleJobs";
import ContractSearch from "./ContractSearch";
import SentForm, { type SentKind } from "./SentForms";
import OnSiteSearch from "./OnSiteSearch";
import WccPayrollReport from "./WccPayrollReport";
import EmployeeMenu from "./EmployeeMenu";
import CustomerMenu from "./CustomerMenu";
import EditSalesmanReport from "./EditSalesmanReport";
import TSHistory from "./TSHistory";
import ImportUpdateHunter from "./ImportUpdateHunter";
import ImportEmployeeCarriers from "./ImportEmployeeCarriers";
import ImportProcess, { type ImportKind } from "./ImportProcess";
import HelpTopics from "./HelpTopics";
import ReferralInvoicesSent from "./ReferralInvoicesSent";
import KickbacksProcess, { type KickKind } from "./KickbacksProcess";
import EmployeeQuickSearch from "./EmployeeQuickSearch";
import OutlookMessage, { type Draft } from "./OutlookMessage";
import EmailTemplates from "./EmailTemplates";
import OfficeStaffNotes from "./OfficeStaffNotes";
import WccRatesEdit from "./WccRatesEdit";
import TransferForm from "./TransferForm";
import EmployeeAssignmentSearch from "./EmployeeAssignmentSearch";
import AddFutureAssignments from "./AddFutureAssignments";
import EmployeeNotesEdit from "./EmployeeNotesEdit";
import "./week-access.css";

type Screen = Awaited<ReturnType<typeof api.trackingEditScreen>>;
type Row = Screen["rows"][number];
type Contact = { CustomerContactFName: string | null; CustomerContactLName: string | null; CustomerContactEmail: string | null; CustomerContactCell: string | null; CustomerContactOfficePhone: string | null };
type CustDetail = { contacts?: Contact[]; LaborRateAFrom?: number | null; LaborRateATo?: number | null; LaborRateBFrom?: number | null; LaborRateBTo?: number | null; BillRateOTMultiplier?: number | null };

const OFFICE = "Office-only field: its source column exists in the office SQL tblTracking but is not in the approved website mirror - shown empty, never faked. It can be added to the synchronization on request.";
const DAYS = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"] as const;
/* the shpYellow / shpGreen / ... colors of the frmTrackingEdit color squares */
const HL_COLORS: Record<string, string> = { Yellow: "#ffff66", Green: "#5dff5d", Orange: "#ffb84f", Purple: "#d4b6e8", Blue: "#53b9ff", Red: "#f68a8f" };

function fridayOf(d: Date): string {
  // The Access ThisWeekDayDate(date, 7): the Friday that ends the Sat-Fri work week holding the
  // date (the next Friday on or after it). Built from LOCAL date parts - toISOString() is UTC and
  // can land a day off around local midnight.
  const x = new Date(d);
  x.setDate(x.getDate() + ((5 - x.getDay() + 7) % 7));
  const p = (n: number) => String(n).padStart(2, "0");
  return `${x.getFullYear()}-${p(x.getMonth() + 1)}-${p(x.getDate())}`;
}

function accessWeekNumber(iso: string): number {
  const d = new Date(iso + "T00:00:00");
  const jan1 = new Date(d.getFullYear(), 0, 1);
  const start = new Date(jan1);
  start.setDate(jan1.getDate() - ((jan1.getDay() + 1) % 7));
  return Math.floor((d.getTime() - start.getTime()) / (7 * 86400000)) + 1;
}

function money(v: number | null | undefined): string {
  return v == null ? "" : v.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

const TABS = ["Job Info", "Co Contacts", "Employees", "Salesmen", "Bill Rates", "S Admin", "Admin",
  "Schedule/Timesheet", "Verify Hours", "Invoice", "Seamus", "Estimated Invoice", "Referral Agencies"];

const MONEY_KEYS = new Set(["TrackMarginCostPerHr", "CoExpHealthInsPerHr", "CoExpTravelPerHr", "CoExpVacationPerHr",
  "CoExpHolidaysPerHr", "CoExpSchoolingPerHr", "CoExpToolsPerHr", "CoExpParkingPerHr", "CoExpSpare1PerHr",
  "CoExpSpare2PerHr", "AccumulatedReferral", "AgencyReferralRatePerHr", "EmployeeReferralRatePerHr",
  "CostPerHrWithOhWccCode", "CostPerHrWithOhWccTracking", "TotalPayrollWccCode", "TotalPayrollWccTracking",
  "TotalBenPerHr", "TotalBenAndReferralPerHr", "TotalBenCostsPerWeek", "TotalReferralAndBenCostPerWeek",
  "TotalReferralCostPaidToAgent", "WccCodeProfit", "WccTrackingProfit"]);

/* Tabs whose office pane depends on data or services outside the approved mirror: the exact dependency. */
// Every tab now has a real panel; this map remains for any future office-only pane.
const TAB_DEPENDENCY: Record<string, string> = {};

const DEFAULT_TIME_TEXT = "Hi [Employee First Name], your hours at [Job Name] for [Customer] this week: " +
  "[Regular Hours] regular, [Overtime Hours] overtime. Reply to the office with any corrections.";

export default function WeekPage() {
  return (
    <AppShell chrome={false}>
      <Suspense fallback={null}>
        <WeekScreen />
      </Suspense>
    </AppShell>
  );
}

function WeekScreen() {
  const router = useRouter();
  const params = useSearchParams();
  const { hasFeature, searchOnly } = useAuth();
  const canEdit = hasFeature("tracking.edit") && !searchOnly;

  const initialWeek = useMemo(() => {
    const w = params.get("week");
    if (w === "last") { const d = new Date(); d.setDate(d.getDate() - 7); return fridayOf(d); }
    if (w === "next") { const d = new Date(); d.setDate(d.getDate() + 7); return fridayOf(d); }
    if (w && /^\d{4}-\d{2}-\d{2}$/.test(w)) return w;
    return fridayOf(new Date());
  }, [params]);

  const [week, setWeek] = useState(initialWeek);
  const [customerId, setCustomerId] = useState<number | "">("");
  const [projectId, setProjectId] = useState<number | "">("");
  const [data, setData] = useState<Screen | null>(null);
  // Round 65: the selection (week | customer | job) the data on screen was loaded FOR. While it differs from the current selection the answer of an earlier selection is on screen
  // (or nothing yet): the rows, totals and side panels are not shown, only a loading line - the previous customer's rows must never sit under the new customer's name.
  const [dataKey, setDataKey] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [msgTitle, setMsgTitle] = useState("");   // the MsgBox title argument ("" = Microsoft Access)
  const msgNext = useRef<(() => void) | null>(null);   // the code after a MsgBox in a VBA loop (runs when OK is clicked)
  const closeMsg = () => { setMsg(""); setErr(""); setMsgTitle(""); const n = msgNext.current; msgNext.current = null; n?.(); };
  const [timeTextId, setTimeTextId] = useState("");   // cboTimeText
  // txtSendAutoText: a holding-only column ("X" toggled by a click, never saved); cleared when the sheet is refilled
  const [autoMarks, setAutoMarks] = useState<Set<number>>(new Set());
  const [saving, setSaving] = useState<number | null>(null);
  const [filter, setFilter] = useState("");
  const [tab, setTab] = useState("Job Info");
  const [view, setView] = useState<"1" | "2" | "3" | "5">("1");
  const HOLD_FORM = "frmTrackingEditHolding";
  const TOGGLE_VIEWS: Record<string, string> = { "1": "01 Tracking", "2": "02 Hours", "3": "03 Benefits", "5": "05 Hours 2" };
  type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
  const [dsView, setDsView] = useState("01 Tracking");          // cboViewName (the applied view)
  const [dsDraft, setDsDraft] = useState("01 Tracking");        // cboViewName text (an editable combo)
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewList, setViewList] = useState<{ view: string; note: string | null }[]>([]);
  const [hdrMenu, setHdrMenu] = useState<{ x: number; y: number; ctl: string } | null>(null);
  const [unhide, setUnhide] = useState(false);
  const [noteAsk, setNoteAsk] = useState<{ name: string; note: string } | null>(null);
  const loadViewList = useCallback(() => { api.datasheetViews("frmTrackingEditHolding").then(setViewList).catch(() => {}); }, []);
  useEffect(() => { loadViewList(); }, [loadViewList]);
  useEffect(() => {   // cboViewName_AfterUpdate: UpdateColumn "ActionSelect", Null + RestoreDatasheetColumnInfo
    setSelected(new Set());
    // RestoreDatasheetColumnInfo sets each SAVED column on top of the datasheet's current state: a view that lists only some
    // columns (04 Invoice) leaves the others as they were - the previous view's, or the form's design state before the first view.
    api.datasheetView("frmTrackingEditHolding", dsView)
      .then((c) => { setLayout((prev) => applySavedView(prev ?? HOLDING_DESIGN, c)); setDsDraft(dsView); })
      .catch(() => setLayout(null));
  }, [dsView]);
  const chooseToggle = (v: "1" | "2" | "3" | "5") => { setView(v); setDsView(TOGGLE_VIEWS[v]); setShowSelectAll(false); };   // fraViewName_AfterUpdate (... Me.cmdSelectAll.Visible = False)
  const [custDetail, setCustDetail] = useState<CustDetail | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [dlg, setDlg] = useState<"" | "new" | "delete" | "end" | "transfer" | "onsite" | "cell" | "report" | "contracts" | "autotext" | "copyfwd"
    | "future" | "regular" | "viewname">("");
  // the row/field "where the cursor is" (Screen.ActiveControl on sfrTrackingEditHolding)
  // the datasheet's current record: an assignment (id), a job header row (pid only) or none = the blank first row
  const [cur, setCur] = useState<{ id?: number; pid?: number; field?: "HLinkTimesheet" | "HLinkTimesheetCV" } | null>(null);
  const [passAsk, setPassAsk] = useState<{ title: string; failTitle: string; run: (code: string) => void } | null>(null);   // InputBox
  const [passCode, setPassCode] = useState("");
  const [future, setFuture] = useState<Awaited<ReturnType<typeof api.deleteSelected>>["future"]>([]);
  const [futurePick, setFuturePick] = useState<Set<number>>(new Set());
  const [onsite, setOnsite] = useState<Awaited<ReturnType<typeof api.onsitePerWeek>> | null>(null);
  const [regRow, setRegRow] = useState<number | null>(null);
  const [regVal, setRegVal] = useState("");
  const [others, setOthers] = useState<string[]>([]);
  const [othersVisible, setOthersVisible] = useState(false);
  const [othersValue, setOthersValue] = useState<string | null>(null);   // txtConcurrentOfficeStaff   // FeaturePermission(..., "txtConcurrentOfficeStaff")
  const [navCustId, setNavCustId] = useState<number | "">("");   // mvarCustomerID: Prev / Next move it, cmdCustomerID loads it
  const [heldInfo, setHeldInfo] = useState<Screen["customer_info"] | null>(null);   // header kept by Reset (it is not cleared in Access)
  const [sendAsText, setSendAsText] = useState("");                  // txtSendAsText (Employees page)
  const [sendAsTextSalesmen, setSendAsTextSalesmen] = useState("");  // txtSendAsTextSalesmen (its own control in Access)
  const [sendAsTextAgencies, setSendAsTextAgencies] = useState("");  // txtSendAsTextReferralAgencies
  const [agencies, setAgencies] = useState<{ id: number; name: string }[]>([]);   // tblTrackingEditReferralAgencies
  const [pickAgencies, setPickAgencies] = useState<Set<number>>(new Set());
  const [launch, setLaunch] = useState<Record<string, string>>({});
  const [menus, setMenus] = useState<Awaited<ReturnType<typeof api.trackingMenus>> | null>(null);   // tblPullDownTrackingReports
  useEffect(() => { api.trackingMenus().then(setMenus).catch(() => setMenus(null)); }, []);
  const [dateDraft, setDateDraft] = useState<string | null>(null);
  const [salesmen, setSalesmen] = useState<{ id: number; first: string; name: string; email: string | null }[]>([]);
  const [pickSalesmen, setPickSalesmen] = useState<Set<number>>(new Set());
  type Cand = { employee_id: number; name: string; payroll_co_on_site_id: number | null; payroll: string | null; city: string | null; cell: string | null };
  const [na, setNa] = useState<{ project_id: string; start_day: number | null; picked: Cand[]; isg: boolean } | null>(null);
  const [naPick, setNaPick] = useState<{ q: string; rows: Cand[] } | null>(null);
  const [s2List, setS2List] = useState<{ id: number; s2: string; active: string }[]>([]);
  const [s2Win, setS2Win] = useState<{ employee_id: number; notes: Record<string, unknown>[]; sel: Set<number>; cur?: number } | null>(null);
  const [gradeRow, setGradeRow] = useState<number | null>(null);
  const [gradeVal, setGradeVal] = useState("");
  // pass 3: invoice options (loaded from the customer, unbound), notes, and the secondary forms
  const [invByJob, setInvByJob] = useState(false);
  const [invSendTs, setInvSendTs] = useState(false);
  const [schedNotes, setSchedNotes] = useState("");
  const [ask, setAsk] = useState<{ title: string; text: string; onYes: () => void; onNo?: () => void } | null>(null);
  // frmAssignedEmployeeSearch (OpenAForm ... "Job App Problems" | "MLS Job App Problems" | "T Sheets HL Tracking"); an open form is
  // only activated again, so the window stays mounted while This Week has the focus
  const [aes, setAes] = useState<{ mode: AesMode; date: string; visible: boolean } | null>(null);
  const [sent, setSent] = useState<{ kind: SentKind; week: string; visible: boolean } | null>(null);   // frmSchedulesSent / frmVerifySent / frmInvoicesSent
  const openSent = (kind: SentKind) => setSent((x) => x && x.kind === kind && x.week === week ? { ...x, visible: true } : { kind, week, visible: true });
  const [eas, setEas] = useState(false);                                   // frmEmployeeAssignmentSearch ("New Assignment")
  const [naCaption, setNaCaption] = useState("");                         // frmNewAssignment.lblEmployeeSearchResults
  const [futureAdd, setFuture2] = useState<Record<string, unknown>[] | null>(null);   // frmTrackingAddFutureAssignments
  const [futureIds, setFutureIds] = useState<number[]>([]);   // the New Assignment's rows (tblTrackingChangesEmployees)
  const [notesFor, setNotesFor] = useState<number | null>(null);           // frmEmployeeNotesEdit ("frmTrackingEditHolding:<EmployeeID>")
  const [xfer, setXfer] = useState(false);   // frmTransferEmployee (acDialog)
  const [eos, setEos] = useState<{ week: string; visible: boolean } | null>(null);   // frmEmployeesOnSitePerWeekSearch
  const [wpr, setWpr] = useState<{ week: string } | null>(null);                      // frmWCCPayrollReportByCustomerSearch
  const [crs, setCrs] = useState<{ week: string; visible: boolean } | null>(null);   // frmContractReportSearch ("Contract Report")
  const [notesCall, setNotesCall] = useState<"frmTrackingEditHolding" | "frmEmployeeReviewSearchHolding" | "frmEmployeeReviewSearchHolding_All">("frmTrackingEditHolding");   // frmEmployeeNotesEdit OpenArgs "<calling form>:<EmployeeID>"
  const [vwsTick, setVwsTick] = useState(0);
  const [mjb, setMjb] = useState<{ date: string } | null>(null);   // frmMultipleJobsPerEmployeeSearch (MultipleJobs)
  const [vws, setVws] = useState<{ kind: ViewKind } | null>(null);   // frmFullTimeEmployeesByMonthSearch / frmYearlyRevenueSearch / frmEmployeeReviewSearch (ViewSearch)
  const [whOpen, setWhOpen] = useState<{ employeeId: number } | null>(null);   // frmAssignedEmployeeSearch "Employee Work History" (cmdEmployeeWorkHistory of frmEmployeeDataEntry: SetEmployeeID, OpenAForm ..., "Employee Work History", True)
  const [recWin, setRecWin] = useState<{ kind: RecordKind; id?: number } | null>(null);   // round 71: a record opened OVER This Week (RecordWindow)
  // round 71: frmTrackingEditCustomerWeeksB Form_Load = ShowControls Me: chkAllHoursIn is shown only with its feature (tblFeature 134)
  const [weeksBShow, setWeeksBShow] = useState<Record<string, boolean>>({});
  useEffect(() => { api.showControls("frmTrackingEditCustomerWeeksB").then(setWeeksBShow).catch(() => {}); }, []);
  // round 71: the Access access keys of the two picture buttons - Caption "&Shortcuts" (Alt+S) and "&Help" (Alt+H)
  const accessKeys = useRef<Record<string, (() => void) | undefined>>({});
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return;
      const run = accessKeys.current[e.key.toLowerCase()];
      if (run) { e.preventDefault(); run(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const [ede, setEde] = useState<{ id: number; ids: number[] } | null>(null);   // frmEmployeeDataEntry (read-only window), opened by /tracking/week?employeeDataEntry=<id>&ids=<id,id,...>
  useEffect(() => {
    const id = Number(params.get("employeeDataEntry"));
    if (id) setEde({ id, ids: (params.get("ids") ?? "").split(",").map(Number).filter((n) => n > 0) });
  }, [params]);
  useEffect(() => {   // /tracking/week?projectSearch=OCIP%20Jobs: the frmProjectSearch OpenArgs that no exported menu entry opens (All Jobs / OCIP / Rate / Shift Differential / Job Employees)
    const ps = params.get("projectSearch");
    if (ps && ["All Jobs", "OCIP Jobs", "Rate Jobs", "Shift Differential Jobs", "Job Employees"].includes(ps)) setVws({ kind: ps as ViewKind });
  }, [params]);
  const [hrp, setHrp] = useState<{ kind: HoursReportKind } | null>(null);   // frmEmployeeHoursByWeekSearch / ...ByMonthSearch (HoursReport)
  const [rps, setRps] = useState<{ kind: ReportKind } | null>(null);   // frmInvoicesByWeekSearch / frmMarginByWeekSearch / ... (ReportSearch)
  const [wks, setWks] = useState<{ kind: WeekKind; date: string } | null>(null);   // frmActiveCustomersSearch / frmWCCOnSiteSearch
  const [hrs, setHrs] = useState<{ kind: HoursKind; date: string } | null>(null);   // frmSickHoursSearch / frmIAndTSearch
  const openAes = (mode: AesMode) => setAes((a) => a && a.mode === mode ? { ...a, visible: true } : { mode, date: week, visible: true });
  const [hist, setHist] = useState<(Record<string, unknown> & { version: string; wccs: { wcc: string; desc: string }[];
    multipliers: Record<string, number | null>; bill_rates: Record<string, number | null> }) | null>(null);
  const [histVals, setHistVals] = useState<Record<string, string>>({});
  const [infoPop, setInfoPop] = useState<{ text: string; project_id: number } | null>(null);
  const [eoj, setEoj] = useState<{ site_name: string | null; names: string[] } | null>(null);
  const [dat, setDat] = useState<{ title: string; times: { id: number; time: string }[]; date: string; time_id: number;
    default_date: string; default_time_id: number; onOk: (d: string, t: string) => void } | null>(null);
  const [cfPreview, setCfPreview] = useState<Awaited<ReturnType<typeof api.copyForwardPreview>> | null>(null);
  const [employees, setEmployees] = useState<{ EmployeeID: number; name: string }[]>([]);
  const [newEmp, setNewEmp] = useState("");
  const [newPay, setNewPay] = useState("");
  const [newBill, setNewBill] = useState("");
  const [endDay, setEndDay] = useState("Fri");
  const [xferCust, setXferCust] = useState("");
  const [xferProj, setXferProj] = useState("");
  const [xferProjects, setXferProjects] = useState<{ ProjectID: number; SiteName: string }[]>([]);
  const [onsiteCo, setOnsiteCo] = useState("");
  // frmEmployeeMenuSearch (EmployeesInTracking): Cell # Search opens it with the cursor in Cell #
  const [empMenu, setEmpMenu] = useState<{ focusCell: boolean } | null>(null);
  // frmCustomerMenu: once open it stays loaded (cmdCustomerMenu then only brings it forward, not refilled)
  const [custMenu, setCustMenu] = useState<{ week: string; visible: boolean; rev?: number } | null>(null);
  // qryTrackingExportImportHours_Problems (Import Hours): the rows whose Status is set
  const [ihProblems, setIhProblems] = useState<{ columns: string[]; rows: Record<string, unknown>[] } | null>(null);
  const [editSalesman, setEditSalesman] = useState(false);   // frmEditSalesmanReport
  const [hunterImport, setHunterImport] = useState(false);
  const [importKind, setImportKind] = useState<ImportKind | null>(null);   // the six frm<X>ImportProcess wizards
  const [carrierImport, setCarrierImport] = useState(false);   // frmEmployeeImportCarriersProcess
  const [refInv, setRefInv] = useState(false);   // frmReferralAgencyInvoicesSent
  const [quickSearch, setQuickSearch] = useState(false);   // frmEmployeeQuickSearch
  const [staffNotes, setStaffNotes] = useState(false);   // frmOfficeStaffNotes
  const [emailTpl, setEmailTpl] = useState(false);   // frmEmailTemplates
  // frmWccRatesEdit: null = closed; args null = opened from This Week (Contract With 4), else calculator N's filters
  const [wccRates, setWccRates] = useState<{ args: { contractWith: number | null; state: number | null; wcc: number | null } | null; fromNotes: boolean } | null>(null);
  const [wccRev, setWccRev] = useState(0);
  const [kick, setKick] = useState<KickKind | null>(null);   // the three kickback process forms
  const [drafts, setDrafts] = useState<Draft[]>([]);   // Outlook messages opened for review (.Display)
  // FillCustomerSelectDropDown: "The logged in user is not set up as a salesman ..." (Assign Cust), at load and on Reset
  const refusalShown = useRef(false);
  useEffect(() => {
    const r = data?.customer_refusal;
    if (r && !refusalShown.current) { refusalShown.current = true; setMsgTitle(r.title); setMsg(r.message); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data?.customer_refusal]);
  // frmComments (OpenComments "<label>"): the comment and what OK does
  const [comments, setComments] = useState<{ label: string; text: string; onOk: (t: string) => void } | null>(null);
  const [helpOpen, setHelpOpen] = useState<string | null>(null);   // frmHelpTopics: the OpenHelpTopics key ("Tracking", a form's caption)
  // OpenShortcutsForm(<form name>): no rows -> "There are no shortcuts for this screen." (No Shortcuts), else frmShortcuts
  const openShortcutList = async (formName: string) => {
    try {
      const s = await api.shortcuts(formName);
      if (!s.length) { setMsgTitle("No Shortcuts"); setMsg("There are no shortcuts for this screen."); return; }
      setShortcuts(s);
    } catch (e) { setMsgTitle("OpenShortcutsForm()"); setMsg(describeError(e)); }
  };
  useEffect(() => {
    const h = (e: Event) => setHelpOpen((e as CustomEvent<string>).detail);
    const s = (e: Event) => { void openShortcutList((e as CustomEvent<string>).detail); };
    window.addEventListener("ax-open-help", h); window.addEventListener("ax-open-shortcuts", s);
    return () => { window.removeEventListener("ax-open-help", h); window.removeEventListener("ax-open-shortcuts", s); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const [shortcuts, setShortcuts] = useState<Awaited<ReturnType<typeof api.shortcuts>> | null>(null);   // frmShortcuts   // frmCustomerImportUpdateProcess
  const [tsHist, setTsHist] = useState<number | null>(null);   // frmEmployeeTimesheethistory (EmployeeID)
  // frmTrackingDirectionsRates (cmdSendDirections): the X rows' rates; OK only when every Pay Rate and Email is there
  const [dirRates, setDirRates] = useState<{ ids: number[]; rows: Record<string, unknown>[]; okEnabled: boolean } | null>(null);
  // saved searches (the Access multi-filter saved searches, stored in the web store)
  const [searches, setSearches] = useState<{ id: number; name: string; params: string }[]>([]);
  const [searchSel, setSearchSel] = useState("");
  // Schedule / Verify Hours send panels (the Access pagSchedule / pagVerifyHours)
  const [pickContacts, setPickContacts] = useState<Set<number>>(new Set());
  const [showRates, setShowRates] = useState(false);
  const [showCell, setShowCell] = useState(false);
  const [showHoursTS, setShowHoursTS] = useState(false);   // unbound, False on Form_Load and on entering the Schedule tab
  // ActionSelect: the holding 'X' column (txtActionSelect_Click) - separate from the row selectors used by Delete
  const [actionSel, setActionSel] = useState<Set<number>>(new Set());
  const [showSelectAll, setShowSelectAll] = useState(false);   // cmdSelectVHours shows cmdSelectAll; tabMain_Change hides it
  const [whoGroup, setWhoGroup] = useState<"customers" | "salesmen">("customers");
  const [verifyDue, setVerifyDue] = useState("");
  const [autoTemplate, setAutoTemplate] = useState(DEFAULT_TIME_TEXT);
  const [viewName, setViewName] = useState("");
  const [sendBusy, setSendBusy] = useState(false);
  // office documents uploaded to the web store for the selected customer (w9/wc/gl/contract)
  const [custDocs, setCustDocs] = useState<Set<string>>(new Set());

  const loadSearches = useCallback(() => { api.menuSearches().then((r) => setSearches(r.items)).catch(() => {}); }, []);
  useEffect(() => { loadSearches(); }, [loadSearches]);

  useEffect(() => {
    if (customerId === "") { setCustDocs(new Set()); return; }
    api.documentsList("customer", customerId)
      .then((r) => setCustDocs(new Set(r.items.map((d) => d.kind))))
      .catch(() => setCustDocs(new Set()));
  }, [customerId]);

  /** Open a stored office document (W-9 / WC / GL / contract) in a new tab, or say honestly that
   *  the office has not uploaded it yet (tools/office-docs). */

  /* cmdOpenContract / W9 / WC / GL: txtCustomerID Null -> the "no customer" prompt; Len(Nz(txtHLink...)) = 0 -> "The file is
     missing or the Hyperlinks button needs to be clicked."; else FollowHyperlink (the uploaded copy of the office file). */
  const openHdrDoc = async (kind: string, noCustomer: string, title: string, link?: string | null) => {
    if (customerId === "") { setMsgTitle(title); setMsg(noCustomer); return; }
    if (!(link ?? "").trim()) { setMsgTitle(title); setMsg("The file is missing or the Hyperlinks button needs to be clicked."); return; }
    try {
      const { blob } = await downloadFile(`/api/tracking/customer-document/${kind}?customer_id=${customerId}`);
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) { setMsgTitle(title); setMsg(describeError(e)); }
  };

  /* txtEmLastName_DblClick -> OpenEmployeeFaceSheet(EmployeeID): the two Access messages ("The folder path has not been
     created..." / "An Employee Face Sheet has not been populated yet..."), else the file opens (the office's uploaded copy).
     The website adds one guard: a site without individual staff sign-in answers that face sheets are not available. */
  const openFaceSheet = async (employeeId: number) => {
    try {
      const r = await api.employeeFaceSheetCheck(employeeId);
      if (!r.ok) { setMsgTitle(r.title ?? "Open Employee Face Sheet Failed"); setMsg(r.message ?? ""); return; }
      const { blob } = await downloadFile(`/api/tracking/employee-face-sheet/${employeeId}`);
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) { setMsgTitle("Open Employee Face Sheet Failed"); setMsg(describeError(e)); }
  };

  /* basTrackingExport.TrackingExport (cmdExportAll / Customer / SelectedTrackingExport_Click): a 4-sheet workbook
     (Employees / Customers / Jobs / Assignments) named "yyyy-mm-dd Tracking Export[ - Customer].xlsx". */
  const trackingExport = async (scope: "all" | "customer" | "selected") => {
    const shortDate = `${+week.slice(5, 7)}/${+week.slice(8, 10)}/${week.slice(0, 4)}`;
    let ids: number[] = [];
    const custName = customers.find((c) => String(c.CustomerID) === String(customerId))?.name ?? "";
    if (scope === "customer") {
      if (customerId === "") { setMsgTitle("Export Customer Assignments for the Week"); setMsg("Please select an Assigned Cust value before attempting to Export."); return; }
      // UPDATE tblTrackingEditHolding SET ActionSelect='X' WHERE EmFirstName Is Not Null
      ids = sheetRows.map((r) => r.tracking_id);
      setActionSel(new Set(ids));
    } else if (scope === "selected") ids = [...actionSel];
    try {
      const { blob, filename } = await downloadFile("/api/tracking/tracking-export",
        { scope, week, customer_id: customerId === "" ? null : Number(customerId), tracking_ids: ids });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      if (scope === "all") { setMsgTitle("Export All Assignments"); setMsg(`The assignments for ${shortDate} were exported.`); }
      else if (scope === "customer") {
        setMsgTitle("Export Customer Assignments"); setMsg(`The ${custName} assignments for ${shortDate} were exported.`);
        setActionSel(new Set());   // Reset Select: UPDATE ... SET ActionSelect=Null
      } else { setMsgTitle("Export Selected Assignments"); setMsg(`The selected assignments for ${shortDate} were exported.`); }
    } catch (e) {
      const st = (e as { status?: number }).status;
      if (st === 404) { setMsgTitle("No Data"); setMsg("There is no data."); }
      else if (st === 422) { setMsgTitle("Cannot Get Data"); setMsg(describeError(e)); }
      else { setMsgTitle(""); setMsg(describeError(e)); }
    }
  };

  /** Print-style view for Schedule / Timesheet / Verify Hours (the Access View buttons): a clean
   *  window over the current sheet rows, printable from the browser. */
  const openPrintView = (title: string, headers: string[], rowsOut: (string | number | null)[][]) => {
    const w = window.open("", "_blank", "width=900,height=700");
    if (!w) { setMsg("The browser blocked the view window - allow pop-ups for this site."); return; }
    const esc = (v: string | number | null) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;");
    w.document.write(`<!doctype html><title>${esc(title)}</title><style>
      body{font-family:Calibri,Arial,sans-serif;margin:24px}h1{font-size:18px}table{border-collapse:collapse;width:100%}
      th,td{border:1px solid #999;padding:3px 8px;font-size:13px;text-align:left}th{background:#e8e8e8}</style>
      <h1>${esc(title)}</h1><table><thead><tr>${headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
      <tbody>${rowsOut.map((rr) => `<tr>${rr.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
    w.document.close();
  };

  /** Apply a saved search (the Access cboSearch): restores customer/job/view/search text. */
  const applySearch = (id: string) => {
    setSearchSel(id);
    const s = searches.find((x) => String(x.id) === id);
    if (!s) return;
    try {
      const p = JSON.parse(s.params) as { customer_id?: number | ""; project_id?: number | ""; view?: string; filter?: string };
      setCustomerId(p.customer_id ?? "");
      setProjectId(p.project_id ?? "");
      if (p.view && ["1", "2", "3", "5"].includes(p.view)) setView(p.view as typeof view);
      setFilter(p.filter ?? "");
      setMsg("");
    } catch { setMsg("That saved search could not be read."); }
  };

  /** Save the current screen settings as a named search (the Access Save View / saved multi-filter). */
  const saveCurrentSearch = async (name: string) => {
    if (!name.trim()) { setMsg("Type a name for the view next to Save View first (like the Access InputBox)."); return; }
    try {
      await api.saveSearch(name.trim(), JSON.stringify({ customer_id: customerId, project_id: projectId, view, filter }));
      loadSearches(); setMsg(`Saved view "${name.trim()}".`);
    } catch (e) { setMsg(describeError(e)); }
  };

  const deleteCurrentSearch = async () => {
    const s = searches.find((x) => String(x.id) === searchSel);
    if (!s) { setMsg("Pick the saved view to delete in the View list first."); return; }
    try { await api.deleteSearch(s.id); setSearchSel(""); loadSearches(); setMsg(`Deleted view "${s.name}".`); }
    catch (e) { setMsg(describeError(e)); }
  };

  /* cmdEmailSchedule / cmdEmailTimesheet: EmailReportToEmployeesAndCustomerContacts(B) - the selected contacts
     and the selected employees (row selectors), or the selected salesmen; the server renders the office report. */
  const runSendSchedule = async (timesheet: boolean) => {
    const title = timesheet ? "Timesheet" : "Manpower Schedule";
    if (customerId === "") { setMsg(timesheet ? `Please select an Assigned Customer and Date before trying to email the ${title}.`
      : "Please select an Assigned Customer and Date before trying to view the Manpower Schedule report."); return; }
    const toSalesman = whoGroup === "salesmen";
    const contacts = toSalesman ? [] : (custDetail?.contacts ?? []).filter((_, i) => pickContacts.has(i))
      .filter((c) => !!c.CustomerContactEmail).map((c) => ({ email: c.CustomerContactEmail as string, first_name: c.CustomerContactFName }));
    setSendBusy(true);
    try {
      const r = await api.emailReport({ kind: timesheet ? "timesheet" : "schedule", week, customer_id: Number(customerId), contacts,
        tracking_ids: toSalesman ? [] : sheetRows.filter((x) => actionSel.has(x.tracking_id)).map((x) => x.tracking_id), salesman_ids: toSalesman ? [...pickSalesmen] : null,
        show_rates: showRates, show_cell: showCell, show_hours: showHoursTS, notes: schedNotes });
      setMsg(r.message);
      if (!timesheet) load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); } finally { setSendBusy(false); }
  };

  /* cmdEmailVHours_Click: the ActionSelect 'X' employees, the selected contacts with an e-mail, frmDateAndTime
     ("Verify Hours Due Date and Time"), then one e-mail per contact; VerifySent stamped on the X rows. */
  const runSendVerify = async () => {
    if (customerId === "") { setMsgTitle("Email V Hours Failed"); setMsg("Please select an Assigned Customer and Date before trying to view the Verify Hours report."); return; }
    const ids = sheetRows.filter((r) => actionSel.has(r.tracking_id)).map((r) => r.tracking_id);
    if (!ids.length) { setMsgTitle("Email V Hours Failed"); setMsg("Please select some employees before trying to view the Verify Hours report."); return; }
    const contacts = (custDetail?.contacts ?? []).filter((_, i) => pickContacts.has(i)).filter((c) => !!c.CustomerContactEmail)
      .map((c) => ({ email: c.CustomerContactEmail as string, first_name: c.CustomerContactFName }));
    if (!contacts.length) { setMsgTitle("Email Invoice Failed"); setMsg("Please select some customer contacts using the Select column.  Each contact must have an email address."); return; }
    askDateTime("verify", async (d, t) => {
      setSendBusy(true);
      try {
        const r = await api.emailVHours({ week, customer_id: Number(customerId), tracking_ids: ids, contacts, notes: verifyDue || null, due_date: d, due_time: t });
        load(week, customerId, projectId);
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); } finally { setSendBusy(false); }
    });
  };

  const runAutoText = async () => {
    setSendBusy(true);
    try {
      const r = await api.sendHoursAutotext({ week, tracking_ids: [...selected], template: autoTemplate });
      setDlg("");
      const skips = r.skipped.map((s) => `${s.employee} (${s.reason})`).join("; ");
      setMsg(`Hours auto-text sent to ${r.sent.length} employee(s)${r.sent.length ? `: ${r.sent.join(", ")}` : ""}.` + (skips ? ` Skipped: ${skips}.` : ""));
      load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); } finally { setSendBusy(false); }
  };

  const loadSeq = useRef(0);   // only the latest request's answer is applied (an older, slower answer must not overwrite it)
  const load = useCallback((w: string, c: number | "", p: number | "") => {
    const n = ++loadSeq.current;
    api.trackingEditScreen({ week: w, customer_id: c === "" ? undefined : c, project_id: p === "" ? undefined : p })
      .then((d) => { if (n !== loadSeq.current) return; setData(d); setDataKey(`${w}|${c}|${p}`); setErr(""); setSelected(new Set()); })
      .catch((e) => { if (n === loadSeq.current) setErr(describeError(e)); });
  }, []);

  // A new week / customer / job selection refills the sheet and then runs UpdateSemus Null: every Seamus "Y" is
  // cleared, an "X" is kept. Other reloads (after an edit, All "Y") keep the marks.
  useEffect(() => {
    setAutoMarks(new Set());   // FillTrackingEditHolding: a refilled holding table has no Send Auto Text marks
    // A search-only site cannot write: do not send a request that is certain to be refused (the marks stay as they are).
    if (customerId === "" || searchOnly) { load(week, customerId, projectId); return; }
    api.semusReset({ week, customer_id: customerId, project_id: projectId === "" ? undefined : projectId })
      .catch(() => undefined)   // search-only sites cannot write: the marks simply stay
      .finally(() => load(week, customerId, projectId));
  }, [load, week, customerId, projectId, searchOnly]);

  // Customer detail for the Co Contacts and Bill Rates tabs (tblCustomerContacts + labor rates, mirrored).
  useEffect(() => {
    if (!["Co Contacts", "Bill Rates", "Schedule/Timesheet", "Verify Hours", "Invoice"].includes(tab) || customerId === "") { setCustDetail(null); return; }
    // The contacts subforms follow txtFlagshipCustomerID (qryTrackingEditCustomerContacts_Append_Flagship and
    // sfrfrmTrackingEditCoContacts.LinkMasterFields); the bill rates stay with the customer itself.
    const flagship = data?.customer_info?.flagship_customer_id ?? null;
    Promise.all([api.customer(customerId), flagship ? api.customer(flagship) : Promise.resolve(null)])
      .then(([own, fs]) => setCustDetail({ ...(own as unknown as CustDetail), ...(fs ? { contacts: (fs as unknown as CustDetail).contacts } : {}) }))
      .catch(() => setCustDetail({ contacts: [] }));
  }, [tab, customerId, data?.customer_info?.flagship_customer_id]);

  const onDate = (value: string) => {
    if (!value) return;
    const friday = fridayOf(new Date(value + "T00:00:00"));
    setCustomerId(""); setProjectId("");
    setWeek(friday);
    router.replace(`/tracking/week?week=${friday}`);
  };

  const save = async (row: Row, body: Record<string, unknown>) => {
    setSaving(row.tracking_id);
    try {
      await api.updateTracking(row.tracking_id, { ...body, expected_version: row.version });
      setMsg("");
      load(week, customerId, projectId);
    } catch (e) {
      setMsg(describeError(e));
      load(week, customerId, projectId);
    } finally {
      setSaving(null);
    }
  };

  const office = (label: string, dependency?: string) =>
    setMsg(dependency ?? `'${label}' is an office function - in Access it works on the office PC and its files. It is shown so the screen matches the original; the website does not pretend to run it.`);

  const needEmployees = async () => {
    if (employees.length) return true;
    try {
      const r = await api.employees({ page_size: 200, active: true });
      setEmployees(r.items.map((e: { EmployeeID: number; EmFirstName?: string | null; EmLastName?: string | null }) =>
        ({ EmployeeID: e.EmployeeID, name: `${e.EmFirstName ?? ""} ${e.EmLastName ?? ""}`.trim() })));
      return true;
    } catch (e) { setMsg(describeError(e)); return false; }
  };

  /* cmdNewAssignment_Click: customer + date, the Future Sales / InActive / ISG gates, then frmNewAssignment. */
  const openNew = async () => {
    if (!canEdit) { setMsg("This site is search-only: assignments are created in the office."); return; }
    if (customerId === "") { setMsg("Please select an Assigned Customer and Date before trying to manage assignments."); return; }
    try {
      const chk = await api.newAssignmentCheck(Number(customerId));
      const open = (isg = false) => setNa({ project_id: projectId === "" ? "" : String(projectId), start_day: null, picked: [], isg });
      if (chk.isg) { setAsk({ title: "Cannot Assign to ISG Customer", text: chk.isg_message ?? "", onYes: () => open(true) }); return; }
      open();
    } catch (e) { setMsg(describeError(e)); }
  };

  const createAssignment = async (confirmNoWcc = false) => {   // cmdCreateJobAssignment_Click
    if (!na) return;
    try {
      const r = await api.newAssignment({ week, customer_id: Number(customerId), project_id: na.project_id ? Number(na.project_id) : null,
        start_day: na.start_day, employees: na.picked.map((p) => ({ employee_id: p.employee_id, payroll_co_on_site_id: p.payroll_co_on_site_id })),
        confirm_no_wcc: confirmNoWcc, isg_override: na.isg });
      if ("needs_confirm" in r && r.needs_confirm) { setAsk({ title: r.title, text: r.prompt, onYes: () => createAssignment(true) }); return; }
      setNa(null); setNaCaption("");
      load(week, customerId, projectId);
      const created = "created" in r ? r.created : [];
      try {
        const fr = await api.futureAssignments(week, created);
        if (fr.rows.length) { setFutureIds(created); setFuture2(fr.rows); return; }
      } catch { /* the dialog only opens when it has rows */ }
      setMsg("The assignment was created.");
    } catch (e) { setMsg(describeError(e)); }
  };

  const toggleSelect = (id: number) =>
    setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  const needSelection = (what: string) => {
    if (!canEdit) { setMsg(`This site is search-only: ${what} happens in the office.`); return false; }
    if (!selected.size) { setMsg(`Click the row selectors (left edge of the sheet) to pick the assignment(s) first - like the Access Selected column.`); return false; }
    return true;
  };

  /* Delete (SaveData with the Selected column): the ported rules free employees, remove empty
     project/customer weeks and renumber invoices; future assignments go to frmTrackingDeleteFutureAssignments. */
  const runDelete = async () => {
    setDlg("");
    try {
      const r = await api.deleteSelected([...selected], week);
      load(week, customerId, projectId);
      if (r.future.length) { setFuture(r.future); setFuturePick(new Set(r.future.map((f) => f.tracking_id))); setDlg("future"); }
      else setMsg("");
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  const runDeleteFuture = async () => {
    try {
      if (!futurePick.size) { setMsg("Please select some assignments to delete."); return; }
      await api.deleteFuture([...futurePick]);
      setDlg(""); setFuture([]); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); }
  };

  /* cmdOnSite: frmEmployeesOnSitePerWeekSearch for this week, payroll company 1 preselected. */
  const openOnsite = async (coId?: number) => {
    try { setOnsite(await api.onsitePerWeek(week, coId)); setDlg("onsite"); }
    catch (e) { setMsg(describeError(e)); }
  };

  /* End Assignment (frmEndAssignment): POST /end runs the ported EndJobAssignment - LD on the last
     day, flag 5 after it, the LD side effects (alert) and the employee freed when the rule allows. */
  const runEnd = async () => {
    setDlg("");
    const notes: string[] = [];
    try {
      for (const id of selected) {
        const r = await api.endTracking(id, endDay);
        notes.push(...r.notices);
      }
      setMsg(notes.join("\n")); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  /* Transfer (frmTransferEmployee): the assignment moves to another customer / job. */
  const openTransfer = async () => {
    if (!needSelection("a transfer")) return;
    setXferCust(""); setXferProj(""); setXferProjects([]); setDlg("transfer");
  };
  useEffect(() => {
    if (!xferCust) { setXferProjects([]); return; }
    api.trackingEditScreen({ week, customer_id: Number(xferCust) })
      .then((d) => setXferProjects(d.projects)).catch(() => setXferProjects([]));
  }, [xferCust, week]);
  const runTransfer = async () => {
    setDlg("");
    try {
      for (const id of selected) {
        const row = (dview?.rows ?? []).find((r) => r.tracking_id === id);
        if (!row) continue;
        await api.updateTracking(id, { CustomerID: Number(xferCust), ProjectID: Number(xferProj), expected_version: row.version });
      }
      setMsg(""); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  const customers = data?.customers ?? [];   // cboCustomerSelectDropDown (FillCustomerSelectDropDown)
  // the customers with assignments this week (SetCustomerID, ShowContractProblems and the WC / GL checks)
  const assigned = data?.assigned_customers ?? customers;
  const custIndex = customers.findIndex((c) => c.CustomerID === customerId);
  const navCustomer = (step: number) => {
    if (!customers.length) return;
    const next = custIndex < 0 ? (step > 0 ? 0 : customers.length - 1)
      : Math.min(customers.length - 1, Math.max(0, custIndex + step));
    setProjectId(""); setCustomerId(customers[next].CustomerID);
  };

  const flags = data?.status_flags ?? [];
  // ControlsReadOnly: a locked week, or a customer this salesman may only view (SeeCustomer = False, see-customers 2)
  const locked = (data?.locked ?? false) || data?.see_customer === false;
  const editable = canEdit && !locked;

  type Disp = { kind: "blank" } | { kind: "header"; job: string; pid: number } | { kind: "row"; r: Row };
  const matches = useCallback((r: Row) => {
    if (!filter.trim()) return true;
    const hay = `${r.first ?? ""} ${r.middle ?? ""} ${r.last ?? ""} ${r.city ?? ""} ${r.cell ?? ""} ${r.job ?? ""} ${r.payroll_initials ?? ""} ${r.wcc ?? ""}`.toLowerCase();
    return hay.includes(filter.trim().toLowerCase());
  }, [filter]);

  // cmdResetCustomerSelectDropDown: DELETE * FROM tblTrackingEditHolding - the sheet stays empty until a customer is chosen
  const [resetEmpty, setResetEmpty] = useState(false);
  const fresh = dataKey === `${week}|${customerId}|${projectId}`;
  const dview = fresh ? data : null;       // what may be shown for the CURRENT selection
  const loadingSel = !fresh && !err;
  // With no Assigned Customer the Access holding table is empty: FillTrackingEditHolding runs only for a customer.
  const sheetRows = useMemo(() => (resetEmpty || customerId === "" || !fresh ? [] : (data?.rows ?? [])), [data, resetEmpty, customerId, fresh]);
  const shown = useMemo(() => sheetRows.filter(matches), [sheetRows, matches]);
  // What the empty sheet says (round 65): loading; no customer chosen yet (not "no assignments" - they exist); a week after the last data update; or really none.
  const emptyMessage = (() => {
    if (loadingSel) return "Loading assignments…";
    if (!data) return "";
    if (customerId === "") {
      const n = data.assigned_customers?.length ?? 0;
      if (n > 0) return `Select an Assigned Customer to show its assignments (${n} customer${n === 1 ? " has" : "s have"} assignments for the week ending ${data.week_ending}).`;
      if (data.latest_week_ending && data.week_ending > data.latest_week_ending) return `No assignments for the week ending ${data.week_ending}. The latest week in this copy of the data is ${data.latest_week_ending}; newer data may not be loaded yet.`;
      return `No job assignments for week ending ${data.week_ending}.`;
    }
    return `No job assignments for week ending ${data.week_ending}${filter ? " match the search" : ""}.`;
  })();
  // FillTrackingEditHolding starts the sheet with a blank row, so after a load the current record is that blank row
  // (txtEmLastName Null): row-based buttons exit silently until a row is clicked. A vanished row resets it.
  useEffect(() => {
    setCur((c0) => (!c0 || c0.id === undefined || shown.some((r) => r.tracking_id === c0.id)) ? c0 : null);
  }, [shown]);
  const displayRows = useMemo<Disp[]>(() => {
    if (!shown.length) return [];
    // FillTrackingEditHolding (Option Compare Database: text compared without regard to case): a blank line, the first job's
    // header; two blank lines + a header when the job name changes; one blank line when the GRADE changes within a job. The VBA
    // does not reset the grade when a new job starts, so the first grade of a job is compared with the previous job's last grade.
    // Round 72: Access breaks on the bill rate as well - If (Grade <> strGrade) Or (Nz(BillRate,0) <> curBillRate) Then one blank
    // line, and BOTH remembered values move to the current row. While the rates are withheld every rate is null (0), so no
    // extra line is drawn and nothing about the rates can be read from the sheet.
    const out: Disp[] = [{ kind: "blank" }];
    const same = (a: string | null | undefined, b: string | null | undefined) => (a ?? "").toLowerCase() === (b ?? "").toLowerCase();
    let job: string | null = null;
    let grade: string | null = null;
    let bill = 0;
    let first = true;
    for (const r of shown) {
      const rate = r.bill_rate ?? 0;
      if (first) {
        out.push({ kind: "header", job: r.job ?? "", pid: r.project_id });
        job = r.job; grade = r.grade; bill = rate; first = false;
      } else if (!same(r.job, job)) {
        out.push({ kind: "blank" }, { kind: "blank" }, { kind: "header", job: r.job ?? "", pid: r.project_id });
        job = r.job;
      } else if (!same(r.grade, grade) || rate !== bill) {
        out.push({ kind: "blank" });
        grade = r.grade; bill = rate;
      }
      out.push({ kind: "row", r });
    }
    out.push({ kind: "blank" }, { kind: "blank" });
    return out;
  }, [shown]);

  const info = data?.customer_info ?? heldInfo ?? null;
  useEffect(() => { if (customerId !== "") { setNavCustId(customerId); setHeldInfo(null); setResetEmpty(false); } }, [customerId]);

  /* ---- the whole form fits the window, like Access maximized on Ray's laptop: the header is drawn at its Access design size
     (HEADER_W px); in a narrower window (a laptop at 125% / 150% Windows scaling) the WHOLE replica is scaled down so nothing is cut
     off, and only the datasheet keeps its own scrollbars. Sized in unscaled px so that, zoomed, it still fills the window exactly. ---- */
  const [fit, setFit] = useState<{ s: number; w: number; h: number } | null>(null);
  useEffect(() => {
    const DESIGN_W = HEADER_W + 4;                 // the form + the window border
    const apply = () => {
      const W = document.documentElement.clientWidth, H = window.innerHeight;
      const s = Math.min(1, W / DESIGN_W);
      setFit(s < 0.999 ? { s, w: W / s, h: H / s } : null);
    };
    apply();
    window.addEventListener("resize", apply);
    return () => window.removeEventListener("resize", apply);
  }, []);

  /* ---- the datasheet's saved views (tblDatasheetColumnInfo): RestoreDatasheetColumnInfo / SaveDatasheetColumnInfo ---- */
  const CTL_SRC = useMemo(() => Object.fromEntries(Object.entries(HOLDING_COLS).map(([src, h]) => [h.ctl, src])), []);
  const colKey = useCallback((ctl: string) => {
    const src = CTL_SRC[ctl] ?? ctl.replace(/^(txt|cbo)/, "");
    if (src === "DirectionsSentEmailText") return "E";
    if (src === "DirectionsSentTextText") return "T";
    if (src === "DirVerified") return "DV";
    if (/^Spare([1-9]|1[0-9])$/.test(src)) return "";   // the narrow separator columns
    return src;
  }, [CTL_SRC]);
  const cols: (ColSpec & { ctl?: string })[] = useMemo(() => layout
    ? layout.filter((c) => !c.hidden).sort((a, b) => a.order - b.order)
        // round 71: the heading is the caption of the control's own label (RestoreDatasheetColumnInfo never sets a caption)
        .map((c) => ({ key: colKey(c.column), cap: HOLDING_CAPTIONS[c.column] ?? c.label ?? "", w: c.width < 0 ? 96 : Math.round(c.width / 15), ctl: c.column }))
    : VIEWS[view].cols, [layout, view, colKey]);
  const reorderColumn = (from: string, to: string) => setLayout((l) => {
    if (!l || from === to) return l;
    const ordered = [...l].sort((a, b) => a.order - b.order);
    const moving = ordered.find((c) => c.column === from);
    if (!moving) return l;
    const rest = ordered.filter((c) => c.column !== from);
    rest.splice(rest.findIndex((c) => c.column === to), 0, moving);
    return rest.map((c, k) => ({ ...c, order: k + 1 }));
  });

  // The Access Estimated Invoice tab (CalcEstimatedInvoice): Sum(BillRate*40) + missing-rate message.
  const estInvoice = useMemo(() => {
    const rows = sheetRows;
    const sum = rows.reduce((a, r) => a + (r.bill_rate ? r.bill_rate * 40 : 0), 0);
    const missing = rows.filter((r) => !r.bill_rate).length;
    return { sum, missing };
  }, [sheetRows]);

  const contractProblems = useMemo(() => assigned.filter((c) => !c.contract_on_file), [assigned]);

  /* The six Access checks (ShowJobAppProblems / ShowContractProblems and the WC/GL date columns):
     their buttons turn bold red only when problems exist, like the original. */
  const today = new Date().toISOString().slice(0, 10);
  const wcMissing = useMemo(() => assigned.filter((c) => !c.wcx_date), [assigned]);
  const wcExpired = useMemo(() => assigned.filter((c) => c.wcx_date && c.wcx_date < today), [assigned, today]);
  const glMissing = useMemo(() => assigned.filter((c) => !c.glx_date), [assigned]);
  const glExpired = useMemo(() => assigned.filter((c) => c.glx_date && c.glx_date < today), [assigned, today]);
  const jappRows = useMemo(() => {
    const ids = new Set(data?.jobapp_problem_employee_ids ?? []);
    return [...new Map((dview?.rows ?? []).filter((r) => ids.has(r.employee_id)).map((r) => [r.employee_id, r])).values()];
  }, [data, dview]);
  const [certDlg, setCertDlg] = useState<{ title: string; items: { name: string; date: string | null }[] } | null>(null);

  const cpm = useMemo(() => {
    const tia = dview?.totals.total_invoice ?? 0;
    const pay = dview?.totals.total_payroll ?? 0;
    return tia > 0 ? (tia - pay) / tia : null;
  }, [data]);

  /* Seamus (All "Y" / Clear "Y"): sets the Semus marker on the sheet's rows, like the Access buttons. */
  const setSemusAll = async (value: string | null) => {
    if (!editable) { setMsg("This site is search-only: the Seamus marker is set in the office."); return; }
    try {
      // UpdateSemus: "WHERE [EmFirstName] Is Not Null AND Nz([Semus],'')<>'X'" - an X is never overwritten
      for (const r of shown) {
        if (((r.extra?.Semus as string) ?? "") === "X") continue;
        await api.updateTracking(r.tracking_id, { Semus: value, expected_version: r.version });
      }
      setMsg(""); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  /* ---------------- one cell per column key ---------------- */
  const HoursCell = ({ r, day }: { r: Row; day: typeof DAYS[number] }) => {
    const key = day.toLowerCase() as Lowercase<typeof DAYS[number]>;
    const [text, setText] = useState<string | null>(null);
    const v = r.hours[key as keyof Row["hours"]];
    const shownV = axFormat(v, "General Number");   // Access shows a 0 as "0"; only Null is blank
    if (!editable) return <td className="wk-num">{shownV}</td>;
    return (
      <td className="wk-num">
        <input aria-label={`${day} hours`} className="axs-hoursinput" value={text ?? shownV} disabled={saving === r.tracking_id}
               onFocus={() => setText(shownV)}
               onChange={(e) => setText(e.target.value)}
               onBlur={() => { if (text === null) return; const n = Number(text); setText(null);
                               if (!Number.isNaN(n) && n !== v) save(r, { [`${day}Hours`]: n }); }}
               onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
      </td>
    );
  };

  const NoteCell = ({ r }: { r: Row }) => {
    const [text, setText] = useState<string | null>(null);
    if (!editable) return <td>{r.hours_note}</td>;
    return (
      <td>
        <input aria-label="Hours note" className="axs-hoursinput axs-left" value={text ?? (r.hours_note ?? "")}
               disabled={saving === r.tracking_id}
               onFocus={() => setText(r.hours_note ?? "")}
               onChange={(e) => setText(e.target.value)}
               onBlur={() => { if (text === null) return; const t = text; setText(null); if (t !== (r.hours_note ?? "")) save(r, { HoursNote: t }); }}
               onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
      </td>
    );
  };

  /** txtPullDownReferralAgency: an unlocked text box bound to the joined agency name - editing it renames the agency. */
  const AgencyCell = ({ r }: { r: Row }) => {
    const [text, setText] = useState<string | null>(null);
    const cur = (r.extra?.PullDownReferralAgency as string | null) ?? "";
    if (!editable) return <td className="wk-center" style={{ fontWeight: 700 }}>{cur}</td>;
    return (
      <td>
        <input aria-label="Referral Agency" className="axs-hoursinput" style={{ fontWeight: 700, textAlign: "center" }} value={text ?? cur}
               onFocus={() => setText(cur)} onChange={(e) => setText(e.target.value)}
               onBlur={async () => {
                 if (text === null) return; const t = text; setText(null);
                 if (t === cur) return;
                 try { await api.referralAgencyName(r.tracking_id, t || null); load(week, customerId, projectId); }
                 catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
               }}
               onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") { setText(null); (e.target as HTMLInputElement).blur(); } }} />
      </td>
    );
  };

  /** A datasheet cell value formatted by its Access control (frmTrackingEditHolding Format / DecimalPlaces). */
  const fx = (key: string, v: unknown) => axFormat(v, HOLDING_COLS[key]?.fmt, HOLDING_COLS[key]?.dp);

  /* The datasheet's Totals row (frmTrackingEditHolding AggregateType): Sum of Overtime / Total / Regular Hours, Invoice Amount and
     the two profit columns, Count of Semus - over the sheet's rows; a Sum of nothing (or of withheld values) is blank, like Access. */
  const totalsRow = useMemo(() => {
    const AGG: Record<string, "sum" | "count"> = { OvertimeHours: "sum", TotalHours: "sum", RegularHours: "sum", InvoiceAmount: "sum",
      WccCodeProfit: "sum", WccTrackingProfit: "sum", Semus: "count" };
    const val = (r: Row, k: string): unknown => (k === "TotalHours" ? r.total_hours : k === "InvoiceAmount" ? r.invoice_amount : r.extra?.[k]);
    const out: Record<string, string> = {};
    for (const [k, how] of Object.entries(AGG)) {
      const vs = shown.map((r) => val(r, k)).filter((v) => v !== null && v !== undefined && v !== "");
      // a Sum shows at most 15 significant digits (Access / VBA doubles), never the floating-point tail of the addition; the three
      // money columns are Currency in Access (4 decimals, added exactly), so they are added in ten-thousandths (round 72)
      const exact = k === "InvoiceAmount" || k === "WccCodeProfit" || k === "WccTrackingProfit";
      out[k] = how === "count" ? String(vs.length) : !vs.length ? ""
        : exact ? fx(k, vs.reduce((a: number, v) => a + Math.round(Number(v) * 10000), 0) / 10000)
        : fx(k, Number(vs.reduce((a: number, v) => a + Number(v), 0).toPrecision(15)));
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown]);
  // "Record: X of N" counts every line of the sheet (the blank and job-header lines too), as the Access subform does.
  const recPos = useMemo(() => {
    if (cur?.id !== undefined) { const i = displayRows.findIndex((d) => d.kind === "row" && d.r.tracking_id === cur.id); if (i >= 0) return i + 1; }
    else if (cur?.pid !== undefined) { const i = displayRows.findIndex((d) => d.kind === "header" && d.pid === cur.pid); if (i >= 0) return i + 1; }
    return 1;
  }, [displayRows, cur]);
  const alignCls = (key: string, v: unknown) => {
    const ta = HOLDING_COLS[key]?.ta;
    if (ta === "1") return undefined;
    if (ta === "2") return "wk-center";
    if (ta === "3") return "wk-num";
    return typeof v === "number" ? "wk-num" : undefined;   // General alignment: numbers right
  };

  // Left([txtGrade],1) = "A" -> red font, "B" -> blue font (the name columns' conditional formats)
  const gradeFore = (r: Row) => { const g = (r.grade ?? "").charAt(0); return g === "A" ? "#FF0000" : g === "B" ? "#0000FF" : undefined; };
  const renderCell = (c: ColSpec, r: Row, i: number) => {
    const RATES = "Locked in the Access tracking grid too - rates are edited on the office Bill Rates screens";
    switch (c.key) {
      case "": return <td key={i} className="wk-spacer" />;
      case "Job": return <td key={i} />;
      case "S2ID":   // cboS2ID: editable combo; AfterUpdate stamps + tblEmployeeB + S2 note, then opens frmEmployeeS2NotesEdit
        return (
          <td key={i}>
            {editable ? (
              <select aria-label="S2" value={r.extra?.S2IDNum == null ? "" : String(r.extra.S2IDNum)} disabled={saving === r.tracking_id}
                      onFocus={() => { if (!s2List.length) api.s2List().then(setS2List).catch(() => {}); }}
                      onChange={async (e) => {
                        try {
                          const res = await api.setS2(r.tracking_id, e.target.value ? Number(e.target.value) : null, r.version);
                          load(week, customerId, projectId);
                          await openS2Notes(res.employee_id, res.note_id);
                        } catch (er) { setMsg(describeError(er)); }
                      }}>
                <option value=""> </option>
                {(s2List.length ? s2List : r.extra?.S2IDNum != null ? [{ id: Number(r.extra.S2IDNum), s2: String(r.extra?.S2ID ?? ""), active: "" }] : [])
                  .map((x) => <option key={x.id} value={x.id}>{x.s2}</option>)}
              </select>
            ) : ((r.extra?.S2ID as string) ?? "")}
          </td>
        );
      case "S2NotesHistory":   // txtS2NotesHistory_Click: frmEmployeeS2NotesEdit for the employee
        return <td key={i} style={{ cursor: "pointer" }} title="Click: the employee's S2 notes" onClick={() => openS2Notes(r.employee_id)}>{(r.extra?.S2NotesHistory as string) ?? ""}</td>;
      case "Spare20":
        return (
          <td key={i} className="wk-center" style={{ cursor: "pointer" }} title="Click: the job information pop-up (frmInfo)"
              onClick={async () => { try { const j = await api.jobInfo(r.project_id); if (j.text) setInfoPop({ text: j.text, project_id: r.project_id }); } catch (e) { setMsg(describeError(e)); } }}>
            {(r.extra?.Spare20 as string) ?? ""}
          </td>
        );
      case "PayrollCoOnSiteInitials": return <td key={i} style={{ background: r.row_color ?? undefined }}>{r.payroll_initials}</td>;
      // txtEmFirstName (bold, locked): DblClick opens frmEmployeeDataEntry on the row's employee. Conditional formats in order:
      // grade A + payroll change = red on green, B + change = blue on green, change = black on green, grade A red, grade B blue.
      case "EmFirstName": return <td key={i} className="wk-dbl" style={{ fontWeight: 700, cursor: "default", color: gradeFore(r) ?? (r.extra?.PayrollChangeColor ? "#000000" : undefined),
                                                background: r.extra?.PayrollChangeColor ? "#00FF00" : undefined }}
                                  title="Double-click: open the employee" onDoubleClick={() => { if (r.first && r.employee_id != null) setEde({ id: r.employee_id, ids: sheetRows.map((x) => x.employee_id).filter((x): x is number => x != null) }); }}>{r.first}</td>;
      case "EmMiddle": return <td key={i}>{r.middle}</td>;
      // txtEmLastName (bold, locked): grade A red / B blue; DblClick = OpenEmployeeFaceSheet (the office employee folder file)
      case "EmLastName": return <td key={i} style={{ fontWeight: 700, cursor: "default", color: gradeFore(r) }}
                                  onDoubleClick={() => { if (r.last && r.employee_id != null) void openFaceSheet(r.employee_id); }}>{r.last}</td>;
      case "EmCity": return <td key={i}>{r.city}</td>;
      case "EmMobilePhone": return <td key={i}>{r.cell}</td>;
      case "SiteState": return <td key={i} className="wk-center">{r.wcc_state}</td>;
      case "WCCDesc": return <td key={i}>{(r.extra?.WCCDesc as string) ?? r.wcc}</td>;
      case "E": return <td key={i} className="wk-center">{r.sent_email ? "E" : ""}</td>;
      case "T": return <td key={i} className="wk-center">{r.sent_text ? "T" : ""}</td>;
      case "DV":
        return (
          <td key={i} className="wk-center">
            {editable ? (
              <select aria-label="Directions verified" value={r.dir_verified ? "X" : ""} disabled={saving === r.tracking_id}
                      onChange={(e) => save(r, { DirVerified: e.target.value === "X" })}>
                <option value=""> </option><option value="X">X</option>
              </select>
            ) : (r.dir_verified ? "X" : "")}
          </td>
        );
      case "PayRate": return <td key={i} className="wk-num" title={RATES}>{fx("PayRate", r.pay_rate)}</td>;
      case "BillRate": return <td key={i} className="wk-num" title={RATES}>{fx("BillRate", r.bill_rate)}</td>;
      case "BillRateOT": return <td key={i} className="wk-num" title={RATES}>{fx("BillRateOT", r.bill_rate_ot)}</td>;
      case "TotalHours": return <td key={i} className="wk-num">{fx("TotalHours", r.total_hours)}</td>;
      case "Semus":   // cboSemus: an editable combo, value list X;Y
        return (
          <td key={i} className="wk-center">
            {editable ? (
              <select aria-label="Semus" value={(r.extra?.Semus as string) ?? ""} disabled={saving === r.tracking_id}
                      onChange={(e) => save(r, { Semus: e.target.value || null })}>
                <option value=""> </option><option value="X">X</option><option value="Y">Y</option>
              </select>
            ) : ((r.extra?.Semus as string) ?? "")}
          </td>
        );
      case "RegularHours":
        return (
          <td key={i} className="wk-num" title="Double-click to override Regular Hours (the Access StartRegularHours / RequestValue)"
              onDoubleClick={() => { if (!editable) return; setRegRow(r.tracking_id); setRegVal(String(r.extra?.RegularHours ?? "")); setDlg("regular"); }}>
            {fx("RegularHours", r.extra?.RegularHours)}
          </td>
        );
      case "OvertimeHours": return <td key={i} className="wk-num">{fx("OvertimeHours", r.extra?.OvertimeHours)}</td>;
      case "GradeChange":   // txtGradeChange: Locked; double-click = confirm, RequestValue (8 chars), re-derive Bill Rate
        return (
          <td key={i} className="wk-center" title="Double-click to change the Grade (the Access txtGradeChange_DblClick)"
              onDoubleClick={() => {
                if (!editable) return;
                setAsk({ title: "Change Grade?", text: "Changing the Grade may automatically affect the Bill Rate and related calculated fields.\n\nContinue?",
                  onYes: () => { setGradeRow(r.tracking_id); setGradeVal(String(r.extra?.GradeChange ?? "")); } });
              }}>
            {(r.extra?.GradeChange as string) ?? ""}
          </td>
        );
      case "HLinkTimesheet":
      case "HLinkTimesheetCV": {
        const colorKey = c.key === "HLinkTimesheet" ? "HLinkTimesheetColor" : "HLinkTimesheetColorCV";
        const isCur = cur?.id === r.tracking_id && cur?.field === c.key;
        return (
          <td key={i} className="wk-center" style={{ background: HL_COLORS[String(r.extra?.[colorKey] ?? "")] ?? undefined, outline: isCur ? "2px solid #000" : undefined, outlineOffset: -2, cursor: "pointer" }}
              title="Click to place the cursor here (the color squares and Clear HL act on this field)"
              onClick={() => setCur({ id: r.tracking_id, field: c.key as "HLinkTimesheet" | "HLinkTimesheetCV" })}
              onDoubleClick={async () => {   // the hyperlink: the stored copy of the timesheet file
                if (!r.extra?.[c.key]) return;
                try { const { blob } = await downloadFile(`/api/tracking/timesheet-file/${r.tracking_id}/${c.key}`); window.open(URL.createObjectURL(blob), "_blank"); }
                catch (e) { setMsg(describeError(e)); } }}>
            {(r.extra?.[c.key] as string | undefined) ?? ""}
          </td>
        );
      }
      case "InvoiceAmount": return <td key={i} className="wk-num">{fx("InvoiceAmount", r.invoice_amount)}</td>;
      case "HoursNote": return <NoteCell key={i} r={r} />;
      case "EmployeeNotesHistory":
        return (
          <td key={i}>
            <button type="button" className="wk-dbl wk-linkbtn" onClick={() => setNotesFor(r.employee_id)}
                    title={`${r.notes_count} note${r.notes_count === 1 ? "" : "s"} on file (txtEmployeeNotesHistory_Click: frmEmployeeNotesEdit)`}>Notes</button>
          </td>
        );
      case "PullDownReferralAgency": return <AgencyCell key={i} r={r} />;
      case "ActionSelect":   // txtActionSelect_Click: Null -> "X", "X" -> Null
        return (
          <td key={i} className="wk-center" role="checkbox" aria-checked={actionSel.has(r.tracking_id)} aria-label="Select (X)" style={{ cursor: "pointer" }}
              onClick={() => setActionSel((m0) => { const n = new Set(m0); if (n.has(r.tracking_id)) n.delete(r.tracking_id); else n.add(r.tracking_id); return n; })}>
            {actionSel.has(r.tracking_id) ? "X" : ""}
          </td>
        );
      case "SendAutoText":   // txtSendAutoText_Click: Null -> "X", "X" -> Null
        return (
          <td key={i} className="wk-center" role="checkbox" aria-checked={autoMarks.has(r.tracking_id)} aria-label="Send Auto Text"
              style={{ cursor: "pointer" }}
              onClick={() => setAutoMarks((m0) => { const n = new Set(m0); if (n.has(r.tracking_id)) n.delete(r.tracking_id); else n.add(r.tracking_id); return n; })}>
            {autoMarks.has(r.tracking_id) ? "X" : ""}
          </td>
        );
      case "AssignmentUserName": return <td key={i}>{r.assignment_user}</td>;
      case "AssignmentTimestamp": return <td key={i}>{fx("AssignmentTimestamp", r.assignment_ts)}</td>;
      default:
        if (c.key.endsWith("StatusFlagID")) {
          const day = c.key.slice(0, 3);
          const lk = day.toLowerCase() as keyof Row["day_flags"];
          const val = r.day_flags[lk];
          return (
            <td key={i} className={"wk-center axs-day" + (day === "Sun" ? " axs-sun" : "")}
                title={`${day} S - the day's status flag (tblPullDownStatusFlag), editable like the Access combo`}>
              {editable ? (
                <select aria-label={`${day} status flag`} value={val ?? ""} disabled={saving === r.tracking_id}
                        onChange={(e) => save(r, { [c.key]: e.target.value ? Number(e.target.value) : null })}>
                  <option value=""> </option>
                  {flags.map((f) => <option key={f.id} value={f.id} title={f.desc}>{f.flag}</option>)}
                </select>
              ) : (flags.find((f) => f.id === val)?.flag ?? "")}
            </td>
          );
        }
        if (c.key.endsWith("Hours") && DAYS.some((d) => c.key === `${d}Hours`)) {
          return <HoursCell key={i} r={r} day={c.key.slice(0, 3) as typeof DAYS[number]} />;
        }
        {
          // every other column the mirror now carries arrives in the extra map, keyed by its Access name
          const ev = r.extra?.[c.key];
          if (ev !== undefined && ev !== null) {
            if (HOLDING_COLS[c.key]) return <td key={i} className={alignCls(c.key, ev)}>{fx(c.key, ev)}</td>;
            if (MONEY_KEYS.has(c.key)) return <td key={i} className="wk-num">{money(Number(ev))}</td>;
            return <td key={i} className={String(ev).length <= 3 ? "wk-center" : undefined}>{String(ev)}</td>;
          }
        }
        return <td key={i} className="wk-office" title={OFFICE} />;
    }
  };

  const Btn = ({ label, red, twoline, onClick, title, cls }: { label: string; red?: boolean; twoline?: boolean; onClick?: () => void; title?: string; cls?: string }) => (
    <button type="button" className={"axs-btn" + (red ? " axs-red" : "") + (twoline ? " axs-twoline" : "") + (cls ? ` ${cls}` : "")}
            title={title ?? `${label} - an office function; shown so the screen matches the Access original`}
            onClick={onClick ?? (() => office(label))}
            dangerouslySetInnerHTML={{ __html: label.replace("\n", "<br/>") }} />
  );

  const Dialog = ({ name, title, children, actions, alert }: { name: string; title: string; children: React.ReactNode; actions: React.ReactNode; alert?: boolean }) => (
    dlg === name ? (
      <div className="axs-overlay" onClick={() => setDlg("")}>
        <div className="axs-dialog" onClick={(e) => e.stopPropagation()} role={alert ? "alertdialog" : "dialog"} aria-label={title}>
          <div className="axs-dialogtitle">{title}</div>
          <div className="axs-dialogbody">{children}</div>
          <div className="axs-dialogactions">{actions}</div>
        </div>
      </div>
    ) : null
  );


  /* ---------------- the frmTrackingEdit header controls, bound by their Access names ---------------- */
  // ConcurrentOfficeStaff_Tracking runs on cboCustomerSelectDropDown / txtAssignDate AfterUpdate only (no timer, like Access);
  // Form_Close removes this user's rows
  useEffect(() => {
    let stop = false;
    api.screenPresence(customerId === "" ? undefined : customerId, week)
      .then((r) => { if (!stop) { setOthers(r.others); setOthersVisible(r.visible); setOthersValue(r.value); } }).catch(() => {});
    return () => { stop = true; };
  }, [customerId, week]);
  useEffect(() => {
    const leave = () => { api.screenPresenceLeave().catch(() => {}); };
    window.addEventListener("pagehide", leave);
    return () => { window.removeEventListener("pagehide", leave); leave(); };
  }, []);

  const rowById = (id?: number | null) => (dview?.rows ?? []).find((r) => r.tracking_id === id);
  const BLOCKED = (what: string, needs: string) => () =>
    setMsg(`${what}: this office function needs ${needs}. It is not available on the website yet.`);

  /* AutoText2 (time text 8) for each coloured row in turn: "Send Text?" per employee, its MsgBox, then the next row. */
  const autoText2Queue = async (ids: number[]) => {
    const [id, ...rest] = ids;
    if (id === undefined) { load(week, customerId, projectId); return; }
    const next = () => { void autoText2Queue(rest); };
    try {
      const r = await api.assignedAutoText(id, false);
      if (r.needs_confirm) {
        setAsk({ title: r.title, text: r.prompt ?? "", onNo: next, onYes: async () => {
          try { const r2 = await api.assignedAutoText(id, true); msgNext.current = next; setMsgTitle(r2.title); setMsg(r2.message ?? ""); }
          catch (e) { msgNext.current = next; setMsgTitle(""); setMsg(describeError(e)); }
        } });
        return;
      }
      msgNext.current = next; setMsgTitle(r.title); setMsg(r.message ?? "");
    } catch (e) { msgNext.current = next; setMsgTitle(""); setMsg(describeError(e)); }
  };

  /* SetHLinkTimesheetColor: the ActionSelect ('X') rows, or the cursor row when none is marked; the X marks are
     cleared on the coloured rows; a colour (not Blank) on the HL field then runs AutoText2 for each row. */
  /* cmdHLinkTimesheetBrowse_Click: no current employee row -> nothing; the cursor must be on HL or HL CV; then Access opens a file
     dialog on the office share and stores the path. The website stores the chosen file itself in its protected document store
     (a path on the user's PC would mean nothing to anyone else) and the field holds the file's name. */
  const browseTimesheet = () => {
    const cr = rowById(cur?.id);
    if (!cr) return;
    if (!cur?.field) { setMsgTitle("Browse for Timesheet File"); setMsg("Please place your cursor on the HL or HL CV field that you would like to select a file for."); return; }
    const field = cur.field;
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.docx,.doc";
    inp.onchange = async () => {
      const f = inp.files?.[0]; if (!f) return;
      const buf = new Uint8Array(await f.arrayBuffer());
      let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
      try { await api.timesheetFile({ tracking_id: cr.tracking_id, field, filename: f.name, data_b64: btoa(bin) }); load(week, customerId, projectId); }
      catch (e) { setMsgTitle("cmdHLinkTimesheetBrowse_Click()"); setMsg(describeError(e)); }
    };
    inp.click();
  };
  /* cmdRefreshHL_Click: its two checks, then RefreshCustomerHLAll (against the website's document store) and its message */
  const refreshHyperlinks = async () => {
    if (customerId === "") { setMsgTitle("Refresh of Hyperlinks Failed"); setMsg("Please select an Assigned Customer before clicking Hyperlinks."); return; }
    try { const r = await api.customerHyperlinks(Number(customerId)); setMsgTitle(r.title); setMsg(r.message); if (r.ok) load(week, customerId, projectId); }
    catch (e) { setMsgTitle("cmdRefreshHL_Click()"); setMsg(describeError(e)); }
  };
  const setHLColor = async (name: string) => {
    const cr = rowById(cur?.id);
    if (!cr) return;   // "Exit if we're not actually on an employee tracking record."
    if (!cur?.field) { setMsgTitle("Set Color for Timesheet Link"); setMsg("Please place your cursor on the HL or HL CV field that you would like to select a color for."); return; }
    const marked = sheetRows.filter((r) => actionSel.has(r.tracking_id));
    if (marked.length && !actionSel.has(cr.tracking_id)) {
      setMsgTitle("Set Color for Timesheet Link");
      setMsg("Some records are marked in the Select column, but not the one where the cursor is.\r\n\r\nEither clear the Select column, or put your cursor on a record where Select is marked.");
      return;
    }
    if (!editable) return;
    const rows = marked.length ? marked : [cr];
    const field = cur.field;
    const key = field === "HLinkTimesheet" ? "HLinkTimesheetColor" : "HLinkTimesheetColorCV";
    try {
      for (const r of rows) await api.updateTracking(r.tracking_id, { [key]: name === "Blank" ? null : name, expected_version: r.version });
      if (marked.length) setActionSel(new Set());   // !ActionSelect = Null on each coloured row
      if (field === "HLinkTimesheet" && name !== "Blank") await autoText2Queue(rows.map((r) => r.tracking_id));
      else load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  const clearHL = () => {   // cmdClearHL_Click: the current row's HL or HL CV field only (the colour is kept)
    const r = rowById(cur?.id);
    if (!r) return;
    if (!cur?.field) { setMsgTitle("Clear Hyperlink"); setMsg("Please place your cursor on the HL or HL CV field that you would like to clear."); return; }
    const field = cur.field;
    if (!r.extra?.[field]) return;
    if (!editable) return;
    setAsk({ title: "Clear HL?", text: "This will remove the hyperlink value that you have selected.\r\n\r\nContinue?",
      onYes: async () => {
        try { await api.updateTracking(r.tracking_id, { [field]: null, expected_version: r.version }); load(week, customerId, projectId); }
        catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
      } });
  };

  /* SetPayrollChangeColor("Green"): toggles the payroll-change marker on the cursor row. */
  const payrollChange = () => {
    const r = rowById(cur?.id);
    if (!r) return;   // SetPayrollChangeColor exits on the blank row (txtEmLastName Null)
    if (!editable) return;
    save(r, { PayrollChangeColor: r.extra?.PayrollChangeColor ? null : "Green" });
  };

  /* SetCustColorFlag: UPDATE tblCustomerWeeks.CustColorFlag for the customer's week. */
  const setCustColor = async (flag: string) => {
    if (customerId === "") return;
    try { await api.setCustomerWeek({ customer_id: customerId, week, cust_color_flag: flag, set_color: true }); load(week, customerId, projectId); }
    catch (e) { setMsg(describeError(e)); }
  };

  const pickLauncher = (combo: string, value: string, run: (v: string) => void) => {
    setLaunch((l) => ({ ...l, [combo]: value }));
    if (value) run(value);
    setTimeout(() => setLaunch((l) => ({ ...l, [combo]: "" })), 0);  // Me.cboX = Me.cboX.ItemData(0)
  };
  const opts = (first: string, items: string[]) => [{ value: "", label: first }, ...items.map((v) => ({ value: v, label: v }))];
  /* A menu combo's list from tblPullDownTrackingReports: row 0 is the '<...>' heading (ItemData(0)); the separator rows are
     shown as Access draws them (leading spaces kept). */
  const menuOpts = (combo: keyof NonNullable<typeof menus>, first: string) => {
    const rows = menus?.[combo] ?? [];
    return [{ value: "", label: first }, ...rows.filter((r) => r.item !== first).map((r) => ({ value: r.item === "" ? " " : r.item, label: r.item.replace(/ /g, "\u00a0") }))];
  };
  const menuFn = (combo: keyof NonNullable<typeof menus>, item: string) => menus?.[combo]?.find((r) => r.item === item)?.function ?? "";
  /* Items whose function opens an Access form outside This Week: the website page when that module exists, otherwise the
     form's name (OpenAForm "<form>", Null, "<OpenArgs>"). */
  const OTHER_MODULE: Record<string, string> = {
    frmAccountsReceivableSearch: "/accounts-receivable", frmProjectSearch: "/projects", frmEmployeeDataEntry: "/employees/new",
  };
  /* cboAdmin_AfterUpdate Select Case items: the private functions and the form each one opens */
  const ADMIN_CASES: Record<string, string> = {
    "Accident Report Search": "frmProjectAccidentReportSearch", "Newsletter Search": "frmNewsletterSearch", "Payroll Exclusions": "frmPayrollExclusions",
    "Sick Hours Report - All": "frmSickHoursSearch", "UI Report": "frmUnemploymentRequests", "Vacation Hours Report": "frmVacationHoursSearch",
    "Weekly Customer Margin Report": "frmWeeklyCustomerMarginReportSearch",
  };
  /* Menu entries that open frmAssignedEmployeeSearch in a mode the website has built (OpenArgs = the mode), and those it cannot build yet and why. */
  const AES_MENU: Record<string, AesMode> = { "Employee Licenses": "Employee Licenses", "Email Addresses": "Email Addresses", "Smart Phone": "Smart Phone", "Face Meeting": "Face Meeting",
    OSHA: "OSHA", Attendance: "Attendance", "Deleted Employees": "Deleted Employees Tracking" };
  const AES_BLOCKED: Record<string, string> = {
    "Health Ins": "'Health Ins' lists employees' health-insurance records (qryAssignedEmployeeSearchHolding_AppendHealthIns reads tblPullDownHealthInsurance and the employee insurance records). Health information is excluded from the website, so this list is not available here; only the Health Ins alarm count is shown.",
    "ID Drivers License": "'ID Drivers License' reads the employee identity-document columns (tblEmployee ID1/ID2/ID3 TitleID and ExpDate). They are not approved for the website, so this list is not available here.",
    "Interview Questions": "'Interview Questions' reads tblEmployee.InterviewQuestions and InterviewQuestionsNotes. They are not approved for the website, so this list is not available here.",
    "Resume or Work History": "'Resume or Work History' reads tblEmployee.ResumeOrWorkHistory and ResumeOrWorkHistoryNotes. They are not approved for the website, so this list is not available here.",
  };
  const runMenuFunction = (title: string, item: string, fn: string) => {
    if (/OpenAForm\(\s*"frmMultipleJobsPerEmployeeSearch"/.test(fn)) { setMjb({ date: week }); return; }
    if (/OpenAForm\(\s*"frmProjectSearch"\s*,\s*Null\s*,\s*"Current Jobs Tracking"/.test(fn)) { setVws({ kind: "Current Jobs" }); return; }
    const pm = fn.match(/OpenAForm\(\s*"frmProjectSearch"\s*,\s*Null\s*,\s*"(All Jobs|OCIP Jobs|Rate Jobs|Shift Differential Jobs|Job Employees)"/);   // the other OpenArgs of frmProjectSearch (no entry of the exported menu opens them)
    if (pm) { setVws({ kind: pm[1] as ViewKind }); return; }
    if (/OpenAForm\(\s*"frmFullTimeEmployeesByMonthSearch"/.test(fn)) { setVws({ kind: "Full-Time Employees by Month" }); return; }
    if (/OpenAForm\(\s*"frmYearlyRevenueSearch"/.test(fn)) { setVws({ kind: "Yearly Revenue" }); return; }
    if (/OpenAForm\(\s*"frmEmployeeReviewSearch"/.test(fn)) { setVws({ kind: "Employee Review Search" }); return; }
    if (/OpenAForm\(\s*"frmEmployeeHoursByWeekSearch"/.test(fn)) { setHrp({ kind: "Employee Hours By Week Report" }); return; }
    if (/OpenAForm\(\s*"frmEmployeeHoursByMonthSearch"/.test(fn)) { setHrp({ kind: "Employee Hours By Month Report" }); return; }
    if (/OpenAForm\(\s*"frmInvoicesByWeekSearch"/.test(fn)) { setRps({ kind: "Invoices by Week Report" }); return; }
    if (/OpenAForm\(\s*"frmMarginByWeekSearch"/.test(fn)) { setRps({ kind: "Margin by Week Report" }); return; }
    if (/OpenAForm\(\s*"frmCheckWeeklyRatesSearch"/.test(fn)) { setWks({ kind: "Check Weekly Rates", date: week }); return; }
    if (/OpenAForm\(\s*"frmActiveCustomersSearch"/.test(fn)) { setWks({ kind: "Active Customers", date: week }); return; }
    if (/OpenAForm\(\s*"frmWCCOnSiteSearch"/.test(fn)) { setWks({ kind: "WCC On Site", date: week }); return; }
    if (/OpenAForm\(\s*"frmSickHoursSearch"/.test(fn)) { setHrs({ kind: "Sick Hours Report - All", date: week }); return; }
    if (/OpenAForm\(\s*"frmVacationHoursSearch"/.test(fn)) { setHrs({ kind: "Vacation Hours Report - All", date: week }); return; }
    if (/OpenAForm\(\s*"frmIAndTSearch"[^)]*"Invoice Search"/.test(fn)) { setHrs({ kind: "Invoice Search", date: week }); return; }
    if (/OpenAForm\(\s*"frmIAndTSearch"[^)]*"Tracking Search"/.test(fn)) { setHrs({ kind: "Tracking Search", date: week }); return; }
    if (AES_MENU[item] && /frmAssignedEmployeeSearch/.test(fn)) { openAes(AES_MENU[item]); return; }
    if (AES_BLOCKED[item] && /frmAssignedEmployeeSearch/.test(fn)) { setMsgTitle(title); setMsg(AES_BLOCKED[item]); return; }
    if (/^\s*-*\s*$/.test(item) || fn.trim() === "-") return;            // separator rows
    const f = fn.match(/OpenAForm\(\s*"([^"]+)"/);
    if (f && OTHER_MODULE[f[1]]) { router.push(OTHER_MODULE[f[1]]); return; }
    setMsgTitle(title);
    setMsg(f ? `'${item}' opens the Access form ${f[1]}, which belongs to another module that is not on the website yet.`
             : `There was a problem running the '${item}' option.`);
  };

  const certTitle = (label: string, items: { name: string; date?: string | null }[]) =>
    items.length ? `${label}: ${items.map((i) => i.name + (i.date ? ` (${i.date})` : "")).join(", ")}` : `${label}: none for week ending ${data?.week_ending ?? week}`;
  const indicator = (on: boolean) => (on ? { fg: "#ff0000", fw: 700 } : { fg: "#000000", fw: 400 });

  /* Format "General Date" with a time: m/d/yyyy h:nn:ss AM/PM (a midnight value shows the date only, like Access). */
  const generalDateTime = (v?: string | null) => {
    if (!v) return "";
    const m0 = String(v).match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}):(\d{2}))?/);
    if (!m0) return String(v);
    const [, y, mo, d, hh, mi, ss] = m0;
    const date = `${+mo}/${+d}/${y}`;
    if (!hh || (hh === "00" && mi === "00" && ss === "00")) return date;
    const h = +hh % 12 === 0 ? 12 : +hh % 12;
    return `${date} ${h}:${mi}:${ss} ${+hh < 12 ? "AM" : "PM"}`;
  };
  const setReadyToInvoice = async (ready: boolean) => {   // chkReadyToInvoice BeforeUpdate / AfterUpdate
    try {
      const r = await api.customerWeekReady({ week, customer_id: Number(customerId), ready, project_id: projectId === "" ? null : Number(projectId) });
      if (!r.ok) { setMsgTitle(r.title ?? ""); setMsg(r.message ?? ""); return; }   // Me.chkReadyToInvoice.Undo
      load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); }
  };
  const generalDate = (v?: string | null) => {   // an unformatted Access date box: General Date m/d/yyyy
    if (!v) return "";
    const [y, mo, dd] = String(v).slice(0, 10).split("-").map(Number);
    return y ? `${mo}/${dd}/${y}` : String(v);
  };
  const moveNavCustomer = (step: number) => {   // SetCustomerID("Prev" / "Next"): no move when not found or at the ends
    const k = assigned.findIndex((c) => c.CustomerID === navCustId);
    if (k < 0) return;
    const n = k + step;
    if (n < 0 || n >= assigned.length) return;
    setNavCustId(assigned[n].CustomerID);
  };
  const custDocBtn = (kind: string, label: string, hl: string) => ({
    [hl]: { value: custDocs.has(kind) ? "#" : "", fg: "#2998e3", title: custDocs.has(kind) ? `${label} on file` : `No ${label} uploaded for this customer` },
  });

  const sendHrsAutoText = async (confirm: boolean) => {   // frmTrackingEdit cmdHrsAutoText_Click
    if (customerId === "") return;
    try {
      const r = await api.thisWeekHrsAutoText({ customer_id: Number(customerId), tracking_ids: [...autoMarks], confirm });
      if (r.needs_confirm) { setAsk({ title: r.title, text: r.prompt ?? "", onYes: () => sendHrsAutoText(true) }); return; }
      if (r.title === "Hours/Timesheet Text 4") { setAutoMarks(new Set(r.keep ?? [])); load(week, customerId, projectId); }
      setMsgTitle(r.title); setMsg(r.message ?? "");
    } catch (e) { setMsg(describeError(e)); }
  };

  const sendTimeText = async (confirm: boolean) => {   // frmTrackingEdit cmdTimeText_Click
    if (customerId === "") return;
    try {
      const r = await api.thisWeekTimeText({ customer_id: Number(customerId), tracking_ids: sheetRows.filter((x) => actionSel.has(x.tracking_id)).map((x) => x.tracking_id),
                                             time_text_id: timeTextId === "" ? null : Number(timeTextId), confirm });
      if (r.needs_confirm) { setAsk({ title: r.title, text: r.prompt ?? "", onYes: () => sendTimeText(true) }); return; }
      if ((r.sent ?? 0) > 0 || r.title.startsWith("Hours/Timesheet Text ") && !r.title.endsWith("Failed")) {
        setTimeTextId("");   // Me.cboTimeText = Null, then the sheet is saved and refreshed
        load(week, customerId, projectId);
      }
      setMsgTitle(r.title); setMsg(r.message ?? "");
    } catch (e) { setMsg(describeError(e)); }
  };

  const salesmenGrid = (
    <div className="axh-subform">
      <table className="axh-mini"><thead><tr><th style={{ width: 147 }}>Salesman</th><th style={{ width: 66 }}>Select</th></tr></thead>
        <tbody>{salesmen.map((sm) => (
          <tr key={sm.id}><td>{sm.name}</td>
            <td className="wk-center" role="checkbox" aria-checked={pickSalesmen.has(sm.id)} aria-label={`Select salesman ${sm.id}`} style={{ cursor: "pointer" }}
                onClick={() => setPickSalesmen((x) => { const n = new Set(x); if (n.has(sm.id)) n.delete(sm.id); else n.add(sm.id); return n; })}>
              {pickSalesmen.has(sm.id) ? "X" : ""}</td></tr>))}</tbody></table>
    </div>
  );
  const contactsGrid = (selectable: boolean) => (
    <div className="axh-subform">
      {customerId === "" || !custDetail?.contacts?.length ? null : (
        <table className="axh-mini">
          <thead><tr><th style={{ width: 110 }}>Cust Contact</th><th style={{ width: 97 }}>Title</th><th style={{ width: 217 }}>Email</th><th style={{ width: 86 }}>Notes</th>{selectable && <th style={{ width: 66 }}>Select</th>}</tr></thead>
          <tbody>
            {custDetail.contacts.map((c, i) => (
              <tr key={i}>
                <td>{`${c.CustomerContactFName ?? ""} ${c.CustomerContactLName ?? ""}`.trim()}</td>
                <td>{(c as { title_name?: string | null }).title_name ?? ""}</td>
                <td>{c.CustomerContactEmail}</td>
                <td onDoubleClick={() => { setMsgTitle("Notes"); setMsg((c as { CustomerContactNotes?: string | null }).CustomerContactNotes ?? ""); }}
                    style={{ overflow: "hidden" }}>{(c as { CustomerContactNotes?: string | null }).CustomerContactNotes ?? ""}</td>
                {selectable && (
                  <td className="wk-center" role="checkbox" aria-checked={pickContacts.has(i)} aria-label={`Select contact ${i + 1}`} style={{ cursor: "pointer" }}
                      onClick={() => setPickContacts((x) => { const n = new Set(x); if (n.has(i)) n.delete(i); else n.add(i); return n; })}>
                    {pickContacts.has(i) ? "X" : ""}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );

  const selectAllRows = () => setSelected(new Set(shown.map((r) => r.tracking_id)));
  // cmdSelect / cmdSelectTrackingExport / cmdSelectEmployeesSchedule / cmdSelectVHours: cboViewName = "Select Employee" +
  // cboViewName_AfterUpdate (UpdateColumn "ActionSelect", Null + RestoreDatasheetColumnInfo)
  const goSelectView = () => { setActionSel(new Set()); setDsDraft("Select Employee"); setDsView("Select Employee"); };
  useEffect(() => {   // tabMain_Change
    setShowSelectAll(false);
    // Case 7 / 8 / 9: cboViewName = mstrcDefaultView ("01 Tracking") + cboViewName_AfterUpdate
    if (tab === "Schedule/Timesheet" || tab === "Verify Hours" || tab === "Invoice") { setDsDraft("01 Tracking"); setDsView("01 Tracking"); }
    if (tab === "Schedule/Timesheet") { setShowRates(false); setShowCell(false); setShowHoursTS(false); setWhoGroup("customers"); setPickContacts(new Set()); setPickSalesmen(new Set()); }
    if (tab === "Verify Hours" || tab === "Invoice") setPickContacts(new Set());
    if (tab === "Salesmen") setPickSalesmen(new Set());
  }, [tab]);
  useEffect(() => { if ((tab === "Salesmen" || whoGroup === "salesmen") && !salesmen.length) api.trackingSalesmen().then(setSalesmen).catch(() => {}); }, [tab, whoGroup, salesmen.length]);
  const openS2Notes = async (employee_id: number, cur?: number) => {
    try { setS2Win({ employee_id, notes: await api.s2Notes(employee_id), sel: new Set(), cur }); } catch (e) { setMsg(describeError(e)); }
  };
  // entering the Referral Agencies tab refills tblTrackingEditReferralAgencies (DELETE + qryTrackingEditReferralAgencies_Append)
  useEffect(() => { if (tab === "Referral Agencies") { setPickAgencies(new Set()); api.referralAgencies().then(setAgencies).catch(() => setAgencies([])); } }, [tab]);
  useEffect(() => { if (whoGroup === "salesmen" && !salesmen.length) api.trackingSalesmen().then(setSalesmen).catch(() => {}); }, [whoGroup, salesmen.length]);

  // chkTotalByJobInvoice / chkSendTimesheetsWithInvoice load from the customer record (Me.chk... = !TotalByJobInvoice)
  useEffect(() => {
    setInvByJob(!!data?.customer_info?.total_by_job_invoice);
    setInvSendTs(!!data?.customer_info?.send_timesheets_with_invoice);
  }, [data?.customer_info?.total_by_job_invoice, data?.customer_info?.send_timesheets_with_invoice, customerId]);

  /** DoCmd.OpenReport ... acViewPreview: the report rendered from the office layout, in a new window. */
  const openReport = async (name: string, params: Record<string, string | number | boolean | undefined>) => {
    const q = new URLSearchParams({ week, customer_id: String(customerId) });
    for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "" && v !== false) q.set(k, String(v));
    try {
      const { blob } = await downloadFile(`/api/tracking/report/${name}?${q.toString()}`);
      const url = URL.createObjectURL(new Blob([await blob.text()], { type: "text/html" }));
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 120_000);
    } catch (e) { setMsg(describeError(e)); }
  };

  const viewInvoice = () => {   // cmdViewInvoice_Click
    if (customerId === "") { setMsg("Please select an Assigned Customer and Date before trying to view the Invoice."); return; }
    const go = () => openReport("invoice", { total_by_job: invByJob });
    if (!dview?.customer_week?.ready_to_invoice) {
      setAsk({ title: "View Invoice?", text: "The invoice has not been flagged as Ready to Invoice.  Continue?", onYes: go });
      return;
    }
    go();
  };

  const viewSchedule = () => {  // cmdViewSchedule_Click
    if (customerId === "") { setMsg("Please select an Assigned Customer and Date before trying to view the Manpower Schedule report."); return; }
    if (!shown.some((r) => !r.extra?.Placeholder)) { setMsg("All of the assignments are for placeholders, or there are no assignments.  Cannot continue."); return; }
    openReport("schedule", { show_rates: showRates, show_cell: showCell, notes: schedNotes });
  };

  /** frmDateAndTime: last-used (or default = date + 4 days, time ID 8/13) date and time, OK remembers them. */
  const askDateTime = async (kind: "verify" | "invoice", onOk: (d: string, t: string) => void) => {
    try {
      const d = await api.dateTime(kind, week);
      setDat({ title: d.title, times: d.times, date: d.last_date ?? d.default_date, time_id: d.last_time_id ?? d.default_time_id,
               default_date: d.default_date, default_time_id: d.default_time_id, onOk });
    } catch (e) { setMsg(describeError(e)); }
  };

  const viewVHours = () => {   // cmdViewVHours_Click: TrackingID Is Not Null AND ActionSelect='X'
    if (customerId === "") { setMsgTitle("View V Hours Failed"); setMsg("Please select an Assigned Customer and Date before trying to view the Verify Hours report."); return; }
    const ids = sheetRows.filter((x) => actionSel.has(x.tracking_id)).map((x) => x.tracking_id);
    if (!ids.length) { setMsgTitle("View V Hours Failed"); setMsg("Please select some employees before trying to view the Verify Hours report."); return; }
    askDateTime("verify", (d, t) => openReport("verify", { ids: ids.join(","), due_date: d, due_time: t, notes: verifyDue }));
  };

  const openHistoryUpdate = async () => {   // cmdHistoryUpdate_Click -> frmHistoryUpdate (acDialog)
    const r = rowById(cur?.id);
    if (!r) return;   // "Exit if we're not actually on an employee tracking record."
    try {
      const h = await api.historyUpdate(r.tracking_id);
      const v: Record<string, string> = {};
      for (const k of ["WCC", "WCCDesc", "Grade", "GradeChange", "WccTracking", "WccCode", "PayRate", "OTPayRate", "BillRate", "BillRateOT",
        "CoExpHealthInsPerHr", "CoExpTravelPerHr", "CoExpSchoolingPerHr", "CoExpToolsPerHr", "CoExpSpare1PerHr", "CoExpSpare2PerHr",
        "CoExpParkingPerHr", "AgencyReferralRatePerHr", "EmployeeReferralRatePerHr"]) v[k] = h[k] === null || h[k] === undefined ? "" : String(h[k]);
      setHist(h); setHistVals(v);
    } catch (e) { setMsg(describeError(e)); }
  };

  const histNum = (k: string) => (histVals[k]?.trim() === "" ? null : Number(histVals[k]));
  const saveHistoryUpdate = async () => {   // frmHistoryUpdate.SaveData + the record save / DoCalculations
    if (!hist) return;
    const body: Record<string, unknown> = { expected_version: hist.version, WCC: histVals.WCC || null, WCCDesc: histVals.WCCDesc || null,
      Grade: histVals.Grade || null, GradeChange: histVals.GradeChange || null };
    for (const k of ["PayRate", "OTPayRate", "BillRate", "BillRateOT", "CoExpHealthInsPerHr", "CoExpTravelPerHr", "CoExpSchoolingPerHr",
      "CoExpToolsPerHr", "CoExpSpare1PerHr", "CoExpSpare2PerHr", "CoExpParkingPerHr", "AgencyReferralRatePerHr", "EmployeeReferralRatePerHr"]) body[k] = histNum(k);
    const pct = (k: string) => { const n = histNum(k); return n === null ? null : 1 + n / 100; };   // !txtWccCode = 1 + (Me.txtWccCode / 100)
    body.WccCode = pct("WccCode");
    body.WccTracking = pct("WccTracking");
    try { await api.updateTracking(Number(hist.tracking_id), body); setHist(null); load(week, customerId, projectId); }
    catch (e) { setMsg(describeError(e)); }
  };

  const histGradeChange = (g: string) => {   // frmHistoryUpdate.txtGradeChange_AfterUpdate
    if (!hist) return;
    const vals: Record<string, string> = { ...histVals, GradeChange: g };
    let bill: number | null = null;
    if (g.length === 2 && g[0] === "X") {
      const mult = hist.multipliers?.[g];
      if (mult === null || mult === undefined) { setMsg(`The Bill Rate cannot be calculated because there is no rate specified for '${g}'.`); }
      else bill = mult * Number(histVals.PayRate || 0);
    } else bill = hist.bill_rates?.[g] ?? null;
    if (bill !== null) vals.BillRate = String(+bill.toFixed(4));
    const ot = hist.CustomerWeekBillRateOTMultiplier as number | null;
    vals.BillRateOT = bill !== null && ot !== null && ot !== undefined ? String(+(bill * ot).toFixed(4)) : "";
    setHistVals(vals);
  };

  const histWcc = async (w: string) => {   // frmHistoryUpdate.cboWCC_AfterUpdate
    const vals: Record<string, string> = { ...histVals, WCC: w };
    try {
      const r = await api.wccRates(w, hist?.SiteStateID as number | null, hist?.CustomerWeekContractWith_PayrollCoID as number | null);
      vals.WCCDesc = r.desc ?? ""; vals.WccTracking = r.tracking === null ? "" : String(r.tracking); vals.WccCode = r.code === null ? "" : String(r.code);
    } catch (e) { setMsg(describeError(e)); }
    setHistVals(vals);
  };

  /* basMcLabor.PassCode(title): InputBox "Enter the pass code:" ("Requires Pass Code"); a wrong code shows "The pass code
     entered was not correct." titled with the caller's title, then the caller's own failure MsgBox. */
  const askPassCode = (failTitle: string, failPrompt: string, promptTitle: string, onOk: () => void) => {
    setPassCode("");
    setPassAsk({ title: "Requires Pass Code", failTitle, run: async (code: string) => {
      try { await api.checkPassCode(code); onOk(); }
      catch (e) {
        msgNext.current = () => { setMsgTitle(promptTitle); setMsg(failPrompt); };
        setMsgTitle(failTitle); setMsg(describeError(e));
      }
    } });
  };

  /* cmdViewDirections / cmdPrintDirections: rptJobDirections WHERE EmployeeID = n for the chosen job. View: the first X row
     (holding order), else the first sheet row with a name. Print: every X employee (by first / last name), else the first
     sheet employee; "There are no employees assigned to this Job." when the sheet is empty. */
  const openDirections = async (print: boolean) => {
    const title = print ? "Print Directions Failed" : "View Directions Failed";
    if (customerId === "" || projectId === "") {
      setMsgTitle(title); setMsg(`Please select an Assigned Customer and Assigned Job before trying to ${print ? "print" : "view"} the Directions report.`); return;
    }
    const marked = sheetRows.filter((r) => actionSel.has(r.tracking_id));
    let ids: number[];
    if (marked.length) {
      const ordered = print ? [...marked].sort((a, b) => `${a.first ?? ""}\u0000${a.last ?? ""}`.localeCompare(`${b.first ?? ""}\u0000${b.last ?? ""}`)) : marked;
      ids = print ? ordered.map((r) => r.employee_id) : [ordered[0].employee_id];
    } else {
      const firstNamed = sheetRows.find((r) => r.first);
      if (!firstNamed) { if (print) { setMsgTitle("Email Directions Failed"); setMsg("There are no employees assigned to this Job."); } return; }
      ids = [firstNamed.employee_id];
    }
    try {
      const { blob } = await downloadFile(`/api/tracking/directions?project_id=${projectId}&week=${week}&employee_ids=${ids.join(",")}`);
      const w = window.open(URL.createObjectURL(blob), "_blank");
      if (!w) { setMsg("The browser blocked the report window - allow pop-ups for this site."); return; }
      if (print) w.addEventListener("load", () => w.print());   // acViewNormal: straight to the printer
    } catch (e) { setMsgTitle(title); setMsg(describeError(e)); }
  };

  const runRefresh = (b: { scope: "all" | "job" | "employee"; project_id?: number; tracking_id?: number }, title: string) => {
    if (!editable) { setMsg("This week is locked or the site is search-only: Refresh is not available."); return; }
    setPassCode("");
    setPassAsk({ title: "Requires Pass Code", failTitle: `${title} Failed`, run: async (code: string) => {   // InputBox("Enter the pass code:")
      try {
        await api.refreshTracking({ ...b, week, customer_id: Number(customerId), pass_code: code });
        load(week, customerId, projectId); setMsgTitle(title); setMsg("The data was refreshed.");
      } catch (e) { setMsgTitle(`${title} Failed`); setMsg(describeError(e)); }
    } });
  };

  const updateUnassigned = async () => {   // cmdUpdateUnassignedToAvailable_Click
    try {
      const { count } = await api.unassignedPreview();
      if (count === 0) { setMsg("There are no employees that need a status change."); return; }
      setAsk({ title: "Update Unassigned to Available",
        text: `There are ${count} employees that have a status of Assigned, but are not assigned in Tracking for the current week.\n\nChange their status to Available?`,
        onYes: async () => { try { await api.unassignedApply(); setMsg("The employees' status was successfully changed to Available."); } catch (e) { setMsg(describeError(e)); } },
        onNo: () => setMsg("The employees' status was NOT updated.") });
    } catch (e) { setMsg(describeError(e)); }
  };
  const cw = dview?.customer_week ?? null;
  const NO_MIRROR = "office tables that are not in the approved website mirror";

  const binds: Binds = {
    // ---- nav bar: gray until a customer is chosen, then the Contract With payroll company's color
    shpNavBar: { bg: customerId !== "" && info?.band_color ? info.band_color : "#d9d9d9" },
    cboSearch: {
      selected: launch.cboSearch ?? "",
      options: menuOpts("cboSearch", "<Search>"),
      // cboSearch_AfterUpdate: '<Search>' and the spacer rows (Left(item, 2) = "  ") do nothing; the Select Case items, else
      // Eval(PullDownTrackingReportFunction)
      onSelect: (v) => pickLauncher("cboSearch", v, (x) => {
        if (x.startsWith("  ")) return;
        if (x === "Employees in Tracking") { setEmpMenu({ focusCell: false }); return; }
        const to = ({ "All Contacts Search": "/search", "Customer Search": "/customers", "[Main] Employee Search 3": "/employees/search",
          "[Main] Employee Search 3 NEW": "/employees/search" } as Record<string, string>)[x];
        if (x === "Invoice Search") { setHrs({ kind: "Invoice Search", date: week }); return; }   // InvoiceSearch(): OpenAForm("frmIAndTSearch", Null, "Invoice Search")
        if (to) router.push(to); else runMenuFunction("Search", x, menuFn("cboSearch", x));
      }),
    },
    cboAdmin: {
      selected: launch.cboAdmin ?? "",
      options: menuOpts("cboAdmin", "<Admin>"),
      // cboAdmin_AfterUpdate: "Compare Tracking Weeks" = FillCompareCompanyTrackingWeeks + RunReport; the other items need office tables
      onSelect: (v) => pickLauncher("cboAdmin", v, (x) => x === "Compare Tracking Weeks" ? (async () => {
        try {
          const { blob } = await downloadFile(`/api/tracking/compare-weeks?week=${week}`);
          if (!window.open(URL.createObjectURL(blob), "_blank")) setMsg("The browser blocked the report window - allow pop-ups for this site.");
        } catch { setMsgTitle("Admin"); setMsg("There was a problem running the 'Compare Tracking Weeks' option."); }
      })() : runMenuFunction("Admin", x, ADMIN_CASES[x] ? `OpenAForm("${ADMIN_CASES[x]}")` : menuFn("cboAdmin", x))),
    },
    cboReports: {
      selected: launch.cboReports ?? "",
      options: menuOpts("cboReports", "<Reports>"),
      onSelect: (v) => pickLauncher("cboReports", v, (x) => {
        if (x === "Job Orders Report") { setDlg("report"); return; }
        const own = ({ NOC: "frmNoticeOfContractSearch", NOI: "frmNoticeOfIdentificationSearch", "Report Menu": "frmReports",
          "Seamus Lien Summary": "rptSeamusLienSummaryReport", "Seamus NOI Report": "frmNoticeOfIdentificationSearch" } as Record<string, string>)[x];
        runMenuFunction("Reports", x, own ? `OpenAForm("${own}")` : menuFn("cboReports", x));
      }),
    },
    cboJobApplication: {
      selected: launch.cboJobApplication ?? "",
      options: menuOpts("cboJobApplication", "<Job Application>"),
      // cboJobApplication_AfterUpdate: every item is Case Else = Eval(PullDownTrackingReportFunction)
      onSelect: (v) => pickLauncher("cboJobApplication", v, (x) => runMenuFunction("Job Application", x, menuFn("cboJobApplication", x))),
    },
    cboReports2: {
      selected: launch.cboReports2 ?? "",
      options: menuOpts("cboReports2", "<Reports 2>"),
      // AvailableManpower(): PassCode("Cannot open Available Manpower") -> frmAvailableManpowerSearch;
      // JobOrders(): PassCode("Cannot open Job Orders") -> frmProjectSearch "Job Search". A wrong code: its MsgBox, then
      // "There was a problem running the '<item>' option." (Reports 2).
      // cboReports2_Click Case Else: Eval(PullDownTrackingReportFunction), failure MsgBox title "Reports"
      onSelect: (v) => pickLauncher("cboReports2", v, (x) => x === "Job Orders" || x === "Available Manpower"
        ? askPassCode(`Cannot open ${x}`, `There was a problem running the '${x}' option.`, "Reports 2",
            () => router.push(x === "Job Orders" ? "/projects" : "/employees/search"))
        : runMenuFunction("Reports", x, menuFn("cboReports2", x))),
    },
    // Form_Load: DCount("EmployeeID", "qryEmployeeHealthInsuranceAlarm") = 0 -> black / 400, else red / 700. On the office data the
    // website knows only the COUNT the office export sends (no health record); null = not sent yet -> the no-alarm state.
    lblHealthIns: { ...indicator(data?.health_ins_alarm === true),
                    title: data?.health_ins_alarm == null ? "Health Ins alarm: the office has not sent its alarm count yet" : undefined },
    lblAccRef: { ...indicator(true), title: "Bonus Exp: EmployeeBonusExpenseAlarm() returns True in both branches in the office file, so Access always shows this red - mirrored exactly" },
    cmdJobAppProblems: { ...indicator(jappRows.length > 0), onClick: () => openAes("Job App Problems") },
    lblMissingWC: { ...indicator(!!data?.contract_problems?.missing_wc) },   // ShowContractProblems (payroll company 4)
    lblExpiredWC: { ...indicator(!!data?.contract_problems?.expired_wc) },
    cmdContractReport: { ...indicator(!!data?.contract_problems?.missing_contract), onClick: () => setCrs((c) => c ? { ...c, visible: true } : { week, visible: true }) },
    lblMissingGL: { ...indicator(!!data?.contract_problems?.missing_gl) },
    lblExpiredGL: { ...indicator(!!data?.contract_problems?.expired_gl) },
    cmdOfficeStaffNotes: { onClick: BLOCKED("Office Staff Notes", "frmOfficeStaffNotes / tblOfficeStaffNotes") },
    cmdNewJobApp: { onClick: () => setRecWin({ kind: "newjobapp" }) },   // OpenAForm "frmEmployeeDataEntry", Null, "New": over This Week
    // SetStateID Null, SetAddressStateType 2, SetPayrollCoOnSiteID Null, Start = End = txtAssignDate; OpenAForm "frmWCCPayrollReportByCustomerSearch"
    cmdWCCPayrollSalesReportByCustomer: { onClick: () => setWpr({ week }) },
    cmdShortcuts: { onClick: BLOCKED("Shortcuts", "the office shortcuts form") },
    cmdHelp: { onClick: BLOCKED("Help", "the office help topics") },

    // ---- left block
    txtAssignDate: { input: { value: dateDraft ?? `${+week.slice(5, 7)}/${+week.slice(8, 10)}/${week.slice(0, 4)}`, onChange: setDateDraft,
      onCommit: () => {
        if (dateDraft === null) return;
        const m = dateDraft.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{2}|\d{4})$/);
        setDateDraft(null);
        if (!m) { if (dateDraft.trim()) setMsg("The value you entered isn't valid for this field."); return; }
        const y = m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3]);
        const dt = new Date(y, Number(m[1]) - 1, Number(m[2]));
        if (dt.getMonth() !== Number(m[1]) - 1 || dt.getDate() !== Number(m[2])) { setMsg("The value you entered isn't valid for this field."); return; }
        onDate(`${y}-${m[1].padStart(2, "0")}-${m[2].padStart(2, "0")}`);
      },
      // txtAssignDate_KeyDown: every key is refused - MsgBox "Please select a date from the date picker.", "Use Date Picker"; KeyCode = 0
      onKey: () => { setMsgTitle("Use Date Picker"); setMsg("Please select a date from the date picker."); return true; } } },
    txtAssignWeek: { value: accessWeekNumber(week) },
    // round 71: the three tab-page boxes are transparent in Access (BackStyle = 0); the header divider Line23 is BorderWidth 2 pt
    Box212: { bg: "transparent" }, Box221: { bg: "transparent" }, Box473: { bg: "transparent" },
    Line23: { fg: "#242732", bw: 3 },
    cmdEmplQuickSearch: { onClick: () => setQuickSearch(true) },   // =OpenAForm("frmEmployeeQuickSearch","","Employee Quick Search",False)
    cboCustomerSelectDropDown: {
      selected: customerId === "" ? "" : String(customerId),
      options: [{ value: "", label: "" }, ...customers.map((c) => ({ value: String(c.CustomerID), label: c.name }))],
      // RowSource tblTrackingEditCustomerSelectDropDown: CustomerID (hidden), Customer, Payroll Company, Status;
      // ColumnWidths 0;4320;3240;1440 twips, ListWidth 9360
      listCols: { widths: [288, 216, 96], listWidth: 624,
                  rows: customers.map((c) => ({ value: String(c.CustomerID), cells: [c.name, c.payroll_co ?? "", c.status ?? ""] })) },
      onSelect: (v) => { setProjectId(""); setCustomerId(v ? Number(v) : ""); },
    },
    cmdAssignedCustomer: { hidden: locked, onClick: () => { if (customerId !== "") setRecWin({ kind: "customer", id: Number(customerId) }); } },   // OpenAForm "frmCustomerDataEntry" over This Week
    cmdResetCustomerSelectDropDown: { onClick: () => { setHeldInfo(data?.customer_info ?? heldInfo); setResetEmpty(true); setCustomerId(""); setProjectId(""); } },
    cboProjectSelectDropDown: {
      selected: projectId === "" ? "" : String(projectId), disabled: customerId === "",
      options: [{ value: "", label: "" }, ...(data?.projects ?? []).map((p) => ({ value: String(p.ProjectID), label: p.SiteName }))],
      onSelect: (v) => setProjectId(v ? Number(v) : ""),
    },
    cmdAssignedJob: { onClick: () => { if (projectId !== "") setRecWin({ kind: "project", id: Number(projectId) }); } },   // frmProjectDataEntry over This Week
    cmdOnSite: { onClick: () => setEos({ week, visible: true }) },   // SetPayrollCoOnSiteID 1, Start = End = txtAssignDate, OpenAForm
    lblAssignment: { hidden: locked },
    cmdNewAssignment: { hidden: locked, onClick: openNew },
    cmdEndAssignment: { hidden: locked, onClick: () => { if (needSelection("ending an assignment")) { setEndDay("Fri"); setDlg("end"); } } },
    cmdTransferEmployee: { hidden: locked, onClick: () => {   // cmdTransferEmployee_Click
      if (customerId === "") { setMsg("Please select an Assigned Customer and Date before trying to manage assignments."); return; }
      if (!canEdit) { setMsg("This site is search-only: transferring an employee happens in the office."); return; }   // Round 66: gated like New / End / Delete (the request would only get the 423)
      setXfer(true);
    } },
    cmdTSheetsHL: { onClick: () => openAes("T Sheets HL Tracking") },   // OpenAForm "frmAssignedEmployeeSearch", Null, "T Sheets HL Tracking"
    cmdViewInvoiceTracking: { onClick: viewInvoice },
    cmdCellNumberSearch: { onClick: () => setEmpMenu({ focusCell: true }) },   // EmployeesInTracking + txtSearchForCell.SetFocus

    // ---- right column
    // basConcurrentOfficeStaff_Tracking: "Users: " & initials, or "No other users"; visible only with the feature permission
    txtConcurrentOfficeStaff: { shown: othersVisible, disabled: true, value: customerId === "" ? "" : othersValue ?? "" },   // Access: Enabled = False (Round 66)
    sfrTrackingEditMargin: {
      node: (
        <div className="axh-subform">
          <table className="axh-mini"><thead><tr><th style={{ width: 80 }}>Total</th><th>Margin</th></tr></thead>
            <tbody>{(dview?.margin_history ?? []).map((m) => (
              <tr key={m.week_ending} title={`Week ending ${m.week_ending}`}><td style={{ textAlign: "right" }} data-ax="txtTotal">{axFormat(m.total, "$#,##0.00;($#,##0.00)")}</td>
                <td style={{ textAlign: "right" }} data-ax="txtMargin">{axFormat(m.margin, "Percent", "2")}</td></tr>))}</tbody>
          </table>
        </div>
      ),
    },
    sfrTrackingEdit_Calculations: {
      node: (
        <div className="axh-calc">
          <span style={{ left: 4, top: 4 }}>TIA</span>
          {/* three Access text boxes (txtTotalInvoiceAmount, txtTotalWccTrackingProfit, txtCompanyProfitMargin): drawn even when empty / withheld */}
          <span className="axh-calcbox" data-ax="txtTIA" style={{ left: 44, top: 4, width: 96, textAlign: "right" }}>{sheetRows.length ? axFormat(dview?.totals.total_invoice, "$#,##0.00;($#,##0.00)") : ""}</span>
          <span className="axh-calcbox" data-ax="txtTotalWccTrackingProfit" style={{ left: 44, top: 32, width: 96, textAlign: "right" }}>{sheetRows.length ? axFormat(dview?.totals.total_wcc_tracking_profit, "$#,##0.00;($#,##0.00)") : ""}</span>
          <span style={{ left: 4, top: 60 }}>CPM</span>
          <span className="axh-calcbox" data-ax="txtCPM" style={{ left: 44, top: 60, width: 96, textAlign: "right" }}>{!sheetRows.length ? "" : axFormat(dview?.totals.cpm, "Percent", "2")}</span>
        </div>
      ),
    },
    sfrTrackingEditCustomerWeeksB: {
      node: weeksBShow.chkAllHoursIn === false ? <span data-ax="chkAllHoursIn" data-hidden="ShowControls" style={{ display: "none" }} /> : (
        <input type="checkbox" data-ax="chkAllHoursIn" aria-label="All Hours In" title="All Hours In (tblCustomerWeeks.AllHoursIn)" disabled={!cw || !editable}
               checked={!!cw?.all_hours_in} style={{ margin: 4 }}
               onChange={async (e) => { try { await api.setCustomerWeek({ customer_id: Number(customerId), week, all_hours_in: e.target.checked }); load(week, customerId, projectId); } catch (er) { setMsg(describeError(er)); } }} />
      ),
    },
    cmdClearHL: { onClick: clearHL },

    // ---- lower band
    tglTracking: { checked: dsView === "01 Tracking", onCheck: () => chooseToggle("1") },
    tglHours: { checked: dsView === "02 Hours", onCheck: () => chooseToggle("2") },
    tglHours2: { checked: dsView === "05 Hours 2", onCheck: () => chooseToggle("5") },
    tblBenefits: { checked: dsView === "03 Benefits", onCheck: () => chooseToggle("3") },
    cmdTSHistory: { onClick: () => { const r = rowById(cur?.id); if (r) setTsHist(r.employee_id); } },   // EmployeeID Null (blank row) -> nothing
    cmdHrsAutoText: { onClick: () => sendHrsAutoText(false) },   // cmdHrsAutoText_Click: text 4 to the Send Auto Text rows
    cmdPayrollChange: { onClick: payrollChange },
    // cmdRefresh / cmdRefreshJob / cmdRefreshEmployee: the Access prompts, then DoRefresh* (server) and "The data was refreshed."
    cmdRefresh: { hidden: locked, onClick: () => {
      if (customerId === "") { setMsgTitle("Cannot Refresh"); setMsg("Please select or enter a Date and select an Assigned Customer before clicking Refresh."); return; }
      if (data?.latest_week_ending && data.latest_week_ending > week) {   // checked before the confirm, as cmdRefresh_Click does
        const [y, mo, dd] = week.split("-").map(Number);
        setMsgTitle("Cannot Refresh"); setMsg(`There is already tracking data beyond the week of ${mo}/${dd}/${y}.  You may only refresh data in the latest tracking week.`); return;
      }
      setAsk({ title: "Refresh?", text: "Refresh will overwrite all of the Customer, Job, and Employee information in Tracking for the selected week and customer with the latest information from the Customer, Job, and Employee profiles.  This includes Pay Rate, Bill Rate, etc.\n\nContinue?",
        onYes: () => runRefresh({ scope: "all" }, "Refresh") });
    } },
    cmdRefreshJob: { hidden: locked, onClick: () => {
      if (customerId === "") { setMsgTitle("Cannot Refresh Job"); setMsg("Please select or enter a Date and select an Assigned Customer before clicking Refresh Job."); return; }
      const pid = rowById(cur?.id)?.project_id ?? cur?.pid;   // an employee row or a job header row
      if (!pid) { setMsgTitle("Cannot Refresh Job"); setMsg("Please select a Job or an employee within a job before clicking Refresh."); return; }
      const r = { project_id: pid };
      setAsk({ title: "Refresh Job?", text: "Refresh Job will overwrite all of the Customer, Job, and Employee information in Tracking for the selected week, customer, and job with the latest information from the Customer, Job, and Employee profiles.  This includes Pay Rate, Bill Rate, etc.\n\nContinue?",
        onYes: () => runRefresh({ scope: "job", project_id: r.project_id }, "Refresh Job") });
    } },
    cmdRefreshEmployee: { hidden: locked, onClick: () => {
      if (customerId === "") { setMsgTitle("Cannot Refresh Employee Assignment"); setMsg("Please select or enter a Date and select an Assigned Customer before clicking Refresh Employee Assignment."); return; }
      const r = rowById(cur?.id);
      if (!r) { setMsgTitle("Cannot Refresh Employee Assignment"); setMsg("Please select an Employee assignment before clicking Refresh Employee Assignment."); return; }
      setAsk({ title: "Refresh Employee Assignment?", text: "Refresh Employee Assignment will overwrite all of the Employee information in Tracking for the selected assignment with the latest information from the Employee profile.  This includes Pay Rate, etc.\n\nContinue?",
        onYes: () => runRefresh({ scope: "employee", tracking_id: r.tracking_id }, "Refresh Employee Assignment") });
    } },
    cmdDelete: { hidden: locked, onClick: () => { if (needSelection("deleting assignments")) setDlg("delete"); } },
    cmdPrevCustomerID: { cap: "◀", fg: "#000000", onClick: () => moveNavCustomer(-1) },   // black arrows, as in the Access form
    cmdCustomerID: { cap: assigned.find((c) => c.CustomerID === navCustId)?.name ?? "",
      onClick: () => { if (navCustId === "") return; if (navCustId === customerId) load(week, customerId, projectId); else { setProjectId(""); setCustomerId(navCustId); } } },
    cmdNextCustomerID: { cap: "▶", fg: "#000000", onClick: () => moveNavCustomer(1) },
    cmdCustomerMenu: { onClick: () => {   // cmdCustomerMenu_Click
      if (!week) { setMsgTitle("Customer Menu"); setMsg("Please select a Date."); return; }
      setCustMenu((c) => c ? { ...c, visible: true } : { week, visible: true });
    } },
    shpCMGreen: { onClick: () => setCustColor("Green"), current: cw?.cust_color_flag === "Green", title: "Customer color flag: Green" },
    shpCMBlank: { onClick: () => setCustColor("Blank"), current: !!cw && !cw.cust_color_flag, title: "Customer color flag: Blank" },
    shpCMOrange: { onClick: () => setCustColor("Orange"), current: cw?.cust_color_flag === "Orange", title: "Customer color flag: Orange" },
    shpCMBlue: { onClick: () => setCustColor("Blue"), current: cw?.cust_color_flag === "Blue", title: "Customer color flag: Blue" },
    shpCMRed: { onClick: () => setCustColor("Red"), current: cw?.cust_color_flag === "Red", title: "Customer color flag: Red" },
    cmdHistoryUpdate: { onClick: openHistoryUpdate },
    cmdHLinkTimesheetBrowse: { onClick: browseTimesheet },
    shpWhite: { onClick: () => setHLColor("Blank"), title: "Timesheet link color: Blank" },
    shpYellow: { onClick: () => setHLColor("Yellow"), title: "Timesheet link color: Yellow" },
    shpGreen: { onClick: () => setHLColor("Green"), title: "Timesheet link color: Green" },
    shpOrange: { onClick: () => setHLColor("Orange"), title: "Timesheet link color: Orange" },
    shpPurple: { onClick: () => setHLColor("Purple"), title: "Timesheet link color: Purple" },
    shpBlue: { onClick: () => setHLColor("Blue"), title: "Timesheet link color: Blue" },
    shpRed: { onClick: () => setHLColor("Red"), title: "Timesheet link color: Red" },

    // ---- Job Info
    txtCustContractWith_PayrollCo: { value: info?.contract_with ?? "", bg: customerId !== "" && info?.band_color ? info.band_color : undefined, fg: customerId !== "" ? info?.band_fore ?? undefined : undefined },
    txtSalesman: { value: info?.salesman ?? "" },
    txtCustPaymentStatus: { value: info?.payment_status ?? "" },   // tblCustomer.CustPaymentStatusID -> tblPullDownCustPaymentStatusLocal (flagship rule)
    txtContractDate: { value: generalDate(info?.contract_date) },   // Round 66: a date like txtWCxDate / txtGLxDate (Access shows 8/27/2025), not the raw ISO text
    txtHLinkSalesContract: { value: info?.hl_sales_contract ?? "", fg: "#2998e3" },
    cmdOpenContract: { onClick: () => openHdrDoc("contract", "Please select an Assigned Customer before trying to open a contract file.", "Open Contract Failed", info?.hl_sales_contract) },
    txtHLinkW9: { value: info?.hl_w9 ?? "", fg: "#2998e3" },
    cmdOpenW9: { onClick: () => openHdrDoc("w9", "Please select an Assigned Customer before trying to open a W-9f file.", "Open W-9 Failed", info?.hl_w9) },
    txtWCxDate: { value: generalDate(info?.wcx_date) },
    txtHLinkWCxDate: { value: info?.hl_wcx ?? "", fg: "#2998e3" },
    cmdOpenWC: { onClick: () => openHdrDoc("wc", "Please select an Assigned Customer before trying to open a WCxDate file.", "Open WC Failed", info?.hl_wcx) },
    txtGLxDate: { value: generalDate(info?.glx_date) },
    txtHLinkGLxDate: { value: info?.hl_glx ?? "", fg: "#2998e3" },
    cmdOpenGL: { onClick: () => openHdrDoc("gl", "Please select an Assigned Customer before trying to open a GLxDate file.", "Open GL Failed", info?.hl_glx) },
    // txtMaxOfAging: Format "Standard", 0 decimals; txtTotalOpenBalance: "$#,##0.00;($#,##0.00)" (round 72)
    txtMaxOfAging: { value: info?.qb_available ? axFormat(info?.oldest_invoice_aging, "Standard", "0") : "" },
    txtTotalOpenBalance: { value: info?.qb_available ? axFormat(info?.total_owed, "$#,##0.00;($#,##0.00)") : "" },
    cmdRefreshHL: { onClick: refreshHyperlinks },
    sfrTrackingEditCustomerNote: { node: <div className="axh-subform" style={{ padding: 3, font: "11pt Calibri, Carlito, sans-serif", overflowY: "auto", whiteSpace: "pre-wrap" }}>{richToText(info?.customer_note)}</div> },
    sfrTrackingEditBillRates: {
      node: (
        <div className="axh-subform" style={{ display: "flex", flexDirection: "column", overflow: "hidden" }}>
          {/* round 71: frmTrackingEditBillRates is a datasheet - Grade, Rate, Note; User Name and Timestamp are ColumnHidden in Access */}
          <div className="axh-billrates" style={{ flex: "1 1 auto", overflow: "auto", minHeight: 0 }}>
            <Datasheet form={SUBFORMS.frmTrackingEditBillRates} accessWidths
                       rows={(dview?.bill_rates ?? []).map((b) => ({ BillRateGrade: b.grade, BillRate: b.rate, BillRateNote: b.note, BillRateUserName: b.user, BillRateTimestamp: b.timestamp }))} />
          </div>
          {/* the subform's own record navigator (Access "Record: |< < 1 of N > >|"); the counter stays empty while the rates are withheld */}
          <div className="axh-subnav" data-ax="navBillRates" aria-label="Bill Rates record navigator">
            <span>Record:</span><span>|◄</span><span>◄</span>
            <span className="axh-subnavbox">{dview?.bill_rates?.length ? `1 of ${dview.bill_rates.length}` : ""}</span>
            <span>►</span><span>►|</span>
          </div>
        </div>
      ),
    },

    // ---- Co Contacts
    // round 71: frmTrackingEditCoContacts is a datasheet (FName:, LName:, Title:, Email:, Cell:, Office Phone:, Notes:, Sort: in TabIndex
    // order, the Access widths), the contacts of the customer or its flagship, ORDER BY CustomerContactSort, first, last
    sfrfrmTrackingEditCoContacts: { node: (
      <div className="axh-subform axh-cocontacts">
        <Datasheet form={SUBFORMS.frmTrackingEditCoContacts} accessWidths
                   rows={customerId === "" ? [] : (custDetail?.contacts ?? []).map((c) => ({ ...c, PullDownCustomerContactTitle: (c as { title_name?: string | null }).title_name ?? null }))} />
      </div>) },

    // ---- Employees
    cmdAllY: { onClick: () => setSemusAll("Y") },
    cmdClearY: { onClick: () => setSemusAll(null) },
    cmdSelect: { onClick: goSelectView },
    cmdViewDirections: { onClick: () => openDirections(false) },   // cmdViewDirections_Click
    cmdPrintDirections: { onClick: () => openDirections(true) },   // cmdPrintDirections_Click
    cmdSendDirections: { onClick: async () => {   // cmdSendDirections_Click -> frmTrackingDirectionsRates (dialog)
      const ids = sheetRows.filter((x) => actionSel.has(x.tracking_id)).map((x) => x.tracking_id);
      try {
        const r = await api.sendDirectionsRates({ week, customer_id: customerId === "" ? null : Number(customerId),
          project_id: projectId === "" ? null : Number(projectId), tracking_ids: ids });
        if (!r.ok) { setMsgTitle(r.title ?? ""); setMsg(r.message ?? ""); return; }
        setDirRates({ ids, okEnabled: !!r.ok_enabled,
          rows: (r.rows ?? []).map((x, i) => ({ ...x, CoExpHealthInsPerhr: x.CoExpHealthInsPerHr, TrackingDirectionsRatesHoldingID: i + 1 })) });
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); }
    } },
    cmdTextVerifyOnJob: { onClick: async () => {   // cmdTextVerifyOnJob_Click: the ActionSelect rows of the chosen job
      try {
        const r = await api.textVerifyOnJob({ customer_id: customerId === "" ? null : Number(customerId), project_id: projectId === "" ? null : Number(projectId),
          tracking_ids: sheetRows.filter((x) => actionSel.has(x.tracking_id)).map((x) => x.tracking_id) });
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); }
    } },
    txtSendAsText: { input: { value: sendAsText, onChange: setSendAsText } },
    cmdSendAsText: { onClick: async () => {   // cmdSendAsText_Click
      try {
        const r = await api.thisWeekSendAsText({ tracking_ids: sheetRows.filter((x) => actionSel.has(x.tracking_id)).map((x) => x.tracking_id), text: sendAsText });
        if (r.title === "Send as Text") setSendAsText("");   // Me.txtSendAsText = Null
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsg(describeError(e)); }
    } },
    // cboTimeText: tblPullDownTimeTexts (ID, Display, Sort) ORDER BY Sort; cmdTimeText_Click sends the chosen text
    cboTimeText: { selected: timeTextId, onSelect: (v: string) => { setTimeTextId(v); setTimeout(() => (document.querySelector('[data-ax="cmdTimeText"]') as HTMLElement | null)?.focus(), 0); },   // cboTimeText_AfterUpdate: Me.cmdTimeText.SetFocus
      options: [{ value: "", label: "" }, ...(data?.time_texts ?? []).map((t) => ({ value: String(t.id), label: t.display ?? "" }))] },
    cmdTimeText: { onClick: () => sendTimeText(false) },

    // ---- Salesmen
    sfrTrackingEditSalesman: { node: salesmenGrid },
    cmdSelectAllTrackingEditSalesman: { onClick: () => setPickSalesmen(new Set(salesmen.map((s0) => s0.id))) },
    cmdClearAllTrackingEditSalesman: { onClick: () => setPickSalesmen(new Set()) },
    cmdAllYSalesmen: { onClick: () => setSemusAll("Y") },
    cmdClearYSalesmen: { onClick: () => setSemusAll(null) },
    txtSendAsTextSalesmen: { input: { value: sendAsTextSalesmen, onChange: setSendAsTextSalesmen } },
    cmdEmailDirectionsSalesmen: { onClick: async () => {   // cmdEmailDirectionsSalesmen_Click
      try {
        const r = await api.emailDirectionsSalesmen({ week, customer_id: customerId === "" ? null : Number(customerId), project_id: projectId === "" ? null : Number(projectId),
          salesman_ids: salesmen.filter((s) => pickSalesmen.has(s.id)).map((s) => s.id), tracking_ids: sheetRows.map((x) => x.tracking_id) });
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); }
    } },
    cmdTextDirectionsSalesmen: { onClick: async () => {   // cmdTextDirectionsSalesmen_Click
      try {
        const r = await api.textDirectionsSalesmen({ customer_id: customerId === "" ? null : Number(customerId), project_id: projectId === "" ? null : Number(projectId),
          salesman_ids: salesmen.filter((s) => pickSalesmen.has(s.id)).map((s) => s.id), tracking_ids: sheetRows.map((x) => x.tracking_id) });
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); }
    } },
    cmdSendAsTextSalesmen: { onClick: async () => {   // cmdSendAsTextSalesmen_Click
      try {
        const r = await api.salesmanSendText({ salesman_ids: salesmen.filter((s) => pickSalesmen.has(s.id)).map((s) => s.id),
          text: sendAsTextSalesmen === "" ? null : sendAsTextSalesmen, customer_id: customerId === "" ? null : Number(customerId) });
        if (r.ok) setSendAsTextSalesmen("");   // Me.txtSendAsTextSalesmen = Null
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); }
    } },
    cmdViewFutureCalls: { onClick: async () => {   // cmdViewFutureCalls_Click: the X salesmen, rptFutureCallReport preview
      const ids = salesmen.filter((s) => pickSalesmen.has(s.id)).map((s) => s.id);
      if (!ids.length) { setMsgTitle("View Future Calls Failed"); setMsg("Please select some salesmen using the Select column."); return; }
      try {
        const { blob } = await downloadFile(`/api/tracking/future-calls?salesman_ids=${ids.join(",")}`);
        const w = window.open(URL.createObjectURL(blob), "_blank");
        if (!w) setMsg("The browser blocked the report window - allow pop-ups for this site.");
      } catch (e) {
        if ((e as { status?: number }).status === 404) { setMsgTitle("No Data"); setMsg("There is no data for the report."); }
        else setMsg(describeError(e));
      }
    } },
    cmdEmailFutureCalls: { disabled: sendBusy, onClick: async () => {   // cmdEmailFutureCalls_Click
      const ids = salesmen.filter((s) => pickSalesmen.has(s.id) && !!s.email).map((s) => s.id);
      if (!ids.length) { setMsgTitle("Email Future Calls Failed"); setMsg("Please select some salesmen using the Select column.  Each salesman must have an email address."); return; }
      setSendBusy(true);
      try { const r = await api.emailFutureCalls(ids); setMsgTitle(r.title); setMsg(r.message); }
      catch (e) { setMsgTitle(""); setMsg(describeError(e)); } finally { setSendBusy(false); }
    } },

    // ---- S Admin
    // cboViewName: an editable combo over tblDatasheetColumnInfo; picking a view restores it
    cboViewName: { node: (
      <>
        <input aria-label="View name" list="ds-view-list" value={dsDraft} className="axh-viewcombo"
               onChange={(e) => { setDsDraft(e.target.value); if (viewList.some((v) => v.view === e.target.value)) setDsView(e.target.value); }} />
        <datalist id="ds-view-list">{viewList.map((v) => <option key={v.view} value={v.view}>{v.note ?? ""}</option>)}</datalist>
      </>) },
    cmdSaveView: { onClick: async () => {   // cmdSaveView_Click -> SaveDatasheetColumnInfo
      const name = dsDraft.trim();
      if (!name || !layout) return;
      if (!viewList.some((v) => v.view === name)) { setNoteAsk({ name, note: "" }); return; }   // a new view: InputBox "Enter Note:"
      try { await api.saveDatasheetView(HOLD_FORM, name, layout, null); loadViewList(); setDsView(name); } catch (e) { setMsg(describeError(e)); }
    } },
    cmdDeleteView: { onClick: async () => {   // cmdDeleteView_Click: delete, then back to the default view
      const name = dsDraft.trim();
      if (!name) return;
      try { await api.deleteDatasheetView(HOLD_FORM, name); loadViewList(); setDsDraft("01 Tracking"); setDsView("01 Tracking"); setView("1"); }
      catch (e) { setMsg(describeError(e)); }
    } },
    cmdMLSJobAppProblems: { onClick: () => openAes("MLS Job App Problems") },

    // ---- Admin
    cmdSelectTrackingExport: { onClick: goSelectView },
    cmdExportAllTrackingExport: { onClick: () => trackingExport("all") },
    cmdExportCustomerTrackingExport: { onClick: () => trackingExport("customer") },
    cmdExportSelectedTrackingExport: { onClick: () => trackingExport("selected") },
    // cmdTrackingExportImportHours_Click: the office reads <RootFolder>\00 Reports\Mobile App Reports\Tracking Hours Import.xlsx;
    // the website asks for that workbook. Lock check, problems query, "Import?", then "The hours were imported.".
    cmdTrackingExportImportHours: { onClick: () => {
      const inp = document.createElement("input");
      inp.type = "file"; inp.accept = ".xlsx";
      inp.onchange = async () => {
        const f = inp.files?.[0]; if (!f) return;
        const buf = new Uint8Array(await f.arrayBuffer());
        let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
        const d = new Date(f.lastModified);
        const h = d.getHours() % 12 || 12;
        const ft = `${d.getMonth() + 1}/${d.getDate()}/${d.getFullYear()} ${h}:${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")} ${d.getHours() < 12 ? "AM" : "PM"}`;
        const body = { week, filename: f.name, file_time: ft, data_b64: btoa(bin), confirm: false };
        const done = (r: { title: string; message: string }) => {
          load(week, customerId, projectId); setCustMenu((c) => c ? { ...c, rev: (c.rev ?? 0) + 1 } : c);
          setMsgTitle(r.title); setMsg(r.message);
        };
        try {
          const r = await api.importHours(body);
          if (!r.ok) {
            setMsgTitle(r.title); setMsg(r.message);
            if (r.problems) msgNext.current = () => setIhProblems({ columns: r.columns ?? [], rows: r.problems ?? [] });
            return;
          }
          if (r.ask) {
            setAsk({ title: r.title, text: r.message.replace(/\r\n/g, "\n"), onYes: async () => {
              try { done(await api.importHours({ ...body, confirm: true })); } catch (e) { setMsgTitle("Import Hours"); setMsg(describeError(e)); }
            } });
          } else done(r);
        } catch (e) { setMsgTitle("Import Hours"); setMsg(describeError(e)); }
      };
      inp.click();
    } },

    // ---- Schedule/Timesheet
    // fraCustomersSalesmen_AfterUpdate: Customers/Employees shows the contact list, Salesmen the salesman list
    sfrTrackingEditCustomerContactsSchedule: { node: contactsGrid(true), hidden: whoGroup === "salesmen" },
    sfrTrackingEditSalesmanSchedule: { shown: whoGroup === "salesmen", hidden: whoGroup !== "salesmen", node: salesmenGrid },
    cmdSelectAllTrackingEditSalesmanSchedule: { shown: whoGroup === "salesmen", hidden: whoGroup !== "salesmen", onClick: () => setPickSalesmen(new Set(salesmen.map((x) => x.id))) },
    cmdClearAllTrackingEditSalesmanSchedule: { shown: whoGroup === "salesmen", hidden: whoGroup !== "salesmen", onClick: () => setPickSalesmen(new Set()) },
    Option375: { checked: whoGroup === "customers", onCheck: () => setWhoGroup("customers"), title: "Customers/Employees" },
    Option377: { checked: whoGroup === "salesmen", onCheck: () => setWhoGroup("salesmen"), title: "Salesmen" },
    chkShowRates: { checked: showRates, onCheck: setShowRates, title: "Show Rates" },
    chkShowHoursTimesheet: { checked: showHoursTS, onCheck: setShowHoursTS, title: "Show Hours" },
    chkShowCell: { checked: showCell, onCheck: setShowCell, title: "Show Cell" },
    cmdViewSchedule: { onClick: viewSchedule },
    cmdEmailSchedule: { disabled: sendBusy, onClick: () => runSendSchedule(false) },
    cmdViewTimesheet: { onClick: () => customerId === "" ? setMsg("Please select an Assigned Customer and Date before trying to view the Timesheet report.")
      : openReport("timesheet", { show_hours: showHoursTS }) },
    cmdEmailTimesheet: { disabled: sendBusy, onClick: () => runSendSchedule(true) },
    cmdSelectEmployeesSchedule: { hidden: whoGroup === "salesmen", onClick: goSelectView },
    cboAdditionalNotesSchedule: { node: <textarea aria-label="Additional notes (schedule)" className="axh-subform" value={schedNotes} onChange={(e) => setSchedNotes(e.target.value)} style={{ resize: "none", font: "11pt Calibri, Carlito, sans-serif" }} /> },
    cmdScheduleReport: { onClick: () => openSent("schedules") },   // DoCmd.OpenForm "frmSchedulesSent", , , , , , "Schedules Sent"

    // ---- Verify Hours
    sfrTrackingEditCustomerContactsVerify: { node: contactsGrid(true) },
    cmdViewVHours: { onClick: viewVHours },
    cmdSelectVHours: { onClick: () => { goSelectView(); setShowSelectAll(true); } },
    cmdSelectAll: { shown: showSelectAll, hidden: !showSelectAll, onClick: () => setActionSel(new Set(shown.map((r) => r.tracking_id))) },
    cmdEmailVHours: { disabled: sendBusy, onClick: runSendVerify },
    cboAdditionalNotes: { node: <textarea aria-label="Additional notes (verify hours)" className="axh-subform" value={verifyDue} onChange={(e) => setVerifyDue(e.target.value)} style={{ resize: "none", font: "11pt Calibri, Carlito, sans-serif" }} /> },
    cmdVerifyReport: { onClick: () => openSent("verify") },   // DoCmd.OpenForm "frmVerifySent"

    // ---- Invoice
    cmdViewInvoice: { onClick: viewInvoice },
    chkTotalByJobInvoice: { checked: invByJob, onCheck: setInvByJob, title: "Total By Job" },
    chkSendTimesheetsWithInvoice: { checked: invSendTs, onCheck: setInvSendTs, title: "Send Timesheets" },
    // cmdEmailInvoice_Click: checks, each missing timesheet file (Continue anyway?), Invoice Due Date and Time, Reason for
    // change (frmComments), then the invoice to each selected contact and the customer-week stamps
    cmdEmailInvoice: { onClick: async () => {
      const contacts = (custDetail?.contacts ?? []).filter((_, i) => pickContacts.has(i)).map((c) => c.CustomerContactEmail).filter((e): e is string => !!e);
      const base = { week, customer_id: customerId === "" ? null : Number(customerId), contacts };
      const run = async (b: Parameters<typeof api.emailInvoice>[0]) => {
        try {
          const r = await api.emailInvoice(b);
          if (!r.ok) { setMsgTitle(r.title); setMsg(r.message ?? ""); return; }
          if (r.files?.length) {
            const askFile = (k: number) => {
              if (k >= r.files!.length) { void run({ ...b, confirm_files: true }); return; }
              setAsk({ title: r.title, text: r.files![k].replace(/\r\n/g, "\n"), onYes: () => askFile(k + 1) });
            };
            askFile(0); return;
          }
          if (r.needs_date_time) { askDateTime("invoice", (d, t) => void run({ ...b, due_date: d, due_time: t })); return; }
          if (r.needs_comments) { setComments({ label: "Reason for change", text: "", onOk: (t) => void run({ ...b, comments: t || null, comments_ok: true }) }); return; }
          if (r.drafts?.length) setDrafts((d0) => [...d0, ...r.drafts!]);   // one Outlook message per contact, for review
          load(week, customerId, projectId); setMsgTitle(r.title); setMsg(r.message ?? "");
        } catch (e) { setMsgTitle("cmdEmailInvoice_Click()"); setMsg(describeError(e)); }
      };
      void run(base);
    } },
    sfrTrackingEditCustomerContacts: { node: contactsGrid(true) },
    // frmTrackingEditCustomerWeeks (single form, linked on CustomerID/AssignWeek/AssignYear): Ready to Invoice + stamps, Invoice Sent (locked)
    sfrTrackingEditCustomerWeeks: { node: (
      <div className="axh-subform" style={{ position: "relative", font: "11pt Calibri, Carlito, sans-serif" }}>
        {cw ? (<>
          <span style={{ position: "absolute", left: 4, top: 4, width: 108, height: 24, lineHeight: "24px" }}>Ready to Invoice</span>
          <input type="checkbox" data-ax="chkReadyToInvoice" aria-label="Ready to Invoice" checked={!!cw.ready_to_invoice}
                 style={{ position: "absolute", left: 116, top: 8, width: 16, height: 16, margin: 0 }}
                 onChange={(e) => setReadyToInvoice(e.target.checked)} />
          <input readOnly tabIndex={-1} data-ax="txtReadyToInvoiceUserName" aria-label="Ready to Invoice user" value={cw.ready_user ?? ""}
                 style={{ position: "absolute", left: 136, top: 4, width: 96, height: 24 }} />
          <input readOnly tabIndex={-1} data-ax="txtReadyToInvoiceTimestamp" aria-label="Ready to Invoice timestamp" value={generalDateTime(cw.ready_ts)}
                 style={{ position: "absolute", left: 236, top: 4, width: 144, height: 24 }} />
          <span style={{ position: "absolute", left: 4, top: 32, width: 108, height: 24, lineHeight: "24px" }}>Invoice Sent</span>
          <input type="checkbox" data-ax="chkInvoiceSent" aria-label="Invoice Sent" checked={!!cw.invoice_sent} readOnly tabIndex={-1}
                 onClick={(e) => e.preventDefault()} style={{ position: "absolute", left: 116, top: 36, width: 16, height: 16, margin: 0 }} />
          <input readOnly tabIndex={-1} data-ax="txtInvoiceSentUserName" aria-label="Invoice Sent user" value={cw.sent_user ?? ""}
                 style={{ position: "absolute", left: 136, top: 32, width: 96, height: 24 }} />
          <input readOnly tabIndex={-1} data-ax="txtInvoiceSentTimestamp" aria-label="Invoice Sent timestamp" value={generalDateTime(cw.sent_ts)}
                 style={{ position: "absolute", left: 236, top: 32, width: 144, height: 24 }} />
        </>) : null}
      </div>) },
    sfrTrackingEditInvoiceNote: { node: <div className="axh-subform" style={{ padding: 3, font: "11pt Calibri, Carlito, sans-serif", overflowY: "auto", whiteSpace: "pre-wrap" }}>{richToText(info?.invoice_note)}</div> },
    cmdInvoiceReport: { onClick: () => openSent("invoices") },   // DoCmd.OpenForm "frmInvoicesSent"

    // ---- Estimated Invoice (CalcEstimatedInvoice)
    txtEstimatedInvoice: { value: money(estInvoice.sum) },
    lblEstimatedInvoiceMessage: { cap: estInvoice.missing > 0 ? `There are ${estInvoice.missing} assignments without a Bill Rate, so they are not included in the Estimated Invoice.` : "" },

    // ---- Referral Agencies
    // frmTrackingEditReferralAgencies: Referral Agency | Select (X)
    sfrTrackingEditReferralAgencies: { node: (
      <div className="axh-subform">
        <table className="axh-mini"><thead><tr><th style={{ width: 147 }}>Referral Agency</th><th style={{ width: 68 }}>Select</th></tr></thead>
          <tbody>{agencies.map((a) => (
            <tr key={a.id}><td>{a.name}</td>
              <td className="wk-center" role="checkbox" aria-checked={pickAgencies.has(a.id)} aria-label={`Select agency ${a.id}`} style={{ cursor: "pointer" }}
                  onClick={() => setPickAgencies((x) => { const n = new Set(x); if (n.has(a.id)) n.delete(a.id); else n.add(a.id); return n; })}>
                {pickAgencies.has(a.id) ? "X" : ""}</td></tr>))}</tbody></table>
      </div>) },
    txtSendAsTextReferralAgencies: { input: { value: sendAsTextAgencies, onChange: setSendAsTextAgencies } },
    cmdSelectAllReferralAgencies: { onClick: () => setPickAgencies(new Set(agencies.map((a) => a.id))) },   // ActionSelect='X'
    cmdClearAllReferralAgencies: { onClick: () => setPickAgencies(new Set()) },                               // ActionSelect=Null
    cmdTextDirectionsReferralAgencies: { onClick: async () => {   // cmdTextDirectionsReferralAgencies_Click
      try {
        const r = await api.referralTextDirections({ agency_ids: [...pickAgencies], customer_id: customerId === "" ? null : Number(customerId),
          project_id: projectId === "" ? null : Number(projectId), tracking_ids: sheetRows.map((x) => x.tracking_id) });
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); }
    } },
    cmdSendAsTextReferralAgencies: { onClick: async () => {   // cmdSendAsTextReferralAgencies_Click
      try {
        const r = await api.referralSendText({ agency_ids: [...pickAgencies], text: sendAsTextAgencies === "" ? null : sendAsTextAgencies,
          customer_id: customerId === "" ? null : Number(customerId) });
        if (r.ok) setSendAsTextAgencies("");   // Me.txtSendAsTextReferralAgencies = Null
        setMsgTitle(r.title); setMsg(r.message);
      } catch (e) { setMsgTitle(""); setMsg(describeError(e)); }
    } },
  };
  // every remaining office-only button answers with its exact dependency
  binds.cmdEmailTemplates = { onClick: () => setEmailTpl(true) };   // OpenForm "frmEmailTemplates" (or SelectObject when loaded)
  // DoCmd.OpenForm "frm<X>ImportProcess" - the six import wizards (ImportProcess.tsx)
  binds.cmdImportEmployees = { onClick: () => setImportKind("employees") };
  binds.cmdImportEmployeeNewAddresses = { onClick: () => setImportKind("new-addresses") };
  binds.cmdImportCustomers = { onClick: () => setImportKind("customers") };
  binds.cmdImportCustomers2C = { onClick: () => setImportKind("customers-2c") };
  binds.cmdImportCustomers3C = { onClick: () => setImportKind("customers-3c") };
  binds.cmdImportCustomers3CNew = { onClick: () => setImportKind("customers-3cnew") };
  // =OpenShortcutsForm([Form].[Name],True,False): no rows -> "There are no shortcuts for this screen." (No Shortcuts), else frmShortcuts
  binds.cmdShortcuts = { ...(binds.cmdShortcuts ?? {}), cap: "☰", title: "Shortcuts", onClick: () => { void openShortcutList("frmTrackingEdit"); } };
  // Access draws these two 28 px buttons as PICTURE buttons; their captions ("Shortcuts", "Help") do not fit, so a symbol stands in
  binds.cmdHelp = { ...(binds.cmdHelp ?? {}), cap: "?", title: "Help" };
  binds.cmdHelp = { ...(binds.cmdHelp ?? {}), onClick: () => setHelpOpen("Tracking") };   // =OpenHelpTopics("Tracking")
  accessKeys.current = { s: binds.cmdShortcuts?.onClick as (() => void) | undefined, h: binds.cmdHelp?.onClick as (() => void) | undefined };
  binds.cmdReferralAgenciesInvoiceReport = { ...(binds.cmdReferralAgenciesInvoiceReport ?? {}), onClick: () => setRefInv(true) };   // OpenAForm
  // OpenAForm "frm...KickbacksProcess" (SaveData first)
  binds.cmdCustContactKickbacks = { onClick: () => setKick("customer-email") };
  binds.cmdEmployeeEmailKickbacks = { onClick: () => setKick("employee-email") };
  binds.cmdEmployeeTextKickbacks = { onClick: () => setKick("employee-text") };
  binds.cmdWccRates = { onClick: () => setWccRates({ args: null, fromNotes: false }) };   // DoCmd.OpenForm "frmWccRatesEdit"
  binds.cmdOfficeStaffNotes = { ...(binds.cmdOfficeStaffNotes ?? {}), onClick: () => setStaffNotes(true) };   // DoCmd.OpenForm "frmOfficeStaffNotes"
  binds.cmdImportEmployeeCarriers = { onClick: () => setCarrierImport(true) };   // DoCmd.OpenForm "frmEmployeeImportCarriersProcess"
  binds.cmdImportToUpdateHunter = { onClick: () => setHunterImport(true) };   // DoCmd.OpenForm "frmCustomerImportUpdateProcess"
  binds.cmdEditSalesmanReport = { onClick: () => setEditSalesman(true) };   // DoCmd.OpenForm "frmEditSalesmanReport", , , , , , "Edit Salesman Report"
  binds.cmdUpdateUnassignedToAvailable = { onClick: updateUnassigned };
  const page = PAGE_BY_CAPTION[tab] ?? "pagJobInfo";
  const onPage = (p: string) => setTab(Object.keys(PAGE_BY_CAPTION).find((k) => PAGE_BY_CAPTION[k] === p) ?? "Job Info");

  return (
    <div className="axs-app axs-fit" style={fit ? { zoom: fit.s, width: fit.w, height: fit.h } : undefined} data-fit-scale={fit ? fit.s.toFixed(3) : "1"}>
      <div className="axs-titlebar" title="The Access window title bar - part of the replica, not a website control">
        <span className="axs-titleicon">A</span>
        <span>Mc Labor Sources</span>
        <SyncBanner compact />
        <span className="axs-titlebtns">— ❐ ✕</span>
      </div>
      <div className="axs-menubar" title="The Access ribbon menu - part of the replica; close the screen with the Tracking tab's X">
        {["File", "Home", "Create", "External Data", "Database Tools", "Help"].map((m) => <span key={m}>{m}</span>)}
        <span className="axs-menuactive">Form Datasheet</span>
        <span className="axs-tellme">🔍 Tell me what you want to do</span>
      </div>
      <div className="axs-doctabs">
        <span className="axs-doctab">
          <span>Tracking</span>
          <button type="button" aria-label="Close the Tracking screen" title="Closes the screen and returns to the main menu (like closing the Access form)"
                  onClick={() => router.push("/")}>✕</button>
        </span>
      </div>

      <div className="axs-window">
        <div className="axh-scroll">
          <AccessHeader binds={binds} page={page} onPage={onPage} headerBg={locked ? "#decf96" : "#eceae8"} />
        </div>

        <div className="wk-sheetwrap">
          <table className="wk-sheet">
            <thead>
              <tr>
                <th className="axs-selh" style={{ width: 18 }} />
                {cols.map((c, i) => (
                  <th key={c.ctl || i} className={c.key === "" ? "wk-spacer" : (c.key.endsWith("StatusFlagID") || ["E", "T", "DV", "Semus"].includes(c.key)) ? "wk-center" : undefined}
                      style={{ width: c.w, minWidth: c.w, maxWidth: c.w }} data-col={c.ctl}   /* no inline position: the stylesheet makes the heading sticky (round 65); sticky also anchors the resize handle */
                      draggable={!!c.ctl} onDragStart={(e) => e.dataTransfer.setData("text/plain", c.ctl ?? "")}
                      onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (c.ctl) reorderColumn(e.dataTransfer.getData("text/plain"), c.ctl); }}
                      onContextMenu={(e) => { if (!c.ctl) return; e.preventDefault(); setHdrMenu({ x: e.clientX, y: e.clientY, ctl: c.ctl }); }}>
                    {c.cap}
                    {c.ctl && (
                      <span className="wk-colsize" draggable={false} onDragStart={(e) => { e.preventDefault(); e.stopPropagation(); }} aria-label={`Resize ${c.cap || c.ctl}`}
                            onMouseDown={(e) => {   // drag the column border, like the Access datasheet
                              e.preventDefault(); e.stopPropagation();
                              const x0 = e.clientX, w0 = c.w, ctl = c.ctl as string;
                              const move = (ev: MouseEvent) => setLayout((l) => l && l.map((x) => x.column === ctl ? { ...x, width: Math.max(5, w0 + ev.clientX - x0) * 15 } : x));
                              const up = () => { window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); };
                              window.addEventListener("mousemove", move); window.addEventListener("mouseup", up);
                            }} />
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr className="axs-newrow"><td className="axs-sel axs-newsel">*</td><td colSpan={cols.length}>&nbsp;</td></tr>
              {displayRows.map((d, i) => d.kind === "blank" ? (
                <tr key={`b${i}`} className="wk-blankrow"><td className="axs-sel" /><td colSpan={cols.length}>&nbsp;</td></tr>
              ) : d.kind === "header" ? (
                <tr key={`h${i}`} className={"wk-hdrrow" + (cur?.pid === d.pid && cur?.id === undefined ? " axs-currow" : "")}
                    onClickCapture={() => setCur({ pid: d.pid })}>
                  <td className="axs-sel" />
                  {cols[0]?.key === "Job"
                    ? <td className="wk-jobhdr" colSpan={cols.length} onDoubleClick={() => setRecWin({ kind: "project", id: d.pid })}
                          title="Double-click: open the job (frmProjectDataEntry)">{d.job}</td>
                    : (<><td /><td className="wk-jobhdr" colSpan={cols.length - 1} onDoubleClick={() => setRecWin({ kind: "project", id: d.pid })}
                          title="Double-click: open the job (frmProjectDataEntry)">{d.job}</td></>)}
                </tr>
              ) : ((r) => (
                <tr key={r.tracking_id} className={"wk-datarow" + (saving === r.tracking_id ? " wk-dirty" : "") + (selected.has(r.tracking_id) ? " axs-rowsel" : "") + (cur?.id === r.tracking_id ? " axs-currow" : "")}
                    onClickCapture={() => setCur((c0) => (c0?.id === r.tracking_id ? c0 : { id: r.tracking_id }))}>
                  <td className={"axs-sel" + (selected.has(r.tracking_id) ? " axs-selmark" : "")}
                      role="checkbox" aria-checked={selected.has(r.tracking_id)} aria-label={`Select assignment ${r.tracking_id}`}
                      title="Click to select this assignment (the Access Selected column); Delete / End / Transfer / OnSite work on the selected ones"
                      onClick={() => toggleSelect(r.tracking_id)}>{selected.has(r.tracking_id) ? "✓" : ""}</td>
                  {cols.map((c, j) => renderCell(c, r, j))}
                </tr>
              ))(d.r))}
              {(loadingSel || (data && shown.length === 0)) && (
                <tr><td className="axs-sel" /><td colSpan={cols.length} style={{ padding: 8 }} role="status" data-testid="sheet-empty">{emptyMessage}</td></tr>
              )}
              <tr className="axs-totalrow" data-testid="totals-row" title={`${shown.length} assignment${shown.length === 1 ? "" : "s"}`}>
                <td className="axs-sel" />
                {(() => {
                  // the "Total" label spans the leading columns that have no total, so a narrow first column never cuts it off
                  let lead = 0;
                  while (lead < cols.length && totalsRow[cols[lead].key] === undefined) lead++;
                  return [
                    ...(lead ? [<td key="label" colSpan={lead} style={{ whiteSpace: "nowrap" }} data-total-label="">Total</td>] : []),
                    ...cols.slice(lead).map((c, j) => {
                      const v = totalsRow[c.key];
                      return <td key={lead + j} className={v !== undefined ? "wk-num" : undefined} data-total={c.key}>{v ?? ""}</td>;
                    }),
                  ];
                })()}
              </tr>
            </tbody>
          </table>
        </div>

        <div className="axs-recnav">
          <span>Record:</span>
          <button type="button" className="axs-navbtn" title="First record" onClick={() => document.querySelector(".wk-sheetwrap")?.scrollTo({ top: 0 })}>⏮</button>
          <button type="button" className="axs-navbtn" title="Previous customer" onClick={() => navCustomer(-1)}>◀</button>
          <input style={{ width: 64 }} readOnly value={`${displayRows.length ? recPos : 1} of ${displayRows.length}`} aria-label="Record position" />
          <button type="button" className="axs-navbtn" title="Next customer" onClick={() => navCustomer(1)}>▶</button>
          <button type="button" className="axs-navbtn" title="Last record" onClick={() => document.querySelector(".wk-sheetwrap")?.scrollTo({ top: 1e6 })}>⏭</button>
          <span>{filter ? "Filtered" : "Unfiltered"}</span>
          <input placeholder="Search" aria-label="Search records" value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: 110 }}
                 title="Filters the sheet like the Access search box (name, city, cell, job, WCC)" />
          <div className="wk-totals">
            <span>Assignments: {shown.length}</span>
            <span>Total Hours: {sheetRows.length ? dview?.totals.total_hours ?? 0 : 0}</span>
            <span>Estimated Invoice: {money(sheetRows.length ? dview?.totals.total_invoice : null)}</span>
          </div>
        </div>
      </div>

      <div className="axs-statusbar"><span>Form View</span><span style={{ marginLeft: "auto" }}>100%</span></div>

      {na && (
        <AccessWindow form={FORMS.frmNewAssignment} onClose={() => setNa(null)} binds={{
          cmdHelp: { onClick: () => openHelp("New Assignment") },
          txtAssignDate: { value: week },
          cboCustomerSelectDropDown: { selected: String(customerId), disabled: true,
            options: customers.filter((c) => c.CustomerID === customerId).map((c) => ({ value: String(c.CustomerID), label: c.name })) },
          cboProjectSelectDropDown: { selected: na.project_id, onSelect: (v: string) => setNa({ ...na, project_id: v }),
            options: [{ value: "", label: "" }, ...(data?.projects ?? []).map((p) => ({ value: String(p.ProjectID), label: p.SiteName }))] },
          ...Object.fromEntries(["cmdSat", "cmdSun", "cmdMon", "cmdTue", "cmdWed", "cmdThu", "cmdFri"].map((n, k) =>
            [n, { checked: na.start_day === k + 1, onCheck: () => setNa({ ...na, start_day: k + 1 }), onClick: () => setNa({ ...na, start_day: k + 1 }) }])),
          cmdSelectEmployees: { onClick: () => {   // OpenAForm "frmEmployeeAssignmentSearch", Null, Me.Name
            if (!na.project_id) { setMsg("Please select an Active Job."); return; }
            setEas(true);
          } },
          cmdCreateJobAssignment: { onClick: () => {
            if (!na.project_id) { setMsg("Please select a value for Active Job."); return; }
            if (!na.start_day) { setMsg("Please select a value for Start Date."); return; }
            if (!na.picked.length) { setMsg("Please use the Select Employees button to select some employees first."); return; }
            createAssignment(false);
          } },
        }}>
          {na.picked.length > 0 && <div style={{ padding: "0 28px 10px", font: "11pt Calibri, Carlito, sans-serif" }} data-ax="lblEmployeeSearchResults">
            {naCaption || `${na.picked.length} selected from Employee Search`}: {na.picked.map((p) => `${p.name} (${p.payroll ?? ""})`).join("; ")}</div>}
        </AccessWindow>
      )}

      {eas && na && (
        <EmployeeAssignmentSearch customerId={Number(customerId)} projectId={na.project_id ? Number(na.project_id) : null} msg={setMsg} ask={setAsk}
          onClose={() => { setEas(false); setNaCaption(""); setNa({ ...na, picked: [] }); }}
          onAssigned={(picked, cap) => { setEas(false); setNaCaption(cap); setNa({ ...na, picked: picked as typeof na.picked }); }} />
      )}
      {futureAdd && (
        <AddFutureAssignments rows={futureAdd.map((x) => ({ ...x, key: String(x.key) }))} msg={setMsg} ask={setAsk} newIds={futureIds}
          onClose={(added) => { setFuture2(null); if (added) load(week, customerId, projectId); else setMsg("The assignment was created."); }} />
      )}
      {naPick && na && (
        <div className="axs-overlay">
          <div className="axs-dialog" role="dialog" aria-label="Select Employees" style={{ width: 640 }}>
            <div className="axs-dialogtitle">Select Employees</div>
            <div className="axs-dialogbody">
              <input className="axs-input axs-white" aria-label="Find employee" placeholder="Last, First" value={naPick.q}
                     onChange={async (e) => { const q = e.target.value; setNaPick({ ...naPick, q }); try { setNaPick({ q, rows: await api.assignmentCandidates(week, q) }); } catch { /* keep the list */ } }} />
              <div style={{ maxHeight: 360, overflow: "auto", marginTop: 6 }}>
                <table className="axs-contacts"><thead><tr><th>Select</th><th>Employee</th><th>Payroll Co</th><th>City</th><th>Cell #</th></tr></thead>
                  <tbody>{naPick.rows.map((x) => { const on = na.picked.some((p) => p.employee_id === x.employee_id && p.payroll_co_on_site_id === x.payroll_co_on_site_id);
                    return (
                      <tr key={`${x.employee_id}-${x.payroll_co_on_site_id}`}>
                        <td className="wk-center" role="checkbox" aria-checked={on} aria-label={`Select employee ${x.employee_id}`} style={{ cursor: "pointer" }}
                            onClick={() => setNa({ ...na, picked: on ? na.picked.filter((p) => !(p.employee_id === x.employee_id && p.payroll_co_on_site_id === x.payroll_co_on_site_id))
                              : [...na.picked.filter((p) => p.employee_id !== x.employee_id), x] })}>{on ? "X" : ""}</td>
                        <td>{x.name}</td><td>{x.payroll}</td><td>{x.city}</td><td>{x.cell}</td>
                      </tr>); })}</tbody></table>
              </div>
            </div>
            <div className="axs-dialogactions"><button type="button" className="axs-btn" onClick={() => setNaPick(null)}>OK</button></div>
          </div>
        </div>
      )}

      <Dialog name="delete" title="Delete" alert actions={<>
        <button type="button" className="axs-btn" onClick={runDelete}>Yes</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>No</button></>}>
        Delete the {selected.size} selected assignment{selected.size === 1 ? "" : "s"} for week ending {data?.week_ending}?
      </Dialog>

      <Dialog name="future" title="Delete Future Assignments" actions={<>
        <span>Select:</span>
        <button type="button" className="axs-btn" onClick={() => setFuturePick(new Set(future.map((f) => f.tracking_id)))}>All</button>
        <button type="button" className="axs-btn" onClick={() => setFuturePick(new Set())}>Clear</button>
        <button type="button" className="axs-btn" onClick={runDeleteFuture}>Delete Selected Assignments</button>
        <button type="button" className="axs-btn" onClick={() => { setDlg(""); setFuture([]); }}>Cancel</button></>}>
        <table className="axs-contacts">
          <thead><tr><th>Select</th><th>Employee</th><th>Week Ending</th><th>Customer</th><th>Job</th><th>Hours</th></tr></thead>
          <tbody>{future.map((f) => (
            <tr key={f.tracking_id}>
              <td className="wk-center" role="checkbox" aria-checked={futurePick.has(f.tracking_id)} aria-label={`Select future assignment ${f.tracking_id}`} style={{ cursor: "pointer" }}
                  onClick={() => setFuturePick((x) => { const n = new Set(x); if (n.has(f.tracking_id)) n.delete(f.tracking_id); else n.add(f.tracking_id); return n; })}>
                {futurePick.has(f.tracking_id) ? "Y" : ""}</td>
              <td>{f.employee}</td><td>{f.week_ending}</td><td>{f.customer}</td><td>{f.job}</td><td className="wk-num">{f.total_hours || ""}</td>
            </tr>))}</tbody>
        </table>
      </Dialog>

      <Dialog name="regular" title="Regular Hours" actions={<>
        <button type="button" className="axs-btn" onClick={() => {
          const r = rowById(regRow); const n = Number(regVal);
          setDlg("");
          if (r && regVal.trim() !== "" && !Number.isNaN(n)) save(r, { RegularHours: n });
        }}>OK</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <label>Regular Hours <input className="axs-input axs-white" style={{ width: 80 }} autoFocus value={regVal} onChange={(e) => setRegVal(e.target.value)} aria-label="Regular hours" /></label>
      </Dialog>

      <Dialog name="viewname" title="Save View" actions={<>
        <button type="button" className="axs-btn" onClick={() => { setDlg(""); saveCurrentSearch(viewName); }}>OK</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <label>View name <input className="axs-input axs-white" style={{ width: 200 }} autoFocus value={viewName} onChange={(e) => setViewName(e.target.value)} aria-label="View name" /></label>
      </Dialog>

      <Dialog name="end" title="End Job Assignment" actions={<>
        <button type="button" className="axs-btn" onClick={runEnd}>OK</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <label>Last day worked{" "}
          <select className="axs-combo" value={endDay} onChange={(e) => setEndDay(e.target.value)} aria-label="Last day worked">
            {DAYS.map((d) => <option key={d}>{d}</option>)}
          </select>
        </label>
      </Dialog>

      <Dialog name="transfer" title="Transfer Employee" actions={<>
        <button type="button" className="axs-btn" disabled={!xferCust || !xferProj} onClick={runTransfer}>OK</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <p className="axs-note">Moves the {selected.size} selected assignment{selected.size === 1 ? "" : "s"} to another customer and job for this week (Access: frmTransferEmployee).</p>
        <label>Customer{" "}
          <select className="axs-combo" value={xferCust} onChange={(e) => { setXferProj(""); setXferCust(e.target.value); }} aria-label="Transfer customer">
            <option value=""></option>
            {assigned.map((c) => <option key={c.CustomerID} value={c.CustomerID}>{c.name}</option>)}
          </select>
        </label>
        <label>Job{" "}
          <select className="axs-combo" value={xferProj} disabled={!xferCust} onChange={(e) => setXferProj(e.target.value)} aria-label="Transfer job">
            <option value=""></option>
            {xferProjects.map((p) => <option key={p.ProjectID} value={p.ProjectID}>{p.SiteName}</option>)}
          </select>
        </label>
      </Dialog>

      <Dialog name="onsite" title="Employees On Site Per Week Report" actions={<>
        <button type="button" className="axs-btn" onClick={() => onsite && openPrintView(`Employees On Site Per Week - Week Ending ${onsite.week_ending}`,
          ["Week Ending", "Payroll", "Last", "First", "MI", "Customer", "Salesman", "THW", "FWA", "Cell #", "Job"],
          onsite.rows.map((x) => [x.week_ending, x.payroll, x.last, x.first, x.mi, x.customer, x.salesman, x.thw, x.fwa, x.cell, x.job]))}>Export View</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Ok</button></>}>
        {onsite && (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <label>Payroll Company{" "}
              <select className="axs-combo" aria-label="Payroll company filter" value={onsite.rows.length && onsite.payroll_cos.find((pc) => onsite.rows.every((x) => x.payroll === pc.initials))?.id || ""}
                      onChange={(e) => openOnsite(e.target.value ? Number(e.target.value) : undefined)}>
                <option value="">(all)</option>
                {onsite.payroll_cos.map((pc) => <option key={pc.id} value={pc.id}>{pc.initials} — {pc.name}</option>)}
              </select>
              <span style={{ marginLeft: 12 }}>Week Ending Friday {onsite.week_ending} — {onsite.rows.length} employee{onsite.rows.length === 1 ? "" : "s"}</span>
            </label>
            <div style={{ maxHeight: 380, overflow: "auto" }}>
              <table className="axs-contacts">
                <thead><tr><th>Payroll</th><th>Last</th><th>First</th><th>MI</th><th>Customer</th><th>Salesman</th><th>THW</th><th>FWA</th><th>Cell #</th><th>Job</th></tr></thead>
                <tbody>{onsite.rows.map((x, i) => (
                  <tr key={i}><td>{x.payroll}</td><td>{x.last}</td><td>{x.first}</td><td>{x.mi}</td><td>{x.customer}</td><td>{x.salesman}</td>
                    <td className="wk-num">{x.thw}</td><td>{x.fwa}</td><td>{x.cell}</td><td>{x.job}</td></tr>))}</tbody>
              </table>
            </div>
          </div>
        )}
      </Dialog>

      {dirRates && (
        <AccessWindow form={FORMS.frmTrackingDirectionsRates} onClose={() => setDirRates(null)} binds={{
          // Wingdings: "C" = thumbs up (green), "D" = thumbs down (red)
          Label11: { cap: "\u{1F44D}", fg: "#00a000" }, Label12: { cap: "\u{1F44E}", fg: "#ff0000" },
          Label13: { cap: "\u{1F44E}", fg: "#ff0000" }, Label14: { cap: "\u{1F44E}", fg: "#ff0000" },
          sfrTrackingDirectionsRatesHolding: { node: <Datasheet form={FORMS.frmTrackingDirectionsRatesHolding} rows={dirRates.rows}
                                                                rowKey="TrackingDirectionsRatesHoldingID" height={392} /> },
          cmdOK: { disabled: !dirRates.okEnabled, onClick: async () => {
            const ids = dirRates.ids; setDirRates(null);
            try {
              const r = await api.sendDirections({ week, customer_id: customerId === "" ? null : Number(customerId),
                project_id: projectId === "" ? null : Number(projectId), tracking_ids: ids });
              load(week, customerId, projectId); setMsgTitle(r.title); setMsg(r.message);
            } catch (e) { setMsgTitle("Send Directions"); setMsg(describeError(e)); }
          } },
          cmdCancel: { onClick: () => setDirRates(null) },
          cmdHelp: { onClick: () => openHelp("Employee Rates for Directions") },   // =OpenHelpTopics("Employee Rates for Directions")
        }} />
      )}
      {tsHist !== null && <TSHistory key={tsHist} employeeId={tsHist} onClose={() => setTsHist(null)} editable={canEdit}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }}
        askPass={(failTitle, run) => { setPassCode(""); setPassAsk({ title: "Requires Pass Code", failTitle, run: async (code: string) => {
          try { await api.checkPassCode(code); run(); } catch (e) { setMsgTitle(failTitle); setMsg(describeError(e)); } } }); }}
        onOpenTimesheet={async (tid) => {   // txtHLinkTimesheetCV_DblClick: FollowHyperlink (the uploaded copy of the timesheet)
          try { const { blob } = await downloadFile(`/api/menu/documents/tracking/${tid}/timesheet`); window.open(URL.createObjectURL(blob), "_blank"); }
          catch (e) { setMsg(describeError(e)); } }} />}
      {shortcuts && (
        // DoCmd.MoveSize 11520, 3000, 6480, 10000 (twips) - a datasheet with the one visible column "Shortcuts" (5400 twips)
        <div className="axs-overlay" onClick={() => setShortcuts(null)} style={{ background: "transparent", zIndex: 1800 }}>
          <div className="axf-window" role="dialog" aria-label="Shortcuts" onClick={(e) => e.stopPropagation()}
               style={{ position: "fixed", left: 768, top: 200, width: 432, height: 667, margin: 0 }}>
            <div className="axf-titlebar"><span>{" "}</span>
              <button type="button" aria-label="Close" className="axf-x" onClick={() => setShortcuts(null)}>✕</button></div>
            <div className="axf-ds" style={{ height: 630 }}>
              <table className="axf-dstable"><thead><tr><th className="axf-sel" /><th style={{ width: 360 }}>Shortcuts</th></tr></thead>
                <tbody>{shortcuts.map((s) => (
                  <tr key={s.ShortcutID}><td className="axf-sel" />
                    <td style={{ cursor: "pointer" }} onClick={() => {   // txtShortcutObjectTitle_Click -> OpenShortcut, close, Forms("frmTrackingEdit").Requery
                      const to = ({ frmEmployeeSearch3: "/employees/search", frmCustomerSearch: "/customers", frmProjectSearch: "/projects",
                        frmAccountsReceivableSearch: "/accounts-receivable", frmAllContactsSearch: "/search" } as Record<string, string>)[s.ShortcutObjectName ?? ""];
                      setShortcuts(null); load(week, customerId, projectId);
                      if (to) router.push(to);
                      else { setMsgTitle("OpenShortcut()"); setMsg(`'${s.ShortcutObjectTitle ?? ""}' opens the Access ${(s.ShortcutType ?? "form").toLowerCase()} ${s.ShortcutObjectName ?? ""}, which is not on the website yet.`); }
                    }}>{s.ShortcutObjectTitle ?? ""}</td></tr>))}
                </tbody></table>
              <div className="axf-recnav">Record: 1 of {shortcuts.length}</div>
            </div>
          </div>
        </div>
      )}
      {/* Help / Shortcuts open above whichever window called them (the office opens them as pop-ups) */}
      {helpOpen !== null && <div style={{ position: "relative", zIndex: 1800 }}><HelpTopics key={helpOpen} objectName={helpOpen} onClose={() => setHelpOpen(null)} editable={canEdit}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={(title, text, onYes) => setAsk({ title, text, onYes })} /></div>}
      {drafts.map((d, i) => <OutlookMessage key={d.id} draft={d} index={i} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }}
        onDone={() => setDrafts((d0) => d0.filter((x) => x.id !== d.id))} />)}
      {comments && (
        <AccessWindow form={FORMS.frmComments} onClose={() => setComments(null)} binds={{
          lblComments: { cap: comments.label },
          txtComments: { node: <textarea aria-label="txtComments" value={comments.text} onChange={(e) => setComments({ ...comments, text: e.target.value })}
                                         style={{ width: "100%", height: "100%", boxSizing: "border-box", resize: "none", border: 0, font: "inherit" }} /> },
          cmdOK: { onClick: () => { const c = comments; setComments(null); c.onOk(c.text.trim()); } },
          cmdCancel: { onClick: () => setComments(null) },
          cmdHelp: { onClick: () => openHelp("Comments") },
        }} />
      )}
      {kick && <KickbacksProcess key={kick} kind={kick} onClose={() => setKick(null)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }}
        ask={(title, text, onYes, onNo) => setAsk({ title, text, onYes, onNo })} />}
      {refInv && <ReferralInvoicesSent week={week || null} onClose={() => setRefInv(false)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }}
        ask={(title, text, onYes) => setAsk({ title, text, onYes })} />}
      {hunterImport && <ImportUpdateHunter onClose={() => setHunterImport(false)} msg={(t, title, next) => { setMsgTitle(title ?? ""); setMsg(t); if (next) msgNext.current = next; }}
        ask={(title, text, onYes, onNo) => setAsk({ title, text, onYes, onNo })} />}
      {carrierImport && <ImportEmployeeCarriers onClose={() => setCarrierImport(false)} msg={(t, title, next) => { setMsgTitle(title ?? ""); setMsg(t); if (next) msgNext.current = next; }}
        ask={(title, text, onYes, onNo) => setAsk({ title, text, onYes, onNo })} />}
      {importKind && <ImportProcess key={importKind} kind={importKind} onClose={() => setImportKind(null)} msg={(t, title, next) => { setMsgTitle(title ?? ""); setMsg(t); if (next) msgNext.current = next; }}
        ask={(title, text, onYes, onNo) => setAsk({ title, text, onYes, onNo })} />}
      {editSalesman && <EditSalesmanReport onClose={() => setEditSalesman(false)} editable={canEdit}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={(title, text, onYes) => setAsk({ title, text, onYes })}
        onOpenCustomer={(cid) => router.push(`/customers/${cid}`)} />}
      {ihProblems && (
        <div className="axs-overlay" onClick={() => setIhProblems(null)}>
          <div className="axf-window" role="dialog" aria-label="qryTrackingExportImportHours_Problems" onClick={(e) => e.stopPropagation()}>
            <div className="axf-titlebar"><span>qryTrackingExportImportHours_Problems</span>
              <button type="button" aria-label="Close" className="axf-x" onClick={() => setIhProblems(null)}>✕</button></div>
            <div className="axf-ds" style={{ maxHeight: 480, overflow: "auto" }}>
              <table className="axf-dstable"><thead><tr>{ihProblems.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                <tbody>{ihProblems.rows.map((r, i) => <tr key={i}>{ihProblems.columns.map((c) => <td key={c}>{c === "WeekEndingDate" ? generalDateTime(r[c] as string | null) : String(r[c] ?? "")}</td>)}</tr>)}</tbody>
              </table>
              <div className="axf-recnav">Record: 1 of {ihProblems.rows.length}</div>
            </div>
          </div>
        </div>
      )}
      {custMenu && <CustomerMenu key={`${custMenu.week}|${custMenu.rev ?? 0}`} week={custMenu.week} hidden={!custMenu.visible} onClose={() => setCustMenu(null)}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }}
        ask={(title, text, onYes) => setAsk({ title, text, onYes })}
        askPass={(failTitle, run) => { setPassCode(""); setPassAsk({ title: "Requires Pass Code", failTitle, run: async (code: string) => {
          try { await api.checkPassCode(code); run(code); } catch (e) { setMsgTitle(failTitle); setMsg(describeError(e)); } } }); }}
        onOpenTracking={(cid) => { setCustMenu((c) => c && { ...c, visible: false }); setProjectId(""); setCustomerId(cid); }} />}
      {emailTpl && <EmailTemplates onClose={() => setEmailTpl(false)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk} />}
      {staffNotes && <OfficeStaffNotes onClose={() => setStaffNotes(false)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk}
        wccRev={wccRev} onWccRates={async (n, args) => {   // =OpenWccRatesHolding(N): FeaturePermission(me, "frmOfficeStaffNotes", "txtWccTracking", True)
          try {
            if (!(await api.featurePermission("frmOfficeStaffNotes", "txtWccTracking")).ok) {
              setMsgTitle("Cannot Open"); setMsg("You do not have permission to use this feature."); return;
            }
            void n; setWccRates({ args, fromNotes: true });   // OpenArgs "frmOfficeStaffNotes|N"
          } catch (e) { setMsgTitle("OpenWccRatesHolding()"); setMsg(describeError(e)); }
        }} />}
      {wccRates && <div style={{ position: "relative", zIndex: 1700 }}><WccRatesEdit openArgs={wccRates.args}
        onClose={() => { if (wccRates.fromNotes) setWccRev((r) => r + 1); setWccRates(null); }}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={(title, text, onYes) => setAsk({ title, text, onYes })}
        askPass={(failTitle, run) => { setPassCode(""); setPassAsk({ title: "Requires Pass Code", failTitle, run: async (code: string) => {
          try { await api.checkPassCode(code); run(code); } catch (e) { setMsgTitle(failTitle); setMsg(describeError(e)); } } }); }} /></div>}
      {quickSearch && <EmployeeQuickSearch onClose={() => setQuickSearch(false)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }}
        onOpenTracking={(w, cid) => { setWeek(w); setDateDraft(null); setProjectId(""); setCustomerId(cid ?? ""); }}
        onOpenEmployee={(eid) => router.push(`/employees/${eid}`)} onNewEmployee={() => router.push("/employees/new")} />}
      {empMenu && <EmployeeMenu week={week} focusCell={empMenu.focusCell} onClose={() => setEmpMenu(null)}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }}
        onOpenTracking={(w, cid) => { setWeek(w); setDateDraft(null); setProjectId(""); setCustomerId(cid); }}   // OpenTracking: txtAssignDate, then the customer
        onOpenEmployee={(eid) => router.push(`/employees/${eid}`)} />}

      {passAsk && (
        <div className="axs-overlay" style={{ zIndex: 1990 }}>
          <div className="axs-dialog" role="dialog" aria-label={passAsk.title}>
            <div className="axs-dialogtitle">{passAsk.title}</div>
            <div className="axs-dialogbody">Enter the pass code:<br />
              <input className="axs-input axs-white" style={{ width: 260 }} aria-label="Enter the pass code" autoFocus value={passCode}
                     onChange={(e) => setPassCode(e.target.value)}
                     onKeyDown={(e) => { if (e.key === "Enter") { const p = passAsk; setPassAsk(null); p.run(passCode); } }} /></div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={() => { const p = passAsk; setPassAsk(null); p.run(passCode); }}>OK</button>
              <button type="button" className="axs-btn" onClick={() => setPassAsk(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {(err || msg) && (
        <div className="axs-overlay" style={{ zIndex: 2000 }} onClick={closeMsg}>
          <div className="axs-dialog" onClick={(e) => e.stopPropagation()} role="alertdialog" aria-label="Microsoft Access">
            <div className="axs-dialogtitle">{(!err && msgTitle) || "Microsoft Access"}</div>
            <div className="axs-dialogbody" style={{ whiteSpace: "pre-wrap" }}>{err || msg}</div>
            <div className="axs-dialogactions"><button type="button" className="axs-btn" onClick={closeMsg}>OK</button></div>
          </div>
        </div>
      )}

      {sent && (
        <SentForm key={`${sent.kind}|${sent.week}`} kind={sent.kind} week={sent.week} hidden={!sent.visible} onClose={() => setSent(null)}
          msg={setMsg} ask={setAsk} askDateTime={askDateTime}
          schedule={{ showRates, showCell, notes: schedNotes, onPickNotes: () => setSent((x) => x && { ...x, visible: false }) }}
          onOpenTracking={(cid) => { setSent(null); setWeek(sent.week); setCustomerId(cid); setProjectId(""); }} />
      )}
      {notesFor != null && (
        <div style={{ position: "relative", zIndex: 1700 }}>   {/* the modal notes form opens ON TOP of the search window that called it */}
        <EmployeeNotesEdit key={`${notesFor}|${notesCall}`} employeeId={notesFor} callingForm={notesCall} screenCustomerId={customerId === "" ? null : Number(customerId)}
          screenWeek={week} msg={setMsg} ask={setAsk} onClose={(edited) => { setNotesFor(null); if (edited) { if (notesCall === "frmTrackingEditHolding") load(week, customerId, projectId); else setVwsTick((n) => n + 1); } setNotesCall("frmTrackingEditHolding"); }} />
        </div>
      )}
      {xfer && customerId !== "" && (
        <TransferForm week={week} customerId={Number(customerId)} customers={customers} msg={setMsg} onClose={() => setXfer(false)}
          onDone={() => { setXfer(false); load(week, customerId, projectId); }} />
      )}
      {eos && <OnSiteSearch key={eos.week} week={eos.week} hidden={!eos.visible} onClose={() => setEos(null)} msg={setMsg} />}
      {wpr && <WccPayrollReport key={wpr.week} week={wpr.week} onClose={() => setWpr(null)} ask={setAsk}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t.replace(/\r\n/g, "\n")); }} />}
      {crs && (
        <ContractSearch key={crs.week} week={crs.week} hidden={!crs.visible} onClose={() => setCrs(null)} msg={setMsg} ask={setAsk}
          onGoTo={(w, cid) => { setCrs((c) => c && { ...c, visible: false }); setWeek(w); setCustomerId(cid); setProjectId(""); }} />
      )}
      {aes && (
        <AssignedSearch key={`${aes.mode}|${aes.date}`} mode={aes.mode} assignDate={aes.date} hidden={!aes.visible}
          onClose={() => setAes(null)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk}
          onGoTo={(w, cid) => {   // txtWeekEndingDate_DblClick: txtAssignDate, cboCustomerSelectDropDown, SetFocus on This Week
            setAes((a) => a && { ...a, visible: false }); setWeek(w); setCustomerId(cid); setProjectId("");
          }} />
      )}
      {mjb && <MultipleJobs key={mjb.date} week={mjb.date} onClose={() => setMjb(null)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk} />}
      {recWin && <RecordWindow key={`${recWin.kind}|${recWin.id ?? ""}`} kind={recWin.kind} id={recWin.id} onClose={() => setRecWin(null)} />}
      {ede && <EmployeeDataEntry key={ede.id} employeeId={ede.id} ids={ede.ids} onClose={() => setEde(null)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} onWorkHistory={(id) => setWhOpen({ employeeId: id })} />}
      {whOpen && <AssignedSearch key={`wh|${whOpen.employeeId}`} mode="Employee Work History" employeeId={whOpen.employeeId} assignDate={week} onClose={() => setWhOpen(null)}
        msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk} onGoTo={(w, cid) => { setWhOpen(null); setWeek(w); setCustomerId(cid); setProjectId(""); }} />}
      {vws && <ViewSearch key={vws.kind} kind={vws.kind} week={week} onClose={() => setVws(null)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk} reloadTick={vwsTick} onNotes={(id, history) => { setNotesCall(history ? "frmEmployeeReviewSearchHolding_All" : "frmEmployeeReviewSearchHolding"); setNotesFor(id); }}
        onGoTo={(to) => window.open(to.type === "customer" ? `/customers/${to.id}` : `/employees/${to.id}`, "_blank")} />}
      {hrp && <HoursReport key={hrp.kind} kind={hrp.kind} onClose={() => setHrp(null)} msg={setMsg} onGoTo={(id) => window.open(`/employees/${id}`, "_blank")} />}
      {rps && <ReportSearch key={rps.kind} kind={rps.kind} onClose={() => setRps(null)} msg={setMsg}
        onGoTo={(k, id) => { if (k === "customer") window.open(`/customers/${id}`, "_blank"); else window.open(`/employees/${id}`, "_blank"); }} />}
      {wks && <WeekSearch key={`${wks.kind}|${wks.date}`} kind={wks.kind} week={wks.date} onClose={() => setWks(null)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk}
        onGoTo={(to) => { if (to.type === "customer") window.open(`/customers/${to.id}`, "_blank"); else if (to.type === "employee") window.open(`/employees/${to.id}`, "_blank");
          else if (to.week) { setWks(null); setWeek(to.week); setCustomerId(to.customerId ?? ""); setProjectId(""); } }} />}
      {hrs && (
        <HoursSearch key={`${hrs.kind}|${hrs.date}`} kind={hrs.kind} assignDate={hrs.date} thisWeekCustomerId={customerId ? Number(customerId) : null} onClose={() => setHrs(null)} msg={(t, title) => { setMsgTitle(title ?? ""); setMsg(t); }} ask={setAsk}
          onGoTo={(w, cid) => { setHrs(null); setWeek(w); setCustomerId(cid); setProjectId(""); }} />
      )}
      {ask && (
        <div className="axs-overlay" style={{ zIndex: 1900 }}>
          <div className="axs-dialog" role="alertdialog" aria-label={ask.title}>
            <div className="axs-dialogtitle">{ask.title}</div>
            <div className="axs-dialogbody" style={{ whiteSpace: "pre-wrap" }}>{ask.text}</div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={() => { const a = ask; setAsk(null); a.onYes(); }}>Yes</button>
              <button type="button" className="axs-btn" onClick={() => { const a = ask; setAsk(null); a.onNo?.(); }}>No</button>
            </div>
          </div>
        </div>
      )}

      {hdrMenu && (   /* the datasheet column-header shortcut menu */
        <div className="axs-overlay" style={{ background: "transparent", zIndex: 1500 }} onClick={() => setHdrMenu(null)} onContextMenu={(e) => { e.preventDefault(); setHdrMenu(null); }}>
          <div className="wk-ctxmenu" role="menu" style={{ left: hdrMenu.x, top: hdrMenu.y }} onClick={(e) => e.stopPropagation()}>
            <button type="button" role="menuitem" onClick={() => { setLayout((l) => l && l.map((c) => c.column === hdrMenu.ctl ? { ...c, hidden: true } : c)); setHdrMenu(null); }}>Hide Fields</button>
            <button type="button" role="menuitem" onClick={() => { setHdrMenu(null); setUnhide(true); }}>Unhide Fields...</button>
          </div>
        </div>
      )}

      {unhide && layout && (
        <div className="axs-overlay" style={{ zIndex: 1500 }}>
          <div className="axs-dialog" role="dialog" aria-label="Unhide Columns">
            <div className="axs-dialogtitle">Unhide Columns</div>
            <div className="axs-dialogbody" style={{ maxHeight: 380, overflow: "auto" }}>
              {[...layout].sort((a, b) => a.order - b.order).map((c) => (
                <label key={c.column} style={{ display: "block" }}>
                  <input type="checkbox" aria-label={`Show ${c.label || c.column}`} checked={!c.hidden}
                         onChange={(e) => setLayout((l) => l && l.map((x) => x.column === c.column ? { ...x, hidden: !e.target.checked } : x))} />{" "}
                  {(c.label || "").trim() || c.column}
                </label>))}
            </div>
            <div className="axs-dialogactions"><button type="button" className="axs-btn" onClick={() => setUnhide(false)}>Close</button></div>
          </div>
        </div>
      )}

      {noteAsk && (   /* SaveDatasheetColumnInfo: InputBox("Enter Note:", "Save View") for a new view */
        <div className="axs-overlay" style={{ zIndex: 1900 }}>
          <div className="axs-dialog" role="dialog" aria-label="Save View">
            <div className="axs-dialogtitle">Save View</div>
            <div className="axs-dialogbody">
              <label>Enter Note: <input className="axs-input axs-white" aria-label="Enter Note" autoFocus value={noteAsk.note}
                                        onChange={(e) => setNoteAsk({ ...noteAsk, note: e.target.value })} style={{ width: 240 }} /></label>
            </div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={async () => {
                const a = noteAsk; setNoteAsk(null);
                try { await api.saveDatasheetView(HOLD_FORM, a.name, layout ?? [], a.note.trim() || null); loadViewList(); setDsView(a.name); }
                catch (e) { setMsg(describeError(e)); }
              }}>OK</button>
              <button type="button" className="axs-btn" onClick={async () => {   // Cancel returns "" - Access saves with no note
                const a = noteAsk; setNoteAsk(null);
                try { await api.saveDatasheetView(HOLD_FORM, a.name, layout ?? [], null); loadViewList(); setDsView(a.name); }
                catch (e) { setMsg(describeError(e)); }
              }}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {s2Win && (
        <AccessWindow form={FORMS.frmEmployeeS2NotesEdit} onClose={() => setS2Win(null)} binds={{
          cmdHelp: { onClick: () => openHelp("S2 Notes") },   // =OpenHelpTopics("S2 Notes")
          cmdDelete: { onClick: () => {
            if (!s2Win.notes.length) return;
            if (!s2Win.sel.size) { setMsg("Please use your mouse to select some records.  Click on the gray bar(s) to the left of the record(s) that you wish to delete."); return; }
            setAsk({ title: "Delete?", text: "Are you sure that you want to delete the selected records?", onYes: async () => {
              try { await api.s2NotesDelete([...s2Win.sel]); await openS2Notes(s2Win.employee_id); } catch (e) { setMsg(describeError(e)); }
            } });
          } },
          sfrEmployeeS2Notes: { node: (
            <Datasheet form={FORMS.frmEmployeeS2Notes} rows={s2Win.notes} rowKey="EmployeeS2NoteID" height={392}
                       selectedKey={s2Win.cur} onRow={(r) => setS2Win({ ...s2Win, cur: Number(r.EmployeeS2NoteID) })}
                       selectorClick={(r) => { const id = Number(r.EmployeeS2NoteID); const n = new Set(s2Win.sel); if (n.has(id)) n.delete(id); else n.add(id); setS2Win({ ...s2Win, sel: n }); }}
                       marked={s2Win.sel}
                       cell={(col, r) => col.src === "EmployeeS2Note" && editable ? (
                         <input aria-label={`S2 note ${r.EmployeeS2NoteID}`} className="axs-hoursinput axs-left" defaultValue={(r.EmployeeS2Note as string) ?? ""}
                                onBlur={async (e) => { if (e.target.value === ((r.EmployeeS2Note as string) ?? "")) return;
                                  try { await api.s2NoteUpdate(Number(r.EmployeeS2NoteID), e.target.value); await openS2Notes(s2Win.employee_id, Number(r.EmployeeS2NoteID)); } catch (er) { setMsg(describeError(er)); } }} />
                       ) : undefined} />) },
        }} />
      )}

      {gradeRow !== null && (
        <div className="axs-overlay">
          <div className="axs-dialog" role="dialog" aria-label="Grade Change">
            <div className="axs-dialogtitle">Grade Change</div>
            <div className="axs-dialogbody">
              <input className="axs-input axs-white" aria-label="Grade change value" autoFocus maxLength={8} value={gradeVal}
                     onChange={(e) => setGradeVal(e.target.value)} style={{ width: 120 }} />
            </div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={async () => {
                const id = gradeRow; setGradeRow(null);
                try { const g = await api.gradeChange(id, gradeVal.trim() || null); if (g.notice) setMsg(g.notice); load(week, customerId, projectId); }
                catch (e) { setMsg(describeError(e)); }
              }}>OK</button>
              <button type="button" className="axs-btn" onClick={() => setGradeRow(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {hist && (
        <AccessWindow form={FORMS.frmHistoryUpdate} onClose={() => setHist(null)} binds={{
          cmdHelp: { onClick: () => openHelp("History Update") },   // =OpenHelpTopics("History Update")
          cmdUpdate: { onClick: saveHistoryUpdate },
          txtEmLastName: { value: hist.EmLastName as string }, txtEmFirstName: { value: hist.EmFirstName as string },
          txtEmMiddle: { value: hist.EmMiddle as string }, txtSiteName: { value: hist.SiteName as string },
          txtSiteState: { value: hist.SiteState as string },
          cboWCC: { selected: histVals.WCC ?? "", options: [{ value: "", label: "" }, ...hist.wccs.map((w) => ({ value: w.wcc, label: `${w.wcc} - ${w.desc}` }))], onSelect: histWcc },
          ...Object.fromEntries(["WCCDesc", "Grade", "WccTracking", "WccCode", "PayRate", "OTPayRate", "BillRate", "BillRateOT",
            "CoExpHealthInsPerHr", "CoExpTravelPerHr", "CoExpSchoolingPerHr", "CoExpToolsPerHr", "CoExpSpare1PerHr", "CoExpSpare2PerHr",
            "CoExpParkingPerHr", "AgencyReferralRatePerHr", "EmployeeReferralRatePerHr"].map((k) =>
            [`txt${k}`, { input: { value: histVals[k] ?? "", onChange: (v: string) => setHistVals((x) => ({ ...x, [k]: v })) } }])),
          txtGradeChange: { input: { value: histVals.GradeChange ?? "", onChange: (v: string) => setHistVals((x) => ({ ...x, GradeChange: v })),
            onCommit: () => histGradeChange(histVals.GradeChange ?? "") } },
        }} />
      )}

      {infoPop && (
        <AccessWindow form={FORMS.frmInfo} onClose={() => setInfoPop(null)} binds={{
          lblInfo: { cap: infoPop.text.replace(/\r\n/g, "\n") },
          cmdCopyCustomerJob: { onClick: () => { const l = infoPop.text.split("\r\n"); navigator.clipboard?.writeText(`${l[0] ?? ""} - ${l[1] ?? ""}`).catch(() => {}); setInfoPop(null); } },
          cmdEmployeesOnJob: { onClick: async () => { try { setEoj(await api.employeesOnJob(infoPop.project_id, week)); } catch (e) { setMsg(describeError(e)); } } },
          cmdHelp: { onClick: () => openHelp("Job Info") },   // =OpenHelpTopics("Job Info")
        }} />
      )}

      {eoj && (
        <AccessWindow form={FORMS.frmEmployeesOnJob} onClose={() => setEoj(null)} binds={{
          txtSiteName: { value: eoj.site_name },
          txtCountOfEmployees: { value: eoj.names.length },
          cmdHelp: { onClick: () => openHelp("Employees on Job") },   // =OpenHelpTopics("Employees on Job")
        }}>
          <div style={{ padding: "0 8px 8px", font: "11pt Calibri, Carlito, sans-serif" }}>{eoj.names.map((n) => <div key={n}>{n}</div>)}</div>
        </AccessWindow>
      )}

      {dat && (
        <AccessWindow form={FORMS.frmDateAndTime} title={dat.title} onClose={() => setDat(null)} binds={{
          txtDate: { input: { type: "date", value: dat.date, onChange: (v: string) => setDat({ ...dat, date: v }) } },
          txtDay: { value: dat.date ? new Date(`${dat.date}T00:00:00`).toLocaleDateString("en-US", { weekday: "long" }) : "" },
          cboTimeID: { selected: String(dat.time_id), options: dat.times.map((t) => ({ value: String(t.id), label: t.time })), onSelect: (v: string) => setDat({ ...dat, time_id: Number(v) }) },
          lblDefaultDate: { hidden: !(dat.date === dat.default_date && dat.time_id === dat.default_time_id) },
          lblDefaultTimeID: { hidden: !(dat.date === dat.default_date && dat.time_id === dat.default_time_id) },
          cmdUseDefaults: { onClick: () => setDat({ ...dat, date: dat.default_date, time_id: dat.default_time_id }) },
          cmdCancel: { onClick: () => setDat(null) },
          cmdHelp: { onClick: () => openHelp("Date and Time") },   // =OpenHelpTopics("Date and Time")
          cmdOK: { onClick: async () => {
            if (!dat.date) { setMsg("Please enter a Date."); return; }
            const t = dat.times.find((x) => x.id === dat.time_id)?.time ?? "";
            try { await api.saveDateTime(dat.title.startsWith("Verify") ? "verify" : "invoice", dat.date, dat.time_id); } catch { /* the remembered value is a convenience */ }
            const ok = dat.onOk; const d = dat.date; setDat(null); ok(d, t);
          } },
        }} />
      )}

      {certDlg && (
        <div className="axs-overlay" onClick={() => setCertDlg(null)}>
          <div className="axs-dialog" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={certDlg.title}>
            <div className="axs-dialogtitle">{certDlg.title}</div>
            <div className="axs-dialogbody">
              {certDlg.items.length === 0 ? <span>No problems for week ending {data?.week_ending}.</span> : (
                <table className="axs-contacts">
                  <thead><tr><th>{certDlg.title.startsWith("Job App") ? "Employee" : "Customer"}</th><th>{certDlg.title.startsWith("Job App") ? "Status" : "Date"}</th></tr></thead>
                  <tbody>{certDlg.items.map((it, i) => <tr key={i}><td>{it.name}</td><td>{it.date ?? "—"}</td></tr>)}</tbody>
                </table>
              )}
            </div>
            <div className="axs-dialogactions"><button type="button" className="axs-btn" onClick={() => setCertDlg(null)}>OK</button></div>
          </div>
        </div>
      )}

      <Dialog name="copyfwd" title="Copy Tracking Forward" actions={<>
        <button type="button" className="axs-btn" disabled={sendBusy || !cfPreview || cfPreview.target_locked}
                onClick={async () => {
                  if (!cfPreview) return;
                  setSendBusy(true);
                  try {
                    const r = await api.copyForward(week, cfPreview.inactive_customers.length > 0);
                    setDlg("");
                    setMsg(`Copy Forward: ${r.copied} assignment(s) copied to week ending ${r.to_week}`
                      + (r.skipped_existing ? `; ${r.skipped_existing} already there` : "")
                      + (r.employees_freed ? `; ${r.employees_freed} ended employee(s) set Available` : "") + ".");
                    setCustomerId(""); setProjectId("");
                    setWeek(r.to_week);
                    router.replace(`/tracking/week?week=${r.to_week}`);
                  } catch (e) { setMsg(describeError(e)); } finally { setSendBusy(false); }
                }}>Copy Forward</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button>
      </>}>
        {cfPreview && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <table className="axs-contacts">
              <thead><tr><th></th><th>Week Ending Friday</th><th>Week</th><th>Year</th></tr></thead>
              <tbody>
                <tr><td><b>From</b></td><td>{cfPreview.from_week}</td><td>{cfPreview.from_assign_week}</td><td>{cfPreview.from_assign_year}</td></tr>
                <tr><td><b>To</b></td><td>{cfPreview.to_week}</td><td>{cfPreview.to_assign_week}</td><td>{cfPreview.to_assign_year}</td></tr>
              </tbody>
            </table>
            <span>{cfPreview.will_copy} assignment(s) will copy forward
              {cfPreview.already_in_target ? `; ${cfPreview.already_in_target} already exist in the target week and are skipped` : ""}
              {cfPreview.ended_employees_to_free ? `; ${cfPreview.ended_employees_to_free} ended employee(s) will be set Available` : ""}.</span>
            {cfPreview.inactive_customers.length > 0 && (
              <span className="axs-note">These customers are set to &apos;InActive&apos;.  Their assignments will not copy forward:{" "}
                {cfPreview.inactive_customers.join(", ")}.  Continue?</span>
            )}
            {cfPreview.target_locked && <span className="axs-note">The target week is locked (Lock Weeks) — unlock it first.</span>}
            <span className="axs-note">Rates, grades, WCC, Semus, S2 and the other assignment fields carry over; day hours,
              day flags and notes start fresh — exactly the Access qryTracking_Append_CopyTrackingForward.</span>
          </div>
        )}
      </Dialog>

      <Dialog name="autotext" title="Hours/Timesheet Text" actions={<>
        <button type="button" className="axs-btn" disabled={sendBusy} onClick={runAutoText}>Send</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button>
      </>}>
        <p>Texts {selected.size} selected employee(s) their hours at their text-message address
          (tblEmployee.TextMsgAddress - SMS by e-mail gateway, like the Access Hrs AutoText).
          Employees without an address, or who do not allow time texts, are skipped and listed.</p>
        <label style={{ display: "block", marginTop: 6 }}>Message (the Access time-text template; the [bracketed] fields fill per employee):</label>
        <textarea className="axs-input axs-white" aria-label="AutoText template" rows={4} style={{ width: "100%", marginTop: 4 }}
                  value={autoTemplate} onChange={(e) => setAutoTemplate(e.target.value)} />
      </Dialog>

      <Dialog name="contracts" title="Contracts" actions={<button type="button" className="axs-btn" onClick={() => setDlg("")}>OK</button>}>
        <p className="axs-note">Customers assigned this week without a contract on file (tblCustomer.ContractOnFile — the Access Contracts check).</p>
        {contractProblems.length === 0 ? <span>Every assigned customer has a contract on file.</span> : (
          <table className="axs-contacts">
            <thead><tr><th>Customer</th><th>Contract Date</th></tr></thead>
            <tbody>{contractProblems.map((c) => <tr key={c.CustomerID}><td>{c.name}</td><td>{c.contract_date ?? "—"}</td></tr>)}</tbody>
          </table>
        )}
      </Dialog>

      <Dialog name="report" title="Job Orders Report" actions={<>
        <button type="button" className="axs-btn" onClick={() => window.print()}>Print</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Close</button></>}>
        <div className="axs-printreport">
          <h3>Job Orders — Week Ending {data?.week_ending}</h3>
          {[...new Map(shown.map((r) => [r.job, shown.filter((x) => x.job === r.job)])).entries()].map(([job, rows]) => (
            <div key={job ?? ""}>
              <h4>{job}</h4>
              <table className="axs-contacts">
                <thead><tr><th>Employee</th><th>City</th><th>Cell #</th><th>Payroll Co</th></tr></thead>
                <tbody>{rows.map((r) => <tr key={r.tracking_id}><td>{`${r.first ?? ""} ${r.last ?? ""}`.trim()}</td><td>{r.city}</td><td>{r.cell}</td><td>{r.payroll_initials}</td></tr>)}</tbody>
              </table>
            </div>
          ))}
        </div>
      </Dialog>
    </div>
  );
}
