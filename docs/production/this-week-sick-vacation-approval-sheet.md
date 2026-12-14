# Authorization sheet: 12 columns for Sick Hours and Vacation Hours (2026-12-14)

NOT APPROVED. Nothing has been requested from the office SQL Server, added to the export, mapped on real data or read. Details, queries and calculations:
`this-week-sick-vacation-column-approval-request.md`. Each block can be approved separately; the two reports release independently.

## A. Sick Hours report - 5 columns of `tblEmployeeSickHours` (completes Used, Balance, Prior Year, Zero-Out, Total Dollars and Open Sick Hours)
| # | Table.Column | Type | Used for | Sensitivity |
|---|---|---|---|---|
| 1 | tblEmployeeSickHours.EmployeeID | Long | joins the hours to the employee | key only |
| 2 | tblEmployeeSickHours.EmployeeSickHoursPayrollCoOnSiteID | Long | hours per payroll company | key only |
| 3 | tblEmployeeSickHours.EmployeeSickHoursAssignYear | Long | year filter and prior year | not sensitive |
| 4 | tblEmployeeSickHours.EmployeeSickHoursQuantity | Single | sick hours used (summed) | internal payroll benefit data |
| 5 | tblEmployeeSickHours.EmployeeSickHoursZeroOut | Yes/No | zero-out hours | internal payroll data |

## B. Vacation Hours report - 4 columns of `tblEmployeeVacationHours`
| # | Table.Column | Type | Used for | Sensitivity |
|---|---|---|---|---|
| 6 | tblEmployeeVacationHours.EmployeeID | Long | join | key only |
| 7 | tblEmployeeVacationHours.EmployeeVacationHoursPayrollCoOnSiteID | Long | per payroll company | key only |
| 8 | tblEmployeeVacationHours.EmployeeVacationHoursDate | Date | year of the usage | not sensitive |
| 9 | tblEmployeeVacationHours.EmployeeVacationHoursQuantity | Single | vacation hours used (summed) | internal payroll benefit data |

## C. Vacation Hours report - 3 columns of `tblEmployee` (already an approved table)
| # | Table.Column | Type | Used for | Sensitivity |
|---|---|---|---|---|
| 10 | tblEmployee.VacationHoursStartDate | Date | selects the employees on the report and starts accrual | internal HR setting |
| 11 | tblEmployee.VacationHours | Long | the employee's vacation setting (shown) | internal HR setting |
| 12 | tblEmployee.VacationHoursBlock | Long | hours worked per 1 vacation hour | internal HR setting |

Vacation Hours needs ALL of B and C (the report is closed until then). Sick Hours needs only A.

## Explicitly NOT requested
Notes, AdjustmentNote, HLinkDocument, UserName, Timestamp, PayRate, TravelRate, TotalDollars, WeekEndingPaid, ID, WeekEndingDate and AssignWeek of the two hours tables (free text, document links, pay amounts);
`tblEmployee.ExcludeSickTime`; EmAddress and EmDOB. The reports use pay rates that are already approved (tblEmployee.BaseSalary, CoExpTravelPerHr, CoExpVacationPerHr).

## What happens after approval (nothing is done before)
Add the columns to the export list and `required_schema.json` (85 -> 87 tables, 958 -> 970 columns), a normal release, one export, and a comparison of the Sick Hours and Vacation Hours totals with Access for one year before the screens are called verified.
The screens are already built and tested on isolated data against the office's Access query logic (Sick Hours: 345 / 345 rows, 0 differences).

## Decision
| Block | Approve | Deny |
|---|---|---|
| A (Sick Hours, 5 columns) | [ ] | [ ] |
| B (Vacation usage, 4 columns) | [ ] | [ ] |
| C (tblEmployee vacation settings, 3 columns) | [ ] | [ ] |

Name / date: ______________________
