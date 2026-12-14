"use client";

/* frmEmployeeNotesEdit + its datasheet frmEmployeeNotes, opened from a Notes column (OpenAForm "frmEmployeeNotesEdit",
 * Null, "<calling form>:<EmployeeID>", True). Ported: Form_Load (filter All, review columns hidden, completed reviews
 * shown), fraFilterNoteTypeID (one note type, its toggle red), fraShowReviewColumns, fraShowCompletedReviews, the
 * editable rows and the new-record row (Valid, Note Type change away from Review, GetCustomerAndWeekEnding), Delete
 * (select rows on the gray bar), Request / Schedule / Complete a Review. Review Search opens the Employee module's
 * frmEmployeeReviewSearch, which is outside This Week. */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, axFormat, datasheetColumns } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type Note = Record<string, unknown>;
type Draft = { type_id: string; note: string; customer_id: string; week_ending: string; review_type_id: string; request: string; schedule: string; complete: string };
const REVIEW_COLS = new Set(["EmployeeNoteReviewRequestDate", "EmployeeNoteReviewScheduleDate", "EmployeeNoteReviewCompleteDate"]);
const iso = (v: unknown) => (v ? String(v).slice(0, 10) : "");
const toDraft = (n: Note): Draft => ({ type_id: n.EmployeeNoteTypeID == null ? "" : String(n.EmployeeNoteTypeID), note: String(n.EmployeeNote ?? ""),
  customer_id: n.EmployeeNoteCustomerID == null ? "" : String(n.EmployeeNoteCustomerID), week_ending: iso(n.EmployeeNoteWeekEndingDate),
  review_type_id: n.EmployeeNoteReviewTypeID == null ? "" : String(n.EmployeeNoteReviewTypeID), request: iso(n.EmployeeNoteReviewRequestDate),
  schedule: iso(n.EmployeeNoteReviewScheduleDate), complete: iso(n.EmployeeNoteReviewCompleteDate) });
const EMPTY: Draft = { type_id: "", note: "", customer_id: "", week_ending: "", review_type_id: "", request: "", schedule: "", complete: "" };
const body = (d: Draft) => ({ type_id: d.type_id ? Number(d.type_id) : null, note: d.note || null, customer_id: d.customer_id ? Number(d.customer_id) : null,
  week_ending: d.week_ending || null, review_type_id: d.review_type_id ? Number(d.review_type_id) : null, request: d.request || null,
  schedule: d.schedule || null, complete: d.complete || null });

