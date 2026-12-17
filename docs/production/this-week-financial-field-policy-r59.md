# Financial-field access policy of the shared password - for Ray's approval (round 59)

Principle: permission to see an employee, an assignment or a customer is **not** permission to see what the company pays, bills or earns. For the **shared password** (no individual identity) on real data these fields are withheld on every response of the website unless the owner sets `SHARED_FINANCIALS=true` (kept **false**). A withheld field keeps its name and returns `null` - never a zero - so nothing can be mistaken for a real figure. The list is explicit and lives in one file (`backend/app/financial_policy.py`); a test (`test_financial_policy_covers_every_money_column`) fails when a money-looking column of the approved schema is neither listed nor reviewed as operational. The mechanism is the same for every route, so a route added later is covered too.

## 1. Withheld (financial) - by family
| Family | Fields (approved columns and the names the API gives them) |
|---|---|
| **Employee compensation** | `PayRate`, `OTPayRate`, `TravelRate`, `BaseSalary`, `EmGrossPayroll`, `GradeChange`, payroll adjustments (`PayrollAdjustmentAmount / Note / OfficeNote`); on the main screen `pay_rate`, `gross payroll` |
| **Customer billing** | `BillRate`, `BillRateOT`, `BillRateOTMultiplier`, the pay-to-bill multipliers (customer and customer week), `LaborRateA/B From/To`, `RateJob`, `ARateQty / BRateQty / CRateQty`, `ShiftDifferential`, `ExpensePayRate`, `ExpenseBillRate`, the customer bill-rate table; on the main screen `bill_rate`, `bill_rate_ot` |
| **Invoices, revenue, margin, profit** | `InvoiceAmount`, `InvoiceTotal`, `InvoiceAdjustment (+Note)`, `OpenBalance`, `TotalByJobInvoice`, `RevenuePerYear`, `CreditLimit`, `PPELoanAmount`, `ContractAmount / BalanceOwed / TotalPayments`, `TrackMargin`, `CalcProfitMargin`, `CompanyProfitMargin`, `WccTrackingProfit`, `WccCodeProfit`, all `Revenue01-16 / RevenueTotal`, `WeekInvoices01-14 / Total`, `WeekMargin01-14`, the dashboard's invoice / payroll / margin of the week; on the main screen `invoice_amount`, `margin` |
| **Referral money** | `AgencyReferralRatePerHr`, `EmployeeReferralRatePerHr`, `AccumulatedReferral`, `TotalReferralCostPaidToAgent`, the no-tax referral cost per hour |
| **Company expense and cost** | all `CoExp…PerHr` (health, travel, vacation, holidays, schooling, tools, parking, spare), `CostPerHrWith…`, `TotalBen…`, `TotalPayroll Wcc…`, per-employee health-insurance cost, the health-policy costs (`Family / Individual / …`), workers' compensation cost rates (`WccStateRate`, `WccMLSCost`, `WccRate2015-2025`) |
**Whole reports closed** to the shared password (their content is the financial figures; 403 with the reason): Yearly Revenue, Invoices by Week, Margin by Week, Margin Calculator, WCC Rates Edit, Compare Weeks, Referral Invoices, Check Weekly Rates, the Tracking Report workbook, the Tracking Export. Already closed: Accounts Receivable, WCC Payroll / Sales Report, Vacation Hours (data not approved).
**Indirect channels closed:** the employee search ignores the rate filters (`min_rate`, `max_rate`) and rate sorting for the shared password (a filter on a hidden number would reveal it); Export View drops any column whose header names a financial field, whatever the page sent; cached search results, counts and suggestion lists are keyed by the scope so one session's figures are never served to another.

## 2. Operational (visible when the record itself is inside the approved scope)
Names, contact data in the approved columns, trade, status, grade label, hours (daily, regular, overtime, total), week ending, customer, job site, job and foreman information, job-application status, WCC code, payroll-company labels, customer contacts, notes that are not about pay, document availability.

## 3. Unavailable in this release whatever is approved (not in the approved schema / not safe)
Restricted personal columns, payroll check notes, employee advances, Vacation Hours, WCC Payroll / Sales Report, `EmployeeAdminOnly`, every write.

## 4. Ray's decision
* **Keep `SHARED_FINANCIALS=false`** (recommended; current instruction). Everything in section 1 stays withheld for anyone holding the shared password.
* If a later decision wants a smaller set shown (for example margin but not pay rates), that needs a finer switch than the single `SHARED_FINANCIALS`; it is not built because no figure has been approved.
* People with an individual identity (dormant) keep the existing `financials.view` rule.
