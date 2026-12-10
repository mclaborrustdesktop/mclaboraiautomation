"use client";

/* frmWccRatesEdit ("Wcc Rates"; This Week S Admin cmdWccRates, Office Staff Notes Wcc Tracking double-click with OpenArgs
 * "frmOfficeStaffNotes|N"), drawn from its SaveAsText geometry with the frmWccRatesHolding grid in the office's saved views.
 * Form_Load: Contract With = 4 (from This Week) or calculator N's Contract With / State / WCC; Incl Hide = No; Refresh; View 01;
 * OrderBy State, Desc. Each grid row is saved when you leave it (Form_BeforeUpdate: Valid, UpdateRecord with the audit; a changed
 * Hide goes to the other rows of that WCC and Contract With). Auto Fill (CalcWccRate), Clear, Delete Rate (X rows), Clear Filters,
 * Notes (double-click: pass code, then the text is saved with initials and date), RE-SEARCH Open, Open File, the views. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow, applySavedView, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp, openShortcuts } from "./axHelp";

const FORM = FORMS.frmWccRatesEdit;
const HOLD = FORMS.frmWccRatesHolding;
const HOLD_FORM = "frmWccRatesHolding";
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
const AUTOFILL = ["WccStateRate", "WccPenalty", "WccMLSMarkup", "WccSS", "WccMed", "WccStateUI", "WccFedUI", "WccEMAC"];
type Row = Record<string, unknown> & { key: number };
type VCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };
type Data = Awaited<ReturnType<typeof api.wccRatesEdit>>;

export default function WccRatesEdit({ openArgs, onClose, msg, ask, askPass }: {
  openArgs: { contractWith?: number | null; state?: number | null; wcc?: number | null } | null; onClose: () => void;
  msg: (t: string, title?: string) => void; ask: (title: string, text: string, onYes: () => void) => void;
  askPass: (failTitle: string, run: (code: string) => void) => void;
}) {
  const [f, setF] = useState({ cw: openArgs ? openArgs.contractWith ?? null : 4, wcc: openArgs?.wcc ?? null, state: openArgs?.state ?? null, hidden: false });
  const [data, setData] = useState<Data | null>(null);
  const [edits, setEdits] = useState<Record<number, Row>>({});
  const [marks, setMarks] = useState<Set<number>>(new Set());
  const [auto, setAuto] = useState<Record<string, string>>({});
  const [layout, setLayout] = useState<VCol[] | null>(null);
  const [viewName, setViewName] = useState("View 01");
  const [viewDraft, setViewDraft] = useState("View 01");
  const [views, setViews] = useState<{ view: string; note: string | null }[]>([]);
  const [research, setResearch] = useState<number | null>(null);
  const [notesEdit, setNotesEdit] = useState<{ text: string; code: string } | null>(null);
  const rowRefs = useRef<Record<number, HTMLTableRowElement | null>>({});

  const load = useCallback(async (ff = f) => {   // cmdRefresh_Click -> FillWccRatesHolding, SetFilter
    try { setData(await api.wccRatesEdit(ff.cw, ff.wcc, ff.state, ff.hidden)); setEdits({}); } catch (e) { msg(describeError(e)); }
  }, [f, msg]);
  useEffect(() => { void load(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const loadViews = useCallback(() => { api.datasheetViews(HOLD_FORM).then(setViews).catch(() => {}); }, []);
  useEffect(() => { loadViews(); }, [loadViews]);
  useEffect(() => { api.datasheetView(HOLD_FORM, viewName).then((c) => { setLayout((p) => applySavedView(p ?? designLayout(HOLD), c)); setViewDraft(viewName); })
    .catch(() => setLayout(designLayout(HOLD))); }, [viewName]);
  const setFilter = (patch: Partial<typeof f>) => { const n = { ...f, ...patch }; setF(n); void load(n); };

  const cols = useMemo(() => (layout ?? designLayout(HOLD)).filter((c) => !c.hidden && CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", t: ctl.t, locked: !!ctl.locked, cap: c.label ?? LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt,
             w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  }), [layout]);
  const rows = (data?.rows ?? []) as Row[];
  const cur = (r: Row) => edits[r.key] ?? r;
  const edit = (r: Row, k: string, v: unknown) => setEdits((e) => {
    const base = { ...(e[r.key] ?? r), [k]: v } as Row;
    if (k === "WccRateTracking" || k === "WccBaseNumber") base.Difference = Number(base.WccRateTracking ?? 0) - Number(base.WccBaseNumber ?? 0);
    return { ...e, [r.key]: base };
  });
  const saveRow = async (r: Row) => {   // Form_BeforeUpdate when the row is left
    const e = edits[r.key]; if (!e) return;
    const num = (v: unknown) => (v === "" || v == null ? null : Number(v));
    const body: Record<string, unknown> = { WCCID: e.WCCID, WccStateID: e.WccStateID, WccContractWith_PayrollCoID: e.WccContractWith_PayrollCoID,
      WccRateIDCode: e.WccRateIDCode, WccRateIDTracking: e.WccRateIDTracking, WccRateActive: !!e.WccRateActive, WccRateHide: !!e.WccRateHide,
      WccRateHideOld: !!r.WccRateHide, WccNotes: e.WccNotes ?? null };
    for (const k of ["WccRateCode", "WccRateTracking", "WccBaseNumber", "WccCoExpPerDiemPerHr", "WccStateRate", "WccPenalty", "WccMLSCost", "WccMLSMarkup",
      "WccSS", "WccMed", "WccStateUI", "WccEMAC", "WccFedUI", ...Array.from({ length: 11 }, (_, i) => `WccRate${2015 + i}`)]) body[k] = num(e[k]);
    try {
      const res = await api.wccRateSave(body);
      if (!res.ok) { msg(res.message ?? "", res.title); return; }
      void load();
    } catch (er) { msg(describeError(er)); }
  };
  const viewNo = /^View (\d\d)$/.exec(viewName)?.[1];
  const opts = (list: [number, string | null, (string | null)?][] | undefined) => [{ value: "", label: "" }, ...(list ?? []).map(([id, a]) => ({ value: String(id), label: a ?? "" }))];

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrWccRatesHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{rows.map((r0) => { const r = cur(r0); return (
          <tr key={r0.key} ref={(el) => { rowRefs.current[r0.key] = el; }}
              onBlur={(e) => { if (!rowRefs.current[r0.key]?.contains(e.relatedTarget as Node)) void saveRow(r0); }}>
            <td className="axf-sel">{edits[r0.key] ? "✎" : ""}</td>
            {cols.map((c) => {
              const v = r[c.src];
              const st = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const };
              if (c.ctl === "txtActionSelect") return <td key={c.ctl} data-col={c.ctl} role="checkbox" aria-checked={marks.has(r0.key)} style={{ ...st, textAlign: "center", cursor: "pointer" }}
                onClick={() => setMarks((m0) => { const n = new Set(m0); if (n.has(r0.key)) n.delete(r0.key); else n.add(r0.key); return n; })}>{marks.has(r0.key) ? "X" : ""}</td>;
              if (c.t === "CheckBox") return <td key={c.ctl} style={{ ...st, textAlign: "center" }}><input type="checkbox" aria-label={c.cap} checked={!!v} onChange={(e) => edit(r0, c.src, e.target.checked)} /></td>;
              if (c.ctl === "cboWcc") return <td key={c.ctl} style={st}><select aria-label="WCC" value={String(r.WCCID ?? "")} style={{ width: "100%", border: 0, background: "transparent" }}
                onChange={(e) => { const w = data?.filters.all_wcc.find(([id]) => String(id) === e.target.value); edit(r0, "WCCID", w ? w[0] : null); edit(r0, "Wcc", w?.[1] ?? null); edit(r0, "WccDesc", w?.[2] ?? null); }}>
                <option value="" />{(data?.filters.all_wcc ?? []).map(([id, wc, d]) => <option key={id} value={id}>{wc} {d}</option>)}</select></td>;
              if (c.ctl === "cboWccState") return <td key={c.ctl} style={st}><select aria-label="State" value={String(r.WccStateID ?? "")} style={{ width: "100%", border: 0, background: "transparent" }}
                onChange={(e) => edit(r0, "WccStateID", e.target.value ? Number(e.target.value) : null)}><option value="" />{(data?.filters.all_states ?? []).map(([id, s]) => <option key={id} value={id}>{s}</option>)}</select></td>;
              if (c.ctl === "cboWccContractWith_PayrollCo") return <td key={c.ctl} style={st}><select aria-label="Contract With" value={String(r.WccContractWith_PayrollCoID ?? "")}
                style={{ width: "100%", border: 0, background: "transparent" }} onChange={(e) => edit(r0, "WccContractWith_PayrollCoID", e.target.value ? Number(e.target.value) : null)}>
                <option value="" />{(data?.filters.contract_with ?? []).map(([id, ini]) => <option key={id} value={id}>{ini}</option>)}</select></td>;
              if (c.locked || c.t !== "TextBox") return <td key={c.ctl} data-col={c.ctl} style={{ ...st, textAlign: typeof v === "number" ? "right" : undefined }}>{axFormat(v, c.fmt)}</td>;
              return <td key={c.ctl} data-col={c.ctl} style={st}><input aria-label={c.cap} value={v == null ? "" : String(v)} style={{ width: "100%", border: 0, textAlign: c.src === "WccNotes" ? "left" : "right" }}
                onChange={(e) => edit(r0, c.src, c.src === "WccNotes" ? e.target.value : e.target.value)} /></td>;
            })}
          </tr>); })}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {rows.length ? 1 : 0} of {rows.length} (Filtered)</div>
    </div>
  );

  const autoVals = Object.fromEntries(AUTOFILL.map((k) => [k, auto[k] === undefined || auto[k] === "" ? null : Number(auto[k])]));
  const binds: Record<string, Bind | undefined> = {
    cmdRefresh: { onClick: () => void load() },
    cmdHelp: { onClick: () => openHelp("Wcc Rates") },
    cmdShortcuts: { onClick: () => openShortcuts("frmWccRatesEdit") },
    txtWccRatesNotes: { value: data?.notes ?? "", onDoubleClick: () => askPass("Cannot Edit", (code) => setNotesEdit({ text: data?.notes ?? "", code })) },
    txtWccRatesFilePath: { value: data?.file_path ?? "" },
    cmdSelectFile: { onClick: () => msg("The Wcc Rates file is on the office drive; the website cannot open the office file picker.", "Select File") },
    cmdOpenFile: { onClick: () => { if (!data?.file_path) { msg("Please select the Wcc Rates file using the Select File button.", "Open File"); return; } window.open(data.file_path, "_blank"); } },
    cboFilterWccStateID: { selected: f.state == null ? "" : String(f.state), options: opts(data?.filters.states), onSelect: (v) => setFilter({ state: v ? Number(v) : null }) },
    cboFilterWCCID: { selected: f.wcc == null ? "" : String(f.wcc), options: opts(data?.filters.wccs), onSelect: (v) => setFilter({ wcc: v ? Number(v) : null }) },
    cboFilterWccContractWith_PayrollCoID: { selected: f.cw == null ? "" : String(f.cw), options: opts(data?.filters.contract_with), onSelect: (v) => setFilter({ cw: v ? Number(v) : null }) },
    Option199: { checked: !f.hidden, onCheck: () => setFilter({ hidden: false }) },
    Option201: { checked: f.hidden, onCheck: () => setFilter({ hidden: true }) },
    cmdClearFilters: { onClick: () => setFilter({ cw: null, wcc: null, state: null, hidden: true }) },
    ...Object.fromEntries(AUTOFILL.map((k) => [`txtAutoFill${k}`, { input: { value: auto[k] ?? "", onChange: (v: string) => setAuto((a) => ({ ...a, [k]: v })) } } as Bind])),
    cmdClearAutoFill: { onClick: () => setAuto({}) },
    cmdAutoFill: { onClick: async () => {
      const base = { contract_with_id: f.cw, wcc_id: f.wcc, state_id: f.state, incl_hidden: f.hidden, values: autoVals };
      try {
        const q = await api.wccAutoFill({ ...base, confirm: false });
        if (q.nothing) return;
        if (!q.ok) { msg(q.message ?? "", q.title); return; }
        ask(q.title ?? "Auto Fill?", q.message ?? "", async () => {
          const d = await api.wccAutoFill({ ...base, confirm: true });
          if (!d.ok) msg(d.message ?? "", d.title);
          void load();
        });
      } catch (e) { msg(describeError(e), "cmdAutoFill_Click()"); }
    } },
    cmdClearSelect: { onClick: () => setMarks(new Set()) },
    cmdDelete: { onClick: async () => {
      const sel = rows.filter((r) => marks.has(r.key)).map((r) => ({ WccRateIDCode: r.WccRateIDCode, WccRateIDTracking: r.WccRateIDTracking }));
      try {
        const q = await api.wccDelete({ rows: sel, confirm: false });
        if (!q.ok) { msg(q.message ?? "", q.title); return; }
        ask(q.title ?? "Delete?", q.message ?? "", async () => { await api.wccDelete({ rows: sel, confirm: true }); setMarks(new Set()); void load(); });
      } catch (e) { msg(describeError(e), "cmdDeleteClick()"); }
    } },
    lstResearch: { node: <select size={4} aria-label="lstResearch" value={research == null ? "" : String(research)} onChange={(e) => setResearch(Number(e.target.value))}
      style={{ width: "100%", height: "100%" }}>{(data?.research ?? []).map((r, i) => <option key={i} value={i}>{r.desc}  {r.research}</option>)}</select> },
    cmdResearchOpen: { onClick: () => { const r = research == null ? null : data?.research[research]; if (r?.address) window.open(r.address, "_blank"); } },
    cboViewName: { node: (<><input list="wcc-view-list" aria-label="cboViewName" className="axh-viewcombo" value={viewDraft} style={{ width: "100%", height: "100%", boxSizing: "border-box" }}
      onChange={(e) => setViewDraft(e.target.value)} onBlur={() => { if (views.some((v) => v.view === viewDraft)) setViewName(viewDraft); }} />
      <datalist id="wcc-view-list">{views.map((v) => <option key={v.view} value={v.view} />)}</datalist></>) },
    cmdSaveView: { onClick: async () => { const n = viewDraft.trim(); if (!n || !layout) return; try { await api.saveDatasheetView(HOLD_FORM, n, layout, null); loadViews(); setViewName(n); } catch (e) { msg(describeError(e)); } } },
    cmdDeleteView: { onClick: async () => { try { await api.deleteDatasheetView(HOLD_FORM, viewName); loadViews(); setViewName("View 01"); } catch (e) { msg(describeError(e)); } } },
    cmdExportView: { onClick: async () => {   // rows 1-4: "Wcc Rates", the Contract With, the State
      const cwName = data?.filters.contract_with.find(([id]) => id === f.cw)?.[2];
      const stName = data?.filters.states.find(([id]) => id === f.state)?.[1];
      const pad = (r: (string | null)[]) => cols.map((_, i) => r[i] ?? null);
      try {
        const { blob, filename } = await downloadFile("/api/tracking/assigned-search/export", { view: viewName,
          preamble: [pad(["Wcc Rates"]), pad([f.cw == null ? "All Contract With" : `Contract With: ${cwName ?? ""}`]), pad([f.state == null ? "All States" : `States: ${stName ?? ""}`]), pad([])],
          headers: cols.map((c) => c.cap), rows: rows.map((r) => cols.map((c) => { const v = r[c.src]; return typeof v === "number" ? v : v == null ? null : axFormat(v, c.fmt); })) });
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; a.click();
      } catch (e) { msg(describeError(e)); }
    } },
    cboGoToViewColumn: { selected: "", options: [{ value: "", label: "" }, ...cols.map((c) => ({ value: c.ctl, label: c.cap }))],
      onSelect: (v) => (document.querySelector(`[aria-label="sfrWccRatesHolding"] th[data-col="${v}"]`) as HTMLElement | null)?.scrollIntoView({ inline: "start", block: "nearest" }) },
    sfrWccRatesHolding: { node: grid },
  };
  ["tglView01", "tglView02", "tglView03", "tglView04", "tglView05", "tglView06"].forEach((n, i) => { binds[n] = { checked: viewNo === `0${i + 1}`, onClick: () => setViewName(`View 0${i + 1}`) }; });
  return (
    <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Wcc Rates"} sections={["FormHeader", "Section", "FormFooter"]}>
      {notesEdit && (
        <div className="axs-overlay" style={{ zIndex: 1950 }}>
          <div className="axs-dialog" role="dialog" aria-label="Wcc Rates Notes">
            <div className="axs-dialogtitle">Wcc Rates Notes</div>
            <div className="axs-dialogbody"><textarea aria-label="Wcc Rates Notes text" rows={8} style={{ width: 460 }} value={notesEdit.text} onChange={(e) => setNotesEdit({ ...notesEdit, text: e.target.value })} /></div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={async () => {
                const n = notesEdit; setNotesEdit(null);
                if (n.text === (data?.notes ?? "")) return;
                try { const r = await api.wccNotes(n.text, n.code); if (!r.ok) { msg(r.message ?? "", r.title); return; } void load(); } catch (e) { msg(describeError(e)); }
              }}>OK</button>
              <button type="button" className="axs-btn" onClick={() => setNotesEdit(null)}>Cancel</button>
            </div>
          </div>
        </div>)}
    </AccessWindow>
  );
}
