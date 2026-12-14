# Export-ApprovedTables.ps1 - reads the approved tables (approved columns only) THROUGH the links of an existing
# Microsoft Access file and writes them to a folder, for the office sync agent (backend/app/syncagent.py --source-export).
#
# How it reads: the Access file already holds linked tables to the office SQL Server. This utility opens that file
# READ-ONLY and shared (staff can keep working), runs plain SELECTs of the approved columns on those linked tables, and
# lets Access/ODBC do the connecting exactly as it does for the staff. The utility never reads, prints or stores the
# connection credentials: from each link it only extracts SERVER= and DATABASE= to make sure the right database is behind
# the links. It changes nothing: no table, no query, no record, not even the Access file (read-only open).
#
#   powershell -ExecutionPolicy Bypass -File Export-ApprovedTables.ps1 -AccessFile "C:\...\MLS.accdb" -OutDir "D:\MCLaborExport" -ExpectServer <live-host-ip>
#   ... -Tables tblProject,tblTracking -Limit 1000        (tests: a subset, a few rows)
#
# Output: <OutDir>\export-<yyyyMMdd-HHmmss>\tables\<table>.jsonl.gz (one JSON object per row, approved columns only),
#         <OutDir>\export-<...>\manifest.json (origin, counts, checksums), <OutDir>\latest.txt (name of the newest complete
#         export). Older exports beyond -Keep are removed. Needs: Windows PowerShell 5.1 and the Access Database Engine
#         (installed with Microsoft Access; 32- or 64-bit is detected and this script re-launches itself to match).
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$AccessFile,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [Parameter(Mandatory = $true)][string]$ExpectServer,     # the SERVER= of the links, e.g. the live server's address
    [string]$ExpectDatabase = 'McLabor',
    [string]$Tables = '',
    [int]$Limit = 0,
    [int]$Keep = 3,
    [string]$ServerLabel = '',                               # name to announce for the server (default: reverse lookup of SERVER=, else SERVER= itself)
    [switch]$NoRelaunch
)
$ErrorActionPreference = 'Stop'
trap { Write-Output "STOPPED: $($_.Exception.Message)"; exit 2 }   # one plain line for the staff instead of a PowerShell error trace
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$specFile = Join-Path $here 'approved-columns.json'
if (-not (Test-Path $specFile)) { throw "approved-columns.json is missing next to this script (build it with tools\access-export\build_spec.py)." }
if (-not (Test-Path $AccessFile)) { throw "Access file not found: $AccessFile" }

# ---- the Access Database Engine must match this PowerShell's bitness; re-launch the other PowerShell if needed ----
$engine = $null
try { $engine = New-Object -ComObject DAO.DBEngine.120 } catch { $engine = $null }
if (-not $engine) {
    if ($NoRelaunch) { throw "The Access Database Engine (DAO.DBEngine.120) is not available to this $(if ([Environment]::Is64BitProcess) {'64'} else {'32'})-bit PowerShell." }
    $other = if ([Environment]::Is64BitProcess) { "$env:windir\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" } else { "$env:windir\sysnative\WindowsPowerShell\v1.0\powershell.exe" }
    if (-not (Test-Path $other)) { throw "The Access Database Engine is not available and no other PowerShell bitness exists to try." }
    Write-Output "Access Database Engine not available in this process; re-launching with $other"
    $args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $MyInvocation.MyCommand.Path, '-AccessFile', $AccessFile, '-OutDir', $OutDir, '-ExpectServer', $ExpectServer,
              '-ExpectDatabase', $ExpectDatabase, '-Keep', "$Keep", '-NoRelaunch')
    if ($ServerLabel) { $args += @('-ServerLabel', $ServerLabel) }
    if ($Tables) { $args += @('-Tables', $Tables) }
    if ($Limit -gt 0) { $args += @('-Limit', "$Limit") }
    & $other @args
    exit $LASTEXITCODE
}

