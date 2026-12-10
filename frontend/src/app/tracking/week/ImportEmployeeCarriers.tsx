"use client";

/* frmEmployeeImportCarriersProcess ("Employee Import Carriers", This Week S Admin cmdImportEmployeeCarriers), drawn from its
 * SaveAsText geometry with the subforms frmEmployeeImportCarriersMatchFields and frmEmployeeImportCarriers. The two holding
 * tables are local to each Access front end, so they are this window's state:
 *   (1) Create   - the template workbook (generated with the office Data table's five field names; the office template file is on the share)
 *   (2) Browse   - Reset? when data is pending (No does not stop the Browse), the first worksheet, one match row per field
 *                  pre-matched by DefaultImportField, "The data file has been retrieved"
 *   (3) Match    - Database Field per Import Field (tblEmployeeImportCarriersFields WHERE MatchField)
 *   (4) Analyze  - empties the holding rows first (unlike the other imports), Row = Excel row, employee and carrier matches
 *   (5) Edit     - every column is locked except Carrier (Database): AfterUpdate rebuilds the Text Msg Address and clears the status
 *   (6) Check    - BuildImportStatus
 *   (7) Update   - not-OK count, "n Employees and contacts will be updated.  Continue?", the two UPDATEs */
import { openHelp, openShortcuts } from "./axHelp";
import { useEffect, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { EditText, StatusBar, SUBSTITUTE } from "./ImportProcess";

const FORM = FORMS.frmEmployeeImportCarriersProcess;
type Match = { id: number; ImportField: string; FieldID: number | null };
type Meta = Awaited<ReturnType<typeof api.importCarriersMeta>>;
type Hold = Awaited<ReturnType<typeof api.importCarriersAnalyze>>["rows"][number];
const PENDING = "There is some data that has not been completely imported yet.  Continue?";

/* the datasheet columns in their ColumnOrder (then TabIndex), ColumnWidth in twips / 15 */
const COLS: { ctl: string; cap: string; w: number; key: keyof Hold }[] = [
  { ctl: "txtEmployeeImportCarriersID", cap: "ID", w: 62, key: "EmployeeImportCarriersID" },
  { ctl: "txtRow", cap: "Row", w: 58, key: "Row" },
  { ctl: "txtEmMobilePhone", cap: "Cell #", w: 111, key: "EmMobilePhone" },
  { ctl: "txtImportCarrier", cap: "Carrier (Import)", w: 142, key: "ImportCarrier" },
  { ctl: "txtImportTextMsgAddress", cap: "Text Msg Address (Import)", w: 219, key: "ImportTextMsgAddress" },
  { ctl: "txtEmFirstName", cap: "First Name", w: 121, key: "EmFirstName" },
  { ctl: "txtEmLastName", cap: "LastName", w: 121, key: "EmLastName" },
  { ctl: "cboEmCellCarrierID", cap: "Carrier (Database)", w: 142, key: "EmCellCarrierID" },
  { ctl: "txtTextMsgAddress", cap: "Text Msg Address (Database)", w: 219, key: "TextMsgAddress" },
  { ctl: "txtImportStatus", cap: "Import Status", w: 553, key: "ImportStatus" },
];

export default function ImportEmployeeCarriers({ onClose, msg, ask }: {
  onClose: () => void; msg: (t: string, title?: string, next?: () => void) => void;
  ask: (title: string, text: string, onYes: () => void, onNo?: () => void) => void;
}) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [match, setMatch] = useState<Match[]>([]);
  const [data, setData] = useState<Record<string, unknown>[]>([]);
  const [hold, setHold] = useState<Hold[]>([]);
  const [carrier, setCarrier] = useState("");   // the Valid List Values combo
  const [sel, setSel] = useState<number | null>(null);
  const [hidden, setHidden] = useState<Set<string>>(new Set(["txtEmployeeImportCarriersID"]));   // the design's ColumnHidden
  const nextId = useRef(1);       // AutoNumber: keeps counting after deletes, like Access
  const nextMatch = useRef(1);
  const [safety, setSafety] = useState<Record<string, string[]>>({});
  const [bar, setBar] = useState<string | null>(null);   // OpenStatusBar "Check" (updated every 50 rows in Access)
  const [zoom, setZoom] = useState<string | null>(null);   // txtImportStatus_DblClick: OpenEditText (locked -> read-only)
  const [show, setShow] = useState<Record<string, boolean>>({});
  useEffect(() => { api.showControls("frmEmployeeImportCarriersProcess").then(setShow).catch(() => {}); }, []);   // ShowControls Me
  useEffect(() => { api.importCarriersMeta().then(setMeta).catch((e) => msg(describeError(e))); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const reset = () => { setMatch([]); setHold([]); setSel(null); };
  const pending = match.length > 0;
  const fields = meta?.fields ?? [];
  const carriers = meta?.carriers ?? [];

  const browse = () => {
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = ".xlsx";
    inp.onchange = async () => {
      const f = inp.files?.[0]; if (!f) return;
      const go = async (doReset: boolean) => {
        if (doReset) reset();
        const buf = new Uint8Array(await f.arrayBuffer());
        let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
        try {
          const r = await api.importCarriersRead({ filename: f.name, data_b64: btoa(bin) });
          setData(r.rows);
          const add = r.match.map((x) => ({ id: nextMatch.current++, ImportField: x.ImportField, FieldID: x.FieldID }));
          setMatch((m0) => (doReset ? add : [...m0, ...add]));   // a No on Reset? keeps the old match rows and adds the new ones
          msg("The data file has been retrieved", "Browse");
        } catch (e) { msg(describeError(e), "cmdBrowse_Click()"); }
      };
      if (pending) ask("Reset?", PENDING, () => void go(true), () => void go(false)); else void go(true);
    };
    inp.click();
  };

  const analyze = async () => {
    try {
      const r = await api.importCarriersAnalyze({ rows: data, match: match.map(({ ImportField, FieldID }) => ({ ImportField, FieldID })), next_id: nextId.current });
      if (r.next_id != null) nextId.current = r.next_id;
      if (r.rows) { setHold(r.rows); setSel(null); }
      if (!r.ok) { msg(r.message, r.title); return; }
      if (r.columns) {   // HideColumns
        const cols = r.columns;
        setHidden((h) => { const n = new Set(h); for (const [k, hide] of Object.entries(cols)) { if (hide) n.add(k); else n.delete(k); } return n; });
      }
      if (r.hide_problem) msg("There was a problem with the logic that hides columns.", "HideColumns()", () => msg(r.message, r.title));
      else msg(r.message, r.title);
    } catch (e) { msg(describeError(e), "cmdAnalyze_Click()"); }
  };

  const showStatus = () => setHidden((h) => { const n = new Set(h); n.delete("txtImportStatus"); return n; });   // txtImportStatus.ColumnHidden = False
  const check = async () => {
    try {
      const text = carrier === "" ? null : (carriers.find((c) => String(c.id) === carrier)?.carrier ?? null);
      if (hold.length) setBar("Check");
      const r = await api.importCarriersCheck({ rows: hold, carrier_text: text });
      if (r.ok && hold.length >= 50) { setBar(`Checking - ${Math.floor(hold.length / 50) * 50} of ${hold.length}`); await new Promise((res) => setTimeout(res, 350)); }
      setBar(null);
      if (!r.ok) { setHold((h0) => h0.map((x) => ({ ...x, ImportStatus: null }))); msg(r.message, r.title); return; }
      if (r.status) setHold((h0) => h0.map((x) => ({ ...x, ImportStatus: r.status![String(x.EmployeeImportCarriersID)] ?? null })));
      msg(r.message, r.title, showStatus);
    } catch (e) { setBar(null); msg(describeError(e), "BuildImportStatus()"); }
  };

  const doImport = () => {
    const bad = hold.filter((x) => (x.ImportStatus ?? "") !== "OK to import").length;
    if (bad > 0) {
      msg(`There are ${bad} import records that have not been Checked or that have a problem preventing them from being imported.  Please check the Import Status column.`, "Import Failed", showStatus);
      return;
    }
    ask("Import?", `${hold.length} Employees and contacts will be updated.  Continue?`, async () => {
      try {
        const r = await api.importCarriersImport({ rows: hold.map(({ EmployeeImportCarriersID, EmployeeID, EmCellCarrierID, TextMsgAddress }) =>
          ({ EmployeeImportCarriersID, EmployeeID, EmCellCarrierID, TextMsgAddress })) });
        /* Import Safety Check (website only): a hard stop; the affected rows get a red ! in their row selector */
        if (r.guard) { setSafety(r.rows ?? {}); msg(r.message, r.title); return; }
        setSafety({}); msg(r.message, r.title); reset();
      } catch (e) { msg(describeError(e), "cmdImport_Click()"); }
    });
  };

  /* cboEmCellCarrierID_AfterUpdate: TextMsgAddress = BuildTextMsgAddress(phone, carrier); ImportStatus = Null */
  const setRowCarrier = (id: number, v: string) => setHold((h0) => h0.map((x) => {
    if (x.EmployeeImportCarriersID !== id) return x;
    const c = v === "" ? undefined : carriers.find((k) => String(k.id) === v);
    const digits = (x.EmMobilePhone ?? "").replace(/\D/g, "");
    const addr = x.EmMobilePhone == null || !c || !c.address ? null : `${c.prefix_one ? "1" : ""}${digits}@${c.address}`;
    return { ...x, EmCellCarrierID: c ? c.id : null, TextMsgAddress: addr, ImportStatus: null };
  }));

  const copyCarrier = () => {   // =CopyButtonClick([cboEmCellCarrierID],2): the selection's Carrier text
    const text = carriers.find((c) => String(c.id) === carrier)?.carrier ?? "";
    if (!text) { msg("There is no value to copy.", "Cannot Copy Value"); return; }
    void navigator.clipboard?.writeText(text);
  };

  const matchGrid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeeImportCarriersMatchFields">
      <table className="axf-dstable"><thead><tr><th className="axf-sel" /><th style={{ width: 223 }}>Import Field</th><th style={{ width: 218 }}>Database Field</th></tr></thead>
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
  const shown = COLS.filter((c) => !hidden.has(c.ctl));
  const holdGrid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeeImportCarriers" tabIndex={0}
         onKeyDown={(e) => { if (e.key === "Delete" && sel != null && (e.target as HTMLElement).tagName !== "SELECT") { setHold((h0) => h0.filter((x) => x.EmployeeImportCarriersID !== sel)); setSel(null); } }}>
      <table className="axf-dstable"><thead><tr><th className="axf-sel" />{shown.map((c) => <th key={c.ctl} style={{ width: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{hold.map((x) => (
          <tr key={x.EmployeeImportCarriersID} className={sel === x.EmployeeImportCarriersID ? "axf-cur" : undefined}>
            <td className="axf-sel" role="rowheader" aria-label={`Select row ${x.EmployeeImportCarriersID}`} onClick={() => setSel(x.EmployeeImportCarriersID)}>{safety[String(x.EmployeeImportCarriersID)] ? <span data-safety="1" title={safety[String(x.EmployeeImportCarriersID)].join("\n")} style={{ color: "#c00000", fontWeight: 700 }}>!</span> : sel === x.EmployeeImportCarriersID ? "▶" : ""}</td>
            {shown.map((c) => c.ctl === "cboEmCellCarrierID"
              ? <td key={c.ctl}><select aria-label={`Carrier (Database) row ${x.Row}`} value={x.EmCellCarrierID ?? ""} style={{ width: "100%", border: 0, background: "transparent" }}
                                        onChange={(e) => setRowCarrier(x.EmployeeImportCarriersID, e.target.value)}>
                  <option value="" />{carriers.map((k) => <option key={k.id} value={k.id}>{k.carrier}</option>)}</select></td>
              : <td key={c.ctl} data-col={c.ctl} onDoubleClick={c.ctl === "txtImportStatus" ? () => setZoom(x.ImportStatus ?? "") : undefined}>{x[c.key] ?? ""}</td>)}</tr>))}
          {/* the new-record row: every column is locked except Carrier (Database), so choosing a carrier adds the row */}
          <tr data-new-row="1"><td className="axf-sel">*</td>{shown.map((c) => c.ctl !== "cboEmCellCarrierID" ? <td key={c.ctl} />
            : <td key={c.ctl}><select aria-label="Carrier (Database) new row" value="" style={{ width: "100%", border: 0, background: "transparent" }}
                                      onChange={(e) => { const v = e.target.value; if (v === "") return;
                                        setHold((h0) => [...h0, { EmployeeImportCarriersID: nextId.current++, Row: null, EmFirstName: null, EmLastName: null, EmMobilePhone: null,
                                          ImportCarrier: null, EmCellCarrierID: Number(v), ImportTextMsgAddress: null, TextMsgAddress: null, ImportStatus: null, EmployeeID: null }]); }}>
                <option value="" />{carriers.map((k) => <option key={k.id} value={k.id}>{k.carrier}</option>)}</select></td>)}</tr>
        </tbody></table>
      <div className="axf-recnav">Record: {hold.length ? 1 : 0} of {hold.length}</div>
    </div>
  );

  const binds: Record<string, Bind | undefined> = {
    cmdClose: { onClick: () => pending ? ask("Close?", PENDING, onClose) : onClose() },
    cmdReset: { onClick: () => { if (pending) ask("Reset?", PENDING, reset); } },
    cmdShortcuts: { onClick: () => openShortcuts("frmEmployeeImportCarriersProcess") },   // =OpenShortcutsForm([Form].[Name])
    cmdHelp: { onClick: () => openHelp("Employee Import Carriers") },
    cmdCreate: { onClick: async () => {
      try {
        const { blob, filename } = await downloadFile("/api/tracking/import-carriers/template");
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename ?? "Employee Import Carriers Template.xlsx"; a.click();
        if ((filename ?? "").includes("website substitute")) msg(SUBSTITUTE, "Create");
      } catch (e) { msg(describeError(e), "cmdCreate_Click()"); }
    } },
    cmdBrowse: { onClick: browse },
    cmdAnalyze: { onClick: () => void analyze() },
    cmdCheck: { onClick: () => void check() },
    cmdImport: { onClick: doImport },
    cmdCopyEmCellCarrier: { onClick: copyCarrier },
    cboEmCellCarrierID: { selected: carrier, onSelect: setCarrier,
                          options: [{ value: "", label: "" }, ...carriers.map((c) => ({ value: String(c.id), label: c.carrier ?? "" }))] },
    sfrEmployeeImportCarriersMatchFields: { node: matchGrid },
    sfrEmployeeImportCarriers: { node: holdGrid },
  };
  for (const [n, visible] of Object.entries(show)) if (!visible) binds[n] = { ...(binds[n] ?? {}), hidden: true };
  return <>
    {bar != null && <StatusBar title="Check" text={bar} done={bar !== "Check"} />}
    <AccessWindow form={FORM} binds={binds} onClose={() => binds.cmdClose!.onClick!()} title={FORM.caption ?? "Employee Import Carriers"} sections={["FormHeader", "Section"]} />
    {zoom != null && <EditText title="Import Status" text={zoom} locked onOK={() => setZoom(null)} onClose={() => setZoom(null)} />}
  </>;
}
