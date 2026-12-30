# Test-SyncGuards.ps1 - tests of the sync job's own safeguards. Reads ONLY the local SQL Server on this PC (small partial exports into a temp folder); never SERVER-1, never the website.
#   1. the SELECT-only guard refuses everything that is not one plain SELECT
#   2. only the local instance or an approved server can be opened
#   3. withheld columns: the default list names the employee contact columns; a withheld column is selected as NULL, so every exported row carries null for it;
#      the other columns are unchanged; the key column cannot be withheld; -IncludeWithheld switches it off
# Prints counts only - never a value.   powershell -ExecutionPolicy Bypass -File dev\Test-SyncGuards.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
. (Join-Path $root 'SqlSource.ps1')
$script:pass = 0; $script:fail = 0
function Check([string]$name, [bool]$ok) { if ($ok) { $script:pass++; "PASS  $name" } else { $script:fail++; "FAIL  $name" } }

# ---- 1. guard
$allowed = @(
    "SELECT COUNT_BIG(*), CHECKSUM_AGG(BINARY_CHECKSUM([a],[Update Date])) FROM [dbo].[tblTracking] WITH (NOLOCK)",
    "SELECT TOP 5 [a], NULL AS [EmCity], [Delete Flag] FROM [dbo].[t] ORDER BY [a]",
    "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='dbo' AND TABLE_NAME=@t",
    "SELECT CAST(SERVERPROPERTY('MachineName') AS nvarchar(128)), DB_NAME()",
    ("SELECT " + (Get-McLaborSelectList @('MirrorRowID', 'TableName', 'TableSize') @() 'MirrorRowID' @('TableName', 'TableSize')) + " FROM [dbo].[RelativeTableSizes] ORDER BY [TableName], [TableSize]"))
$refused = @("INSERT INTO t VALUES (1)", "UPDATE t SET a=1", "DELETE FROM t", "EXEC sp_who", "ALTER TABLE t ADD c int", "CREATE TABLE x(a int)", "DROP TABLE t", "TRUNCATE TABLE t",
    "SELECT * INTO x FROM t", "SELECT 1; DELETE FROM t", "SELECT 1 -- x", "select 1 /* */", "SET NOCOUNT ON; SELECT 1", "select a from t where b = (select 1) exec xp_cmdshell 'x'",
    "MERGE t USING s ON 1=1 WHEN MATCHED THEN DELETE", "WITH x AS (SELECT 1 a) DELETE FROM t", "GRANT SELECT ON t TO x", "BACKUP DATABASE McLabor TO DISK='x'", "")
Check "guard lets $($allowed.Count) plain SELECT statements through" (@($allowed | Where-Object { -not (Test-McLaborSelectOnly $_).ok }).Count -eq 0)
Check "guard refuses $($refused.Count) other statements" (@($refused | Where-Object { (Test-McLaborSelectOnly $_).ok }).Count -eq 0)
$cn = Open-McLaborSql -SqlServer 'localhost,1433'
try {
    $log = Join-Path $env:TEMP ("mclabor-guard-test-{0}.log" -f [guid]::NewGuid().ToString('N')); $script:McLaborStatementLog = $log
    $threw = $false; try { [void](New-McLaborSelect $cn 'DELETE FROM [dbo].[tblTracking]') } catch { $threw = $true }
    Check 'a refused statement throws before it is sent' $threw
    [void](New-McLaborSelect $cn 'SELECT COUNT_BIG(*) FROM [dbo].[tblTracking]').ExecuteScalar()
    $lines = @(Get-Content $log)
    Check 'the statement log has one line per statement with its type (REFUSED DELETE, SENT SELECT)' ($lines.Count -eq 2 -and $lines[0] -match 'REFUSED DELETE' -and $lines[1] -match 'SENT\s+SELECT \[dbo\]\.\[tblTracking\]$')
    $script:McLaborStatementLog = ''; Remove-Item $log -Force
} finally { $cn.Close() }

