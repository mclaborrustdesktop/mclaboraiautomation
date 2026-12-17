"use client";
/* frmEmployeeSearch3 opened by frmEmployeeDataEntry.cmdSearchDuplicates ("Duplicate Mobile Phone"): the employees that share the employee's mobile phone, sorted EmMobilePhone, EmFirstName,
 * EmLastName, EmMiddle. A compact datasheet of the approved columns (the full frmEmployeeSearch3 layout is not mirrored); double-click opens the employee's Employee Data Entry window like Access. */
import { useEffect, useState } from "react";
import { api, describeError } from "@/lib/api";
import { axFormat } from "./AccessForm";

type Row = Record<string, unknown> & { key: string };
const COLS: { src: string; cap: string; w: number; fmt?: string }[] = [
  { src: "EmFirstName", cap: "First", w: 110 }, { src: "EmMiddle", cap: "MI", w: 40 }, { src: "EmLastName", cap: "Last", w: 130 }, { src: "EmMobilePhone", cap: "Mobile Phone", w: 120 },
  { src: "EmHomePhone", cap: "Home Phone", w: 120 }, { src: "EmCity", cap: "City", w: 120 }, { src: "EmState", cap: "State", w: 50 }, { src: "EmLicensedIn", cap: "Licensed In", w: 110 },
  { src: "WeekEndingDate", cap: "Last Week", w: 100, fmt: "Short Date" },
];

export default function DuplicatePhone({ employeeId, onClose, onOpenEmployee, msg }: { employeeId: number; onClose: () => void; onOpenEmployee: (id: number) => void; msg: (t: string, title?: string) => void }) {
  const [d, setD] = useState<{ rows: Row[]; title: string } | null>(null);
  useEffect(() => {
    api.duplicateMobilePhone(employeeId).then((r) => setD({ rows: r.rows as Row[], title: r.title })).catch((e) => { msg(describeError(e), "Cannot Search Duplicates"); onClose(); });   // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [employeeId]);
  if (!d) return null;
  return (
    <div className="axs-overlay" onClick={onClose}>
      <div className="axf-window" role="dialog" aria-label={d.title} onClick={(e) => e.stopPropagation()} style={{ width: 1000 }}>
        <div className="axf-titlebar"><span>{d.title}</span><button type="button" aria-label="Close" className="axf-x" onClick={onClose}>✕</button></div>
        <div style={{ padding: 8, display: "flex", gap: 8, alignItems: "center", background: "#f0f0f0" }}>
          <span style={{ fontSize: 24 }}>{d.title}</span>
          <button type="button" className="axh-btn" data-ax="cmdCancel" onClick={onClose} style={{ marginLeft: "auto", height: 28 }}>Cancel</button>
        </div>
        <div className="axf-scroll" style={{ maxHeight: 420 }}>
          <div className="axf-ds" aria-label="sfrEmployeeSearch3Holding">
            <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
              <thead><tr>{COLS.map((c) => <th key={c.src} data-col={c.src} style={{ width: c.w, minWidth: c.w }}>{c.cap}</th>)}</tr></thead>
              <tbody>{d.rows.map((r) => (
                <tr key={r.key} data-key={r.key} onDoubleClick={() => onOpenEmployee(Number(r.EmployeeID))}>{COLS.map((c) => <td key={c.src} data-col={c.src}>{r[c.src] == null ? "" : axFormat(r[c.src], c.fmt)}</td>)}</tr>))}</tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
