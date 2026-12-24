"use client";

/* The Access date picker of This Week's date fields (a text box whose Format is a date format and whose Show Date Picker property is not "Never"):
 * a calendar button appears at the right edge of the field, and clicking it - or the field - opens a small month calendar under the field. The calendar shows the month
 * name and year with previous / next buttons, the weekday letters S M T W T F S, six weeks of days (days of the neighbouring months dimmed), today outlined, the
 * current value highlighted and a "Today" link; clicking the month title switches to a month / year list. Choosing a day writes the date into the field as m/d/yyyy
 * (Short Date) and runs the field's own AfterUpdate (the field's onCommit), then the calendar closes; so does clicking outside it or pressing Esc. Typing a date in the field
 * works as before. Nothing here knows about week-ending Fridays or saving: the field's own handlers decide (txtAssignDate snaps to the Friday of the week; in search-only mode
 * the server refuses writes as before). */
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const DOW = ["S", "M", "T", "W", "T", "F", "S"];
const W = 196;      // the popup is 196 px wide (7 columns of 26 px + 7 px padding each side + border)

export const DATE_FORMATS = /^(short date|long date|medium date|general date)$/i;
/** A text box is a date field when its Format is a date format, or its name says so (bound date columns such as txtContractDate carry no Format). */
export function isDateField(name: string, fmt?: string): boolean {
  return (!!fmt && DATE_FORMATS.test(fmt)) || /Date/.test(name) && !/(Update|Candidate|Timestamp|Time$)/.test(name);
}

/** m/d/yyyy, m/d/yy, yyyy-mm-dd (with an optional time) -> a local Date, else null. */
export function parseDateText(s: string): Date | null {
  const t = (s ?? "").trim();
  let m = t.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4}|\d{2})(?!\d)/);
  if (m) { const y = m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3]); return valid(y, Number(m[1]), Number(m[2])); }
  m = t.match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? valid(Number(m[1]), Number(m[2]), Number(m[3])) : null;
}
function valid(y: number, mo: number, d: number): Date | null {
  const x = new Date(y, mo - 1, d);
  return x.getFullYear() === y && x.getMonth() === mo - 1 && x.getDate() === d ? x : null;
}
export const usText = (d: Date) => `${d.getMonth() + 1}/${d.getDate()}/${d.getFullYear()}`;
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const same = (a: Date | null, b: Date) => !!a && a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

