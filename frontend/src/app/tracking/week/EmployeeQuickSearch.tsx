"use client";

/* frmEmployeeQuickSearch ("Employee Quick Search"; This Week cmdEmplQuickSearch = OpenAForm "frmEmployeeQuickSearch", "",
 * "Employee Quick Search"), drawn from its SaveAsText geometry with frmEmployeeQuickSearchHolding (the office's saved views)
 * and frmEmployeeQuickSearchPayrollCoOnSite. Ported:
 *   Form_Load / cmdRefresh - qryEmployeeQuickSearchHolding_Append + _Append_NoPCOS with this office staff member's
 *                            "Payroll Company On Site" permissions; OrderBy WeekEndingDate DESC, First, Last, Middle; View 01
 *   SetFilter (OnChange)   - Name: FullName Like '*x*'; Cell #: EmMobilePhone Like ModifyPhoneNumber(x) & '*'
 *   Clear Filters / Zero (empty, then Form_Load again) / Fill Last Customer (the MaxTrackingID row's customer)
 *   the view toggles, Save / Delete / Export View ("Employee Quick Search" title row), Go To column
 *   Form_Current - the payroll-company subform (tblPayrollCoOnSitePermissions of this user) and "<FullName>:"
 *   double-clicks: First Name = the employee record; Last Name = the face sheet (EmployeeFolder); Week Ending = This Week on
 *   that week and the filled customer; Payroll Co On Site = frmEmployeeSearchPCOS (another form). */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

import { modifyPhoneNumber } from "./EmployeeMenu";

type Row = Awaited<ReturnType<typeof api.emplQuickSearch>>[number];
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
const FORM = FORMS.frmEmployeeQuickSearch;
const HOLD = FORMS.frmEmployeeQuickSearchHolding;
const PCOS = FORMS.frmEmployeeQuickSearchPayrollCoOnSite;
const HOLD_FORM = "frmEmployeeQuickSearchHolding";
const DEFAULT_VIEW = "View 01";
const ctlMap = (f: typeof HOLD) => { const d = f.sections.find((s) => s.kind === "Section")!; return {
  label: new Map(d.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""])),
  ctl: new Map(d.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c])) }; };
const H = ctlMap(HOLD);
const P = ctlMap(PCOS);
const like = (v: unknown, t: string) => String(v ?? "").toLowerCase().includes(t.toLowerCase());
const sortRows = (a: Row, b: Row) => String(b.WeekEndingDate ?? "").localeCompare(String(a.WeekEndingDate ?? ""))
  || String(a.EmFirstName ?? "").localeCompare(String(b.EmFirstName ?? "")) || String(a.EmLastName ?? "").localeCompare(String(b.EmLastName ?? ""))
  || String(a.EmMiddle ?? "").localeCompare(String(b.EmMiddle ?? ""));

