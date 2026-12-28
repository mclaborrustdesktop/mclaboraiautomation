"use client";

/* Access secondary forms (frmHistoryUpdate, frmEndAssignment, the search forms ...) drawn from their
 * SaveAsText geometry (access-forms.ts), and datasheet subforms drawn with their original column order,
 * widths and captions. Behavior is bound by Access control name, like AccessHeader. */
import { useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import type { FCtl, FForm } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { AxDateInput, isDateField } from "./AxDatePicker";

const ALIGN: Record<string, CSSProperties["textAlign"]> = { "1": "left", "2": "center", "3": "right" };
const FONT = "Calibri, Carlito, 'Segoe UI', Arial, sans-serif";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

function asDate(v: unknown): Date | null {
  if (v instanceof Date) return v;
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}/.test(v)) {
    const d = new Date(v.length === 10 ? `${v}T00:00:00` : v.replace(" ", "T"));
    return isNaN(d.getTime()) ? null : d;
  }
  return null;
}

/** VBA Format(date, picture) for the d / m / y / h / n / s / AM-PM pictures. */
function fmtDate(d: Date, pic: string): string {
  const ampm = /AM\/PM|A\/P/i.test(pic);
  let out = "";
  let i = 0;
  let prevHour = false;
  while (i < pic.length) {
    const ch = pic[i];
    if (ch === '"') { const j = pic.indexOf('"', i + 1); out += pic.slice(i + 1, j); i = j + 1; continue; }
    if (ch === "\\") { out += pic[i + 1] ?? ""; i += 2; continue; }
    const tok = ["AM/PM", "am/pm", "A/P", "a/p"].find((t) => pic.startsWith(t, i));
    if (tok) {
      const pm = d.getHours() >= 12;
      out += tok === "AM/PM" ? (pm ? "PM" : "AM") : tok === "am/pm" ? (pm ? "pm" : "am") : tok === "A/P" ? (pm ? "P" : "A") : (pm ? "p" : "a");
      i += tok.length;
      continue;
    }
    let j = i;
    while (j < pic.length && pic[j].toLowerCase() === ch.toLowerCase()) j++;
    const n = j - i;
    const low = ch.toLowerCase();
    const h = ampm ? (d.getHours() % 12 || 12) : d.getHours();
    const two = (x: number) => String(x).padStart(2, "0");
    if (low === "d") out += [String(d.getDate()), two(d.getDate()), WEEKDAYS[d.getDay()].slice(0, 3), WEEKDAYS[d.getDay()]][Math.min(n, 4) - 1];
    else if (low === "m" && prevHour && n <= 2) out += n === 1 ? String(d.getMinutes()) : two(d.getMinutes());
    else if (low === "m") out += [String(d.getMonth() + 1), two(d.getMonth() + 1), MONTHS[d.getMonth()].slice(0, 3), MONTHS[d.getMonth()]][Math.min(n, 4) - 1];
    else if (low === "y") out += n <= 2 ? two(d.getFullYear() % 100) : String(d.getFullYear());
    else if (low === "h") out += n === 1 ? String(h) : two(h);
    else if (low === "n") out += n === 1 ? String(d.getMinutes()) : two(d.getMinutes());
    else if (low === "s") out += n === 1 ? String(d.getSeconds()) : two(d.getSeconds());
    else out += pic.slice(i, j);
    prevHour = low === "h";
    i = j;
  }
  return out;
}

/** Round half away from zero, like VBA Format. */
function halfUp(n: number, places: number): string {
  const f = 10 ** places;
  return ((Math.sign(n) * Math.round(Math.abs(n) * f + 1e-9)) / f).toFixed(places);
}

