"use client";

/* frmCustomerImportUpdateProcess ("Import to Update Hunter", This Week S Admin cmdImportToUpdateHunter), drawn from its
 * SaveAsText geometry with the subforms frmCustomerImportUpdateMatchFields and frmCustomerImportUpdate. The two holding
 * tables are local to each Access front end, so they are this window's state:
 *   (1) Create   - the template workbook (Customer ID | Company Name; generated, the office template file is on the share)
 *   (2) Browse   - Reset? when data is pending (No does not stop the Browse), the first worksheet, one match row per field
 *                  pre-matched by DefaultImportField, "The data file has been retrieved"
 *   (3) Match    - Database Field per Import Field
 *   (4) Analyze  - the two checks, INSERT of the matched columns (appends, like Access), rows without CustomerID deleted
 *   (5) Edit     - the cells are editable; select a row with its record selector and press Delete to delete it
 *   (6) Check    - BuildImportStatus
 *   (7) Hunter   - cboHunterID
 *   (8) Import   - Valid (no Hunter?), not-OK count, "n customers will be imported.  Continue?", UPDATE tblCustomer.HunterID */
import { openHelp, openShortcuts } from "./axHelp";
import { useEffect, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

const FORM = FORMS.frmCustomerImportUpdateProcess;
type Match = { id: number; ImportField: string; FieldID: number | null };
type Hold = { CustomerImportUpdateID: number; CustomerID: number | null; CustBusName: string | null; ImportStatus: string | null };
type Meta = Awaited<ReturnType<typeof api.importHunterMeta>>;

export default function ImportUpdateHunter({ onClose, msg, ask }: {
  onClose: () => void; msg: (t: string, title?: string, next?: () => void) => void;
  ask: (title: string, text: string, onYes: () => void, onNo?: () => void) => void;
}) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [match, setMatch] = useState<Match[]>([]);
  const [data, setData] = useState<Record<string, unknown>[]>([]);
  const [hold, setHold] = useState<Hold[]>([]);
  const [hunter, setHunter] = useState("");
  const [sel, setSel] = useState<number | null>(null);
  const nextId = useRef(1);       // AutoNumber: keeps counting after deletes, like Access
  const nextMatch = useRef(1);
  useEffect(() => { api.importHunterMeta().then(setMeta).catch((e) => msg(describeError(e))); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const reset = () => { setMatch([]); setHold([]); setSel(null); };
  const pending = match.length > 0;
  const fields = meta?.fields ?? [];   // tblCustomerImportUpdateFields ORDER BY DatabaseFieldSort, DatabaseFieldDescription
  const [hidden, setHidden] = useState<Set<string>>(new Set());   // HideColumns (ControlName / ControlHidden)

  const browse = () => {
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = ".xlsx";
    inp.onchange = async () => {
      const f = inp.files?.[0]; if (!f) return;
      const go = async () => {
        reset();
        const buf = new Uint8Array(await f.arrayBuffer());
        let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
        try {
          const r = await api.importHunterRead({ filename: f.name, data_b64: btoa(bin) });
          setData(r.rows);
          setMatch(r.match.map((x) => ({ id: nextMatch.current++, ImportField: x.ImportField, FieldID: x.FieldID })));
          msg("The data file has been retrieved", "Browse");
        } catch (e) { msg(describeError(e), "cmdBrowse_Click()"); }
      };
      // cmdReset_Click first: its "Reset?" prompt - a No does not stop the Browse
      if (pending) ask("Reset?", "There is some data that has not been completely imported yet.  Continue?", go, go); else go();
    };
    inp.click();
  };

  const analyze = () => {
    const used = match.filter((x) => x.FieldID != null);
    if (!used.length) { msg("Please match some Import Fields with Database Fields before attempting to Analyze.", "Cannot Analyze"); return; }
    const counts = new Map<number, number>(); used.forEach((x) => counts.set(x.FieldID!, (counts.get(x.FieldID!) ?? 0) + 1));
    const rep = [...counts.values()].filter((n) => n > 1).length;
    if (rep > 0) { msg(`${rep} Database Field(s) have been repeated.  You may only use a Database Field once when you match Import Fields.`, "Cannot Analyze"); return; }
    const fmap = new Map(fields.map((f) => [f.id, f.field]));   // MatchFields INNER JOIN Fields: the holding column (FieldName)
    const add: Hold[] = [];
    for (const r of data) {
      const h: Hold = { CustomerImportUpdateID: nextId.current++, CustomerID: null, CustBusName: null, ImportStatus: null };
      for (const m0 of used) {
        const v = r[m0.ImportField];
        if (fmap.get(m0.FieldID!) === "CustomerID") { const n = typeof v === "number" ? v : Number(String(v ?? "").trim()); h.CustomerID = v == null || v === "" || Number.isNaN(n) ? null : Math.trunc(n); }
        else if (fmap.get(m0.FieldID!) === "CustBusName") { const t = v == null ? "" : String(v).trim(); h.CustBusName = t === "" ? null : t; }   // BlankToNullAllFields
      }
      add.push(h);
    }
    setHold((h0) => [...h0, ...add].filter((x) => x.CustomerID != null));   // DELETE ... WHERE CustomerID Is Null
    const ctl = fields.filter((f) => f.control);   // HideColumns: no ControlName rows -> its message, then the Analyze message
    setHidden(new Set(ctl.filter((f) => f.hidden).map((f) => f.control as string)));
    if (!ctl.length) msg("There was a problem with the logic that hides columns.", "HideColumns()", () => msg("The records from the data file have been analyzed.", "Analyze"));
    else msg("The records from the data file have been analyzed.", "Analyze");
  };

  const check = async () => {
    try {
      const r = await api.importHunterCheck({ rows: hold.map(({ CustomerImportUpdateID, CustomerID, CustBusName }) => ({ CustomerImportUpdateID, CustomerID, CustBusName })) });
      if (r.status) setHold((h0) => h0.map((x) => ({ ...x, ImportStatus: r.status![String(x.CustomerImportUpdateID)] ?? null })));
      setHidden((h) => { const n = new Set(h); n.delete("txtImportStatus"); return n; });   // txtImportStatus.ColumnHidden = False
      msg(r.message, r.title);
    } catch (e) { msg(describeError(e), "BuildImportStatus()"); }
  };

  const doImport = () => {
    const run = () => {
      const bad = hold.filter((x) => x.ImportStatus !== "OK to import").length;
      if (bad > 0) { msg(`There are ${bad} import records that have not been Checked or that have a problem preventing them from being imported.  Please check the Import Status column.`, "Import Failed"); return; }
      ask("Import?", `${hold.length} customers will be imported.  Continue?`, async () => {
        try {
          const r = await api.importHunterImport({ customer_ids: hold.map((x) => x.CustomerID!).filter((x) => x != null), hunter_id: hunter === "" ? null : Number(hunter) });
          msg(r.message, r.title); reset();
        } catch (e) { msg(describeError(e), "cmdImport_Click()"); }
      });
    };
    if (hunter === "") {   // Valid()
      ask("Continue with no Hunter?", "You did not select a value for Hunter.  If you do not select a value, then all of the Hunter values for the imported customers will be blanked out.  Continue?",
        run, () => (document.querySelector('[data-ax="cboHunterID"]') as HTMLSelectElement | null)?.focus());
    } else run();
  };

  const edit = (id: number, k: "CustomerID" | "CustBusName", v: string) => setHold((h0) => h0.map((x) => x.CustomerImportUpdateID !== id ? x
    : { ...x, [k]: k === "CustomerID" ? (v.trim() === "" || Number.isNaN(Number(v)) ? null : Math.trunc(Number(v))) : (v === "" ? null : v) }));

  const matchGrid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrCustomerImportUpdateMatchFields">
      <table className="axf-dstable"><thead><tr><th className="axf-sel" /><th style={{ width: 200 }}>Import Field</th><th style={{ width: 218 }}>Database Field</th></tr></thead>
        <tbody>{match.map((x) => (
          <tr key={x.id}><td className="axf-sel" />
            <td>{x.ImportField}</td>
            <td><select aria-label={`Database Field for ${x.ImportField}`} value={x.FieldID ?? ""} style={{ width: "100%", border: 0, background: "transparent" }}
                        onChange={(e) => setMatch((m0) => m0.map((y) => y.id === x.id ? { ...y, FieldID: e.target.value === "" ? null : Number(e.target.value) } : y))}>
              <option value="" />{fields.filter((f) => f.match).map((f) => <option key={f.id} value={f.id}>{f.desc}</option>)}</select></td></tr>))}
        </tbody></table>
      <div className="axf-recnav">Record: {match.length ? 1 : 0} of {match.length}</div>
    </div>
  );
  const holdGrid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrCustomerImportUpdate" tabIndex={0}
         onKeyDown={(e) => { if (e.key === "Delete" && sel != null && (e.target as HTMLElement).tagName !== "INPUT") { setHold((h0) => h0.filter((x) => x.CustomerImportUpdateID !== sel)); setSel(null); } }}>
      <table className="axf-dstable"><thead><tr><th className="axf-sel" />{!hidden.has("txtCustomerImportUpdateID") && <th style={{ width: 120 }}>ID</th>}
        {!hidden.has("txtCustomerID") && <th style={{ width: 160 }}>Customer ID</th>}{!hidden.has("txtCustBusName") && <th style={{ width: 360 }}>Customer Name</th>}
        {!hidden.has("txtImportStatus") && <th style={{ width: 420 }}>Import Status</th>}</tr></thead>
        <tbody>{hold.map((x) => (
          <tr key={x.CustomerImportUpdateID} className={sel === x.CustomerImportUpdateID ? "axf-cur" : undefined}>
            <td className="axf-sel" role="rowheader" aria-label={`Select row ${x.CustomerImportUpdateID}`} onClick={() => setSel(x.CustomerImportUpdateID)}>{sel === x.CustomerImportUpdateID ? "▶" : ""}</td>
            {!hidden.has("txtCustomerImportUpdateID") && <td>{x.CustomerImportUpdateID}</td>}
            {!hidden.has("txtCustomerID") && <td><input aria-label="Customer ID" value={x.CustomerID ?? ""} onChange={(e) => edit(x.CustomerImportUpdateID, "CustomerID", e.target.value)} style={{ width: "100%", border: 0 }} /></td>}
            {!hidden.has("txtCustBusName") && <td><input aria-label="Customer Name" value={x.CustBusName ?? ""} onChange={(e) => edit(x.CustomerImportUpdateID, "CustBusName", e.target.value)} style={{ width: "100%", border: 0 }} /></td>}
            {!hidden.has("txtImportStatus") && <td data-col="txtImportStatus">{x.ImportStatus ?? ""}</td>}</tr>))}
        </tbody></table>
      <div className="axf-recnav">Record: {hold.length ? 1 : 0} of {hold.length}</div>
    </div>
  );

  const binds: Record<string, Bind | undefined> = {
    cmdClose: { onClick: () => pending ? ask("Close?", "There is some data that has not been completely imported yet.  Continue?", onClose) : onClose() },
    cmdReset: { onClick: () => { if (pending) ask("Reset?", "There is some data that has not been completely imported yet.  Continue?", reset); } },
    cmdShortcuts: { onClick: () => openShortcuts("frmCustomerImportUpdateProcess") },   // =OpenShortcutsForm([Form].[Name])
    cmdHelp: { onClick: () => openHelp("Import to Update Hunter") },
    cmdCreate: { onClick: async () => {
      try {
        const { blob, filename } = await downloadFile("/api/tracking/import-hunter/template");
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename ?? "Customer Import Update Template.xlsx"; a.click();
        if ((filename ?? "").includes("website substitute")) msg("This workbook was generated by the website as a SUBSTITUTE for the office template, which is not on the website yet. "
          + "It has the same column headings but none of the template's formatting or notes.", "Create");
      } catch (e) { msg(describeError(e), "cmdCreate_Click()"); }
    } },
    cmdBrowse: { onClick: browse },
    cmdAnalyze: { onClick: analyze },
    cmdCheck: { onClick: check },
    cmdImport: { onClick: doImport },
    cboHunterID: { selected: hunter, onSelect: setHunter,
                   options: [{ value: "", label: "" }, ...(meta?.hunters ?? []).map((h) => ({ value: String(h.id), label: h.name }))] },
    sfrCustomerImportUpdateMatchFields: { node: matchGrid },
    sfrCustomerImportUpdate: { node: holdGrid },
  };
  return <AccessWindow form={FORM} binds={binds} onClose={() => binds.cmdClose!.onClick!()} title={FORM.caption ?? "Import to Update Hunter"} sections={["FormHeader", "Section"]} />;
}
