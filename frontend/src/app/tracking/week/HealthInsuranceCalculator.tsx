"use client";

/* frmHealthInsuranceCalculator (acDialog from frmOfficeStaffNotes txtHealthN double-click, OpenArgs "frmOfficeStaffNotes|N").
 * Reads only the company's health-plan price list (tblPullDownHealthInsurancePolicies) - no employee data. Form_Load copies the
 * calculator's Pay Rate / State / Contract With / Wcc Desc (all Locked here), Average Hrs = 160, and the policy + type chosen last
 * time; CalculateQuote per type (server, RoundToLarger); the four Select boxes are exclusive; Transfer Costs writes Health =
 * Nz(Company Cost / Hour of the checked type, 0), the policy and the boxes back, then CalculateMarginN, and closes. */
import { useEffect, useState } from "react";
import { api, describeError } from "@/lib/api";
import { AccessWindow } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

const FORM = FORMS.frmHealthInsuranceCalculator;
export const HEALTH_TYPES = ["Family", "Individual", "IndividualAndSpouse", "IndividualAndChild"] as const;
export type HealthType = (typeof HEALTH_TYPES)[number];
export type HealthSel = { policyId: number | null; checked: HealthType | null };
type Policy = Awaited<ReturnType<typeof api.healthPolicies>>[number];
type Quote = Awaited<ReturnType<typeof api.healthQuote>>;

const locked = (t: string): Bind => ({ selected: "v", options: [{ value: "v", label: t }], disabled: true });
const cur = (v: number | null | undefined) => v == null ? "" : v < 0 ? `($${Math.abs(v).toFixed(2)})` : `$${v.toFixed(2)}`;

export default function HealthInsuranceCalculator({ calcNum, payRate, state, contractWith, wccDesc, wccRate, sel, onTransfer, onClose, msg, ask }: {
  calcNum: number; payRate: number | null; state: string; contractWith: string; wccDesc: string; wccRate: number | null; sel: HealthSel;
  onTransfer: (health: number, sel: HealthSel) => void; onClose: () => void; msg: (t: string, title?: string) => void;
  ask: (a: { title: string; text: string; onYes: () => void }) => void;
}) {
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [policyId, setPolicyId] = useState<number | null>(sel.policyId);
  const [checked, setChecked] = useState<HealthType | null>(sel.checked);
  const [q, setQ] = useState<Quote | null>(null);
  useEffect(() => { api.healthPolicies().then(setPolicies).catch((e) => msg(describeError(e), "Form_Load()")); // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {   // cboWccDesc_AfterUpdate / cboHealthInsurancePolicyID_AfterUpdate -> CalculateQuote
    api.healthQuote({ pay_rate: payRate, wcc_tracking: wccRate, policy_id: policyId }).then(setQ).catch((e) => msg(describeError(e), "CalculateQuote()"));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [policyId]);
  const pol = policies.find((p) => p.id === policyId) ?? null;
  const transfer = () => {   // cmdTransferCosts_Click
    if (!checked) { msg("Please select the type of policy before attempting to transfer costs.", "Cannot Transfer Costs"); return; }
    ask({ title: "Transfer Costs?", text: `This will overwrite any existing value for Health on the Margin Calculator ${calcNum}.  Continue?`, onYes: () => {
      onTransfer(q?.types[checked]?.cost_per_hr ?? 0, { policyId, checked });
      onClose();
    } });
  };
  const b: Record<string, Bind | undefined> = {
    txtPayRateBeforeHealthIns: { value: cur(payRate) },
    txtAverageHoursPerMonth: { value: "160.00" },
    cboSiteStateID: locked(state),            // the three combos are Locked: copied from the Margin Calculator
    cboContractWith_PayrollCoID: locked(contractWith),
    cboWccDesc: locked(wccDesc),
    txtWccTracking: { value: wccRate == null ? "" : wccRate.toFixed(2) },
    txtOverhead: { value: q?.overhead == null ? "" : q.overhead.toFixed(4) },
    cboHealthInsurancePolicyID: { selected: policyId == null ? "" : String(policyId), onSelect: (v) => setPolicyId(v ? Number(v) : null),
      options: [{ value: "", label: "" }, ...policies.map((p) => ({ value: String(p.id), label: [p.initials, p.desc, p.legal_name].filter(Boolean).join("   ") }))],
      listCols: { widths: [48, 192, 192], listWidth: 432, rows: policies.map((p) => ({ value: String(p.id), cells: [p.initials ?? "", p.desc ?? "", p.legal_name ?? ""] })) } },
    txtPolicyDesc: { value: pol?.desc ?? "" },
    txtPolicyLegalName: { value: pol?.legal_name ?? "" },
    txtPolicyContractWith_PayrollCoID: { value: pol?.contract_with ?? "" },
    cmdTransferCosts: { onClick: transfer },
  };
  for (const t of HEALTH_TYPES) {
    const r = q?.types[t];
    b[`txtPolicyCost${t}`] = { value: cur(r?.cost) };
    b[`txtCompanyCostPerHr${t}`] = { value: cur(r?.cost_per_hr) };
    b[`txtDeductionInPayRate${t}`] = { value: cur(r?.deduction) };
    b[`txtPayRateBeforeHealthIns${t}`] = { value: cur(payRate) };
    b[`txtPayRateAfterHealthIns${t}`] = { value: cur(r?.after) };
    b[`chkPolicySelected${t}`] = { checked: checked === t, onCheck: (v) => setChecked(v ? t : (checked === t ? null : checked)) };   // exclusive
  }
  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 1750 }}>
      <AccessWindow form={FORM} binds={b} onClose={onClose} title={FORM.caption ?? "Health Insurance Calculator"} />
    </div>
  );
}
