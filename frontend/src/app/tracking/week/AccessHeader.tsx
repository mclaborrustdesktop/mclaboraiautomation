"use client";

/* The frmTrackingEdit FormHeader drawn at the original Access geometry: every control sits at its
 * SaveAsText Left/Top/Width/Height (access-layout.ts), with the original captions, colors, fonts
 * and special effects. Behavior is attached per Access control name through `binds`; the tab
 * control shows only the controls of the active page, like Access. */
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { AxCtl, HEADER_CTLS, HEADER_H, HEADER_W } from "./access-layout";
import { AxDateInput, isDateField } from "./AxDatePicker";

export type Bind = {
  onClick?: () => void;
  onDoubleClick?: () => void;
  title?: string;
  hidden?: boolean;
  shown?: boolean;
  disabled?: boolean;
  fg?: string;
  bg?: string;
  fw?: number;
  cap?: string;
  /** text box display value */
  value?: string | number | null;
  /** editable text box (onKey: the control's KeyDown event - return true to cancel the key, like KeyCode = 0) */
  input?: { value: string; onChange: (v: string) => void; type?: string; onCommit?: () => void; onKey?: (key: string) => boolean };
  /** a Line's BorderWidth in px (Access 2 pt = 3 px) */
  bw?: number;
  /** combo box */
  options?: { value: string; label: string }[];
  selected?: string;
  onSelect?: (v: string) => void;
  /** a multi-column list (ColumnWidths in px, ListWidth in px): the drop-down shows these columns like Access */
  listCols?: { widths: number[]; listWidth: number; rows: { value: string; cells: string[] }[] };
  /** check box / toggle */
  checked?: boolean;
  onCheck?: (v: boolean) => void;
  /** a subform or any control drawn entirely by the page */
  node?: ReactNode;
  /** a highlighted swatch (the current color flag) */
  current?: boolean;
};

export type Binds = Record<string, Bind | undefined>;

const PAGES: { name: string; cap: string }[] = [
  { name: "pagJobInfo", cap: "Job Info" }, { name: "pagCoContacts", cap: "Co Contacts" },
  { name: "pagEmployees", cap: "Employees" }, { name: "pagSalesmen", cap: "Salesmen" },
  { name: "pagBillRates", cap: "Bill Rates" }, { name: "pagSAdmin", cap: "S Admin" },
  { name: "pagAdmin", cap: "Admin" }, { name: "pagSchedule", cap: "Schedule/Timesheet" },
  { name: "pagVerifyHours", cap: "Verify Hours" }, { name: "pagInvoice", cap: "Invoice" },
  { name: "pagSeamus", cap: "Seamus" }, { name: "pagEstimatedInvoice", cap: "Estimated Invoice" },
  { name: "pagReferralAgencies", cap: "Referral Agencies" },
];

/* Round 66: the Access TabIndex order of the form-level controls of frmTrackingEdit (read from the open form: Application.Screen / TabIndex, 42 positions). Controls that are drawn
 * as a plain box (labels, read-only text) have no tab stop in the browser; sfr* / fra* / tabMain hold their own controls. The first control in the list gets tabIndex 1 ... */
const ACCESS_TAB_ORDER: string[] = [
  "txtAssignDate", "cboCustomerSelectDropDown", "cboProjectSelectDropDown", "cmdAssignedCustomer", "cmdResetCustomerSelectDropDown", "cmdAssignedJob", "fraViewName", "tabMain",
  "cmdRefresh", "cmdRefreshJob", "cmdRefreshEmployee", "cmdDelete", "cmdCustomerMenu", "cmdNewAssignment", "cmdEndAssignment", "cmdTransferEmployee", "cmdOnSite",
  "sfrTrackingEdit_Calculations", "sfrTrackingEditCustomerWeeksB", "cmdHLinkTimesheetBrowse", "cmdJobAppProblems", "cmdCustomerID", "cmdPrevCustomerID", "cmdNextCustomerID",
  "cmdOfficeStaffNotes", "cmdNewJobApp", "cmdWCCPayrollSalesReportByCustomer", "cmdHistoryUpdate", "cmdContractReport", "cboSearch", "cboAdmin", "cboReports", "cboJobApplication",
  "cmdTSheetsHL", "cmdViewInvoiceTracking", "cmdCellNumberSearch", "cmdHrsAutoText", "cmdPayrollChange", "cmdTSHistory", "sfrTrackingEditMargin", "cmdEmplQuickSearch", "cmdClearHL", "cboReports2",
];
const TAB_INDEX: Record<string, number> = Object.fromEntries(ACCESS_TAB_ORDER.map((n, i) => [n, i + 1]));