# ---- fast row writer (compiled once per process; JSON rules identical to the agent's _canon()) ----
Add-Type -TypeDefinition @"
using System; using System.IO; using System.Text; using System.Globalization; using System.Collections.Generic;
public static class McLaborRowWriter {
    static void Esc(StringBuilder sb, string s) {
        sb.Append('"');
        foreach (char c in s) {
            switch (c) {
                case '"': sb.Append("\\\""); break;
                case '\\': sb.Append("\\\\"); break;
                case '\n': sb.Append("\\n"); break;
                case '\r': sb.Append("\\r"); break;
                case '\t': sb.Append("\\t"); break;
                default:
                    if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4")); else sb.Append(c);
                    break;
            }
        }
        sb.Append('"');
    }
    static void Val(StringBuilder sb, object v) {
        if (v == null || v is DBNull) { sb.Append("null"); return; }
        if (v is bool) { sb.Append((bool)v ? "true" : "false"); return; }
        if (v is int || v is long || v is short || v is byte || v is sbyte || v is uint || v is ushort || v is ulong) { sb.Append(Convert.ToString(v, CultureInfo.InvariantCulture)); return; }
        if (v is decimal) { Esc(sb, ((decimal)v).ToString("G29", CultureInfo.InvariantCulture)); return; }   // money/decimal travel as text, like the agent's Decimal
        if (v is double) { double d = (double)v; if (double.IsNaN(d) || double.IsInfinity(d)) { sb.Append("null"); } else { sb.Append(d.ToString("R", CultureInfo.InvariantCulture)); } return; }
        if (v is float) { sb.Append(((double)(float)v).ToString("R", CultureInfo.InvariantCulture)); return; }
        if (v is DateTime) { DateTime t = (DateTime)v; long sub = t.Ticks % TimeSpan.TicksPerSecond;
            Esc(sb, sub == 0 ? t.ToString("yyyy-MM-dd'T'HH:mm:ss", CultureInfo.InvariantCulture) : t.ToString("yyyy-MM-dd'T'HH:mm:ss.ffffff", CultureInfo.InvariantCulture)); return; }
        if (v is byte[]) { sb.Append('"'); foreach (byte b in (byte[])v) sb.Append(b.ToString("x2")); sb.Append('"'); return; }
        if (v is Guid) { Esc(sb, ((Guid)v).ToString()); return; }
        Esc(sb, Convert.ToString(v, CultureInfo.InvariantCulture));
    }
    // rows: GetRows() result (columns x rows). Returns the number of rows written; counts duplicate keys.
    public static int Write(object[,] rows, string[] cols, int keyIndex, StreamWriter w, HashSet<long> keys, ref int duplicates) {
        int n = rows.GetLength(1); var sb = new StringBuilder(1024);
        for (int r = 0; r < n; r++) {
            sb.Length = 0; sb.Append('{');
            for (int c = 0; c < cols.Length; c++) { if (c > 0) sb.Append(','); Esc(sb, cols[c]); sb.Append(':'); Val(sb, rows[c, r]); }
            sb.Append('}');
            w.Write(sb.ToString()); w.Write('\n');
            object k = rows[keyIndex, r];
            if (k != null && !(k is DBNull)) { long kv = Convert.ToInt64(k, CultureInfo.InvariantCulture); if (!keys.Add(kv)) duplicates++; }
        }
        return n;
    }
}
"@ -ErrorAction Stop

$spec = Get-Content $specFile -Raw | ConvertFrom-Json
$wanted = @($spec.tables)
if ($Tables) { $set = $Tables.Split(',') | ForEach-Object { $_.Trim() }; $wanted = @($wanted | Where-Object { $_.name -in $set }); if (-not $wanted) { throw "No approved table matches -Tables $Tables" } }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$pc = $env:COMPUTERNAME
$exportName = "export-$stamp"
$work = Join-Path $OutDir "$exportName.partial"
New-Item -ItemType Directory -Force (Join-Path $work 'tables') | Out-Null
$logFile = Join-Path $work 'export.log'
function Say($m) { $line = "$(Get-Date -Format 'HH:mm:ss') $m"; Write-Output $line; Add-Content -Path $logFile -Value $line -Encoding UTF8 }
Say "Export from the links of '$(Split-Path -Leaf $AccessFile)' on $pc, expecting SERVER=$ExpectServer DATABASE=$ExpectDatabase; $($wanted.Count) table(s); spec $($spec.spec_hash)"

