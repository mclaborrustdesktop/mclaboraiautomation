"use client";

/* frmCustomerMenu ("Customer Menu", This Week's cmdCustomerMenu -> FillCustomerMenu(txtAssignWeek, txtAssignYear)).
 * Drawn from the form's SaveAsText geometry: a continuous form of tblCustomerMenu rows, six customers per row (cells
 * n = 1..6 with txtPayrollCoInitials / txtCustBusName / txtPlaceholders / txtCompanyProfitMargin (Percent) /
 * txtAllHoursIn ("X")). The name's back colour is the CustColorFlag conditional format (Orange #FFC20E, Green #22B14C,
 * Blue #53B9FF, Red #F68A8F); the initials take the payroll company's colour. A single click on a name runs
 * OpenTracking (the customer loads in This Week). Header: All Placeholders, the Contract With 4 / 8 counts, Refresh from
 * Tracking, Reset Customer Colors (PassCode, then "Reset Customer Colors?"). */
import { openHelp, openShortcuts } from "./axHelp";
import { useCallback, useEffect, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow, axFormat } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { CustomerSetupView, JobAppStatusView } from "./CustomerMenuPopups";

/** SettingsFE.ShowAlerts is a per-PC front-end setting; on the website it is per browser (on unless turned off). */
const showAlerts = () => { try { return localStorage.getItem("tw.showAlerts") !== "0"; } catch { return true; } };

const FORM = FORMS.frmCustomerMenu;
const DET = FORM.sections.find((s) => s.kind === "Section")!;
const CTL = new Map(DET.controls.map((c) => [c.n, c]));
const FLAG: Record<string, string> = { Orange: "#FFC20E", Green: "#22B14C", Blue: "#53B9FF", Red: "#F68A8F" };
type Menu = Awaited<ReturnType<typeof api.customerMenu>>;