export default function EmployeeQuickSearch({ onClose, msg, onOpenTracking, onOpenEmployee, onNewEmployee }: {
  onClose: () => void; msg: (t: string, title?: string) => void; onOpenTracking: (week: string, customerId: number | null) => void;
  onOpenEmployee: (employeeId: number) => void; onNewEmployee: () => void;
}) {
  const [rows, setRows] = useState<Row[]>([]);
  const [name, setName] = useState("");
  const [cell, setCell] = useState("");
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState(DEFAULT_VIEW);
  const [viewDraft, setViewDraft] = useState(DEFAULT_VIEW);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [cur, setCur] = useState<number | null>(null);
  const [pcos, setPcos] = useState<Awaited<ReturnType<typeof api.emplQuickSearchPcos>>>([]);
  const [show, setShow] = useState<Record<string, boolean>>({});
  const [marks, setMarks] = useState<Set<number>>(new Set());
  const [filled, setFilled] = useState(false);

  const refresh = useCallback(async (fill = filled) => {   // cmdRefresh_Click (keeps the current employee)
    try { setRows((await api.emplQuickSearch(fill)).sort(sortRows)); } catch (e) { msg(describeError(e)); }
  }, [filled, msg]);
  useEffect(() => {   // Form_Open / Form_Load
    void refresh(false);
    api.showControls("frmEmployeeQuickSearch").then(setShow).catch(() => {});
    setTimeout(() => (document.querySelector('[data-ax="txtSearchFor"]') as HTMLInputElement | null)?.focus(), 80);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => { api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); })
    .catch(() => setLayout(designLayout(HOLD))); }, [viewName]);
  useEffect(() => {   // Form_Current: Parent!txtEmployeeID -> the payroll-company subform
    if (cur == null) { setPcos([]); return; }
    api.emplQuickSearchPcos(cur).then(setPcos).catch(() => setPcos([]));
  }, [cur]);

  const cols = useMemo(() => (layout ?? designLayout(HOLD)).filter((c) => !c.hidden && H.ctl.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = H.ctl.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? H.label.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt, w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);
  const shown = useMemo(() => rows.filter((r) => (!name || like(r.FullName, name)) && (!cell || String(r.EmMobilePhone ?? "").toLowerCase().startsWith(modifyPhoneNumber(cell).toLowerCase()))),
    [rows, name, cell]);
  const curRow = rows.find((r) => r.EmployeeID === cur);
  const saveView = async (n = viewDraft.trim()) => {
    if (!n || !layout) return;
    try { await api.saveDatasheetView(HOLD_FORM, n, layout, null); loadViews(); setViewName(n); } catch (e) { msg(describeError(e)); }
  };
  const exportView = async () => {   // ExportView: rows 1-2 inserted, A1 = "Employee Quick Search"
    await saveView();
    const pad = (r: (string | null)[]) => cols.map((_, i) => r[i] ?? null);
    try {
      const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", {
        view: viewName, preamble: [pad(["Employee Quick Search"]), pad([])], headers: cols.map((c) => c.cap),
        rows: shown.map((r) => cols.map((c) => { const v = (r as Record<string, unknown>)[c.src]; return typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })),
        scope: { form: "Employee Quick Search", args: {}, keys: shown.map((r) => String((r as { key?: unknown }).key)) },   // payroll-company scoped: revalidated on the server
      });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
    } catch (e) { msg(describeError(e)); }
  };
  const viewNo = /^View (\d\d)$/.exec(viewName)?.[1];

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeeQuickSearchHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{shown.map((r) => (
          <tr key={r.key} className={cur === r.EmployeeID ? "axf-cur" : undefined} onClick={() => setCur(r.EmployeeID)}>
            <td className="axf-sel">{cur === r.EmployeeID ? "▶" : ""}</td>
            {cols.map((c) => {
              const v = (r as Record<string, unknown>)[c.src];
              const dbl = c.ctl === "txtEmFirstName" ? () => { if (r.EmFirstName) onOpenEmployee(r.EmployeeID); }
                : c.ctl === "txtEmLastName" ? async () => { try { const f = await api.emplQuickSearchFolder(r.EmployeeID); msg(f.message, f.title); } catch (e) { msg(describeError(e)); } }
                : c.ctl === "txtWeekEndingDate" ? () => { if (r.WeekEndingDate) { onOpenTracking(String(r.WeekEndingDate).slice(0, 10), r.CustomerID ?? null); onClose(); } }
                : undefined;
              const click = c.ctl === "txtActionSelect" ? () => setMarks((m0) => { const n = new Set(m0); if (n.has(r.EmployeeID)) n.delete(r.EmployeeID); else n.add(r.EmployeeID); return n; })
                : c.ctl === "txtPayrollCoOnSite" ? () => msg("Payroll Co On Site opens the office form frmEmployeeSearchPCOS, which is not on the website yet.", "Payroll Co On Site")
                : undefined;
              return (
                <td key={c.ctl} data-col={c.ctl} onDoubleClick={dbl} onClick={click}
                    style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: typeof v === "number" ? "right" : undefined,
                             color: c.ctl === "txtPayrollCoOnSite" ? "#0563c1" : undefined, textDecoration: c.ctl === "txtPayrollCoOnSite" ? "underline" : undefined }}>
                  {c.ctl === "txtActionSelect" ? (marks.has(r.EmployeeID) ? "X" : "") : axFormat(v, c.fmt)}</td>);
            })}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, shown.findIndex((r) => r.EmployeeID === cur) + 1) : shown.length ? 1 : 0} of {shown.length}{name || cell ? " (Filtered)" : ""}</div>
    </div>
  );
  const pcols = designLayout(PCOS).filter((c) => !c.hidden && P.ctl.has(c.column)).map((c) => {
    const ctl = P.ctl.get(c.column)!;
    const src = ctl.src === "PayrollCoOnSiteID" ? "PullDownPayrollCoOnSiteName" : ctl.src ?? "";
    return { ctl: c.column, src, t: ctl.t, cap: P.label.get(c.column) ?? "", fmt: ctl.fmt, w: c.width < 0 ? 120 : Math.round(c.width / 15) };
  });
  const pgrid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrfrmEmployeeQuickSearchPayrollCoOnSite">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{pcols.map((c) => <th key={c.ctl} style={{ width: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{pcos.map((r) => (
          <tr key={r.key}><td className="axf-sel" />
            {pcols.map((c) => { const v = (r as Record<string, unknown>)[c.src];
              return <td key={c.ctl} style={{ width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap", textAlign: c.t === "CheckBox" ? "center" : undefined }}>
                {c.t === "CheckBox" ? <input type="checkbox" readOnly checked={!!v} aria-label={c.cap} /> : axFormat(v, c.fmt)}</td>; })}
          </tr>))}
        </tbody>
      </table>
    </div>
  );
  const vis = (n: string) => show[n] !== false;
  const binds: Record<string, Bind | undefined> = {
    cmdAction: { onClick: onClose },
    cmdCancel: { onClick: onClose },
    cmdAddNew: { onClick: onNewEmployee },   // OpenAForm "frmEmployeeDataEntry", Null, "New"
    cmdRefresh: { hidden: !vis("cmdRefresh"), onClick: () => refresh() },
    cmdZero: { onClick: () => { setRows([]); setName(""); setCell(""); setFilled(false); setViewName(DEFAULT_VIEW); void refresh(false); } },
    cmdClearFilters: { onClick: () => { setName(""); setCell(""); } },
    cmdFillLastCustomer: { onClick: () => { setFilled(true); void refresh(true); } },
    txtSearchFor: { input: { value: name, onChange: setName } },
    txtSearchForCell: { input: { value: cell, onChange: setCell }, title: "Enter like 1112223333, no ( ) or spaces" },
    ...Object.fromEntries([1, 2, 3, 4, 5, 6, 7, 8].map((n) => [`tglView0${n}`, { checked: viewNo === `0${n}`, onClick: () => setViewName(`View 0${n}`) } as Bind])),
    cboViewName: { hidden: !vis("cboViewName"), node: (
      <><input list="eqs-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="eqs-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    cboGoToViewColumn: { selected: "", options: [{ value: "", label: "" }, ...cols.map((c) => ({ value: c.ctl, label: c.cap }))],
      onSelect: (v) => (document.querySelector(`[aria-label="sfrEmployeeQuickSearchHolding"] th[data-col="${v}"]`) as HTMLElement | null)?.scrollIntoView({ inline: "start", block: "nearest" }) },
    cmdSaveView: { hidden: !vis("cmdSaveView"), onClick: () => saveView() },
    cmdDeleteView: { hidden: !vis("cmdDeleteView"), onClick: async () => { try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName(DEFAULT_VIEW); } catch (e) { msg(describeError(e)); } } },
    cmdExportView: { hidden: !vis("cmdExportView"), onClick: exportView },
    lblFullName: { cap: curRow ? `${curRow.FullName}:` : "" },
    sfrEmployeeQuickSearchHolding: { node: grid },
    sfrfrmEmployeeQuickSearchPayrollCoOnSite: { node: pgrid },
  };
  return <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Employee Quick Search"} sections={["FormHeader", "Section"]} />;
}