/** VBA Format(value, format) / a control's Format + DecimalPlaces, for the formats the This Week forms use. */
export function axFormat(v: unknown, fmt?: string, dp?: string): string {
  if (v === null || v === undefined || v === "") return "";
  const f = (fmt ?? "").toLowerCase();
  const places = dp !== undefined && dp !== "255" ? Number(dp) : undefined;
  const d = asDate(v);
  if (d) {
    if (f === "short date") return fmtDate(d, "m/d/yyyy");
    if (f === "long date") return fmtDate(d, "dddd, mmmm d, yyyy");
    if (f === "medium date") return fmtDate(d, "dd-mmm-yy");
    if (f === "short time") return fmtDate(d, "hh:nn");
    if (f === "medium time") return fmtDate(d, "h:nn AM/PM");
    if (f === "long time") return fmtDate(d, "h:nn:ss AM/PM");
    if (f && f !== "general date") return fmtDate(d, fmt as string);
    const midnight = !d.getHours() && !d.getMinutes() && !d.getSeconds();
    return fmtDate(d, "m/d/yyyy") + (midnight ? "" : " " + fmtDate(d, "h:nn:ss AM/PM"));   // General Date
  }
  if (typeof v === "boolean") return f === "true/false" ? (v ? "True" : "False") : f === "on/off" ? (v ? "On" : "Off") : (v ? "Yes" : "No");
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" && !isNaN(Number(v)) && f ? Number(v) : null;
  if (n !== null) {
    const p = places ?? 2;
    const money = (x: number) => {
      const r = Number(halfUp(Math.abs(x), p));
      const s = r.toLocaleString("en-US", { minimumFractionDigits: p, maximumFractionDigits: p });
      return x < 0 && r !== 0 ? `($${s})` : `$${s}`;
    };
    if (f === "currency" || f.startsWith("$#,##0.00")) return money(n);
    if (f === "fixed") return halfUp(n, p);
    if (f === "standard") return Number(halfUp(n, p)).toLocaleString("en-US", { minimumFractionDigits: p, maximumFractionDigits: p });
    if (f === "percent") return `${halfUp(n * 100, p)}%`;
    if (f === "yes/no") return n !== 0 ? "Yes" : "No";
    // Access shows a Double with at most 15 significant digits (39.49, never 39.489999999999995) - round 72
    if (f === "general number" || f === "") return places !== undefined ? halfUp(n, places) : String(Number(n.toPrecision(15)));
  }
  return String(v);
}

function ctlStyle(c: FCtl, f: FForm, b?: Bind): CSSProperties {
  const d = f.defaults[c.t] ?? {};
  return {
    position: "absolute", left: c.x, top: c.y, width: c.w, height: c.h, boxSizing: "border-box",
    fontFamily: FONT, fontSize: `${c.fs ?? d.fs ?? "11"}pt`, fontWeight: b?.fw ?? (c.fw ? Number(c.fw) : 400),
    color: b?.fg ?? c.fg ?? d.fg ?? "#000",
  };
}

/* A combo whose list has several columns (ColumnWidths / ListWidth), as in AccessHeader: the <select> stays the value holder,
 * a mouse press opens the Access-style column list. */