function Calendar({ anchor, value, onPick, onClose, takeFocus }: { anchor: HTMLElement; value: Date | null; onPick: (d: Date) => void; onClose: () => void; takeFocus: boolean }) {
  const today = new Date();
  const start = value ?? today;
  const [view, setView] = useState({ y: start.getFullYear(), m: start.getMonth() });
  const [mode, setMode] = useState<"days" | "months">("days");
  const [focus, setFocus] = useState<Date>(start);
  const [pos, setPos] = useState<{ left: number; top: number }>({ left: 0, top: 0 });
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {   // under the field, left edges aligned; above it when there is no room below, kept inside the window
    const r = anchor.getBoundingClientRect();
    const h = ref.current?.offsetHeight ?? 200;
    const top = r.bottom + h + 4 > window.innerHeight && r.top - h - 2 > 0 ? r.top - h - 2 : r.bottom + 1;
    setPos({ left: Math.max(0, Math.min(r.left, window.innerWidth - W - 2)), top });
  }, [anchor, mode, view]);
  useEffect(() => {
    const off = (e: MouseEvent) => { const t = e.target as Node; if (!ref.current?.contains(t) && !anchor.contains(t)) onClose(); };
    document.addEventListener("mousedown", off);
    return () => document.removeEventListener("mousedown", off);
  }, [anchor, onClose]);
  useEffect(() => { if (takeFocus) ref.current?.focus(); }, [takeFocus]);   // opened with the mouse, the focus stays in the field so typing keeps working (as in Access)

  const go = (dm: number) => setView((v) => { const d = new Date(v.y, v.m + dm, 1); return { y: d.getFullYear(), m: d.getMonth() }; });
  const move = (days: number) => setFocus((f) => { const d = new Date(f.getFullYear(), f.getMonth(), f.getDate() + days); setView({ y: d.getFullYear(), m: d.getMonth() }); return d; });
  const key = (e: React.KeyboardEvent) => {
    const k = e.key;
    if (k === "Escape") { e.preventDefault(); onClose(); }
    else if (k === "Tab") { onClose(); }
    else if (k === "ArrowLeft") { e.preventDefault(); move(-1); }
    else if (k === "ArrowRight") { e.preventDefault(); move(1); }
    else if (k === "ArrowUp") { e.preventDefault(); move(-7); }
    else if (k === "ArrowDown") { e.preventDefault(); move(7); }
    else if (k === "PageUp") { e.preventDefault(); const d = new Date(focus.getFullYear() + (e.ctrlKey ? -1 : 0), focus.getMonth() + (e.ctrlKey ? 0 : -1), 1); setFocus(d); setView({ y: d.getFullYear(), m: d.getMonth() }); }
    else if (k === "PageDown") { e.preventDefault(); const d = new Date(focus.getFullYear() + (e.ctrlKey ? 1 : 0), focus.getMonth() + (e.ctrlKey ? 0 : 1), 1); setFocus(d); setView({ y: d.getFullYear(), m: d.getMonth() }); }
    else if (k === "Enter" || k === " ") { e.preventDefault(); onPick(focus); }
  };

  const first = new Date(view.y, view.m, 1);
  const cells = Array.from({ length: 42 }, (_, i) => new Date(view.y, view.m, 1 - first.getDay() + i));
  const btn: CSSProperties = { border: 0, background: "transparent", cursor: "pointer", font: "inherit", padding: 0 };
  return createPortal(
    <div ref={ref} role="dialog" aria-label="Calendar" data-ax-cal="open" tabIndex={-1} onKeyDown={key}
         style={{ position: "fixed", left: pos.left, top: pos.top, width: W, zIndex: 5000, background: "#fff", border: "1px solid #7a7a7a", boxShadow: "2px 2px 4px rgba(0,0,0,.35)",
                  font: "11px 'Segoe UI', Calibri, Arial, sans-serif", color: "#000", padding: "4px 6px 5px", userSelect: "none", outline: "none" }}>
      <div style={{ display: "flex", alignItems: "center", height: 22, marginBottom: 2 }}>
        <button type="button" data-nav={mode === "days" ? "prev" : "prev-year"} aria-label={mode === "days" ? "Previous month" : "Previous year"} style={{ ...btn, width: 22, fontSize: 12 }}
                onClick={() => (mode === "days" ? go(-1) : setView((v) => ({ ...v, y: v.y - 1 })))}>◄</button>
        <button type="button" data-cal-title="1" aria-label="Choose month and year" style={{ ...btn, flex: 1, textAlign: "center", fontWeight: 600, fontSize: 12 }}
                onClick={() => setMode((x) => (x === "days" ? "months" : "days"))}>{mode === "days" ? `${MONTHS[view.m]} ${view.y}` : String(view.y)}</button>
        <button type="button" data-nav={mode === "days" ? "next" : "next-year"} aria-label={mode === "days" ? "Next month" : "Next year"} style={{ ...btn, width: 22, fontSize: 12 }}
                onClick={() => (mode === "days" ? go(1) : setView((v) => ({ ...v, y: v.y + 1 })))}>►</button>
      </div>
      {mode === "months" ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 2, padding: "4px 0 2px" }}>
          {MONTHS.map((n, i) => (
            <button key={n} type="button" data-month={i + 1} onClick={() => { setView((v) => ({ ...v, m: i })); setFocus((f) => new Date(view.y, i, Math.min(f.getDate(), 28))); setMode("days"); }}
                    style={{ ...btn, height: 34, background: i === view.m ? "#cce4f7" : "transparent", border: i === view.m ? "1px solid #7eb4ea" : "1px solid transparent" }}>{n.slice(0, 3)}</button>
          ))}
        </div>
      ) : (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", borderBottom: "1px solid #c0c0c0", marginBottom: 2 }}>
            {DOW.map((d, i) => <div key={i} style={{ textAlign: "center", color: "#505050", height: 18, lineHeight: "18px" }}>{d}</div>)}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", rowGap: 1 }} role="grid">
            {cells.map((d) => {
              const inMonth = d.getMonth() === view.m, sel = same(value, d), isToday = same(today, d), isFocus = same(focus, d);
              return (
                <button key={iso(d)} type="button" role="gridcell" data-day={iso(d)} data-today={isToday ? "1" : undefined} aria-selected={sel} tabIndex={-1}
                        aria-label={`${MONTHS[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()}`} onClick={() => onPick(d)}
                        style={{ ...btn, height: 22, textAlign: "center", color: inMonth ? "#000" : "#9a9a9a", background: sel ? "#99c9ef" : "transparent",
                                 border: isToday ? "1px solid #e81123" : isFocus ? "1px dotted #404040" : "1px solid transparent" }}>{d.getDate()}</button>
              );
            })}
          </div>
        </>
      )}
      <div style={{ textAlign: "center", marginTop: 3, borderTop: "1px solid #e0e0e0", paddingTop: 3 }}>
        <button type="button" data-cal-today="1" style={{ ...btn, color: "#0563c1", textDecoration: "underline" }} onClick={() => onPick(new Date(today.getFullYear(), today.getMonth(), today.getDate()))}>
          Today: {usText(today)}</button>
      </div>
    </div>, document.body);
}

