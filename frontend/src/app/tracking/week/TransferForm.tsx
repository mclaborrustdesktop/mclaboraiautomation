"use client";

/* frmTransferEmployee (acDialog from This Week's cmdTransferEmployee), drawn from its SaveAsText geometry, and the
 * frmEmployeeAssignmentSearch it opens ("Transfer Employee" mode: the 'from' job's Assigned employees, Select column,
 * Transfer button). Form_Load, the From / To customer and job combos, fraEndDate (disables the 'to' start days before
 * it), fraStartDateTo, cmdSelectEmployees, Valid and cmdTransferEmployee are ported; the work is POST /api/tracking/transfer. */
import { openHelp, openShortcuts } from "./axHelp";
import { useEffect, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

type Cust = { CustomerID: number; name: string };
type Proj = { ProjectID: number; SiteName: string };
type Cand = Awaited<ReturnType<typeof api.transferCandidates>>[number];
const DAYS = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"];

export default function TransferForm({ week, customerId, customers, onClose, onDone, msg }: {
  week: string; customerId: number; customers: Cust[]; onClose: () => void; onDone: () => void; msg: (t: string) => void;
}) {
  const [fromJobs, setFromJobs] = useState<Proj[]>([]);
  const [toJobs, setToJobs] = useState<Proj[]>([]);
  const [fromJob, setFromJob] = useState("");
  const [toCust, setToCust] = useState("");
  const [toJob, setToJob] = useState("");
  const [endDay, setEndDay] = useState<number | null>(null);      // fraEndDate
  const [startDay, setStartDay] = useState<number | null>(null);  // fraStartDateTo
  const [picked, setPicked] = useState<Cand[]>([]);               // tblEmployeeAssignmentSearchHolding ActionSelect = 'X'
  const [search, setSearch] = useState<{ rows: Cand[]; sel: Set<number> } | null>(null);
  const [busy, setBusy] = useState(false);
  const [allCusts, setAllCusts] = useState<{ CustomerID: number; name: string; active: boolean }[]>([]);   // cboCustomerSelectDropDownTo
  useEffect(() => { api.transferCustomers().then(setAllCusts).catch(() => setAllCusts([])); }, []);

  useEffect(() => { api.transferJobs(customerId).then(setFromJobs).catch(() => setFromJobs([])); }, [customerId]);
  useEffect(() => {   // cboCustomerSelectDropDownTo_AfterUpdate: requery the 'to' jobs, clear the job
    setToJob("");
    if (!toCust) { setToJobs([]); return; }
    api.transferJobs(Number(toCust)).then(setToJobs).catch(() => setToJobs([]));
  }, [toCust]);

  const selectEmployees = async () => {   // cmdSelectEmployees_Click
    if (!fromJob) { msg("Please select a 'from' Active Job."); return; }
    if (!toCust) { msg("Please select a 'to' Active Customer."); return; }
    if (!toJob) { msg("Please select a 'to' Active Job."); return; }
    try { const rows = await api.transferCandidates(week, customerId, Number(fromJob)); setSearch({ rows, sel: new Set(picked.map((p) => p.EmployeeID)) }); }
    catch (e) { msg(describeError(e)); }
  };
  const transfer = async () => {   // cmdTransferEmployee_Click
    setBusy(true);
    try {
      const r = await api.transfer({ week, from_customer_id: customerId, from_project_id: fromJob ? Number(fromJob) : null, end_day: endDay,
        to_customer_id: toCust ? Number(toCust) : null, to_project_id: toJob ? Number(toJob) : null, start_day: startDay,
        employees: picked.map((p) => ({ employee_id: p.EmployeeID, payroll_co_on_site_id: p.PayrollCoOnSiteID })) });
      msg(r.message);
      onDone();
    } catch (e) { msg(describeError(e)); } finally { setBusy(false); }
  };

  const binds: Record<string, Bind | undefined> = {
    cmdHelp: { onClick: () => openHelp("Transfer Employee") },
    txtAssignDate: { value: week },
    cboCustomerSelectDropDown: { options: customers.map((c) => ({ value: String(c.CustomerID), label: c.name })), selected: String(customerId), disabled: true },
    cboProjectSelectDropDown: { options: [{ value: "", label: "" }, ...fromJobs.map((p) => ({ value: String(p.ProjectID), label: p.SiteName }))],
                                selected: fromJob, onSelect: (v) => { setFromJob(v); setPicked([]); } },
    cboCustomerSelectDropDownTo: { options: [{ value: "", label: "" }, ...allCusts.map((c) => ({ value: String(c.CustomerID), label: c.name }))],
                                   selected: toCust, onSelect: (v) => {   // cboCustomerSelectDropDownTo_BeforeUpdate: an InActive customer is refused
                                     const c = allCusts.find((x) => String(x.CustomerID) === v);
                                     if (c && !c.active) {
                                       const from = customers.find((x) => x.CustomerID === customerId)?.name ?? "";
                                       msg(`${from} is set to 'InActive'.  Please talk to the owner of Mc Labor Sources, Inc. before attempting to make assignments.`);
                                       return;
                                     }
                                     setToCust(v);
                                   } },
    cboProjectSelectDropDownTo: { options: [{ value: "", label: "" }, ...toJobs.map((p) => ({ value: String(p.ProjectID), label: p.SiteName }))],
                                  selected: toJob, onSelect: setToJob },
    cmdSelectEmployees: { onClick: selectEmployees },
    cmdTransferEmployee: { disabled: busy, onClick: transfer },
    lblEmployeeSearchResults: { shown: picked.length > 0, cap: `${picked.length} employee${picked.length === 1 ? "" : "s"} selected` },
    txtEmployeeID: { hidden: true },
  };
  DAYS.forEach((d, i) => {
    binds[`cmd${d}`] = { checked: endDay === i + 1, onClick: () => { setEndDay(i + 1); setStartDay(null); } };   // fraEndDate_AfterUpdate
    binds[`cmd${d}To`] = { checked: startDay === i + 1, disabled: endDay !== null && i < endDay - 1, onClick: () => setStartDay(i + 1) };
  });

  return (
    <>
      <AccessWindow form={FORMS.frmTransferEmployee} binds={binds} onClose={onClose} title="Transfer Employee" />
      {search && (
        <div className="axs-overlay" style={{ zIndex: 1800 }} onClick={() => setSearch(null)}>
          <div className="axf-window" role="dialog" aria-label="Transfer Employee search" onClick={(e) => e.stopPropagation()} style={{ minWidth: 520 }}>
            <div className="axf-titlebar"><span>Transfer Employee</span><button type="button" aria-label="Close" className="axf-x" onClick={() => setSearch(null)}>✕</button></div>
            <div className="axf-scroll" style={{ padding: 8 }}>
              <table className="axf-dstable" aria-label="sfrEmployeeAssignmentSearchHolding">
                <thead><tr><th>Select</th><th>First Name</th><th>MI</th><th>Last Name</th><th>Payroll Co</th></tr></thead>
                <tbody>{search.rows.map((r) => (
                  <tr key={`${r.EmployeeID}-${r.PayrollCoOnSiteID}`}>
                    <td role="checkbox" aria-checked={search.sel.has(r.EmployeeID)} style={{ textAlign: "center", cursor: "pointer" }}
                        onClick={() => setSearch((s) => { if (!s) return s; const n = new Set(s.sel); if (n.has(r.EmployeeID)) n.delete(r.EmployeeID); else n.add(r.EmployeeID); return { ...s, sel: n }; })}>
                      {search.sel.has(r.EmployeeID) ? "X" : ""}</td>
                    <td>{r.EmFirstName}</td><td>{r.EmMiddle}</td><td>{r.EmLastName}</td><td>{r.PayrollCoOnSiteInitials}</td></tr>))}
                  {!search.rows.length && <tr><td colSpan={5}>There are no Assigned employees on this job this week.</td></tr>}</tbody>
              </table>
              <div className="axs-dialogactions">
                <button type="button" className="axs-btn" onClick={() => {   // cmdAction ("Transfer"): the selected employees go back to the form
                  const sel = search.rows.filter((r) => search.sel.has(r.EmployeeID));
                  if (!sel.length) { msg("Please click the Select column for the employees that you wish to select."); return; }
                  setPicked(sel); setSearch(null);
                }}>Transfer</button>
                <button type="button" className="axs-btn" onClick={() => setSearch(null)}>Cancel</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
