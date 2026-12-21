# Sync-LocalSql.ps1 - keeps the website's mirror equal to the LOCAL SQL Server on this PC (COMP-27\SQLEXPRESS, database McLabor).
#
# What one run does (all read-only on the SQL side; never SERVER-1, never the Access file):
#   1. PAUSED flag file? -> log it and stop.            2. Only one run at a time (a named mutex; the scheduled task also ignores a second start).
#   3. Fingerprint of the approved tables (row count + checksum of the approved columns, read-only SELECTs). Same as after the last successful upload -> "NOTHING NEW", exit.
#   4. Otherwise: export the approved 85 tables (Export-FromLocalSql.ps1: manifest, checksums), fingerprint again (data must not have changed while exporting),
#      compare with the export of the last successful upload (rows added / changed / removed per table). Identical -> "NOTHING NEW" (no upload).
#      Holds the upload (and notifies) when a table would lose more than 10 % of its rows, or when -HoldIfChangedRowsOver is given and more rows would change.
#   5. Upload with the saved upload key (Upload-Export.ps1: per-file checksum check, manifest, the website validates, loads in one transaction, caps deletions, says "nothing new" itself).
#   6. Success -> remember the fingerprint. A failure (network, key, ...) -> log + Windows notification; the next scheduled run tries again.
#      The website's own gates may REJECT an export (for example: the newest record in the data is more than 5 days older than the export, 'an outdated copy'). That is not retried every
#      2 hours: the job remembers the rejection, notifies once, and waits until the local data changes (or -Resend after the owner has authorized that exact export on the website).
# Logs: <AppDir>\logs\sync-yyyyMMdd.log     Last result: <AppDir>\last-result.json     State: <AppDir>\state.json     Pause: create <AppDir>\PAUSED (Pause-Sync.ps1)
# Windows PowerShell 5.1.  No password or key is printed or logged.
[CmdletBinding()]
param(
    [string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'),
    [string]$Url = '',                  # default: settings.json
    [string]$KeyFile = '',              # default: settings.json / %LOCALAPPDATA%\MCLabor\upload-key.bin
    [string]$SqlServer = '',            # default: settings.json / localhost,1433
    [string]$BaselineExport = '',       # an export folder known to be what the website already holds (first run only; later runs use the last uploaded export)
    [int]$HoldIfChangedRowsOver = -2,   # -2: settings.json; -1: no limit; N: hold the upload when more than N rows would change
    [switch]$Force,                     # ignore the "nothing changed" fingerprint (still compares with the last upload)
    [switch]$CheckOnly,                 # only fingerprint and compare with the state; export and upload nothing
    [switch]$ExportOnly,                # export + compare, do not upload
    [string]$ExpectTables = '',         # comma list: hold the upload if any OTHER table differs from what the website holds (a controlled first run)
    [switch]$Resend,                    # send the export the website REJECTED once more, unchanged (same export id) - after the owner authorized it on the website
    [switch]$NoNotify
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$sw = [Diagnostics.Stopwatch]::StartNew()

# ---------------------------------------------------------------- settings, folders, log
$settings = @{ url = 'https://frontend-production-f142ea42.up.railway.app'; keyFile = (Join-Path $env:LOCALAPPDATA 'MCLabor\upload-key.bin'); sqlServer = 'localhost,1433'; keepExports = 3; holdIfChangedRowsOver = -1; maxDeletePercent = 10; uploadWaitMinutes = 180 }
$sf = Join-Path $AppDir 'settings.json'
if (Test-Path $sf) { $j = Get-Content $sf -Raw | ConvertFrom-Json; foreach ($p in $j.PSObject.Properties) { $settings[$p.Name] = $p.Value } }
if ($Url) { $settings.url = $Url }
if ($KeyFile) { $settings.keyFile = $KeyFile }
if ($SqlServer) { $settings.sqlServer = $SqlServer }
if ($HoldIfChangedRowsOver -ne -2) { $settings.holdIfChangedRowsOver = $HoldIfChangedRowsOver }
$settings.url = ([string]$settings.url).TrimEnd('/')
$logDir = Join-Path $AppDir 'logs'; $expDir = Join-Path $AppDir 'exports'
New-Item -ItemType Directory -Force $logDir, $expDir | Out-Null
$logFile = Join-Path $logDir ("sync-{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
function Log([string]$m) { $line = "{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m; Write-Output $line; Add-Content -Path $logFile -Value $line -Encoding UTF8 }
Get-ChildItem $logDir -Filter 'sync-*.log' -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-60) } | Remove-Item -Force -ErrorAction SilentlyContinue
$resultFile = Join-Path $AppDir 'last-result.json'
$stateFile = Join-Path $AppDir 'state.json'
function Save-Result([string]$status, [string]$detail, $extra = @{}) {
    $o = [ordered]@{ finished = (Get-Date).ToString('s'); status = $status; detail = $detail; seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); url = $settings.url }
    foreach ($k in $extra.Keys) { $o[$k] = $extra[$k] }
    ($o | ConvertTo-Json -Depth 5) | Out-File -FilePath $resultFile -Encoding utf8
}
function Notify([string]$title, [string]$text) {
    if ($NoNotify) { return }
    try {
        [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        [void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
        $xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $nodes = $xml.GetElementsByTagName('text'); [void]$nodes.Item(0).AppendChild($xml.CreateTextNode($title)); [void]$nodes.Item(1).AppendChild($xml.CreateTextNode($text))
        $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe').Show($toast)
    } catch {
        try {
            Add-Type -AssemblyName System.Windows.Forms; $ni = New-Object System.Windows.Forms.NotifyIcon
            $ni.Icon = [System.Drawing.SystemIcons]::Warning; $ni.Visible = $true; $ni.ShowBalloonTip(15000, $title, $text, [System.Windows.Forms.ToolTipIcon]::Warning); Start-Sleep -Seconds 6; $ni.Dispose()
        } catch { Log "(could not show a Windows notification: $($_.Exception.Message))" }
    }
}

# ---------------------------------------------------------------- pause, single instance
if (Test-Path (Join-Path $AppDir 'PAUSED')) { Log "PAUSED: the file $(Join-Path $AppDir 'PAUSED') exists - nothing done (Resume-Sync.ps1 removes it)."; Save-Result 'paused' 'PAUSED flag file present'; exit 0 }
$mutexName = 'Global\MCLaborSync-' + (([BitConverter]::ToString([Security.Cryptography.SHA1]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($AppDir.ToLower())))).Replace('-', '').Substring(0, 12))
$mutex = New-Object Threading.Mutex($false, $mutexName)
$have = $false
try { $have = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $have = $true }
if (-not $have) { Log "SKIPPED: another sync run is already in progress."; Save-Result 'skipped' 'another run in progress'; exit 0 }

try {
    Log "---- sync run starts (user $env:USERNAME, PC $env:COMPUTERNAME, website $($settings.url))"
    $exporter = Join-Path $here 'Export-FromLocalSql.ps1'; $uploader = Join-Path $here 'Upload-Export.ps1'; $specFile = Join-Path $here 'approved-columns.json'
    foreach ($f in $exporter, $uploader, $specFile) { if (-not (Test-Path $f)) { throw "missing file: $f" } }
    $state = @{}
    if (Test-Path $stateFile) { $sj = Get-Content $stateFile -Raw | ConvertFrom-Json; foreach ($p in $sj.PSObject.Properties) { $state[$p.Name] = $p.Value } }
    if ($state.url -and $state.url -ne $settings.url) { Log "NOTE: the saved state belongs to $($state.url), not $($settings.url); it is ignored."; $state = @{} }
    $spec = Get-Content $specFile -Raw | ConvertFrom-Json

    # ------------------------------------------------------------ 3. fingerprint (read-only SELECTs on the local instance only)
    Add-Type -AssemblyName System.Data
    function Get-Fingerprint {
        $hostPart = ([string]$settings.sqlServer -split '[,\\]')[0].Trim().ToLower()
        if ($hostPart -notin @('localhost', '127.0.0.1', '.', '(local)', $env:COMPUTERNAME.ToLower())) { throw "Refusing to read '$($settings.sqlServer)': only the local SQL Server on this PC may be read." }
        $cn = New-Object System.Data.SqlClient.SqlConnection("Server=$($settings.sqlServer);Database=McLabor;Integrated Security=SSPI;Application Name=MCLaborSync-check;ApplicationIntent=ReadOnly;Connect Timeout=15;Encrypt=False")
        $cn.Open()
        try {
            function Q([string]$sql) { if ($sql -notmatch '^\s*SELECT\s') { throw 'only SELECT is allowed' }; $c = $cn.CreateCommand(); $c.CommandText = $sql; $c.CommandTimeout = 0; return $c }
            $c = Q "SELECT CAST(SERVERPROPERTY('MachineName') AS nvarchar(128)), CAST(SERVERPROPERTY('InstanceName') AS nvarchar(128)), DB_NAME()"
            $r = $c.ExecuteReader(); [void]$r.Read(); $m = $r.GetString(0); $i = $r.GetString(1); $d = $r.GetString(2); $r.Close()
            if ($m.ToLower() -ne $env:COMPUTERNAME.ToLower() -or $i.ToUpper() -ne 'SQLEXPRESS' -or $d.ToLower() -ne 'mclabor') { throw "The SQL Server reached is $m\$i / $d, not this PC's SQLEXPRESS / McLabor. Nothing read." }
            $types = @{}
            $c = Q "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='dbo'"
            $r = $c.ExecuteReader(); while ($r.Read()) { $types[$r.GetString(0) + '|' + $r.GetString(1)] = $r.GetString(2) }; $r.Close()
            $parts = New-Object System.Collections.Generic.List[string]; $rows = 0L
            foreach ($t in $spec.tables) {
                $cols = @($t.columns | Where-Object { $types[$t.name + '|' + $_] -and $types[$t.name + '|' + $_] -notin @('text', 'ntext', 'image', 'xml') })
                if (-not $cols) { $expr = '0' } else { $expr = 'CHECKSUM_AGG(BINARY_CHECKSUM(' + (($cols | ForEach-Object { "[$_]" }) -join ',') + '))' }
                $c = Q "SELECT COUNT_BIG(*), $expr FROM [dbo].[$($t.name)] WITH (NOLOCK)"
                $r = $c.ExecuteReader(); [void]$r.Read(); $n = $r.GetInt64(0); $ck = if ($r.IsDBNull(1)) { 0 } else { [long]$r.GetValue(1) }; $r.Close()
                $parts.Add("$($t.name):$n`:$ck"); $rows += $n
            }
            $c = Q "SELECT MAX(restore_date) FROM msdb.dbo.restorehistory WHERE destination_database_name='McLabor'"
            $restore = ''; try { $v = $c.ExecuteScalar(); if ($v -isnot [DBNull] -and $v) { $restore = ([DateTime]$v).ToString('s') } } catch { }
            $hash = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes(($parts -join "`n")))).Replace('-', '').ToLower()
            return [pscustomobject]@{ hash = $hash; rows = $rows; tables = $parts.Count; restore = $restore }
        } finally { $cn.Close() }
    }
    $t0 = $sw.Elapsed
    $fp = Get-Fingerprint
    Log ("Fingerprint of the local McLabor data: {0:n0} rows in {1} approved tables ({2:n1} s); the database was last restored {3}." -f $fp.rows, $fp.tables, ($sw.Elapsed - $t0).TotalSeconds, $(if ($fp.restore) { $fp.restore } else { '(unknown)' }))
    if ($Resend) {
        if (-not $state.rejectedExport -or -not (Test-Path (Join-Path $state.rejectedExport 'manifest.json'))) { throw "-Resend: there is no rejected export kept on this PC." }
        $newFolder = [string]$state.rejectedExport; $newManifest = Get-Content (Join-Path $newFolder 'manifest.json') -Raw | ConvertFrom-Json
        Log "RESEND: sending the rejected export $($newManifest.export_id) again, unchanged."
    }
    elseif (-not $Force -and $state.rejectedFingerprint -and $state.rejectedFingerprint -eq $fp.hash) {
        Log "HELD: the website rejected exactly this data on $($state.rejectedAt): $($state.rejectedReason) Not sent again until the local data changes (or -Resend after the owner authorized it)."
        Save-Result 'rejected' ([string]$state.rejectedReason) @{ rejectedAt = $state.rejectedAt }
        exit 0
    }
    if (-not $Resend -and -not $Force -and $state.fingerprint -and $state.fingerprint -eq $fp.hash) {
        Log "NOTHING NEW: the local McLabor data is unchanged since the last successful upload ($($state.lastUploadAt))."
        Save-Result 'nothing-new' "unchanged since $($state.lastUploadAt)" @{ rows = $fp.rows }
        exit 0
    }
    if ($CheckOnly) { Log "CHECK ONLY: the data $(if ($state.fingerprint) { 'CHANGED since the last upload' } else { 'has never been uploaded by this job' }); nothing exported or uploaded."; Save-Result 'check-only' 'changed or never uploaded' @{ rows = $fp.rows }; exit 0 }

    # ------------------------------------------------------------ 4. export
    function Run-Child([string]$script, [string[]]$arguments) {
        $ErrorActionPreference = 'Continue'     # stderr lines of a child must not become terminating errors
        $out = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script @arguments 2>&1 | ForEach-Object { "$_" }
        $code = $LASTEXITCODE
        foreach ($l in $out) { if ($l.Trim()) { Log ("    " + $l) } }
        return [pscustomobject]@{ code = $code; lines = @($out) }
    }
    if (-not $Resend) {
    Log "The data changed (or was never uploaded): exporting the approved tables."
    $ex = Run-Child $exporter @('-OutDir', $expDir, '-SqlServer', [string]$settings.sqlServer)
    $folderLine = $ex.lines | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
    if ($ex.code -ne 0 -or -not $folderLine) { throw "the export did not complete (see the lines above)" }
    $newFolder = $folderLine.Substring('EXPORT COMPLETE:'.Length).Trim()
    $newManifest = Get-Content (Join-Path $newFolder 'manifest.json') -Raw | ConvertFrom-Json
    $fp2 = Get-Fingerprint
    if ($fp2.hash -ne $fp.hash) { throw "the local data changed while it was being exported; nothing uploaded (the next run will try again)" }
    Log ("Export {0} complete: {1:n0} rows, newest assignment {2}." -f $newManifest.export_id, $newManifest.row_total, $newManifest.latest_activity)
    }

    # ------------------------------------------------------------ compare with what the website already holds
    Add-Type -TypeDefinition @"
using System; using System.IO; using System.IO.Compression; using System.Collections.Generic;
public static class McLaborCompare {
    static ulong H(string s) { ulong h = 14695981039346656037UL; foreach (char c in s) { h ^= c; h *= 1099511628211UL; } return h; }
    // returns {lines only in newGz, lines only in oldGz, lines in newGz}
    public static long[] Diff(string newGz, string oldGz) {
        var oldSet = new HashSet<ulong>(); long oldN = 0;
        using (var s = new StreamReader(new GZipStream(File.OpenRead(oldGz), CompressionMode.Decompress), new System.Text.UTF8Encoding(false), false, 1 << 20)) { string l; while ((l = s.ReadLine()) != null) { if (l.Length == 0) continue; oldSet.Add(H(l)); oldN++; } }
        var matched = new HashSet<ulong>(); long newOnly = 0, newN = 0;
        using (var s = new StreamReader(new GZipStream(File.OpenRead(newGz), CompressionMode.Decompress), new System.Text.UTF8Encoding(false), false, 1 << 20)) { string l; while ((l = s.ReadLine()) != null) { if (l.Length == 0) continue; newN++; ulong h = H(l); if (oldSet.Contains(h)) matched.Add(h); else newOnly++; } }
        return new long[] { newOnly, oldN - matched.Count, newN };
    }
}
"@ -ErrorAction SilentlyContinue
    $ref = ''
    if ($Resend) { } elseif ($state.lastExport -and (Test-Path (Join-Path $state.lastExport 'manifest.json'))) { $ref = [string]$state.lastExport }
    elseif ($BaselineExport -and (Test-Path (Join-Path $BaselineExport 'manifest.json'))) { $ref = $BaselineExport }
    $changedRows = 0L; $addedOrChanged = 0L; $removed = 0L; $changedTables = @(); $massDelete = @()
    if ($ref) {
        $refManifest = Get-Content (Join-Path $ref 'manifest.json') -Raw | ConvertFrom-Json
        Log "Comparing with the export the website holds: $(Split-Path -Leaf $ref) ($($refManifest.export_id), newest assignment $($refManifest.latest_activity))."
        foreach ($tp in $newManifest.tables.PSObject.Properties) {
            $name = $tp.Name; $nt = $tp.Value; $ot = $refManifest.tables.$name
            if ($ot -and $ot.sha256 -eq $nt.sha256) { continue }
            if (-not $ot) { $changedTables += $name; $changedRows += [long]$nt.rows; $addedOrChanged += [long]$nt.rows; continue }
            $d = [McLaborCompare]::Diff((Join-Path $newFolder ($nt.file -replace '/', '\')), (Join-Path $ref ($ot.file -replace '/', '\')))
            if ($d[0] -eq 0 -and $d[1] -eq 0) { continue }
            $changedTables += $name
            $changedRows += [Math]::Max($d[0], $d[1]); $addedOrChanged += $d[0]; $removed += [Math]::Max(0, [long]$ot.rows - [long]$nt.rows)
            $shrink = [long]$ot.rows - [long]$nt.rows
            if ($ot.rows -gt 0 -and $shrink -gt 100 -and ($shrink * 100.0 / $ot.rows) -gt [double]$settings.maxDeletePercent) { $massDelete += ("{0} ({1:n0} of {2:n0} rows would disappear)" -f $name, $shrink, $ot.rows) }
            Log ("    {0,-36} {1,8:n0} new/changed rows, {2,8:n0} old rows replaced or removed" -f $name, $d[0], $d[1])
        }
        Log ("Difference: {0} table(s) differ; about {1:n0} row(s) would change ({2:n0} new or changed, {3:n0} fewer rows overall)." -f $changedTables.Count, $changedRows, $addedOrChanged, $removed)
    } else {
        Log "No earlier export to compare with (first run of this job)."
    }
    if ($ExpectTables -and -not $Resend) {
        $allowed = @($ExpectTables.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        $other = @($changedTables | Where-Object { $_ -notin $allowed })
        if (-not $ref -or $other) {
            $msg = "HELD: tables outside the expected list differ (" + $(if ($ref) { $other -join ', ' } else { 'no export to compare with' }) + "). Nothing uploaded."
            Log $msg; Save-Result 'held' $msg @{ changedRows = $changedRows; export = $newManifest.export_id }; Notify 'MC Labor sync HELD' $msg; exit 3
        }
    }
    if ($massDelete -and -not $Resend) {
        $msg = "HELD: " + ($massDelete -join '; ') + ' - more than ' + $settings.maxDeletePercent + ' % of a table would be removed. Nothing uploaded.'
        Log $msg; Save-Result 'held' $msg @{ changedRows = $changedRows; export = $newManifest.export_id }
        Notify 'MC Labor sync HELD' $msg; exit 3
    }
    if (-not $Resend -and $ref -and $changedRows -eq 0) {
        $state.fingerprint = $fp.hash; $state.lastUploadAt = (Get-Date).ToString('s'); $state.lastExport = $newFolder; $state.url = $settings.url; $state.note = 'identical to the export the website holds'
        ($state | ConvertTo-Json -Depth 4) | Out-File -FilePath $stateFile -Encoding utf8
        Log "NOTHING NEW: the export is identical to what the website already holds ($(Split-Path -Leaf $ref)); nothing uploaded."
        Save-Result 'nothing-new' 'export identical to the last uploaded export' @{ rows = $newManifest.row_total; export = $newManifest.export_id }
        exit 0
    }
    if (-not $Resend -and -not $ref -and [int]$settings.holdIfChangedRowsOver -ge 0) {
        $msg = 'HELD: there is no earlier export to measure the change against and a change limit is set; nothing uploaded.'
        Log $msg; Save-Result 'held' $msg @{ export = $newManifest.export_id }; Notify 'MC Labor sync HELD' $msg; exit 3
    }
    if (-not $Resend -and [int]$settings.holdIfChangedRowsOver -ge 0 -and $changedRows -gt [int]$settings.holdIfChangedRowsOver) {
        $msg = ("HELD: {0:n0} rows would change, more than the limit of {1:n0}. Nothing uploaded (the export is kept: {2})." -f $changedRows, $settings.holdIfChangedRowsOver, $newFolder)
        Log $msg; Save-Result 'held' $msg @{ changedRows = $changedRows; export = $newManifest.export_id; exportFolder = $newFolder }
        Notify 'MC Labor sync HELD' $msg; exit 3
    }
    if ($ExportOnly) { Log "EXPORT ONLY: exported and compared; nothing uploaded."; Save-Result 'export-only' 'not uploaded' @{ changedRows = $changedRows; export = $newManifest.export_id }; exit 0 }

    # ------------------------------------------------------------ 5. upload (the website validates, loads in one transaction, caps deletions)
    Log "Uploading $($newManifest.export_id) to $($settings.url) ..."
    $up = Run-Child $uploader @('-Url', [string]$settings.url, '-ExportFolder', $newFolder, '-KeyFile', [string]$settings.keyFile, '-Wait', '-WaitMinutes', [string]$settings.uploadWaitMinutes)
    $okLine = $up.lines | Where-Object { $_ -like 'WEBSITE LOADED*' -or $_ -like 'WEBSITE UNCHANGED*' } | Select-Object -Last 1
    $rejLine = $up.lines | Where-Object { $_ -like 'WEBSITE REJECTED*' } | Select-Object -Last 1
    if ($rejLine) {
        $reason = ([string]$rejLine -replace '^WEBSITE REJECTED THE EXPORT \(([^)]*)\):\s*', '$1: ')
        $state.rejectedFingerprint = $fp.hash; $state.rejectedAt = (Get-Date).ToString('s'); $state.rejectedExport = $newFolder; $state.rejectedReason = $reason.Substring(0, [Math]::Min(300, $reason.Length)); $state.url = $settings.url
        ($state | ConvertTo-Json -Depth 4) | Out-File -FilePath $stateFile -Encoding utf8
        Log "REJECTED BY THE WEBSITE (its own safeguards; its data was NOT changed): $reason"
        Save-Result 'rejected' $reason @{ export = $newManifest.export_id; exportFolder = $newFolder }
        Notify 'MC Labor sync: the website REJECTED the data' ($reason.Substring(0, [Math]::Min(170, $reason.Length)) + " (log: $logFile)")
        exit 4
    }
    if ($up.code -ne 0 -or -not $okLine) { $why = ($up.lines | Where-Object { $_ -match 'STOPPED|refused|failed' } | Select-Object -Last 1); throw "the upload did not complete: $why" }
    $state.fingerprint = $fp.hash; $state.rejectedFingerprint = $null; $state.rejectedExport = $null; $state.lastUploadAt = (Get-Date).ToString('s'); $state.lastExport = $newFolder; $state.url = $settings.url; $state.note = $okLine
    ($state | ConvertTo-Json -Depth 4) | Out-File -FilePath $stateFile -Encoding utf8
    Log "UPLOAD DONE: $okLine"
    Save-Result 'uploaded' $okLine @{ rows = $newManifest.row_total; export = $newManifest.export_id; changedRows = $changedRows }
    # keep the newest exports and the one the website holds
    Get-ChildItem $expDir -Directory | Where-Object { $_.Name -match '^export-\d{8}-\d{6}$' } | Sort-Object Name -Descending | Select-Object -Skip ([int]$settings.keepExports) |
        Where-Object { $_.FullName -ne $state.lastExport -and $_.FullName -ne $state.rejectedExport } | ForEach-Object { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
    exit 0
}
catch {
    $m = $_.Exception.Message
    Log "FAILED: $m"
    Save-Result 'failed' $m
    Notify 'MC Labor sync FAILED' ($m.Substring(0, [Math]::Min(180, $m.Length)) + " (log: $logFile)")
    exit 2
}
finally {
    try { Log ("---- sync run ends after {0:n0} s" -f $sw.Elapsed.TotalSeconds) } catch { }
    try { $mutex.ReleaseMutex() } catch { }
    $mutex.Dispose()
}
