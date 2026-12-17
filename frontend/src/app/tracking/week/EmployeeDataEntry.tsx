"use client";
/* frmEmployeeDataEntry as a READ-ONLY window (round 53). The Access form edits the employee master record; most of it is SSN, addresses, unemployment / post-as-available, compensation
 * and notes, which the website is not approved to read or write. This window shows only the approved, non-sensitive header (name, status, grade, placeholder flag) and the buttons that need
 * nothing else: Previous / Next (through the list it was opened with), Help, Shortcuts, Copy (full name), Copy for Mobile App, and the two navigation buttons whose targets are not mirrored
 * (Search Duplicates opens the "Duplicate Mobile Phone" list, Work History opens frmAssignedEmployeeSearch in its Employee Work History mode). Everything else of the Access form is hidden - never shown empty.
 * Layout: the real frmEmployeeDataEntry geometry (access-forms.ts). Backend: GET /api/tracking/employee-data-entry/{id} (payroll-company scoped, 403 without an individual identity). */
import { useEffect, useMemo, useState } from "react";
import { api, describeError } from "@/lib/api";
import { FORMS } from "./access-forms";
import { AccessWindow } from "./AccessForm";
import type { Bind } from "./AccessHeader";
import { openHelp, openShortcuts } from "./axHelp";
import DuplicatePhone from "./DuplicatePhone";

type Data = Awaited<ReturnType<typeof api.employeeDataEntry>>;
const FORM = FORMS.frmEmployeeDataEntry;
const SHOW = new Set(["txtEmLastName", "txtEmFirstName", "txtEmMiddle", "cboEmEmployeeStatusID", "cboEmGradeID", "chkPlaceholder", "cmdCopyFullName", "cmdCopyForMobileApp", "txtCopyForMobileApp",
  "cmdEmployeeWorkHistory", "cmdShortcuts", "cmdHelp", "tabMain"]);

export default function EmployeeDataEntry({ employeeId, ids, onClose, msg, onOpenEmployee, onWorkHistory }: {
  employeeId: number; ids: number[]; onClose: () => void; msg: (t: string, title?: string) => void; onOpenEmployee?: (id: number) => void; onWorkHistory?: (id: number) => void;
}) {
  const [id, setId] = useState(employeeId);
  const [d, setD] = useState<Data | null>(null);
  const [dup, setDup] = useState(false);                                   // frmEmployeeSearch3 "Duplicate Mobile Phone"
  useEffect(() => { setD(null); api.employeeDataEntry(id).then(setD).catch((e) => { msg(describeError(e)); onClose(); }); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  // the form with its (Visible = False) footer section shown: the Previous / Next buttons live there
  const form = useMemo(() => ({ ...FORM, sections: FORM.sections.map((s) => (s.kind === "FormFooter" ? { ...s, visible: true } : s)) }), []);
  const pos = ids.indexOf(id);
  const copy = async (text: string) => { try { await navigator.clipboard.writeText(text); } catch { /* the page still tells the user nothing was copied */ } };
  const move = (delta: number) => {   // cmdNext_Click / cmdPrevious_Click over the list the form was opened from
    if (!ids.length) { msg("There are no records to work with.", delta > 0 ? "Cannot Move Next" : "Cannot Move Previous"); return; }
    const to = pos + delta;
    if (to < 0 || to >= ids.length) { msg(delta > 0 ? "Already at the last record." : "Already at the first record.", delta > 0 ? "Cannot Move Next" : "Cannot Move Previous"); return; }
    setId(ids[to]);
  };
  const binds = useMemo(() => {
    const b: Record<string, Bind | undefined> = {};
    for (const s of form.sections) for (const c of s.controls) if (!SHOW.has(c.n) && !["cmdNext", "cmdPrevious", "cmdSearchDuplicates"].includes(c.n) && !(c.t === "Label" && c.parent && (SHOW.has(c.parent) || ["cmdNext", "cmdPrevious", "cmdSearchDuplicates"].includes(c.parent)))) b[c.n] = { hidden: true };
    if (!d) return b;
    return {
      ...b,
      txtEmLastName: { value: d.EmLastName }, txtEmFirstName: { value: d.EmFirstName }, txtEmMiddle: { value: d.EmMiddle },
      cboEmEmployeeStatusID: { options: d.statuses.map((x) => ({ value: String(x.id), label: x.label })), selected: d.EmEmployeeStatusID == null ? "" : String(d.EmEmployeeStatusID), onSelect: () => {} },
      cboEmGradeID: { options: d.grades.map((x) => ({ value: String(x.id), label: x.label })), selected: d.EmGradeID == null ? "" : String(d.EmGradeID), onSelect: () => {} },
      chkPlaceholder: { checked: d.Placeholder }, txtCopyForMobileApp: { value: d.CopyForMobileApp },
      cmdCopyFullName: { onClick: () => void copy([d.EmFirstName, d.EmMiddle, d.EmLastName].map((x) => (x ?? "").trim()).filter(Boolean).join(" ")) },     // Trim(Trim(First & " " & MI) & " " & Last)
      cmdCopyForMobileApp: { onClick: () => void copy(d.CopyForMobileApp) },
      cmdHelp: { onClick: () => openHelp("Employee Profile") }, cmdShortcuts: { onClick: () => openShortcuts("frmEmployeeDataEntry") },
      cmdNext: { shown: ids.length > 1, onClick: () => move(1) }, cmdPrevious: { shown: ids.length > 1, onClick: () => move(-1) },
      cmdSearchDuplicates: { shown: d.EmployeeDuplicate, onClick: () => {
        if (!d.EmMobilePhone) { msg("This employee does not have a Mobile Phone value to check against.  The duplicates may be in this employee's contacts or references.", "Cannot Search Duplicates"); return; }
        setDup(true);                                                        // OpenAForm "frmEmployeeSearch3", Null, Me.Name, False
      } },
      cmdEmployeeWorkHistory: { onClick: () => { if (onWorkHistory) onWorkHistory(d.EmployeeID); } },      // SetEmployeeID(txtEmployeeID), OpenAForm "frmAssignedEmployeeSearch", Null, "Employee Work History", True
    } as Record<string, Bind | undefined>;
  }, [d, form, ids, pos]);   // eslint-disable-line react-hooks/exhaustive-deps
  void onOpenEmployee;
  return (<>
    <AccessWindow form={form} binds={binds} onClose={onClose} title="Employees" sections={["FormHeader", "Section", "FormFooter"]} />
    {dup && <DuplicatePhone employeeId={id} onClose={() => setDup(false)} msg={msg} onOpenEmployee={(to) => { setDup(false); setId(to); }} />}
  </>);
}
