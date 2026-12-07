"use client";
/* The Access Employee Search (frmEmployeeSearch3 + sfrEmployeeSearch3Holding), rebuilt to the
 * form's EXACT exported geometry (1px = 15 twips) and corrected against a real capture of the
 * original form (shots/37-Access-frmEmployeeSearch3-original.png): light-gray Detail background,
 * gray Employee/Contact header boxes, bordered vertical SEARCH strip, yellow control-tip label,
 * blue link sort buttons, underlined-bold active view toggle, cyan multi-filter combo, and the
 * Call # Filter radio row. All 138 saved datasheet views render from tblDatasheetColumnInfo.
 *
 * This round's genuine implementations (from the extracted VBA):
 *  - Save/Delete View: SaveDatasheetColumnInfo -> the web view store (custom views persist
 *    server-side and merge over the shipped catalog).
 *  - Update Column: RunUpdateLogicControl refreshes derived holding columns; the website
 *    recomputes those on every fetch, so the button genuinely re-fetches.
 *  - Clusters (tblClustersLocal/tblClusterCitiesLocal): named city sets, stored server-side,
 *    filtering EmCity like the Access cluster filter.
 *  - Call Lists: a real web call log (outcome + note per employee, history, last-call column).
 *  - Licensing/search site integrations: True People Search and Google with the exact URL
 *    patterns found in the file, Maine ALMSQuery open+copy; the MA/NH eLicensing portals run
 *    office Selenium automation and stay named.
 */
import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { api, describeError, downloadFile } from "@/lib/api";
import { useAuth } from "@/lib/auth";

import "../../tracking/week/week-access.css";
import "./empsearch.css";

type Row = Awaited<ReturnType<typeof api.employeeSearchScreen>>["rows"][number];
type ViewCol = { key: string; cap: string; w: number };
type LastCall = { outcome: string; by: string | null; at: string };

const OFFICE = "An office-only column (outside the approved mirror) - shown so the view matches the Access original";
const CONTACT_DEP = "The contact-person searches read tblEmployeeContacts - not in the approved sync, so they stay an office flow (named dependency).";

const VIEW_TOGGLES_1: [number, string][] = [
  [1, "Default"], [2, "Qualifications"], [3, "Sub Trades"], [4, "Age, Lic #, Level"], [5, "Car, RTS, RIP"],
  [6, "Email / Text"], [7, "Last Action"], [8, "Call History"], [9, "Future Call"], [10, "LA - CH - FC"],
  [11, "Available Man"], [12, "UI"], [13, "Ref By / Bus Name"], [14, "Customer / Job Info"], [15, "Time Sheet Req"],
  [16, "Resume #"], [17, "1st Call #"], [18, "Interview Date"], [20, "Make Call List"], [21, "I-P  [Vax]"],
  [22, "RESUME #"], [23, "Recruiter. M Screen"], [24, "Call List Template"], [25, "Experience"],
  [26, "Remove ID's"], [27, "Get-Hired"], [28, "Research"], [29, "TEST 2 Screen"], [30, "EE SEARCH"],
];
const VIEW_TOGGLES_2: [number, string][] = [
  [31, "Default"], [32, "Qualifications"], [33, "Sub Trades"], [34, "Age, Lic #, Level"], [35, "Car, RTS, RIP"],
  [36, "Resume #"], [37, "Emergency #"], [38, "ID - Driver Lic"], [39, "Email / Text"], [41, "Call History"],
  [42, "Future Call"], [43, "Customer / Job Info"], [44, "Time Sheet Req"], [51, "Available Man"],
  [52, "UI"], [54, "EE SEARCH"],
];
const VIEW_TOGGLES_3: [number, string][] = [
  [61, "New Apps"], [62, "Remote"], [63, "Interview #"], [64, "Last Action"], [65, "Call History"],
  [66, "Resume #"], [67, "1st Call #"], [68, "Interview Date"], [69, "Main Points"],
];
const RED_TOGGLES = new Set([22, 23]);  // RESUME # and Recruiter. M Screen render red in the original
const toggleView = (n: number) => (n === 26 ? "View 78 - S" : `View ${String(n).padStart(2, "0")}`);

const DATE_RANGES = ["<Date Range>", "Present Week", "In Last 2 Weeks", "In Last 1 Month",
  "In Last 3 Months", "In Last 6 Months", "In Last 12 Months"];

const PAGES = ["Views 1", "Views 2", "Views 3", "Views 4", "MA", "NH", "User Settings", "Utilities",
  "Admin Utilities", "Ray", "Ray 2", "Interview", "Call Lists", "Call Lists 2"];

const MONEY_KEYS = new Set(["BaseSalary", "EmployeeReferralRatePerHr"]);
const CALL_OUTCOMES = ["Spoke", "Voicemail", "No Answer", "Bad Number", "Call Back", "Not Interested", "Scheduled Interview"];

export default function EmployeeSearchPage() {
  return (
    <AppShell chrome={false}>
      <Suspense fallback={null}>
        <SearchScreen />
      </Suspense>
    </AppShell>
  );
}

