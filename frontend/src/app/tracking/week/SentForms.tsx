"use client";

/* The This Week send hubs, each a Continuous Forms window drawn from its SaveAsText geometry:
 *   frmSchedulesSent ("Schedules Sent")  - cmdScheduleReport: select customers, Email All Selected Schedules, View Schedule
 *   frmVerifySent                         - cmdVerifyReport:   Additional Notes, Email Verify to Selected Customers, View Verify
 *   frmInvoicesSent                       - cmdInvoiceReport:  Not Ready / Ready, Set All Unsent Ready, Email All Ready Invoices
 * Every message, prompt and step of the original Click procedures is kept; the sends attach PDFs (app/pdf.py). */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessContinuous } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

export type SentKind = "schedules" | "verify" | "invoices";
type Row = Record<string, unknown> & { key: string };
type Ask = { title: string; text: string; onYes: () => void; onNo?: () => void };

const FORM: Record<SentKind, keyof typeof FORMS> = { schedules: "frmSchedulesSent", verify: "frmVerifySent", invoices: "frmInvoicesSent" };
const TITLE: Record<SentKind, string> = { schedules: "Schedules Sent", verify: "Verify Sent", invoices: "Invoices Sent" };

export default function SentForm({ kind, week, onClose, onOpenTracking, msg, ask, askDateTime, schedule, hidden }: {
  kind: SentKind; week: string; onClose: () => void; onOpenTracking: (customerId: number) => void;
  msg: (text: string) => void; ask: (a: Ask) => void;
  askDateTime: (kind: "verify" | "invoice", onOk: (d: string, t: string) => void) => void;
  /** This Week's chkShowRates / chkShowCell / cboAdditionalNotesSchedule (read by rptManpowerScheduleBlast and the send) */
  schedule: { showRates: boolean; showCell: boolean; notes: string; onPickNotes: () => void };
  hidden?: boolean;
}) {
  const form = FORMS[FORM[kind]];
  const [rows, setRows] = useState<Row[]>([]);
  const [select, setSelect] = useState<Set<string>>(new Set());
  const [notes, setNotes] = useState("");                              // frmVerifySent.cboAdditionalNotes
  const [smFilter, setSmFilter] = useState<number[] | null>(null);     // txtSalesmanIDFilter
  const [smPick, setSmPick] = useState<Set<number> | null>(null);      // OpenEditListBox
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {   // Form_Load / cmdRefresh_Click
    try { const d = await api.sentRows(kind, week); setRows(d.rows.map((r) => r as Row)); } catch (e) { msg(describeError(e)); }
  }, [kind, week, msg]);
  useEffect(() => { load(); }, [load]);

  const shown = useMemo(() => rows.filter((r) => !smFilter || smFilter.includes(Number(r.SalesmanID))), [rows, smFilter]);
  const salesmen = useMemo(() => {
    const m = new Map<number, string>();
    for (const r of rows) m.set(Number(r.SalesmanID), String(r.Salesman ?? ""));
    return [...m.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [rows]);

  const viewHtml = async (path: string) => {
    try {
      const { blob } = await downloadFile(path);
      const url = URL.createObjectURL(new Blob([await blob.text()], { type: "text/html" }));
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 120_000);
    } catch (e) { msg(describeError(e)); }
  };

  /** Runs a send through its prompts: Missing contact (Yes/No), the due date dialog, Missing File (Yes/No). */
  const send = async (base: Parameters<typeof api.sentEmail>[1]) => {
    setBusy(true);
    try {
      const r = await api.sentEmail(kind, base);
      if (r.needs_confirm === "contacts") { ask({ title: r.title, text: r.prompt ?? "", onYes: () => send({ ...base, confirm_missing_contacts: true }) }); return; }
      if (r.needs_date_time) { askDateTime(kind === "verify" ? "verify" : "invoice", (d, t) => send({ ...base, due_date: d, due_time: t })); return; }
      if (r.needs_confirm === "files") { ask({ title: r.title, text: r.prompt ?? "", onYes: () => send({ ...base, confirm_missing_files: true }) }); return; }
      msg(r.message ?? "");
      await load();
    } catch (e) { msg(describeError(e)); } finally { setBusy(false); }
  };

  const toggle = (r: Row) => setSelect((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; });
  const ids = () => rows.filter((r) => select.has(r.key)).map((r) => Number(r.CustomerID));

  const header: Record<string, Bind | undefined> = { cmdHelp: { onClick: () => openHelp(TITLE[kind]) } };
  if (kind === "schedules") Object.assign(header, {
    cmdClearSelect: { onClick: () => setSelect(new Set()) },
    cmdSelectAll: { onClick: () => setSelect(new Set(shown.map((r) => r.key))) },
    cmdRefresh: { onClick: load },
    cmdClearFilters: { onClick: () => setSmFilter(null) },
    txtSalesmanFilter: { value: smFilter ? salesmen.filter(([id]) => smFilter.includes(id)).map(([, n]) => n).join(", ") : "<Salesman>" },
    lblSalesmanFilterSelect: { onClick: () => setSmPick(new Set(smFilter ?? [])), title: "Select salesmen" },
    cmdEmailAllSelectedSchedules: { disabled: busy, onClick: () => {   // cmdEmailAllSelectedSchedules_Click
      const n = shown.filter((r) => select.has(r.key)).length;
      if (!n) { msg("There are no schedules selected to be sent."); return; }
      ask({ title: "Email All Selected Schedules?", text: `There are ${n} customers that have schedules selected to send.  You will be able to see the progress of the emails being sent in the status bar at the bottom of the window.\n\nContinue?`,
        onYes: () => {
          const go = () => send({ week, customer_ids: shown.filter((r) => select.has(r.key)).map((r) => Number(r.CustomerID)),
                                  notes: schedule.notes || null, show_rates: schedule.showRates, show_cell: schedule.showCell });
          if (!schedule.notes.trim())
            ask({ title: "Select Additional Note?", text: "There is no Additional Note selected on the Tracking screen.  Would you like to select one before emailing schedules?",
                  onYes: () => { schedule.onPickNotes(); }, onNo: go });
          else go();
        } });
    } },
  });
  if (kind === "verify") Object.assign(header, {
    cmdClearSelect: { onClick: () => setSelect(new Set()) },
    cmdSelectAll: { onClick: () => setSelect(new Set(rows.map((r) => r.key))) },
    cboAdditionalNotes: { node: <textarea aria-label="cboAdditionalNotes" value={notes} onChange={(e) => setNotes(e.target.value)}
                                          style={{ width: "100%", height: "100%", boxSizing: "border-box", resize: "none", font: "inherit" }} /> },
    cmdClearNotes: { onClick: () => setNotes("") },
    cmdEmailVerifyToSelectedCustomers: { disabled: busy, onClick: () => {
      const n = ids().length;
      if (!n) { msg("Please select some customers by clicking the Select column, or by using the Select All button."); return; }
      ask({ title: "Email Verify to Selected Customers?", text: `There are ${n} customers that are selected to receive Verify emails.\n\nThe Additional Notes from the the top of this screen will be included in the emails.\n\nContinue?`,
            onYes: () => send({ week, customer_ids: ids(), notes: notes || null }) });
    } },
  });
  if (kind === "invoices") Object.assign(header, {
    cmdSetAllUnsentInvoicesReady: { onClick: () => ask({ title: "Continue?", text: "This will set all of the unsent invoices to 'Invoice Ready'.  Continue?",
      onYes: async () => { try { await api.sentInvoicesSetAllReady(week); await load(); } catch (e) { msg(describeError(e)); } } }) },
    cmdEmailAllReadyInvoices: { disabled: busy, onClick: () => {
      const n = rows.filter((r) => r.Ready).length;
      if (!n) { msg("There are no invoices that are ready to send."); return; }
      ask({ title: "Email All Ready Invoices?", text: `There are ${n} customers that have invoices ready to send.  You will be able to see the progress of the emails being sent in the status bar at the bottom of the window.\n\nContinue?`,
            onYes: () => send({ week }) });
    } },
  });

  const rowBinds = (r: Row): Record<string, Bind | undefined> => {
    const cid = Number(r.CustomerID);
    const b: Record<string, Bind | undefined> = {
      txtCustBusName: { value: r.CustBusName as string, onClick: () => onOpenTracking(cid), title: "Open this customer on This Week" },   // OpenTracking
      txtActionSelect: { value: select.has(r.key) ? "X" : null, onClick: () => toggle(r), title: "Select" },
      txtStart: { hidden: true },
    };
    for (const c of form.sections.find((s) => s.kind === "Section")?.controls ?? [])
      if (c.t === "TextBox" && c.src && !b[c.n]) b[c.n] = { value: r[c.src] as string | number | null };
    if (kind === "schedules")
      b.cmdViewSchedule = { onClick: () => viewHtml(`/api/tracking/report/schedule?week=${week}&customer_id=${cid}&show_rates=${schedule.showRates}&show_cell=${schedule.showCell}${schedule.notes ? `&notes=${encodeURIComponent(schedule.notes)}` : ""}`) };
    if (kind === "verify") {
      b.cmdViewVerify = { onClick: () => askDateTime("verify", (d, t) => viewHtml(`/api/tracking/sent/verify/report?week=${week}&customer_id=${cid}&due_date=${d}&due_time=${encodeURIComponent(t)}${notes ? `&notes=${encodeURIComponent(notes)}` : ""}`)) };
      b.cmdViewTimesheets = { onClick: () => msg("frmTimesheets lists the timesheet files on the office drives; it is opened from Microsoft Access.") };
    }
    if (kind === "invoices") {
      const setReady = async (ready: boolean) => {   // txtReady_Click / txtNotReady_Click
        if ((ready ? r.Ready : r.NotReady) || r.Sent) return;
        try { await api.sentInvoiceReady(week, cid, ready); await load(); } catch (e) { msg(describeError(e)); }
      };
      b.txtReady = { value: r.Ready as string | null, onClick: () => setReady(true) };
      b.txtNotReady = { value: r.NotReady as string | null, onClick: () => setReady(false) };
      b.cmdViewInvoice = { onClick: () => {   // cmdViewInvoice_Click
        const go = () => viewHtml(`/api/tracking/report/invoice?week=${week}&customer_id=${cid}&total_by_job=${r.TotalByJob === "X"}`);
        if (!r.Ready) ask({ title: "View Invoice?", text: "The invoice has not been flagged as Ready to Invoice.  Continue?", onYes: go });
        else go();
      } };
      b.cmdViewTimesheets = { onClick: () => msg("frmTimesheets lists the timesheet files on the office drives; it is opened from Microsoft Access.") };
    }
    return b;
  };

  if (hidden) return null;
  return (
    <div className="axs-overlay" onClick={onClose}>
      <div className="axf-window" role="dialog" aria-label={TITLE[kind]} onClick={(e) => e.stopPropagation()}>
        <div className="axf-titlebar"><span>{TITLE[kind]}</span><button type="button" aria-label="Close" className="axf-x" onClick={onClose}>✕</button></div>
        <div className="axf-scroll">
          <AccessContinuous form={form} binds={header} rows={shown} rowKey={(r) => r.key} rowBinds={rowBinds} />
        </div>
        {smPick && (
          <div className="axs-overlay" style={{ zIndex: 1950 }} onClick={() => setSmPick(null)}>
            <div className="axs-dialog" role="dialog" aria-label="Select Salesman" onClick={(e) => e.stopPropagation()}>
              <div className="axs-dialogtitle">Salesman</div>
              <div className="axs-dialogbody" style={{ maxHeight: 320, overflow: "auto" }}>
                {salesmen.map(([id, n]) => (
                  <label key={id} style={{ display: "block" }}><input type="checkbox" checked={smPick.has(id)}
                    onChange={() => setSmPick((s) => { const x = new Set(s); if (x.has(id)) x.delete(id); else x.add(id); return x; })} /> {n}</label>
                ))}
              </div>
              <div className="axs-dialogactions">
                <button type="button" className="axs-btn" onClick={() => { setSmFilter(smPick.size ? [...smPick] : null); setSmPick(null); }}>OK</button>
                <button type="button" className="axs-btn" onClick={() => setSmPick(null)}>Cancel</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