const ALIGN: Record<string, CSSProperties["textAlign"]> = { "1": "left", "2": "center", "3": "right" };
const JUSTIFY: Record<string, CSSProperties["justifyContent"]> = { "1": "flex-start", "2": "center", "3": "flex-end" };

/* A combo whose drop-down list has several columns (ColumnWidths / ListWidth, ListRows 16). The <select> stays the
 * value holder (keyboard and select_option work as before); a mouse press opens the Access-style column list instead of
 * the browser's own single-column list. */
function ColumnCombo({ c, b, st, title }: { c: AxCtl; b: Bind; st: CSSProperties; title?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const lc = b.listCols!;
  useEffect(() => {
    if (!open) return;
    const off = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", off);
    return () => document.removeEventListener("mousedown", off);
  }, [open]);
  const rowH = 17;
  return (
    <div ref={ref} style={{ position: st.position, left: st.left, top: st.top, width: st.width, height: st.height }}>
      <select data-ax={c.n} title={title} aria-label={c.n} value={b.selected ?? ""} disabled={b.disabled} tabIndex={TAB_INDEX[c.n]}
              onChange={(e) => b.onSelect?.(e.target.value)}
              onMouseDown={(e) => { if (b.disabled) return; e.preventDefault(); (e.target as HTMLSelectElement).focus(); setOpen((o) => !o); }}
              style={{ ...st, position: "absolute", left: 0, top: 0, background: c.bg ?? "#ffffff", border: "1px solid #c0c0c0", padding: "0 2px" }}>
        {(b.options ?? [{ value: "", label: "" }]).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
      {open && (
        <div role="listbox" aria-label={`${c.n} list`} className="axh-collist"
             style={{ position: "absolute", left: 0, top: st.height, width: lc.listWidth, maxHeight: rowH * 16 + 2, overflowY: "auto",
                      background: "#ffffff", border: "1px solid #646464", zIndex: 1500, boxShadow: "2px 2px 3px rgba(0,0,0,.25)",
                      fontFamily: st.fontFamily, fontSize: st.fontSize }}>
          {lc.rows.map((r) => (
            <div key={r.value} role="option" aria-selected={r.value === b.selected} data-value={r.value}
                 onMouseDown={(e) => { e.preventDefault(); setOpen(false); if (r.value !== b.selected) b.onSelect?.(r.value); }}
                 style={{ display: "flex", height: rowH, lineHeight: `${rowH}px`, cursor: "default", whiteSpace: "nowrap",
                          background: r.value === b.selected ? "#0078d7" : undefined, color: r.value === b.selected ? "#ffffff" : undefined }}>
              {lc.widths.map((w, i) => w > 0 && (
                <span key={i} style={{ width: w, minWidth: w, overflow: "hidden", padding: "0 3px", boxSizing: "border-box" }}>{r.cells[i] ?? ""}</span>))}
            </div>))}
        </div>)}
    </div>
  );
}

function box(c: AxCtl): CSSProperties {
  return { position: "absolute", left: c.x, top: c.y, width: c.w, height: c.h, boxSizing: "border-box" };
}

function font(c: AxCtl, b?: Bind): CSSProperties {
  return {
    fontFamily: "Calibri, Carlito, 'Segoe UI', Arial, sans-serif",
    fontSize: `${c.fs ?? 11}pt`,
    fontWeight: b?.fw ?? c.fw ?? 400,
    color: b?.fg ?? c.fg ?? "#000000",
    textDecoration: c.u ? "underline" : undefined,
  };
}

const SUNKEN: CSSProperties = { border: "1px solid", borderColor: "#a0a0a0 #ffffff #ffffff #a0a0a0", boxShadow: "inset 1px 1px 0 #d4d0c8" };

export function AccessHeader({ binds, page, onPage, headerBg }: {
  binds: Binds; page: string; onPage: (p: string) => void; headerBg: string;
}) {
  const render = (c: AxCtl) => {
    const b = binds[c.n];
    if ((c.hid && !b?.shown) || b?.hidden) return null;   // shown: VBA sets .Visible = True on a design-hidden control
    if (c.pg && c.pg !== page) return null;
    const st = box(c);
    const title = b?.title;
    if (b?.node !== undefined && c.t !== "CommandButton") {
      // Round 66: a combo drawn by the page (cboViewName, cboAdditionalNotes, cboAdditionalNotesSchedule) is Calibri 11 pt on white like the Access combo, not the browser default (Arial 9 pt, transparent)
      return <div key={c.n} data-ax={c.n} style={c.t === "ComboBox" ? { ...st, ...font(c, b), background: c.bg ?? "#ffffff" } : st} title={title}>{b.node}</div>;
    }
    switch (c.t) {
      case "Rectangle": {
        const bg = b?.bg ?? (c.bs === 0 ? "transparent" : c.bg ?? "#ffffff");
        const swatch = !!b?.onClick;
        return (
          <div key={c.n} data-ax={c.n} title={title} onClick={b?.onClick} role={swatch ? "button" : undefined}
               aria-label={swatch ? title : undefined}
               style={{ ...st, background: bg, border: `1px solid ${c.bc ?? "#a6a6a6"}`, cursor: swatch ? "pointer" : undefined,
                        outline: b?.current ? "2px solid #000" : undefined, outlineOffset: b?.current ? -3 : undefined }} />
        );
      }
      case "Line": {
        const bw = b?.bw ?? 1;   // Access centres a thick line on its position
        return <div key={c.n} data-ax={c.n} style={{ ...st, height: 0, marginTop: -Math.floor(bw / 2), borderTop: `${bw}px solid ${b?.fg ?? "#a6a6a6"}` }} />;
      }
      case "Label": {
        const nav = c.y < 44;
        return (
          <div key={c.n} data-ax={c.n} title={title} onClick={b?.onClick}
               style={{ ...st, ...font(c, b), display: "flex", alignItems: c.h > 30 ? "flex-start" : "center",
                        justifyContent: JUSTIFY[c.ta ?? "1"] ?? "flex-start", textAlign: ALIGN[c.ta ?? "1"],
                        background: b?.bg ?? (c.bg ?? "transparent"), whiteSpace: "pre-line", lineHeight: 1.05,
                        border: nav ? "1px solid #404040" : undefined, padding: nav ? 0 : "0 2px",
                        cursor: b?.onClick ? "pointer" : undefined, overflow: "hidden" }}>
            {b?.cap ?? c.cap}
          </div>
        );
      }
      case "CommandButton":
      case "ToggleButton": {
        const pressed = c.t === "ToggleButton" && b?.checked;
        return (
          <button key={c.n} type="button" data-ax={c.n} title={title} disabled={b?.disabled}
                  aria-pressed={c.t === "ToggleButton" ? !!pressed : undefined}
                  onClick={b?.onClick ?? (c.t === "ToggleButton" ? () => b?.onCheck?.(true) : undefined)}
                  onDoubleClick={b?.onDoubleClick}
                  className="axh-btn"
                  tabIndex={TAB_INDEX[c.n]}
                  style={{ ...st, ...font(c, b), background: b?.bg ?? c.bg ?? undefined,
                           // Round 66: Access keeps the toggle's own back color (white, measured on the open form) when it is pressed and shows the pressed state with a heavier black frame
                           boxShadow: pressed ? "inset 0 0 0 1px #000000" : undefined, borderColor: pressed ? "#000000" : undefined,
                           whiteSpace: "pre-line", lineHeight: 1.05 }}>
            {b?.node ?? b?.cap ?? c.cap}
          </button>
        );
      }
      case "TextBox": {
        const bg = b?.bg ?? (c.bs === 0 ? "transparent" : c.bg ?? "#ffffff");
        const common: CSSProperties = { ...st, ...font(c, b), background: bg, ...SUNKEN, padding: "0 3px", textAlign: ALIGN[c.ta ?? "1"] };
        if (b?.input) {
          const inp = b.input;
          if (inp.type !== "date" && isDateField(c.n, (c as { fmt?: string }).fmt))   // Access's date picker (txtAssignDate, ...)
            return <AxDateInput key={c.n} name={c.n} title={title} value={inp.value} onChange={inp.onChange} onCommit={inp.onCommit} onKey={inp.onKey} tabIndex={TAB_INDEX[c.n]}
                                style={{ ...common, background: c.bs === 0 ? "#ffffff" : bg }} />;
          return (
            <input key={c.n} data-ax={c.n} title={title} type={inp.type ?? "text"} value={inp.value} aria-label={c.n}
                   onChange={(e) => inp.onChange(e.target.value)} onBlur={inp.onCommit}
                   onKeyDown={(e) => { if (e.key === "Enter") inp.onCommit?.(); }}
                   style={{ ...common, background: c.bs === 0 ? "#ffffff" : bg }} />
          );
        }
        if (b?.disabled)       // Round 66: a text box that Access shows disabled (txtConcurrentOfficeStaff while the site is search-only) is a real disabled field here too
          return <input key={c.n} data-ax={c.n} title={title} aria-label={c.n} disabled readOnly value={b.value ?? ""} style={{ ...common, opacity: 1 }} />;
        return (
          <div key={c.n} data-ax={c.n} title={title} onClick={b?.onClick} onDoubleClick={b?.onDoubleClick}
               style={{ ...common, display: "flex", alignItems: "center", justifyContent: JUSTIFY[c.ta ?? "1"], overflow: "hidden",
                        whiteSpace: "nowrap", cursor: b?.onClick || b?.onDoubleClick ? "pointer" : undefined }}>
            {b?.value ?? ""}
          </div>
        );
      }
      case "ComboBox":
        if (b?.listCols) return <ColumnCombo key={c.n} c={c} b={b} st={{ ...st, ...font(c, b) }} title={title} />;
        return (
          <select key={c.n} data-ax={c.n} title={title} aria-label={c.n} value={b?.selected ?? ""} disabled={b?.disabled} tabIndex={TAB_INDEX[c.n]}
                  onChange={(e) => b?.onSelect?.(e.target.value)}
                  style={{ ...st, ...font(c, b), background: c.bg ?? "#ffffff", border: "1px solid #c0c0c0", padding: "0 2px" }}>
            {(b?.options ?? [{ value: "", label: "" }]).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        );
      case "CheckBox":
      case "OptionButton":
        return (
          <input key={c.n} data-ax={c.n} title={title} aria-label={title ?? c.n} type={c.t === "CheckBox" ? "checkbox" : "radio"}
                 checked={!!b?.checked} disabled={b?.disabled} onChange={(e) => b?.onCheck?.(e.target.checked)}
                 style={{ ...st, margin: 0 }} />
        );
      case "OptionGroup":
        return <div key={c.n} data-ax={c.n} style={{ ...st, border: "1px solid #a6a6a6" }} />;
      case "Subform":
        return <div key={c.n} data-ax={c.n} title={title} style={{ ...st, border: "1px solid #c0c0c0", background: "#ffffff" }} />;
      case "Tab":
        return (
          <div key={c.n} data-ax={c.n} style={{ ...st }}>
            <div className="axh-tabs" role="tablist">
              {PAGES.map((p) => (
                <span key={p.name} role="tab" aria-selected={p.name === page}
                      className={"axh-tab" + (p.name === page ? " axh-tabon" : "")} onClick={() => onPage(p.name)}>{p.cap}</span>
              ))}
            </div>
            <div className="axh-tabbody" />
          </div>
        );
      default:
        return null;
    }
  };

  return (
    <div className="axh-canvas" style={{ width: HEADER_W, height: HEADER_H, background: headerBg }}>
      {HEADER_CTLS.filter((c) => c.t === "Rectangle" && c.n === "shpNavBar").map(render)}
      {HEADER_CTLS.filter((c) => c.t === "Tab").map(render)}
      {HEADER_CTLS.filter((c) => !(c.t === "Rectangle" && c.n === "shpNavBar") && c.t !== "Tab")
        .sort((a, b) => (a.t === "Rectangle" || a.t === "OptionGroup" ? 0 : 1) - (b.t === "Rectangle" || b.t === "OptionGroup" ? 0 : 1))
        .map(render)}
    </div>
  );
}

export const PAGE_BY_CAPTION: Record<string, string> = Object.fromEntries(PAGES.map((p) => [p.cap, p.name]));