$db = $engine.OpenDatabase($AccessFile, $false, $true)   # shared, READ-ONLY: staff can keep working; nothing in the file changes
$manifestTables = [ordered]@{}
$server = $null; $database = $null; $driver = $null; $firstConnect = $null
$totalRows = 0; $totalDup = 0
$sw = [Diagnostics.Stopwatch]::StartNew()
try {
    foreach ($t in $wanted) {
        $name = $t.name
        $td = $null
        try { $td = $db.TableDefs.Item($name) } catch { throw "Table '$name' is not in the Access file." }
        $connect = [string]$td.Connect
        if (-not $connect) { throw "'$name' is a local Access table, not a link to SQL Server. Refusing: the export must come from the SQL Server behind the links." }
        $srv = if ($connect -match '(?i)SERVER=([^;]+)') { $matches[1] } else { '' }
        $dbn = if ($connect -match '(?i)DATABASE=([^;]+)') { $matches[1] } else { '' }
        $drv = if ($connect -match '(?i)DRIVER=([^;]+)') { $matches[1] } else { '' }
        if (-not $firstConnect) { $firstConnect = $connect }      # kept ONLY in memory for the identity probe below (never logged or shown)
        Remove-Variable connect                                   # never kept, logged or shown
        if ($srv.ToLower() -ne $ExpectServer.ToLower()) { throw "'$name' is linked to SERVER=$srv, not the expected $ExpectServer. Nothing exported." }
        if ($dbn.ToLower() -ne $ExpectDatabase.ToLower()) { throw "'$name' is linked to DATABASE=$dbn, not the expected $ExpectDatabase. Nothing exported." }
        if ($server -and ($srv -ne $server -or $dbn -ne $database)) { throw "'$name' is linked to a different server/database than the previous tables. Nothing exported." }
        $server = $srv; $database = $dbn; $driver = $drv
        $fields = @(); foreach ($f in $td.Fields) { $fields += $f.Name }
        $cols = @($t.columns)
        $missing = @($cols | Where-Object { $_ -notin $fields })
        if ($missing) { throw "'$name': approved column(s) not present in the link: $($missing -join ', '). The Access link is out of date; nothing exported." }
        $keyIndex = [array]::IndexOf($cols, [string]$t.key)
        if ($keyIndex -lt 0) { throw "'$name': key column $($t.key) is not among the approved columns." }
        $sql = 'SELECT ' + $(if ($Limit -gt 0) { "TOP $Limit " } else { '' }) + (($cols | ForEach-Object { "[$_]" }) -join ', ') + " FROM [$name]"
        $file = Join-Path $work ("tables\$name.jsonl.gz")
        $fs = [IO.File]::Create($file)
        $gz = New-Object IO.Compression.GZipStream($fs, [IO.Compression.CompressionLevel]::Fastest)
        $w = New-Object IO.StreamWriter($gz, (New-Object Text.UTF8Encoding($false)), 1048576)
        $keys = New-Object 'System.Collections.Generic.HashSet[long]'
        $dup = 0; $rows = 0
        $t0 = $sw.Elapsed
        $rs = $db.OpenRecordset($sql, 4, 4)                      # dbOpenSnapshot + dbReadOnly
        try {
            while (-not $rs.EOF) {
                $chunk = $rs.GetRows(5000)
                if ($chunk -eq $null) { break }
                $rows += [McLaborRowWriter]::Write($chunk, [string[]]$cols, $keyIndex, $w, $keys, [ref]$dup)
            }
        } finally { $rs.Close(); $w.Dispose() }
        # A table without rows: .NET writes nothing at all, and the website refuses a 0-byte upload. Write the standard empty gzip
        # member instead (header + empty deflate block + CRC 0 + length 0), which every reader takes as 'no rows'.
        if ((Get-Item $file).Length -eq 0) { [IO.File]::WriteAllBytes($file, [byte[]](0x1f,0x8b,0x08,0,0,0,0,0,0,0x03,0x03,0,0,0,0,0,0,0,0,0)) }
        $sha = (Get-FileHash -Algorithm SHA256 -Path $file).Hash.ToLower()
        $manifestTables[$name] = [ordered]@{ file = "tables/$name.jsonl.gz"; rows = $rows; duplicate_keys = $dup; key = $t.key; columns = $cols; sha256 = $sha; bytes = (Get-Item $file).Length }
        $totalRows += $rows; $totalDup += $dup
        Say ("{0,-36} {1,9:n0} rows  {2,6:n1} s{3}" -f $name, $rows, ($sw.Elapsed - $t0).TotalSeconds, $(if ($dup) { "  ($dup duplicate key(s))" } else { '' }))
    }
    # Freshness probe through the same links: the newest assignment time stamp tells whether the database behind the
    # links is current (the live database) or a copy frozen at some date.
    $latest = $null
    try {
        $rsL = $db.OpenRecordset('SELECT MAX([AssignmentTimestamp]) AS latest FROM [tblTracking]', 4, 4)
        $v = $rsL.Fields.Item(0).Value; if ($v -ne $null -and $v -isnot [DBNull]) { $latest = ([DateTime]$v).ToString("yyyy-MM-dd'T'HH:mm:ss") }
        $rsL.Close()
    } catch { Say "  (freshness probe on tblTracking not possible: $($_.Exception.Message))" }
    # Identity probe: ask the SQL Server behind the links WHO IT IS (a pass-through query over the link's own connection; the credentials stay inside the connection and are never read).
    # The link text only says where Access was pointed; @@SERVERNAME is what answered. The website compares it with the authorized server.
    $reported = $null; $reportedDb = $null
    try {
        $qd = $db.CreateQueryDef('')
        $qd.Connect = $firstConnect
        $qd.SQL = 'SELECT @@SERVERNAME AS srv, DB_NAME() AS dbn'
        $qd.ReturnsRecords = $true
        $rsI = $qd.OpenRecordset(4, 4)
        $reported = [string]$rsI.Fields.Item(0).Value; $reportedDb = [string]$rsI.Fields.Item(1).Value
        $rsI.Close(); $qd.Close()
    } catch { Say "  (identity probe not possible: $($_.Exception.Message))" }
    $firstConnect = $null
    Say "Database behind the links: SERVER=$server DATABASE=$database; the SQL Server answers as '$reported' / '$reportedDb'; latest assignment time stamp: $(if ($latest) { $latest } else { 'unknown' })"
    # Office summaries: single numbers computed HERE, on the office PC, and sent instead of the records behind them.
    # health_insurance_alarm = DCount("EmployeeID", "qryEmployeeHealthInsuranceAlarm"), the test the This Week screen makes
    # for its Health Ins label. Only the count leaves this PC; no health record is exported.
    $summaries = [ordered]@{}
    if (-not ($Tables -or $Limit -gt 0)) {
        try {
            $rsH = $db.OpenRecordset('SELECT Count(*) AS n FROM [qryEmployeeHealthInsuranceAlarm]', 4, 4)
            $summaries['health_insurance_alarm'] = [int]$rsH.Fields.Item(0).Value
            $rsH.Close()
            Say "Health Ins alarm count (qryEmployeeHealthInsuranceAlarm): $($summaries['health_insurance_alarm'])"
        } catch { Say "  (Health Ins alarm count not available: $($_.Exception.Message))" }
    }
    if ($latest -and ([DateTime]::ParseExact($latest, "yyyy-MM-dd'T'HH:mm:ss", $null) -lt (Get-Date).AddDays(-7))) { Say "  WARNING: the newest record is more than 7 days old; this looks like a copy, not the live database." }
} finally { $db.Close() }

