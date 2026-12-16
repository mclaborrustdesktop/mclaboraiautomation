"use client";

/* frmSickHoursSearch ("Sick Hours Report - All", cboReports) and frmIAndTSearch ("Tracking Search", cboAdmin): two Access search forms drawn from their
 * SaveAsText geometry, each with its Holding subform (the office's saved views, tblDatasheetColumnInfo). Form_Load, cmdRefresh_Click, SetFilter
 * (the name search and the Payroll Co filter), cmdRunFilter1/2 (year, Days Worked / First Date on Job), the view buttons and Export View are ported;
 * the holding table is the page state. Backend: app/search_forms.py. Sick Hours used / balance / zero-out / dollars need tblEmployeeSickHours, which the
 * website is not approved to read: those columns arrive as Null and the title says so. Vacation Hours is not built (see search_forms.py). */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

export type HoursKind = "Sick Hours Report - All" | "Vacation Hours Report - All" | "Tracking Search" | "Invoice Search";
type Row = Record<string, unknown> & { key: string };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Ask = { title: string; text: string; onYes: () => void; onNo?: () => void };

const CFG = {
  "Sick Hours Report - All": { form: FORMS.frmSickHoursSearch, hold: FORMS.frmSickHoursSearchHolding, holdName: "frmSickHoursSearchHolding", view: "View 01",
    order: "EmFirstName, EmLastName, EmMiddle, AssignYear", help: "Sick Hours Search" },
  "Vacation Hours Report - All": { form: FORMS.frmVacationHoursSearch, hold: FORMS.frmVacationHoursSearchHolding, holdName: "frmVacationHoursSearchHolding", view: "View 01",
    order: "EmFirstName, EmLastName, EmMiddle, AssignYear", help: "Vacation Hours Search" },
  "Invoice Search": { form: FORMS.frmIAndTSearch, hold: FORMS.frmIAndTSearchHolding, holdName: "frmIAndTSearchHolding", view: "01 Default Invoice Search",
    order: "WeekEndingDate DESC, CustomerBusName", help: "Invoice and Tracking Search" },
  "Tracking Search": { form: FORMS.frmIAndTSearch, hold: FORMS.frmIAndTSearchHolding, holdName: "frmIAndTSearchHolding", view: "01 Default Tracking Search",
    order: "WeekEndingDate DESC, CustomerBusName", help: "Invoice and Tracking Search" },
} as const;

function friday(d: Date): string {   // ThisWeekDayDate(date, 7)
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  x.setDate(x.getDate() + ((5 - x.getDay() + 7) % 7));
  return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;
}
function usDate(iso: string): string { const [y, m, d] = iso.slice(0, 10).split("-").map(Number); return `${m}/${d}/${y}`; }
function parseUs(s: string): string | null {
  const m = s.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/);
  if (m) { const y = Number(m[3]) < 100 ? 2000 + Number(m[3]) : Number(m[3]); return friday(new Date(y, Number(m[1]) - 1, Number(m[2]))); }
  return /^\d{4}-\d{2}-\d{2}/.test(s.trim()) ? friday(new Date(`${s.trim().slice(0, 10)}T00:00:00`)) : null;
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

