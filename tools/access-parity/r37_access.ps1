# Round 37: run the office's Access query logic (exported SQL, literals for the form references) on a LOCAL Access file filled with the isolated test data.
# The file is created here (never the office database); no linked table exists in it.
$ErrorActionPreference = "Stop"
$sp = "C:\Users\COMP-2~1\AppData\Local\Temp\claude\c79ecebb85dd6a27\a6491d1f-db4f-4744-95dd-fe8771892316\scratchpad"
$data = Get-Content (Join-Path $sp "r37_data.json") -Raw | ConvertFrom-Json
$file = Join-Path $sp ("r37_test_" + (Get-Date -Format "HHmmss") + ".accdb")
$app = New-Object -ComObject Access.Application
function Lit($v, $kind) {
  if ($null -eq $v -or "$v" -eq "") { return "Null" }
  switch ($kind) {
    "d" { $x = [datetime]::Parse("$v"); return "#" + $x.ToString("M/d/yyyy", [Globalization.CultureInfo]::InvariantCulture) + "#" }
    "t" { $x = [datetime]::Parse("$v"); return "#" + $x.ToString("M/d/yyyy HH:mm:ss", [Globalization.CultureInfo]::InvariantCulture) + "#" }
    "s" { return "'" + ("$v" -replace "'", "''") + "'" }
    "b" { if ($v -eq $true -or "$v" -eq "True") { return "True" } else { return "False" } }
    default { return ([double]$v).ToString([Globalization.CultureInfo]::InvariantCulture) }
  }
}
try {
  $app.AutomationSecurity = 3; $app.Visible = $false
  $app.NewCurrentDatabase($file); $db = $app.CurrentDb()
  $db.Execute("CREATE TABLE tblTracking (TrackingID LONG, EmployeeID LONG, PayrollCoOnSiteID LONG, CustomerID LONG, CustomerBusName TEXT(100), AssignYear LONG, AssignWeek LONG, WeekEndingDate DATETIME, ExpenseTypeID LONG, TotalHours DOUBLE, RegularHours DOUBLE, OvertimeHours DOUBLE, InvoiceAmount CURRENCY, WccTrackingProfit DOUBLE, SatHours DOUBLE, SunHours DOUBLE, MonHours DOUBLE, TueHours DOUBLE, WedHours DOUBLE, ThuHours DOUBLE, FriHours DOUBLE)")
  $db.Execute("CREATE TABLE tblCustomerWeeks (CustomerWeekID LONG, CustomerID LONG, AssignWeek LONG, AssignYear LONG, WeekEndingDate DATETIME, InvoiceNum TEXT(20), CustomerWeekSalesmanID LONG, InvoiceSentUserName TEXT(50), InvoiceSentTimestamp DATETIME)")
  $db.Execute("CREATE TABLE tblCustomer (CustomerID LONG, InvoiceNote MEMO)")
  $db.Execute("CREATE TABLE tblPullDownSalesman (PullDownSalesmanID LONG, PullDownSalesmanFName TEXT(50), PullDownSalesmanLName TEXT(50))")
  $db.Execute("CREATE TABLE tblEmployeeSickHours (EmployeeID LONG, EmployeeSickHoursPayrollCoOnSiteID LONG, EmployeeSickHoursAssignYear LONG, EmployeeSickHoursQuantity SINGLE, EmployeeSickHoursZeroOut YESNO)")
  foreach ($r in $data.tracking) {
    $cols = "TrackingID,EmployeeID,PayrollCoOnSiteID,CustomerID,CustomerBusName,AssignYear,AssignWeek,WeekEndingDate,ExpenseTypeID,TotalHours,RegularHours,OvertimeHours,InvoiceAmount,WccTrackingProfit,SatHours,SunHours,MonHours,TueHours,WedHours,ThuHours,FriHours"
    $v = @((Lit $r.TrackingID n),(Lit $r.EmployeeID n),(Lit $r.PayrollCoOnSiteID n),(Lit $r.CustomerID n),(Lit $r.CustomerBusName s),(Lit $r.AssignYear n),(Lit $r.AssignWeek n),(Lit $r.WeekEndingDate d),(Lit $r.ExpenseTypeID n),(Lit $r.TotalHours n),(Lit $r.RegularHours n),(Lit $r.OvertimeHours n),(Lit $r.InvoiceAmount n),(Lit $r.WccTrackingProfit n),(Lit $r.SatHours n),(Lit $r.SunHours n),(Lit $r.MonHours n),(Lit $r.TueHours n),(Lit $r.WedHours n),(Lit $r.ThuHours n),(Lit $r.FriHours n)) -join ","
    $db.Execute("INSERT INTO tblTracking ($cols) VALUES ($v)")
  }
  foreach ($r in $data.customerweeks) {
    $v = @((Lit $r.CustomerWeekID n),(Lit $r.CustomerID n),(Lit $r.AssignWeek n),(Lit $r.AssignYear n),(Lit $r.WeekEndingDate d),(Lit $r.InvoiceNum s),(Lit $r.CustomerWeekSalesmanID n),(Lit $r.InvoiceSentUserName s),(Lit $r.InvoiceSentTimestamp t)) -join ","
    $db.Execute("INSERT INTO tblCustomerWeeks (CustomerWeekID,CustomerID,AssignWeek,AssignYear,WeekEndingDate,InvoiceNum,CustomerWeekSalesmanID,InvoiceSentUserName,InvoiceSentTimestamp) VALUES ($v)")
  }
  foreach ($r in $data.customer) { $db.Execute("INSERT INTO tblCustomer (CustomerID,InvoiceNote) VALUES ($(Lit $r.CustomerID n),$(Lit $r.InvoiceNote s))") }
  foreach ($r in $data.salesman) { $db.Execute("INSERT INTO tblPullDownSalesman VALUES ($(Lit $r.PullDownSalesmanID n),$(Lit $r.PullDownSalesmanFName s),$(Lit $r.PullDownSalesmanLName s))") }
  foreach ($r in $data.sick) { $db.Execute("INSERT INTO tblEmployeeSickHours VALUES ($(Lit $r.EmployeeID n),$(Lit $r.EmployeeSickHoursPayrollCoOnSiteID n),$(Lit $r.EmployeeSickHoursAssignYear n),$(Lit $r.EmployeeSickHoursQuantity n),$(Lit $r.EmployeeSickHoursZeroOut b))") }
  $Y = $data.year; $AW = $data.aw; $AY = $data.ay
  $out = @{}
  # --- qryTracking_EmployeeIDSumOfHours_SickHours_All (DateFromWeek(AssignYear, AssignWeek, 6) = the week's Friday = WeekEndingDate; GetSickHoursStartDate() = 7/1/2015; the year filter as a literal)
  $q1 = "SELECT tblTracking.EmployeeID, tblTracking.AssignYear, tblTracking.PayrollCoOnSiteID, Sum(tblTracking.TotalHours) AS SumOfTotalHours, Sum(tblTracking.RegularHours) AS SumOfRegularHours, Sum(tblTracking.OvertimeHours) AS SumOfOvertimeHours FROM tblTracking WHERE (((tblTracking.WeekEndingDate)>=#7/1/2015#) AND ((tblTracking.ExpenseTypeID) Is Null)) GROUP BY tblTracking.EmployeeID, tblTracking.AssignYear, tblTracking.PayrollCoOnSiteID HAVING (((tblTracking.AssignYear)=$Y))"
  $db.CreateQueryDef("qrySums", $q1) | Out-Null
  $q2 = "SELECT tblEmployeeSickHours.EmployeeID, tblEmployeeSickHours.EmployeeSickHoursAssignYear, tblEmployeeSickHours.EmployeeSickHoursPayrollCoOnSiteID, Sum(tblEmployeeSickHours.EmployeeSickHoursQuantity) AS SumOfEmployeeSickHoursQuantity, Sum(IIf([EmployeeSickHoursZeroOut]=True,[EmployeeSickHoursQuantity],0)) AS SumOfEmployeeSickHoursZeroOut FROM tblEmployeeSickHours GROUP BY tblEmployeeSickHours.EmployeeID, tblEmployeeSickHours.EmployeeSickHoursAssignYear, tblEmployeeSickHours.EmployeeSickHoursPayrollCoOnSiteID HAVING (((tblEmployeeSickHours.EmployeeSickHoursAssignYear)=$Y))"
  $db.CreateQueryDef("qryUsed", $q2) | Out-Null
  $q2b = "SELECT tblEmployeeSickHours.EmployeeID, CLng($Y) AS EmployeeSickHoursAssignYear, tblEmployeeSickHours.EmployeeSickHoursPayrollCoOnSiteID, Sum(tblEmployeeSickHours.EmployeeSickHoursQuantity) AS SumOfEmployeeSickHoursQuantity FROM tblEmployeeSickHours WHERE (((tblEmployeeSickHours.EmployeeSickHoursAssignYear)=$Y-1)) GROUP BY tblEmployeeSickHours.EmployeeID, tblEmployeeSickHours.EmployeeSickHoursPayrollCoOnSiteID"
  $db.CreateQueryDef("qryUsedPY", $q2b) | Out-Null
  $q2c = "SELECT tblTracking.EmployeeID, CLng($Y) AS AssignYear, tblTracking.PayrollCoOnSiteID, Sum(tblTracking.RegularHours) AS SumOfRegularHours FROM tblTracking WHERE (((tblTracking.WeekEndingDate)>=#7/1/2015#) AND ((tblTracking.ExpenseTypeID) Is Null) AND ((tblTracking.AssignYear)=$Y-1)) GROUP BY tblTracking.EmployeeID, tblTracking.PayrollCoOnSiteID"
  $db.CreateQueryDef("qrySumsPY", $q2c) | Out-Null
  $q3 = "SELECT qrySums.EmployeeID, qrySums.PayrollCoOnSiteID, qrySums.AssignYear, qrySums.SumOfTotalHours, qrySums.SumOfRegularHours, qrySums.SumOfOvertimeHours, Int([qrySums].[SumOfRegularHours]*(1/30)) AS SickHoursEarned, Nz(qryUsed.SumOfEmployeeSickHoursQuantity,0) AS SickHoursUsed, Nz(qryUsed.SumOfEmployeeSickHoursZeroOut,0) AS ZeroOutHours, Int(Nz([qrySumsPY].[SumOfRegularHours],0)*(1/30)) AS SickHoursEarnedPY, Nz(qryUsedPY.SumOfEmployeeSickHoursQuantity,0) AS SickHoursUsedPY FROM ((qrySums LEFT JOIN qryUsed ON (qrySums.AssignYear = qryUsed.EmployeeSickHoursAssignYear) AND (qrySums.EmployeeID = qryUsed.EmployeeID) AND (qrySums.PayrollCoOnSiteID = qryUsed.EmployeeSickHoursPayrollCoOnSiteID)) LEFT JOIN qrySumsPY ON (qrySums.EmployeeID = qrySumsPY.EmployeeID) AND (qrySums.AssignYear = qrySumsPY.AssignYear) AND (qrySums.PayrollCoOnSiteID = qrySumsPY.PayrollCoOnSiteID)) LEFT JOIN qryUsedPY ON (qrySums.EmployeeID = qryUsedPY.EmployeeID) AND (qrySums.AssignYear = qryUsedPY.EmployeeSickHoursAssignYear) AND (qrySums.PayrollCoOnSiteID = qryUsedPY.EmployeeSickHoursPayrollCoOnSiteID)"
  $db.CreateQueryDef("qrySick", $q3) | Out-Null
  # --- days worked (qryTracking_EmployeeIDWorkDaysByWeek_SickHours_All + qryTrackingEmployeeIDSumOfWorkDaysByYear_Append_SickHours_All)
  $q4 = "SELECT tblTracking.EmployeeID, tblTracking.PayrollCoOnSiteID, tblTracking.AssignYear, tblTracking.AssignWeek, IIf(Sum([SatHours])>0,1,0)+IIf(Sum([SunHours])>0,1,0)+IIf(Sum([MonHours])>0,1,0)+IIf(Sum([TueHours])>0,1,0)+IIf(Sum([WedHours])>0,1,0)+IIf(Sum([ThuHours])>0,1,0)+IIf(Sum([FriHours])>0,1,0) AS WorkDays FROM tblTracking WHERE (((tblTracking.WeekEndingDate)>=#7/1/2015#) AND ((tblTracking.ExpenseTypeID) Is Null)) GROUP BY tblTracking.EmployeeID, tblTracking.PayrollCoOnSiteID, tblTracking.AssignYear, tblTracking.AssignWeek HAVING (((tblTracking.AssignYear) Like ($Y)))"
  $db.CreateQueryDef("qryWork", $q4) | Out-Null
  $q5 = "SELECT qryWork.EmployeeID, qryWork.PayrollCoOnSiteID, qryWork.AssignYear, Sum(qryWork.WorkDays) AS SumOfWorkDays FROM qryWork GROUP BY qryWork.EmployeeID, qryWork.PayrollCoOnSiteID, qryWork.AssignYear"
  $db.CreateQueryDef("qryDays", $q5) | Out-Null
  # --- qryIAndTSearchHolding_AppendByWeek (the SELECT of the office query; form references as literals)
  $q6 = "SELECT tblTracking.CustomerID, tblTracking.CustomerBusName, tblCustomerWeeks.AssignWeek, tblCustomerWeeks.AssignYear, tblCustomerWeeks.WeekEndingDate, Sum(tblTracking.InvoiceAmount) AS Total, tblCustomerWeeks.InvoiceNum, [PullDownSalesmanFName] & "" "" & [PullDownSalesmanLName] AS Salesman, IIf(Sum([InvoiceAmount])=0,Null,Sum([WccTrackingProfit])/Sum([InvoiceAmount])) AS Margin, First(tblCustomer.InvoiceNote) AS FirstOfInvoiceNote, tblCustomerWeeks.InvoiceSentUserName, tblCustomerWeeks.InvoiceSentTimestamp FROM ((tblTracking INNER JOIN tblCustomerWeeks ON (tblTracking.WeekEndingDate = tblCustomerWeeks.WeekEndingDate) AND (tblTracking.CustomerID = tblCustomerWeeks.CustomerID)) INNER JOIN tblCustomer ON tblTracking.CustomerID = tblCustomer.CustomerID) LEFT JOIN tblPullDownSalesman ON tblCustomerWeeks.CustomerWeekSalesmanID = tblPullDownSalesman.PullDownSalesmanID GROUP BY tblTracking.CustomerID, tblTracking.CustomerBusName, tblCustomerWeeks.AssignWeek, tblCustomerWeeks.AssignYear, tblCustomerWeeks.WeekEndingDate, tblCustomerWeeks.InvoiceNum, [PullDownSalesmanFName] & "" "" & [PullDownSalesmanLName], tblCustomerWeeks.InvoiceSentUserName, tblCustomerWeeks.InvoiceSentTimestamp HAVING (((tblCustomerWeeks.AssignWeek)=$AW) AND ((tblCustomerWeeks.AssignYear)=$AY)) ORDER BY tblTracking.CustomerBusName, tblCustomerWeeks.WeekEndingDate"
  $q6 = $q6 -replace '""', '"'
  $db.CreateQueryDef("qryByWeek", $q6) | Out-Null
  function Dump($name) {
    $rs = $db.OpenRecordset("SELECT * FROM [$name]"); $list = @()
    while (-not $rs.EOF) { $o = [ordered]@{}; foreach ($f in $rs.Fields) { $v = $f.Value; if ($v -is [datetime]) { $v = $v.ToString("yyyy-MM-dd HH:mm:ss") }; $o[$f.Name] = $v }; $list += [pscustomobject]$o; $rs.MoveNext() }
    $rs.Close(); return $list
  }
  $out.sick = @(Dump "qrySick"); $out.days = @(Dump "qryDays"); $out.byweek = @(Dump "qryByWeek")
  [IO.File]::WriteAllText((Join-Path $sp "r37_access_out.json"), ($out | ConvertTo-Json -Depth 5 -Compress), [Text.Encoding]::UTF8)
  Write-Output ("access rows: sick {0} days {1} byweek {2}" -f $out.sick.Count, $out.days.Count, $out.byweek.Count)
} finally { try { $app.CloseCurrentDatabase() } catch {}; try { $app.Quit() } catch {} }
