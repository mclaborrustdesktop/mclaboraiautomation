# This Week - approval requests and permission assessment (round 45, 2026-12-14)

Nothing here is requested through any system; this is the paper for the owner's decision. The approved set stays 85 tables / 958 columns until a written approval says otherwise.

## 1. Request A - one column, read-only: `tblEmployeeB.EmployeeExcludeFromReports`

| | |
|---|---|
| Column | `tblEmployeeB.EmployeeExcludeFromReports` (boolean; table `tblEmployeeB` is the 1:1 extension of `tblEmployee`; the website needs only `EmployeeID` and this flag) |
| What it is | The office's "leave this employee out of the payroll / headcount reports" switch. Access copies the flagged `EmployeeID`s into `tblEmployeeExcludeFromReports` (`EmployeeExcludeFromReports_Fill`) and deletes them from the report data (`_DeleteData`). |
| Why it is needed | Without it the numbers of **Full-Time Employees by Month** differ from Access (flagged employees would be counted), so that form stays closed on real data. The WCC Payroll Report by Customer needs the same flag. |
| How the website would use it | Server-side filter only: `WHERE EmployeeExcludeFromReports = true` yields a set of employee ids that is removed from the aggregates. The flag is never returned to the browser, never shown, never exported. |
| Sensitivity | Low to moderate: it reveals only that an employee is hidden from reports (reason unknown). No personal details. |
| Scope | Read-only; 1 column (+ the join key `EmployeeID` which is already approved on `tblEmployee`). No other column of `tblEmployeeB` is requested. |
| Safeguards | The synchronisation account stays read-only; the column is added to the mirror's approved list (`config.UNAUTHORIZED_FIELDS` entry removed) and to `required_schema.json` in the same change, with the schema count going 958 -> 959; `tblEmployeeB` is mapped read-only. |
| If refused | The form stays closed with its explanatory message. Nothing else depends on it. |
| Verified without it | Isolated data: Access ran the holding queries and the website matches 12 / 12 rows (`tools/access-compare`). |

## 2. Request B - Seamus Lien Summary: field-level dependency and sensitivity (no blanket access requested)

The report (`rptSeamusLienSummaryReport`, menu "Seamus Lien Summary") lists the jobs that have an unpaid balance on an open QuickBooks invoice together with which Notice of Intent (NOI) / Notice of Commencement (NOC) documents exist for the customer, the general contractor and the owner.

| Source (Access query) | Table.column | Used for | Approved today | Sensitivity | Smallest acceptable form of access |
|---|---|---|---|---|---|
| `_AppendJUB` | `tblQBOpenInvoices.InvoiceNum`, `.InvoiceYear`, `.CustomerID` | join: which customer weeks have an open (unpaid) invoice | no (table absent) | Medium (financial status of a customer) - **no balance or amount column is needed** | the three key columns only |
| `_Append` | `tblProject.NOICustomerDocHLink`, `NOICustomerDocCMTrackerHLink`, `NOIGCDocHLink`, `NOIGCDocCMTrackerHLink`, `NOIOwnerDocHLink`, `NOIOwnerDocCMTrackerHLink` and the six `NOC...` twins | only `Is Null` -> prints "X" | no | Low content, but the values are file-server paths | **a derived yes / no per column** produced in the office export (the path text is not needed and should not be copied) |
| `_Append` | `tblProject.ProjectOwnerID` | join to the owner | no | Low | the id |
| `_Append` | `tblProjectOwners.ProjectOwnerID`, `ProjectOwnerName`, `ProjectOwnerStreet`, `ProjectOwnerStateCityID`, `ProjectOwnerZip` | owner name and address printed on the report | no (table absent) | Medium: a property owner can be a private person | name + address only, for projects with an unpaid balance; or approve as "business contact data" like the other contact tables |
| `_Append` | `tblPullDownGeneralContractors.PullDownGeneralContractorStreet`, `...StateCityID`, `...Zip` | general contractor address | partly (name approved) | Low (business address) | these three columns |
| `_Append` | `tblPullDownStateCities.City`, `.StateID`, `.PullDownStateCityID`; `tblPullDownStates.PullDownState`, `.PullDownStateID` | lookup of city / state names | tables approved, check the columns | Low | lookup columns only |
| `_Append` | `tblCustomer.Address` | customer address | no | Low to medium | one column |

Not requested: any payment, bank, tax or QuickBooks amount column; any employee data. The report is a read-only listing; there is no write path.

## 3. Payroll-company permission filtering

**What Access does.** `qryPayrollCoOnSitePermissions` returns the payroll companies listed for the signed-in office staff member in `tblPayrollCoOnSitePermissions`; the Access forms that use it INNER JOIN their data to it, so a staff member without a row never sees that payroll company's rows (no row at all = no data).

**What the website does now (this round).** The permission join is applied, with the signed-in staff identity, in every Access location that uses it and that the website has built:

| Form / report | Applied |
|---|---|
| Check Weekly Rates (`qryCheckWeeklyRatesSearchHolding_Append`) | yes (rows and the payroll-company dropdown) |
| Employee Hours By Week / By Month (`FillEmployeeHoursBy*NumData`) | yes (rows and dropdown) |
| Full-Time Employees by Month (`FillFullTimeEmployeesByMonthSearchHolding`) | yes (rows and dropdown) |
| Employees On Site per Week (`frmEmployeesOnSitePerWeekSearch` fill) | yes |
| WCC Payroll Report by Customer, Employee Quick Search payroll companies | already applied in earlier rounds |
| `frmLogin` / `Module1` references | account selection, not a data filter |

Tests: `test_payroll_company_permissions_limit_the_hours_rates_and_full_time_forms` removes a payroll company from every permission row and then all rows and asserts the rows and the dropdowns shrink accordingly; on the real-data mirror (13 payroll companies, 11 permitted for the rehearsal staff member) every row and every dropdown entry of those forms is inside the permitted set.

**The remaining exposure (needs a decision, not a code change).** With the shared site password the website cannot tell people apart: every visitor acts as the staff record named in `SITE_DEFAULT_USER` (unless a Cloudflare Access identity is present, which always wins and is audited). So the effective permission of everybody who knows the password is the permission set of that one staff record. Options for the owner:
1. Make `SITE_DEFAULT_USER` a dedicated, least-privilege staff record whose `tblPayrollCoOnSitePermissions` rows list only the payroll companies the whole office may see (nothing is shown that this record cannot see in Access).
2. Move to individual sign-in (Cloudflare Access identity or the user-name mode) so each person gets their own permission rows; recommended before financial or employee-level forms are opened to wider use.
3. Keep as is for the closed office group (current behaviour, documented).

Salesman visibility rules (`SeeCustomer`, `SeePayrollCo` of `qryContractWithPermissions`, `GetPullDownSalesmanSeeCustomersID`) are separate; they are described in the code comments of `tracking.py` and are likewise tied to the staff identity above.

Restricted features remain blocked: the 37 restricted entries, Seamus Lien Summary, Full-Time Employees by Month on real data. Production write-back remains OFF (`SITE_MODE=search-only`; every write route answers 423 on the real-data mirror).