# ---- 2. servers
$threw = $false; try { [void](Open-McLaborSql -SqlServer '10.1.10.99,1433' -CredentialTarget 'x') } catch { $threw = $_.Exception.Message -like 'Refusing to read*' }
Check 'a server that is not approved is refused' $threw
$threw = $false; try { [void](Open-McLaborSql -SqlServer '10.1.10.32,1433' -CredentialTarget '') } catch { $threw = $_.Exception.Message -like '*Credential Manager*' }
Check 'the approved server is refused without a stored login (no connection attempted)' $threw

# ---- 3. withheld columns
$def = Get-McLaborWithheld (Join-Path $root 'withheld-columns.json') $true
$want = 'EmMailAddress,EmStreet,EmCity,EmState,EmStateCityID,EmZip,EmHomePhone,EmMobilePhone,EmCellCarrierID,TextMsgAddress,EmEmail'.Split(',')
$wantB = 'EmMobilePhone2,TextMsgAddress2,EmMobilePhone3,TextMsgAddress3,EmMobilePhone4,TextMsgAddress4'.Split(',')
Check 'the default list withholds the 11 contact columns of tblEmployee and the 6 of tblEmployeeB' ((@($want | Where-Object { $_ -notin $def['tblEmployee'] }).Count -eq 0) -and (@($wantB | Where-Object { $_ -notin $def['tblEmployeeB'] }).Count -eq 0) -and $def.Keys.Count -eq 2)
Check 'the switch off (-IncludeWithheld / withholdEmployeeContact=false) withholds nothing' ((Get-McLaborWithheld (Join-Path $root 'withheld-columns.json') $false).Count -eq 0)
Check 'a withheld column is selected as NULL' ((Get-McLaborSelectList @('EmployeeID', 'EmCity', 'EmLName') @('EmCity') 'EmployeeID') -eq '[EmployeeID], NULL AS [EmCity], [EmLName]')
$threw = $false; try { [void](Get-McLaborSelectList @('EmployeeID', 'EmCity') @('EmployeeID') 'EmployeeID') } catch { $threw = $true }
Check 'the key column cannot be withheld' $threw
$threw = $false; try { [void](Get-McLaborWithheld (Join-Path $env:TEMP 'no-such-withheld-file.json') $true) } catch { $threw = $true }
Check 'a missing withheld-columns.json stops the export (never exports everything silently)' $threw

# ---- 4. held columns (SSN, bank account / routing number, passwords) and row-number keys - full mirror, 2026-12-29
$heldDef = Get-McLaborWithheld (Join-Path $root 'held-columns.json') $true
Check 'the held list names the SSN, the bank account and routing number and the three password columns' (($heldDef.Keys.Count -eq 4) -and ((@($heldDef['tblEmployee']) | Sort-Object) -join ',') -eq 'BankAccountNumber,BankRoutingNumber,SSNum' -and @($heldDef['tblOfficeStaff']) -contains 'OfficeStaffPassword' -and @($heldDef['SettingsBE']) -contains 'DatapayPassword' -and @($heldDef['tblWebsiteAccess']) -contains 'WebsiteAccessPassword')
Check 'the switch off (-IncludeHeld / withholdSecrets=false) holds nothing' ((Get-McLaborWithheld (Join-Path $root 'held-columns.json') $false).Count -eq 0)
$both = Join-McLaborWithheld $def $heldDef
Check 'contact columns and held columns are withheld together (tblEmployee: 11 + 3)' (@($both['tblEmployee']).Count -eq 14 -and @($both['tblEmployeeB']).Count -eq 6 -and @($both['tblOfficeStaff']).Count -eq 1)
Check 'with the contact switch off the held columns are still withheld' (@((Join-McLaborWithheld @{} $heldDef)['tblEmployee']).Count -eq 3)
Check 'a table without an integer key is keyed by a row number in a fixed order' ((Get-McLaborSelectList @('MirrorRowID', 'UserKey', 'Slot') @() 'MirrorRowID' @('UserKey', 'Slot')) -eq 'CAST(ROW_NUMBER() OVER (ORDER BY [UserKey], [Slot]) AS int) AS [MirrorRowID], [UserKey], [Slot]')
$spec = Get-Content (Join-Path $root 'approved-columns.json') -Raw | ConvertFrom-Json
$extraSpec = Get-Content (Join-Path $root 'extra-columns.json') -Raw | ConvertFrom-Json
Check 'two lists: the core lane (86 tables the screens read) and the extra lane (212 other tables, 3 of them with a row-number key) - together the whole office database' (@($spec.tables).Count -eq 86 -and @($spec.tables | Where-Object { $_.rowKey }).Count -eq 0 -and [string]$extraSpec.lane -eq 'extra' -and @($extraSpec.tables).Count -eq 212 -and @($extraSpec.tables | Where-Object { $_.rowKey }).Count -eq 3 -and @($extraSpec.tables | Where-Object { $_.name -in @($spec.tables | ForEach-Object { $_.name }) }).Count -eq 0)

