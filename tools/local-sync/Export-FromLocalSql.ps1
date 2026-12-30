# Export-FromLocalSql.ps1 - reads the approved tables (approved columns only) STRAIGHT from the local SQL Server on this PC (COMP-27\SQLEXPRESS, database McLabor)
# and writes the same file set as Export-ApprovedTables.ps1 (tables\<table>.jsonl.gz + manifest.json + latest.txt), which the website's upload endpoint already validates and loads.
#
# READ ONLY. The connection uses this Windows account (integrated security, ApplicationIntent=ReadOnly); only plain SELECT statements are ever sent (a guard refuses anything else).
# It refuses to run against any server other than the local instance on this PC: SERVER-1 and every other host are rejected before a single row is read.
# No password or key is used, read, printed or stored. Windows PowerShell 5.1 only (System.Data.SqlClient is part of .NET Framework).
#
#   powershell -ExecutionPolicy Bypass -File Export-FromLocalSql.ps1 -OutDir "$env:LOCALAPPDATA\MCLaborSync\exports"
#   ... -Tables tblProject,tblTracking -Limit 1000        (tests: a subset; such an export is "partial" and is never uploaded)
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$SqlServer = 'localhost,1433',                   # the local instance, or an approved server (SqlSource.ps1); any other host is refused
    [string]$SqlCredential = '',                              # name of the login in Windows Credential Manager (an approved remote server only); empty = Windows login, local instance
    [string]$ExpectMachine = '',                              # what the server must call itself; default for the local instance: this PC
    [string]$WithholdFile = '',                               # default: withheld-columns.json next to this script (employee contact columns are read as NULL)
    [switch]$IncludeWithheld,                                 # export those columns too (only after the owner approved it; settings.json withholdEmployeeContact = false)
    [string]$HeldFile = '',                                   # default: held-columns.json next to this script (SSN, bank account / routing number, passwords are read as NULL)
    [switch]$IncludeHeld,                                     # export those too (only after the owner switched them on; settings.json withholdSecrets = false)
    [string]$StatementLog = '',                               # file that receives one line per statement: its type and object, never data
    [string]$ExpectInstance = 'SQLEXPRESS',
    [string]$ExpectDatabase = 'McLabor',
    [string]$SourceLabel = '',                                # default: "<this PC>/McLabor via Access export" - the label the website's SYNC_EXPECTED_SOURCE accepts (unchanged from the Dec 10 load)
    [string]$Tables = '',
    [int]$Limit = 0,
    [string]$SpecFile = '',                                   # default: approved-columns.json next to this script (the core lane: the tables the screens read)
    [string]$Lane = 'core',                                   # 'extra': the other tables (extra-columns.json); a table subset is then a normal export (each table in it is complete)
    [int]$Keep = 0                                            # 0 = the caller removes old exports
)
$ErrorActionPreference = 'Stop'
trap { Write-Output "STOPPED: $($_.Exception.Message)"; exit 2 }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($Lane -notin @('core', 'extra')) { throw "Unknown lane '$Lane'." }
$specFile = if ($SpecFile) { $SpecFile } else { Join-Path $here 'approved-columns.json' }
if (-not (Test-Path $specFile)) { throw "The column list is missing: $specFile" }

# ---- which server may be read: the local instance on this PC, or an approved server with a login from Windows Credential Manager (SqlSource.ps1 decides and refuses the rest) ----
. (Join-Path $here 'SqlSource.ps1')
$pc = $env:COMPUTERNAME
if ($StatementLog) { $script:McLaborStatementLog = $StatementLog }
$isLocal = Test-McLaborLocalHost $SqlServer
if ($isLocal -and -not $ExpectMachine) { $ExpectMachine = $pc }
$cn = Open-McLaborSql -SqlServer $SqlServer -CredentialTarget $SqlCredential -AppName 'MCLaborSync' -Database $ExpectDatabase