function SearchScreen() {
  const router = useRouter();
  const { searchOnly, hasFeature } = useAuth();
  const canEdit = hasFeature("employees.edit") && !searchOnly;

  const [shipped, setShipped] = useState<Record<string, ViewCol[]>>({});
  const [custom, setCustom] = useState<Record<string, { id: number; cols: ViewCol[] }>>({});
  const [clusters, setClusters] = useState<Record<string, { id: number; cities: string[] }>>({});
  const [view, setView] = useState("01 Available");
  const [page, setPage] = useState("Views 1");
  const [data, setData] = useState<Awaited<ReturnType<typeof api.employeeSearchScreen>> | null>(null);
  const [msg, setMsg] = useState("");
  const [tip, setTip] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [useButton, setUseButton] = useState(true);
  const [busy, setBusy] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [dlg, setDlg] = useState<"" | "delete" | "message" | "sort" | "quick" | "saveview" | "cluster" | "logcall" | "merge">("");
  const [msgMode, setMsgMode] = useState<"email" | "text">("email");
  const [msgSubject, setMsgSubject] = useState("");
  const [msgBody, setMsgBody] = useState("");
  const [sortCol, setSortCol] = useState("");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [viewNameInput, setViewNameInput] = useState("");
  const [clusterName, setClusterName] = useState("");
  const [clusterCities, setClusterCities] = useState<Set<string>>(new Set());
  const [activeCluster, setActiveCluster] = useState("");
  const [callOutcome, setCallOutcome] = useState(CALL_OUTCOMES[0]);
  const [callNote, setCallNote] = useState("");
  const [lastCalls, setLastCalls] = useState<Record<string, LastCall>>({});
  const [quickCalls, setQuickCalls] = useState<{ outcome: string; note: string | null; by: string | null; at: string }[]>([]);
  const [quickId, setQuickId] = useState<number | null>(null);
  const sheetRef = useRef<HTMLDivElement | null>(null);

  const [fName, setFName] = useState("");
  const [fContact, setFContact] = useState("");
  const [fContactCell, setFContactCell] = useState("");
  const [fContactEmail, setFContactEmail] = useState("");
  const [fContactText, setFContactText] = useState("");
  const [fCallNum, setFCallNum] = useState("");
  const [allNumbers, setAllNumbers] = useState(false);
  const [fCell, setFCell] = useState("");
  const [fEmail, setFEmail] = useState("");
  const [fText, setFText] = useState("");
  const [fLic, setFLic] = useState("");
  const [fStatus, setFStatus] = useState("");
  const [fTrade, setFTrade] = useState("");
  const [fInTracking, setFInTracking] = useState("");
  const [fRange, setFRange] = useState("<Date Range>");

  const loadStores = useCallback(() => {
    api.menuSearches().then((r) => {
      const cv: Record<string, { id: number; cols: ViewCol[] }> = {};
      const cl: Record<string, { id: number; cities: string[] }> = {};
      for (const s of r.items) {
        try {
          if (s.name.startsWith("empview:")) cv[s.name.slice(8)] = { id: s.id, cols: JSON.parse(s.params) };
          else if (s.name.startsWith("cluster:")) cl[s.name.slice(8)] = { id: s.id, cities: JSON.parse(s.params).cities ?? [] };
        } catch { /* skip malformed */ }
      }
      setCustom(cv); setClusters(cl);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    fetch("/empsearch-views.json").then((r) => r.json()).then(setShipped).catch(() => setShipped({}));
    loadStores();
    try {
      const z = Number(localStorage.getItem("empsearch_zoom") ?? "1");
      if (z > 0.4 && z <= 1.4) setZoom(z);
    } catch { /* convenience */ }
  }, [loadStores]);

  const params = useCallback(() => ({
    name: fName || undefined, cell: fCell || undefined, email: fEmail || undefined,
    text: fText || undefined, license: fLic || undefined,
    status_id: fStatus ? Number(fStatus) : undefined, trade_id: fTrade ? Number(fTrade) : undefined,
    in_tracking: fInTracking || undefined,
    date_range: fRange !== "<Date Range>" ? fRange : undefined,
    cities: activeCluster && clusters[activeCluster] ? clusters[activeCluster].cities.join(",") : undefined,
    contact: fContact || undefined, contact_cell: fContactCell || undefined,
    contact_email: fContactEmail || undefined, contact_text: fContactText || undefined,
    call_number_id: fCallNum ? Number(fCallNum) : undefined,
    limit: 500,
  }), [fName, fCell, fEmail, fText, fLic, fStatus, fTrade, fInTracking, fRange, activeCluster, clusters,
       fContact, fContactCell, fContactEmail, fContactText, fCallNum]);

  const fetchWith = useCallback((p: Record<string, string | number | undefined>, keepMsg = false) => {
    setBusy(true);
    return api.employeeSearchScreen(p)
      .then((d) => { setData(d); setSelected(new Set()); if (!keepMsg) setMsg(""); })
      .catch((e) => setMsg(describeError(e)))
      .finally(() => setBusy(false));
  }, []);

  const runSearch = useCallback(() => fetchWith(params()), [fetchWith, params]);

  useEffect(() => { runSearch(); // Form_Load
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { if (!useButton) runSearch(); }, [useButton, runSearch]);
  useEffect(() => { runSearch(); // the cluster filter applies immediately, like the Access requery
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeCluster]);

  // the Call Lists last-call column
  useEffect(() => {
    if (!page.startsWith("Call Lists") || !data?.rows.length) return;
    api.callLogLast(data.rows.map((r) => r.employee_id)).then((r) => setLastCalls(r.items)).catch(() => {});
  }, [page, data]);

  const cols: ViewCol[] = useMemo(() => {
    const v = custom[view]?.cols ?? shipped[view] ?? [];
    return v.length ? v : [
      { key: "ActionSelect", cap: "Select", w: 44 }, { key: "EmFirstName", cap: "First Name", w: 84 },
      { key: "EmLastName", cap: "Last Name", w: 77 }, { key: "EmMobilePhone", cap: "Cell # 1", w: 96 },
      { key: "EmCity", cap: "City", w: 69 }, { key: "EmState", cap: "State", w: 40 },
      { key: "EmTrade", cap: "Trade", w: 90 }, { key: "EmployeeStatus", cap: "Status", w: 80 },
    ];
  }, [shipped, custom, view]);

  const rows: Row[] = useMemo(() => {
    const base = data?.rows ?? [];
    if (!sortCol) return base;
    const get = (r: Row) => r.extra[sortCol];
    return [...base].sort((a, b) => {
      const av = get(a), bv = get(b);
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      const c = typeof av === "number" && typeof bv === "number" ? av - bv : String(av).localeCompare(String(bv));
      return sortDir === "asc" ? c : -c;
    });
  }, [data, sortCol, sortDir]);

  const toggleSel = (id: number) =>
    setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  const office = (label: string, dep?: string) =>
    setMsg(dep ?? `'${label}' is an office function - it works on the office PC and its files/tables. Shown so the screen matches the Access original.`);

  const needSel = (what: string) => {
    if (!selected.size) { setMsg(`Select some employees first (the Select column) - ${what} works on the selected ones, like Access.`); return false; }
    return true;
  };

  const chosenRows = () => {
    const chosen = rows.filter((r) => selected.has(r.employee_id));
    return chosen.length ? chosen : rows.slice(0, 1);
  };

  const copySelected = async (fmt: (r: Row) => string, label: string) => {
    const src = chosenRows();
    if (!src.length) { setMsg("Nothing to copy."); return; }
    try {
      await navigator.clipboard.writeText(src.map(fmt).join("\n"));
      setMsg(`${label}: copied ${src.length} line(s) to the clipboard.`);
    } catch { setMsg("The browser refused clipboard access - select and copy by hand."); }
  };

  const nameOf = (r: Row) => `${r.extra.EmFirstName ?? ""} ${r.extra.EmMiddle ?? ""} ${r.extra.EmLastName ?? ""}`.replace(/\s+/g, " ").trim();

  /* the site integrations, with the exact URL patterns found in the office file */
  const openTruePeople = (r: Row) => {
    const u = `https://www.truepeoplesearch.com/results?name=${encodeURIComponent(nameOf(r))}&citystatezip=${encodeURIComponent(`${r.extra.EmCity ?? ""}, ${r.extra.EmState ?? ""}`)}`;
    window.open(u, "_blank");
  };
  const openGoogle = (r: Row, withTrade: boolean) => {
    const q = `${nameOf(r)} ${r.extra.EmCity ?? ""} ${r.extra.EmState ?? ""}${withTrade ? ` ${r.extra.EmTrade ?? ""}` : ""}`.replace(/\s+/g, " ").trim();
    window.open(`https://www.google.com/search?q=${encodeURIComponent(q)}`, "_blank");
  };
  const openMaine = async (r: Row) => {
    try { await navigator.clipboard.writeText(nameOf(r)); } catch { /* copy best-effort */ }
    window.open("https://www.pfr.maine.gov/ALMSOnline/ALMSQuery", "_blank");
    setMsg(`Maine ALMS license search opened; "${nameOf(r)}" copied for pasting (the Access Lic Search for Maine).`);
  };

  const openPrint = (title: string, bodyRows: string[]) => {
    const w = window.open("", "_blank", "width=820,height=700");
    if (!w) { setMsg("The browser blocked the window - allow pop-ups for this site."); return; }
    const esc = (v: string) => v.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    w.document.write(`<!doctype html><title>${esc(title)}</title><style>
      body{font-family:Calibri,Arial,sans-serif;margin:28px}div.lbl{border:1px dashed #bbb;padding:10px 14px;margin:0 0 12px;width:300px;white-space:pre-line;page-break-inside:avoid}</style>
      <h3>${esc(title)}</h3>${bodyRows.map((t) => `<div class="lbl">${esc(t)}</div>`).join("")}`);
    w.document.close();
  };

  const addr = (r: Row) => {
    const e = r.extra;
    return `${e.FullName ?? ""}\n${e.EmStreet ?? ""}\n${e.EmCity ?? ""}, ${e.EmState ?? ""} ${e.EmZip ?? ""}`;
  };

  const runDelete = async () => {
    setDlg("");
    let done = 0;
    try {
      for (const id of selected) { await api.deleteEmployee(id); done += 1; }
      setMsg(`Deleted ${done} employee record(s).`);
      runSearch();
    } catch (e) { setMsg(`${done} deleted, then: ${describeError(e)}`); runSearch(); }
  };

  const runMessage = async () => {
    setBusy(true);
    try {
      const r = await api.sendEmployeeMessage({ employee_ids: [...selected], subject: msgSubject, message: msgBody, mode: msgMode, all_numbers: allNumbers });
      setDlg("");
      const skips = r.skipped.map((s) => `${s.employee} (${s.reason})`).join("; ");
      setMsg(`${msgMode === "email" ? "E-mail" : "Text"} sent to ${r.sent.length} employee(s).` + (skips ? ` Skipped: ${skips}.` : ""));
    } catch (e) { setMsg(describeError(e)); } finally { setBusy(false); }
  };

  const exportView = async () => {
    try {
      const keys = cols.filter((c) => c.key !== "ActionSelect").map((c) => c.key).join(",");
      const caps = cols.filter((c) => c.key !== "ActionSelect").map((c) => c.cap).join("|");
      const p = params();
      const qs = Object.entries({ ...p, columns: keys, captions: caps, view })
        .filter(([, v]) => v !== undefined && v !== "")
        .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
      const { blob, filename } = await downloadFile(`/api/employees/search-screen/export?${qs}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      setMsg("");
    } catch (e) { setMsg(describeError(e)); }
  };

  /* Save/Delete View: the web form of SaveDatasheetColumnInfo (custom views persist server-side) */
  const saveView = async () => {
    const name = viewNameInput.trim();
    if (!name) { setMsg("Type a name for the view (the Access cboViewName value)."); return; }
    try {
      await api.saveSearch(`empview:${name}`, JSON.stringify(cols));
      setDlg(""); setView(name); loadStores();
      setMsg(`View "${name}" saved to the website view store (the office tblDatasheetColumnInfo keeps the office copies).`);
    } catch (e) { setMsg(describeError(e)); }
  };
  const deleteView = async () => {
    const cv = custom[view];
    if (!cv) { setMsg(`"${view}" is one of the 138 views shipped from the office file - delete those in Access; website-saved views can be deleted here.`); return; }
    try {
      await api.deleteSearch(cv.id);
      setView("01 Available"); loadStores();
      setMsg(`Website view "${view}" deleted.`);
    } catch (e) { setMsg(describeError(e)); }
  };

  /* Clusters: named city sets (the Access tblClustersLocal/tblClusterCitiesLocal) */
  const saveCluster = async () => {
    const name = clusterName.trim();
    if (!name || !clusterCities.size) { setMsg("Give the cluster a name and pick its cities."); return; }
    try {
      const r = await api.saveSearch(`cluster:${name}`, JSON.stringify({ cities: [...clusterCities] }));
      setClusters((c) => ({ ...c, [name]: { id: r.id, cities: [...clusterCities] } }));  // apply immediately; the store reload follows
      loadStores(); setActiveCluster(name); setDlg("");
      setMsg(`Cluster "${name}" saved (${clusterCities.size} cities) and applied.`);
    } catch (e) { setMsg(describeError(e)); }
  };
  const deleteCluster = async (name: string) => {
    const c = clusters[name];
    if (!c) return;
    try {
      await api.deleteSearch(c.id);
      if (activeCluster === name) setActiveCluster("");
      loadStores();
    } catch (e) { setMsg(describeError(e)); }
  };

  /* the web call log */
  const logCall = async () => {
    setBusy(true);
    let done = 0;
    try {
      for (const id of selected) { await api.callLogAdd(id, { outcome: callOutcome, note: callNote }); done += 1; }
      setDlg("");
      setMsg(`Call logged for ${done} employee(s): ${callOutcome}.`);
      if (data) api.callLogLast(data.rows.map((r) => r.employee_id)).then((r) => setLastCalls(r.items)).catch(() => {});
    } catch (e) { setMsg(`${done} logged, then: ${describeError(e)}`); } finally { setBusy(false); }
  };

  const goToColumn = (key: string) => {
    if (!key || !sheetRef.current) return;
    const idx = cols.findIndex((c) => c.key === key);
    if (idx < 0) return;
    const th = sheetRef.current.querySelectorAll("thead th")[idx] as HTMLElement | undefined;
    if (th) {
      sheetRef.current.scrollTo({ left: Math.max(0, th.offsetLeft - 60) });
      th.classList.add("es-colflash");
      setTimeout(() => th.classList.remove("es-colflash"), 1600);
    }
  };

  const saveZoom = (slot: number) => {
    try { localStorage.setItem(`empsearch_zoom_save${slot}`, String(zoom)); } catch { /* ok */ }
    setMsg(`Screen size ${slot} saved (${Math.round(zoom * 100)}%).`);
  };
  const loadZoom = (slot: number) => {
    const presets = [1, 0.9, 0.8, 0.7, 0.6];
    let z = presets[slot] ?? 1;
    try {
      const saved = localStorage.getItem(`empsearch_zoom_save${slot}`);
      if (saved) z = Number(saved) || z;
    } catch { /* ok */ }
    setZoom(z);
    try { localStorage.setItem("empsearch_zoom", String(z)); } catch { /* ok */ }
  };

  const openQuick = async (r: Row) => {
    setQuickId(r.employee_id);
    setDlg("quick");
    try { setQuickCalls((await api.callLogHistory(r.employee_id)).items); } catch { setQuickCalls([]); }
  };

  const renderCell = (c: ViewCol, r: Row, i: number) => {
    if (c.key === "ActionSelect") {
      return (
        <td key={i} className={"axs-sel" + (selected.has(r.employee_id) ? " axs-selmark" : "")}
            role="checkbox" aria-checked={selected.has(r.employee_id)} aria-label={`Select employee ${r.employee_id}`}
            style={{ cursor: "pointer" }} onClick={() => toggleSel(r.employee_id)}>
          {selected.has(r.employee_id) ? "X" : ""}
        </td>
      );
    }
    if (c.key === "EmFirstName" || c.key === "EmLastName") {
      return (
        <td key={i}>
          <Link className="wk-dbl" href={`/employees/${r.employee_id}`}
                title="Opens the employee record (the Access double-click)">
            {String(r.extra[c.key] ?? "")}
          </Link>
        </td>
      );
    }
    const v = r.extra[c.key];
    if (v === undefined || v === null) return <td key={i} className="wk-office" title={OFFICE} />;
    if (MONEY_KEYS.has(c.key) && typeof v === "number") {
      return <td key={i} className="wk-num">{v.toLocaleString("en-US", { style: "currency", currency: "USD" })}</td>;
    }
    if (typeof v === "boolean") return <td key={i} className="wk-center">{v ? "X" : ""}</td>;
    return <td key={i} className={String(v).length <= 3 ? "wk-center" : undefined}>{String(v)}</td>;
  };

  const viewNames = useMemo(
    () => [...new Set([...Object.keys(shipped), ...Object.keys(custom)])].sort(),
    [shipped, custom]);
  const quickRow = rows.find((r) => r.employee_id === quickId) ?? rows.find((r) => selected.has(r.employee_id)) ?? rows[0];
  const cityOptions = useMemo(
    () => [...new Set((data?.rows ?? []).map((r) => String(r.extra.EmCity ?? "")).filter(Boolean))].sort(),
    [data]);

  const at = (x: number, y: number, w: number, h: number): React.CSSProperties =>
    ({ position: "absolute", left: x, top: y, width: w, height: h });

  const SearchCell = ({ x, y, label, value, set, contact }: { x: number; y: number; label: string; value: string; set: (v: string) => void; contact?: boolean }) => (
    <input className="es-input" style={at(x, y, 123, 24)} aria-label={label} value={value}
           title={contact ? CONTACT_DEP : undefined}
           onChange={(e) => set(e.target.value)}
           onKeyDown={(e) => { if (e.key === "Enter") (contact ? setMsg(CONTACT_DEP) : runSearch()); }}
           onBlur={() => { if (!useButton && !contact) runSearch(); if (contact && value) setMsg(CONTACT_DEP); }} />
  );

  const Cmd = ({ x, y, w, h = 28, cap, onClick, title, cls }: { x: number; y: number; w: number; h?: number; cap: string; onClick: () => void; title?: string; cls?: string }) => (
    <button type="button" className={"es-btn" + (cls ? ` ${cls}` : "")} style={at(x, y, w, h)}
            title={title} onMouseEnter={() => setTip(title ?? "")} onMouseLeave={() => setTip("")}
            onClick={onClick}>{cap}</button>
  );

  const Dialog = ({ name, title, children, actions }: { name: string; title: string; children: React.ReactNode; actions: React.ReactNode }) => (
    dlg === name ? (
      <div className="axs-overlay" onClick={() => setDlg("")}>
        <div className="axs-dialog" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={title}>
          <div className="axs-dialogtitle">{title}</div>
          <div className="axs-dialogbody">{children}</div>
          <div className="axs-dialogactions">{actions}</div>
        </div>
      </div>
    ) : null
  );

  return (
    <div className="axs-app">
      <div className="axs-titlebar"><span className="axs-titleicon">A</span><span>Mc Labor Sources</span><span className="axs-titlebtns">— ❐ ✕</span></div>
      <div className="axs-menubar">
        {["File", "Home", "Create", "External Data", "Database Tools", "Help"].map((m2) => <span key={m2}>{m2}</span>)}
        <span className="axs-menuactive">Form Datasheet</span>
        <span className="axs-tellme">🔍 Tell me what you want to do</span>
      </div>
      <div className="axs-doctabs">
        <span className="axs-doctab"><span>Employee Search</span>
          <button type="button" aria-label="Close the Employee Search screen" onClick={() => router.push("/")}>✕</button></span>
      </div>

      <div className="es-scroll" style={{ zoom }}>
        <div className="es-header">
          <span className="es-title" style={at(12, 4, 376, 40)}>Employee Search 3</span>
          <Cmd x={1844} y={4} w={51} cap="Cancel" onClick={() => router.push("/")} title="Closes the screen (cmdCancel)" />
          <Cmd x={296} y={8} w={44} cap="New" onClick={() => router.push("/employees/new")} title="New employee (frmEmployeeDataEntry)" />
          <Cmd x={348} y={8} w={72} cap="New SUB" onClick={() => router.push("/employees/new?mode=SUB")} title='New SUB employee (frmEmployeeDataEntry, "SUB")' />

          <span className="es-frame" style={at(12, 44, 284, 52)} />
          <span className="es-lbl" style={at(16, 56, 76, 24)}>Screen Size</span>
          <button type="button" className={"es-btn es-toggle" + (zoom === 1 ? " es-on" : "")} style={at(96, 48, 52, 44)} onClick={() => { setZoom(1); try { localStorage.setItem("empsearch_zoom", "1"); } catch { /* ok */ } }}>Normal</button>
          {[1, 2, 3, 4].map((n) => (
            <button key={n} type="button" className="es-btn es-toggle" style={at(152 + (n - 1) * 36, 48, 31, 20)}
                    title={`Screen size preset ${n} (per user, the Access StretchedWindow)`} onClick={() => loadZoom(n)}>{n}</button>
          ))}
          {[1, 2, 3, 4].map((n) => (
            <button key={n} type="button" className="es-btn es-save" style={at(152 + (n - 1) * 36, 72, 31, 19)}
                    title={`Saves the current screen size as preset ${n}`} onClick={() => saveZoom(n)}>Save</button>
          ))}

          <Cmd x={1856} y={76} w={28} cap="⌨" onClick={() => office("Shortcuts", "The Access shortcut-keys help card - an office help form.")} title="Shortcuts" />
          <Cmd x={1856} y={112} w={28} cap="?" onClick={() => office("Help", "The Access help form - office help files.")} title="Help" />

          <span className="es-vlabel" style={at(12, 128, 24, 135)}>{"S\nE\nA\nR\nC\nH"}</span>
          <span className="es-colhead" style={at(92, 108, 123, 16)}>Employee</span>
          <span className="es-colhead" style={at(224, 108, 124, 16)}>Contact</span>
          <span className="es-lbl" style={at(40, 128, 48, 24)}>Name:</span>
          <SearchCell x={92} y={128} label="Search For" value={fName} set={setFName} />
          <SearchCell x={225} y={128} label="Search For Contact" value={fContact} set={setFContact} />
          <Cmd x={360} y={128} w={60} cap="Search" onClick={runSearch} title="Runs the search (SetFilter); enabled by Use Button like Access" />
          <span className="es-lbl" style={at(40, 156, 48, 24)}>Cell #:</span>
          <SearchCell x={92} y={156} label="Cell" value={fCell} set={setFCell} />
          <SearchCell x={225} y={156} label="Contact Cell" value={fContactCell} set={setFContactCell} />
          <span className="es-lbl" style={at(40, 184, 48, 24)}>Email:</span>
          <SearchCell x={92} y={184} label="Email" value={fEmail} set={setFEmail} />
          <SearchCell x={225} y={184} label="Contact Email" value={fContactEmail} set={setFContactEmail} />
          <span className="es-lbl" style={at(40, 212, 48, 24)}>Text:</span>
          <SearchCell x={92} y={212} label="Text" value={fText} set={setFText} />
          <SearchCell x={225} y={212} label="Contact Text" value={fContactText} set={setFContactText} />
          <span className="es-lbl" style={at(40, 240, 48, 24)}>Lic #:</span>
          <SearchCell x={92} y={240} label="Lic #" value={fLic} set={setFLic} />

          <span className="es-lbl" style={{ ...at(368, 160, 44, 28), whiteSpace: "pre-line", lineHeight: "13px" }}>{"Use\nButton"}</span>
          <span className="es-frame" style={at(360, 164, 60, 71)} />
          <label className="es-opt" style={at(372, 192, 44, 20)}>
            <input type="radio" name="useBtn" checked={useButton} onChange={() => setUseButton(true)} />Yes</label>
          <label className="es-opt" style={at(372, 212, 44, 20)}>
            <input type="radio" name="useBtn" checked={!useButton} onChange={() => setUseButton(false)} />No</label>

          <span className="es-lbl" style={at(1844, 160, 52, 20)}>Size MB</span>
          <input className="es-input es-red" style={at(1844, 180, 52, 24)} readOnly value="" aria-label="Database size"
                 title="The office front-end file size (txtDatabaseSize) - an office value" />

          <div className="es-tabzone" style={at(431, 4, 1418, 281)}>
            <div className="axs-tabs es-tabstrip">
              {PAGES.map((t) => (
                <span key={t} className={"axs-tab" + (t === page ? " axs-active" : "")} onClick={() => setPage(t)}>{t}</span>
              ))}
            </div>
            <div className="es-tabbody">
              {page === "Views 1" ? (
                <>
                  <div className="es-filterrow">
                    <select className="es-combo" aria-label="In Tracking filter" value={fInTracking} onChange={(e) => setFInTracking(e.target.value)} style={{ width: 112, height: 22 }}>
                      <option value="">&lt;In Tracking?&gt;</option><option value="in">In Tracking</option><option value="not">Not in Tracking</option>
                    </select>
                    <button type="button" className="es-link" onClick={() => { setSortCol("WeekEndingDate"); setSortDir("desc"); }} title="Sort by last week-ending date (cmdWeekEndingDateSort)">Wk End Dt</button>
                    <button type="button" className="es-link" onClick={() => { setSortCol("EmEntryDate"); setSortDir("desc"); }} title="Sort by entry date (cmdEmEntryDateSort)">Entry Dt</button>
                    <select className="es-combo" aria-label="Date range filter" value={fRange} onChange={(e) => setFRange(e.target.value)} style={{ width: 122, height: 22 }}>
                      {DATE_RANGES.map((r) => <option key={r}>{r}</option>)}
                    </select>
                    <select className="es-combo" aria-label="Trade filter" value={fTrade} onChange={(e) => setFTrade(e.target.value)} style={{ width: 122, height: 22 }}
                            title="Matches the trade or any sub-trade (cboEmTradeIDFilter)">
                      <option value="">&lt;Trade&gt;</option>
                      {data?.trades.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                    </select>
                    <select className="es-combo" aria-label="Status filter" value={fStatus} onChange={(e) => setFStatus(e.target.value)} style={{ width: 108, height: 22 }}>
                      <option value="">&lt;Status&gt;</option>
                      {data?.statuses.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                    <select className="es-combo" aria-label="Cluster filter" value={activeCluster}
                            onChange={(e) => { if (e.target.value === "__manage__") { setClusterName(""); setClusterCities(new Set()); setDlg("cluster"); } else setActiveCluster(e.target.value); }}
                            style={{ width: 150, height: 22 }}
                            title="The Access cluster filter (tblClustersLocal) - named city sets, kept on the website">
                      <option value="">&lt;Cluster&gt;</option>
                      {Object.keys(clusters).sort().map((c) => <option key={c} value={c}>{c} ({clusters[c].cities.length})</option>)}
                      <option value="__manage__">… manage clusters</option>
                    </select>
                    <select className="es-combo es-cyan" aria-label="Multi filter" value="" onChange={() => office("Multi Filter", "The office multi-filter list (front-end tblMultiFilter tables) - the saved searches above cover the web side.")}
                            style={{ width: 150, height: 22 }} title="cboMultiFilter (office front-end lists)">
                      <option value=""></option>
                    </select>
                    <button type="button" className="axs-btn axs-small" onClick={runSearch}>Apply</button>
                  </div>
                  <div className="es-filterrow">
                    <button type="button" className="es-btn" style={{ position: "static", width: 150, height: 26 }} onClick={() => {
                      const sid = data?.statuses.find((s) => s.name === "Available")?.id;
                      setFStatus(sid ? String(sid) : "");
                      fetchWith({ ...params(), status_id: sid });
                    }} title="Filters to Available employees (cmdAvailableManpower)">Available Manpower</button>
                    <button type="button" className="es-btn" style={{ position: "static", width: 150, height: 26 }}
                            onClick={() => office("UI", "The unemployment-flag view runs office update-logic queries over office columns.")}>UI</button>
                    <span style={{ flex: 1 }} />
                    <button type="button" className="es-btn" style={{ position: "static", width: 230, height: 26 }}
                            onClick={() => office("Lic Exp Date Flag - Update All | 022", "Recomputes the office license-expiry flag column (update-logic 022) - the website derives license data live from tblEmployeeLicenses.")}>Lic Exp Date Flag - Update All | 022</button>
                  </div>
                  <div className="es-togglegrid">
                    {VIEW_TOGGLES_1.map(([n, cap]) => (
                      <button key={n} type="button"
                              className={"es-btn es-toggle" + (view === toggleView(n) ? " es-on" : "") + (RED_TOGGLES.has(n) ? " es-redcap" : "")}
                              onClick={() => setView(toggleView(n))}
                              title={`tglView${String(n).padStart(2, "0")} -> saved view "${toggleView(n)}"`}>{cap}</button>
                    ))}
                  </div>
                  <div className="es-filterrow" style={{ marginTop: 6 }}>
                    <span className="es-lbl" style={{ position: "static" }}>Call # Filter | 036 :</span>
                    {["None", "Available for Work", "Schedule an Interview"].map((o) => (
                      <label key={o} className="es-opt" style={{ position: "static" }}>
                        <input type="radio" name="callnum"
                               checked={o === "None" ? !fCallNum : String(data?.call_numbers.find((c) => c.name === o)?.id ?? "") === fCallNum}
                               onChange={() => {
                                 const cid = o === "None" ? "" : String(data?.call_numbers.find((c) => c.name === o)?.id ?? "");
                                 setFCallNum(cid);
                                 fetchWith({ ...params(), call_number_id: cid ? Number(cid) : undefined });
                               }} />{o}
                      </label>
                    ))}
                    <button type="button" className="es-btn" style={{ position: "static", width: 150, height: 24 }}
                            onClick={() => { fetchWith(params(), true); setMsg("Derived columns recomputed - the website refreshes the Access update-logic values live from the mirror on every fetch."); }}
                            title="Update Column | 036 (RunUpdateLogicControl) - the website recomputes derived columns on every fetch">Update Column | 036</button>
                  </div>
                </>
              ) : page === "Views 2" ? (
                <div className="es-togglegrid">
                  {VIEW_TOGGLES_2.map(([n, cap]) => (
                    <button key={n} type="button" className={"es-btn es-toggle" + (view === toggleView(n) ? " es-on" : "")}
                            onClick={() => setView(toggleView(n))} title={`tglView${n} -> "${toggleView(n)}"`}>{cap}</button>
                  ))}
                </div>
              ) : page === "Views 3" ? (
                <div className="es-togglegrid">
                  {VIEW_TOGGLES_3.map(([n, cap]) => (
                    <button key={n} type="button" className={"es-btn es-toggle" + (view === toggleView(n) ? " es-on" : "")}
                            onClick={() => setView(toggleView(n))} title={`tglView${n} -> "${toggleView(n)}"`}>{cap}</button>
                  ))}
                </div>
              ) : page === "Views 4" ? (
                <span className="axs-note">The Views 4 page holds the recruiter one-record-per and list filters (fraOneRecordPer, fraListFilter) over office update-logic queries. Pick any saved view in the View list - all {viewNames.length} render.</span>
              ) : page === "MA" || page === "NH" ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button type="button" className="axs-btn axs-small" onClick={() => { const r = chosenRows()[0]; if (r) openTruePeople(r); }}
                            title="Opens True People Search for the selected employee - the exact URL pattern the office file uses">True People</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => { const r = chosenRows()[0]; if (r) openGoogle(r, false); }}
                            title="Google search of the name + city/state (the Access Google copy helper, opened directly)">Google</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => { const r = chosenRows()[0]; if (r) openGoogle(r, true); }}
                            title="Google search including the trade">Google + Trade</button>
                    {page === "MA" ? null : (
                      <button type="button" className="axs-btn axs-small" onClick={() => { const r = chosenRows()[0]; if (r) openMaine(r); }}
                              title="Opens the Maine ALMS license query and copies the name (Lic Search for Maine)">Lic Search for Maine</button>
                    )}
                    <button type="button" className="axs-btn axs-small" onClick={() => copySelected((r) => nameOf(r), "First MI Last")}>Copy First MI Last</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => copySelected((r) => `${nameOf(r)} ${r.extra.EmCity ?? ""} ${r.extra.EmState ?? ""}`.trim(), "Name + city")}>Copy First MI Last, City State</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => copySelected((r) => String(r.extra.EmMobilePhone ?? ""), "Cell numbers")}>Copy Cell #</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => copySelected((r) => String(r.extra.EmEmail ?? ""), "E-mail addresses")}>Copy Email</button>
                  </div>
                  <span className="axs-note">
                    True People, Google and the Maine license query open directly with the record's data.
                    The {page} eLicensing board portals are driven by office Selenium browser automation
                    (CopyAndOpen{page}Licensing) - the copy works here; that portal automation stays office.
                  </span>
                </div>
              ) : page === "Utilities" ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button type="button" className="axs-btn axs-small" onClick={exportView}
                            title="Downloads the current view's columns for the filtered employees (cmdExportView)">Export View</button>
                    <button type="button" className="axs-btn axs-small" onClick={runSearch} title="Reload (cmdRefresh)">Refresh</button>
                    <button type="button" className="axs-btn axs-small"
                            onClick={() => openPrint("Mailing labels", chosenRows().map(addr))}
                            title="Printable mailing labels (cmdViewPrintMailingLabels)">View/Print Mailing Labels</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => office("Zero", "Zeroes office call counters on the holding table - an office write flow.")}>Zero</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => office("Clear Future Call", "Clears the future-call fields - office recruiting tables.")}>Clear Future Call</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => office("Refresh Hyperlinks", "Repairs office file hyperlinks - office drives.")}>Refresh Hyperlinks</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => office("Salesman Records - Emp", "The salesman-records report over office tables.")}>Salesman Records - Emp</button>
                  </div>
                  <span className="axs-note">Export View, Refresh and the mailing labels work here; the rest are office write flows.</span>
                </div>
              ) : page.startsWith("Call Lists") ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div className="es-callrow">
                    <span className="es-lbl" style={{ position: "static", fontWeight: 700 }}>Web call list:</span>
                    <button type="button" className="axs-btn axs-small" onClick={() => setView("View 24")}
                            title="Switches to the Call List Template view (tglView24)">Call List Template view</button>
                    <button type="button" className="axs-btn axs-small"
                            onClick={() => { if (needSel("Log Call")) { setCallOutcome(CALL_OUTCOMES[0]); setCallNote(""); setDlg("logcall"); } }}
                            title="Logs a call for the selected employees (the website call log - web_call_log)">Log Call</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => copySelected((r) => String(r.extra.EmMobilePhone ?? ""), "Dial numbers")}
                            title="Copies the selected numbers for the dialer (the office uses Vonage)">Copy numbers</button>
                    <span className="axs-note" style={{ margin: 0 }}>Last-call column fills from the website call log below. The office contact-history tables stay office-side.</span>
                  </div>
                  {Object.keys(lastCalls).length > 0 && (
                    <table className="axs-contacts" style={{ maxWidth: 680 }}>
                      <thead><tr><th>Employee</th><th>Last web call</th><th>By</th><th>When</th></tr></thead>
                      <tbody>
                        {rows.filter((r) => lastCalls[String(r.employee_id)]).slice(0, 8).map((r) => {
                          const lc = lastCalls[String(r.employee_id)];
                          return <tr key={r.employee_id}><td>{String(r.extra.FullName ?? "")}</td><td>{lc.outcome}</td><td>{lc.by ?? ""}</td><td>{new Date(lc.at + "Z").toLocaleString("en-US")}</td></tr>;
                        })}
                      </tbody>
                    </table>
                  )}
                </div>
              ) : page === "Admin Utilities" ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                    <button type="button" className="axs-btn axs-small" onClick={() => {
                      const groups = new Map<string, Row[]>();
                      for (const r of rows) {
                        const key = String(r.extra.EmMobilePhone ?? "").replace(/\D/g, "");
                        if (key.length >= 10) groups.set(key, [...(groups.get(key) ?? []), r]);
                      }
                      const dups = [...groups.values()].filter((g) => g.length > 1);
                      if (!dups.length) { setMsg("No duplicate cell numbers among the loaded employees."); return; }
                      setSelected(new Set(dups.flat().map((r) => r.employee_id)));
                      setMsg(`${dups.length} duplicate group(s) selected (same cell number) - pick the records and use Merge Selected.`);
                    }} title="Selects employees sharing a cell number (SelectLicensedApprenticeDuplicates / AppendDuplicateEmMobilePhoneRecords)">Find Duplicates (same cell)</button>
                    <button type="button" className="axs-btn axs-small" onClick={() => {
                      if (!canEdit) { setMsg("This site is search-only: merges happen through the office write-back."); return; }
                      if (selected.size < 2) { setMsg("Select at least two records of the same person - the FIRST selected is kept, the rest merge into it."); return; }
                      setDlg("merge");
                    }} title="Merges the selected duplicates into one employee (AutoMergeDuplicates_Merge). Demo writes.">Merge Selected</button>
                    <button type="button" className="axs-btn axs-small" onClick={exportView}>Export View</button>
                  </div>
                  <span className="axs-note">
                    The merge keeps the first selected record, repoints assignments, notes, licenses, contacts and
                    history, fills its empty fields from the duplicates, then deletes them - the Access
                    AutoMergeDuplicates. Profile compare/transfer and bulk column updates run office update-logic
                    queries (office write flows).
                  </span>
                </div>
              ) : (
                <span className="axs-note">
                  {page === "User Settings" ? "Per-user screen settings (office front-end local tables). The web keeps your screen size, saved views and clusters per sign-in."
                    : page === "Interview" ? "The interview populate flow (office recruiting tables). The Interview # column and dates now come from the mirror (InterviewNumberID)."
                    : "Office-only maintenance buttons - shown so the tab set matches the Access original."}
                </span>
              )}
            </div>
          </div>

          <span className="es-lbl" style={at(12, 296, 48, 24)}>Select:</span>
          <Cmd x={64} y={292} w={44} cap="Clear" onClick={() => setSelected(new Set())} title="Clears the selection (cmdClearSelect)" />
          <Cmd x={116} y={292} w={35} cap="All" onClick={() => setSelected(new Set(rows.map((r) => r.employee_id)))} title="Selects every row (cmdSelectAll)" />
          <Cmd x={176} y={292} w={48} cap="Email" onClick={() => { if (needSel("Email")) { setMsgMode("email"); setAllNumbers(false); setMsgSubject(""); setMsgBody(""); setDlg("message"); } }} title="E-mails the selected employees (cmdSendEmail; needs the SMTP settings)" />
          <Cmd x={232} y={292} w={48} cap="Text" onClick={() => { if (needSel("Text")) { setMsgMode("text"); setAllNumbers(false); setMsgSubject(""); setMsgBody(""); setDlg("message"); } }} title="Texts the selected employees at their gateway address (cmdSendText)" />
          <Cmd x={288} y={292} w={76} cap="Text All #" onClick={() => { if (needSel("Text All #")) { setMsgMode("text"); setAllNumbers(true); setMsgSubject(""); setMsgBody(""); setDlg("message"); } }}
               title="Texts EVERY cell number's gateway for the selected employees (cmdSendTextAll over tblEmployeeB TextMsgAddress 2-4)" />
          <Cmd x={372} y={292} w={48} cap="Letter" onClick={() => openPrint("Letters - addresses", chosenRows().map(addr))} title="Printable letter addresses (cmdSendLetter)" />
          <Cmd x={428} y={292} w={64} cap="Postcard" onClick={() => openPrint("Postcards - addresses", chosenRows().map(addr))} title="Printable postcard addresses (cmdSendPostcard)" />
          <span className="es-tip" style={at(508, 296, 284, 24)}>{tip || (busy ? "Searching…" : "")}</span>
          <Cmd x={808} y={292} w={104} cap="Update Column" onClick={() => { fetchWith(params(), true); setMsg("Derived columns recomputed - the website refreshes the Access update-logic values live from the mirror on every fetch."); }}
               title="cmdUpdateColumn (RunUpdateLogicControl) - the website recomputes the derived columns on every fetch" />
          <span className="es-lbl" style={at(928, 296, 44, 24)}>View:</span>
          <select className="es-combo" style={at(976, 296, 308, 24)} aria-label="View name" value={view}
                  onChange={(e) => setView(e.target.value)}
                  title="The saved datasheet views: the 138 from the office file plus any saved on the website">
            {(viewNames.length ? viewNames : [view]).map((v) => <option key={v}>{custom[v] ? `${v} (web)` : v}</option>)}
          </select>
          <Cmd x={1292} y={292} w={40} cap="Save" onClick={() => { setViewNameInput(view.replace(/ \(web\)$/, "")); setDlg("saveview"); }}
               title="Saves the current column set as a website view (the Access SaveDatasheetColumnInfo)" />
          <Cmd x={1340} y={292} w={52} cap="Delete" onClick={deleteView} title="Deletes a website-saved view (office views are managed in Access)" />
          <span className="es-lbl" style={at(1408, 296, 44, 24)}>Go To:</span>
          <select className="es-combo" style={at(1456, 296, 128, 24)} aria-label="Go to column" value=""
                  onChange={(e) => goToColumn(e.target.value)}
                  title="Jumps the sheet to a column of the current view (cboGoToViewColumn)">
            <option value=""></option>
            {cols.filter((c) => c.key !== "ActionSelect").map((c) => <option key={c.key} value={c.key}>{c.cap}</option>)}
          </select>
          <Cmd x={1600} y={292} w={84} cap="Clear Filters" onClick={() => {
            setFName(""); setFCell(""); setFEmail(""); setFText(""); setFLic(""); setFStatus(""); setFTrade("");
            setFInTracking(""); setFRange("<Date Range>"); setSortCol(""); setActiveCluster("");
            setFContact(""); setFContactCell(""); setFContactEmail(""); setFContactText(""); setFCallNum("");
            fetchWith({ limit: 500 });
          }} title="Clears every filter and reloads (cmdClearFilters)" />
          <Cmd x={1700} y={292} w={36} cap="Sort" onClick={() => setDlg("sort")} title="Sort dialog (cmdSort)" />
          <Cmd x={1752} y={292} w={120} cap="Delete Employee" cls="es-danger"
               onClick={() => { if (!canEdit) { setMsg("This site is search-only: employees are changed in the office."); return; } if (needSel("Delete Employee")) setDlg("delete"); }}
               title="Deletes the selected employees (DeleteEmployee). Demo writes; production stays read-only." />
        </div>

        {(msg) && <div className="wk-locked" style={{ width: 1902, boxSizing: "border-box" }}>{msg}</div>}

        <div className="wk-sheetwrap es-sheet" ref={sheetRef}>
          <table className="wk-sheet">
            <thead>
              <tr>
                {cols.map((c, i) => (
                  <th key={i} style={{ width: c.w }} data-colkey={c.key}
                      onClick={() => { if (c.key !== "ActionSelect") { setSortCol(c.key); setSortDir(sortCol === c.key && sortDir === "asc" ? "desc" : "asc"); } }}
                      title={c.key === "ActionSelect" ? undefined : `Click to sort by ${c.cap}`}>
                    {c.cap}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.employee_id} className={"wk-datarow" + (selected.has(r.employee_id) ? " axs-rowsel" : "")}
                    onDoubleClick={() => openQuick(r)}>
                  {cols.map((c, i) => renderCell(c, r, i))}
                </tr>
              ))}
              {data && rows.length === 0 && (
                <tr><td colSpan={cols.length} style={{ padding: 8 }}>No employees match the search.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="axs-recnav" style={{ width: 1902, boxSizing: "border-box" }}>
          <span>Record:</span>
          <button type="button" className="axs-navbtn" onClick={() => sheetRef.current?.scrollTo({ top: 0 })}>⏮</button>
          <input style={{ width: 80 }} readOnly value={`1 of ${rows.length}`} aria-label="Record position" />
          <button type="button" className="axs-navbtn" onClick={() => sheetRef.current?.scrollTo({ top: 1e6 })}>⏭</button>
          <span>{fName || fCell || fEmail || fText || fLic || fStatus || fTrade || fInTracking || activeCluster ? "Filtered" : "Unfiltered"}</span>
          <div className="wk-totals">
            <span>{data ? `${data.shown} of ${data.total} employees` : ""}</span>
            <span>Selected: {selected.size}</span>
            <span>View: {view}{activeCluster ? ` · Cluster: ${activeCluster}` : ""}</span>
          </div>
        </div>
      </div>

      <Dialog name="delete" title="Delete Employee" actions={<>
        <button type="button" className="axs-btn" onClick={runDelete}>Delete</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button>
      </>}>
        <p>Delete {selected.size} selected employee record(s)? In Access this removes the employee and
          its child records (the DeleteEmployee routine). Demo writes; production stays read-only until
          the write-back is authorized.</p>
      </Dialog>

      <Dialog name="message" title={msgMode === "email" ? "Email Employees" : "Text Employees"} actions={<>
        <button type="button" className="axs-btn" disabled={busy || !msgBody.trim()} onClick={runMessage}>Send</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button>
      </>}>
        <p>{msgMode === "email"
          ? `E-mails the message to the ${selected.size} selected employee(s) with an e-mail address on file.`
          : `Texts the ${selected.size} selected employee(s) at their e-mail-to-text gateway address (employees without one, or who do not allow texts, are skipped and listed).`}</p>
        {msgMode === "email" && (
          <input className="axs-input axs-white" aria-label="Message subject" placeholder="Subject" value={msgSubject}
                 onChange={(e) => setMsgSubject(e.target.value)} style={{ width: "100%", marginBottom: 6 }} />
        )}
        <textarea className="axs-input axs-white" aria-label="Message body" rows={5} style={{ width: "100%" }}
                  value={msgBody} onChange={(e) => setMsgBody(e.target.value)} />
      </Dialog>

      <Dialog name="sort" title="Sort" actions={<button type="button" className="axs-btn" onClick={() => setDlg("")}>OK</button>}>
        <p>Sort the sheet by:</p>
        <select className="axs-combo" aria-label="Sort column" value={sortCol} onChange={(e) => setSortCol(e.target.value)} style={{ width: 240 }}>
          <option value="">(no sort)</option>
          {cols.filter((c) => c.key !== "ActionSelect").map((c) => <option key={c.key} value={c.key}>{c.cap}</option>)}
        </select>
        <label style={{ display: "block", marginTop: 6 }}>
          <input type="radio" name="sdir" checked={sortDir === "asc"} onChange={() => setSortDir("asc")} /> Ascending{" "}
          <input type="radio" name="sdir" checked={sortDir === "desc"} onChange={() => setSortDir("desc")} /> Descending
        </label>
      </Dialog>

      <Dialog name="saveview" title="Save View" actions={<>
        <button type="button" className="axs-btn" onClick={saveView}>Save</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button>
      </>}>
        <p>Saves the current column set ({cols.length} columns) under a view name in the WEBSITE view
          store - the web form of the Access SaveDatasheetColumnInfo. The 138 office views stay as
          shipped; a website view with the same name takes precedence here.</p>
        <input className="axs-input axs-white" aria-label="View name to save" value={viewNameInput}
               onChange={(e) => setViewNameInput(e.target.value)} style={{ width: "100%" }} />
      </Dialog>

      <Dialog name="cluster" title="Clusters" actions={<>
        <button type="button" className="axs-btn" onClick={saveCluster}>Save Cluster</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Close</button>
      </>}>
        <p>Named city sets, the Access cluster filter (tblClustersLocal / tblClusterCitiesLocal) kept on
          the website. Pick cities for a new cluster, or delete an existing one.</p>
        <input className="axs-input axs-white" aria-label="Cluster name" placeholder="Cluster name" value={clusterName}
               onChange={(e) => setClusterName(e.target.value)} style={{ width: "100%", marginBottom: 6 }} />
        <div style={{ maxHeight: 180, overflow: "auto", border: "1px solid #ccc", padding: 4 }}>
          {cityOptions.map((c) => (
            <label key={c} style={{ display: "inline-flex", alignItems: "center", gap: 3, width: "33%" }}>
              <input type="checkbox" checked={clusterCities.has(c)}
                     onChange={() => setClusterCities((s) => { const n = new Set(s); if (n.has(c)) n.delete(c); else n.add(c); return n; })} />{c}
            </label>
          ))}
        </div>
        {Object.keys(clusters).length > 0 && (
          <div style={{ marginTop: 8 }}>
            <b>Existing clusters:</b>
            {Object.keys(clusters).sort().map((c) => (
              <div key={c} style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <span>{c} ({clusters[c].cities.length} cities)</span>
                <button type="button" className="axs-btn axs-small" onClick={() => deleteCluster(c)}>Delete</button>
              </div>
            ))}
          </div>
        )}
      </Dialog>

      <Dialog name="merge" title="Merge Duplicates" actions={<>
        <button type="button" className="axs-btn" disabled={busy} onClick={async () => {
          const ids = [...selected];
          const keep = ids[0];
          setBusy(true);
          try {
            const r = await api.mergeEmployees(keep, ids.slice(1));
            setDlg("");
            await fetchWith(params(), true);
            setMsg(`Merged ${r.merged.length} duplicate(s) into employee ${r.keep_id}; ${r.repointed} child record(s) repointed.`);
          } catch (e) { setMsg(describeError(e)); } finally { setBusy(false); }
        }}>Merge</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button>
      </>}>
        <p>Merges {selected.size} selected records into ONE employee (the Access AutoMergeDuplicates_Merge).</p>
        <p><b>Kept:</b> the first selected record. The others’ assignments, notes, licenses, contacts and
          history move to it, its empty fields fill from them, and the duplicates are deleted.
          Demo writes; production stays read-only until the write-back is authorized.</p>
        <ul>
          {rows.filter((r) => selected.has(r.employee_id)).slice(0, 8).map((r, i) => (
            <li key={r.employee_id}>{i === 0 ? "KEEP: " : "merge: "}{String(r.extra.FullName ?? r.employee_id)} ({String(r.extra.EmMobilePhone ?? "")})</li>
          ))}
        </ul>
      </Dialog>

      <Dialog name="logcall" title="Log Call" actions={<>
        <button type="button" className="axs-btn" disabled={busy} onClick={logCall}>Log</button>
        <button type="button" className="axs-btn" onClick={() => setDlg("")}>Cancel</button>
      </>}>
        <p>Logs a call for the {selected.size} selected employee(s) in the website call log.</p>
        <select className="axs-combo" aria-label="Call outcome" value={callOutcome} onChange={(e) => setCallOutcome(e.target.value)} style={{ width: 220, marginBottom: 6 }}>
          {CALL_OUTCOMES.map((o) => <option key={o}>{o}</option>)}
        </select>
        <textarea className="axs-input axs-white" aria-label="Call note" rows={3} style={{ width: "100%" }} placeholder="Note (optional)"
                  value={callNote} onChange={(e) => setCallNote(e.target.value)} />
      </Dialog>

      <Dialog name="quick" title="Quick View" actions={<button type="button" className="axs-btn" onClick={() => setDlg("")}>Close</button>}>
        {quickRow ? (
          <>
            <table className="axs-contacts">
              <tbody>
                {["FullName", "EmployeeStatus", "EmTrade", "EmMobilePhone", "EmEmail", "TextMsgAddress",
                  "EmCity", "EmState", "BaseSalary", "WeekEndingDate", "LicenseNumber", "EmployeeNotesCount"].map((k) => (
                  <tr key={k}><td style={{ fontWeight: 600 }}>{k}</td><td>{String(quickRow.extra[k] ?? "")}</td></tr>
                ))}
              </tbody>
            </table>
            {quickCalls.length > 0 && (
              <>
                <p style={{ margin: "8px 0 2px", fontWeight: 600 }}>Web call history:</p>
                <table className="axs-contacts">
                  <tbody>
                    {quickCalls.slice(0, 6).map((c, i) => (
                      <tr key={i}><td>{new Date(c.at + "Z").toLocaleString("en-US")}</td><td>{c.outcome}</td><td>{c.by ?? ""}</td><td>{c.note ?? ""}</td></tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </>
        ) : <p>No record.</p>}
        <p className="axs-note">The Access cmdQuickView opens frmEmployeeSearch3QuickView over the current record; the full record is at the employee page (double-click the name).</p>
      </Dialog>
    </div>
  );
}
