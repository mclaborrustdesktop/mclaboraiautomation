import { buildQuery } from "./format";
import type { AccessSummary, AISearchInfo, ARFilters, ARInvoices, ARReport, AuditEntry, Customer, DuplicateMatch, CustomerNote, CustomerSummary, DashboardStats, Employee, EmployeeNote, EmployeeSummary, Entity, Facet, Filters, Lookups, Page, Project, SyncStatus, SystemStatus, ProjectSummary, Tracking, TrackingSummary, User, UnlockResult, WebDevice } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "mclabor.token";

/** How people get in: "open" = demo, no sign-in; "login" = sign-in page; "gateway" = the company gateway signs people in. */
export type AccessMode = "open" | "login" | "gateway" | "passcode" | "device";

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
  }
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

/** Candidates returned with a 409 when a create looks like an existing record. */
export function duplicateMatches(e: unknown): DuplicateMatch[] | null {
  if (!(e instanceof ApiError) || e.status !== 409) return null;
  const d = e.detail as { detail?: { matches?: DuplicateMatch[] } } | undefined;
  return Array.isArray(d?.detail?.matches) ? d!.detail!.matches! : null;
}

/** 409 "someone else changed this record since you opened it": the message to show, or null. */
export function staleConflict(e: unknown): string | null {
  if (!(e instanceof ApiError) || e.status !== 409) return null;
  const d = e.detail as { detail?: { code?: string; message?: string } } | undefined;
  return d?.detail?.code === "stale" ? d.detail.message ?? "This record was changed by someone else. Reload it and try again." : null;
}

export function describeError(e: unknown): string {
  if (e instanceof ApiError) {
    const d = e.detail as { detail?: unknown } | undefined;
    if (d && typeof d.detail === "string") return d.detail;
    if (d && d.detail && typeof d.detail === "object" && "message" in (d.detail as object)) return String((d.detail as { message: unknown }).message);
    if (d && Array.isArray(d.detail)) {
      return d.detail.map((x: { loc?: unknown[]; msg?: string }) => `${(x.loc ?? []).slice(1).join(".")}: ${x.msg}`).join("; ");
    }
    return e.message;
  }
  if (e instanceof Error) return e.message;
  return "Something went wrong";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", ...(init.headers as Record<string, string> | undefined) };
  if (init.body) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${API_URL}. Is the backend running?`);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined") {
      setToken(null);
      window.dispatchEvent(new Event("mclabor:unauthorized"));
    }
    throw new ApiError(res.status, (data && data.detail && typeof data.detail === "string") ? data.detail : `Request failed (${res.status})`, data);
  }
  return data as T;
}

const json = (body: unknown) => JSON.stringify(body);

/** The Tracking Report workbook (Access: SendTrackingReportEmailAndSave exported ExportView.xlsx).
 *  Returns the file and the Access-style filename from the server. */
export async function downloadTrackingReport(week?: string): Promise<{ blob: Blob; filename: string; rows: number }> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_URL}/api/menu/tracking-report${week ? `?week=${encodeURIComponent(week)}` : ""}`, { headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const d = await res.json();
      if (typeof d.detail === "string") detail = d.detail;
    } catch { /* keep the generic message */ }
    throw new ApiError(res.status, detail);
  }
  const dispo = res.headers.get("content-disposition") ?? "";
  const m = dispo.match(/filename="([^"]+)"/);
  return { blob: await res.blob(), filename: m?.[1] ?? "Tracking Report.xlsx", rows: Number(res.headers.get("x-report-rows") ?? 0) };
}

/** Fetch any authenticated file (document store, report exports) as a blob + server filename. */
export async function downloadFile(path: string, postBody?: unknown): Promise<{ blob: Blob; filename: string }> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (postBody !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(`${API_URL}${path}`, postBody === undefined ? { headers } : { method: "POST", headers, body: JSON.stringify(postBody) });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const d = await res.json();
      if (typeof d.detail === "string") detail = d.detail;
    } catch { /* keep the generic message */ }
    throw new ApiError(res.status, detail);
  }
  const dispo = res.headers.get("content-disposition") ?? "";
  const star = dispo.match(/filename\*=UTF-8''([^;]+)/i);   // RFC 5987 (names with spaces / non-ASCII)
  const m = dispo.match(/filename="([^"]+)"/);
  return { blob: await res.blob(), filename: star ? decodeURIComponent(star[1]) : m?.[1] ?? "file" };
}

type RefInvRow = { ReferralAgencyWeekID: number; ReferralAgencyID: number | null; WeekEndingDate: string | null; PullDownReferralAgency: string | null;
  ReferralAgencyInvoiceSentUserName: string | null; ReferralAgencyInvoiceSentTimestamp: string | null; ReferralAgencyInvoiceNote: string | null;
  ReferralAgencyInvoiceEmail: string | null; ReferralAgencyInvoicePrintName: string | null; ReferralAgencyInvoicePositionAtCompany: string | null };
type KickRow = Record<string, unknown> & { key: number };
type HelpBody = { HelpTopicObjectName: string | null; HelpTopicTitle: string | null; HelpTopicText: string | null;
  HelpTopicStepByStepPath: string | null; HelpTopicAdmin: boolean };
type HelpSaved = { ok: boolean; title?: string; message?: string; focus?: string; saved?: "Insert" | "Update";
  topic?: { HelpTopicID: number; HelpTopicObjectName: string | null; HelpTopicTitle: string | null; HelpTopicText: string | null;
    HelpTopicSort: number | null; HelpTopicStepByStepPath: string | null; HelpTopicAdmin: boolean } };

