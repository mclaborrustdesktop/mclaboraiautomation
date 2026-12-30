# Sync-LocalSql.ps1 - keeps the website's mirror equal to the McLabor SQL database that settings.json names: the LOCAL SQL Server on this PC (Windows login),
# or SERVER-1 with a login kept in Windows Credential Manager (Set-SyncSource.ps1 switches; SqlSource.ps1 refuses every other server and every statement that is not one SELECT).
#
# What one run does (all read-only on the SQL side: SELECT only, each statement's type logged; never the Access file):
#   1. PAUSED flag file? -> log it and stop.            2. Only one run at a time (a named mutex; the scheduled task also ignores a second start).
#   3. Fingerprint of the approved tables (row count + checksum of the approved columns, read-only SELECTs). Same as after the last successful upload -> "NOTHING NEW", exit.
#   4. Otherwise: export the approved tables (Export-FromLocalSql.ps1: manifest, checksums), fingerprint again; the tables that changed while the export ran are read again,
#      alone, up to rereadTries times (SyncLogic.ps1); what is still moving is uploaded as last read and the next run picks up the rest (a busy office no longer defers a run),
#      compare with the export of the last successful upload (rows added / changed / removed per table). Identical -> "NOTHING NEW" (no upload).
#      Holds the upload (and notifies) when a table would lose more than 10 % of its rows, or when -HoldIfChangedRowsOver is given and more rows would change.
#   5. Upload with the saved upload key (Upload-Export.ps1: a dropped connection is retried up to uploadRetries times per request; per-file checksum check, manifest, the website validates, loads in one transaction, caps deletions, says "nothing new" itself).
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
    [string]$UseExport = '',            # upload THIS complete export folder (made by an -ExportOnly run that was reviewed) instead of exporting again; the next run re-checks the data
    [switch]$Resend,                    # send the export the website REJECTED once more, unchanged (same export id) - after the owner authorized it on the website
    [switch]$NoNotify
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$sw = [Diagnostics.Stopwatch]::StartNew()

# ---------------------------------------------------------------- settings, folders, log
$settings = @{ url = 'https://frontend-production-f142ea42.up.railway.app'; keyFile = (Join-Path $env:LOCALAPPDATA 'MCLabor\upload-key.bin'); sqlServer = 'localhost,1433'; keepExports = 2; holdIfChangedRowsOver = -1; maxDeletePercent = 10; uploadWaitMinutes = 180
               withholdEmployeeContact = $true                                             # false (only after the owner approved it): the employee contact columns of withheld-columns.json are exported too
               withholdSecrets = $true                                                     # false (only when the owner says so): SSN, bank account / routing number and passwords (held-columns.json) are exported too
               volatileTables = @('tblConcurrentOfficeStaff', 'tblOfficeStaffActivity')    # presence / activity: may change while an export runs
               rereadTries = 3                                                            # how often the tables that changed during an export are read again before uploading anyway
               uploadRetries = 3                                                          # how often a dropped connection is retried during the upload
               extraLane = 'off' }                                                        # 'on': after each run, the tables the screens do not read yet are kept current too (Sync-ExtraTables.ps1, on its own)
