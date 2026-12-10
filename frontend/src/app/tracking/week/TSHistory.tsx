"use client";

/* frmEmployeeTimesheethistory ("Employee Timesheet History", This Week cmdTSHistory: OpenArgs = the current row's EmployeeID).
 * Drawn from the form's SaveAsText geometry. Header bound to tblEmployee: Employee Name, Text Msg Address, Mobile Phone (locked;
 * Edit = PassCode("Cannot Edit") then unlocked, re-locked after the update), Smart Phone (Yes;No), Carrier (tblPullDownCellCarriers);
 * phone or carrier changes rebuild TextMsgAddress (BuildTextMsgAddress). fraWeeks: Last 8 Weeks (default) / All Weeks.
 * Subform frmEmployeeTimesheetHistoryTracking (datasheet): Week Ending, Customer, Hrs Auto Text, HL Auto Text, HL CV, HL Color CV,
 * Note, Note Date, Hours Note (AfterUpdate appends initials and the date; double-click edits it). */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, axFormat, designLayout } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

const FORM = FORMS.frmEmployeeTimesheethistory;
const HOLD = FORMS.frmEmployeeTimesheetHistoryTracking;
const DET = HOLD.sections.find((s) => s.kind === "Section")!;
const LABEL = new Map(DET.controls.filter((c) => c.t === "Label" && c.parent).map((c) => [c.parent as string, c.cap ?? ""]));
const CTL = new Map(DET.controls.filter((c) => c.t !== "Label").map((c) => [c.n, c]));
type Data = Awaited<ReturnType<typeof api.tsHistory>>;

/** The Access input mask !\(000") "000\-0000;0;_ (literals stored). */
function maskPhone(s: string): string {
  const d = s.replace(/\D/g, "").slice(0, 10);
  if (d.length < 10) return s;
  return `(${d.slice(0, 3)}) ${d.slice(3, 6)}-${d.slice(6)}`;
}

