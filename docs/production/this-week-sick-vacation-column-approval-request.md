# Column-level approval request: Sick Hours and Vacation Hours (prepared 2026-12-13)

STATUS: NOT APPROVED. Nothing below has been requested from the office SQL Server, mapped on real data, or read. The website's approved schema stays at
85 tables / 958 columns. The columns were identified from the structure (field lists) and query text of the private Access copy only; no row of any
of these tables was opened. The website code for them exists only for demo / isolated test data (not mapped when `DATA_SOURCE` is real data).

## 1. What each Access form needs

### frmSickHoursSearch ("Sick Hours Report - All", menu Reports) - queries
- qryEmployeeSickHours_SumOfEmployeeSickHoursQuantity_All: per (EmployeeID, EmployeeSickHoursAssignYear, EmployeeSickHoursPayrollCoOnSiteID):
  Sum(EmployeeSickHoursQuantity) and Sum(IIf(EmployeeSickHoursZeroOut = True, EmployeeSickHoursQuantity, 0)); HAVING AssignYear = the Assign Year filter.
- qryEmployeeSickHours_SumOfEmployeeSickHoursQuantity_All_PY: the same for AssignYear - 1 (prior year).
- qrySickHoursSearchHolding_Update: SickHoursUsed = Nz(used); SickHoursBalance = Earned - Used; SickHoursEarnedPY / UsedPY / BalancePY;
  ZeroOutHours; TotalDollars = (PayRate + TravelRate) * (Earned - Used); OpenSickHours = IIf(Used > 0, "Yes", "No").
- Earned itself is computed from approved tblTracking hours (Int(RegularHours / 30)); PayRate = tblEmployee.BaseSalary and TravelRate =
  tblEmployee.CoExpTravelPerHr, both already approved.

### frmVacationHoursSearch ("Vacation Hours Report", menu Admin) - queries
- qryEmployee_Vacation: tblEmployee WHERE VacationHoursStartDate Is Not Null (this DEFINES which employees appear); selects EmployeeID, names, BaseSalary,
  CoExpTravelPerHr, CoExpVacationPerHr, VacationHoursStartDate, VacationHours, VacationHoursBlock.
- qryTracking_EmployeeIDSumOfHours_VacationHours(_All): tblTracking hours on or after each employee's VacationHoursStartDate.
- qryVacationHoursSearchHolding_Append(_All): VacationHoursEarned = Int(RegularHours * (1 / VacationHoursBlock)).
- qryEmployeeVacationHours_SumOfEmployeeVacationHoursQuantity(_All): per (EmployeeID, year of EmployeeVacationHoursDate, PayrollCoOnSiteID) Sum(Quantity).
- qryVacationHoursSearchHolding_Update: Used, Balance = Earned - Used, TotalDollars = (PayRate + TravelRate) * Balance, OpenVacationHours = Yes / No.

## 2. The exact columns requested (minimum set, read-only)

| Table | Column | Type | Used for |
|---|---|---|---|
| tblEmployeeSickHours | EmployeeID | Long | join to the employee |
| tblEmployeeSickHours | EmployeeSickHoursPayrollCoOnSiteID | Long | per payroll company |
| tblEmployeeSickHours | EmployeeSickHoursAssignYear | Long | year filter, prior year |
| tblEmployeeSickHours | EmployeeSickHoursQuantity | Single | hours used (summed) |
| tblEmployeeSickHours | EmployeeSickHoursZeroOut | Yes/No | zero-out hours |
| tblEmployeeVacationHours | EmployeeID | Long | join |
| tblEmployeeVacationHours | EmployeeVacationHoursPayrollCoOnSiteID | Long | per payroll company |
| tblEmployeeVacationHours | EmployeeVacationHoursDate | Date | year of the usage |
| tblEmployeeVacationHours | EmployeeVacationHoursQuantity | Single | hours used (summed) |
| tblEmployee | VacationHoursStartDate | Date | selects the employees, start of accrual |
| tblEmployee | VacationHours | Long | employee's vacation setting (shown in the holding row) |
| tblEmployee | VacationHoursBlock | Long | hours worked per 1 vacation hour |

That is 12 columns in 3 tables (tblEmployee is already approved as a table; only 3 columns are added).

## 3. Columns NOT requested (stay excluded)
- tblEmployeeSickHours: EmployeeSickHoursID, UserName, Timestamp, Date, WeekEndingPaid, Notes, AdjustmentNote, PayRate, TravelRate, TotalDollars,
  HLinkDocument, WeekEndingDate, AssignWeek (free-text notes, links to documents, pay amounts).
- tblEmployeeVacationHours: ID, UserName, Timestamp, WeekEndingPaid, Notes, AdjustmentNote, PayRate, TravelRate, TotalDollars.
- tblEmployee: ExcludeSickTime (not used by these reports), EmAddress and EmDOB (the Access holding table selects them; the website never reads them).

## 4. Sensitivity
- Hours quantities per employee and year: employment-benefit data, internal payroll, no identity number, address, birth date, bank or health content. Low-to-moderate.
- Dollar columns are computed from already-approved rates; the dollar columns of the source tables are not requested.
- Notes / adjustment notes can hold free text: excluded.
- Access to the screens follows the existing shared password. Nothing is shown to anonymous visitors.

## 5. What works today without approval and what changes after approval
- Today (real data): Sick Hours shows hours to date, earned hours, days worked, first date on the job; the used / balance / zero-out / dollar columns are
  empty (not zero) and the window says so. Vacation Hours is closed with a message naming the missing data.
- After approval: the same screens fill the remaining columns with no further design work. Required office-side steps: add the 12 columns to the export /
  sync definition (tools/prod-check/required_schema.json -> 85 tables stays 85; tblEmployeeSickHours and tblEmployeeVacationHours become tables 86 and 87 and
  the column count rises by 12 + 3), run a fresh export, compare Sick Hours and Vacation Hours totals with Access for one year, then release.
- Isolated testing is complete for the code paths (demo-only tables `tblEmployeeSickHours` / `tblEmployeeVacationHours` are mapped only when the data source is the demo
  database; they are never mapped on real data).

## 6. Decision requested from Ray
Approve (a) the 5 sick-hours columns, (b) the 4 vacation-usage columns and (c) the 3 tblEmployee columns above, each separately; the two reports can be
released independently.