export default function EmployeeNotesEdit({ employeeId, callingForm, screenCustomerId, screenWeek, onClose, msg, ask }: {
  employeeId: number; callingForm: "frmTrackingEditHolding" | "frmAssignedEmployeeSearchHolding" | "frmEmployeeReviewSearchHolding" | "frmEmployeeReviewSearchHolding_All"; screenCustomerId?: number | null; screenWeek?: string;
  onClose: (edited: boolean) => void; msg: (t: string) => void; ask: (a: { title: string; text: string; onYes: () => void; onNo?: () => void }) => void;
}) {
  const [data, setData] = useState<Awaited<ReturnType<typeof api.employeeNotes>> | null>(null);
  const [filter, setFilter] = useState(callingForm === "frmEmployeeReviewSearchHolding" ? 7 : 1000);   // fraFilterNoteTypeID: Form_Load - the Review Search opens the review notes (type 7), everything else all
  const [showReview, setShowReview] = useState(false);        // fraShowReviewColumns
  const [showDone, setShowDone] = useState(true);             // fraShowCompletedReviews
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [fresh, setFresh] = useState<Draft>(EMPTY);           // the new-record row
  const [sel, setSel] = useState<Set<number>>(new Set());     // SelTop / SelHeight
  const [edited, setEdited] = useState(false);                // mblnEdit
  const [prompt, setPrompt] = useState<{ title: string; kind: "date" | "review"; value: string; onOk: (v: string) => void } | null>(null);

  const load = useCallback(async (done = showDone) => {
    try { const d = await api.employeeNotes(employeeId, done); setData(d); setDrafts({}); } catch (e) { msg(describeError(e)); }
  }, [employeeId, showDone, msg]);
  useEffect(() => { load(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cols = useMemo(() => datasheetColumns(FORMS.frmEmployeeNotes).filter((c) => c.src !== "EmployeeNoteID" && c.src !== "EmployeeID"
    && (showReview || !REVIEW_COLS.has(c.src ?? ""))), [showReview]);
  const rows = useMemo(() => (data?.notes ?? []).filter((n) => filter === 1000 || Number(n.EmployeeNoteTypeID) === filter), [data, filter]);

  const saveRow = async (id: number, d: Draft, confirm = false) => {
    try {
      const r = await api.updateEmployeeNote(id, { ...body(d), confirm_clear_review: confirm });
      if (r.needs_confirm) { ask({ title: r.title ?? "", text: r.prompt ?? "", onYes: () => saveRow(id, d, true), onNo: () => load() }); return; }
      setEdited(true); load();
    } catch (e) { msg(describeError(e)); }
  };
  const saveNew = async () => {
    if (fresh === EMPTY || (!fresh.type_id && !fresh.note)) return;
    try {
      await api.addTrackingEmployeeNote(employeeId, { ...body(fresh), calling_form: callingForm, screen_customer_id: screenCustomerId ?? null, screen_week: screenWeek ?? null });
      setFresh(EMPTY); setEdited(true); load();
    } catch (e) { msg(describeError(e)); }
  };
  const review = (action: "request" | "schedule" | "complete") => {
    const run = (b: { date?: string | null; review_type_id?: number | null }) => api.employeeNoteReview(employeeId, action, b)
      .then((r) => { if (!r.cancelled) { setEdited(true); load(); } }).catch((e) => msg(describeError(e)));
    if (action === "request") { setPrompt({ title: "Select Review Type", kind: "review", value: "", onOk: (v) => run({ review_type_id: v ? Number(v) : null }) }); return; }
    if (action === "schedule") { setPrompt({ title: "Schedule Date for Review", kind: "date", value: "", onOk: (v) => run({ date: v || null }) }); return; }
    const go = () => setPrompt({ title: "Date Review was Completed", kind: "date", value: data?.open_review ? iso(data.open_review) : "", onOk: (v) => run({ date: v || null }) });
    if (!data?.open_review) ask({ title: "Complete a Review?", text: "There are no incomplete scheduled reviews for this employee.  Continue anyway?", onYes: go });
    else go();
  };

  const cell = (c: ReturnType<typeof datasheetColumns>[number], d: Draft, set: (d: Draft) => void, commit: () => void) => {
    const src = c.src ?? "";
    const reviewOn = d.type_id === "7";
    if (src === "EmployeeNoteTypeID")
      return <select aria-label="Note Type" value={d.type_id} onChange={(e) => { const n = { ...d, type_id: e.target.value }; set(n); }} onBlur={commit}>
        <option value="" />{(data?.types ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select>;
    if (src === "EmployeeNoteReviewTypeID")
      return <select aria-label="Review Type" value={d.review_type_id} disabled={!reviewOn} onChange={(e) => set({ ...d, review_type_id: e.target.value })} onBlur={commit}>
        <option value="" />{(data?.review_types ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select>;
    if (src === "EmployeeNoteCustomerID")
      return <select aria-label="Customer" value={d.customer_id} onChange={(e) => set({ ...d, customer_id: e.target.value })} onBlur={commit}>
        <option value="" />{(data?.customers ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select>;
    if (src === "EmployeeNote")
      return <input aria-label="Notes" value={d.note} style={{ width: "100%" }} onChange={(e) => set({ ...d, note: e.target.value })} onBlur={commit}
                    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />;
    const key = ({ EmployeeNoteWeekEndingDate: "week_ending", EmployeeNoteReviewRequestDate: "request", EmployeeNoteReviewScheduleDate: "schedule",
      EmployeeNoteReviewCompleteDate: "complete" } as Record<string, keyof Draft>)[src];
    if (key) return <input type="date" aria-label={c.cap} value={d[key]} onChange={(e) => set({ ...d, [key]: e.target.value })} onBlur={commit} />;
    return null;
  };

  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeeNotes">
      <table className="axf-dstable">
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.n} style={{ minWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {rows.map((n) => {
            const id = Number(n.EmployeeNoteID);
            const d = drafts[id] ?? toDraft(n);
            const set = (x: Draft) => setDrafts((s) => ({ ...s, [id]: x }));
            const commit = () => { const x = drafts[id]; if (x && JSON.stringify(x) !== JSON.stringify(toDraft(n))) saveRow(id, x); };
            return (
              <tr key={id} className={sel.has(id) ? "axf-cur" : undefined} data-note={id}>
                <td className="axf-sel" role="checkbox" aria-checked={sel.has(id)} aria-label={`Select note ${id}`} style={{ cursor: "pointer" }}
                    onClick={() => setSel((s) => { const x = new Set(s); if (x.has(id)) x.delete(id); else x.add(id); return x; })}>{sel.has(id) ? "▶" : ""}</td>
                {cols.map((c) => <td key={c.n}>{cell(c, d, set, commit) ?? axFormat(n[c.src ?? ""], c.fmt)}</td>)}
              </tr>
            );
          })}
          <tr data-note="new">
            <td className="axf-sel">*</td>
            {cols.map((c) => <td key={c.n}>{cell(c, fresh, setFresh, saveNew) ?? ""}</td>)}
          </tr>
        </tbody>
      </table>
      <div className="axf-recnav">Record: {rows.length ? 1 : 0} of {rows.length}{filter !== 1000 ? " (Filtered)" : ""}</div>
    </div>
  );

  const binds: Record<string, Bind | undefined> = {
    lblFullName: { cap: data?.full_name ?? "" },
    ...Object.fromEntries([1, 2, 3, 4, 5, 6, 7, 1000].map((n) => [`tglFilter${n}`, { checked: filter === n, fg: filter === n && n !== 1000 ? "#ff0000" : "#000000",
      cap: n === 1000 ? "All" : data?.types.find((t) => t.id === n)?.name, onClick: () => setFilter(n) } as Bind])),
    sfrEmployeeNotes: { node: grid },
    cmdDelete: { onClick: () => {   // cmdDelete_Click
      if (!rows.length) return;
      if (!sel.size) { msg("Please use your mouse to select some records.  Click on the gray bar(s) to the left of the record(s) that you wish to delete."); return; }
      ask({ title: "Delete?", text: "Are you sure that you want to delete the selected records?", onYes: async () => {
        try { await api.deleteEmployeeNotes(employeeId, [...sel]); setSel(new Set()); setEdited(true); load(); } catch (e) { msg(describeError(e)); }
      } });
    } },
    cmdHelp: { onClick: () => openHelp("Employee Notes") },
    cmdRequestAReview: { onClick: () => review("request") },
    cmdScheduleAReview: { onClick: () => review("schedule") },
    cmdCompleteAReview: { onClick: () => review("complete") },
    cmdReviewSearch: { onClick: () => msg("Review Search opens frmEmployeeReviewSearch, which belongs to the Employee screens rather than This Week.") },
    Toggle28: { checked: showReview, onClick: () => setShowReview(true) }, Toggle29: { checked: !showReview, onClick: () => setShowReview(false) },
    Toggle32: { checked: showDone, onClick: () => { setShowDone(true); load(true); } }, Toggle33: { checked: !showDone, onClick: () => { setShowDone(false); load(false); } },
  };

  return (
    <>
      <AccessWindow form={FORMS.frmEmployeeNotesEdit} binds={binds} onClose={() => onClose(edited)} title="Employee Notes" />
      {prompt && (
        <div className="axs-overlay" style={{ zIndex: 1950 }}>
          <div className="axs-dialog" role="dialog" aria-label={prompt.title}>
            <div className="axs-dialogtitle">{prompt.title}</div>
            <div className="axs-dialogbody">
              {prompt.kind === "date"
                ? <input type="date" aria-label={prompt.title} value={prompt.value} onChange={(e) => setPrompt({ ...prompt, value: e.target.value })} />
                : <select aria-label="Review Type" value={prompt.value} onChange={(e) => setPrompt({ ...prompt, value: e.target.value })}>
                    <option value="" />{(data?.review_types ?? []).filter((t) => t.active !== false).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select>}
            </div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={() => { const p = prompt; setPrompt(null); if (p.value) p.onOk(p.value); }}>OK</button>
              <button type="button" className="axs-btn" onClick={() => setPrompt(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
