"use client";

/* frmTrackingAddFutureAssignments (acDialog after Create Job Assignment): each new assignment x each later unlocked week
 * not already assigned, a Select column, Select All / Clear, Add Selected Assignments (with its prompts), Cancel. */
import { openHelp, openShortcuts } from "./axHelp";
import { useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, axFormat } from "./AccessForm";
import { FORMS } from "./access-forms";

type Row = Record<string, unknown> & { key: string };

export default function AddFutureAssignments({ rows, onClose, msg, ask, newIds = [] }: {
  rows: Row[]; onClose: (added: boolean) => void; msg: (t: string) => void; newIds?: number[];
  ask: (a: { title: string; text: string; onYes: () => void }) => void;
}) {
  const [sel, setSel] = useState<Set<string>>(new Set());
  const add = () => {   // cmdAddSelectedAssignments_Click
    if (!sel.size) { msg("Please select some assignments to add."); return; }
    ask({ title: "Add Selected Assignments?", text: `You have selected ${sel.size} assignments to add.  Continue?`, onYes: async () => {
      try {
        const r = await api.addFutureAssignments(rows.filter((x) => sel.has(x.key)).map((x) => ({ tracking_id: Number(x.TrackingID), week_ending: String(x.WeekEndingDate) })), newIds);
        msg(r.message);
        onClose(true);
      } catch (e) { msg(describeError(e)); }
    } });
  };
  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrTrackingAddFutureAssignmentsHolding">
      <table className="axf-dstable">
        <thead><tr><th>Select</th><th>Employee</th><th>Customer</th><th>Job</th><th>Week Ending</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.key} data-key={r.key}>
            <td role="checkbox" aria-checked={sel.has(r.key)} aria-label={`Select ${String(r.EmFullName)} ${String(r.WeekEndingDate)}`} style={{ textAlign: "center", cursor: "pointer" }}
                onClick={() => setSel((s) => { const n = new Set(s); if (n.has(r.key)) n.delete(r.key); else n.add(r.key); return n; })}>{sel.has(r.key) ? "X" : ""}</td>
            <td>{String(r.EmFullName ?? "")}</td><td>{String(r.CustomerBusName ?? "")}</td><td>{String(r.SiteName ?? "")}</td>
            <td>{axFormat(r.WeekEndingDate, "Short Date")}</td>
          </tr>))}</tbody>
      </table>
    </div>
  );
  return <AccessWindow form={FORMS.frmTrackingAddFutureAssignments} title="Add Future Assignments" onClose={() => onClose(false)} binds={{
    sfrTrackingAddFutureAssignmentsHolding: { node: grid },
    cmdSelectAll: { onClick: () => setSel(new Set(rows.map((r) => r.key))) },
    cmdClearSelect: { onClick: () => setSel(new Set()) },
    cmdAddSelectedAssignments: { onClick: add },
    cmdCancel: { onClick: () => onClose(false) },
    cmdHelp: { onClick: () => openHelp("Add Future Assignments") },
  }} />;
}
