"use client";

/* The three S Admin kickback processes, each drawn from its own SaveAsText geometry with its datasheet subform:
 *   customer-email - frmCustomerContactEmailAddressKickbacksProcess (Set to Kickback; its footer Remove is Visible = False)
 *   employee-email - frmEmployeeContactEmailAddressKickbacksProcess (Remove)
 *   employee-text  - frmEmployeeContactTextMsgAddressKickbacksProcess (Remove/Fix, the corrected cell / carrier columns)
 * Create downloads the import layout (the office template file is on the share), Browse appends the workbook's first sheet,
 * (3) Edit the data (type a new address in the last row, edit the corrected values, select a row with its gray bar and press
 * Delete), Check (the status column appears), the final step with the exact questions; Reset / Close ask while the list has
 * rows. The list is shared by every office user (the office tables). */
import { useCallback, useEffect, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

export type KickKind = "customer-email" | "employee-email" | "employee-text";
const SPEC: Record<KickKind, { form: string; sub: string; subForm: string; help: string; addr: string; noun: string; final: string }> = {
  "customer-email": { form: "frmCustomerContactEmailAddressKickbacksProcess", sub: "sfrCustomerContactEmailAddressKickbacks",
    subForm: "frmCustomerContactEmailAddressKickbacks", help: "Customer Contact Email Address Kickbacks", addr: "CustomerContactEmail",
    noun: "kickback email addresses", final: "cmdSetToKickback" },
  "employee-email": { form: "frmEmployeeContactEmailAddressKickbacksProcess", sub: "sfrEmployeeContactEmailAddressKickbacks",
    subForm: "frmEmployeeContactEmailAddressKickbacks", help: "Employee Contact Email Address Kickbacks", addr: "EmployeeContactEmail",
    noun: "kickback email addresses", final: "cmdRemove" },
  "employee-text": { form: "frmEmployeeContactTextMsgAddressKickbacksProcess", sub: "sfrEmployeeContactTextMsgAddressKickbacks",
    subForm: "frmEmployeeContactTextMsgAddressKickbacks", help: "Employee Contact Text Msg Address Kickbacks", addr: "EmployeeContactTextMsgAddress",
    noun: "kickback Text Msg Addresses", final: "cmdRemove" },
};
type Row = Record<string, unknown> & { key: number };

export default function KickbacksProcess({ kind, onClose, msg, ask }: {
  kind: KickKind; onClose: () => void; msg: (t: string, title?: string) => void;
  ask: (title: string, text: string, onYes: () => void, onNo?: () => void) => void;
}) {
  const S = SPEC[kind];
  const FORM = FORMS[S.form];
  const SUB = FORMS[S.subForm];
  const [rows, setRows] = useState<Row[]>([]);
  const [carriers, setCarriers] = useState<{ id: number; carrier: string | null }[]>([]);
  const [showStatus, setShowStatus] = useState(false);   // txtRemovalStatus ColumnHidden until Check
  const [sel, setSel] = useState<number | null>(null);
  const [draft, setDraft] = useState("");
  const load = useCallback(() => api.kickbacks(kind).then((r) => { setRows(r.rows); setCarriers(r.carriers); }).catch((e) => msg(describeError(e))), [kind, msg]);
  useEffect(() => { void load(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const det = SUB.sections.find((s) => s.kind === "Section")!;
  const label = new Map(det.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
  const ctl = new Map(det.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
  const cols = designLayout(SUB).filter((c) => ctl.has(c.column) && !/KickbackID$/.test(ctl.get(c.column)!.src ?? "") && (c.column !== "txtRemovalStatus" || showStatus))
    .map((c) => ({ n: c.column, src: ctl.get(c.column)!.src ?? "", cap: label.get(c.column) ?? "", w: c.width < 0 ? 150 : Math.round(c.width / 15) }));
  const edit = async (key: number, body: Record<string, unknown>) => {
    try { setRows((await api.kickbackEdit(kind, key, body)).rows); } catch (e) { msg(describeError(e)); }
  };
  const carrierName = (id: unknown) => carriers.find((c) => c.id === id)?.carrier ?? "";
  const cell = (r: Row, c: (typeof cols)[number]) => {
    const v = r[c.src];
    const st = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const };
    if (c.src === S.addr) return <td key={c.n} style={st}><input aria-label={c.cap} defaultValue={String(v ?? "")} style={{ width: "100%", border: 0 }}
      onBlur={(e) => { if (e.target.value !== String(v ?? "")) void edit(r.key, { address: e.target.value || null }); }} /></td>;
    if (kind === "employee-text" && c.src === "EmployeeContactCellCorrected") return <td key={c.n} style={st}><input aria-label={c.cap} defaultValue={String(v ?? "")}
      style={{ width: "100%", border: 0 }} onBlur={(e) => { if (e.target.value !== String(v ?? "")) void edit(r.key, { cell_corrected: e.target.value || null }); }} /></td>;
    if (kind === "employee-text" && c.src === "ImportCellCarrierCorrected") return <td key={c.n} style={st}><input aria-label={c.cap} defaultValue={String(v ?? "")}
      style={{ width: "100%", border: 0 }} onBlur={(e) => { if (e.target.value !== String(v ?? "")) void edit(r.key, { import_carrier_corrected: e.target.value || null }); }} /></td>;
    if (kind === "employee-text" && c.src === "EmployeeContactCellCarrierIDCorrected") return (
      <td key={c.n} style={st}><select aria-label={c.cap} value={v == null ? "" : String(v)} style={{ width: "100%", border: 0, background: "transparent" }}
        onChange={(e) => void edit(r.key, { carrier_corrected: e.target.value === "" ? null : Number(e.target.value) })}>
        <option value="" />{carriers.map((x) => <option key={x.id} value={x.id}>{x.carrier}</option>)}</select></td>);
    if (c.src === "EmployeeContactCellCarrierID") return <td key={c.n} style={st}>{carrierName(v)}</td>;
    return <td key={c.n} data-col={c.n} style={st}>{axFormat(v, ctl.get(c.n)?.fmt)}</td>;
  };
  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label={S.sub} tabIndex={0}
         onKeyDown={async (e) => {
           if (e.key !== "Delete" || sel == null || (e.target as HTMLElement).tagName === "INPUT" || (e.target as HTMLElement).tagName === "SELECT") return;
           try { setRows((await api.kickbackDeleteRow(kind, sel)).rows); setSel(null); } catch (er) { msg(describeError(er)); }
         }}>
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.n} data-col={c.n} style={{ width: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className={sel === r.key ? "axf-cur" : undefined}>
              <td className="axf-sel" role="rowheader" aria-label={`Select row ${r.key}`} onClick={() => setSel(r.key)}>{sel === r.key ? "▶" : ""}</td>
              {cols.map((c) => cell(r, c))}
            </tr>))}
          <tr>{/* the datasheet's new record row */}
            <td className="axf-sel">*</td>
            {cols.map((c) => <td key={c.n}>{c.src === S.addr ? <input aria-label={`New ${c.cap}`} value={draft} onChange={(e) => setDraft(e.target.value)} style={{ width: "100%", border: 0 }}
              onBlur={async (e) => { if (!draft.trim() || (e.relatedTarget as HTMLElement | null)?.dataset?.ax === "cmdCheck") return;
                try { setRows((await api.kickbackAdd(kind, draft)).rows); setDraft(""); } catch (er) { msg(describeError(er)); } }} /> : null}</td>)}
          </tr>
        </tbody>
      </table>
      <div className="axf-recnav">Record: {rows.length ? 1 : 0} of {rows.length}</div>
    </div>
  );

  const pendingText = kind === "employee-text" ? "kickback Text Msg Addresses" : "kickback email addresses";
  const close = () => rows.length ? ask("Close?", `There are still ${pendingText} that have not been removed.  Continue?`, onClose) : onClose();
  const apply = async (body: { confirm?: boolean; skip_carrier_fix?: boolean } = {}) => {
    try {
      const r = await api.kickbackApply(kind, body);
      if (!r.ok) { msg(r.message ?? "", r.title); if (r.show_status) setShowStatus(true); return; }
      if (r.ask_fix) { ask(r.title, (r.message ?? "").replace(/\r\n/g, "\n"), () => {}, () => apply({ ...body, skip_carrier_fix: true })); return; }   // Yes = stop
      if (r.ask) { ask(r.title, r.message ?? "", () => apply({ ...body, confirm: true })); return; }
      if (r.rows) setRows(r.rows);
      msg(r.message ?? "", r.title);
    } catch (e) { msg(describeError(e)); }
  };
  const binds: Record<string, Bind | undefined> = {
    cmdClose: { onClick: close },
    cmdReset: { onClick: () => { if (rows.length) ask("Reset?", `There are some existing ${pendingText} that have not been removed yet.  Resetting will remove those records.  Continue?`,
      async () => { try { setRows((await api.kickbackReset(kind)).rows); } catch (e) { msg(describeError(e)); } }); } },
    cmdHelp: { onClick: () => openHelp(S.help) },
    cmdCreate: { onClick: async () => {
      try {
        const { blob, filename } = await downloadFile(`/api/tracking/kickbacks/${kind}/template`);
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename ?? "Import Template.xlsx"; a.click();
      } catch (e) { msg(describeError(e), "cmdCreate_Click()"); }
    } },
    cmdBrowse: { onClick: () => {
      const inp = document.createElement("input"); inp.type = "file"; inp.accept = ".xlsx";
      inp.onchange = async () => {
        const f = inp.files?.[0]; if (!f) return;
        const buf = new Uint8Array(await f.arrayBuffer());
        let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
        try { const r = await api.kickbackBrowse(kind, { filename: f.name, data_b64: btoa(bin) }); if (r.rows) setRows(r.rows); msg(r.message, r.title); }
        catch (e) { msg(describeError(e), "cmdBrowse_Click()"); }
      };
      inp.click();
    } },
    cmdCheck: { onClick: async () => {   // BuildRemovalStatus first saves the current record (the typed new row)
      let n = rows.length;
      if (draft.trim()) { try { const r = await api.kickbackAdd(kind, draft); setRows(r.rows); setDraft(""); n = r.rows.length; } catch (e) { msg(describeError(e)); return; } }
      if (!n) return;
      try { const r = await api.kickbackCheck(kind); setRows(r.rows); setShowStatus(true); msg(r.message, r.title); } catch (e) { msg(describeError(e), "BuildRemovalStatus()"); }
    } },
    [S.final]: { onClick: () => apply() },
    [S.sub]: { node: grid },
  };
  return <AccessWindow form={FORM} binds={binds} onClose={close} title={FORM.caption ?? S.help} sections={["FormHeader", "Section", "FormFooter"]} />;
}
