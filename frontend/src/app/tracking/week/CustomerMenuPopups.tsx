"use client";

/* The two dialogs FillCustomerMenu's callers open after the Customer Menu:
 *  frmCustomerSetUpView ("Customer Setup", [Feature 1002]): the menu customers whose CustomerIsSetUp is not set, with the
 *    Accounts Receivable / Invoices / Verify Hours contact flags (a missing type is yellow) and Fill First Day in Tracking
 *    (FirstCustomerWorkDate, display only, "n of total" in lblStatus). Read-only datasheet in insertion (name) order.
 *  frmTrackingJobAppStatusView ("Tracking Job App Status", [Feature 1477]): the week's "RTG - EP" assignments, all locked, the
 *    status in red. */
import { useEffect, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, axFormat } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";

export type SetupRow = { CustomerID: number; CustBusName: string | null; SalesmanID: number | null; Salesman?: string | null;
  AccountsReceivable?: string | null; Invoices?: string | null; VerifyHours?: string | null };

const longDate = (v: string | null | undefined) => {   // dddd", "mmmm dd", "yyyy
  if (!v) return "";
  const d = new Date(`${v.slice(0, 10)}T00:00:00`);
  const day = d.toLocaleDateString("en-US", { weekday: "long" }), mon = d.toLocaleDateString("en-US", { month: "long" });
  return `${day}, ${mon} ${String(d.getDate()).padStart(2, "0")}, ${d.getFullYear()}`;
};

export function CustomerSetupView({ rows, onClose, msg }: { rows: SetupRow[]; onClose: () => void; msg: (t: string, title?: string) => void }) {
  const [first, setFirst] = useState<Record<number, string | null>>({});
  const [status, setStatus] = useState("");
  const fill = async () => {   // cmdFillFirstDayInTracking_Click
    try {
      const out: Record<number, string | null> = {};
      for (let i = 0; i < rows.length; i += 50) {
        const part = rows.slice(i, i + 50);
        Object.assign(out, await api.customerSetupFirstDay(part.map((r) => r.CustomerID)));
        setStatus(`${Math.min(i + 50, rows.length)} of ${rows.length}`);
      }
      setFirst(out);
    } catch (e) { msg(describeError(e), "cmdFillFirstDayInTracking_Click()"); }
  };
  const yellow = (v: string | null | undefined) => (v == null ? { background: "#fff200" } : undefined);
  const sheet = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrCustomerSetUp">
      <table className="axf-dstable">
        <thead><tr><th className="axf-sel" /><th style={{ width: 260 }}>Customer</th><th style={{ width: 121 }}>Salesman</th><th style={{ width: 156 }}>Accounts Receivable</th>
          <th style={{ width: 156 }}>Invoices</th><th style={{ width: 156 }}>Verify Hours</th><th style={{ width: 239 }}>First Day in Tracking</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.CustomerID}><td className="axf-sel" /><td>{r.CustBusName}</td><td>{r.Salesman ?? ""}</td>
            <td style={yellow(r.AccountsReceivable)}>{r.AccountsReceivable ?? ""}</td><td style={yellow(r.Invoices)}>{r.Invoices ?? ""}</td>
            <td style={yellow(r.VerifyHours)}>{r.VerifyHours ?? ""}</td><td>{longDate(first[r.CustomerID])}</td></tr>))}</tbody>
      </table>
    </div>
  );
  const b: Record<string, Bind | undefined> = {
    sfrCustomerSetUp: { node: sheet },
    cmdFillFirstDayInTracking: { onClick: () => void fill() },
    lblStatus: { cap: status },
    Label2: { bg: "#fff200" },
  };
  const f = FORMS.frmCustomerSetUpView;
  return <div style={{ position: "fixed", inset: 0, zIndex: 1600 }}><AccessWindow form={f} binds={b} onClose={onClose} title={f.caption ?? "Customer Setup"} /></div>;
}

export function JobAppStatusView({ week, onClose, msg }: { week: string; onClose: () => void; msg: (t: string, title?: string) => void }) {
  const [rows, setRows] = useState<Awaited<ReturnType<typeof api.jobAppStatus>>>([]);
  useEffect(() => { api.jobAppStatus(week).then(setRows).catch((e) => msg(describeError(e))); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [week]);
  const sheet = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="frmTrackingJobAppStatus">
      <table className="axf-dstable">
        <thead><tr><th className="axf-sel" /><th style={{ width: 100 }}>First</th><th style={{ width: 100 }}>Last</th><th style={{ width: 44 }}>MI</th>
          <th style={{ width: 118 }}>Job App Status</th><th style={{ width: 224 }}>Customer</th><th style={{ width: 170 }}>Job</th>
          <th style={{ width: 132 }}>Assignment User</th><th style={{ width: 133 }}>Assignment Date</th></tr></thead>
        <tbody>{rows.map((r, i) => (
          <tr key={i}><td className="axf-sel" /><td>{r.EmFirstName}</td><td>{r.EmLastName}</td><td>{r.EmMiddle}</td>
            <td style={{ color: "#ff0000" }}>{r.JobApplicationStatusDesc}</td><td>{r.CustomerBusName}</td><td>{r.SiteName}</td>
            <td>{r.AssignmentUserName}</td><td style={{ textAlign: "right" }}>{r.AssignmentDate ? axFormat(r.AssignmentDate, "Short Date") : ""}</td></tr>))}</tbody>
      </table>
    </div>
  );
  const f = FORMS.frmTrackingJobAppStatusView;
  const b: Record<string, Bind | undefined> = { frmTrackingJobAppStatus: { node: sheet }, cmdHelp: { onClick: () => openHelp("Tracking Job App Status") } };
  return <div style={{ position: "fixed", inset: 0, zIndex: 1600 }}><AccessWindow form={f} binds={b} onClose={onClose} title={f.caption ?? "Tracking Job App Status"} /></div>;
}
