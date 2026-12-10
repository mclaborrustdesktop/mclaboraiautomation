"use client";

/* frmEditSalesmanReport ("Edit Salesman Report", This Week S Admin cmdEditSalesmanReport). Drawn from the form's SaveAsText
 * geometry with the frmEditSalesmanReportHolding datasheet: Select (X), Customer, Contract Salesman, Salesman (Master
 * Control). Ported: Form_Load / cmdRefresh (qryEditSalesmanReportHolding_Append, every customer, ORDER BY CustBusName; the
 * current customer kept after Refresh), txtSearchFor_Change (CustBusName Like '*text*'), cboSalesmanID_AfterUpdate
 * (UPDATE tblCustomer SET SalesmanID), txtCustBusName_DblClick (the customer record), Save / Delete View, Cancel; cmdAction
 * is hidden in Access ("n Customers have been selected.  Continue?" kept for completeness). */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Data = Awaited<ReturnType<typeof api.editSalesmanReport>>;

const FORM = FORMS.frmEditSalesmanReport;
const HOLD = FORMS.frmEditSalesmanReportHolding;
const HOLD_FORM = "frmEditSalesmanReportHolding";
const DEFAULT_VIEW = "01 Default";
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));

export default function EditSalesmanReport({ onClose, msg, ask, onOpenCustomer, editable }: {
  onClose: () => void; msg: (t: string, title?: string) => void; ask: (title: string, text: string, onYes: () => void) => void;
  onOpenCustomer: (customerId: number) => void; editable: boolean;
}) {
  const [data, setData] = useState<Data | null>(null);
  const [search, setSearch] = useState("");
  const [cur, setCur] = useState<string | null>(null);
  const [marks, setMarks] = useState<Set<string>>(new Set());
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState(DEFAULT_VIEW);
  const [viewDraft, setViewDraft] = useState(DEFAULT_VIEW);
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);

  const refresh = useCallback(async () => {   // cmdRefresh_Click: refill, keep the current customer
    try { setData(await api.editSalesmanReport()); setMarks(new Set()); } catch (e) { msg(describeError(e)); }
  }, [msg]);
  useEffect(() => { refresh(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => {
    api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((prev) => applySavedView(prev ?? designLayout(HOLD), c)); setViewDraft(viewName); })
      .catch(() => setLayout(designLayout(HOLD)));
  }, [viewName]);

  const cols = useMemo(() => (layout ?? designLayout(HOLD)).filter((c) => !c.hidden && CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: c.label ?? LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt,
             w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);
  const rows = useMemo(() => (data?.rows ?? []).filter((r) => !search || String(r.CustBusName ?? "").toLowerCase().includes(search.toLowerCase())),
    [data, search]);

  const setSalesman = async (customerId: number, v: string) => {   // cboSalesmanID_AfterUpdate
    try {
      await api.setCustomerSalesman(customerId, v === "" ? null : Number(v));
      setData((d) => d && { ...d, rows: d.rows.map((r) => r.CustomerID === customerId ? { ...r, SalesmanID: v === "" ? null : Number(v) } : r) });
    } catch (e) { msg(describeError(e)); }
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEditSalesmanReportHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} onClick={() => setCur(r.key)}>
            <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
            {cols.map((c) => {
              const cell = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const };
              if (c.ctl === "cboSalesmanID") return (
                <td key={c.ctl} data-col={c.ctl} style={cell}>
                  <select aria-label={`Salesman for ${String(r.CustBusName ?? "")}`} value={r.SalesmanID == null ? "" : String(r.SalesmanID)} disabled={!editable}
                          onChange={(e) => setSalesman(r.CustomerID, e.target.value)} style={{ width: "100%", border: 0, background: "transparent" }}>
                    <option value="" />
                    {(data?.salesmen ?? []).map((s) => <option key={s.id} value={String(s.id)}>{s.name}</option>)}
                  </select>
                </td>);
              if (c.ctl === "txtActionSelect") return (
                <td key={c.ctl} data-col={c.ctl} role="checkbox" aria-checked={marks.has(r.key)} style={{ ...cell, textAlign: "center", cursor: "pointer" }}
                    onClick={() => setMarks((m0) => { const n = new Set(m0); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; })}>
                  {marks.has(r.key) ? "X" : ""}</td>);
              return (
                <td key={c.ctl} data-col={c.ctl} style={cell}
                    onDoubleClick={c.ctl === "txtCustBusName" ? () => { if (r.CustBusName) onOpenCustomer(r.CustomerID); } : undefined}>
                  {axFormat(r[c.src], c.fmt)}</td>);
            })}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, rows.findIndex((r) => r.key === cur) + 1) : rows.length ? 1 : 0} of {rows.length}{search ? " (Filtered)" : ""}</div>
    </div>
  );

  const binds: Record<string, Bind | undefined> = {
    cmdAction: { hidden: true, onClick: () => {
      if (!marks.size) { msg("Please click the Select column for the Customers that you wish to select.", "OK Failed"); return; }
      ask("OK", `${marks.size} Customers have been selected.  Continue?`, onClose);
    } },
    cmdCancel: { onClick: onClose },
    cmdRefresh: { onClick: refresh },
    cmdHelp: { onClick: () => openHelp("Edit Salesman Report") },
    txtSearchFor: { input: { value: search, onChange: setSearch } },   // txtSearchFor_Change
    cboViewName: { node: (
      <><input list="esr-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
               onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
        <datalist id="esr-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    cmdSaveView: { onClick: async () => {
      const name = viewDraft.trim(); if (!name) return;
      try { await api.saveDatasheetView(HOLD_FORM, name, layout ?? designLayout(HOLD), null); loadViews(); setViewName(name); } catch (e) { msg(describeError(e)); }
    } },
    cmdDeleteView: { onClick: async () => { try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName(DEFAULT_VIEW); } catch (e) { msg(describeError(e)); } } },
    sfrEditSalesmanReportHolding: { node: grid },
  };

  return <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Edit Salesman Report"} sections={["FormHeader", "Section"]} />;
}
