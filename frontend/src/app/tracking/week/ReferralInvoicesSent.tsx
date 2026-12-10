"use client";

/* frmReferralAgencyInvoicesSent ("Referral Agency Invoices Sent"; This Week Referral Agencies tab cmdReferralAgenciesInvoiceReport),
 * a continuous form drawn from its SaveAsText geometry, every field locked. Form_Open: no week -> its message; then
 * ReferralAgencyWeeks_Refresh (server). View Invoice = rptReferralAgencyInvoice for the row; Email All Invoices = the counts, the
 * two questions, one certification e-mail + invoice PDF per agency, "<sent> of <n> emails were sent."; Help / Shortcuts as the
 * office opens them. */
import { useEffect, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessContinuous } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp, openShortcuts } from "./axHelp";

const FORM = FORMS.frmReferralAgencyInvoicesSent;
type Row = Awaited<ReturnType<typeof api.referralInvoicesOpen>>["rows"][number];

function generalDate(v: string | null | undefined): string {   // Format General Date: m/d/yyyy h:nn:ss AM/PM
  if (!v) return "";
  const m = String(v).match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}):(\d{2}))?/);
  if (!m) return String(v);
  const [y, mo, d, hh, mi, ss] = [m[1], m[2], m[3], m[4], m[5], m[6]].map((x) => (x === undefined ? undefined : Number(x)));
  const date = `${mo}/${d}/${y}`;
  if (hh === undefined || (hh === 0 && mi === 0 && ss === 0)) return date;
  return `${date} ${hh! % 12 || 12}:${String(mi).padStart(2, "0")}:${String(ss).padStart(2, "0")} ${hh! < 12 ? "AM" : "PM"}`;
}

export default function ReferralInvoicesSent({ week, onClose, msg, ask }: {
  week: string | null; onClose: () => void; msg: (t: string, title?: string) => void; ask: (title: string, text: string, onYes: () => void) => void;
}) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [we, setWe] = useState<string>("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {   // Form_Open
    api.referralInvoicesOpen(week).then((r) => {
      if (!r.ok) { msg(r.message ?? "", r.title); onClose(); return; }
      setRows(r.rows); setWe(String(r.week_ending ?? ""));
    }).catch((e) => { msg(describeError(e), "Form_Load()"); onClose(); });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (!rows) return null;

  const viewInvoice = async (r: Row) => {   // cmdViewInvoice_Click
    try {
      const { blob } = await downloadFile(`/api/tracking/referral-invoices/view?week=${we}&agency_id=${r.ReferralAgencyID}`);
      if (!window.open(URL.createObjectURL(blob), "_blank")) msg("The browser blocked the report window - allow pop-ups for this site.");
    } catch (e) { msg(describeError(e), "No Data"); }
  };
  const emailAll = async () => {   // cmdEmailAllInvoices_Click
    try {
      const r = await api.referralInvoicesEmail({ week: we, confirm: false });
      if (!r.ok) { msg((r.message ?? "").replace(/\r\n/g, "\n"), r.title); return; }
      ask(r.title, (r.message ?? "").replace(/\r\n/g, "\n"), async () => {
        setBusy(true);
        try {
          const d = await api.referralInvoicesEmail({ week: we, confirm: true });
          if (d.rows) setRows(d.rows);
          msg(d.message ?? "", d.title);
        } catch (e) { msg(describeError(e), "cmdEmailAllInvoices_Click()"); } finally { setBusy(false); }
      });
    } catch (e) { msg(describeError(e), "cmdEmailAllInvoices_Click()"); }
  };
  const [y, mo, d] = we.slice(0, 10).split("-").map(Number);
  const header: Record<string, Bind | undefined> = {
    txtWeekEndingDate: { value: y ? `${mo}/${d}/${y}` : "" },
    cmdEmailAllInvoices: { disabled: busy, onClick: emailAll },
    cmdHelp: { onClick: () => openHelp("Referral Agency Invoices Sent") },
    cmdShortcuts: { onClick: () => openShortcuts("frmReferralAgencyInvoicesSent") },
  };
  const rowBinds = (r: Row): Record<string, Bind | undefined> => ({
    txtReferralAgencyInvoiceSentUserName: { value: r.ReferralAgencyInvoiceSentUserName ?? "" },
    txtIReferralAgencyInvoiceSentTimestamp: { value: generalDate(r.ReferralAgencyInvoiceSentTimestamp as string | null) },
    txtReferralAgencyInvoiceNote: { value: r.ReferralAgencyInvoiceNote ?? "" },
    txtPullDownReferralAgency: { value: r.PullDownReferralAgency ?? "" },
    txtReferralAgencyInvoiceEmail: { value: r.ReferralAgencyInvoiceEmail ?? "" },
    txtReferralAgencyInvoicePrintName: { value: r.ReferralAgencyInvoicePrintName ?? "" },
    txtReferralAgencyInvoicePositionAtCompany: { value: r.ReferralAgencyInvoicePositionAtCompany ?? "" },
    cmdViewInvoice: { onClick: () => viewInvoice(r) },
  });
  return (
    <div className="axs-overlay" onClick={onClose}>
      <div className="axf-window" role="dialog" aria-label={FORM.caption ?? "Referral Agency Invoices Sent"} onClick={(e) => e.stopPropagation()}>
        <div className="axf-titlebar"><span>{FORM.caption}</span><button type="button" aria-label="Close" className="axf-x" onClick={onClose}>✕</button></div>
        <div className="axf-scroll">
          <AccessContinuous form={FORM} binds={header} rows={rows} rowKey={(r) => String(r.ReferralAgencyWeekID)} rowBinds={rowBinds} />
        </div>
      </div>
    </div>
  );
}