function New-SelectCommand([string]$sql) { return (New-McLaborSelect $cn $sql) }      # one plain SELECT only; everything else is refused before it is sent; the type is logged
$srv = Assert-McLaborServer $cn $ExpectMachine $ExpectInstance $ExpectDatabase
$machine = $srv.machine; $instance = $srv.instance; $dbname = $srv.database; $srvName = $srv.serverName
if (-not $SourceLabel) { $SourceLabel = "$pc/$ExpectDatabase via Access export" }
$hostPart = ($SqlServer -split '[,\\]')[0].Trim()

# ---- fast row writer: the JSON rules of Export-ApprovedTables.ps1 (identical to the agent's _canon()), fed by a SqlDataReader ----
if (-not ('McLaborSqlRowWriter' -as [type])) {
Add-Type -ReferencedAssemblies 'System.Data' -TypeDefinition @"
using System; using System.IO; using System.Text; using System.Globalization; using System.Collections.Generic; using System.Data;
public static class McLaborSqlRowWriter {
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
        if (v is decimal) { Esc(sb, ((decimal)v).ToString("G29", CultureInfo.InvariantCulture)); return; }
        if (v is double) { double d = (double)v; if (double.IsNaN(d) || double.IsInfinity(d)) { sb.Append("null"); } else { sb.Append(d.ToString("R", CultureInfo.InvariantCulture)); } return; }
        if (v is float) { sb.Append(((double)(float)v).ToString("R", CultureInfo.InvariantCulture)); return; }
        if (v is DateTime) { DateTime t = (DateTime)v; long sub = t.Ticks % TimeSpan.TicksPerSecond;
            Esc(sb, sub == 0 ? t.ToString("yyyy-MM-dd'T'HH:mm:ss", CultureInfo.InvariantCulture) : t.ToString("yyyy-MM-dd'T'HH:mm:ss.ffffff", CultureInfo.InvariantCulture)); return; }
        if (v is byte[]) { sb.Append('"'); foreach (byte b in (byte[])v) sb.Append(b.ToString("x2")); sb.Append('"'); return; }
        if (v is Guid) { Esc(sb, ((Guid)v).ToString()); return; }
        Esc(sb, Convert.ToString(v, CultureInfo.InvariantCulture));
    }
    public static int Write(IDataReader r, string[] cols, int keyIndex, StreamWriter w, HashSet<long> keys, ref int duplicates) {
        int n = 0; var sb = new StringBuilder(1024); int cc = cols.Length;
        // A Yes/No field of the Access links is never empty (NULL shows as No/False). The Dec 10 load came through those links, so a NULL bit travels as false: the website's
        // existing values (and what its screens expect) stay identical, and a table is not rewritten just because the reader changed.
        var isBit = new bool[cc]; for (int c = 0; c < cc; c++) isBit[c] = r.GetDataTypeName(c) == "bit";
        while (r.Read()) {
            sb.Length = 0; sb.Append('{');
            for (int c = 0; c < cc; c++) { if (c > 0) sb.Append(','); Esc(sb, cols[c]); sb.Append(':'); object v = r.GetValue(c); if (isBit[c] && (v == null || v is DBNull)) sb.Append("false"); else Val(sb, v); }
            sb.Append('}');
            w.Write(sb.ToString()); w.Write('\n');
            object k = r.GetValue(keyIndex);
            if (k != null && !(k is DBNull)) { long kv = Convert.ToInt64(k, CultureInfo.InvariantCulture); if (!keys.Add(kv)) duplicates++; }
            n++;
        }
        return n;
    }
}
"@ -ErrorAction Stop
}

