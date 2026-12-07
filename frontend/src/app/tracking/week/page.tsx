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
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import { api, describeError, downloadFile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ColSpec, VIEWS } from "./columns";
import "./week-access.css";

type Screen = Awaited<ReturnType<typeof api.trackingEditScreen>>;
type Row = Screen["rows"][number];
type Contact = { CustomerContactFName: string | null; CustomerContactLName: string | null; CustomerContactEmail: string | null; CustomerContactCell: string | null; CustomerContactOfficePhone: string | null };
type CustDetail = { contacts?: Contact[]; LaborRateAFrom?: number | null; LaborRateATo?: number | null; LaborRateBFrom?: number | null; LaborRateBTo?: number | null; BillRateOTMultiplier?: number | null };

const OFFICE = "Office-only field: its source column exists in the office SQL tblTracking but is not in the approved website mirror - shown empty, never faked. It can be added to the synchronization on request.";
const DAYS = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"] as const;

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
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [saving, setSaving] = useState<number | null>(null);
  const [filter, setFilter] = useState("");
  const [tab, setTab] = useState("Job Info");
  const [view, setView] = useState<"1" | "2" | "3" | "5">("1");
  const [custDetail, setCustDetail] = useState<CustDetail | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [dlg, setDlg] = useState<"" | "new" | "delete" | "end" | "transfer" | "onsite" | "cell" | "report" | "contracts" | "autotext" | "copyfwd">("");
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
  const [cellQ, setCellQ] = useState("");
  // saved searches (the Access multi-filter saved searches, stored in the web store)
  const [searches, setSearches] = useState<{ id: number; name: string; params: string }[]>([]);
  const [searchSel, setSearchSel] = useState("");
  // Schedule / Verify Hours send panels (the Access pagSchedule / pagVerifyHours)
  const [pickContacts, setPickContacts] = useState<Set<number>>(new Set());
  const [showRates, setShowRates] = useState(false);
  const [showCell, setShowCell] = useState(false);
  const [showHoursTS, setShowHoursTS] = useState(true);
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
  const openDoc = async (kind: string, label: string, entity: "customer" | "tracking" = "customer", id?: number) => {
    const entityId = entity === "customer" ? (customerId === "" ? null : customerId) : id ?? null;
    if (entityId === null) { setMsg(`Select the Assigned Cust first - the ${label} belongs to a customer, like Access.`); return; }
    try {
      const { blob } = await downloadFile(`/api/menu/documents/${entity}/${entityId}/${kind}`);
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) { setMsg(describeError(e)); }
  };

  /** Download an authenticated export (the Admin tab's Export Assignments buttons). */
  const downloadExport = async (query: string) => {
    try {
      const { blob, filename } = await downloadFile(`/api/menu/tracking-report?week=${week}${query}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      setMsg("");
    } catch (e) { setMsg(describeError(e)); }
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

  const contactEmails = () => (custDetail?.contacts ?? [])
    .filter((_, i) => pickContacts.has(i))
    .map((c) => c.CustomerContactEmail)
    .filter((e): e is string => !!e);

  const runSendSchedule = async (timesheet: boolean) => {
    if (customerId === "") { setMsg("Select an Assigned Customer and Date first (like the Access prompt)."); return; }
    const toSalesman = whoGroup === "salesmen";
    const recipients = toSalesman ? [] : contactEmails();
    if (!toSalesman && !recipients.length) { setMsg("Please select some customer contacts using the Select column.  Each contact must have an email address."); return; }
    setSendBusy(true);
    try {
      const r = await api.sendSchedule({ week, customer_id: customerId, recipients, to_salesman: toSalesman, include_rates: showRates, include_cell: showCell, timesheet });
      setMsg(`${timesheet ? "Timesheet" : "Manpower Schedule"} e-mailed to ${r.recipients.join(", ")} (${r.rows} assignments).`);
    } catch (e) { setMsg(describeError(e)); } finally { setSendBusy(false); }
  };

  const runSendVerify = async () => {
    if (customerId === "") { setMsg("Select an Assigned Customer and Date first (like the Access prompt)."); return; }
    if (!selected.size) { setMsg("Please select some employees before trying to send the Verify Hours report (the row selectors)."); return; }
    const recipients = contactEmails();
    if (!recipients.length) { setMsg("Please select some customer contacts using the Select column.  Each contact must have an email address."); return; }
    setSendBusy(true);
    try {
      const r = await api.sendVerifyHours({ week, customer_id: customerId, recipients, tracking_ids: [...selected], due: verifyDue });
      setMsg(`Verify Hours e-mailed to ${r.recipients.join(", ")} (${r.rows} employees${r.stamped ? `, ${r.stamped} stamped` : ""}).`);
      load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); } finally { setSendBusy(false); }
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

  const load = useCallback((w: string, c: number | "", p: number | "") => {
    api.trackingEditScreen({ week: w, customer_id: c === "" ? undefined : c, project_id: p === "" ? undefined : p })
      .then((d) => { setData(d); setErr(""); setSelected(new Set()); })
      .catch((e) => setErr(describeError(e)));
  }, []);

  useEffect(() => { load(week, customerId, projectId); }, [load, week, customerId, projectId]);

  // Customer detail for the Co Contacts and Bill Rates tabs (tblCustomerContacts + labor rates, mirrored).
  useEffect(() => {
    if (!["Co Contacts", "Bill Rates", "Schedule/Timesheet", "Verify Hours"].includes(tab) || customerId === "") { setCustDetail(null); return; }
    api.customer(customerId).then((c) => setCustDetail(c as unknown as CustDetail)).catch(() => setCustDetail({ contacts: [] }));
  }, [tab, customerId]);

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

  const openNew = async () => {
    if (!canEdit) { setMsg("This site is search-only: assignments are created in the office."); return; }
    if (customerId === "" || projectId === "") { setMsg("Select the Assigned Cust and Assigned Job first - the Access New assignment needs them too."); return; }
    if (!(await needEmployees())) return;
    setNewEmp(""); setNewPay(""); setNewBill(""); setDlg("new");
  };

  const createAssignment = async () => {
    if (!newEmp) return;
    try {
      await api.createTracking({ EmployeeID: Number(newEmp), CustomerID: customerId, ProjectID: projectId,
        WeekEndingDate: week, PayRate: Number(newPay) || 0, BillRate: Number(newBill) || 0 });
      setDlg(""); setMsg("");
      load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); }
  };

  const toggleSelect = (id: number) =>
    setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  const needSelection = (what: string) => {
    if (!canEdit) { setMsg(`This site is search-only: ${what} happens in the office.`); return false; }
    if (!selected.size) { setMsg(`Click the row selectors (left edge of the sheet) to pick the assignment(s) first - like the Access Selected column.`); return false; }
    return true;
  };

  const runDelete = async () => {
    setDlg("");
    try {
      for (const id of selected) await api.deleteTracking(id);
      setMsg(""); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  /* End Assignment (frmEndAssignment.EndJobAssignment): the last-worked day's flag becomes the "ended"
     flag (office ID 8) and every later day the "red / not working" flag (office ID 5); the employee
     becomes Available again. The demo's flag list maps by ID when 8/5 exist, else by position. */
  const runEnd = async () => {
    setDlg("");
    const flagsL = data?.status_flags ?? [];
    const endFlag = (flagsL.find((f) => f.id === 8) ?? flagsL[flagsL.length - 1])?.id ?? null;
    const redFlag = (flagsL.find((f) => f.id === 5) ?? flagsL[0])?.id ?? null;
    const di = DAYS.indexOf(endDay as typeof DAYS[number]);
    try {
      for (const id of selected) {
        const row = (data?.rows ?? []).find((r) => r.tracking_id === id);
        if (!row) continue;
        const body: Record<string, unknown> = { expected_version: row.version };
        body[`${endDay}StatusFlagID`] = endFlag;
        for (let j = di + 1; j < DAYS.length; j++) body[`${DAYS[j]}StatusFlagID`] = redFlag;
        await api.updateTracking(id, body);
      }
      setMsg(""); load(week, customerId, projectId);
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
        const row = (data?.rows ?? []).find((r) => r.tracking_id === id);
        if (!row) continue;
        await api.updateTracking(id, { CustomerID: Number(xferCust), ProjectID: Number(xferProj), expected_version: row.version });
      }
      setMsg(""); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  /* OnSite: sets the payroll company on site for the selected assignments (tblPullDownPayrollCoOnSite). */
  const runOnSite = async () => {
    setDlg("");
    try {
      for (const id of selected) {
        const row = (data?.rows ?? []).find((r) => r.tracking_id === id);
        if (!row) continue;
        await api.updateTracking(id, { PayrollCoOnSiteID: Number(onsiteCo), expected_version: row.version });
      }
      setMsg(""); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  const customers = data?.customers ?? [];
  const custIndex = customers.findIndex((c) => c.CustomerID === customerId);
  const navCustomer = (step: number) => {
    if (!customers.length) return;
    const next = custIndex < 0 ? (step > 0 ? 0 : customers.length - 1)
      : Math.min(customers.length - 1, Math.max(0, custIndex + step));
    setProjectId(""); setCustomerId(customers[next].CustomerID);
  };

  const flags = data?.status_flags ?? [];
  const locked = data?.locked ?? false;
  const editable = canEdit && !locked;

  type Disp = { kind: "blank" } | { kind: "header"; job: string } | { kind: "row"; r: Row };
  const matches = useCallback((r: Row) => {
    if (!filter.trim()) return true;
    const hay = `${r.first ?? ""} ${r.middle ?? ""} ${r.last ?? ""} ${r.city ?? ""} ${r.cell ?? ""} ${r.job ?? ""} ${r.payroll_initials ?? ""} ${r.wcc ?? ""}`.toLowerCase();
    return hay.includes(filter.trim().toLowerCase());
  }, [filter]);

  const shown = useMemo(() => (data?.rows ?? []).filter(matches), [data, matches]);
  const displayRows = useMemo<Disp[]>(() => {
    if (!shown.length) return [];
    const out: Disp[] = [{ kind: "blank" }];
    let job: string | null = null;
    let group = "";
    for (const r of shown) {
      const g = `${r.grade ?? ""}|${r.bill_rate}`;
      if (r.job !== job) {
        if (job !== null) out.push({ kind: "blank" }, { kind: "blank" });
        out.push({ kind: "header", job: r.job ?? "" });
        job = r.job;
      } else if (g !== group) out.push({ kind: "blank" });
      group = g;
      out.push({ kind: "row", r });
    }
    out.push({ kind: "blank" }, { kind: "blank" });
    return out;
  }, [shown]);

  const info = data?.customer_info ?? null;
  const cols = VIEWS[view].cols;

  // The Access Estimated Invoice tab (CalcEstimatedInvoice): Sum(BillRate*40) + missing-rate message.
  const estInvoice = useMemo(() => {
    const rows = data?.rows ?? [];
    const sum = rows.reduce((a, r) => a + (r.bill_rate ? r.bill_rate * 40 : 0), 0);
    const missing = rows.filter((r) => !r.bill_rate).length;
    return { sum, missing };
  }, [data]);

  const contractProblems = useMemo(() => customers.filter((c) => !c.contract_on_file), [customers]);

  /* The six Access checks (ShowJobAppProblems / ShowContractProblems and the WC/GL date columns):
     their buttons turn bold red only when problems exist, like the original. */
  const today = new Date().toISOString().slice(0, 10);
  const wcMissing = useMemo(() => customers.filter((c) => !c.wcx_date), [customers]);
  const wcExpired = useMemo(() => customers.filter((c) => c.wcx_date && c.wcx_date < today), [customers, today]);
  const glMissing = useMemo(() => customers.filter((c) => !c.glx_date), [customers]);
  const glExpired = useMemo(() => customers.filter((c) => c.glx_date && c.glx_date < today), [customers, today]);
  const jappRows = useMemo(() => {
    const ids = new Set(data?.jobapp_problem_employee_ids ?? []);
    return [...new Map((data?.rows ?? []).filter((r) => ids.has(r.employee_id)).map((r) => [r.employee_id, r])).values()];
  }, [data]);
  const [certDlg, setCertDlg] = useState<{ title: string; items: { name: string; date: string | null }[] } | null>(null);

  const cpm = useMemo(() => {
    const tia = data?.totals.total_invoice ?? 0;
    const pay = data?.totals.total_payroll ?? 0;
    return tia > 0 ? (tia - pay) / tia : null;
  }, [data]);

  /* Seamus (All "Y" / Clear "Y"): sets the Semus marker on the sheet's rows, like the Access buttons. */
  const setSemusAll = async (value: string | null) => {
    if (!editable) { setMsg("This site is search-only: the Seamus marker is set in the office."); return; }
    try {
      for (const r of shown) await api.updateTracking(r.tracking_id, { Semus: value, expected_version: r.version });
      setMsg(""); load(week, customerId, projectId);
    } catch (e) { setMsg(describeError(e)); load(week, customerId, projectId); }
  };

  /* ---------------- one cell per column key ---------------- */
  const HoursCell = ({ r, day }: { r: Row; day: typeof DAYS[number] }) => {
    const key = day.toLowerCase() as Lowercase<typeof DAYS[number]>;
    const [text, setText] = useState<string | null>(null);
    const v = r.hours[key as keyof Row["hours"]];
    if (!editable) return <td className="wk-num">{v || ""}</td>;
    return (
      <td className="wk-num">
        <input aria-label={`${day} hours`} className="axs-hoursinput" value={text ?? (v || "")} disabled={saving === r.tracking_id}
               onFocus={() => setText(String(v || ""))}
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

  const renderCell = (c: ColSpec, r: Row, i: number) => {
    const RATES = "Locked in the Access tracking grid too - rates are edited on the office Bill Rates screens";
    switch (c.key) {
      case "": return <td key={i} className="wk-spacer" />;
      case "Job": return <td key={i} />;
      case "PayrollCoOnSiteInitials": return <td key={i}>{r.payroll_initials}</td>;
      case "EmFirstName": return <td key={i}><Link className="wk-dbl" href={`/employees/${r.employee_id}`} title="Open the employee (the Access double-click)">{r.first}</Link></td>;
      case "EmMiddle": return <td key={i}>{r.middle}</td>;
      case "EmLastName": return <td key={i}><Link className="wk-dbl" href={`/employees/${r.employee_id}`} title="Open the employee (the Access double-click)">{r.last}</Link></td>;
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
      case "PayRate": return <td key={i} className="wk-num" title={RATES}>{money(r.pay_rate)}</td>;
      case "BillRate": return <td key={i} className="wk-num" title={RATES}>{money(r.bill_rate)}</td>;
      case "BillRateOT": return <td key={i} className="wk-num" title={RATES}>{money(r.bill_rate_ot)}</td>;
      case "TotalHours": return <td key={i} className="wk-num">{r.total_hours || ""}</td>;
      case "RegularHours": return <td key={i} className="wk-num">{r.total_hours ? Math.min(r.total_hours, 40) : ""}</td>;
      case "OvertimeHours": return <td key={i} className="wk-num">{r.total_hours > 40 ? +(r.total_hours - 40).toFixed(2) : ""}</td>;
      case "InvoiceAmount": return <td key={i} className="wk-num">{money(r.invoice_amount || null)}</td>;
      case "HoursNote": return <NoteCell key={i} r={r} />;
      case "EmployeeNotesHistory":
        return (
          <td key={i}>
            <Link className="wk-dbl" href={`/employees/${r.employee_id}`}
                  title={`${r.notes_count} note${r.notes_count === 1 ? "" : "s"} on file - opens the employee (Access: EmployeeNotesCount)`}>Notes</Link>
          </td>
        );
      case "AssignmentUserName": return <td key={i}>{r.assignment_user}</td>;
      case "AssignmentTimestamp": return <td key={i}>{r.assignment_ts ? new Date(r.assignment_ts).toLocaleString("en-US") : ""}</td>;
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
            if (c.key === "TrackMargin") return <td key={i} className="wk-num">{`${Math.round(Number(ev) * 100)}%`}</td>;
            if (MONEY_KEYS.has(c.key)) return <td key={i} className="wk-num">{money(Number(ev))}</td>;
            if (c.key.endsWith("Timestamp")) return <td key={i}>{new Date(String(ev)).toLocaleString("en-US")}</td>;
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

  return (
    <div className="axs-app">
      <div className="axs-titlebar" title="The Access window title bar - part of the replica, not a website control">
        <span className="axs-titleicon">A</span>
        <span>Mc Labor Sources</span>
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
        <div className="axs-band">
          <select className="axs-combo" style={{ width: 150 }} aria-label="Search list" value={searchSel}
                  onChange={(e) => applySearch(e.target.value)}
                  title="The saved multi-filter searches (the Access cboSearch) - saved on the website; manage them on the S Admin tab">
            <option value=""></option>
            {searches.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <select className="axs-combo" style={{ width: 90 }} aria-label="Admin list" onChange={() => office("Admin")}><option></option></select>
          <select className="axs-combo" style={{ width: 150 }} aria-label="Reports list" value=""
                  onChange={(e) => {
                    const v = e.target.value;
                    if (v === "Job Orders Report") setDlg("report");
                    else if (v) office(v, `'${v}' is an office report (Access report objects + office files). The Job Orders Report option works here; the others can be rebuilt on request.`);
                  }}
                  title="The Access report launcher - Job Orders Report works here">
            <option value=""></option>
            {["Job Orders Report", "NOC", "NOI", "Report Menu", "Seamus Lien Summary"].map((o) => <option key={o}>{o}</option>)}
          </select>
          <Btn label="Health Ins" title="Opens the office employee health-insurance screen - needs tblEmployeeHealthInsurance added to the approved sync" />
          <Btn label="Bonus Exp" cls="axs-bonus" title="The accumulated-referral (bonus expense) maintenance - needs the AccumulatedReferral columns added to the approved sync" />
          <select className="axs-combo" style={{ width: 130 }} aria-label="Job application list" onChange={() => office("Job Application", "Job-application workflows use office HR tables not in the approved mirror")}><option></option></select>
          <Btn label="Job App Problems" red={jappRows.length > 0} cls={jappRows.length ? "" : "axs-chk-off"}
               onClick={() => setCertDlg({ title: "Job App Problems", items: jappRows.map((r) => ({ name: `${r.first ?? ""} ${r.last ?? ""}`.trim(), date: (r.extra?.JobApplicationStatusDesc as string) ?? null })) })}
               title="Employees assigned this week whose job-application status is not compliant (tblEmployeePayrollCoOnSite, status Not In 7/15 - the exact Access check)" />
          <Btn label="Missing WC" red={wcMissing.length > 0} cls={wcMissing.length ? "" : "axs-chk-off"}
               onClick={() => setCertDlg({ title: "Missing WC", items: wcMissing.map((c) => ({ name: c.name, date: null })) })}
               title="This week's customers without a workers-comp certificate date (tblCustomer WCxDate, mirrored)" />
          <Btn label="Expired WC" red={wcExpired.length > 0} cls={wcExpired.length ? "" : "axs-chk-off"}
               onClick={() => setCertDlg({ title: "Expired WC", items: wcExpired.map((c) => ({ name: c.name, date: c.wcx_date ?? null })) })}
               title="This week's customers whose workers-comp certificate has expired" />
          <Btn label="Contracts" red={contractProblems.length > 0} cls={contractProblems.length ? "" : "axs-chk-off"}
               onClick={() => setDlg("contracts")} title="This week's customers without a contract on file (tblCustomer.ContractOnFile, mirrored)" />
          <Btn label="Missing GL" red={glMissing.length > 0} cls={glMissing.length ? "" : "axs-chk-off"}
               onClick={() => setCertDlg({ title: "Missing GL", items: glMissing.map((c) => ({ name: c.name, date: null })) })}
               title="This week's customers without a general-liability certificate date (tblCustomer GLxDate, mirrored)" />
          <Btn label="Expired GL" red={glExpired.length > 0} cls={glExpired.length ? "" : "axs-chk-off"}
               onClick={() => setCertDlg({ title: "Expired GL", items: glExpired.map((c) => ({ name: c.name, date: c.glx_date ?? null })) })}
               title="This week's customers whose general-liability certificate has expired" />
          <Btn label="Office Staff Notes" title="Office staff notes live in the office staff tables - not part of the website mirror" />
          <Btn label="New Job App" title="Creates an office job application (HR tables) - office flow" />
          <Btn label={"WCC Payroll / Sales Report\nby Customer"} twoline title="An office report over payroll tables outside the approved mirror" />
        </div>

        <div className="axs-head">
          <div className="axs-headrow">
            <span className="axs-label">Date</span>
            <input id="wk-date" className="axs-input axs-white" type="date" value={week} onChange={(e) => onDate(e.target.value)} />
            <span className="axs-label">Week</span>
            <span className="axs-input axs-white wk-weekno" style={{ width: 42, display: "inline-flex", alignItems: "center" }}>{accessWeekNumber(week)}</span>
            <Link className="axs-btn" href="/employees" title="Opens the employee search (Access: Empl Quick Search)">Empl Quick Search</Link>
            <button type="button" className="axs-btn" onClick={async () => {
                      if (!canEdit) { setMsg("This site is search-only: Copy Forward happens in the office."); return; }
                      try { setCfPreview(await api.copyForwardPreview(week)); setDlg("copyfwd"); setMsg(""); }
                      catch (e) { setMsg(describeError(e)); }
                    }}
                    title="Copies this week's assignments into next week (Access: Copy Forward / frmCopyTrackingForward). Red or ended Friday rows and InActive customers do not copy; hours and day flags start fresh.">
              Copy Forward
            </button>
            <span style={{ flex: 1 }} />
            <Link className="axs-btn" href="/tracking/locks" title="Lock or unlock tracking weeks (Access: frmLockWeeks)">Lock Weeks</Link>
          </div>

          <div className="axs-left">
            <div className="axs-row">
              <span className="axs-label">Assigned Cust</span>
              <select id="wk-cust" className="axs-combo" value={customerId}
                      onChange={(e) => { setProjectId(""); setCustomerId(e.target.value ? Number(e.target.value) : ""); }}>
                <option value="">(All customers this week)</option>
                {customers.map((c) => <option key={c.CustomerID} value={c.CustomerID}>{c.name}</option>)}
              </select>
              <button type="button" className="axs-btn axs-plus" title="Add a customer - the office customer data-entry flow" onClick={() => office("Add Customer (+)")}>+</button>
              <button type="button" className="axs-btn axs-small" onClick={() => { setCustomerId(""); setProjectId(""); }}>Reset</button>
            </div>
            <div className="axs-row">
              <span className="axs-label">Assigned Job</span>
              <select id="wk-proj" className="axs-combo" value={projectId} disabled={customerId === ""}
                      onChange={(e) => setProjectId(e.target.value ? Number(e.target.value) : "")}>
                <option value="">(All jobs)</option>
                {data?.projects.map((p) => <option key={p.ProjectID} value={p.ProjectID}>{p.SiteName}</option>)}
              </select>
              <button type="button" className="axs-btn axs-plus" title="Add a job - the office project data-entry flow" onClick={() => office("Add Job (+)")}>+</button>
              <button type="button" className="axs-btn axs-onsite"
                      onClick={() => { if (needSelection("setting the payroll co on site")) { setOnsiteCo(""); setDlg("onsite"); } }}
                      title="Sets the payroll company on site for the selected assignments (tblPullDownPayrollCoOnSite, mirrored) - works here (demo writes)">OnSite</button>
            </div>
            <div className="axs-row">
              <span className="axs-label">Assignment</span>
              <Btn label="New" onClick={openNew} title="New assignment for the selected customer and job (Access: frmNewAssignment). Demo writes; production stays read-only until a write path is authorized." />
              <Btn label="End" onClick={() => { if (needSelection("ending an assignment")) { setEndDay("Fri"); setDlg("end"); } }}
                   title="Ends the selected assignments after a chosen last day (Access: frmEndAssignment - sets the day flags and frees the employee). Demo writes." />
              <Btn label="Transfer" onClick={openTransfer}
                   title="Moves the selected assignments to another customer/job (Access: frmTransferEmployee). Demo writes." />
            </div>
            <div className="axs-row">
              <Btn label="T Sheets HL" onClick={() => {
                     const id = [...selected][0];
                     if (!id) { setMsg("Click a row selector first - T Sheets HL opens the selected assignment's timesheet."); return; }
                     openDoc("timesheet", "timesheet", "tracking", id);
                   }}
                   title="Opens the selected assignment's timesheet from the website document store (the office uploads timesheet files with tools/office-docs; the Access HLinkTimesheet)" />
              <Link className="axs-btn" href="/accounts-receivable" title="Opens the website's Accounts Receivable screen (the QuickBooks open-invoice data the AR upload provides)">View Invoice</Link>
              <Btn label="Cell # Search" onClick={() => { setCellQ(""); setDlg("cell"); }} title="Finds an employee by cell number - works here (searches the employees screen)" />
            </div>
          </div>

          <div>
            <div className="axs-tabs">
              {TABS.map((t) => (
                <span key={t} className={"axs-tab" + (t === tab ? " axs-active" : "")}
                      onClick={() => setTab(t)}
                      title={TAB_DEPENDENCY[t] ?? ""}>
                  {t}
                </span>
              ))}
            </div>
            {tab === "Co Contacts" ? (
              <div className="axs-tabpanel">
                {customerId === "" ? <span>Select the Assigned Cust to see its contacts (like Access).</span>
                  : custDetail === null ? <span>Loading…</span>
                  : !custDetail.contacts?.length ? <span>No contacts on file for this customer.</span>
                  : (
                    <table className="axs-contacts">
                      <thead><tr><th>Name</th><th>Cell</th><th>Office</th><th>E-mail</th></tr></thead>
                      <tbody>
                        {custDetail.contacts.map((c, i) => (
                          <tr key={i}>
                            <td>{`${c.CustomerContactFName ?? ""} ${c.CustomerContactLName ?? ""}`.trim()}</td>
                            <td>{c.CustomerContactCell}</td>
                            <td>{c.CustomerContactOfficePhone}</td>
                            <td>{c.CustomerContactEmail}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
              </div>
            ) : tab === "Employees" ? (
              <div className="axs-tabpanel">
                {shown.length === 0 ? <span>No employees assigned for this selection.</span> : (
                  <table className="axs-contacts">
                    <thead><tr><th>Employee</th><th>City</th><th>Cell #</th><th>Job</th></tr></thead>
                    <tbody>
                      {[...new Map(shown.map((r) => [r.employee_id, r])).values()].map((r) => (
                        <tr key={r.employee_id}>
                          <td><Link className="wk-dbl" href={`/employees/${r.employee_id}`}>{`${r.first ?? ""} ${r.last ?? ""}`.trim()}</Link></td>
                          <td>{r.city}</td><td>{r.cell}</td><td>{r.job}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            ) : tab === "Salesmen" ? (
              <div className="axs-tabpanel">
                <div className="axs-field"><span className="axs-label">Salesman</span><span className="axs-value">{info?.salesman ?? ""}</span></div>
                <span className="axs-note">In Access this pane also e-mails schedules to the salesmen - sending needs an e-mail service decision.</span>
              </div>
            ) : tab === "Bill Rates" ? (
              <div className="axs-tabpanel">
                {customerId === "" ? <span>Select the Assigned Cust to see its labor rates.</span>
                  : custDetail === null ? <span>Loading…</span> : (
                  <table className="axs-contacts">
                    <thead><tr><th>Grade</th><th>From</th><th>To</th></tr></thead>
                    <tbody>
                      <tr><td>A</td><td>{money(custDetail.LaborRateAFrom ?? null)}</td><td>{money(custDetail.LaborRateATo ?? null)}</td></tr>
                      <tr><td>B</td><td>{money(custDetail.LaborRateBFrom ?? null)}</td><td>{money(custDetail.LaborRateBTo ?? null)}</td></tr>
                      <tr><td>OT ×</td><td colSpan={2}>{custDetail.BillRateOTMultiplier ?? ""}</td></tr>
                    </tbody>
                  </table>
                )}
              </div>
            ) : tab === "Seamus" ? (
              <div className="axs-tabpanel">
                <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="button" className="axs-btn" onClick={() => setSemusAll("Y")} title='Marks every row on the sheet with the Seamus "Y" (the Access All "Y" button)'>All &quot;Y&quot;</button>
                    <button type="button" className="axs-btn" onClick={() => setSemusAll(null)} title='Clears the Seamus marker on every row (the Access Clear "Y" button)'>Clear &quot;Y&quot;</button>
                  </div>
                  {(() => { const ys = shown.filter((r) => (r.extra?.Semus as string) === "Y"); return ys.length === 0
                    ? <span className="axs-note">No rows carry the Seamus &quot;Y&quot; marker. The Access lien summary report runs over these marked rows in the office.</span>
                    : (
                      <table className="axs-contacts">
                        <thead><tr><th>Employee</th><th>Job</th><th>Bill Rate</th></tr></thead>
                        <tbody>{ys.map((r) => <tr key={r.tracking_id}><td>{`${r.first ?? ""} ${r.last ?? ""}`.trim()}</td><td>{r.job}</td><td>{money(r.bill_rate)}</td></tr>)}</tbody>
                      </table>
                    ); })()}
                </div>
              </div>
            ) : tab === "Verify Hours" ? (
              <div className="axs-tabpanel">
                {shown.length === 0 ? <span>No assignments for this selection.</span> : (
                  <table className="axs-contacts">
                    <thead><tr><th>Employee</th><th>Verify sent by</th><th>When</th></tr></thead>
                    <tbody>
                      {shown.map((r) => (
                        <tr key={r.tracking_id}>
                          <td>{`${r.first ?? ""} ${r.last ?? ""}`.trim()}</td>
                          <td>{(r.extra?.VerifySentUserName as string) ?? ""}</td>
                          <td>{r.extra?.VerifySentTimestamp ? new Date(String(r.extra.VerifySentTimestamp)).toLocaleString("en-US") : ""}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {customerId !== "" && (custDetail?.contacts?.length ? (
                  <table className="axs-contacts">
                    <thead><tr><th>Select</th><th>Contact</th><th>E-mail</th></tr></thead>
                    <tbody>
                      {custDetail.contacts.map((c, i) => (
                        <tr key={i}>
                          <td className="wk-center" role="checkbox" aria-checked={pickContacts.has(i)} aria-label={`Select verify contact ${i + 1}`}
                              style={{ cursor: "pointer" }}
                              onClick={() => setPickContacts((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; })}>
                            {pickContacts.has(i) ? "X" : ""}
                          </td>
                          <td>{`${c.CustomerContactFName ?? ""} ${c.CustomerContactLName ?? ""}`.trim()}</td>
                          <td>{c.CustomerContactEmail ?? "(no e-mail)"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <span className="axs-note">No contacts on file for this customer.</span>)}
                <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                  <button type="button" className="axs-btn" title="Opens the Verify Work Hours report as a printable view (the Access View V Hours)"
                          onClick={() => openPrintView(`Verify Work Hours - Week Ending ${week}`,
                            ["Employee", "Job", "Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Total"],
                            (selected.size ? shown.filter((r) => selected.has(r.tracking_id)) : shown)
                              .map((r) => [`${r.first ?? ""} ${r.last ?? ""}`.trim(), r.job, r.hours.sat, r.hours.sun, r.hours.mon, r.hours.tue, r.hours.wed, r.hours.thu, r.hours.fri, r.total_hours]))}>View V Hours</button>
                  <button type="button" className="axs-btn" onClick={() => setSelected(new Set(shown.map((r) => r.tracking_id)))}
                          title="Selects every assignment on the sheet (the Access Select All)">Select All</button>
                  <span className="axs-label">Due:</span>
                  <input className="axs-input axs-white" aria-label="Verify due" placeholder="e.g. Friday 10 AM" value={verifyDue} onChange={(e) => setVerifyDue(e.target.value)} style={{ width: 130 }}
                         title="The Access due date/time step for the verify request" />
                  <button type="button" className="axs-btn" disabled={sendBusy} onClick={runSendVerify}
                          title="E-mails the Verify Work Hours report for the selected employees to the selected contacts and stamps VerifySent (the Access Email V Hours; needs the SMTP settings)">Email V Hours</button>
                  <button type="button" className="axs-btn" title="The printable verify report (the Access Verify Report)"
                          onClick={() => openPrintView(`Verify Report - Week Ending ${week}`,
                            ["Employee", "Verify sent by", "When"],
                            shown.map((r) => [`${r.first ?? ""} ${r.last ?? ""}`.trim(), (r.extra?.VerifySentUserName as string) ?? "", r.extra?.VerifySentTimestamp ? new Date(String(r.extra.VerifySentTimestamp)).toLocaleString("en-US") : ""]))}>Verify Report</button>
                </div>
                <span className="axs-note">The VerifySent history is live from the mirror. Email V Hours sends the real report once the SMTP settings are set; until then it answers naming them.</span>
              </div>
            ) : tab === "Referral Agencies" ? (
              <div className="axs-tabpanel">
                {(() => { const ra = shown.filter((r) => r.extra?.PullDownReferralAgency); return ra.length === 0
                  ? <span className="axs-note">No assignments in this selection carry a referral agency (tblPullDownReferralAgencies, mirrored).</span>
                  : (
                    <table className="axs-contacts">
                      <thead><tr><th>Employee</th><th>Agency</th><th>Rate / hr</th></tr></thead>
                      <tbody>{ra.map((r) => <tr key={r.tracking_id}><td>{`${r.first ?? ""} ${r.last ?? ""}`.trim()}</td><td>{String(r.extra?.PullDownReferralAgency)}</td><td>{money(Number(r.extra?.AgencyReferralRatePerHr ?? 0) || null)}</td></tr>)}</tbody>
                    </table>
                  ); })()}
              </div>
            ) : tab === "Invoice" ? (
              <div className="axs-tabpanel">
                <div className="axs-field"><span className="axs-label">Oldest Invoice</span>
                  <span className={"axs-value" + (info?.qb_available ? "" : " axs-gray")}>{info?.qb_available && info?.oldest_invoice_aging != null ? `${info.oldest_invoice_aging} days` : ""}</span></div>
                <div className="axs-field"><span className="axs-label">Total Owed</span>
                  <span className={"axs-value" + (info?.qb_available ? "" : " axs-gray")}>{info?.qb_available ? money(info?.total_owed ?? null) : ""}</span></div>
                <Link className="axs-btn" href="/accounts-receivable">Open Accounts Receivable</Link>
                <span className="axs-note">Live from tblQBOpenInvoices (the AR upload) on the production site; this demo has no AR snapshot. Writing invoices stays in office QuickBooks.</span>
              </div>
            ) : tab === "Estimated Invoice" ? (
              <div className="axs-tabpanel">
                <div className="axs-field"><span className="axs-label">Estimated Invoice:</span>
                  <span className="axs-value" style={{ fontWeight: 700 }}>{money(estInvoice.sum)}</span></div>
                <span className="axs-note">
                  Sum of Bill Rate × 40 over the sheet (the Access CalcEstimatedInvoice).{" "}
                  {estInvoice.missing > 0 ? `There are ${estInvoice.missing} assignments without a Bill Rate, so they are not included.` : ""}
                </span>
              </div>
            ) : tab === "S Admin" ? (
              <div className="axs-tabpanel" style={{ flexDirection: "column", alignItems: "flex-start", gap: 6 }}>
                <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                  <span className="axs-label">View:</span>
                  <select className="axs-combo" aria-label="View name" value={searchSel} onChange={(e) => applySearch(e.target.value)} style={{ width: 150 }}>
                    <option value=""></option>
                    {searches.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                  <input className="axs-input axs-white" aria-label="New view name" placeholder="name…" value={viewName} onChange={(e) => setViewName(e.target.value)} style={{ width: 110 }} />
                  <button type="button" className="axs-btn" onClick={() => { saveCurrentSearch(viewName); setViewName(""); }}
                          title="Saves the current customer/job/view/search as a named view (the Access Save View; stored on the website)">Save View</button>
                  <button type="button" className="axs-btn" onClick={deleteCurrentSearch} title="Deletes the saved view picked in the View list">Delete View</button>
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button type="button" className="axs-btn" onClick={() => openDoc("contract", "Contract")}
                          title="Opens the customer's contract from the website document store (uploaded by the office with tools/office-docs)">Open Contract</button>
                  <Btn label="Open Co Folder" title="Opens the customer's folder on the office drives - office files" />
                  <Btn label="Payroll Report - XcelHR" title="An office payroll report over payroll-company tables outside the approved mirror" />
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <Link className="axs-btn" href="/customers">Customer</Link>
                  <Link className="axs-btn" href="/employees">Employee</Link>
                  <Link className="axs-btn" href="/projects">Jobs</Link>
                  <Link className="axs-btn" href="/tracking">Tracking</Link>
                  <Link className="axs-btn" href="/accounts-receivable">*Invoices</Link>
                  <Btn label="*Alert" title="The office alerts screen - office tables outside the approved mirror" />
                  <Btn label="*Price List" title="The office price-list screen - office tables outside the approved mirror" />
                  <Btn label="Wcc Rates" title="The office WCC rate maintenance - office tables outside the approved mirror" />
                  <Btn label="*Payroll" title="The office payroll screens - payroll tables outside the approved mirror" />
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {["*Job setup", "*Bulk Load", "*All Activity", "*Worker Hrs", "Job Application", "MLS Job App Problems",
                    "Copy Forward History", "Customer Allow Contract With", "Update Unassigned to Available"].map((b) => (
                    <Btn key={b} label={b} title={`'${b}' is an office maintenance flow over office tables - shown so the tab matches the Access original`} />
                  ))}
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {["Import Employees", "Import Employee Carriers", "Import Employee New Addresses", "Import Customers",
                    "Import Customers - 2 Contacts", "Import Customers - 3 Contacts", "Import Existing Customers", "Import to Update Hunter",
                    "Email/Text Templates", "Edit Salesman Report", "Cust Contact Kickbacks", "Employee Email Kickbacks", "Employee Text Kickbacks"].map((b) => (
                    <Btn key={b} label={b} title={`'${b}' is an office import/maintenance flow (office Excel files and office tables) - shown so the tab matches the Access original`} />
                  ))}
                </div>
              </div>
            ) : tab === "Admin" ? (
              <div className="axs-tabpanel" style={{ flexDirection: "column", alignItems: "flex-start", gap: 6 }}>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button type="button" className="axs-btn" onClick={() => downloadExport("")}
                          title="Downloads the week's assignments workbook (the Access Export ALL Assignments for the Week)">Export ALL Assignments for the Week</button>
                  <button type="button" className="axs-btn"
                          onClick={() => customerId === "" ? setMsg("Select the Assigned Cust first.") : downloadExport(`&customer_id=${customerId}`)}
                          title="Downloads the selected customer's assignments workbook">Export Customer Assignments for the Week</button>
                  <button type="button" className="axs-btn"
                          onClick={() => selected.size ? downloadExport(`&ids=${[...selected].join(",")}`) : setMsg("Click the row selectors to pick the assignments first (the Access Select View).")}
                          title="Downloads the selected assignments workbook (pick rows with the row selectors)">Export Selected Assignments for the Week</button>
                  <button type="button" className="axs-btn" onClick={() => setSelected(new Set(shown.map((r) => r.tracking_id)))}
                          title="Selects every assignment on the sheet (the Access Select All)">Select All</button>
                </div>
                <span className="axs-note">
                  The Access steps 2-10 (Get the Data, Copy Employees/Customers/Jobs/Assignments, paste on the website tabs) were the OLD
                  manual copy of this data onto the website. They are superseded: the office sync agent now feeds the website automatically.
                  Import Hours (timesheet import) stays an office flow over the office Excel files.
                </span>
              </div>
            ) : tab === "Schedule/Timesheet" ? (
              <div className="axs-tabpanel" style={{ flexDirection: "column", alignItems: "flex-start", gap: 6 }}>
                {customerId === "" ? <span>Select the Assigned Cust first - the schedule and timesheet go to its contacts (like Access).</span> : (
                  <>
                    <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                      <label style={{ display: "flex", gap: 3, alignItems: "center" }}>
                        <input type="radio" name="whoGroup" checked={whoGroup === "customers"} onChange={() => setWhoGroup("customers")} />Customers/Employees</label>
                      <label style={{ display: "flex", gap: 3, alignItems: "center" }} title="The Access Salesmen option e-mailed the salesmen's copies via office Outlook; salesman e-mail addresses are office staff data not in the approved mirror">
                        <input type="radio" name="whoGroup" checked={whoGroup === "salesmen"} onChange={() => setWhoGroup("salesmen")} />Salesmen</label>
                      <label style={{ display: "flex", gap: 3, alignItems: "center" }}><input type="checkbox" checked={showRates} onChange={(e) => setShowRates(e.target.checked)} />Show Rates</label>
                      <label style={{ display: "flex", gap: 3, alignItems: "center" }}><input type="checkbox" checked={showCell} onChange={(e) => setShowCell(e.target.checked)} />Show Cell</label>
                      <label style={{ display: "flex", gap: 3, alignItems: "center" }}><input type="checkbox" checked={showHoursTS} onChange={(e) => setShowHoursTS(e.target.checked)} />Show Hours</label>
                    </div>
                    {whoGroup === "salesmen" ? (
                      <span className="axs-note">
                        Salesman: {info?.salesman ?? "(none)"}
                        {info?.salesman_email ? ` <${info.salesman_email}> — Email Schedule / Email Timesheet send to this address (the Access Salesmen option).`
                          : " — no e-mail address on file for this salesman (tblPullDownSalesman)."}
                      </span>
                    ) : custDetail === null ? <span>Loading…</span> : !custDetail.contacts?.length ? <span>No contacts on file for this customer.</span> : (
                      <table className="axs-contacts">
                        <thead><tr><th>Select</th><th>Name</th><th>E-mail</th></tr></thead>
                        <tbody>
                          {custDetail.contacts.map((c, i) => (
                            <tr key={i}>
                              <td className="wk-center" role="checkbox" aria-checked={pickContacts.has(i)} aria-label={`Select contact ${i + 1}`}
                                  style={{ cursor: "pointer" }}
                                  onClick={() => setPickContacts((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; })}>
                                {pickContacts.has(i) ? "X" : ""}
                              </td>
                              <td>{`${c.CustomerContactFName ?? ""} ${c.CustomerContactLName ?? ""}`.trim()}</td>
                              <td>{c.CustomerContactEmail ?? "(no e-mail)"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button type="button" className="axs-btn" title="Opens the Manpower Schedule as a printable view (the Access View Schedule / rptManpowerSchedule)"
                              onClick={() => openPrintView(`Manpower Schedule - ${info?.name ?? ""} - Week Ending ${week}`,
                                ["Employee", ...(showCell ? ["Cell #"] : []), "Job", ...(showRates ? ["Bill Rate"] : [])],
                                shown.map((r) => [`${r.first ?? ""} ${r.last ?? ""}`.trim(), ...(showCell ? [r.cell] : []), r.job, ...(showRates ? [money(r.bill_rate)] : [])]))}>View Schedule</button>
                      <button type="button" className="axs-btn" disabled={sendBusy} onClick={() => runSendSchedule(false)}
                              title="E-mails the Manpower Schedule workbook to the selected contacts (the Access Email Schedule; needs the SMTP settings)">Email Schedule</button>
                      <button type="button" className="axs-btn" title="Opens the week's timesheet grid as a printable view (the Access View Timesheet)"
                              onClick={() => openPrintView(`Timesheet - ${info?.name ?? ""} - Week Ending ${week}`,
                                ["Employee", "Job", ...(showHoursTS ? ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Total"] : [])],
                                shown.map((r) => [`${r.first ?? ""} ${r.last ?? ""}`.trim(), r.job,
                                  ...(showHoursTS ? [r.hours.sat, r.hours.sun, r.hours.mon, r.hours.tue, r.hours.wed, r.hours.thu, r.hours.fri, r.total_hours] : [])]))}>View Timesheet</button>
                      <button type="button" className="axs-btn" disabled={sendBusy} onClick={() => runSendSchedule(true)}
                              title="E-mails the Timesheet workbook to the selected contacts (the Access Email Timesheet; needs the SMTP settings)">Email Timesheet</button>
                      <button type="button" className="axs-btn" title="The printable schedule report (the Access Schedule Report)"
                              onClick={() => openPrintView(`Schedule Report - Week Ending ${week}`, ["Employee", "Customer", "Job"],
                                shown.map((r) => [`${r.first ?? ""} ${r.last ?? ""}`.trim(), info?.name ?? "", r.job]))}>Schedule Report</button>
                    </div>
                  </>
                )}
              </div>
            ) : TAB_DEPENDENCY[tab] ? (
              <div className="axs-tabpanel"><span className="axs-note">{TAB_DEPENDENCY[tab]}</span></div>
            ) : (
              <div className="axs-tabpanel wk-info">
                <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                  <div className="axs-field"><span className="axs-label">Contract With</span><span className="axs-value axs-orange">{info?.contract_with ?? ""}</span></div>
                  <div className="axs-field"><span className="axs-label">Salesman</span><span className="axs-value">{info?.salesman ?? ""}</span></div>
                  <div className="axs-field"><span className="axs-label">Credit History</span><span className="axs-value axs-gray" title="Office credit-history notes - not in the approved mirror" /></div>
                  <div className="axs-field"><span className="axs-label">Oldest Invoice</span>
                    {info?.qb_available
                      ? <span className="axs-value" title="MAX(Aging) from tblQBOpenInvoices - the exact Access DMax">{info?.oldest_invoice_aging != null ? `${info.oldest_invoice_aging} days` : ""}</span>
                      : <span className="axs-value axs-gray" title="Fills from tblQBOpenInvoices (the AR upload) - present on the live site, empty in this demo" />}
                  </div>
                  <div className="axs-field"><span className="axs-label">Total Owed</span>
                    {info?.qb_available
                      ? <span className="axs-value" title="The customer's open-balance summary row from tblQBOpenInvoices - the exact Access DLookup">{money(info?.total_owed ?? null)}</span>
                      : <span className="axs-value axs-gray" title="Fills from tblQBOpenInvoices (the AR upload) - present on the live site, empty in this demo" />}
                  </div>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                  <div className="axs-field"><span className="axs-label">Contract Date</span><span className="axs-value">{info?.contract_date ?? ""}</span></div>
                  <div className="axs-field"><span className="axs-label">W-9</span><button type="button" className="axs-btn axs-small"
                        onClick={() => custDocs.has("w9") ? openDoc("w9", "W-9") : office("Open W-9", "No W-9 on the website for this customer yet - the office uploads it with tools/office-docs (the Access HLinkW9 file).")}
                        title={custDocs.has("w9") ? "Opens the customer's W-9 from the website document store" : "The W-9 PDF has not been uploaded for this customer yet (tools/office-docs)"}>Open W-9</button></div>
                  <div className="axs-field"><span className="axs-label">WC x Date</span><span className="axs-value" style={{ minWidth: 92 }} title="The workers-comp certificate date for the customer's payroll company (the Access suffix rule)">{info?.wcx_date ?? ""}</span><button type="button" className="axs-btn axs-small"
                        onClick={() => custDocs.has("wc") ? openDoc("wc", "WC certificate") : office("Open WC", "No WC certificate on the website for this customer yet - the office uploads it with tools/office-docs.")}
                        title={custDocs.has("wc") ? "Opens the WC certificate from the website document store" : "The WC certificate has not been uploaded for this customer yet (tools/office-docs)"}>Open WC</button></div>
                  <div className="axs-field"><span className="axs-label">GL x Date</span><span className="axs-value" style={{ minWidth: 92 }} title="The general-liability certificate date for the customer's payroll company">{info?.glx_date ?? ""}</span><button type="button" className="axs-btn axs-small"
                        onClick={() => custDocs.has("gl") ? openDoc("gl", "GL certificate") : office("Open GL", "No GL certificate on the website for this customer yet - the office uploads it with tools/office-docs.")}
                        title={custDocs.has("gl") ? "Opens the GL certificate from the website document store" : "The GL certificate has not been uploaded for this customer yet (tools/office-docs)"}>Open GL</button></div>
                  <div className="axs-field"><button type="button" className="axs-btn" onClick={() => office("Hyperlinks", "Clears/sets office file hyperlinks on the assignments - the files live on the office drives")}>Hyperlinks</button></div>
                </div>
                <div className="axs-notes" title="Customer notes - an office pane (tblTrackingEditCustomerNote)" />
              </div>
            )}
          </div>

          <div className="axs-right">
            <div className="axs-minisheet" title="Bill Rates (Access: sfrTrackingEditBillRates) - see the Bill Rates tab for the mirrored labor rates">
              <div className="axs-minihead"><span>Grade</span><span>Rate</span></div>
            </div>
            <div className="axs-calc" title="The Access calculation strip: Total Invoice Amount for the sheet">
              <span className="axs-label">TIA</span>
              <span className="axs-value">{money(data?.totals.total_invoice)}</span>
            </div>
            <div className="axs-calc" title="Total hours on the sheet">
              <span className="axs-label">Hrs</span>
              <span className="axs-value">{data?.totals.total_hours ?? 0}</span>
            </div>
            <div className="axs-calc" title="CPM: the sheet's cost/profit margin, (Total Invoice - Gross Payroll) / Total Invoice from mirror figures">
              <span className="axs-label">CPM</span>
              <span className="axs-value">{cpm != null ? `${Math.round(cpm * 100)}%` : ""}</span>
            </div>
            <button type="button" className="axs-btn axs-small" onClick={() => office("Clear HL", "Clears the office timesheet hyperlink colors - office files")}>Clear HL</button>
          </div>
        </div>

        <div className="axs-band axs-band2">
          {([["1", "Tracking"], ["2", "Hours"], ["5", "Hours 2"], ["3", "Benefits"]] as const).map(([v, label]) => (
            <span key={v} className={"axs-tab" + (view === v ? " axs-active" : "")} style={view === v ? { borderBottom: "1px solid #7e7e7e" } : undefined}
                  onClick={() => setView(v)}
                  title={`The form's saved '${VIEWS[v].name}' datasheet view (tblDatasheetColumnInfo) - switches the columns like the Access option group`}>
              {label}
            </span>
          ))}
          <Btn label="TS History" title="Timesheet history - office Excel files on the office drives" />
          <Btn label="Hrs AutoText" onClick={() => { if (needSelection("sending the hours auto-text")) setDlg("autotext"); }}
               title="Texts each selected employee their hours at their e-mail-to-text gateway address (the Access Hrs AutoText over tblEmployee.TextMsgAddress; needs the SMTP settings)" />
          <Btn label="Payroll Change" title="Office payroll-change workflow over payroll tables outside the mirror" />
          <span className="axs-label" style={{ marginLeft: 8 }}>Refresh</span>
          <button type="button" className="axs-btn axs-small" onClick={() => load(week, "", "")} title="Reload every assignment for the week">All</button>
          <button type="button" className="axs-btn axs-small" onClick={() => load(week, customerId, projectId)} title="Reload the current view">Job</button>
          <button type="button" className="axs-btn axs-small" onClick={() => load(week, customerId, projectId)}>Emp</button>
          <button type="button" className="axs-btn axs-delete"
                  onClick={() => { if (needSelection("deleting assignments")) setDlg("delete"); }}
                  title="Deletes the selected assignments (Access: the Selected column + Delete). Demo writes; production stays read-only.">
            Delete{selected.size ? ` (${selected.size})` : ""}
          </button>
          <button type="button" className="axs-btn axs-small" aria-label="Previous customer" onClick={() => navCustomer(-1)}>◀</button>
          <span className="axs-input axs-white" style={{ minWidth: 230, display: "inline-flex", alignItems: "center" }}>
            {custIndex >= 0 ? customers[custIndex].name : "(all customers)"}
          </span>
          <button type="button" className="axs-btn axs-small" aria-label="Next customer" onClick={() => navCustomer(1)}>▶</button>
          <Link className="axs-btn" href="/customers" title="Opens the Customer Menu (the website's Customers screen)">Customer Menu</Link>
          {["#2e7d32", "#ffffff", "#ffd400", "#4bacc6", "#f4a7b9"].map((c) => (
            <button key={c} type="button" className="axs-swatch" style={{ background: c }} title="Timesheet color flag - colors office timesheet hyperlinks (office files)" onClick={() => office("Color flag", "Colors the office timesheet hyperlinks - the files live on the office drives")} />
          ))}
          <Btn label="History Update" title="Rebuilds office history tables - an office batch job" />
          <Btn label="Browse" title="Browses the office timesheet folder - office drives" />
          {["#ffffff", "#ffff8a", "#9bff9b", "#ffc04d", "#d9a7ff", "#6db9ff", "#f4a7b9"].map((c) => (
            <button key={c} type="button" className="axs-swatch" style={{ background: c }} title="Hyperlink color - office files" onClick={() => office("Hyperlink color", "Colors the office timesheet hyperlinks - the files live on the office drives")} />
          ))}
        </div>

        {locked && <div className="wk-locked">Week ending {data?.week_ending} is locked (Lock Weeks) — the screen is read-only, like the Access ControlsReadOnly.</div>}
        {(err || msg) && <div className="wk-locked">{err || msg}</div>}

        <div className="wk-sheetwrap">
          <table className="wk-sheet">
            <thead>
              <tr>
                <th className="axs-selh" style={{ width: 18 }} />
                {cols.map((c, i) => (
                  <th key={i} className={c.key === "" ? "wk-spacer" : (c.key.endsWith("StatusFlagID") || ["E", "T", "DV", "Semus"].includes(c.key)) ? "wk-center" : undefined}
                      style={{ width: c.w }}
                      title={c.key === "" ? undefined : undefined}>
                    {c.cap}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr className="axs-newrow"><td className="axs-sel axs-newsel">*</td><td colSpan={cols.length}>&nbsp;</td></tr>
              {displayRows.map((d, i) => d.kind === "blank" ? (
                <tr key={`b${i}`} className="wk-blankrow"><td className="axs-sel" /><td colSpan={cols.length}>&nbsp;</td></tr>
              ) : d.kind === "header" ? (
                <tr key={`h${i}`} className="wk-hdrrow">
                  <td className="axs-sel" />
                  {cols[0]?.key === "Job"
                    ? <td className="wk-jobhdr" colSpan={cols.length}>{d.job}</td>
                    : (<><td /><td className="wk-jobhdr" colSpan={cols.length - 1}>{d.job}</td></>)}
                </tr>
              ) : ((r) => (
                <tr key={r.tracking_id} className={"wk-datarow" + (saving === r.tracking_id ? " wk-dirty" : "") + (selected.has(r.tracking_id) ? " axs-rowsel" : "")}>
                  <td className={"axs-sel" + (selected.has(r.tracking_id) ? " axs-selmark" : "")}
                      role="checkbox" aria-checked={selected.has(r.tracking_id)} aria-label={`Select assignment ${r.tracking_id}`}
                      title="Click to select this assignment (the Access Selected column); Delete / End / Transfer / OnSite work on the selected ones"
                      onClick={() => toggleSelect(r.tracking_id)}>{selected.has(r.tracking_id) ? "✓" : ""}</td>
                  {cols.map((c, j) => renderCell(c, r, j))}
                </tr>
              ))(d.r))}
              {data && shown.length === 0 && (
                <tr><td className="axs-sel" /><td colSpan={cols.length} style={{ padding: 8 }}>No job assignments for week ending {data.week_ending}{filter ? " match the search" : ""}.</td></tr>
              )}
              <tr className="axs-totalrow">
                <td className="axs-sel" />
                <td colSpan={2}>Total</td>
                <td colSpan={Math.max(1, cols.length - 2)}>{shown.length} assignment{shown.length === 1 ? "" : "s"}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="axs-recnav">
          <span>Record:</span>
          <button type="button" className="axs-navbtn" title="First record" onClick={() => document.querySelector(".wk-sheetwrap")?.scrollTo({ top: 0 })}>⏮</button>
          <button type="button" className="axs-navbtn" title="Previous customer" onClick={() => navCustomer(-1)}>◀</button>
          <input style={{ width: 64 }} readOnly value={`1 of ${shown.length}`} aria-label="Record position" />
          <button type="button" className="axs-navbtn" title="Next customer" onClick={() => navCustomer(1)}>▶</button>
          <button type="button" className="axs-navbtn" title="Last record" onClick={() => document.querySelector(".wk-sheetwrap")?.scrollTo({ top: 1e6 })}>⏭</button>
          <span>{filter ? "Filtered" : "Unfiltered"}</span>
          <input placeholder="Search" aria-label="Search records" value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: 110 }}
                 title="Filters the sheet like the Access search box (name, city, cell, job, WCC)" />
          <div className="wk-totals">
            <span>Assignments: {shown.length}</span>
            <span>Total Hours: {data?.totals.total_hours ?? 0}</span>
            <span>Estimated Invoice: {money(data?.totals.total_invoice)}</span>
          </div>
        </div>
      </div>

      <div className="axs-statusbar"><span>Form View</span><span style={{ marginLeft: "auto" }}>100%</span></div>

      <Dialog name="new" title="New Assignment" actions={<>
        <button type="button" className="axs-btn" disabled={!newEmp} onClick={createAssignment}>OK</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <p className="axs-note">Creates a tracking assignment for the selected customer and job, week ending {week} — the web form of the Access New assignment.</p>
        <label>Employee{" "}
          <select className="axs-combo" value={newEmp} onChange={(e) => setNewEmp(e.target.value)} aria-label="New assignment employee">
            <option value=""></option>
            {employees.map((e) => <option key={e.EmployeeID} value={e.EmployeeID}>{e.name}</option>)}
          </select>
        </label>
        <label>Pay Rate <input className="axs-input axs-white" style={{ width: 80 }} value={newPay} onChange={(e) => setNewPay(e.target.value)} aria-label="New assignment pay rate" /></label>
        <label>Bill Rate <input className="axs-input axs-white" style={{ width: 80 }} value={newBill} onChange={(e) => setNewBill(e.target.value)} aria-label="New assignment bill rate" /></label>
      </Dialog>

      <Dialog name="delete" title="Delete" alert actions={<>
        <button type="button" className="axs-btn" onClick={runDelete}>Yes</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>No</button></>}>
        Delete the {selected.size} selected assignment{selected.size === 1 ? "" : "s"} for week ending {data?.week_ending}?
        Employee adjustments are not touched (like the Access delete).
      </Dialog>

      <Dialog name="end" title="End Job Assignment" actions={<>
        <button type="button" className="axs-btn" onClick={runEnd}>OK</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <p className="axs-note">
          Ends the {selected.size} selected assignment{selected.size === 1 ? "" : "s"}: the last day worked gets the
          Access &quot;ended&quot; flag and every later day the &quot;not working&quot; flag — exactly what
          frmEndAssignment writes to the day status flags. The office version also frees the employee and raises an alert.
        </p>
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
            {customers.map((c) => <option key={c.CustomerID} value={c.CustomerID}>{c.name}</option>)}
          </select>
        </label>
        <label>Job{" "}
          <select className="axs-combo" value={xferProj} disabled={!xferCust} onChange={(e) => setXferProj(e.target.value)} aria-label="Transfer job">
            <option value=""></option>
            {xferProjects.map((p) => <option key={p.ProjectID} value={p.ProjectID}>{p.SiteName}</option>)}
          </select>
        </label>
      </Dialog>

      <Dialog name="onsite" title="OnSite" actions={<>
        <button type="button" className="axs-btn" disabled={!onsiteCo} onClick={runOnSite}>OK</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <p className="axs-note">Sets the payroll company on site for the {selected.size} selected assignment{selected.size === 1 ? "" : "s"}.</p>
        <label>Payroll Co{" "}
          <select className="axs-combo" value={onsiteCo} onChange={(e) => setOnsiteCo(e.target.value)} aria-label="Payroll company on site">
            <option value=""></option>
            {data?.payroll_cos?.map((p) => <option key={p.id} value={p.id}>{p.initials} — {p.name}</option>)}
          </select>
        </label>
      </Dialog>

      <Dialog name="cell" title="Cell # Search" actions={<>
        <button type="button" className="axs-btn" disabled={!cellQ.trim()} onClick={() => router.push(`/employees?q=${encodeURIComponent(cellQ.trim())}`)}>Search</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button></>}>
        <label>Cell number <input className="axs-input axs-white" style={{ width: 160 }} value={cellQ} onChange={(e) => setCellQ(e.target.value)} aria-label="Cell number to search" /></label>
      </Dialog>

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