$sf = Join-Path $AppDir 'settings.json'
if (Test-Path $sf) { $j = Get-Content $sf -Raw | ConvertFrom-Json; foreach ($p in $j.PSObject.Properties) { $settings[$p.Name] = $p.Value } }
if ($Url) { $settings.url = $Url }
if ($KeyFile) { $settings.keyFile = $KeyFile }
if ($SqlServer) { $settings.sqlServer = $SqlServer }
if ($HoldIfChangedRowsOver -ne -2) { $settings.holdIfChangedRowsOver = $HoldIfChangedRowsOver }
$settings.url = ([string]$settings.url).TrimEnd('/')
foreach ($k in 'sqlCredential', 'expectMachine', 'sqlLoginTemporary') { if (-not $settings.ContainsKey($k)) { $settings[$k] = '' } }
$logDir = Join-Path $AppDir 'logs'; $expDir = Join-Path $AppDir 'exports'
New-Item -ItemType Directory -Force $logDir, $expDir | Out-Null
$logFile = Join-Path $logDir ("sync-{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
function Log([string]$m) { $line = "{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m; Write-Output $line; Add-Content -Path $logFile -Value $line -Encoding UTF8 }
Get-ChildItem $logDir -Filter 's*-*.log' -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(sync|statements)-\d{8}\.log$' } | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-60) } | Remove-Item -Force -ErrorAction SilentlyContinue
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
    foreach ($f in $exporter, $uploader, $specFile, (Join-Path $here 'SyncLogic.ps1')) { if (-not (Test-Path $f)) { throw "missing file: $f" } }
    $state = @{}
    if (Test-Path $stateFile) { $sj = Get-Content $stateFile -Raw | ConvertFrom-Json; foreach ($p in $sj.PSObject.Properties) { $state[$p.Name] = $p.Value } }
    if ($state.url -and $state.url -ne $settings.url) { Log "NOTE: the saved state belongs to $($state.url), not $($settings.url); it is ignored."; $state = @{} }
    $spec = Get-Content $specFile -Raw | ConvertFrom-Json

    # ------------------------------------------------------------ 3. fingerprint (read-only SELECTs on the local instance only)
    Add-Type -AssemblyName System.Data
    . (Join-Path $here 'SqlSource.ps1')
    . (Join-Path $here 'SyncLogic.ps1')
    $stmtLog = Join-Path $logDir ("statements-{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
    $script:McLaborStatementLog = $stmtLog
    $isLocal = Test-McLaborLocalHost ([string]$settings.sqlServer)
    $expectMachine = if ($settings.expectMachine) { [string]$settings.expectMachine } elseif ($isLocal) { $env:COMPUTERNAME } else { '' }
    $srcName = if ($isLocal) { 'the local McLabor data' } else { "the McLabor data on $expectMachine" }
    Log ("Source: {0}{1}. SELECT only; statement types are logged in {2}." -f $settings.sqlServer, $(if ($isLocal) { ' (this PC, Windows login)' } elseif ($settings.sqlLoginTemporary) { ' (TEMPORARY: login of the Access links, from Windows Credential Manager - switch with Set-SyncSource.ps1 -Login mclabor_web_sync)' } else { ' (read-only login from Windows Credential Manager)' }), (Split-Path -Leaf $stmtLog))
    $withholdOn = -not ($settings.withholdEmployeeContact -is [bool] -and $settings.withholdEmployeeContact -eq $false)
    $secretsHeld = -not ($settings.withholdSecrets -is [bool] -and $settings.withholdSecrets -eq $false)
    $heldMap = Get-McLaborWithheld (Join-Path $here 'held-columns.json') $secretsHeld
    $withheld = Join-McLaborWithheld (Get-McLaborWithheld (Join-Path $here 'withheld-columns.json') $withholdOn) $heldMap
    Log $(if ($secretsHeld) { "SSN, bank account / routing number and passwords are HELD (read as NULL, never exported): $(($heldMap.Values | ForEach-Object { $_.Count } | Measure-Object -Sum).Sum) column(s)." } else { 'SSN, bank account / routing number and passwords are EXPORTED (settings.json withholdSecrets = false).' })
    Log $(if ($withholdOn) { "Employee contact columns are WITHHELD (read as NULL, never exported)." } else { 'Employee contact columns are EXPORTED (settings.json withholdEmployeeContact = false).' })
    function Get-Fingerprint {
        # SqlSource.ps1 opens the connection (local instance, or an approved server with the login from Windows Credential Manager) and lets only one plain SELECT through
        $cn = Open-McLaborSql -SqlServer ([string]$settings.sqlServer) -CredentialTarget ([string]$settings.sqlCredential) -AppName 'MCLaborSync-check'
        try {
            function Q([string]$sql) { return (New-McLaborSelect $cn $sql) }
            [void](Assert-McLaborServer $cn $expectMachine)
            $types = @{}
            $c = Q "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='dbo'"
            $r = $c.ExecuteReader(); while ($r.Read()) { $types[$r.GetString(0) + '|' + $r.GetString(1)] = $r.GetString(2) }; $r.Close()
            $parts = New-Object System.Collections.Generic.List[string]; $rows = 0L; $map = @{}
            foreach ($t in $spec.tables) {
                $wh = @($withheld[$t.name])
                $cols = @($t.columns | Where-Object { $_ -notin $wh -and $types[$t.name + '|' + $_] -and $types[$t.name + '|' + $_] -notin @('text', 'ntext', 'image', 'xml') })
                if (-not $cols) { $expr = '0' } else { $expr = 'CHECKSUM_AGG(BINARY_CHECKSUM(' + (($cols | ForEach-Object { "[$_]" }) -join ',') + '))' }
                $c = Q "SELECT COUNT_BIG(*), $expr FROM [dbo].[$($t.name)] WITH (NOLOCK)"
                $r = $c.ExecuteReader(); [void]$r.Read(); $n = $r.GetInt64(0); $ck = if ($r.IsDBNull(1)) { 0 } else { [long]$r.GetValue(1) }; $r.Close()
                $parts.Add("$($t.name):$n`:$ck"); $rows += $n; $map[$t.name] = "$n`:$ck"
            }
            $restore = ''
            if ($isLocal) {      # the restore date only matters for the local copy; nothing outside McLabor is read on another server
                $c = Q "SELECT MAX(restore_date) FROM msdb.dbo.restorehistory WHERE destination_database_name='McLabor'"
                try { $v = $c.ExecuteScalar(); if ($v -isnot [DBNull] -and $v) { $restore = ([DateTime]$v).ToString('s') } } catch { }
            }
            $hash = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes(($parts -join "`n")))).Replace('-', '').ToLower()
            return [pscustomobject]@{ hash = $hash; rows = $rows; tables = $parts.Count; restore = $restore; map = $map }
        } finally { $cn.Close() }
    }
    $t0 = $sw.Elapsed
    $fp = Get-Fingerprint
    Log ("Fingerprint of {4}: {0:n0} rows in {1} approved tables ({2:n1} s){3}." -f $fp.rows, $fp.tables, ($sw.Elapsed - $t0).TotalSeconds, $(if ($isLocal) { '; the database was last restored ' + $(if ($fp.restore) { $fp.restore } else { '(unknown)' }) } else { '' }), $srcName)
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
        Log "NOTHING NEW: $srcName is unchanged since the last successful upload ($($state.lastUploadAt))."
        Save-Result 'nothing-new' "unchanged since $($state.lastUploadAt)" @{ rows = $fp.rows }
        exit 0
    }
    $settle = $null; $stillMoving = @()
    $seenHash = $fp.hash      # what a rejection by the website is remembered under (the data as last seen on the server)
    if ($CheckOnly) { Log "CHECK ONLY: the data $(if ($state.fingerprint) { 'CHANGED since the last upload' } else { 'has never been uploaded by this job' }); nothing exported or uploaded."; Save-Result 'check-only' 'changed or never uploaded' @{ rows = $fp.rows }; exit 0 }

    # ------------------------------------------------------------ 4. export
    # keep the newest exports (settings.json keepExports) plus the one the website holds and a rejected one that may be re-sent
    function Remove-OldExports {
        Get-ChildItem $expDir -Directory | Where-Object { $_.Name -match '^export-\d{8}-\d{6}$' } | Sort-Object Name -Descending | Select-Object -Skip ([int]$settings.keepExports) |
            Where-Object { $_.FullName -ne $state.lastExport -and $_.FullName -ne $state.rejectedExport } | ForEach-Object { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
    }
    function Run-Child([string]$script, [string[]]$arguments) {
        $ErrorActionPreference = 'Continue'     # stderr lines of a child must not become terminating errors
        $out = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script @arguments 2>&1 | ForEach-Object { "$_" }
        $code = $LASTEXITCODE
        foreach ($l in $out) { if ($l.Trim()) { Log ("    " + $l) } }
        return [pscustomobject]@{ code = $code; lines = @($out) }
    }
    if ($UseExport) {
        if (-not (Test-Path (Join-Path $UseExport 'manifest.json'))) { throw "-UseExport: no manifest.json in $UseExport" }
        $newFolder = (Resolve-Path $UseExport).Path; $newManifest = Get-Content (Join-Path $newFolder 'manifest.json') -Raw | ConvertFrom-Json
        if ($newManifest.partial) { throw '-UseExport: that export is partial; it is never uploaded.' }
        Log "USING the reviewed export $($newManifest.export_id) ($('{0:n0}' -f $newManifest.row_total) rows, newest assignment $($newManifest.latest_activity)); not exporting again."
    }
    elseif (-not $Resend) {
    # A server in use changes while it is read. The export is read once in full; the tables whose fingerprint moved between the check before and the check after are then read
    # again, alone, up to rereadTries times (SyncLogic.ps1). What is still moving after that is uploaded as last read: the next scheduled run picks up the rest. Nothing is deferred
    # for a busy office any more. The website's safeguards (no going backwards, deletion cap, rebuild list, presence table) judge the upload exactly as before.
    $volatile = @($settings.volatileTables | ForEach-Object { [string]$_ }); $maxRereads = [Math]::Max(0, [int]$settings.rereadTries)
    $exArgs = @('-SqlServer', [string]$settings.sqlServer, '-StatementLog', $stmtLog)
    if (-not $isLocal) { $exArgs += @('-SqlCredential', [string]$settings.sqlCredential, '-ExpectMachine', $expectMachine) }
    if (-not $withholdOn) { $exArgs += '-IncludeWithheld' }
    if (-not $secretsHeld) { $exArgs += '-IncludeHeld' }
    $rereadDir = Join-Path $expDir 'reread'
    if (Test-Path $rereadDir) { Remove-Item $rereadDir -Recurse -Force -ErrorAction SilentlyContinue }
    Get-ChildItem $expDir -Directory -Filter 'export-*.partial' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue    # left by a run that was cut off (restart)
    Log "The data changed (or was never uploaded): exporting the approved tables."
    $ex = Run-Child $exporter (@('-OutDir', $expDir) + $exArgs)
    $folderLine = $ex.lines | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
    if ($ex.code -ne 0 -or -not $folderLine) { throw "the export did not complete (see the lines above)" }
    $newFolder = $folderLine.Substring('EXPORT COMPLETE:'.Length).Trim()
    $fpB = Get-Fingerprint
    $settle = Invoke-McLaborSettle -Before $fp.map -After $fpB.map -Volatile $volatile -MaxRereads $maxRereads -Log { param($m) Log $m } -Fingerprint { $script:fpLast = Get-Fingerprint; $script:fpLast.map } -Reread {
        param($tables)
        $rx = Run-Child $exporter (@('-OutDir', $rereadDir, '-Tables', ($tables -join ',')) + $exArgs)
        $line = $rx.lines | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
        if ($rx.code -ne 0 -or -not $line) { throw "the re-read of $($tables -join ', ') did not complete (see the lines above)" }
        $part = $line.Substring('EXPORT COMPLETE:'.Length).Trim()
        [void](Merge-McLaborReread $newFolder $part ([string[]]$tables))
        Remove-Item $part -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path $rereadDir) { Remove-Item $rereadDir -Recurse -Force -ErrorAction SilentlyContinue }
    $newManifest = Get-Content (Join-Path $newFolder 'manifest.json') -Raw | ConvertFrom-Json
    if ($settle.rounds -gt 0) { $fpB = $script:fpLast }
    $stillMoving = @($settle.moving)
    if ($settle.rounds -eq 0 -and $settle.settled) { if (-not $settle.exact) { Log 'NOTE: only presence / activity tables changed while the export ran; the business tables were stable.' } }
    elseif ($settle.settled) { Log "SETTLED after $($settle.rounds) re-read(s) of $($settle.reread -join ', '): every business table is exported exactly as the server holds it." }
    else { Log "STILL MOVING after $($settle.rounds) re-read(s): $($stillMoving -join ', '). Uploading what was read; the next scheduled run picks up the rest." }
    # Remembered after the upload: the fingerprint of exactly what was exported. When a table could not be pinned down the job remembers none, so the next run exports again.
    $seenHash = $fpB.hash
    $fp = [pscustomobject]@{ hash = $(if ($settle.exact) { $fpB.hash } else { '' }); rows = $fpB.rows; tables = $fpB.tables; restore = $fpB.restore; map = $fpB.map }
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
        $state.fingerprint = $(if ($UseExport) { '' } else { $fp.hash }); $state.lastUploadAt = (Get-Date).ToString('s'); $state.lastExport = $newFolder; $state.url = $settings.url; $state.note = 'identical to the export the website holds'
        ($state | ConvertTo-Json -Depth 4) | Out-File -FilePath $stateFile -Encoding utf8
        Log "NOTHING NEW: the export is identical to what the website already holds ($(Split-Path -Leaf $ref)); nothing uploaded."
        Remove-OldExports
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
    $up = Run-Child $uploader @('-Url', [string]$settings.url, '-ExportFolder', $newFolder, '-KeyFile', [string]$settings.keyFile, '-Wait', '-WaitMinutes', [string]$settings.uploadWaitMinutes, '-Retries', [string]$settings.uploadRetries)
    $okLine = $up.lines | Where-Object { $_ -like 'WEBSITE LOADED*' -or $_ -like 'WEBSITE UNCHANGED*' } | Select-Object -Last 1
    $rejLine = $up.lines | Where-Object { $_ -like 'WEBSITE REJECTED*' } | Select-Object -Last 1
    if ($rejLine) {
        $reason = ([string]$rejLine -replace '^WEBSITE REJECTED THE EXPORT \(([^)]*)\):\s*', '$1: ')
        $state.rejectedFingerprint = $seenHash; $state.rejectedAt = (Get-Date).ToString('s'); $state.rejectedExport = $newFolder; $state.rejectedReason = $reason.Substring(0, [Math]::Min(300, $reason.Length)); $state.url = $settings.url
        ($state | ConvertTo-Json -Depth 4) | Out-File -FilePath $stateFile -Encoding utf8
        Log "REJECTED BY THE WEBSITE (its own safeguards; its data was NOT changed): $reason"
        Save-Result 'rejected' $reason @{ export = $newManifest.export_id; exportFolder = $newFolder }
        Notify 'MC Labor sync: the website REJECTED the data' ($reason.Substring(0, [Math]::Min(170, $reason.Length)) + " (log: $logFile)")
        exit 4
    }
    if ($up.code -ne 0 -or -not $okLine) { $why = ($up.lines | Where-Object { $_ -match 'STOPPED|refused|failed' } | Select-Object -Last 1); throw "the upload did not complete: $why" }
    $state.fingerprint = $(if ($UseExport) { '' } else { $fp.hash }); $state.rejectedFingerprint = $null; $state.rejectedExport = $null; $state.lastUploadAt = (Get-Date).ToString('s'); $state.lastExport = $newFolder; $state.url = $settings.url; $state.note = $okLine
    ($state | ConvertTo-Json -Depth 4) | Out-File -FilePath $stateFile -Encoding utf8
    Log "UPLOAD DONE: $okLine"
    Save-Result 'uploaded' $okLine @{ rows = $newManifest.row_total; export = $newManifest.export_id; changedRows = $changedRows; rereads = $(if ($settle) { $settle.rounds } else { 0 }); stillMoving = @($stillMoving) }
    Remove-OldExports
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
    # The extra lane (the tables the screens do not read yet) runs AFTER this run, as its own process with its own lock, log and result file: whatever happens there,
    # this run's result stands and the next run of this job starts on time.
    try {
        $extraJob = Join-Path $here 'Sync-ExtraTables.ps1'
        if ([string]$settings.extraLane -eq 'on' -and (Test-Path $extraJob) -and -not (Test-Path (Join-Path $AppDir 'PAUSED'))) {
            Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', "`"$extraJob`"", '-AppDir', "`"$AppDir`"") | Out-Null
        }
    } catch { }
}
