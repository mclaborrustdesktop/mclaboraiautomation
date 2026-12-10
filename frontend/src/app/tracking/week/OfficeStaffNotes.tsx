"use client";

/* frmOfficeStaffNotes ("Office Staff Notes", This Week cmdOfficeStaffNotes) - a split form: the FormHeader with the three Margin
 * Calculators drawn from the SaveAsText geometry, and the notes datasheet (tblOfficeStaffNotes) below. Ported:
 *   Form_Load: Show = Incomplete, ShowControls (the Per Diem fields follow txtSpare11's permission)
 *   fraCompleteFilter (Incomplete / Complete / All), Refresh, the notes (new record: Valid Note / To; From and Created At
 *   stamped; Completed stamps Completed By / At, cleared when unticked; no deletions)
 *   each calculator: Site State -> Contract With -> Wcc Desc cascade (each change clears the next), Wcc Tracking from the Wcc
 *   rate, Pay Rate / Bill Rate +/- 0.25, Weekly Per Diem -> GetWccCoExpPerDiemPerHr, Clear, CalculateMarginN (server, exact)
 *   txtWccTrackingN double-click: FeaturePermission(frmOfficeStaffNotes, txtWccTracking) then frmWccRatesEdit
 *   txtHealthN double-click: the four checks, then frmHealthInsuranceCalculator (the company's health-plan price list only;
 *   the hidden footer txtHealthInsurancePolicyIDN / chkPolicySelected*N are kept per calculator to re-open it pre-filled). */
import { useCallback, useEffect, useRef, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, axFormat } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp, openShortcuts } from "./axHelp";
import { cleanRich } from "./HelpTopics";
import HealthInsuranceCalculator, { type HealthSel } from "./HealthInsuranceCalculator";

const FORM = FORMS.frmOfficeStaffNotes;
type Note = Awaited<ReturnType<typeof api.officeStaffNotes>>["rows"][number];
type Lists = Awaited<ReturnType<typeof api.marginLists>>;
const NUM = ["PayRate", "Health", "Travel", "Other2", "Schooling", "Tools", "Spare1", "Spare2", "Parking", "WeeklyPerDiem", "BillRateRegHr", "HrsVac"] as const;
const OUT = ["Vacation", "SickTime", "Margin", "MarginDollars", "MarkUp", "WorkHoursFor1HourVacation"] as const;
type Calc = { state: string; cw: string; wcc: string; lists: Lists | null; WccTracking: number | null } & Record<(typeof NUM)[number] | (typeof OUT)[number], number | null>;
const blank = (): Calc => ({ state: "", cw: "", wcc: "", lists: null, WccTracking: null,
  ...Object.fromEntries([...NUM, ...OUT].map((k) => [k, null])) } as Calc);
const ctlName = (k: string, n: number) => (k === "Other2" ? `txtOther2${n}` : k === "Spare1" ? `txtSpare1${n}` : k === "Spare2" ? `txtSpare2${n}` : `txt${k}${n}`);
const fmtNum = (k: string, v: number | null) => v == null ? "" : ["Margin", "MarginDollars"].includes(k) ? v.toFixed(2) : k === "MarkUp" || k === "HrsVac" || k === "WorkHoursFor1HourVacation"
  ? String(Math.round(v * 100) / 100) : `$${v.toFixed(2)}`;

function NumBox({ value, onCommit, locked, label }: { value: number | null; onCommit: (v: number | null) => void; locked?: boolean; label: string }) {
  const [t, setT] = useState<string | null>(null);
  return <input aria-label={label} readOnly={locked} value={t ?? (value == null ? "" : String(value))} onChange={(e) => setT(e.target.value)}
    onBlur={() => { if (t === null) return; const s = t.replace(/[$,]/g, "").trim(); setT(null); onCommit(s === "" || Number.isNaN(Number(s)) ? null : Number(s)); }}
    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }}
    style={{ width: "100%", height: "100%", boxSizing: "border-box", border: 0, textAlign: "right", background: locked ? "#f2f2f2" : "#fff" }} />;
}