export const api = {
  // auth
  login: (username: string, password: string) => request<{ access_token: string; user: User; must_change_password?: boolean }>("/api/auth/login", { method: "POST", body: json({ username, password }) }),
  /** passcode mode: the password screen (one site password, no user name) */
  unlock: (password: string) => request<UnlockResult>("/api/auth/unlock", { method: "POST", body: json({ password }) }),
  /** device mode (passwordless): get a device-step ticket with no password, then run the device credential step */
  deviceStart: () => request<{ stage: "device"; ticket: string; rp_id: string }>("/api/auth/device/start", { method: "POST" }),
  /** approved devices (WebAuthn) behind the password screen */
  deviceOptions: (ticket: string) => request<{ options: string; challenge: string }>("/api/auth/device/options", { method: "POST", body: json({ ticket }) }),
  deviceVerify: (body: { ticket: string; challenge: string; credential: unknown; bootstrap_code?: string }) => request<UnlockResult>("/api/auth/device/verify", { method: "POST", body: json(body) }),
  deviceRegisterOptions: (ticket: string) => request<{ options: string; challenge: string }>("/api/auth/device/register/options", { method: "POST", body: json({ ticket }) }),
  deviceRegisterVerify: (body: { ticket: string; challenge: string; credential: unknown }) => request<{ stage: "pending"; pairing_code: string; device_id: number }>("/api/auth/device/register/verify", { method: "POST", body: json(body) }),
  deviceStatus: (code: string) => request<{ status: string }>(`/api/auth/device/status?code=${encodeURIComponent(code)}`),
  devices: () => request<{ devices: WebDevice[]; limit: number; approved: number; enabled: boolean }>("/api/auth/devices"),
  approveDevice: (id: number, staff: string, label: string) => request<WebDevice>(`/api/auth/devices/${id}/approve`, { method: "POST", body: json({ staff, label }) }),
  revokeDevice: (id: number) => request<WebDevice>(`/api/auth/devices/${id}/revoke`, { method: "POST" }),
  me: () => request<User>("/api/auth/me"),
  changePassword: (current_password: string, new_password: string) => request<void>("/api/auth/change-password", { method: "POST", body: json({ current_password, new_password }) }),
  setUserPassword: (id: number, password: string, must_change = true) => request<void>(`/api/users/${id}/password`, { method: "POST", body: json({ password, must_change }) }),
  health: () => request<{ status: string; ai_mode: string; demo?: boolean; database?: string; environment?: string; access_mode?: AccessMode; site_mode?: "search-only" | "full" }>("/api/health"),
  /** last successful refresh from the office system (search-only mirror); applies=false in the demo */
  syncStatus: () => request<SyncStatus>("/api/sync/status"),
  lookups: () => request<Lookups>("/api/lookups"),
  systemStatus: () => request<SystemStatus>("/api/system/status"),
  dashboard: () => request<DashboardStats>("/api/dashboard"),

  // employees
  employees: (params: Record<string, string | number | boolean | null | undefined>) => request<Page<EmployeeSummary>>(`/api/employees${buildQuery(params)}`),
  employee: (id: number) => request<Employee>(`/api/employees/${id}`),
  createEmployee: (body: unknown) => request<Employee>("/api/employees", { method: "POST", body: json(body) }),
  updateEmployee: (id: number, body: unknown) => request<Employee>(`/api/employees/${id}`, { method: "PUT", body: json(body) }),
  deleteEmployee: (id: number) => request<void>(`/api/employees/${id}`, { method: "DELETE" }),
  checkEmployeeDuplicates: (body: Record<string, unknown>) => request<{ matches: DuplicateMatch[] }>("/api/employees/check-duplicates", { method: "POST", body: json(body) }),
  addEmployeeNote: (id: number, body: { EmployeeNote: string; EmployeeNoteTypeID?: number | null }) => request<EmployeeNote>(`/api/employees/${id}/notes`, { method: "POST", body: json(body) }),

  // customers
  customers: (params: Record<string, string | number | boolean | null | undefined>) => request<Page<CustomerSummary>>(`/api/customers${buildQuery(params)}`),
  customer: (id: number) => request<Customer>(`/api/customers/${id}`),
  createCustomer: (body: unknown) => request<Customer>("/api/customers", { method: "POST", body: json(body) }),
  updateCustomer: (id: number, body: unknown) => request<Customer>(`/api/customers/${id}`, { method: "PUT", body: json(body) }),
  deleteCustomer: (id: number) => request<void>(`/api/customers/${id}`, { method: "DELETE" }),
  checkCustomerDuplicates: (body: Record<string, unknown>) => request<{ matches: DuplicateMatch[] }>("/api/customers/check-duplicates", { method: "POST", body: json(body) }),
  addCustomerNote: (id: number, body: { CustomerNote: string }) => request<CustomerNote>(`/api/customers/${id}/notes`, { method: "POST", body: json(body) }),

  // projects
  projects: (params: Record<string, string | number | boolean | null | undefined>) => request<Page<ProjectSummary>>(`/api/projects${buildQuery(params)}`),
  project: (id: number) => request<Project>(`/api/projects/${id}`),
  createProject: (body: unknown) => request<Project>("/api/projects", { method: "POST", body: json(body) }),
  updateProject: (id: number, body: unknown) => request<Project>(`/api/projects/${id}`, { method: "PUT", body: json(body) }),
  deleteProject: (id: number) => request<void>(`/api/projects/${id}`, { method: "DELETE" }),

  // tracking
  trackingWeeks: () => request<{ current: string; weeks: string[] }>("/api/tracking/weeks"),
  tracking: (params: Record<string, string | number | boolean | null | undefined>) => request<Page<TrackingSummary>>(`/api/tracking${buildQuery(params)}`),
  trackingOne: (id: number) => request<Tracking>(`/api/tracking/${id}`),
  createTracking: (body: unknown) => request<Tracking>("/api/tracking", { method: "POST", body: json(body) }),
  updateTracking: (id: number, body: unknown) => request<Tracking>(`/api/tracking/${id}`, { method: "PUT", body: json(body) }),
  thisWeekSendAsText: (body: { tracking_ids: number[]; text: string }) =>
    request<{ title: string; message: string; sent: number }>("/api/tracking/send-as-text", { method: "POST", body: json(body) }),
  thisWeekHrsAutoText: (body: { customer_id: number; tracking_ids: number[]; confirm?: boolean }) =>
    request<{ title: string; message?: string; sent?: number; keep?: number[]; needs_confirm?: boolean; prompt?: string }>("/api/tracking/hrs-autotext", { method: "POST", body: json(body) }),
  thisWeekTimeText: (body: { customer_id: number; tracking_ids: number[]; time_text_id: number | null; confirm?: boolean }) =>
    request<{ title: string; message?: string; sent?: number; needs_confirm?: boolean; prompt?: string }>("/api/tracking/time-text", { method: "POST", body: json(body) }),
  semusReset: (body: { week: string; customer_id: number; project_id?: number }) =>
    request<{ cleared: number }>("/api/tracking/semus-reset", { method: "POST", body: json(body) }),
  trackingEditScreen: (params: { week?: string; customer_id?: number; project_id?: number }) => request<{
    week_ending: string; locked: boolean; latest_week_ending?: string | null; contract_problems?: { missing_wc: boolean; expired_wc: boolean; missing_gl: boolean; expired_gl: boolean; missing_contract?: boolean }; time_texts?: { id: number; display: string | null; sort: number | null }[];
    customers: { CustomerID: number; name: string; payroll_co?: string | null; status?: string | null; contract_on_file: boolean; contract_date: string | null; wcx_date?: string | null; glx_date?: string | null }[];
    assigned_customers?: { CustomerID: number; name: string; contract_on_file: boolean; contract_date: string | null; wcx_date?: string | null; glx_date?: string | null }[];
    see_customer?: boolean | null; customer_refusal?: { title: string; message: string } | null;
    health_ins_alarm?: boolean | null;
    projects: { ProjectID: number; SiteName: string }[];
    payroll_cos: { id: number; initials: string; name: string }[];
    jobapp_problem_employee_ids: number[];
    customer_info: { name: string; salesman: string | null; salesman_email?: string | null; contract_with: string | null; contract_date: string | null; payment_status?: string | null; flagship_customer_id?: number | null; invoice_note?: string | null; customer_note?: string | null; hl_sales_contract?: string | null; hl_w9?: string | null; hl_wcx?: string | null; hl_glx?: string | null; use_text_a?: boolean;
      wcx_date?: string | null; glx_date?: string | null; qb_available?: boolean;
      oldest_invoice_aging?: number | null; total_owed?: number | null;
      band_color?: string | null; band_fore?: string | null;
      total_by_job_invoice?: boolean; send_timesheets_with_invoice?: boolean } | null;
    status_flags: { id: number; flag: string; desc: string }[];
    rows: {
      tracking_id: number; version: string; customer_id: number; project_id: number; employee_id: number;
      payroll_initials: string | null; job: string | null; first: string | null; middle: string | null;
      last: string | null; city: string | null; cell: string | null; wcc_state: string | null; wcc: string | null;
      grade: string | null; sent_email: boolean; sent_text: boolean; dir_verified: boolean; margin: number | null;
      day_flags: { sat: number | null; sun: number | null; mon: number | null; tue: number | null; wed: number | null; thu: number | null; fri: number | null };
      notes_count: number;
      hours: { sat: number; sun: number; mon: number; tue: number; wed: number; thu: number; fri: number };
      pay_rate: number | null; bill_rate: number | null; bill_rate_ot: number | null; total_hours: number | null; invoice_amount: number | null;
      assignment_user: string | null; assignment_ts: string | null; hours_note: string | null;
      extra: Record<string, string | number | null>;
      row_color?: string | null;
    }[];
    totals: { total_hours: number; total_invoice: number | null; total_payroll: number | null;
      total_wcc_tracking_profit?: number | null; cpm?: number | null };   // the shared password gets null (withheld), never 0
    margin_history?: { week_ending: string; total: number | null; margin: number | null }[];
    bill_rates?: { grade: string | null; rate: number | null; note: string | null; user: string | null; timestamp: string | null }[];
    customer_week?: { cust_color_flag: string | null; all_hours_in: boolean; invoice_num: string | null;
      invoice_sent: boolean; invoice_note: string | null; schedule_sent: string | null; ready_to_invoice?: boolean;
      ready_user?: string | null; ready_ts?: string | null; sent_user?: string | null; sent_ts?: string | null } | null;
  }>(`/api/tracking/edit-screen${buildQuery(params as Record<string, string | number | undefined>)}`),
  // the Access This Week workflows ported from the VBA
  endTracking: (id: number, last_day: string) =>
    request<{ tracking_id: number; last_day: string; employee_freed: boolean; notices: string[] }>(`/api/tracking/${id}/end`, { method: "POST", body: json({ last_day }) }),
  deleteSelected: (ids: number[], week: string) =>
    request<{ deleted: number; employees_freed: number[]; project_weeks_removed: number; customer_weeks_removed: number;
      customers_set_status_9: number[];
      future: { tracking_id: number; employee_id: number; employee: string; week_ending: string; customer: string; job: string; total_hours: number }[] }>(
      "/api/tracking/delete-selected", { method: "POST", body: json({ ids, week }) }),
  deleteFuture: (ids: number[]) => request<{ deleted: number }>("/api/tracking/delete-future", { method: "POST", body: json({ ids }) }),
  onsitePerWeek: (week: string, payroll_co_id?: number) =>
    request<{ week_ending: string; payroll_cos: { id: number; initials: string; name: string }[];
      rows: { week_ending: string; payroll: string | null; first: string | null; last: string | null; mi: string | null;
        customer: string | null; salesman: string | null; thw: number; fwa: string | null; cell: string | null; job: string | null }[] }>(
      `/api/tracking/onsite-per-week${buildQuery({ week, payroll_co_id })}`),
  gradeChange: (id: number, grade: string | null) =>
    request<{ tracking_id: number; grade: string | null; bill_rate: number | null; bill_rate_ot: number | null; notice: string | null }>(
      `/api/tracking/${id}/grade-change`, { method: "POST", body: json({ grade }) }),
  setCustomerWeek: (body: { customer_id: number; week: string; cust_color_flag?: string | null; all_hours_in?: boolean; set_color?: boolean }) =>
    request<{ cust_color_flag: string | null; all_hours_in: boolean }>("/api/tracking/customer-week", { method: "POST", body: json(body) }),
  // pass 3: the secondary forms and reports
  historyUpdate: (id: number) => request<Record<string, unknown> & { version: string; wccs: { wcc: string; desc: string }[];
    multipliers: Record<string, number | null>; bill_rates: Record<string, number | null> }>(`/api/tracking/${id}/history-update`),
  wccRates: (wcc: string, state_id?: number | null, payroll_co_id?: number | null) =>
    request<{ desc: string | null; tracking: number | null; code: number | null }>(`/api/tracking/wcc-rates${buildQuery({ wcc, state_id: state_id ?? undefined, payroll_co_id: payroll_co_id ?? undefined })}`),
  jobInfo: (project_id: number) => request<{ text: string }>(`/api/tracking/job-info/${project_id}`),
  employeesOnJob: (project_id: number, week: string) => request<{ site_name: string | null; names: string[] }>(`/api/tracking/employees-on-job${buildQuery({ project_id, week })}`),
  unassignedPreview: () => request<{ count: number }>("/api/tracking/unassigned-to-available"),
  unassignedApply: () => request<{ updated: number }>("/api/tracking/unassigned-to-available", { method: "POST" }),
  dateTime: (kind: "verify" | "invoice", week: string) => request<{ title: string; times: { id: number; time: string }[]; default_date: string;
    default_time_id: number; last_date: string | null; last_time_id: number | null }>(`/api/tracking/date-time${buildQuery({ kind, week })}`),
  saveDateTime: (kind: "verify" | "invoice", date: string, time_id: number) =>
    request<{ ok: boolean }>("/api/tracking/date-time", { method: "POST", body: json({ kind, date, time_id }) }),
  refreshTracking: (body: { scope: "all" | "job" | "employee"; week: string; customer_id: number; project_id?: number; tracking_id?: number; pass_code?: string }) =>
    request<{ refreshed: number }>("/api/tracking/refresh", { method: "POST", body: json(body) }),
  /** ConcurrentOfficeStaff_Tracking (tblConcurrentOfficeStaff) - customer_id undefined = only remove this user's rows */
  screenPresence: (customer_id: number | undefined, week: string) =>
    request<{ visible: boolean; others: string[]; value: string | null }>(`/api/tracking/presence${buildQuery({ customer_id, week })}`, { method: "POST" }),
  screenPresenceLeave: () => request<{ ok: boolean }>("/api/tracking/presence/leave", { method: "POST" }),
  newAssignmentCheck: (customer_id: number) => request<{ ok: boolean; isg: boolean; isg_message: string | null }>(`/api/tracking/new-assignment/check${buildQuery({ customer_id })}`),
  assignmentCandidates: (week: string, q?: string) => request<{ employee_id: number; name: string; payroll_co_on_site_id: number | null; payroll: string | null;
    city: string | null; cell: string | null }[]>(`/api/tracking/assignment-candidates${buildQuery({ week, q: q || undefined })}`),
  newAssignment: (body: { week: string; customer_id: number; project_id: number | null; start_day: number | null;
    employees: { employee_id: number; payroll_co_on_site_id: number | null }[]; confirm_no_wcc: boolean; isg_override: boolean }) =>
    request<{ created: number[]; message: string } | { needs_confirm: true; title: string; prompt: string }>("/api/tracking/new-assignment", { method: "POST", body: json(body) }),
  datasheetViews: (form: string) => request<{ view: string; note: string | null }[]>(`/api/tracking/views/${encodeURIComponent(form)}`),
  datasheetView: (form: string, view: string) =>
    request<{ column: string; order: number; width: number; hidden: boolean; label: string | null }[]>(`/api/tracking/views/${encodeURIComponent(form)}/${encodeURIComponent(view)}`),
  saveDatasheetView: (form: string, view: string, columns: { column: string; order: number; width: number; hidden: boolean; label: string | null }[], note: string | null) =>
    request<{ view: string; new: boolean }>(`/api/tracking/views/${encodeURIComponent(form)}/${encodeURIComponent(view)}`, { method: "PUT", body: json({ columns, note }) }),
  deleteDatasheetView: (form: string, view: string) =>
    request<{ deleted: number }>(`/api/tracking/views/${encodeURIComponent(form)}/${encodeURIComponent(view)}`, { method: "DELETE" }),
  /** frmAssignedEmployeeSearch opened from the This Week menus: Employee Licenses, Email Addresses, Smart Phone, Face Meeting, OSHA, Attendance, Deleted Employees Tracking */
  assignedSearchMode: (mode: string, o: { week?: string; work_date?: string; start?: string; end?: string; current_week_vs?: string } = {}) =>
    request<{ rows: Record<string, unknown>[]; this_week: string; unavailable_columns: string[]; current_week_vs: string[]; start: string | null; end: string | null; work_date: string; assigned_status_id: number }>(
      `/api/tracking/assigned-search/mode?mode=${encodeURIComponent(mode)}${Object.entries(o).filter(([, v]) => v).map(([k, v]) => `&${k}=${encodeURIComponent(String(v))}`).join("")}`),
  /** frmSickHoursSearch ("Sick Hours Report - All") and frmIAndTSearch ("Tracking Search") */
  sickHours: (year: string, payrollCoId: number, fill: string) =>
    request<{ rows: Record<string, unknown>[]; unavailable_columns: string[]; years: { value: string; label: string }[];
      payroll_cos: { id: number; initials: string | null; active: string; name: string | null }[]; this_year: number }>(
      `/api/tracking/sick-hours?year=${encodeURIComponent(year)}&payroll_co_id=${payrollCoId}&fill=${encodeURIComponent(fill)}`),
  /** Class B report forms: frmInvoicesByWeekSearch, frmMarginByWeekSearch (14 week columns) */
  invoicesByWeek: (start: string, end: string) => request<{ rows: Record<string, unknown>[]; weeks: string[] }>(`/api/tracking/invoices-by-week?start=${start}&end=${end}`),
  marginByWeek: (start: string, end: string) => request<{ rows: Record<string, unknown>[]; weeks: string[] }>(`/api/tracking/margin-by-week?start=${start}&end=${end}`),
  /** frmEmployeeHoursByWeekSearch / frmEmployeeHoursByMonthSearch */
  employeeHours: (kind: "week" | "month", p: { year: number; quarter?: string; start?: string; end?: string; hours_type?: string; work_hours?: string }) => {
    const q = new URLSearchParams({ kind, year: String(p.year) });
    for (const k of ["quarter", "start", "end", "hours_type", "work_hours"] as const) if (p[k]) q.set(k, p[k] as string);
    return request<{ rows: Record<string, unknown>[]; years: number[]; payroll_cos: { id: number; initials: string | null }[] }>(`/api/tracking/employee-hours?${q}`);
  },
  /** frmYearlyRevenueSearch / frmEmployeeReviewSearch / frmFullTimeEmployeesByMonthSearch */
  yearlyRevenue: () => request<{ rows: Record<string, unknown>[]; years: number[]; captions: string[]; message: string | null }>(`/api/tracking/yearly-revenue`),
  employeeReviews: (weeksAssigned: boolean) => request<{ rows: Record<string, unknown>[] }>(`/api/tracking/employee-reviews?weeks_assigned=${weeksAssigned}`),
  fullTimeByMonth: (year: number) => request<{ rows: Record<string, unknown>[]; blocked?: string; years: number[]; payroll_cos: { id: number; initials: string | null }[] }>(`/api/tracking/full-time-employees-by-month?year=${year}`),
  /** frmProjectSearch ("Current Jobs") */
  currentJobs: (week: string) => request<{ rows: Record<string, unknown>[]; week_ending: string; unavailable: string[] }>(`/api/tracking/project-search/current-jobs?week=${week}`),
  /** frmEmployeeSearch3 "Duplicate Mobile Phone" (cmdSearchDuplicates of frmEmployeeDataEntry) */
  duplicateMobilePhone: (id: number) => request<{ rows: Record<string, unknown>[]; title: string; unavailable_columns: string[] }>(`/api/tracking/duplicate-mobile-phone/${id}`),
  /** frmAssignedEmployeeSearch "Employee Work History" (opened by frmEmployeeDataEntry.cmdEmployeeWorkHistory) */
  employeeWorkHistory: (id: number, o: { start?: string; end?: string; adjustments: number }) => request<{ rows: Record<string, unknown>[]; full_name: string; years: number[];
    payroll_cos: { id: number; initials: string | null; name: string | null; active: string; sort: number }[]; unavailable_columns: string[] }>(
    `/api/tracking/employee-work-history/${id}?adjustments=${o.adjustments}${o.start ? `&start=${o.start}` : ""}${o.end ? `&end=${o.end}` : ""}`),
  /** frmEmployeeDataEntry (read-only window): the approved header fields of one employee */
  employeeDataEntry: (id: number) => request<{ EmployeeID: number; EmFirstName: string; EmMiddle: string | null; EmLastName: string; EmEmployeeStatusID: number | null; EmGradeID: number | null; Placeholder: boolean;
    EmployeeDuplicate: boolean; Recruiter: boolean; EmUseTextA: boolean; EmMobilePhone: string | null; EmEntryTimestamp: string | null; EmEntryUserName: string | null; CopyForMobileApp: string;
    statuses: { id: number; label: string }[]; grades: { id: number; label: string }[] }>(`/api/tracking/employee-data-entry/${id}`),
  /** frmProjectSearch modes All Jobs / OCIP Jobs / Rate Jobs / Shift Differential Jobs / Job Employees */
  projectJobs: (mode: string) => request<{ rows: Record<string, unknown>[]; mode: string; unavailable: string[] }>(`/api/tracking/project-search/jobs?mode=${encodeURIComponent(mode)}`),
  /** frmMultipleJobsPerEmployeeSearch */
  multipleJobs: (week: string) => request<{ rows: Record<string, unknown>[]; week_ending: string }>(`/api/tracking/multiple-jobs?week=${week}`),
  /** frmCheckWeeklyRatesSearch */
  checkWeeklyRates: (week: string) => request<{ rows: Record<string, unknown>[]; week_ending: string; salesmen: { id: number; name: string }[]; payroll_cos: { id: number; initials: string | null }[] }>(
    `/api/tracking/check-weekly-rates?week=${week}`),
  checkRatesSalesman: (customerId: number, weekEnding: string, salesmanId: number | null) =>
    request<{ customer_weeks_updated: number }>(`/api/tracking/check-weekly-rates/salesman`, { method: "POST", body: JSON.stringify({ customer_id: customerId, week_ending: weekEnding, salesman_id: salesmanId }) }),
  /** Class B search forms: frmActiveCustomersSearch, frmWCCOnSiteSearch */
  activeCustomers: (week: string) => request<{ rows: Record<string, unknown>[]; week_ending: string }>(`/api/tracking/active-customers?week=${week}`),
  wccOnSite: (week: string) => request<{ rows: Record<string, unknown>[]; week_ending: string }>(`/api/tracking/wcc-on-site?week=${week}`),
  vacationHours: (year: string, payrollCoId: number) =>
    request<{ rows: Record<string, unknown>[]; blocked: string | null; years: { value: string; label: string }[];
      payroll_cos: { id: number; initials: string | null; active: string; name: string | null }[] }>(
      `/api/tracking/vacation-hours?year=${encodeURIComponent(year)}&payroll_co_id=${payrollCoId}`),
  trackingSearchCustomers: () => request<{ customers: { id: number; name: string | null; flagship: number | null }[] }>("/api/tracking/tracking-search/customers"),
  trackingSearch: (week?: string, customerId?: number) =>
    request<{ rows: Record<string, unknown>[]; this_week: string; contacts?: Record<string, unknown>[] }>(
      `/api/tracking/tracking-search?${week ? `week=${week}` : ""}${customerId ? `&customer_id=${customerId}` : ""}`),
  assignedSearch: (mode: "job_app" | "mls" | "tsheets", start?: string, end?: string) =>
    request<{ rows: Record<string, unknown>[]; this_week: string; salesmen: { id: number; name: string | null; email: string | null }[];
      payroll_cos: { id: number; initials: string | null; active: string; name: string | null }[];
      time_texts: { id: number; display: string | null; sort: number | null }[]; flags: { id: number; flag: string; desc: string | null }[] }>(
      `/api/tracking/assigned-search?mode=${mode}${start ? `&start=${start}` : ""}${end ? `&end=${end}` : ""}`),
  employeeNotes: (employeeId: number, showCompleted: boolean) =>
    request<{ full_name: string; notes: Record<string, unknown>[]; types: { id: number; name: string }[]; review_types: { id: number; name: string; active: boolean | null }[];
      customers: { id: number; name: string }[]; open_review: string | null }>(`/api/tracking/employee-notes/${employeeId}?show_completed=${showCompleted}`),
  addTrackingEmployeeNote: (employeeId: number, body: Record<string, unknown>) =>
    request<{ EmployeeNoteID: number }>(`/api/tracking/employee-notes/${employeeId}`, { method: "POST", body: json(body) }),
  updateEmployeeNote: (noteId: number, body: Record<string, unknown>) =>
    request<{ EmployeeNoteID?: number; needs_confirm?: boolean; title?: string; prompt?: string }>(`/api/tracking/employee-notes/note/${noteId}`, { method: "PUT", body: json(body) }),
  deleteEmployeeNotes: (employeeId: number, ids: number[]) =>
    request<{ deleted: number }>(`/api/tracking/employee-notes/${employeeId}/delete`, { method: "POST", body: json({ ids }) }),
  employeeNoteReview: (employeeId: number, action: "request" | "schedule" | "complete", body: { date?: string | null; review_type_id?: number | null }) =>
    request<{ EmployeeNoteID?: number; cancelled?: boolean }>(`/api/tracking/employee-notes/${employeeId}/review`, { method: "POST", body: json({ action, ...body }) }),
  assignedEmNote5: (employeeId: number, note: string | null) =>
    request<{ EmNote5: string | null }>(`/api/tracking/assigned-search/emnote5/${employeeId}`, { method: "PUT", body: json({ note }) }),
  assignedHealthNotes: (employeeId: number, payrollCoOnSiteId: number, note: string | null) =>
    request<{ HealthInsuranceNotes: string | null }>(`/api/tracking/assigned-search/health-notes/${employeeId}`, { method: "PUT", body: json({ payroll_co_on_site_id: payrollCoOnSiteId, note }) }),
  referralAgencyName: (trackingId: number, name: string | null) =>
    request<{ PullDownReferralAgency: string; PullDownReferralAgencyID: number }>(`/api/tracking/${trackingId}/referral-agency-name`, { method: "PUT", body: json({ name }) }),
  employeeAssignmentSearch: (statusMode: number, fill: string[]) =>
    request<{ rows: Record<string, unknown>[] }>(`/api/tracking/employee-assignment-search?status_mode=${statusMode}&fill=${encodeURIComponent(fill.join(","))}`),
  employeeAssignmentCheck: (body: { customer_id: number; project_id: number | null; keys: string[]; status_mode: number; fill: string }) =>
    request<{ title?: string; message?: string; issues?: string; confirm?: string; count?: number; caption: string;
      selected: { employee_id: number; payroll_co_on_site_id: number | null }[] }>("/api/tracking/employee-assignment-search/check", { method: "POST", body: json(body) }),
  futureAssignments: (week: string, ids: number[]) =>
    request<{ rows: Record<string, unknown>[] }>(`/api/tracking/future-assignments?week=${week}&ids=${ids.join(",")}`),
  addFutureAssignments: (picks: { tracking_id: number; week_ending: string }[], new_assignment_ids: number[] = []) =>
    request<{ message: string; created: number[] }>("/api/tracking/future-assignments", { method: "POST", body: json({ picks, new_assignment_ids }) }),
  transferJobs: (customerId: number) => request<{ ProjectID: number; SiteName: string }[]>(`/api/tracking/transfer/jobs?customer_id=${customerId}`),
  transferCustomers: () => request<{ CustomerID: number; name: string; active: boolean }[]>("/api/tracking/transfer/customers"),
  transferCandidates: (week: string, customerId: number, projectId: number) =>
    request<{ EmployeeID: number; PayrollCoOnSiteID: number | null; EmFirstName: string | null; EmLastName: string | null; EmMiddle: string | null;
      PayrollCoOnSiteInitials: string | null }[]>(`/api/tracking/transfer/candidates?week=${week}&customer_id=${customerId}&project_id=${projectId}`),
  transfer: (body: { week: string; from_customer_id: number; from_project_id: number | null; end_day: number | null; to_customer_id: number | null;
    to_project_id: number | null; start_day: number | null; employees: { employee_id: number; payroll_co_on_site_id: number | null }[] }) =>
    request<{ message: string; created: number[]; ended: number[]; per_diem: string | null }>("/api/tracking/transfer", { method: "POST", body: json(body) }),
  wccPayrollReportInit: () =>
    request<{ states: { id: number; state: string }[]; payroll_cos: { id: number; initials: string | null; active: string; name: string | null }[];
      payroll_co_names: Record<string, string | null>; years: { year: number; min: string; max: string }[]; update_logic: { id: number; name: string; desc: string }[];
      ma_others: { states: string | null; ids: string | null }; adjust_ny: { start: string; end: string } }>("/api/tracking/wcc-payroll-report/init"),
  wccPayrollReportRefresh: (body: { start: string | null; end: string | null; state_ids: number[]; payroll_co_ids: number[]; address_state_type: number;
    adjust_ny: boolean; no_employee_exclusions: boolean; updates: number[] }) =>
    request<{ rows?: Record<string, unknown>[]; message?: string; title?: string }>("/api/tracking/wcc-payroll-report/refresh", { method: "POST", body: json(body) }),
  onsiteSearch: (start: string, end: string) =>
    request<{ rows: Record<string, unknown>[]; counts: Record<string, unknown>[]; years: { year: number; min: string; max: string }[];
      payroll_cos: { id: number; initials: string | null; name: string | null; active: string }[] }>(`/api/tracking/onsite-search?start=${start}&end=${end}`),
  sentRows: (kind: "schedules" | "verify" | "invoices", week: string) =>
    request<{ rows: Record<string, unknown>[]; assign_week: number; assign_year: number }>(`/api/tracking/sent/${kind}?week=${week}`),
  sentEmail: (kind: "schedules" | "verify" | "invoices", body: { week: string; customer_ids?: number[]; notes?: string | null; show_rates?: boolean;
    show_cell?: boolean; due_date?: string | null; due_time?: string | null; confirm_missing_contacts?: boolean; confirm_missing_files?: boolean }) =>
    request<{ title: string; message?: string; needs_confirm?: "contacts" | "files"; needs_date_time?: boolean; prompt?: string; sent?: number }>(
      `/api/tracking/sent/${kind}/email`, { method: "POST", body: json(body) }),
  sentInvoiceReady: (week: string, customerId: number, ready: boolean) =>
    request<{ ReadyToInvoice: boolean }>("/api/tracking/sent/invoices/ready", { method: "POST", body: json({ week, customer_id: customerId, ready }) }),
  sentInvoicesSetAllReady: (week: string) =>
    request<{ updated: number }>("/api/tracking/sent/invoices/set-all-ready", { method: "POST", body: json({ week }) }),
  contractReport: (week: string) => request<{ rows: Record<string, unknown>[] }>(`/api/tracking/contract-report?week=${week}`),
  contractReportOpen: (week: string, customerIds: number[]) =>
    request<{ results: { customer: string; link: string | null; message: string | null }[] }>("/api/tracking/contract-report/open", { method: "POST", body: json({ week, customer_ids: customerIds }) }),
  contractReportNote: (customerId: number, note: string | null) =>
    request<{ ContractReportNote: string | null }>(`/api/tracking/contract-report/${customerId}/note`, { method: "PUT", body: json({ note }) }),
  assignedLiveCheck: (trackingIds: number[], send: boolean) =>
    request<{ count: number; title: string; message: string }>(`/api/tracking/assigned-search/live-check?send=${send}`, { method: "POST", body: json({ tracking_ids: trackingIds }) }),
  assignedHLColor: (trackingId: number, field: "HLinkTimesheet" | "HLinkTimesheetCV", color: string | null) =>
    request<{ auto_text: boolean }>("/api/tracking/assigned-search/hl-color", { method: "POST", body: json({ tracking_id: trackingId, field, color }) }),
  assignedClearHL: (trackingId: number, field: "HLinkTimesheet" | "HLinkTimesheetCV") =>
    request<{ ok: boolean }>("/api/tracking/assigned-search/clear-hl", { method: "POST", body: json({ tracking_id: trackingId, field, color: null }) }),
  assignedAutoText: (trackingId: number, confirm: boolean) =>
    request<{ title: string; message?: string; needs_confirm?: boolean; prompt?: string }>("/api/tracking/assigned-search/auto-text", { method: "POST", body: json({ tracking_id: trackingId, confirm }) }),
  assignedSendText: (freehand: boolean, body: { tracking_ids: number[]; freehand?: string | null; time_text_id?: number | null; confirm?: boolean }) =>
    request<{ title: string; message?: string; needs_confirm?: boolean; prompt?: string }>(`/api/tracking/assigned-search/send-text?freehand=${freehand}`, { method: "POST", body: json(body) }),
  assignedEmailSalesman: (body: { report: "hours" | "tsheets"; salesman_id: number | null; start: string; end: string }) =>
    request<{ message: string }>("/api/tracking/assigned-search/email-salesman", { method: "POST", body: json(body) }),
  s2List: () => request<{ id: number; s2: string; active: string }[]>("/api/tracking/s2-list"),
  setS2: (id: number, s2_id: number | null, expected_version: string) =>
    request<{ note_id: number; employee_id: number }>(`/api/tracking/${id}/s2`, { method: "POST", body: json({ s2_id, expected_version }) }),
  s2Notes: (employee_id: number) => request<Record<string, unknown>[]>(`/api/tracking/s2-notes/${employee_id}`),
  s2NoteUpdate: (note_id: number, note: string) => request<{ ok: boolean }>(`/api/tracking/s2-notes/note/${note_id}`, { method: "PUT", body: json({ note }) }),
  s2NotesDelete: (ids: number[]) => request<{ deleted: number }>("/api/tracking/s2-notes/delete", { method: "POST", body: json({ ids }) }),
  trackingSalesmen: () => request<{ id: number; first: string; name: string; email: string | null }[]>("/api/tracking/salesmen"),
  emailReport: (body: { kind: "schedule" | "timesheet"; week: string; customer_id: number; contacts: { email: string; first_name?: string | null }[];
    tracking_ids: number[]; salesman_ids?: number[] | null; show_rates: boolean; show_cell: boolean; show_hours: boolean; notes: string }) =>
    request<{ sent: number; recipients: string[]; message: string }>("/api/tracking/email-report", { method: "POST", body: json(body) }),
  /** cmdEmailVHours_Click: one rptVerifyWorkHours e-mail per selected contact (PDF + HTML body), salesman CC with notes */
  emailVHours: (body: { week: string; customer_id: number; tracking_ids: number[]; contacts: { email: string; first_name?: string | null }[];
    notes: string | null; due_date: string | null; due_time: string | null }) =>
    request<{ sent: number; recipients: string[]; cc: string[]; stamped: number; title: string; message: string }>("/api/tracking/email-vhours", { method: "POST", body: json(body) }),
  /** cmdEmailFutureCalls_Click: rptFutureCallReport per selected salesman (HTML body) */
  emailFutureCalls: (salesman_ids: number[]) =>
    request<{ sent: number; title: string; message: string }>("/api/tracking/email-future-calls", { method: "POST", body: json({ salesman_ids }) }),
  /** frmTrackingEditCustomerWeeks.chkReadyToInvoice (Missing Bill Rate check when checking; stamps on both) */
  customerWeekReady: (body: { week: string; customer_id: number; ready: boolean; project_id: number | null }) =>
    request<{ ok: boolean; title?: string; message?: string; ready_user?: string; ready_ts?: string }>("/api/tracking/customer-week/ready", { method: "POST", body: json(body) }),
  /** frmEmployeeMenuSearch ("Employee Menu"): the week's tracking employees (tblEmployeeMenuSearchHolding) */
  employeeMenu: (week: string) =>
    request<{ week_ending: string; rows: (Record<string, unknown> & { key: string; CustomerID: number; EmployeeID: number; WeekEndingDate: string })[] }>(`/api/tracking/employee-menu?week=${week}`),
  /** basMcLabor.PassCode (the office pass code; 403 "The pass code entered was not correct.") */
  checkPassCode: (code: string) => request<{ ok: boolean }>("/api/tracking/pass-code", { method: "POST", body: json({ code }) }),
  /** FillCustomerMenu + frmCustomerMenu (six customers per row) */
  customerMenu: (week: string) => request<{ ok?: boolean; title?: string; message?: string; week_ending: string; all_placeholders: string;
    setup?: { CustomerID: number; CustBusName: string | null; SalesmanID: number | null; Salesman?: string | null;
      AccountsReceivable?: string | null; Invoices?: string | null; VerifyHours?: string | null }[];
    show_setup?: boolean; show_job_app?: boolean;
    customers: { CustomerID: number; CustBusName: string | null; CustColorFlag: string | null; CompanyProfitMargin: number | null; AllHoursIn: boolean;
      PayrollCoInitials: string | null; PayrollCoColor: string | null; PayrollCoFore: string | null; Placeholders: string | null }[];
    counts: { initials: string; back: string | null; fore: string | null; count: number }[] }>(`/api/tracking/customer-menu?week=${week}`),
  customerSetupFirstDay: (ids: number[]) => request<Record<number, string | null>>(`/api/tracking/customer-menu/first-day?ids=${ids.join(",")}`),
  jobAppStatus: (week: string) => request<{ EmFirstName: string | null; EmLastName: string | null; EmMiddle: string | null; JobApplicationStatusDesc: string | null;
    CustomerBusName: string | null; SiteName: string | null; AssignmentUserName: string | null; AssignmentDate: string | null }[]>(`/api/tracking/job-app-status?week=${week}`),
  customerMenuResetColors: (week: string, pass_code: string) =>
    request<{ cleared: number }>("/api/tracking/customer-menu/reset-colors", { method: "POST", body: json({ week, pass_code }) }),
  /** cmdSendAsTextSalesmen_Click */
  salesmanSendText: (body: { salesman_ids: number[]; text: string | null; customer_id: number | null }) =>
    request<{ ok: boolean; title: string; message: string }>("/api/tracking/salesman-send-text", { method: "POST", body: json(body) }),
  /** cmdTextVerifyOnJob_Click */
  textVerifyOnJob: (body: { customer_id: number | null; project_id: number | null; tracking_ids: number[] }) =>
    request<{ ok: boolean; title: string; message: string }>("/api/tracking/text-verify-on-job", { method: "POST", body: json(body) }),
  /** cmdTextDirectionsSalesmen_Click */
  textDirectionsSalesmen: (body: { customer_id: number | null; project_id: number | null; salesman_ids: number[]; tracking_ids: number[] }) =>
    request<{ ok: boolean; title: string; message: string }>("/api/tracking/text-directions-salesmen", { method: "POST", body: json(body) }),
  /** cmdEmailDirectionsSalesmen: rptJobDirections (first sheet employee) to each X salesman with an e-mail */
  emailDirectionsSalesmen: (body: { week: string; customer_id: number | null; project_id: number | null; salesman_ids: number[]; tracking_ids: number[] }) =>
    request<{ ok: boolean; title: string; message: string }>("/api/tracking/email-directions-salesmen", { method: "POST", body: json(body) }),
  /** cmdSendDirections: the checks + frmTrackingDirectionsRates rows, then the send */
  sendDirectionsRates: (body: { week: string; customer_id: number | null; project_id: number | null; tracking_ids: number[] }) =>
    request<{ ok: boolean; title?: string; message?: string; ok_enabled?: boolean; rows?: Record<string, unknown>[] }>(
      "/api/tracking/send-directions/rates", { method: "POST", body: json(body) }),
  sendDirections: (body: { week: string; customer_id: number | null; project_id: number | null; tracking_ids: number[] }) =>
    request<{ ok: boolean; title: string; message: string }>("/api/tracking/send-directions", { method: "POST", body: json(body) }),
  /** cmdTrackingExportImportHours: the uploaded "Tracking Hours Import.xlsx" */
  importHours: (body: { week: string; filename: string; file_time: string | null; data_b64: string; confirm: boolean }) =>
    request<{ ok: boolean; title: string; message: string; ask?: boolean; problems?: Record<string, unknown>[]; columns?: string[] }>(
      "/api/tracking/import-hours", { method: "POST", body: json(body) }),
  /** frmCustomerImportUpdateProcess (Import to Update Hunter) */
  importHunterMeta: () => request<{ hunters: { id: number; name: string }[];
    fields: { id: number; desc: string | null; field: string | null; default: string | null; sort: number | null; match: boolean; control: string | null;
      required: boolean; hidden: boolean }[] }>("/api/tracking/import-hunter/meta"),
  importHunterRead: (body: { filename: string; data_b64: string }) =>
    request<{ fields: string[]; rows: Record<string, unknown>[]; match: { ImportField: string; FieldID: number | null }[] }>(
      "/api/tracking/import-hunter/read", { method: "POST", body: json(body) }),
  importHunterCheck: (body: { rows: { CustomerImportUpdateID: number; CustomerID: number | null; CustBusName: string | null }[] }) =>
    request<{ ok: boolean; title: string; message: string; status?: Record<string, string> }>("/api/tracking/import-hunter/check", { method: "POST", body: json(body) }),
  importHunterImport: (body: { customer_ids: number[]; hunter_id: number | null }) =>
    request<{ ok: boolean; title: string; message: string; updated: number }>("/api/tracking/import-hunter/import", { method: "POST", body: json(body) }),
  /** frmEmployeeImportCarriersProcess (Employee Import Carriers) */
  importCarriersMeta: () => request<{ carriers: { id: number; carrier: string | null; match: string | null; address: string | null; prefix_one: boolean }[];
    fields: { id: number; desc: string | null; field: string | null; default: string | null; sort: number | null; match: boolean; control: string | null;
      required: boolean; hidden: boolean }[] }>("/api/tracking/import-carriers/meta"),
  importCarriersRead: (body: { filename: string; data_b64: string }) =>
    request<{ fields: string[]; rows: Record<string, unknown>[]; match: { ImportField: string; FieldID: number | null }[] }>(
      "/api/tracking/import-carriers/read", { method: "POST", body: json(body) }),
  importCarriersAnalyze: (body: { rows: Record<string, unknown>[]; match: { ImportField: string; FieldID: number | null }[]; next_id: number }) =>
    request<{ ok: boolean; title: string; message: string; next_id?: number; hide_problem?: boolean; columns?: Record<string, boolean>;
      rows: { EmployeeImportCarriersID: number; Row: number | null; EmFirstName: string | null; EmLastName: string | null; EmMobilePhone: string | null;
        ImportCarrier: string | null; EmCellCarrierID: number | null; ImportTextMsgAddress: string | null; TextMsgAddress: string | null;
        ImportStatus: string | null; EmployeeID: number | null }[] }>("/api/tracking/import-carriers/analyze", { method: "POST", body: json(body) }),
  importCarriersCheck: (body: { rows: Record<string, unknown>[]; carrier_text: string | null }) =>
    request<{ ok: boolean; title: string; message: string; status?: Record<string, string> }>("/api/tracking/import-carriers/check", { method: "POST", body: json(body) }),
  importCarriersImport: (body: { rows: { EmployeeImportCarriersID?: number; EmployeeID: number | null; EmCellCarrierID: number | null; TextMsgAddress: string | null }[] }) =>
    request<{ ok: boolean; title: string; message: string; updated?: number; contacts?: number; guard?: boolean; rows?: Record<string, string[]> }>("/api/tracking/import-carriers/import", { method: "POST", body: json(body) }),
  /** cmdHLinkTimesheetBrowse: the chosen file goes to the website's document store; cmdRefreshHL: the links follow the stored documents */
  timesheetFile: (body: { tracking_id: number; field: string; filename: string; data_b64: string }) =>
    request<{ ok: boolean; value: string; size: number }>("/api/tracking/timesheet-file", { method: "POST", body: json(body) }),
  customerHyperlinks: (customerId: number) =>
    request<{ ok: boolean; title: string; message: string }>(`/api/tracking/customer-hyperlinks/${customerId}`, { method: "POST" }),
  /** the six import wizards (frm<X>ImportProcess): app/routers/tracking_imports.py */
  importMeta: (kind: string) => request<{ caption: string; initials: string; lists: Record<string, (string | number | null)[][]>;
    fields: { id: number; desc: string | null; field: string | null; default: string | null; sort: number | null; match: boolean; control: string | null;
      required: boolean; hidden: boolean }[] }>(`/api/tracking/imports/${kind}/meta`),
  importRead: (kind: string, body: { filename: string; data_b64: string }) =>
    request<{ fields: string[]; rows: Record<string, unknown>[]; match: { ImportField: string; FieldID: number | null }[] }>(
      `/api/tracking/imports/${kind}/read`, { method: "POST", body: json(body) }),
  importAnalyze: (kind: string, body: { rows: Record<string, unknown>[]; match: { ImportField: string; FieldID: number | null }[]; hold: Record<string, unknown>[]; next_id: number }) =>
    request<{ ok: boolean; title: string; message: string; next_id?: number; hide_problem?: boolean; columns?: Record<string, boolean>; rows?: Record<string, unknown>[] }>(
      `/api/tracking/imports/${kind}/analyze`, { method: "POST", body: json(body) }),
  importCheck: (kind: string, body: { hold: Record<string, unknown>[]; params: Record<string, string> }) =>
    request<{ ok: boolean; title: string; message: string; status?: Record<string, string> }>(`/api/tracking/imports/${kind}/check`, { method: "POST", body: json(body) }),
  importRun: (kind: string, body: { hold: Record<string, unknown>[]; params: Record<string, string> }) =>
    request<{ ok: boolean; title: string; message: string; guard?: boolean; findings?: string[]; rows?: Record<string, string[]> }>(`/api/tracking/imports/${kind}/import`, { method: "POST", body: json(body) }),
  importStateCity: (body: { state_id: number; city: string; create: boolean }) =>
    request<{ id: number | null }>("/api/tracking/imports/state-city", { method: "POST", body: json(body) }),
  importCityStateLists: () => request<{ states: { id: number; state: string; name: string; valid: string }[];
    cities: { id: number; state_id: number; city: string; valid: string; active: string }[] }>("/api/tracking/imports/city-state/lists"),
  importRequestCityValidation: (state_city_id: number) =>
    request<{ ok: boolean; notes: string }>("/api/tracking/imports/city-state/request-validation", { method: "POST", body: json({ state_city_id }) }),
  /** basOfficeStaff.ShowControls: control name -> visible for this office staff member */
  showControls: (form: string) => request<Record<string, boolean>>(`/api/tracking/show-controls?form=${encodeURIComponent(form)}`),
  /** frmHelpTopics (tblHelpTopics) */
  helpTopics: () => request<{ HelpTopicID: number; HelpTopicObjectName: string | null; HelpTopicTitle: string | null; HelpTopicText: string | null;
    HelpTopicSort: number | null; HelpTopicStepByStepPath: string | null; HelpTopicAdmin: boolean }[]>("/api/tracking/help-topics"),
  helpTopicInsert: (body: HelpBody) => request<HelpSaved>("/api/tracking/help-topics", { method: "POST", body: json(body) }),
  helpTopicUpdate: (id: number, body: HelpBody) => request<HelpSaved>(`/api/tracking/help-topics/${id}`, { method: "PUT", body: json(body) }),
  helpTopicDelete: (body: { ids: number[]; sel_top: number; sel_height: number }) =>
    request<{ ok: boolean }>("/api/tracking/help-topics/delete", { method: "POST", body: json(body) }),
  helpTopicMove: (dir: "up" | "down", body: { ids: number[]; sel_top: number; sel_height: number }) =>
    request<{ ok: boolean; title?: string; message?: string; sel_sort?: number; sel_height?: number }>(`/api/tracking/help-topics/move?direction=${dir}`, { method: "POST", body: json(body) }),
  /** frmReferralAgencyInvoicesSent (tblReferralAgencyWeeks) */
  referralInvoicesOpen: (week: string | null) => request<{ ok: boolean; title?: string; message?: string; week_ending?: string; rows: RefInvRow[] }>(
    `/api/tracking/referral-invoices/open${week ? `?week=${week}` : ""}`, { method: "POST" }),
  referralInvoicesEmail: (body: { week: string; confirm: boolean }) =>
    request<{ ok: boolean; ask?: boolean; title: string; message?: string; rows?: RefInvRow[] }>("/api/tracking/referral-invoices/email", { method: "POST", body: json(body) }),
  /** The S Admin kickback processes (customer-email / employee-email / employee-text) */
  kickbacks: (kind: string) => request<{ rows: KickRow[]; carriers: { id: number; carrier: string | null }[] }>(`/api/tracking/kickbacks/${kind}`),
  kickbackBrowse: (kind: string, body: { filename: string; data_b64: string }) =>
    request<{ ok: boolean; title: string; message: string; rows?: KickRow[] }>(`/api/tracking/kickbacks/${kind}/browse`, { method: "POST", body: json(body) }),
  kickbackAdd: (kind: string, address: string) => request<{ rows: KickRow[] }>(`/api/tracking/kickbacks/${kind}/rows`, { method: "POST", body: json({ address }) }),
  kickbackEdit: (kind: string, id: number, body: Record<string, unknown>) =>
    request<{ rows: KickRow[] }>(`/api/tracking/kickbacks/${kind}/rows/${id}`, { method: "PUT", body: json(body) }),
  kickbackDeleteRow: (kind: string, id: number) => request<{ rows: KickRow[] }>(`/api/tracking/kickbacks/${kind}/rows/${id}`, { method: "DELETE" }),
  kickbackReset: (kind: string) => request<{ rows: KickRow[] }>(`/api/tracking/kickbacks/${kind}/reset`, { method: "POST" }),
  kickbackCheck: (kind: string) => request<{ ok: boolean; title: string; message: string; rows: KickRow[] }>(`/api/tracking/kickbacks/${kind}/check`, { method: "POST" }),
  kickbackApply: (kind: string, body: { confirm?: boolean; skip_carrier_fix?: boolean }) =>
    request<{ ok: boolean; title: string; message?: string; ask?: boolean; ask_fix?: boolean; show_status?: boolean; rows?: KickRow[] }>(
      `/api/tracking/kickbacks/${kind}/apply`, { method: "POST", body: json(body) }),
  /** cmdEmailInvoice */
  emailInvoice: (body: { week: string; customer_id: number | null; contacts: string[]; confirm_files?: boolean; due_date?: string; due_time?: string;
    comments?: string | null; comments_ok?: boolean }) =>
    request<{ ok: boolean; title: string; message?: string; files?: string[]; needs_date_time?: boolean; needs_comments?: boolean; subject?: string;
      drafts?: { id: string; to: string; cc: string; subject: string; html: string; from: string | null; attachment: string | null; attachments?: string[] }[] }>(
      "/api/tracking/email-invoice", { method: "POST", body: json(body) }),
  /** the Outlook messages opened for review (SendOutlookMessage DisplayMessage:=True) */
  emailDraftSend: (id: string, body: { to: string; cc: string | null; subject: string; html: string }) =>
    request<{ ok: boolean }>(`/api/tracking/email-drafts/${id}/send`, { method: "POST", body: json(body) }),
  emailDraftClose: (id: string) => request<{ ok: boolean }>(`/api/tracking/email-drafts/${id}`, { method: "DELETE" }),
  /** frmEmployeeQuickSearch (cmdRefresh / Fill Last Customer), its payroll-company subform and the face sheet check */
  emplQuickSearch: (fill: boolean) => request<({ key: number; EmployeeID: number; EmFirstName: string | null; EmLastName: string | null; EmMiddle: string | null;
    EmMobilePhone: string | null; FullName: string; WeekEndingDate: string | null; CustomerID: number | null; CustomerBusName: string | null;
    MaxTrackingID: number | null } & Record<string, unknown>)[]>(`/api/tracking/empl-quick-search${fill ? "?fill_last_customer=true" : ""}`),
  emplQuickSearchPcos: (employeeId: number) => request<(Record<string, unknown> & { key: number })[]>(`/api/tracking/empl-quick-search/pcos/${employeeId}`),
  /** txtEmLastName_DblClick -> OpenEmployeeFaceSheet: asks first (the Access messages), the file is fetched separately */
  employeeFaceSheetCheck: (employeeId: number) =>
    request<{ ok: boolean; title?: string; message?: string; filename?: string; restricted?: boolean }>(`/api/tracking/employee-face-sheet/${employeeId}?check=true`),
  emplQuickSearchFolder: (employeeId: number) => request<{ ok: boolean; title: string; message: string }>(`/api/tracking/empl-quick-search/folder/${employeeId}`),
  /** basOfficeStaff.FeaturePermission(me, object, control) */
  featurePermission: (objectName: string, controlName: string) =>
    request<{ ok: boolean }>(`/api/tracking/feature-permission${buildQuery({ object_name: objectName, control_name: controlName })}`),
  /** frmOfficeStaffNotes (tblOfficeStaffNotes) and its Margin Calculators */
  officeStaffNotes: (show: number) => request<{ rows: ({ key: number; OfficeStaffNote: string | null; OfficeStaffNoteUserName: string | null;
    OfficeStaffNoteTimestamp: string | null; OfficeStaffNoteTo: string | null; OfficeStaffNoteCompleted: boolean; OfficeStaffNoteCompletedUserName: string | null;
    OfficeStaffNoteCompletedTimestamp: string | null })[]; to: { initials: string | null; name: string | null }[] }>(`/api/tracking/office-staff-notes?show=${show}`),
  officeStaffNoteAdd: (body: { OfficeStaffNote: string | null; OfficeStaffNoteTo: string | null }) =>
    request<{ ok: boolean; title?: string; message?: string }>("/api/tracking/office-staff-notes", { method: "POST", body: json(body) }),
  officeStaffNoteEdit: (id: number, body: Record<string, unknown>) =>
    request<{ ok: boolean; title?: string; message?: string }>(`/api/tracking/office-staff-notes/${id}`, { method: "PUT", body: json(body) }),
  marginLists: (stateId?: number, contractWithId?: number) => request<{ states: { id: number; state: string | null; work_hours: number | null }[];
    contract_with: { id: number; initials: string | null }[]; wcc: { desc: string; rate: number | null; fixed: string | null; wcc_id: number }[] }>(
      `/api/tracking/margin-calc/lists${buildQuery({ state_id: stateId, contract_with_id: contractWithId })}`),
  marginPerDiem: (wccId?: number, stateId?: number, contractWithId?: number) => request<{ ok: boolean; title?: string; message?: string; per_hr?: number }>(
    `/api/tracking/margin-calc/per-diem${buildQuery({ wcc_id: wccId, state_id: stateId, contract_with_id: contractWithId })}`),
  /** frmEmailTemplates / frmEmailTemplatesPreview */
  emailTemplates: (type: string, sendType: string, search: string) => request<{
    rows: { EmailTemplateID: number; EmailTemplateType: string | null; EmailTemplateSendType: string | null; EmailTemplate: string | null; EmailTemplateSort: number | null }[];
    reports: { id: number; name: string | null; form: string | null }[]; queries: string[] }>(
    `/api/tracking/email-templates${buildQuery({ type: type || undefined, send_type: sendType || undefined, search: search || undefined })}`),
  emailTemplate: (id: number) => request<{ ok: boolean; title?: string; message?: string; fields?: string[]; template?: {
    EmailTemplateID?: number; EmailTemplate?: string | null; EmailTemplateType?: string | null; EmailTemplateSendType?: string | null;
    EmailTemplateSort?: number | null; EmailTemplateQuery?: string | null; EmailTemplateViewEmail?: boolean | null; EmailTemplateFutureCallDays?: number | null;
    EmailTemplateAddresses?: string | null; EmailTemplateAddressesCc?: string | null; EmailTemplateAddressesBcc?: string | null;
    EmailTemplateSubject?: string | null; EmailTemplateBody?: string | null; EmailTemplateReportID?: number | null;
    EmailTemplateSignaturePath?: string | null; EmailTemplateLogoPath?: string | null } }>(`/api/tracking/email-templates/${id}`),
  emailTemplateSave: (body: Record<string, unknown>) => request<{ ok: boolean; title?: string; message?: string;
    template?: Awaited<ReturnType<typeof api.emailTemplate>>["template"] }>("/api/tracking/email-templates", { method: "POST", body: json(body) }),
  emailTemplateNameCheck: (name: string) => request<{ exists: boolean }>(`/api/tracking/email-templates/meta/name-check${buildQuery({ name })}`),
  emailTemplateNextSort: (type: string) => request<{ sort: number }>(`/api/tracking/email-templates/meta/next-sort${buildQuery({ type })}`),
  emailTemplateQueryFields: (query: string) => request<string[]>(`/api/tracking/email-templates/meta/query-fields${buildQuery({ query })}`),
  emailTemplateAddresses: () => request<{ name: string; address: string | null; modified: string | null }[]>("/api/tracking/email-templates/meta/company-addresses"),
  emailTemplateMove: (dir: "up" | "down", body: Record<string, unknown>) => request<{ ok: boolean; title?: string; message?: string; sel_top?: number }>(
    `/api/tracking/email-templates/move?direction=${dir}`, { method: "POST", body: json(body) }),
  emailTemplateDelete: (body: Record<string, unknown>) => request<{ ok: boolean; title?: string; message?: string; deleted?: number; blocked?: string[] }>(
    "/api/tracking/email-templates/delete", { method: "POST", body: json(body) }),
  emailTemplateImage: (kind: "Signature" | "Logo", filename: string, data: string) => request<{ path: string }>(
    "/api/tracking/email-templates/images", { method: "POST", body: json({ kind, filename, data }) }),
  emailTemplatePreview: (id: number) => request<{ ok: boolean; caption: string; label: string; subject_visible: boolean; subject?: string; body?: string;
    msg_title?: string; message?: string; blocked?: string }>(`/api/tracking/email-templates/${id}/preview`),
  /** frmHealthInsuranceCalculator: the company's health-plan price list and CalculateQuote */
  healthPolicies: () => request<{ id: number; initials: string | null; contract_with: number | null; desc: string | null; legal_name: string | null;
    cost_Family: number | null; cost_Individual: number | null; cost_IndividualAndSpouse: number | null; cost_IndividualAndChild: number | null }[]>(
    "/api/tracking/margin-calc/health-policies"),
  healthQuote: (body: { pay_rate: number | null; wcc_tracking: number | null; policy_id: number | null }) => request<{ overhead: number | null;
    policy: { contract_with: number | null; desc: string | null; legal_name: string | null } | null;
    types: Record<string, { cost: number | null; cost_per_hr: number | null; deduction: number | null; before: number | null; after: number | null }> }>(
    "/api/tracking/margin-calc/health-quote", { method: "POST", body: json(body) }),
  marginCalc: (body: Record<string, number | null>) => request<{ ok: boolean; message?: string; values: Record<string, number | null> }>(
    "/api/tracking/margin-calc/calculate", { method: "POST", body: json(body) }),
  /** frmWccRatesEdit / frmWccRatesHolding */
  wccRatesEdit: (cw: number | null, wcc: number | null, state: number | null, hidden: boolean) => request<{ rows: (Record<string, unknown> & { key: number })[];
    notes: string | null; file_path: string | null; research: { desc: string | null; research: string | null; address: string | null }[];
    filters: { states: [number, string | null][]; wccs: [number, string | null][]; contract_with: [number, string | null, string | null][];
      all_wcc: [number, string | null, string | null][]; all_states: [number, string | null][] } }>(
      `/api/tracking/wcc-rates-edit${buildQuery({ contract_with_id: cw ?? undefined, wcc_id: wcc ?? undefined, state_id: state ?? undefined, incl_hidden: hidden ? "true" : undefined })}`),
  wccRateSave: (body: Record<string, unknown>) => request<{ ok: boolean; title?: string; message?: string }>("/api/tracking/wcc-rates-edit/row", { method: "PUT", body: json(body) }),
  wccAutoFill: (body: Record<string, unknown>) => request<{ ok: boolean; nothing?: boolean; ask?: boolean; title?: string; message?: string; done?: number }>(
    "/api/tracking/wcc-rates-edit/autofill", { method: "POST", body: json(body) }),
  wccDelete: (body: { rows: Record<string, unknown>[]; confirm: boolean }) => request<{ ok: boolean; ask?: boolean; title?: string; message?: string }>(
    "/api/tracking/wcc-rates-edit/delete", { method: "POST", body: json(body) }),
  wccNotes: (notes: string, passCode: string) => request<{ ok: boolean; title?: string; message?: string; notes?: string | null }>(
    "/api/tracking/wcc-rates-edit/notes", { method: "PUT", body: json({ notes, pass_code: passCode }) }),
  /** frmShortcuts (tblShortcuts for this screen) */
  shortcuts: (objectName = "frmTrackingEdit") => request<{ ShortcutID: number; ShortcutObjectName: string | null; ShortcutObjectTitle: string | null;
    ShortcutType: string | null; ShortcutViewType: number | null }[]>(`/api/tracking/shortcuts?object_name=${encodeURIComponent(objectName)}`),
  /** frmEditSalesmanReport */
  editSalesmanReport: () => request<{ rows: (Record<string, unknown> & { key: string; CustomerID: number; SalesmanID: number | null })[];
    salesmen: { id: number; name: string }[] }>("/api/tracking/edit-salesman-report"),
  setCustomerSalesman: (customerId: number, salesman_id: number | null) =>
    request<{ ok: boolean }>(`/api/tracking/edit-salesman-report/${customerId}`, { method: "PUT", body: json({ salesman_id }) }),
  /** Referral Agencies tab (tblTrackingEditReferralAgencies) */
  referralAgencies: () => request<{ id: number; name: string }[]>("/api/tracking/referral-agencies"),
  referralSendText: (body: { agency_ids: number[]; text: string | null; customer_id: number | null }) =>
    request<{ ok: boolean; title: string; message: string }>("/api/tracking/referral-send-text", { method: "POST", body: json(body) }),
  referralTextDirections: (body: { agency_ids: number[]; customer_id: number | null; project_id: number | null; tracking_ids: number[] }) =>
    request<{ ok: boolean; title: string; message: string }>("/api/tracking/referral-text-directions", { method: "POST", body: json(body) }),
  /** The five This Week menu combos (tblPullDownTrackingReports): item text + PullDownTrackingReportFunction */
  trackingMenus: () => request<Record<"cboAdmin" | "cboJobApplication" | "cboReports" | "cboSearch" | "cboReports2",
    { item: string; function: string | null }[]>>("/api/tracking/menus"),
  /** cmdTSHistory -> frmEmployeeTimesheethistory */
  tsHistory: (employeeId: number, allWeeks: boolean) => request<{
    employee: { EmployeeID: number; FullName: string; TextMsgAddress: string | null; EmMobilePhone: string | null; EmSmartPhone: string | null; EmCellCarrierID: number | null };
    carriers: { id: number; carrier: string | null; address: string | null }[];
    rows: (Record<string, unknown> & { key: string; TrackingID: number })[] }>(`/api/tracking/ts-history/${employeeId}?all_weeks=${allWeeks}`),
  tsHistoryEmployee: (employeeId: number, body: { EmMobilePhone?: string | null; EmSmartPhone?: string | null; EmCellCarrierID?: number | null }) =>
    request<{ TextMsgAddress: string | null }>(`/api/tracking/ts-history/${employeeId}`, { method: "PUT", body: json(body) }),
  tsHistoryHoursNote: (trackingId: number, note: string | null) =>
    request<{ HoursNote: string | null }>(`/api/tracking/ts-history/hours-note/${trackingId}`, { method: "PUT", body: json({ note }) }),
  deleteTracking: (id: number) => request<void>(`/api/tracking/${id}`, { method: "DELETE" }),
  /** frmMultipleJobsPerEmployeeSearch cmdDelete: one request, the server checks the payroll-company scope of EVERY record (a write: 423 while write-back is OFF) */
  deleteAssignments: (ids: number[]) => request<{ deleted: number }>(`/api/tracking/multiple-jobs/delete-assignments`, { method: "POST", body: JSON.stringify({ tracking_ids: ids }) }),

  // accounts receivable (read-only report)
  accountsReceivable: (params: Record<string, string | number | boolean | null | undefined>) => request<ARReport>(`/api/accounts-receivable${buildQuery(params)}`),
  arFilters: () => request<ARFilters>("/api/accounts-receivable/filters"),
  arInvoices: (customerId: number) => request<ARInvoices>(`/api/accounts-receivable/${customerId}/invoices`),

  // users
  users: (params: Record<string, string | number | boolean | null | undefined>) => request<Page<User>>(`/api/users${buildQuery(params)}`),
  createUser: (body: unknown) => request<User>("/api/users", { method: "POST", body: json(body) }),
  updateUser: (id: number, body: unknown) => request<User>(`/api/users/${id}`, { method: "PUT", body: json(body) }),
  deactivateUser: (id: number) => request<void>(`/api/users/${id}`, { method: "DELETE" }),
  /** real data: grant or remove website access (admin / user / none); effective on the person's next request */
  setWebAccess: (id: number, role: "admin" | "user" | "none") => request<User>(`/api/users/${id}/web-access`, { method: "PUT", body: json({ role }) }),
  accessSummary: () => request<AccessSummary>("/api/users/access-summary"),

  // change history (who changed what, when)
  history: (entity: "employees" | "customers" | "projects" | "tracking", id: number) => request<{ items: AuditEntry[] }>(`/api/audit/${entity}/${id}`),
  recentChanges: (params: Record<string, string | number | boolean | null | undefined>) => request<{ items: AuditEntry[] }>(`/api/audit${buildQuery(params)}`),

  // Access menu operations (Lock Weeks, Delete Week, Delete Blank Employees, Edit Policies/Notes, View Map, Tracking Report)
  menuLocks: () => request<{ items: { week_ending: string; locked: boolean; set_by: string | null; set_at: string | null }[] }>("/api/menu/locks"),
  setWeekLock: (week: string, locked: boolean) => request<{ week_ending: string; locked: boolean }>(`/api/menu/locks/${week}`, { method: "PUT", body: json({ locked }) }),
  deleteWeek: (week_ending_date: string, confirm: string) => request<{ week_ending: string; deleted: number; message: string }>("/api/menu/delete-week", { method: "POST", body: json({ week_ending_date, confirm }) }),
  deleteBlankEmployees: () => request<{ deleted: number; skipped: unknown[]; message: string }>("/api/menu/delete-blank-employees", { method: "POST" }),
  menuContent: () => request<Record<string, { value: string; updated_by: string | null; updated_at: string | null } | null>>("/api/menu/content"),
  setMenuContent: (key: string, value: string) => request<{ key: string; value: string }>(`/api/menu/content/${key}`, { method: "PUT", body: json({ value }) }),
  menuMaps: () => request<{ items: { id: number; name: string; hyperlink: string; sort: number }[] }>("/api/menu/maps"),
  createMenuMap: (body: { name: string; hyperlink: string; sort?: number }) => request<{ id: number }>("/api/menu/maps", { method: "POST", body: json(body) }),
  updateMenuMap: (id: number, body: { name: string; hyperlink: string; sort?: number }) => request<{ id: number }>(`/api/menu/maps/${id}`, { method: "PUT", body: json(body) }),
  deleteMenuMap: (id: number) => request<void>(`/api/menu/maps/${id}`, { method: "DELETE" }),
  menuChromeDriver: () => request<{
    stable: string | null;
    for_office_chrome: { milestone: string; version: string | null } | null;
    office: { computer: string; chrome_version: string | null; driver_version: string | null; action: string; target: string | null; result: string; reported_at: string | null } | null;
    list_reachable: boolean;
  }>("/api/menu/chromedriver"),

  // Copy Forward (Access: frmCopyTrackingForward over qryTracking_Append_CopyTrackingForward)
  copyForwardPreview: (week: string) => request<{
    from_week: string; from_assign_week: number; from_assign_year: number;
    to_week: string; to_assign_week: number; to_assign_year: number;
    will_copy: number; already_in_target: number; inactive_customers: string[];
    ended_employees_to_free: number; target_locked: boolean;
  }>(`/api/tracking/copy-forward/preview?week=${encodeURIComponent(week)}`),
  copyForward: (week: string, confirm_inactive: boolean) => request<{
    from_week: string; to_week: string; copied: number; skipped_existing: number;
    inactive_customers: string[]; employees_freed: number;
  }>("/api/tracking/copy-forward", { method: "POST", body: json({ week, confirm_inactive }) }),

  // office documents (webstore.WebDocument; the office uploads with tools/office-docs)
  documentsList: (entity: "customer" | "tracking", id: number) => request<{ items: { kind: string; filename: string; size: number }[] }>(`/api/menu/documents/${entity}/${id}`),

  // saved searches (the Access multi-filter saved searches, web form)
  menuSearches: () => request<{ items: { id: number; name: string; params: string }[] }>("/api/menu/searches"),
  saveSearch: (name: string, params: string) => request<{ id: number }>("/api/menu/searches", { method: "POST", body: json({ name, params }) }),
  deleteSearch: (id: number) => request<void>(`/api/menu/searches/${id}`, { method: "DELETE" }),

  // the Schedule / Verify Hours / Hrs AutoText sends (SMTP-gated like the Tracking Report e-mail)
  sendSchedule: (body: { week: string; customer_id: number; recipients: string[]; to_salesman?: boolean; include_rates?: boolean; include_cell?: boolean; timesheet?: boolean }) =>
    request<{ sent: boolean; recipients: string[]; rows: number; filename: string }>("/api/menu/send-schedule", { method: "POST", body: json(body) }),
  sendVerifyHours: (body: { week: string; customer_id: number; recipients: string[]; tracking_ids: number[]; due?: string }) =>
    request<{ sent: boolean; recipients: string[]; rows: number; stamped: number; filename: string }>("/api/menu/send-verify-hours", { method: "POST", body: json(body) }),
  sendHoursAutotext: (body: { week: string; tracking_ids: number[]; template?: string }) =>
    request<{ sent: string[]; skipped: { employee: string; reason: string }[] }>("/api/menu/send-hours-autotext", { method: "POST", body: json(body) }),

  // the Access Employee Search screen (frmEmployeeSearch3)
  employeeSearchScreen: (params: Record<string, string | number | undefined>) => request<{
    total: number; shown: number;
    rows: { employee_id: number; first: string | null; last: string | null; city: string | null;
      state: string | null; cell: string | null; email: string | null; status_id: number | null;
      extra: Record<string, string | number | boolean | null> }[];
    trades: { id: number; name: string }[];
    statuses: { id: number; name: string }[];
    call_numbers: { id: number; name: string }[];
    interview_numbers: { id: number; name: string }[];
  }>(`/api/employees/search-screen${buildQuery(params)}`),
  mergeEmployees: (keep_id: number, merge_ids: number[]) =>
    request<{ keep_id: number; merged: number[]; repointed: number }>("/api/employees/merge", { method: "POST", body: json({ keep_id, merge_ids }) }),
  sendEmployeeMessage: (body: { employee_ids: number[]; subject?: string; message: string; mode: "email" | "text"; all_numbers?: boolean }) =>
    request<{ sent: string[]; skipped: { employee: string; reason: string }[] }>("/api/menu/send-employee-message", { method: "POST", body: json(body) }),

  // the web call log (the Call Lists workflow's history store)
  callLogAdd: (employeeId: number, body: { outcome: string; note?: string }) =>
    request<{ id: number }>(`/api/menu/call-log/${employeeId}`, { method: "POST", body: json(body) }),
  callLogHistory: (employeeId: number) =>
    request<{ items: { outcome: string; note: string | null; by: string | null; at: string }[] }>(`/api/menu/call-log/${employeeId}`),
  callLogLast: (employee_ids: number[]) =>
    request<{ items: Record<string, { outcome: string; by: string | null; at: string }> }>("/api/menu/call-log/last", { method: "POST", body: json({ employee_ids }) }),

  // AI search
  searchStatus: () => request<{ mode: "claude" | "heuristic"; examples: Record<Entity, string[]> }>("/api/search/status"),
  aiSearch: <T>(entity: Entity, query: string, page = 1, page_size = 50) =>
    request<Page<T> & { ai: AISearchInfo }>("/api/search", { method: "POST", body: json({ entity, query, page, page_size }) }),
  /** Interactive search: override filters directly, or refine with a follow-up query. */
  aiSearchAdvanced: <T>(body: { entity: Entity; query?: string; page?: number; page_size?: number; sort?: string; filters?: Filters; keywords?: string[]; refine?: boolean; base_filters?: Filters; base_keywords?: string[] }) =>
    request<Page<T> & { ai: AISearchInfo; facets: Facet[] }>("/api/search", { method: "POST", body: json({ page: 1, page_size: 50, ...body }) }),
};