export default function HoursSearch({ kind, assignDate, thisWeekCustomerId, onClose, onGoTo, msg, ask }: {
  kind: HoursKind; assignDate: string; thisWeekCustomerId?: number | null; onClose: () => void; onGoTo: (week: string, customerId: number) => void; msg: (t: string, title?: string) => void; ask: (a: Ask) => void;
}) {
  const vac = kind === "Vacation Hours Report - All";
  const sick = kind === "Sick Hours Report - All" || vac;     // the two hours reports share one design (year / payroll co filters)
  const inv = kind === "Invoice Search";
  const C = CFG[kind];
  const HOLD_DET = C.hold.sections.find((s) => s.kind === "Section")!;
  const HOLD_LABEL = useMemo(() => new Map(HOLD_DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""])), [HOLD_DET]);
  const HOLD_CTL = useMemo(() => new Map(HOLD_DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c])), [HOLD_DET]);
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [unavail, setUnavail] = useState<string[]>([]);
  const [years, setYears] = useState<{ value: string; label: string }[]>([]);
  const [payCos, setPayCos] = useState<{ id: number; initials: string | null; name: string | null; active: string }[]>([]);
  const [year, setYear] = useState(friday(new Date()).slice(0, 4));   // Form_Load: Year(ThisWeekDayDate(Date, 7)) when the list has values
  const [payCo, setPayCo] = useState(vac ? "1" : "0");            // cboPayrollCoOnSiteIDFilter ("Vacation Hours Report - All" starts with IPG)
  const [blocked, setBlocked] = useState<string | null>(null);   // Vacation Hours: what is not approved (real data)
  const [customers, setCustomers] = useState<{ id: number; name: string | null; flagship: number | null }[]>([]);   // cboCustomerSelectDropDown
  const [contacts, setContacts] = useState<Row[]>([]);           // sfrIAndTSearchCustomerContacts
  const [noteMail, setNoteMail] = useState("");                  // txtNoteForEmail
  const [totalByJob, setTotalByJob] = useState(false);           // chkTotalByJobInvoice
  const [fill, setFill] = useState("");                          // cboFillFilter
  const [filled, setFilled] = useState<string[]>([]);            // the fills already run (cmdRunFilter2): kept on refresh
  const [search, setSearch] = useState("");                      // txtSearchFor
  const [weekText, setWeekText] = useState(usDate(assignDate));  // txtWeekEndingDate (Tracking Search)
  const [custId, setCustId] = useState(inv && thisWeekCustomerId ? String(thisWeekCustomerId) : "");   // Invoice Search: the This Week customer opens ByCustomerID
  const [viewName, setViewName] = useState<string>(C.view);
  const [viewDraft, setViewDraft] = useState<string>(C.view);
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [select, setSelect] = useState<Set<string>>(new Set());
  const [cur, setCur] = useState<{ key: string; field?: string } | null>(null);
  const [orderBy] = useState<string>(C.order);
  const week = useRef(assignDate);
  const loadedLeave = useRef<{ year: string; fill: string }>({ year: "*", fill: "" });   // the request the Sick / Vacation rows on screen came from (the export is revalidated against it on the server)

  const load = useCallback(async (o: { year?: string; fill?: string[]; week?: string; cust?: string } = {}) => {
    setLoading(true);
    try {
      if (sick) {
        const y = o.year ?? year;
        const d = vac ? await api.vacationHours(y, 0) : await api.sickHours(y, 0, (o.fill ?? filled).join(","));   // the payroll co is the form's SetFilter (client side)
        loadedLeave.current = { year: y, fill: vac ? "" : (o.fill ?? filled).join(",") };
        setRows(d.rows.map((r) => r as Row)); setYears(d.years); setPayCos(d.payroll_cos);
        setUnavail((d as { unavailable_columns?: string[] }).unavailable_columns ?? []);
        if (vac) { const b = (d as { blocked: string | null }).blocked; setBlocked(b); if (b) msg(b); }
        if (!d.years.some((x) => x.value === y)) setYear("*");
      } else {
        const cust = o.cust ?? custId;
        const d = await api.trackingSearch(cust ? undefined : (o.week ?? week.current), cust ? Number(cust) : undefined);
        setRows(d.rows.map((r) => r as Row));
        setContacts((d.contacts ?? []).map((c) => c as Row));
      }
      setSelect(new Set());
    } catch (e) { msg(describeError(e)); } finally { setLoading(false); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sick, year, payCo, filled, custId]);
  useEffect(() => { void load(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { if (inv) api.trackingSearchCustomers().then((r) => setCustomers(r.customers)).catch(() => {}); }, [inv]);

  const loadViews = useCallback(() => { api.datasheetViews(C.holdName).then(setViews).catch(() => {}); }, [C.holdName]);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => {
    api.datasheetView(C.holdName, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(C.hold), c)); setViewDraft(viewName); }).catch(() => setLayout(designLayout(C.hold)));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewName]);
  const cols = useMemo(() => (layout ?? []).filter((c) => !c.hidden && HOLD_CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = HOLD_CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? HOLD_LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt, chk: ctl.t === "CheckBox",
             w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout, HOLD_CTL, HOLD_LABEL]);

  // SetFilter: (EmFirstName Like '*s*' OR EmLastName Like '*s*') AND PayrollCoOnSiteID=n   /   Tracking Search: CustomerBusName Like '*s*'
  const shown = useMemo(() => {
    const s = search.trim().toLowerCase();
    const f = rows.filter((r) => {
      if (s && !(sick ? String(r.EmFirstName ?? "").toLowerCase().includes(s) || String(r.EmLastName ?? "").toLowerCase().includes(s) : String(r.CustomerBusName ?? "").toLowerCase().includes(s))) return false;
      if (sick && Number(payCo) !== 0 && r.PayrollCoOnSiteID !== Number(payCo)) return false;
      return true;
    });
    return orderRows(f, orderBy);
  }, [rows, search, payCo, orderBy, sick]);

  const saveView = async (name = viewDraft.trim()) => {   // cmdSaveView_Click -> SaveDatasheetColumnInfo
    if (!name || !layout) return;
    try { await api.saveDatasheetView(C.holdName, name, layout, null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
  };
  const deleteView = async () => {   // cmdDeleteView_Click -> back to the default view
    if (!viewName) return;
    try { await api.deleteDatasheetView(C.holdName, viewName); loadViews(); setViewName(C.view); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // cmdExportView_Click: Save View, then ExportView (Sick Hours adds the title rows: the form name, "Assign Year = ...")
    await saveView();
    const pre = sick ? [[kind], [`Assign Year = ${year === "*" ? "<ALL>" : year}`]] : null;
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName || null, headers: cols.map((c) => c.cap), preamble: pre ?? undefined,
        rows: shown.map((r) => cols.map((c) => { const v = c.src ? r[c.src] : null; return c.chk ? !!v : typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
        ...(sick ? { scope: { form: vac ? "Vacation Hours Report" : "Sick Hours Report", args: { year: loadedLeave.current.year, payroll_co_id: 0, fill: loadedLeave.current.fill }, keys: shown.map((r) => String(r.key)) } } : {}),   // payroll-company scoped: revalidated on the server
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    } catch (e) { msg(describeError(e)); }
  };
  const runFilter1 = () => {   // cmdRunFilter1_Click -> cmdRefresh_Click for the chosen Assign Year
    if (!year) { msg("Please select a value for Assign Year.  If you select the first value, then data for all of the years will be retrieved."); return; }
    void load({ year });
  };
  const runFilter2 = () => {   // cmdRunFilter2_Click: the chosen "fill" (First Date on Job / Days Worked) is computed for the rows
    if (!fill) { msg("Please select a value for Fill Filter."); return; }
    const next = Array.from(new Set([...filled, fill]));
    setFilled(next);
    void load({ fill: next });
  };
  const tsWeek = () => {   // txtWeekEndingDate_AfterUpdate: ThisWeekDayDate(date, 7), customer cleared, AppendByWeek
    const f = parseUs(weekText);
    if (!f) return;
    week.current = f; setWeekText(usDate(f)); setCustId("");
    void load({ week: f, cust: "" });
  };

  const goTo = (r: Row, src: string) => {
    if (src === "WeekEndingDate" && r.WeekEndingDate && r.CustomerID) onGoTo(String(r.WeekEndingDate).slice(0, 10), Number(r.CustomerID));
    else if (src === "CustomerBusName" && r.CustomerID) window.open(`/customers/${r.CustomerID}`, "_blank");
    else if ((src === "EmFirstName" || src === "EmLastName") && r.EmployeeID) window.open(`/employees/${r.EmployeeID}`, "_blank");
  };
  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label={C.holdName}>
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.key} className={cur?.key === r.key ? "axf-cur" : undefined} data-key={r.key}>
              <td className="axf-sel" onClick={() => setCur({ key: r.key })}>{cur?.key === r.key ? "▶" : ""}</td>
              {cols.map((c) => {
                const v = c.src === "ActionSelect" ? (select.has(r.key) ? "X" : null) : r[c.src];
                const base = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const, textOverflow: "clip",
                  outline: cur?.key === r.key && cur.field === c.src ? "2px solid #000" : undefined, outlineOffset: -2 };
                if (c.src === "ActionSelect")   // txtActionSelect_Click toggles 'X'
                  return <td key={c.ctl} role="checkbox" aria-checked={select.has(r.key)} style={{ ...base, textAlign: "center", cursor: "pointer" }}
                             onClick={() => { setCur({ key: r.key, field: c.src }); setSelect((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; }); }}>{v as string}</td>;
                const dim = unavail.includes(c.src) ? { background: "#f0f0f0" } : {};
                return <td key={c.ctl} data-col={c.ctl} style={{ ...base, ...dim }} onClick={() => setCur({ key: r.key, field: c.src })} onDoubleClick={() => goTo(r, c.src)}>
                  {c.chk ? (v ? "☑" : "☐") : axFormat(v, c.fmt)}</td>;
              })}
            </tr>
          ))}
          {!loading && shown.length === 0 && <tr><td className="axf-sel" /><td colSpan={Math.max(cols.length, 1)} style={{ color: "#7f7f7f" }}>No records.</td></tr>}
        </tbody>
      </table>
    </div>
  );
  const viewOptions = [{ value: "", label: "" }, ...views.map((v) => ({ value: v.view, label: v.view }))];
  const customerOnly = (verb: string, then: () => void, needCustomer = true) => {   // the checks every invoice button makes first (cmdViewInvoices_Click ...)
    // the MsgBox titles of the Access procedures: View / Print (copy-pasted) "View Invoices Failed", Save to Single PDF "Save Invoices to Single PDF Failed"
    const title = verb === "save" ? "Save Invoices to Single PDF Failed" : "View Invoices Failed";
    if (needCustomer && !custId) { msg("Please select a Customer before trying to " + verb + " Invoices.", title); return; }
    if (!select.size) { msg("Please select some invoices using the Select column.", title); return; }
    then();
  };
  // View / Print / Save to PDF run in READ-ONLY mode: rptInvoice (or rptInvoiceByJob) for the selected customer weeks, rendered by the server from tblTracking / tblCustomerWeeks.
  // Nothing is written to the office database and nothing is e-mailed. PDF needs the server's Chromium renderer (a clear message when it has none).
  const showInvoices = async (mode: "view" | "print" | "pdf") => {
    const items = rows.filter((r) => select.has(r.key)).map((r) => `${r.CustomerID}:${String(r.WeekEndingDate).slice(0, 10)}`).join(",");
    try {
      const { blob, filename } = await downloadFile(`/api/tracking/invoice-search/invoices?items=${encodeURIComponent(items)}&by_job=${totalByJob}&mode=${mode}`);
      if (mode === "pdf") {
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename || "Invoices.pdf"; a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
      } else {
        const url = URL.createObjectURL(new Blob([await blob.text()], { type: "text/html" }));
        window.open(url, "_blank");
        setTimeout(() => URL.revokeObjectURL(url), 120_000);
      }
    } catch (e) { msg(describeError(e)); }
  };
  const disabledAction = (what: string) => msg(`${what} is not available on the website: production write-back is OFF, so invoices cannot be marked as sent or e-mailed, and the invoice PDF renderer is not enabled. `
    + "Nothing was changed.");
  const note = blocked ?? unavail.length ? `${unavail.join(", ")}: the website is not approved to read the office table behind these columns (tblEmployeeSickHours), so they are empty - not zero. EmAddress and EmDOB are restricted fields and are never loaded.` : undefined;
  const binds: Record<string, Bind | undefined> = {
    lblTitle: { cap: kind, title: note },
    cmdCancel: { onClick: onClose }, cmdAction: { hidden: true },
    cboViewName: { node: (<><input list="hs-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
      onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }}
      onKeyDown={(e) => { if (e.key === "Enter" && views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
      <datalist id="hs-view-list">{viewOptions.slice(1).map((o) => <option key={o.value} value={o.value} />)}</datalist></>) },
    cmdSaveView: { onClick: () => saveView() }, cmdDeleteView: { onClick: deleteView }, cmdExportView: { onClick: exportView },
    cmdRefresh: { onClick: () => (sick ? void load() : tsWeek()) },
    cmdClearFilters: vac ? { shown: true, onClick: () => { setSearch(""); setPayCo("0"); } } : { hidden: true },   // cmdClearFilters_Click
    cmdHelp: { onClick: () => openHelp(C.help) },
    txtSearchFor: { input: { value: search, onChange: setSearch } },
    sfrSickHoursSearchHolding: { node: grid }, sfrVacationHoursSearchHolding: { node: grid }, sfrIAndTSearchHolding: { node: grid },
    // Sick Hours
    cboAssignYearFilter: sick ? { shown: true, selected: year, options: years, onSelect: (v) => { if (!v) { msg("Please select a value for Assign Year.  If you select the first value, then data for all of the years will be retrieved."); return; } setYear(v); } } : { hidden: true },
    cmdRunFilter1: sick ? { shown: true, onClick: runFilter1 } : { hidden: true },
    cboFillFilter: sick && !vac ? { shown: true, selected: fill, onSelect: setFill, options: [{ value: "", label: "" }, { value: "First Date on Job", label: "First Date on Job" }, { value: "Days Worked", label: "Days Worked" }] } : { hidden: true },
    cmdRunFilter2: sick && !vac ? { shown: true, onClick: runFilter2 } : { hidden: true },
    cboPayrollCoOnSiteIDFilter: sick ? { shown: true, selected: payCo, onSelect: (v) => { if (!v) { msg("Please select a value for <Payroll Co>.  If you select the first value, then the filter will be removed."); return; } setPayCo(v); },
      options: payCos.map((p) => ({ value: String(p.id), label: p.initials ?? "" })) } : { hidden: true },
    cboPayrollCoOnSiteName: sick ? { shown: true, input: { value: payCo === "0" ? "" : (payCos.find((p) => String(p.id) === payCo)?.name ?? ""), onChange: () => {} } } : { hidden: true },
    // Tracking Search: txtWeekEndingDate (ThisWeekDayDate), the customer drop-down is the Invoice Search mode's control
    txtWeekEndingDate: !sick ? { shown: true, input: { value: weekText, onChange: setWeekText, onCommit: tsWeek } } : { hidden: true },
    // Invoice Search: the customer controls appear only with a customer (ShowCustomerControls)
    cboCustomerSelectDropDown: inv ? { shown: true, selected: custId, options: [{ value: "", label: "" }, ...customers.map((c) => ({ value: String(c.id), label: c.name ?? "" }))],
      onSelect: (v) => { setCustId(v); void load({ cust: v, week: week.current }); } } : { hidden: true },
    sfrIAndTSearchCustomerContacts: inv && custId ? { shown: true, node: (
      <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrIAndTSearchCustomerContacts"><table className="axf-dstable" style={{ tableLayout: "fixed", width: "100%" }}>
        <thead><tr><th>Contact</th><th>E-mail</th><th>Notes</th></tr></thead>
        <tbody>{contacts.map((c) => <tr key={c.key}><td>{String(c.CustomerContactFullName ?? "")}</td><td>{String(c.CustomerContactEmail ?? "")}</td><td>{String(c.CustomerContactNotes ?? "")}</td></tr>)}</tbody>
      </table></div>) } : { hidden: true },
    txtNoteForEmail: inv && custId ? { shown: true, input: { value: noteMail, onChange: setNoteMail } } : { hidden: true },
    txtInvoiceNote: inv && custId ? { shown: true, value: String(rows[0]?.InvoiceNote ?? "") } : { hidden: true },
    chkTotalByJobInvoice: inv && custId ? { shown: true, checked: totalByJob, onCheck: () => setTotalByJob((v) => !v), onClick: () => setTotalByJob((v) => !v) } : { hidden: true },
    cmdViewInvoices: inv && custId ? { shown: true, onClick: () => customerOnly("view", () => void showInvoices("view")) } : { hidden: true },
    cmdEmailInvoices: inv && custId ? { shown: true, onClick: () => customerOnly("e-mail", () => disabledAction("E-mailing invoices")) } : { hidden: true },
    cmdPrintInvoices: inv ? { shown: true, onClick: () => customerOnly("print", () => void showInvoices("print"), false) } : { hidden: true },
    cmdSaveInvoicesToSinglePDF: inv ? { shown: true, onClick: () => customerOnly("save", () => void showInvoices("pdf"), false) } : { hidden: true },
    cmdInvoicePaymentsSearch: inv ? { shown: true, onClick: () => msg("Invoice Payments Search lists the customer's payments and deposits (tblCustomerPayments, tblDeposits, tblPullDownAccounts and the payment notes), which the website is not approved to read. "
      + "The Accounts Receivable report shows the customer's open invoice balances.", "Invoice Payments Search") } : { hidden: true },   // frmCustomerInvoicePaymentsSearch: blocked (payment tables not approved)
    chkPrintAddress: inv ? { shown: true } : { hidden: true },
    cmdClearSelect: { onClick: () => setSelect(new Set()) },
    cmdSelectAll: { onClick: () => setSelect(new Set(shown.map((r) => r.key))) },   // cmdSelectAll_Click: ActionSelect = 'X' for the filtered rows
  };
  const toggles = Object.fromEntries(Array.from({ length: 24 }, (_, i) => i + 1).map((n) => [`tglView${String(n).padStart(2, "0")}`, {
    shown: sick, hidden: !sick, checked: viewName === `View ${String(n).padStart(2, "0")}`, onClick: () => setViewName(`View ${String(n).padStart(2, "0")}`) } as Bind]));   // fraViewName_AfterUpdate
  return <AccessWindow form={C.form} binds={{ ...toggles, ...binds }} onClose={onClose} title={kind} sections={["FormHeader", "Section"]} />;
}