$spec = Get-Content $specFile -Raw | ConvertFrom-Json
$specLane = if ($spec.lane) { [string]$spec.lane } else { 'core' }
if ($specLane -ne $Lane) { throw "The column list $specFile belongs to the '$specLane' lane, not '$Lane'. Nothing exported." }
if (-not $WithholdFile) { $WithholdFile = Join-Path $here 'withheld-columns.json' }
if (-not $HeldFile) { $HeldFile = Join-Path $here 'held-columns.json' }
$held = Get-McLaborWithheld $HeldFile (-not $IncludeHeld)
$withheld = Join-McLaborWithheld (Get-McLaborWithheld $WithholdFile (-not $IncludeWithheld)) $held
$withheldUsed = [ordered]@{}
$wanted = @($spec.tables)
if ($Tables) { $set = $Tables.Split(',') | ForEach-Object { $_.Trim() }; $wanted = @($wanted | Where-Object { $_.name -in $set }); if (-not $wanted) { throw "No approved table matches -Tables $Tables" } }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$exportName = "export-$stamp"
$work = Join-Path $OutDir "$exportName.partial"
New-Item -ItemType Directory -Force (Join-Path $work 'tables') | Out-Null
$logFile = Join-Path $work 'export.log'
function Say($m) { $line = "$(Get-Date -Format 'HH:mm:ss') $m"; Write-Output $line; Add-Content -Path $logFile -Value $line -Encoding UTF8 }
Say "Export from the $(if ($isLocal) { 'local SQL Server' } else { 'SQL Server' }) $srvName database $dbname (read-only, $(if ($isLocal) { 'Windows login' } else { 'stored SQL login' }), SELECT only); $($wanted.Count) table(s); spec $($spec.spec_hash)"

$manifestTables = [ordered]@{}
$totalRows = 0; $totalDup = 0
$sw = [Diagnostics.Stopwatch]::StartNew()
try {
    foreach ($t in $wanted) {
        $name = $t.name
        $cols = @($t.columns)
        # the approved columns must exist in the table (a changed schema must never silently drop or add a column)
        $c2 = New-SelectCommand "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='dbo' AND TABLE_NAME=@t"
        [void]$c2.Parameters.AddWithValue('@t', $name)
        $have = New-Object System.Collections.Generic.List[string]
        $r2 = $c2.ExecuteReader(); while ($r2.Read()) { $have.Add($r2.GetString(0)) }; $r2.Close()
        if ($have.Count -eq 0) { throw "Table '$name' is not in the database." }
        $rowKey = @($t.rowKey | Where-Object { $_ })            # a table without an integer key: its key column is the row number in this order (not a column of the table)
        $missing = @($cols | Where-Object { $_ -notin $have -and -not ($rowKey -and $_ -eq [string]$t.key) })
        $missing += @($rowKey | Where-Object { $_ -notin $have })
        if ($missing) { throw "'$name': approved column(s) not present in the table: $($missing -join ', '). Nothing exported." }
        $keyIndex = [array]::IndexOf($cols, [string]$t.key)
        if ($keyIndex -lt 0) { throw "'$name': key column $($t.key) is not among the approved columns." }
        $wh = @($withheld[$name] | Where-Object { $_ -in $cols })
        if ($wh) { $withheldUsed[$name] = $wh }
        $sql = 'SELECT ' + $(if ($Limit -gt 0) { "TOP $Limit " } else { '' }) + (Get-McLaborSelectList ([string[]]$cols) ([string[]]$wh) ([string]$t.key) ([string[]]$rowKey)) + " FROM [dbo].[$name]"
        if ($Limit -le 0) { $sql += " ORDER BY " + $(if ($rowKey) { ($rowKey | ForEach-Object { "[$_]" }) -join ', ' } else { "[$($t.key)]" }) }       # a stable order: the same data always gives the same file
        $file = Join-Path $work ("tables\$name.jsonl.gz")
        $fs = [IO.File]::Create($file)
        $gz = New-Object IO.Compression.GZipStream($fs, [IO.Compression.CompressionLevel]::Fastest)
        $w = New-Object IO.StreamWriter($gz, (New-Object Text.UTF8Encoding($false)), 1048576)
        $keys = New-Object 'System.Collections.Generic.HashSet[long]'
        $dup = 0; $rows = 0
        $t0 = $sw.Elapsed
        $cmdT = New-SelectCommand $sql
        $rdT = $cmdT.ExecuteReader()
        try { $rows = [McLaborSqlRowWriter]::Write($rdT, [string[]]$cols, $keyIndex, $w, $keys, [ref]$dup) } finally { $rdT.Close(); $w.Dispose() }
        if ((Get-Item $file).Length -eq 0) {      # .NET writes nothing for an empty table; the website needs a valid (empty) gzip file, like the 20-byte files of the Dec 10 load
            [IO.File]::WriteAllBytes($file, [byte[]](0x1f, 0x8b, 0x08, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0a, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00))
        }
        $sha = (Get-FileHash -Algorithm SHA256 -Path $file).Hash.ToLower()
        $manifestTables[$name] = [ordered]@{ file = "tables/$name.jsonl.gz"; rows = $rows; duplicate_keys = $dup; key = $t.key; columns = $cols; sha256 = $sha; bytes = (Get-Item $file).Length }
        $totalRows += $rows; $totalDup += $dup
        Say ("{0,-36} {1,9:n0} rows  {2,6:n1} s{3}{4}" -f $name, $rows, ($sw.Elapsed - $t0).TotalSeconds, $(if ($dup) { "  ($dup duplicate key(s))" } else { '' }), $(if ($wh) { "  ($($wh.Count) column(s) withheld: not read)" } else { '' }))
    }
    $latest = $null
    try {
        $cL = New-SelectCommand 'SELECT MAX([AssignmentTimestamp]) FROM [dbo].[tblTracking]'
        $v = $cL.ExecuteScalar(); if ($v -ne $null -and $v -isnot [DBNull]) { $latest = ([DateTime]$v).ToString("yyyy-MM-dd'T'HH:mm:ss") }
    } catch { Say "  (freshness probe on tblTracking not possible: $($_.Exception.Message))" }
    Say "Database: $srvName / $dbname; latest assignment time stamp: $(if ($latest) { $latest } else { 'unknown' })"
} finally { $cn.Close() }

