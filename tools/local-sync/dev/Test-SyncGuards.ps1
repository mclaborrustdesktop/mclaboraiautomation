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
    "SELECT CAST(SERVERPROPERTY('MachineName') AS nvarchar(128)), DB_NAME()")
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
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }

"$($script:pass) passed, $($script:fail) failed"
exit $(if ($script:fail) { 1 } else { 0 })