export default function TSHistory({ employeeId, onClose, msg, askPass, editable, onOpenTimesheet }: {
  employeeId: number; onClose: () => void; msg: (t: string, title?: string) => void;
  askPass: (failTitle: string, run: () => void) => void; editable: boolean; onOpenTimesheet: (trackingId: number) => void;
}) {
  const [all, setAll] = useState(false);              // fraWeeks: 1 = Last 8 Weeks, 2 = All Weeks
  const [data, setData] = useState<Data | null>(null);
  const [phoneOpen, setPhoneOpen] = useState(false);  // txtEmMobilePhone.Locked = False after Edit
  const [phone, setPhone] = useState("");
  const [cur, setCur] = useState<string | null>(null);
  const [noteEdit, setNoteEdit] = useState<{ id: number; text: string } | null>(null);

  const load = useCallback(async (a = all) => {
    try { const d = await api.tsHistory(employeeId, a); setData(d); setPhone(d.employee.EmMobilePhone ?? ""); } catch (e) { msg(describeError(e)); }
  }, [employeeId, all, msg]);
  useEffect(() => { load(); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveEmployee = async (body: { EmMobilePhone?: string | null; EmSmartPhone?: string | null; EmCellCarrierID?: number | null }) => {
    try { await api.tsHistoryEmployee(employeeId, body); await load(); } catch (e) { msg(describeError(e)); }
  };
  const saveNote = async (id: number, text: string) => {   // txtHoursNote_AfterUpdate
    try { await api.tsHistoryHoursNote(id, text.trim() === "" ? null : text); setNoteEdit(null); await load(); } catch (e) { msg(describeError(e)); }
  };

  const cols = designLayout(HOLD).filter((c) => !c.hidden && CTL.has(c.column)).sort((a, b) => a.order - b.order).map((c) => {
    const ctl = CTL.get(c.column)!;
    return { ctl: c.column, src: ctl.src ?? "", cap: LABEL.get(c.column) ?? ctl.src ?? c.column, fmt: ctl.fmt, w: c.width < 0 ? ctl.w : Math.round(c.width / 15) };
  });
  const rows = data?.rows ?? [];
  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmployeeTimesheetHistoryTracking">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" />{cols.map((c) => <th key={c.ctl} data-col={c.ctl} style={{ width: c.w, minWidth: c.w, maxWidth: c.w }}>{c.cap}</th>)}</tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.key} className={cur === r.key ? "axf-cur" : undefined} onClick={() => setCur(r.key)}>
            <td className="axf-sel">{cur === r.key ? "▶" : ""}</td>
            {cols.map((c) => {
              const v = r[c.src];
              const st = { width: c.w, maxWidth: c.w, overflow: "hidden", whiteSpace: "nowrap" as const };
              if (c.ctl === "txtHoursNote") return (
                <td key={c.ctl} data-col={c.ctl} style={st} title="Double-click to edit the Hours Note"
                    onDoubleClick={() => { if (editable) setNoteEdit({ id: r.TrackingID, text: String(v ?? "") }); }}>{String(v ?? "")}</td>);
              return (
                <td key={c.ctl} data-col={c.ctl} style={st}
                    onDoubleClick={c.ctl === "txtHLinkTimesheetCV" ? () => { if (v) onOpenTimesheet(r.TrackingID); } : undefined}>
                  {axFormat(v, c.fmt)}</td>);
            })}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {cur ? Math.max(1, rows.findIndex((r) => r.key === cur) + 1) : rows.length ? 1 : 0} of {rows.length}{all ? "" : " (Filtered)"}</div>
    </div>
  );

  const e = data?.employee;
  const binds: Record<string, Bind | undefined> = {
    txtFullName: { value: e?.FullName ?? "" },
    txtEmployeeID: { value: e?.EmployeeID ?? "" },
    txtTextMsgAddress: { value: e?.TextMsgAddress ?? "" },
    txtEmMobilePhone: phoneOpen
      ? { input: { value: phone, onChange: setPhone, onCommit: () => {   // txtEmMobilePhone_AfterUpdate + EditControlAfterUpdate (re-lock)
          setPhoneOpen(false); const v = phone.trim() === "" ? null : maskPhone(phone);
          if (v !== (e?.EmMobilePhone ?? null)) saveEmployee({ EmMobilePhone: v });
        } } }
      : { value: e?.EmMobilePhone ?? "" },
    cmdEditEmMobilePhone: { disabled: !editable, onClick: () => askPass("Cannot Edit", () => { setPhoneOpen(true);
      setTimeout(() => (document.querySelector('[data-ax="txtEmMobilePhone"]') as HTMLInputElement | null)?.focus(), 50); }) },
    cboEmSmartPhone: { selected: e?.EmSmartPhone ?? "", options: [{ value: "", label: "" }, { value: "Yes", label: "Yes" }, { value: "No", label: "No" }],
      onSelect: (v) => { if (editable) saveEmployee({ EmSmartPhone: v === "" ? null : v }); } },
    cboEmCellCarrierID: { selected: e?.EmCellCarrierID == null ? "" : String(e.EmCellCarrierID),
      options: [{ value: "", label: "" }, ...(data?.carriers ?? []).map((c) => ({ value: String(c.id), label: c.carrier ?? "" }))],
      onSelect: (v) => { if (editable) saveEmployee({ EmCellCarrierID: v === "" ? null : Number(v) }); } },
    Option8: { checked: !all, onCheck: () => { setAll(false); load(false); } },
    Option10: { checked: all, onCheck: () => { setAll(true); load(true); } },
    cmdHelp: { onClick: () => openHelp("Employee Timesheet History") },
    sfrEmployeeTimesheetHistoryTracking: { node: grid },
  };

  return (
    <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Employee Timesheet History"} sections={["FormHeader", "Section"]}>
      {noteEdit && (
        <div className="axs-overlay" style={{ zIndex: 1950 }}>
          <div className="axs-dialog" role="dialog" aria-label="Hours Note">
            <div className="axs-dialogtitle">Hours Note</div>
            <div className="axs-dialogbody"><textarea aria-label="Hours Note text" className="axs-input axs-white" rows={5} style={{ width: 420 }}
              value={noteEdit.text} onChange={(ev) => setNoteEdit({ ...noteEdit, text: ev.target.value })} /></div>
            <div className="axs-dialogactions">
              <button type="button" className="axs-btn" onClick={() => saveNote(noteEdit.id, noteEdit.text)}>OK</button>
              <button type="button" className="axs-btn" onClick={() => setNoteEdit(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </AccessWindow>
  );
}