/** The Access date text box: the field's own input (same props as the plain input it replaces) plus the calendar button and popup. */
export function AxDateInput({ name, title, value, readOnly, onChange, onCommit, onKey, style, tabIndex }: {
  name: string; title?: string; value: string; readOnly?: boolean; tabIndex?: number; onChange: (v: string) => void; onCommit?: () => void; style: CSSProperties;
  /** the control's KeyDown event: return true to cancel the key (Access KeyCode = 0) */
  onKey?: (key: string) => boolean;
}) {
  const [open, setOpen] = useState(false);
  const [viaKey, setViaKey] = useState(false);     // opened with F4 / Alt+Down: the calendar takes the focus for arrow-key navigation
  const [focused, setFocused] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const inp = useRef<HTMLInputElement>(null);
  const latest = useRef({ onChange, onCommit });
  latest.current = { onChange, onCommit };
  const { position, left, top, width, height, ...inner } = style as CSSProperties & Record<string, unknown>;
  const pick = (d: Date) => {
    latest.current.onChange(usText(d));
    setOpen(false);
    setTimeout(() => { latest.current.onCommit?.(); inp.current?.focus(); }, 0);   // the field's AfterUpdate runs with the new text (state is flushed by then)
  };
  return (
    <div ref={wrap} data-ax-date={name} style={{ position, left, top, width, height, boxSizing: "border-box" } as CSSProperties}>
      <input ref={inp} data-ax={name} aria-label={name} title={title} type="text" value={value} readOnly={readOnly} tabIndex={tabIndex} autoComplete="off"
             onChange={(e) => onChange(e.target.value)} onFocus={() => setFocused(true)}
             onClick={() => { if (!readOnly) { setViaKey(false); setOpen(true); } }}
             onBlur={() => { setFocused(false); if (!open) onCommit?.(); }}
             onKeyDown={(e) => {
               // while the calendar is open the keys belong to it (Access: the date picker has the focus, the text box's KeyDown does not run)
               const pickerKey = open && ["Escape", "Enter", "Tab", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key);
               if (!pickerKey && onKey?.(e.key)) { e.preventDefault(); e.stopPropagation(); return; }
               if (e.key === "Enter") { setOpen(false); onCommit?.(); }
               else if (e.key === "Escape") setOpen(false);
               else if (e.key === "F4" || (e.altKey && e.key === "ArrowDown")) { e.preventDefault(); if (!readOnly) { setViaKey(true); setOpen(true); } }
               else if (e.key === "Tab") setOpen(false);
             }}
             style={{ ...inner, position: "static", width: "100%", height: "100%", boxSizing: "border-box", paddingRight: readOnly ? undefined : 20 } as CSSProperties} />
      {!readOnly && (focused || open) && (
        <button type="button" data-ax-cal-icon={name} aria-label={`Open calendar for ${name}`} tabIndex={-1}
                onMouseDown={(e) => e.preventDefault()} onClick={() => { setViaKey(false); setOpen((o) => !o); }}
                style={{ position: "absolute", right: 1, top: 1, bottom: 1, width: 18, border: 0, background: "#f0f0f0", cursor: "pointer", fontSize: 11, lineHeight: 1, padding: 0 }}>▦</button>
      )}
      {open && wrap.current && <Calendar takeFocus={viaKey || !!onKey} anchor={wrap.current} value={parseDateText(value)} onPick={pick} onClose={() => { setOpen(false); inp.current?.focus(); }} />}
    </div>
  );
}