function FormColumnCombo({ c, b, st, title }: { c: FCtl; b: Bind; st: CSSProperties; title?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const lc = b.listCols!;
  useEffect(() => {
    if (!open) return;
    const off = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", off);
    return () => document.removeEventListener("mousedown", off);
  }, [open]);
  return (
    <div ref={ref} style={{ position: st.position, left: st.left, top: st.top, width: st.width, height: st.height }}>
      <select data-ax={c.n} aria-label={c.n} title={title} value={b.selected ?? ""} disabled={b.disabled} onChange={(e) => b.onSelect?.(e.target.value)}
              onMouseDown={(e) => { if (b.disabled) return; e.preventDefault(); (e.target as HTMLSelectElement).focus(); setOpen((o) => !o); }}
              style={{ ...st, position: "absolute", left: 0, top: 0, background: "#fff", border: "1px solid #c0c0c0" }}>
        {(b.options ?? [{ value: "", label: "" }]).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
      {open && (
        <div role="listbox" aria-label={`${c.n} list`} style={{ position: "absolute", left: 0, top: st.height, width: lc.listWidth, maxHeight: 17 * 16 + 2, overflowY: "auto",
                                                              background: "#fff", border: "1px solid #646464", zIndex: 1500, boxShadow: "2px 2px 3px rgba(0,0,0,.25)",
                                                              fontFamily: st.fontFamily, fontSize: st.fontSize }}>
          {lc.rows.map((r) => (
            <div key={r.value} role="option" aria-selected={r.value === b.selected} data-value={r.value}
                 onMouseDown={(e) => { e.preventDefault(); setOpen(false); if (r.value !== b.selected) b.onSelect?.(r.value); }}
                 style={{ display: "flex", height: 17, lineHeight: "17px", cursor: "default", whiteSpace: "nowrap",
                          background: r.value === b.selected ? "#0078d7" : undefined, color: r.value === b.selected ? "#fff" : undefined }}>
              {lc.widths.map((w, i) => w > 0 && <span key={i} style={{ width: w, minWidth: w, overflow: "hidden", padding: "0 3px", boxSizing: "border-box" }}>{r.cells[i] ?? ""}</span>)}
            </div>))}
        </div>)}
    </div>
  );
}

/** A control is hidden when it, or ANY ancestor (an option button's label inside an option group), is hidden: Access hides the whole frame with its children. */
function hiddenWithParents(all: { n: string; parent?: string }[], hidden: Set<string>, c: { n: string; parent?: string }): boolean {
  const byName = new Map(all.map((x) => [x.n, x]));
  for (let p: { n: string; parent?: string } | undefined = c, d = 0; p && d < 6; p = p.parent ? byName.get(p.parent) : undefined, d++) if (hidden.has(p.n)) return true;
  return false;
}

export function AccessFormBody({ form, binds, sections }: { form: FForm; binds: Record<string, Bind | undefined>; sections?: string[] }) {
  const secs = form.sections.filter((s) => s.visible && s.h > 0 && (!sections || sections.includes(s.kind)));
  return (
    <div style={{ width: form.width, fontFamily: FONT }}>
      {secs.map((s, i) => {
        // Visible = False in design unless the page shows it (Me.ctl.Visible = True), or hidden by the page
        const hidden = new Set(s.controls.filter((c) => (c.hid && !binds[c.n]?.shown) || binds[c.n]?.hidden).map((c) => c.n));
        return (
          <div key={i} style={{ position: "relative", height: s.h, background: s.back ?? "#ffffff" }}>
            {s.controls.map((c) => hiddenWithParents(s.controls, hidden, c) ? null : <FormCtl key={c.n} c={c} f={form} b={binds[c.n]} />)}
          </div>
        );
      })}
    </div>
  );
}

function FormCtl({ c, f, b }: { c: FCtl; f: FForm; b?: Bind }) {
  const st = ctlStyle(c, f, b);
  const title = b?.title;
  if (b?.node !== undefined && c.t !== "CommandButton") return <div data-ax={c.n} style={{ ...st }} title={title}>{b.node}</div>;
  switch (c.t) {
    case "Label":
      return (
        <div data-ax={c.n} title={title} onClick={b?.onClick} role={b?.onClick ? "button" : undefined} style={{ ...st, textAlign: ALIGN[c.ta ?? "1"], whiteSpace: "pre-line", lineHeight: 1.1, cursor: b?.onClick ? "pointer" : undefined,
          display: "flex", alignItems: "center", justifyContent: c.ta === "2" ? "center" : c.ta === "3" ? "flex-end" : "flex-start",
          background: c.bs === "1" && c.bg ? c.bg : "transparent", overflow: "hidden" }}>{b?.cap ?? c.cap}</div>
      );
    case "CommandButton":
    case "ToggleButton":
      return (
        <button type="button" data-ax={c.n} className="axh-btn" title={title} disabled={b?.disabled} onClick={b?.onClick}
                aria-pressed={c.t === "ToggleButton" ? !!b?.checked : undefined}
                style={{ ...st, whiteSpace: "pre-line", lineHeight: 1.05, background: b?.checked ? "#c8c8c8" : undefined }}>
          {b?.node ?? b?.cap ?? c.cap}
        </button>
      );
    case "TextBox": {
      const sunk: CSSProperties = { border: "1px solid", borderColor: "#a0a0a0 #ffffff #ffffff #a0a0a0", padding: "0 3px",
        background: b?.bg ?? (c.bs === "0" ? "transparent" : c.bg ?? "#ffffff"), textAlign: ALIGN[c.ta ?? ""] };
      if (b?.node) return <div data-ax={c.n} title={title} style={{ ...st, ...sunk, padding: 0 }}>{b.node}</div>;   // e.g. a rich text box
      if (b?.input) {
        const inp = b.input;
        if (inp.type !== "date" && isDateField(c.n, c.fmt))   // Access's date picker (Show Date Picker = For dates)
          return <AxDateInput name={c.n} title={title} value={inp.value} readOnly={c.locked && !inp.onChange} onChange={inp.onChange} onCommit={inp.onCommit}
                              style={{ ...st, ...sunk, background: "#fff" }} />;
        return <input data-ax={c.n} aria-label={c.n} title={title} type={inp.type ?? "text"} value={inp.value}
                      readOnly={c.locked && !b.input.onChange} onChange={(e) => inp.onChange(e.target.value)} onBlur={inp.onCommit}
                      onKeyDown={(e) => { if (e.key === "Enter") inp.onCommit?.(); }} style={{ ...st, ...sunk, background: "#fff" }} />;
      }
      return (
        <div data-ax={c.n} title={title} onClick={b?.onClick} style={{ ...st, ...sunk, display: "flex", alignItems: "center",
          justifyContent: c.ta === "3" ? "flex-end" : c.ta === "2" ? "center" : "flex-start", whiteSpace: "nowrap", overflow: "hidden" }}>
          {b?.value === undefined || b?.value === null ? "" : axFormat(b.value, c.fmt)}
        </div>
      );
    }
    case "ComboBox":
    case "ListBox":
      if (b?.listCols && c.t === "ComboBox") return <FormColumnCombo c={c} b={b} st={st} title={title} />;
      return (
        <select data-ax={c.n} aria-label={c.n} title={title} value={b?.selected ?? ""} disabled={b?.disabled}
                onChange={(e) => b?.onSelect?.(e.target.value)} size={c.t === "ListBox" ? 6 : undefined}
                style={{ ...st, background: "#fff", border: "1px solid #c0c0c0" }}>
          {(b?.options ?? [{ value: "", label: "" }]).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      );
    case "CheckBox":
    case "OptionButton":
      return <input data-ax={c.n} aria-label={title ?? c.n} title={title} type={c.t === "CheckBox" ? "checkbox" : "radio"}
                    checked={!!b?.checked} disabled={b?.disabled} onChange={(e) => b?.onCheck?.(e.target.checked)} style={{ ...st, margin: 0 }} />;
    case "Rectangle":
      // an Access rectangle is drawn but never takes the mouse (the controls under or over it stay clickable)
      return <div data-ax={c.n} style={{ ...st, pointerEvents: "none", border: `1px solid ${c.bc ?? "#a6a6a6"}`, background: c.bs === "0" ? "transparent" : c.bg ?? "transparent" }} />;
    case "Line":
      return <div data-ax={c.n} style={{ ...st, height: 0, borderTop: "1px solid #a6a6a6" }} />;
    case "OptionGroup":
      return <div data-ax={c.n} style={{ ...st, pointerEvents: "none", border: "1px solid #a6a6a6" }} />;
    case "Subform":
      return <div data-ax={c.n} title={title} style={{ ...st, border: "1px solid #c0c0c0", background: "#fff" }} />;
    default:
      return null;
  }
}

/** A Continuous Forms view (DefaultView 0): the form header once, the Detail section once per record (each record
 *  bound by rowBinds), the form footer once. */
export function AccessContinuous<R>({ form, binds, rows, rowBinds, rowKey, empty }: {
  form: FForm; binds: Record<string, Bind | undefined>; rows: R[]; rowBinds: (r: R, i: number) => Record<string, Bind | undefined>;
  rowKey: (r: R, i: number) => string; empty?: ReactNode;
}) {
  const sec = (kind: string) => form.sections.find((s) => s.kind === kind && s.visible && s.h > 0);
  const draw = (s: NonNullable<ReturnType<typeof sec>>, b: Record<string, Bind | undefined>, key?: string, attrs?: Record<string, string>) => {
    const hidden = new Set(s.controls.filter((c) => (c.hid && !b[c.n]?.shown) || b[c.n]?.hidden).map((c) => c.n));
    return (
      <div key={key} {...attrs} style={{ position: "relative", height: s.h, background: s.back ?? "#ffffff" }}>
        {s.controls.map((c) => hiddenWithParents(s.controls, hidden, c) ? null : <FormCtl key={c.n} c={c} f={form} b={b[c.n]} />)}
      </div>
    );
  };
  const head = sec("FormHeader"), det = sec("Section"), foot = sec("FormFooter");
  return (
    <div style={{ width: form.width, fontFamily: FONT }}>
      {head && draw(head, binds)}
      {det && rows.map((r, i) => draw(det, { ...binds, ...rowBinds(r, i) }, rowKey(r, i), { "data-record": rowKey(r, i) }))}
      {det && rows.length === 0 && empty}
      {foot && draw(foot, binds)}
    </div>
  );
}

/** An Access pop-up window around a form: the form's Caption in the title bar, the form body below. */
export function AccessWindow({ form, binds, onClose, title, sections, children, fixedSize }: {
  form: FForm; binds: Record<string, Bind | undefined>; onClose: () => void; title?: string; sections?: string[]; children?: ReactNode;
  /** Round 66: keep the form's own size (an Access pop-up is not shrunk by the Access window): when the browser window is smaller the overlay scrolls instead of squeezing the form */
  fixedSize?: boolean;
}) {
  return (
    <div className="axs-overlay" onClick={onClose} style={fixedSize ? { overflow: "auto", alignItems: "flex-start" } : undefined}>
      <div className="axf-window" role="dialog" aria-label={title ?? form.caption ?? form.name} onClick={(e) => e.stopPropagation()}
           style={fixedSize ? { maxWidth: "none", maxHeight: "none", flex: "none", margin: "auto" } : undefined}>
        <div className="axf-titlebar"><span>{title ?? form.caption ?? form.name}</span>
          <button type="button" aria-label="Close" className="axf-x" onClick={onClose}>✕</button></div>
        <div className="axf-scroll"><AccessFormBody form={form} binds={binds} sections={sections} />{children}</div>
      </div>
    </div>
  );
}

/** A datasheet column's state as tblDatasheetColumnInfo stores it (width in twips, -1 = default). */
export type ViewCol = { column: string; order: number; width: number; hidden: boolean; label: string | null };

/** The datasheet's design state: every detail control with its ColumnOrder, ColumnWidth and ColumnHidden
 *  (Visible = No also hides a datasheet column). */
export function designLayout(form: FForm): ViewCol[] {
  const det = form.sections.find((s) => s.kind === "Section");
  if (!det) return [];
  return det.controls.filter((c) => ["TextBox", "ComboBox", "CheckBox"].includes(c.t))
    .map((c, i) => ({ column: c.n, order: c.co !== undefined ? Number(c.co) : 1000 + i, width: c.cw !== undefined ? Number(c.cw) : -1,
                      hidden: !!c.ch || !!c.hid, label: null }))
    .sort((a, b) => a.order - b.order).map((c, i) => ({ ...c, order: i + 1 }));
}

/** basDatasheetColumnInfo.RestoreDatasheetColumnInfo: for each saved row in COrder order, that control's ColumnOrder,
 *  ColumnWidth and ColumnHidden are set ON TOP OF the datasheet's current state - a view that lists only some columns
 *  leaves the others as they were. Setting ColumnOrder moves the column to that position and shifts the rest. */
export function applySavedView(current: ViewCol[], saved: ViewCol[]): ViewCol[] {
  const list = [...current].sort((a, b) => a.order - b.order);
  for (const s of [...saved].sort((a, b) => a.order - b.order)) {
    const i = list.findIndex((c) => c.column === s.column);
    if (i < 0) continue;                       // a control the form no longer has (Access marks the row ToRemove)
    const [col] = list.splice(i, 1);
    const at = Math.max(0, Math.min(list.length, s.order - 1));
    list.splice(at, 0, { ...col, width: s.width, hidden: s.hidden, label: s.label ?? col.label });
  }
  return list.map((c, k) => ({ ...c, order: k + 1 }));
}

export type DsCol = { n: string; src?: string; cap: string; w: number; fmt?: string; t: string };

/** The datasheet columns of a subform: detail controls in ColumnOrder, ColumnWidth, the attached label's caption. */
export function datasheetColumns(form: FForm): DsCol[] {
  const det = form.sections.find((s) => s.kind === "Section");
  if (!det) return [];
  const labels = new Map(det.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
  return det.controls
    .filter((c) => ["TextBox", "ComboBox", "CheckBox"].includes(c.t) && !c.ch && !c.hid)
    .sort((a, b) => Number(a.co ?? 999) - Number(b.co ?? 999))
    .map((c) => ({ n: c.n, src: c.src, cap: labels.get(c.n) ?? c.src ?? c.n, w: c.cw && Number(c.cw) > 0 ? Math.round(Number(c.cw) / 15) : c.w, fmt: c.fmt, t: c.t }));
}

export function Datasheet({ form, rows, height, onRow, selectedKey, rowKey, cell, selectorClick, marked, accessWidths }: {
  form: FForm; rows: Record<string, unknown>[]; height?: number; onRow?: (r: Record<string, unknown>) => void;
  /** round 71: keep every column at its ColumnWidth (an Access datasheet never stretches its columns to the frame) */
  accessWidths?: boolean;
  selectedKey?: unknown; rowKey?: string; cell?: (col: DsCol, r: Record<string, unknown>) => ReactNode | undefined;
  /** the gray record-selector bar: select records (SelTop / SelHeight) */
  selectorClick?: (r: Record<string, unknown>) => void; marked?: Set<number>;
}) {
  const cols = datasheetColumns(form);
  return (
    <div className="axf-ds" style={{ height: height ?? "100%" }}>
      <table className="axf-dstable" style={accessWidths ? { width: 18 + cols.reduce((a, c) => a + c.w, 0), alignSelf: "flex-start" } : undefined}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.n} style={{ width: c.w, minWidth: c.w, ...(accessWidths ? { maxWidth: c.w, boxSizing: "border-box" } : {}) }}>{c.cap}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={rowKey ? String(r[rowKey]) : i} onClick={() => onRow?.(r)}
                className={(marked && rowKey && marked.has(Number(r[rowKey]))) || (selectedKey !== undefined && rowKey && r[rowKey] === selectedKey) ? "axf-cur" : undefined}>
              <td className="axf-sel" role={selectorClick ? "checkbox" : undefined} aria-label={selectorClick && rowKey ? `Select record ${String(r[rowKey])}` : undefined}
                  aria-checked={selectorClick && rowKey ? !!marked?.has(Number(r[rowKey])) : undefined}
                  style={selectorClick ? { cursor: "pointer" } : undefined}
                  onClick={(e) => { if (selectorClick) { e.stopPropagation(); selectorClick(r); } }}>
                {selectedKey !== undefined && rowKey && r[rowKey] === selectedKey ? "▶" : ""}</td>
              {cols.map((c) => {
                const custom = cell?.(c, r);
                if (custom !== undefined) return <td key={c.n}>{custom}</td>;
                const v = c.src ? r[c.src] : undefined;
                if (c.t === "CheckBox") return <td key={c.n} style={{ textAlign: "center" }}>{v ? "☑" : "☐"}</td>;
                const txt = axFormat(v, c.fmt);
                return <td key={c.n} style={{ textAlign: typeof v === "number" ? "right" : undefined }}>{txt}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {rows.length ? 1 : 0} of {rows.length}</div>
    </div>
  );
}