# integration: partial exports of tblEmployee from the LOCAL SQL Server. A column that is filled locally is withheld through a test list; every exported row must carry null for it.
$tmp = Join-Path $env:TEMP ("mclabor-withhold-test-{0}" -f [guid]::NewGuid().ToString('N')); New-Item -ItemType Directory -Force $tmp | Out-Null
function Export-Sample([string[]]$extra) {
    $out = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Export-FromLocalSql.ps1') -OutDir $tmp -Tables tblEmployee -Limit 300 @extra 2>&1 | ForEach-Object { "$_" }
    $line = $out | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
    if (-not $line) { throw "test export failed: $($out | Select-Object -Last 2)" }
    $folder = $line.Substring('EXPORT COMPLETE:'.Length).Trim()
    $rows = @{}
    $gz = New-Object IO.Compression.GZipStream([IO.File]::OpenRead((Join-Path $folder 'tables\tblEmployee.jsonl.gz')), [IO.Compression.CompressionMode]::Decompress); $sr = New-Object IO.StreamReader($gz)
    while ($null -ne ($l = $sr.ReadLine())) { if ($l) { $o = $l | ConvertFrom-Json; $rows[[string]$o.EmployeeID] = $o } }; $sr.Close()
    return [pscustomobject]@{ rows = $rows; manifest = (Get-Content (Join-Path $folder 'manifest.json') -Raw | ConvertFrom-Json) }
}
try {
    Start-Sleep -Milliseconds 1100
    $plain = Export-Sample @('-IncludeWithheld')
    $cols = @($plain.manifest.tables.tblEmployee.columns)
    $probe = $cols | Where-Object { $_ -ne 'EmployeeID' -and $_ -notin $want } | Where-Object { $c = $_; @($plain.rows.Values | Where-Object { $null -ne $_.$c -and "$($_.$c)" -ne '' }).Count -ge 250 } | Select-Object -First 1
    Check 'test setup: a column that is filled in the local data was found' ([bool]$probe)
    $listFile = Join-Path $tmp 'test-withheld.json'; (@{ tables = @{ tblEmployee = @($probe) } } | ConvertTo-Json -Depth 4) | Out-File $listFile -Encoding utf8
    Start-Sleep -Milliseconds 1100
    $held = Export-Sample @('-WithholdFile', $listFile)
    Check "withheld column: null in all $($held.rows.Count) exported rows (it was filled in $(@($plain.rows.Values | Where-Object { $null -ne $_.$probe }).Count) rows before)" ($held.rows.Count -gt 0 -and @($held.rows.Values | Where-Object { $null -ne $_.$probe }).Count -eq 0)
    $same = $true; $compared = 0
    foreach ($k in $held.rows.Keys) { if ($plain.rows.ContainsKey($k)) { $compared++; foreach ($c in $cols) { if ($c -ne $probe -and "$($held.rows[$k].$c)" -ne "$($plain.rows[$k].$c)") { $same = $false } } } }
    Check "the other $($cols.Count - 1) columns are unchanged ($compared rows compared)" ($same -and $compared -gt 0)
    Check 'the column set of the export is still the approved one (the website accepts the file)' ((@($held.manifest.tables.tblEmployee.columns) -join ',') -eq ($cols -join ','))
    Check 'the manifest records what was withheld' (@($held.manifest.withheld_columns.tblEmployee) -contains $probe)
    Start-Sleep -Milliseconds 1100
    $dflt = Export-Sample @()
    Check "default export: the 11 contact columns are null in all $($dflt.rows.Count) rows and recorded in the manifest" ((@($dflt.rows.Values | Where-Object { $r = $_; @($want | Where-Object { $null -ne $r.$_ }).Count -gt 0 }).Count -eq 0) -and @($dflt.manifest.withheld_columns.tblEmployee).Count -eq 11)
    $heldCols = @('SSNum', 'BankAccountNumber', 'BankRoutingNumber')
    Check 'the core export of tblEmployee does not carry the held columns at all (they are not among its approved columns)' (@($heldCols | Where-Object { $_ -in $cols }).Count -eq 0 -and -not $plain.manifest.withheld_columns.tblEmployee -and -not $plain.manifest.lane)
    Start-Sleep -Milliseconds 1100
    $xo = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Export-FromLocalSql.ps1') -OutDir $tmp -SpecFile (Join-Path $root 'extra-columns.json') -Lane extra -Tables tblWebsiteAccess 2>&1 | ForEach-Object { "$_" }
    $xl = $xo | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
    $xm = $null; $xFilled = -1; $xRows = 0
    if ($xl) { $xf = $xl.Substring('EXPORT COMPLETE:'.Length).Trim(); $xm = Get-Content (Join-Path $xf 'manifest.json') -Raw | ConvertFrom-Json; $xFilled = 0
        $gz = New-Object IO.Compression.GZipStream([IO.File]::OpenRead((Join-Path $xf 'tables\tblWebsiteAccess.jsonl.gz')), [IO.Compression.CompressionMode]::Decompress); $sr = New-Object IO.StreamReader($gz)
        while ($null -ne ($l = $sr.ReadLine())) { if ($l) { $xRows++; if ($null -ne ($l | ConvertFrom-Json).WebsiteAccessPassword) { $xFilled++ } } }; $sr.Close() }
    Check "extra lane: a table subset is a normal export (lane 'extra', not partial, its id ends in -x) and its held column is null in all $xRows rows" ($xm -and [string]$xm.lane -eq 'extra' -and -not $xm.partial -and ([string]$xm.export_id).EndsWith('-x') -and $xFilled -eq 0 -and @($xm.withheld_columns.tblWebsiteAccess) -contains 'WebsiteAccessPassword' -and -not (Test-Path (Join-Path $tmp 'latest.txt')))
    $threw = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Export-FromLocalSql.ps1') -OutDir $tmp -Lane extra -Tables tblWebsiteAccess 2>&1 | ForEach-Object { "$_" }
    Check 'a list of the wrong lane is refused before anything is read' (@($threw | Where-Object { $_ -like 'STOPPED:*lane*' }).Count -eq 1)
    Start-Sleep -Milliseconds 1100
    $out = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Export-FromLocalSql.ps1') -OutDir $tmp -SpecFile (Join-Path $root 'extra-columns.json') -Lane extra -Tables RelativeTableSizes 2>&1 | ForEach-Object { "$_" }
    $line = $out | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
    $keys = @(); if ($line) { $f = $line.Substring('EXPORT COMPLETE:'.Length).Trim()
        $gz = New-Object IO.Compression.GZipStream([IO.File]::OpenRead((Join-Path $f 'tables\RelativeTableSizes.jsonl.gz')), [IO.Compression.CompressionMode]::Decompress); $sr = New-Object IO.StreamReader($gz)
        while ($null -ne ($l = $sr.ReadLine())) { if ($l) { $keys += [int]($l | ConvertFrom-Json).MirrorRowID } }; $sr.Close() }
    Check "row-number key: the $($keys.Count) rows of a table without a key are numbered 1..$($keys.Count)" ($keys.Count -gt 0 -and (($keys -join ',') -eq ((1..$keys.Count) -join ',')))
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }

"$($script:pass) passed, $($script:fail) failed"
exit $(if ($script:fail) { 1 } else { 0 })
