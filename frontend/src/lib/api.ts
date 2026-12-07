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
export async function downloadFile(path: string): Promise<{ blob: Blob; filename: string }> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_URL}${path}`, { headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const d = await res.json();
      if (typeof d.detail === "string") detail = d.detail;
    } catch { /* keep the generic message */ }
    throw new ApiError(res.status, detail);
  }
  const m = (res.headers.get("content-disposition") ?? "").match(/filename="([^"]+)"/);
  return { blob: await res.blob(), filename: m?.[1] ?? "file" };
}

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
  trackingEditScreen: (params: { week?: string; customer_id?: number; project_id?: number }) => request<{
    week_ending: string; locked: boolean;
    customers: { CustomerID: number; name: string; contract_on_file: boolean; contract_date: string | null; wcx_date?: string | null; glx_date?: string | null }[];
    projects: { ProjectID: number; SiteName: string }[];
    payroll_cos: { id: number; initials: string; name: string }[];
    jobapp_problem_employee_ids: number[];
    customer_info: { name: string; salesman: string | null; salesman_email?: string | null; contract_with: string | null; contract_date: string | null;
      wcx_date?: string | null; glx_date?: string | null; qb_available?: boolean;
      oldest_invoice_aging?: number | null; total_owed?: number | null } | null;
    status_flags: { id: number; flag: string; desc: string }[];
    rows: {
      tracking_id: number; version: string; customer_id: number; project_id: number; employee_id: number;
      payroll_initials: string | null; job: string | null; first: string | null; middle: string | null;
      last: string | null; city: string | null; cell: string | null; wcc_state: string | null; wcc: string | null;
      grade: string | null; sent_email: boolean; sent_text: boolean; dir_verified: boolean; margin: number | null;
      day_flags: { sat: number | null; sun: number | null; mon: number | null; tue: number | null; wed: number | null; thu: number | null; fri: number | null };
      notes_count: number;
      hours: { sat: number; sun: number; mon: number; tue: number; wed: number; thu: number; fri: number };
      pay_rate: number; bill_rate: number; bill_rate_ot: number; total_hours: number; invoice_amount: number;
      assignment_user: string | null; assignment_ts: string | null; hours_note: string | null;
      extra: Record<string, string | number | null>;
    }[];
    totals: { total_hours: number; total_invoice: number; total_payroll: number };
  }>(`/api/tracking/edit-screen${buildQuery(params as Record<string, string | number | undefined>)}`),
  deleteTracking: (id: number) => request<void>(`/api/tracking/${id}`, { method: "DELETE" }),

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