$serverName = $server
if ($ServerLabel) { $serverName = $ServerLabel }
else { try { $ip = [Net.IPAddress]::Parse($server); $serverName = ([Net.Dns]::GetHostEntry($ip).HostName -split '\.')[0].ToUpper() } catch { } }
$label = "$serverName/$database via Access export"
$manifest = [ordered]@{
    format = 'mclabor-access-export/1'; export_id = "$stamp-$pc"; exported_at = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'Z'")
    pc = $pc; access_file = (Split-Path -Leaf $AccessFile); server = $server; server_name = $serverName; database = $database; driver = $driver; server_reported = $reported; database_reported = $reportedDb
    source_label = $label; latest_activity = $latest; spec_hash = $spec.spec_hash; partial = [bool]($Tables -or $Limit -gt 0); row_total = $totalRows; duplicate_keys_total = $totalDup
    seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); summaries = $summaries; tables = $manifestTables
}
($manifest | ConvertTo-Json -Depth 6) | Out-File -FilePath (Join-Path $work 'manifest.json') -Encoding utf8
Say "Done: $($wanted.Count) table(s), $('{0:n0}' -f $totalRows) rows in $([math]::Round($sw.Elapsed.TotalSeconds,1)) s -> $label"
$final = Join-Path $OutDir $exportName
Rename-Item -Path $work -NewName $exportName
if (-not $manifest.partial) {
    Set-Content -Path (Join-Path $OutDir 'latest.txt') -Value $exportName -Encoding ascii
    Get-ChildItem $OutDir -Directory | Where-Object { $_.Name -match '^export-\d{8}-\d{6}$' } | Sort-Object Name -Descending | Select-Object -Skip $Keep | ForEach-Object { Remove-Item $_.FullName -Recurse -Force }
}
Write-Output "EXPORT COMPLETE: $final"
exit 0