export default function CustomerMenu({ week, hidden, onClose, msg, ask, askPass, onOpenTracking }: {
  week: string; hidden?: boolean; onClose: () => void; msg: (t: string, title?: string) => void;
  ask: (title: string, text: string, onYes: () => void) => void;
  askPass: (failTitle: string, run: (code: string) => void) => void;
  onOpenTracking: (customerId: number) => void;
}) {
  const [data, setData] = useState<Menu | null>(null);
  const [popups, setPopups] = useState<("setup" | "jobapp")[]>([]);   // opened one after the other (acDialog)
  const fill = useCallback(async (from: "open" | "refresh" | "none" = "none") => {   // FillCustomerMenu + Requery + txtAllPlaceholders
    try {
      const r = await api.customerMenu(week);
      if (r.ok === false) { msg(r.message ?? "", r.title); onClose(); return; }   // not set up as a salesman: the menu does not open
      setData(r);
      // cmdCustomerMenu_Click (under ShowAlerts): Customer Setup, then Job App Status; cmdRefreshFromTracking: Customer Setup only.
      // frmCustomerSetUpView.Form_Open cancels when it has no rows; the Job App Status view opens even when empty.
      const q: ("setup" | "jobapp")[] = [];
      if ((from === "refresh" || showAlerts()) && r.show_setup && (r.setup?.length ?? 0) > 0) q.push("setup");
      if (from === "open" && showAlerts() && r.show_job_app) q.push("jobapp");
      setPopups(q);
    } catch (e) { msg(describeError(e)); }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [week, msg]);
  useEffect(() => { void fill("open"); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rows: Menu["customers"][] = [];
  (data?.customers ?? []).forEach((c, i) => { if (i % 6 === 0) rows.push([]); rows[rows.length - 1].push(c); });
  const cell = (name: string) => CTL.get(name);
  const d = new Date(`${week}T00:00:00`);

  const grid = (
    <div style={{ position: "relative" }} aria-label="Customer Menu customers">
      {rows.map((r, k) => (
        <div key={k} style={{ position: "relative", height: DET.h, background: DET.back }}>
          {r.map((c, i) => {
            const n = i + 1;
            const at = (base: string) => { const x = cell(`${base}${n}`); return x ? { position: "absolute" as const, left: x.x, top: x.y, width: x.w, height: x.h } : { display: "none" }; };
            const box = { border: "1px solid #c0c0c0", boxSizing: "border-box" as const, overflow: "hidden", whiteSpace: "nowrap" as const, padding: "0 2px",
                          font: "11pt Calibri, Carlito, sans-serif", display: "flex", alignItems: "center" };
            return (
              <div key={c.CustomerID}>
                <div data-ax={`txtPayrollCoInitials${n}`} style={{ ...at("txtPayrollCoInitials"), ...box, background: c.PayrollCoColor ?? "#fff", color: c.PayrollCoFore ?? "#000" }}>{c.PayrollCoInitials ?? ""}</div>
                <div data-ax={`txtCustBusName${n}`} role="button" tabIndex={0} title={c.CustBusName ?? ""}
                     onClick={() => onOpenTracking(c.CustomerID)}
                     style={{ ...at("txtCustBusName"), ...box, cursor: "pointer", whiteSpace: "normal", lineHeight: 1.05, color: "#000",
                              background: FLAG[c.CustColorFlag ?? ""] ?? "#fff" }}>{c.CustBusName}</div>
                <div data-ax={`txtPlaceholders${n}`} style={{ ...at("txtPlaceholders"), ...box }}>{c.Placeholders ?? ""}</div>
                <div data-ax={`txtCompanyProfitMargin${n}`} style={{ ...at("txtCompanyProfitMargin"), ...box, justifyContent: "flex-end" }}>
                  {c.CompanyProfitMargin == null ? "" : axFormat(c.CompanyProfitMargin, "Percent")}</div>
                <div data-ax={`txtAllHoursIn${n}`} style={{ ...at("txtAllHoursIn"), ...box, justifyContent: "center" }}>{c.AllHoursIn ? "X" : ""}</div>
              </div>);
          })}
        </div>))}
    </div>
  );

  const pc = (k: number) => data?.counts[k];
  const binds: Record<string, Bind | undefined> = {
    txtAllPlaceholders: { value: data?.all_placeholders ?? "", fg: "#ff0000", fw: 700 },
    lblPayrollCoInitials1: { cap: pc(0)?.initials ?? "", bg: pc(0)?.back ?? undefined, fg: pc(0)?.fore ?? undefined },
    txtCount1: { value: pc(0)?.count ?? "" },
    lblPayrollCoInitials2: { cap: pc(1)?.initials ?? "", bg: pc(1)?.back ?? undefined, fg: pc(1)?.fore ?? undefined },
    txtCount2: { value: pc(1)?.count ?? "" },
    cmdRefreshFromTracking: { onClick: () => void fill("refresh") },
    cmdResetCustomerColors: { onClick: () => askPass("Reset Customer Colors", (code) =>
      ask("Reset Customer Colors?", `This will clear the colors for ALL of the customers for the week ending ${d.getMonth() + 1}/${d.getDate()}/${d.getFullYear()}.  Continue?`,
        async () => { try { await api.customerMenuResetColors(week, code); fill(); } catch (e) { msg(describeError(e), "Reset Customer Colors"); } })) },
    cmdHelp: { onClick: () => openHelp("Customer Menu") },
  };

  if (hidden) return null;
  const next = () => setPopups((p) => p.slice(1));
  return (<>
    <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Customer Menu"} sections={["FormHeader"]}>
      {grid}
    </AccessWindow>
    {popups[0] === "setup" && <CustomerSetupView rows={data?.setup ?? []} onClose={next} msg={msg} />}
    {popups[0] === "jobapp" && <JobAppStatusView week={week} onClose={next} msg={msg} />}
  </>);
}
