"use client";

/* Round 71: Access opens frmCustomerDataEntry / frmProjectDataEntry / frmEmployeeDataEntry ("New") as a window OVER This Week
 * (cmdAssignedCustomer_Click, cmdAssignedJob_Click, txtJob_DblClick, cmdNewJobApp_Click), so This Week stays open behind it
 * with its customer, job and week. The website draws the record's own form (the same component as its page) inside an
 * Access-style window on top of This Week. No frame is used (the site's headers forbid framing). In search-only nothing in it
 * can be saved. */
import { RequireFeature } from "@/components/AppShell";
import { CustomerDetail } from "@/components/records/CustomerDetail";
import { NewEmployeeForm } from "@/components/records/NewEmployeeForm";
import { ProjectDetail } from "@/components/records/ProjectDetail";

export type RecordKind = "customer" | "project" | "newjobapp";

const TITLE: Record<RecordKind, string> = { customer: "Customer Data Entry", project: "Project Data Entry", newjobapp: "Employee Data Entry" };
const FEATURE: Record<RecordKind, string> = { customer: "customers.view", project: "projects.view", newjobapp: "employees.edit" };

export default function RecordWindow({ kind, id, onClose }: { kind: RecordKind; id?: number | string; onClose: () => void }) {
  return (
    <div className="axs-overlay" onClick={onClose}>
      <div className="axf-window" role="dialog" aria-label={TITLE[kind]} data-record-window={kind} data-record-id={id ?? ""} onClick={(e) => e.stopPropagation()}
           style={{ width: "min(1180px, 96vw)", height: "min(820px, 92vh)", maxWidth: "none", maxHeight: "none", display: "flex", flexDirection: "column" }}>
        <div className="axf-titlebar"><span>{TITLE[kind]}</span>
          <button type="button" aria-label="Close" className="axf-x" onClick={onClose}>✕</button></div>
        <div style={{ flex: "1 1 auto", overflow: "auto", background: "#a7da4f", padding: 12, fontFamily: "Inter, system-ui, sans-serif" }}>
          <RequireFeature feature={FEATURE[kind]}>
            {kind === "customer" && <CustomerDetail recordId={String(id)} />}
            {kind === "project" && <ProjectDetail recordId={String(id)} />}
            {kind === "newjobapp" && <NewEmployeeForm />}
          </RequireFeature>
        </div>
      </div>
    </div>
  );
}