export default function OfficeStaffNotes({ onClose, msg, onWccRates, wccRev, ask }: {
  onClose: () => void; msg: (t: string, title?: string) => void; wccRev: number;
  ask: (a: { title: string; text: string; onYes: () => void }) => void;
  onWccRates: (calc: number, args: { contractWith: number | null; state: number | null; wcc: number | null }) => void;
}) {
  const [show, setShow] = useState(1);
  const [data, setData] = useState<{ rows: Note[]; to: { initials: string | null; name: string | null }[] }>({ rows: [], to: [] });
  const [calc, setCalc] = useState<Calc[]>([blank(), blank(), blank()]);
  const [perm, setPerm] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState<{ note: string; to: string }>({ note: "", to: "" });
  const [hsel, setHsel] = useState<HealthSel[]>([0, 1, 2].map(() => ({ policyId: null, checked: null })));   // the hidden footer (Form_Load: False / Null)
  const [hcalc, setHcalc] = useState<number | null>(null);   // frmHealthInsuranceCalculator open for calculator N-1
  const draftRef = useRef<HTMLTableRowElement>(null);
  const load = useCallback((s = show) => api.officeStaffNotes(s).then(setData).catch((e) => msg(describeError(e))), [show, msg]);
  useEffect(() => {   // Form_Load
    void load(1);
    api.showControls("frmOfficeStaffNotes").then(setPerm).catch(() => {});
    api.marginLists().then((l) => setCalc((c) => c.map((x) => ({ ...x, lists: l })))).catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const perDiem = perm.txtSpare11 !== false;   // blnPerDiem = txtSpare11.Visible
  useEffect(() => {   // frmWccRatesEdit Form_Close: requery cboWccDesc1..3 and run their AfterUpdate (Wcc Tracking re-read, per diem cleared)
    if (!wccRev) return;
    calc.forEach((c, i) => {
      if (!c.state || !c.cw) return;
      void api.marginLists(Number(c.state), Number(c.cw)).then((l) => {
        const w = l.wcc.find((x) => x.desc === c.wcc);
        const next = { ...c, lists: { ...l, states: c.lists?.states ?? l.states }, wcc: w ? c.wcc : "", WccTracking: w?.rate ?? null, WeeklyPerDiem: null, Spare1: null };
        setCalc((cc) => cc.map((x, j) => (j === i ? next : x)));
        void recalc(i, next);
      });
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wccRev]);

  const recalc = async (i: number, next: Calc) => {   // =CalculateMarginN()
    const st = next.lists?.states.find((s) => String(s.id) === next.state);
    try {
      const r = await api.marginCalc({ WccTracking: next.WccTracking, WorkHours: st?.work_hours ?? 0, ...Object.fromEntries(NUM.map((k) => [k, next[k]])) });
      const out = { ...next, ...Object.fromEntries(OUT.map((k) => [k, (r.values as Record<string, number | null>)[k] ?? null])) } as Calc;
      setCalc((c) => c.map((x, j) => (j === i ? out : x)));
      if (!r.ok) msg(r.message ?? "", `CalculateMargin${i + 1}()`);
    } catch (e) { msg(describeError(e)); }
  };
  const set = (i: number, patch: Partial<Calc>, run = true) => {
    const next = { ...calc[i], ...patch };
    setCalc((c) => c.map((x, j) => (j === i ? next : x)));
    if (run) void recalc(i, next);
  };
  const pickState = async (i: number, v: string) => {   // cboSiteStateIDN_AfterUpdate -> Contract With Null -> Wcc Null
    const lists = await api.marginLists(v ? Number(v) : undefined);
    set(i, { state: v, cw: "", wcc: "", WccTracking: null, WeeklyPerDiem: null, Spare1: null, lists: { ...lists, states: calc[i].lists?.states ?? lists.states } });
  };
  const pickCw = async (i: number, v: string) => {
    const lists = await api.marginLists(Number(calc[i].state), v ? Number(v) : undefined);
    set(i, { cw: v, wcc: "", WccTracking: null, WeeklyPerDiem: null, Spare1: null, lists: { ...lists, states: calc[i].lists?.states ?? lists.states } });
  };
  const pickWcc = (i: number, v: string) => {   // cboWccDescN_AfterUpdate: Weekly Per Diem / Per Diem Null, Wcc Tracking = Val(Column(1))
    const w = calc[i].lists?.wcc.find((x) => x.desc === v);
    set(i, { wcc: v, WeeklyPerDiem: null, Spare1: null, WccTracking: w?.rate ?? null });
    if (w) setTimeout(() => (document.querySelector(`[data-ax="txtPayRate${i + 1}"] input`) as HTMLInputElement | null)?.focus(), 50);
  };
  const weeklyPerDiem = async (i: number, v: number | null) => {   // txtWeeklyPerDiemN_AfterUpdate
    if (v == null) { set(i, { WeeklyPerDiem: null }); return; }
    const c = calc[i];
    const w = c.lists?.wcc.find((x) => x.desc === c.wcc);
    const r = await api.marginPerDiem(w?.wcc_id, c.state ? Number(c.state) : undefined, c.cw ? Number(c.cw) : undefined);
    if (!r.ok) { msg((r.message ?? "").replace(/\r\n/g, "\n"), r.title); set(i, { WeeklyPerDiem: null }); return; }
    set(i, { WeeklyPerDiem: v, Spare1: r.per_hr ?? null });
  };
  const health = (i: number) => {   // OpenHealthInsuranceCalculator(N)
    const c = calc[i];
    const need = !c.state ? "Site State" : !c.cw ? "Contract With" : !c.wcc ? "Wcc Desc" : c.PayRate == null ? null : "";
    if (need === null) { msg("Please enter a value for Pay Rate before attempting to use the Health Insurance Calculator.", "Missing Information"); return; }
    if (need) { msg(`Please select a value for ${need} before attempting to use the Health Insurance Calculator.`, "Missing Information"); return; }
    setHcalc(i);
  };

  const binds: Record<string, Bind | undefined> = {
    Option47: { checked: show === 1, onCheck: () => { setShow(1); void load(1); } },
    Option49: { checked: show === 2, onCheck: () => { setShow(2); void load(2); } },
    Option51: { checked: show === 3, onCheck: () => { setShow(3); void load(3); } },
    cmdRefresh: { onClick: () => void load() },
    cmdShortcuts: { onClick: () => openShortcuts("frmOfficeStaffNotes") },
    cmdHelp: { onClick: () => openHelp("Office Staff Notes") },
  };
  calc.forEach((c, i) => {
    const n = i + 1;
    binds[`cboSiteStateID${n}`] = { selected: c.state, onSelect: (v) => void pickState(i, v),
      options: [{ value: "", label: "" }, ...(c.lists?.states ?? []).map((s) => ({ value: String(s.id), label: s.state ?? "" }))] };
    binds[`cboContractWith_PayrollCoID${n}`] = { selected: c.cw, onSelect: (v) => void pickCw(i, v),
      options: [{ value: "", label: "" }, ...(c.lists?.contract_with ?? []).map((s) => ({ value: String(s.id), label: s.initials ?? "" }))] };
    binds[`cboWccDesc${n}`] = { selected: c.wcc, onSelect: (v) => pickWcc(i, v),
      options: [{ value: "", label: "" }, ...(c.lists?.wcc ?? []).map((w) => ({ value: w.desc, label: `${w.desc}  ${w.fixed ?? ""}` }))] };
    binds[`txtWccTracking${n}`] = { value: c.WccTracking == null ? "" : c.WccTracking.toFixed(2), onDoubleClick: () => onWccRates(n, {
      contractWith: c.cw ? Number(c.cw) : null, state: c.state ? Number(c.state) : null, wcc: c.lists?.wcc.find((x) => x.desc === c.wcc)?.wcc_id ?? null }) };
    for (const k of NUM) {
      const nm = ctlName(k, n);
      if (k === "Spare1" || k === "WeeklyPerDiem") {
        binds[nm] = perDiem ? { node: <NumBox label={nm} value={c[k]} onCommit={(v) => (k === "WeeklyPerDiem" ? void weeklyPerDiem(i, v) : set(i, { Spare1: v }))} /> }
          : { disabled: true, value: "" };
        continue;
      }
      binds[nm] = { node: <NumBox label={nm} value={c[k]} onCommit={(v) => set(i, { [k]: v } as Partial<Calc>)} /> };
    }
    binds[`txtHealth${n}`] = { node: <div style={{ width: "100%", height: "100%" }} onDoubleClick={() => health(i)}>
      <NumBox label={`txtHealth${n}`} value={c.Health} onCommit={(v) => set(i, { Health: v })} /></div> };
    for (const k of OUT) binds[ctlName(k, n)] = { value: fmtNum(k, c[k]) };
    binds[`cmdPlusPayRate${n}`] = { onClick: () => set(i, { PayRate: (c.PayRate ?? 0) + 0.25 }) };
    binds[`cmdMinusPayRate${n}`] = { onClick: () => set(i, { PayRate: (c.PayRate ?? 0) - 0.25 }) };
    binds[`cmdPlusBillRate${n}`] = { onClick: () => set(i, { BillRateRegHr: (c.BillRateRegHr ?? 0) + 0.25 }) };
    binds[`cmdMinusBillRate${n}`] = { onClick: () => set(i, { BillRateRegHr: (c.BillRateRegHr ?? 0) - 0.25 }) };
    binds[`cmdClear${n}`] = { onClick: () => setCalc((cc) => cc.map((x, j) => (j === i ? { ...blank(), lists: { states: x.lists?.states ?? [], contract_with: [], wcc: [] } } : x))) };
  });
  if (!perDiem) for (const n of [1, 2, 3]) { binds[`lblSpare1${n}`] = { cap: "" }; binds[`lblWeeklyPerDiem${n}`] = { cap: "" }; }

  const save = async (id: number, body: Record<string, unknown>) => {
    try {
      const r = await api.officeStaffNoteEdit(id, body);
      if (!r.ok) { msg(r.message ?? "", r.title); return; }
      void load();
    } catch (e) { msg(describeError(e)); }
  };
  const addDraft = async () => {   // Form_BeforeUpdate on the new record
    if (!draft.note.trim() && !draft.to) return;
    try {
      const r = await api.officeStaffNoteAdd({ OfficeStaffNote: draft.note ? cleanRich(draft.note) : null, OfficeStaffNoteTo: draft.to || null });
      if (!r.ok) { msg(r.message ?? "", r.title); return; }
      setDraft({ note: "", to: "" }); void load();
    } catch (e) { msg(describeError(e)); }
  };
  const gd = (v: unknown) => axFormat(v, "General Date");
  const toOpts = data.to.map((t) => <option key={t.initials ?? ""} value={t.initials ?? ""}>{t.initials}  {t.name}</option>);
  const sheet = (
    <div className="axf-ds" style={{ height: 300, margin: "0 0 4px 0" }} aria-label="frmOfficeStaffNotes datasheet">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" /><th style={{ width: 431 }}>Note</th><th style={{ width: 60 }}>From</th><th style={{ width: 150 }}>Created At</th>
          <th style={{ width: 70 }}>Completed</th><th style={{ width: 90 }}>Completed By</th><th style={{ width: 150 }}>Completed At</th><th style={{ width: 70 }}>To</th></tr></thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.key}><td className="axf-sel" />
              <td><div contentEditable suppressContentEditableWarning aria-label="Note" dangerouslySetInnerHTML={{ __html: cleanRich(r.OfficeStaffNote ?? "") }}
                       onBlur={(e) => { const h = cleanRich(e.currentTarget.innerHTML); if (h !== cleanRich(r.OfficeStaffNote ?? "")) void save(r.key, { OfficeStaffNote: h || null }); }}
                       style={{ outline: "none", minHeight: 18 }} /></td>
              <td>{r.OfficeStaffNoteUserName ?? ""}</td><td>{gd(r.OfficeStaffNoteTimestamp)}</td>
              <td style={{ textAlign: "center" }}><input type="checkbox" aria-label="Completed" checked={r.OfficeStaffNoteCompleted}
                onChange={(e) => void save(r.key, { OfficeStaffNoteCompleted: e.target.checked })} /></td>
              <td>{r.OfficeStaffNoteCompletedUserName ?? ""}</td><td>{gd(r.OfficeStaffNoteCompletedTimestamp)}</td>
              <td><select aria-label="To" value={r.OfficeStaffNoteTo ?? ""} onChange={(e) => void save(r.key, { OfficeStaffNoteTo: e.target.value || null })}
                          style={{ width: "100%", border: 0, background: "transparent" }}><option value="" />{toOpts}</select></td>
            </tr>))}
          <tr ref={draftRef} onBlur={(e) => { if (!draftRef.current?.contains(e.relatedTarget as Node)) void addDraft(); }}>
            <td className="axf-sel">*</td>
            <td><input aria-label="New Note" value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} style={{ width: "100%", border: 0 }} /></td>
            <td /><td /><td /><td /><td />
            <td><select aria-label="New To" value={draft.to} onChange={(e) => setDraft({ ...draft, to: e.target.value })} style={{ width: "100%", border: 0, background: "transparent" }}>
              <option value="" />{toOpts}</select></td>
          </tr>
        </tbody>
      </table>
      <div className="axf-recnav">Record: {data.rows.length ? 1 : 0} of {data.rows.length}{show !== 3 ? " (Filtered)" : ""}</div>
    </div>
  );
  const hc = hcalc == null ? null : calc[hcalc];
  return (<>
    <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Office Staff Notes"} sections={["FormHeader"]}>{sheet}</AccessWindow>
    {hc && hcalc != null && (
      <HealthInsuranceCalculator calcNum={hcalc + 1} payRate={hc.PayRate} wccRate={hc.WccTracking} wccDesc={hc.wcc} sel={hsel[hcalc]} msg={msg} ask={ask}
        state={hc.lists?.states.find((s) => String(s.id) === hc.state)?.state ?? ""}
        contractWith={hc.lists?.contract_with.find((s) => String(s.id) === hc.cw)?.initials ?? ""}
        onClose={() => setHcalc(null)}
        onTransfer={(h, s) => {   // txtHealthN, the footer, then CalculateMarginN
          const i = hcalc;
          setHsel((x) => x.map((y, j) => (j === i ? s : y)));
          set(i, { Health: h });
        }} />)}
  </>);
}