$manifest = [ordered]@{
    format = 'mclabor-access-export/1'; export_id = "$stamp-$pc$(if ($Lane -eq 'extra') { '-x' })"; exported_at = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'Z'")
    pc = $pc; access_file = ''; server = $(if ($isLocal) { '10.1.10.27' } else { $hostPart }); server_name = $machine; server_reported = $srvName; database = $dbname; driver = 'System.Data.SqlClient (direct, read-only)'
    source_label = $SourceLabel; latest_activity = $latest; spec_hash = $spec.spec_hash; partial = [bool](($Tables -and $Lane -ne 'extra') -or $Limit -gt 0); row_total = $totalRows; duplicate_keys_total = $totalDup
    export_method = $(if ($isLocal) { 'direct read of the local SQL Server (Export-FromLocalSql.ps1), Windows login, read-only' } else { "direct read of $machine (Export-FromLocalSql.ps1), stored SQL login, SELECT only" })
    withheld_columns = $withheldUsed; held_columns_exported = [bool]$IncludeHeld; seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); tables = $manifestTables
}
if ($Lane -eq 'extra') { $manifest['lane'] = 'extra' }        # the website loads this export on its own lane (own lock, own state, own transaction); a core manifest is unchanged
($manifest | ConvertTo-Json -Depth 6) | Out-File -FilePath (Join-Path $work 'manifest.json') -Encoding utf8
Say "Done: $($wanted.Count) table(s), $('{0:n0}' -f $totalRows) rows in $([math]::Round($sw.Elapsed.TotalSeconds,1)) s -> $SourceLabel"
$final = Join-Path $OutDir $exportName
Rename-Item -Path $work -NewName $exportName
if (-not $manifest.partial -and $Lane -eq 'core') {
    Set-Content -Path (Join-Path $OutDir 'latest.txt') -Value $exportName -Encoding ascii
    if ($Keep -gt 0) { Get-ChildItem $OutDir -Directory | Where-Object { $_.Name -match '^export-\d{8}-\d{6}$' } | Sort-Object Name -Descending | Select-Object -Skip $Keep | ForEach-Object { Remove-Item $_.FullName -Recurse -Force } }
}
Write-Output "EXPORT COMPLETE: $final"
exit 0
