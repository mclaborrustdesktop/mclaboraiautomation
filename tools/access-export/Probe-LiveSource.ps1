# Probe-LiveSource.ps1 - READ-ONLY check of the SQL Server behind an Access file's links, for deciding whether this PC can export from the LIVE database.
#
#   powershell -ExecutionPolicy Bypass -File Probe-LiveSource.ps1 -AccessFile "<copy or file>" -ExpectServer 10.1.10.32 [-ExpectDatabase McLabor] [-OutFile result.json]
#
# What it does, in this order, and nothing else:
#  A. (no connection) reads where every link points (SERVER= / DATABASE= only) and refuses to go on unless ALL SQL links point to -ExpectServer / -ExpectDatabase.
#  B. over the file's own link connection (the credentials stay inside it: never read, printed or stored) asks the server WHO IT IS: @@SERVERNAME, DB_NAME(), the login's NAME
#     (not its password) and whether that login is sysadmin / db_owner / db_datawriter (a security finding: an export login should be none of these).
#  C. asks for aggregates only: the newest assignment time stamp, the newest week ending, and the row counts of five key tables.
#  D. for every approved table runs "SELECT <the approved columns> FROM <table> WHERE 1 = 0": the server checks that the table and every approved column exist and that the login may
#     SELECT them, and returns NO row. (The 17 restricted columns are never selected.)
# No row of any table is read. Nothing is written, linked, relinked or changed: the Access file is opened read-only, the queries are SELECT-only pass-through queries.
[CmdletBinding()]
param([Parameter(Mandatory = $true)][string]$AccessFile, [Parameter(Mandatory = $true)][string]$ExpectServer, [string]$ExpectDatabase = 'McLabor', [string]$OutFile = '', [switch]$SkipColumnCheck)
$ErrorActionPreference = 'Stop'
trap { Write-Output "STOPPED: $($_.Exception.Message)"; exit 2 }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$spec = Get-Content (Join-Path $here 'approved-columns.json') -Raw | ConvertFrom-Json
if (-not (Test-Path $AccessFile)) { throw "Access file not found: $AccessFile" }
$engine = New-Object -ComObject DAO.DBEngine.120
$db = $engine.OpenDatabase($AccessFile, $false, $true)       # shared, READ-ONLY
$R = [ordered]@{ access_file = (Split-Path -Leaf $AccessFile); expected_server = $ExpectServer; expected_database = $ExpectDatabase; probed_at = (Get-Date).ToString('s'); computer = $env:COMPUTERNAME }
function Say($m) { Write-Output ("{0} {1}" -f (Get-Date -Format 'HH:mm:ss'), $m) }
try {
    # ---- A. where do the links point (no connection)
    $first = $null; $groups = @{}; $nSql = 0
    foreach ($td in $db.TableDefs) {
        $c = [string]$td.Connect
        if (-not $c -or $c -notmatch '(?i)SERVER=' -or $c -notmatch '(?i)DRIVER=\{?[^;}]*SQL Server') { continue }      # SQL Server links only (the QuickBooks QODBC links are not part of this)
        $nSql++
        $srv = if ($c -match '(?i)SERVER=([^;]+)') { $matches[1] } else { '' }
        $dbn = if ($c -match '(?i)DATABASE=([^;]+)') { $matches[1] } else { '' }
        $k = "$srv|$dbn"; if (-not $groups.ContainsKey($k)) { $groups[$k] = 0 }; $groups[$k]++
        if (-not $first -and $srv.ToLower() -eq $ExpectServer.ToLower() -and $dbn.ToLower() -eq $ExpectDatabase.ToLower()) { $first = $c }
        Remove-Variable c
    }
    $R.sql_links = $nSql; $R.link_targets = @($groups.GetEnumerator() | ForEach-Object { "$($_.Key) x$($_.Value)" })
    Say "A. SQL links: $nSql; targets: $($R.link_targets -join '; ')"
    if ($groups.Count -ne 1 -or -not $first) { $R.verdict = 'STOP: not every SQL link points to the expected server/database'; $R | ConvertTo-Json -Depth 5 | Out-String | Write-Output; throw "The links do not all point to SERVER=$ExpectServer DATABASE=$ExpectDatabase; nothing was asked of any server." }

    function PassThrough([string]$sql) {
        $qd = $db.CreateQueryDef('')
        $qd.Connect = $first
        $qd.SQL = $sql
        $qd.ReturnsRecords = $true
        $rs = $qd.OpenRecordset(4, 4)
        $out = @(); if (-not $rs.EOF) { $rs.MoveFirst(); $vals = @(); foreach ($f in $rs.Fields) { $vals += $f.Value }; $out = $vals }
        $rs.Close(); $qd.Close()
        return , $out
    }
    # ---- B. identity and rights of the login
    $id = PassThrough "SELECT CAST(@@SERVERNAME AS nvarchar(128)), CAST(DB_NAME() AS nvarchar(128)), CAST(SUSER_SNAME() AS nvarchar(128)), IS_SRVROLEMEMBER('sysadmin'), IS_MEMBER('db_owner'), IS_MEMBER('db_datawriter'), IS_MEMBER('db_datareader'), CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(30)), CAST(SERVERPROPERTY('Edition') AS nvarchar(60))"
    $R.server_reported = [string]$id[0]; $R.database_reported = [string]$id[1]; $R.login_name = [string]$id[2]
    $R.login_is_sysadmin = ($id[3] -eq 1); $R.login_is_db_owner = ($id[4] -eq 1); $R.login_is_datawriter = ($id[5] -eq 1); $R.login_is_datareader = ($id[6] -eq 1)
    $R.sql_version = [string]$id[7]; $R.sql_edition = [string]$id[8]
    Say "B. The SQL Server answers as '$($R.server_reported)' / '$($R.database_reported)' (SQL Server $($R.sql_version)); login '$($R.login_name)': sysadmin=$($R.login_is_sysadmin) db_owner=$($R.login_is_db_owner) db_datawriter=$($R.login_is_datawriter) db_datareader=$($R.login_is_datareader)"
    # ---- C. freshness and counts (aggregates only)
    $f = PassThrough "SELECT (SELECT MAX(AssignmentTimestamp) FROM dbo.tblTracking), (SELECT MAX(WeekEndingDate) FROM dbo.tblTracking), (SELECT COUNT(*) FROM dbo.tblTracking), (SELECT COUNT(*) FROM dbo.tblEmployee), (SELECT COUNT(*) FROM dbo.tblCustomer), (SELECT COUNT(*) FROM dbo.tblProject), (SELECT COUNT(*) FROM dbo.tblCustomerWeeks)"
    $R.newest_assignment_timestamp = if ($f[0] -is [DateTime]) { $f[0].ToString('s') } else { $null }
    $R.newest_week_ending = if ($f[1] -is [DateTime]) { $f[1].ToString('yyyy-MM-dd') } else { $null }
    $R.counts = [ordered]@{ tblTracking = [int64]$f[2]; tblEmployee = [int64]$f[3]; tblCustomer = [int64]$f[4]; tblProject = [int64]$f[5]; tblCustomerWeeks = [int64]$f[6] }
    if ($f[0] -is [DateTime]) { $R.newest_assignment_age_days = [math]::Round(((Get-Date) - $f[0]).TotalDays, 1) }
    Say "C. newest assignment $($R.newest_assignment_timestamp) ($($R.newest_assignment_age_days) day(s) old); newest week ending $($R.newest_week_ending); counts $($R.counts | ConvertTo-Json -Compress)"
    # ---- D. every approved table and column: exists and may be SELECTed (zero rows returned)
    if (-not $SkipColumnCheck) {
        $bad = @(); $ok = 0; $colsOk = 0
        foreach ($t in $spec.tables) {
            $cols = ($t.columns | ForEach-Object { "[$_]" }) -join ', '
            try { [void](PassThrough "SELECT $cols FROM [dbo].[$($t.name)] WHERE 1 = 0"); $ok++; $colsOk += $t.columns.Count }
            catch { $bad += ("{0}: {1}" -f $t.name, ($_.Exception.Message -replace '\s+', ' ').Substring(0, [Math]::Min(160, ($_.Exception.Message -replace '\s+', ' ').Length))) }
        }
        $R.approved_tables = $spec.tables.Count; $R.tables_readable = $ok; $R.columns_readable = $colsOk; $R.tables_not_readable = $bad
        Say "D. approved tables readable on the server: $ok of $($spec.tables.Count) ($colsOk columns); not readable: $($bad.Count)"
        $bad | ForEach-Object { Say "   $_" }
    }
    $R.verdict = if ($R.server_reported) { 'ANSWERED' } else { 'NO ANSWER' }
} finally { $db.Close() }
if ($OutFile) { ($R | ConvertTo-Json -Depth 5) | Out-File -FilePath $OutFile -Encoding utf8 }
Write-Output "PROBE COMPLETE"
