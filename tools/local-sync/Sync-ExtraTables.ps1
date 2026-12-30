# Sync-ExtraTables.ps1 - the EXTRA lane: keeps the tables the website's screens do not read yet (extra-columns.json: every table of the office database that is not
# in approved-columns.json) equal to the McLabor SQL database. It is separate from Sync-LocalSql.ps1 (the CORE lane) on purpose: its own lock, log, state, exports
# folder and result file here, and its own lock, state and transaction on the website. Whatever happens in this lane, the core lane is not held up.
#
# Read-only on the SQL side exactly like the core job: SqlSource.ps1 opens the connection and lets one plain SELECT through at a time; statement types are logged.
#
#   Scheduled use (started by Sync-LocalSql.ps1 after each of its runs, when settings.json has "extraLane": "on"):
#       tables already on the website whose data changed are exported and uploaded, a few tables per upload. Tables never loaded are left alone.
#   First load (by hand, after office hours):
#       powershell -ExecutionPolicy Bypass -File Sync-ExtraTables.ps1 -FirstLoad [-StopAt 18:40] [-BatchRows 200000] [-MaxBatches 3]
#       tables never loaded are sent in batches, smallest first. Each batch is one upload and one transaction on the website. The first failure stops the run;
#       what was loaded stays loaded and the next -FirstLoad run continues with the rest.
#   -CheckOnly: fingerprint and report what would be sent; nothing exported or uploaded.
#
# Logs: <AppDir>\logs\extra-yyyyMMdd.log   Result: <AppDir>\last-result-extra.json   State: <AppDir>\state-extra.json   Pause: the same PAUSED file as the core job.
# Windows PowerShell 5.1. No password or key is printed or logged.
[CmdletBinding()]
param(
    [string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'),
    [switch]$FirstLoad,
    [string]$StopAt = '',               # HH:mm today: no new batch starts after this time
    [int]$BatchRows = 0,                # rows per batch (0: settings.json extraBatchRows, default 200000); a larger table travels alone
    [int]$BatchTables = 60,             # tables per batch at most
    [int]$MaxBatches = 0,               # 0 = no limit
    [switch]$CheckOnly,
    [switch]$KeepExports,               # keep every export folder (an audit compares them with the website cell by cell); normally each is removed after its upload
    [switch]$NoNotify
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$sw = [Diagnostics.Stopwatch]::StartNew()

$settings = @{ url = 'https://frontend-production-f142ea42.up.railway.app'; keyFile = (Join-Path $env:LOCALAPPDATA 'MCLabor\upload-key.bin'); sqlServer = 'localhost,1433'
               withholdSecrets = $true; uploadRetries = 3; extraLane = 'off'; extraBatchRows = 200000; extraUploadWaitMinutes = 120 }
$sf = Join-Path $AppDir 'settings.json'
if (Test-Path $sf) { $j = Get-Content $sf -Raw | ConvertFrom-Json; foreach ($p in $j.PSObject.Properties) { $settings[$p.Name] = $p.Value } }
foreach ($k in 'sqlCredential', 'expectMachine') { if (-not $settings.ContainsKey($k)) { $settings[$k] = '' } }
$settings.url = ([string]$settings.url).TrimEnd('/')
if (-not $FirstLoad -and -not $CheckOnly -and [string]$settings.extraLane -ne 'on') { exit 0 }      # the lane is switched off: nothing to do, nothing to log
if ($BatchRows -le 0) { $BatchRows = [int]$settings.extraBatchRows }

$logDir = Join-Path $AppDir 'logs'; $expDir = Join-Path $AppDir 'exports-extra'
New-Item -ItemType Directory -Force $logDir, $expDir | Out-Null
$logFile = Join-Path $logDir ("extra-{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
function Log([string]$m) { $line = "{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m; Write-Output $line; Add-Content -Path $logFile -Value $line -Encoding UTF8 }
Get-ChildItem $logDir -Filter 'extra-*.log' -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-60) } | Remove-Item -Force -ErrorAction SilentlyContinue
$resultFile = Join-Path $AppDir 'last-result-extra.json'
$stateFile = Join-Path $AppDir 'state-extra.json'
function Save-Result([string]$status, [string]$detail, $extra = @{}) {
    $o = [ordered]@{ finished = (Get-Date).ToString('s'); status = $status; detail = $detail; seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); mode = $(if ($FirstLoad) { 'first-load' } else { 'scheduled' }); url = $settings.url }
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
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($xml))
    } catch { }
}

if (Test-Path (Join-Path $AppDir 'PAUSED')) { Log "PAUSED: the file $(Join-Path $AppDir 'PAUSED') exists - nothing done."; Save-Result 'paused' 'PAUSED flag file present'; exit 0 }
$mutexName = 'Global\MCLaborSyncExtra-' + (([BitConverter]::ToString([Security.Cryptography.SHA1]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($AppDir.ToLower())))).Replace('-', '').Substring(0, 12))
$mutex = New-Object Threading.Mutex($false, $mutexName)
$have = $false
try { $have = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $have = $true }
if (-not $have) { Log 'SKIPPED: another run of the extra lane is in progress.'; exit 0 }

$code = 0
try {
    Log "---- extra lane starts ($(if ($FirstLoad) { 'FIRST LOAD of tables never sent' } elseif ($CheckOnly) { 'check only' } else { 'scheduled: changed tables only' }); user $env:USERNAME, PC $env:COMPUTERNAME, website $($settings.url))"
    $exporter = Join-Path $here 'Export-FromLocalSql.ps1'; $uploader = Join-Path $here 'Upload-Export.ps1'; $specFile = Join-Path $here 'extra-columns.json'
    foreach ($f in $exporter, $uploader, $specFile, (Join-Path $here 'SqlSource.ps1'), (Join-Path $here 'held-columns.json')) { if (-not (Test-Path $f)) { throw "missing file: $f" } }
    $spec = Get-Content $specFile -Raw | ConvertFrom-Json
    if ([string]$spec.lane -ne 'extra') { throw "extra-columns.json is not the extra lane's list." }
    $state = @{ url = $settings.url; tables = @{} }
    if (Test-Path $stateFile) {
        $sj = Get-Content $stateFile -Raw | ConvertFrom-Json
        if ($sj.url -eq $settings.url -and $sj.tables) { foreach ($p in $sj.tables.PSObject.Properties) { $state.tables[$p.Name] = @{ fp = [string]$p.Value.fp; rows = [long]$p.Value.rows; loadedAt = [string]$p.Value.loadedAt; export = [string]$p.Value.export; rejectedFp = [string]$p.Value.rejectedFp; rejectedReason = [string]$p.Value.rejectedReason } } }
        elseif ($sj.url -ne $settings.url) { Log "NOTE: the saved state belongs to $($sj.url), not $($settings.url); it is ignored." }
    }
    function Save-State { ($state | ConvertTo-Json -Depth 5) | Out-File -FilePath $stateFile -Encoding utf8 }

    Add-Type -AssemblyName System.Data
    . (Join-Path $here 'SqlSource.ps1')
    $stmtLog = Join-Path $logDir ("statements-{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
    $script:McLaborStatementLog = $stmtLog
    $isLocal = Test-McLaborLocalHost ([string]$settings.sqlServer)
    $expectMachine = if ($settings.expectMachine) { [string]$settings.expectMachine } elseif ($isLocal) { $env:COMPUTERNAME } else { '' }
    $secretsHeld = -not ($settings.withholdSecrets -is [bool] -and $settings.withholdSecrets -eq $false)
    $held = Get-McLaborWithheld (Join-Path $here 'held-columns.json') $secretsHeld

    # ---- fingerprint of every extra table: row count + checksum of its columns (one SELECT per table, read-only)
    $t0 = $sw.Elapsed
    $fp = @{}; $rowsOf = @{}
    $cn = Open-McLaborSql -SqlServer ([string]$settings.sqlServer) -CredentialTarget ([string]$settings.sqlCredential) -AppName 'MCLaborSync-check'
    try {
        [void](Assert-McLaborServer $cn $expectMachine)
        $types = @{}
        $r = (New-McLaborSelect $cn "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='dbo'").ExecuteReader(); while ($r.Read()) { $types[$r.GetString(0) + '|' + $r.GetString(1)] = $r.GetString(2) }; $r.Close()
        foreach ($t in $spec.tables) {
            $wh = @($held[$t.name])
            $cols = @($t.columns | Where-Object { $_ -notin $wh -and $types[$t.name + '|' + $_] -and $types[$t.name + '|' + $_] -notin @('text', 'ntext', 'image', 'xml') })
            $expr = if (-not $cols) { '0' } else { 'CHECKSUM_AGG(BINARY_CHECKSUM(' + (($cols | ForEach-Object { "[$_]" }) -join ',') + '))' }
            $r = (New-McLaborSelect $cn "SELECT COUNT_BIG(*), $expr FROM [dbo].[$($t.name)] WITH (NOLOCK)").ExecuteReader(); [void]$r.Read(); $n = $r.GetInt64(0); $ck = if ($r.IsDBNull(1)) { 0 } else { [long]$r.GetValue(1) }; $r.Close()
            $fp[$t.name] = "$n`:$ck`:$(if ($secretsHeld) { 'h' } else { 'x' })"; $rowsOf[$t.name] = $n      # switching the held columns on or off changes the fingerprint, so those tables are sent again
        }
    } finally { $cn.Close() }
    $names = @($spec.tables | ForEach-Object { [string]$_.name })
    $never = @($names | Where-Object { -not $state.tables.ContainsKey($_) -or -not $state.tables[$_].loadedAt })
    $changed = @($names | Where-Object { $state.tables.ContainsKey($_) -and $state.tables[$_].loadedAt -and $state.tables[$_].fp -ne $fp[$_] })
    Log ("Fingerprint: {0} extra tables, {1:n0} rows ({2:n1} s). On the website: {3}. Never sent: {4} ({5:n0} rows). Changed since they were sent: {6}." -f $names.Count, ($rowsOf.Values | Measure-Object -Sum).Sum, ($sw.Elapsed - $t0).TotalSeconds, ($names.Count - $never.Count), $never.Count, (($never | ForEach-Object { $rowsOf[$_] } | Measure-Object -Sum).Sum), $changed.Count)

    $todo = if ($FirstLoad) { @($never | Sort-Object { $rowsOf[$_] }, { $_ }) } else { @($changed | Sort-Object { $rowsOf[$_] }, { $_ }) }
    # a table the website rejected is not sent again until its data changes
    $heldBack = @($todo | Where-Object { $state.tables.ContainsKey($_) -and $state.tables[$_].rejectedFp -and $state.tables[$_].rejectedFp -eq $fp[$_] })
    if ($heldBack) { Log "HELD BACK (the website rejected exactly this data; waiting until it changes): $($heldBack -join ', ')"; $todo = @($todo | Where-Object { $_ -notin $heldBack }) }
    if (-not $todo) {
        $msg = if ($FirstLoad) { 'every extra table has been sent already' } else { 'no extra table changed' }
        Log "NOTHING TO SEND: $msg."; Save-Result 'nothing-new' $msg @{ onWebsite = ($names.Count - $never.Count); neverSent = $never.Count; heldBack = @($heldBack) }
        exit 0
    }
    # ---- batches: smallest tables first; a batch holds up to $BatchRows rows / $BatchTables tables; a larger table travels alone
    $batches = New-Object System.Collections.Generic.List[object]; $cur = @(); $curRows = 0L
    foreach ($n in $todo) {
        if ($cur.Count -gt 0 -and ($curRows + $rowsOf[$n] -gt $BatchRows -or $cur.Count -ge $BatchTables)) { $batches.Add(@($cur)); $cur = @(); $curRows = 0L }
        $cur += $n; $curRows += $rowsOf[$n]
    }
    if ($cur.Count) { $batches.Add(@($cur)) }
    Log ("To send: {0} table(s), {1:n0} rows, in {2} batch(es) of up to {3:n0} rows." -f $todo.Count, (($todo | ForEach-Object { $rowsOf[$_] } | Measure-Object -Sum).Sum), $batches.Count, $BatchRows)
    if ($CheckOnly) { $i = 0; foreach ($b in $batches) { $i++; Log ("    batch {0,2}: {1,3} table(s), {2,9:n0} rows  ({3}{4})" -f $i, $b.Count, (($b | ForEach-Object { $rowsOf[$_] } | Measure-Object -Sum).Sum), (($b | Select-Object -First 3) -join ', '), $(if ($b.Count -gt 3) { ', ...' })) }
        Save-Result 'check-only' "$($todo.Count) table(s) in $($batches.Count) batch(es) would be sent" @{ neverSent = $never.Count; changed = $changed.Count }; exit 0 }

    function Run-Child([string]$script, [string[]]$arguments) {
        $ErrorActionPreference = 'Continue'
        $out = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script @arguments 2>&1 | ForEach-Object { "$_" }
        $c = $LASTEXITCODE
        foreach ($l in $out) { if ($l.Trim() -and $l -notmatch '^\d\d:\d\d:\d\d \S+\s+[\d,]+ rows\s') { Log ("    " + $l) } }      # the per-table lines stay in the export's own log
        return [pscustomobject]@{ code = $c; lines = @($out) }
    }
    $exArgs = @('-SqlServer', [string]$settings.sqlServer, '-StatementLog', $stmtLog, '-SpecFile', $specFile, '-Lane', 'extra')
    if (-not $isLocal) { $exArgs += @('-SqlCredential', [string]$settings.sqlCredential, '-ExpectMachine', $expectMachine) }
    if (-not $secretsHeld) { $exArgs += '-IncludeHeld' }
    if (-not $KeepExports) { Get-ChildItem $expDir -Directory -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue      }      # this lane keeps no export: each one is removed after its upload

    # One batch = one export + one upload + one transaction on the website. Returns loaded | rejected | failed.
    function Send-Batch([string[]]$tables, [string]$label) {
        $rows = ($tables | ForEach-Object { $rowsOf[$_] } | Measure-Object -Sum).Sum
        Log ("{0}: {1} table(s), {2:n0} rows: {3}{4}" -f $label, $tables.Count, $rows, (($tables | Select-Object -First 6) -join ', '), $(if ($tables.Count -gt 6) { ", ... ($($tables.Count - 6) more)" }))
        $tb = $sw.Elapsed
        $ex = Run-Child $exporter (@('-OutDir', $expDir, '-Tables', ($tables -join ',')) + $exArgs)
        $line = $ex.lines | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
        if ($ex.code -ne 0 -or -not $line) { $script:lastWhy = 'the export did not complete: ' + (($ex.lines | Where-Object { $_ -match 'STOPPED' } | Select-Object -Last 1)); return 'failed' }
        $folder = $line.Substring('EXPORT COMPLETE:'.Length).Trim()
        $m = Get-Content (Join-Path $folder 'manifest.json') -Raw | ConvertFrom-Json
        try {
            $up = Run-Child $uploader @('-Url', [string]$settings.url, '-ExportFolder', $folder, '-KeyFile', [string]$settings.keyFile, '-Wait', '-WaitMinutes', [string]$settings.extraUploadWaitMinutes, '-Retries', [string]$settings.uploadRetries)
        } finally { if (-not $KeepExports) { Remove-Item $folder -Recurse -Force -ErrorAction SilentlyContinue } }
        $ok = $up.lines | Where-Object { $_ -like 'WEBSITE LOADED*' -or $_ -like 'WEBSITE UNCHANGED*' } | Select-Object -Last 1
        $rej = $up.lines | Where-Object { $_ -like 'WEBSITE REJECTED*' } | Select-Object -Last 1
        if ($rej) { $script:lastWhy = ([string]$rej -replace '^WEBSITE REJECTED THE EXPORT \(([^)]*)\):\s*', '$1: '); return 'rejected' }
        if ($up.code -ne 0 -or -not $ok) { $script:lastWhy = 'the upload did not complete: ' + (($up.lines | Where-Object { $_ -match 'STOPPED|refused|failed' } | Select-Object -Last 1)); return 'failed' }
        foreach ($n in $tables) { $state.tables[$n] = @{ fp = $fp[$n]; rows = [long]$m.tables.$n.rows; loadedAt = (Get-Date).ToString('s'); export = [string]$m.export_id; rejectedFp = ''; rejectedReason = '' } }
        Save-State
        Log ("{0} LOADED in {1:n0} s: {2}" -f $label, ($sw.Elapsed - $tb).TotalSeconds, $ok)
        return 'loaded'
    }

    $stopAt = $null
    if ($StopAt) { $stopAt = [DateTime]::ParseExact($StopAt, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture) }
    $done = 0; $loadedTables = 0; $loadedRows = 0L; $rejected = @(); $stopWhy = ''; $i = 0
    foreach ($b in $batches) {
        $i++
        if ($MaxBatches -gt 0 -and $done -ge $MaxBatches) { $stopWhy = "the limit of $MaxBatches batch(es) was reached"; break }
        if ($stopAt -and (Get-Date) -ge $stopAt) { $stopWhy = "it is past $StopAt"; break }
        if (Test-Path (Join-Path $AppDir 'PAUSED')) { $stopWhy = 'the PAUSED file appeared'; break }
        $res = Send-Batch ([string[]]$b) "Batch $i of $($batches.Count)"
        if ($res -eq 'loaded') { $done++; $loadedTables += $b.Count; $loadedRows += (($b | ForEach-Object { $rowsOf[$_] } | Measure-Object -Sum).Sum); continue }
        if ($res -eq 'rejected' -and -not $FirstLoad -and $b.Count -gt 1) {
            # scheduled use: one table's rejection must not hold the others of its batch back - send them one by one
            Log "Batch $i REJECTED by the website ($script:lastWhy). Sending its tables one by one."
            foreach ($n in $b) {
                $r1 = Send-Batch ([string[]]@($n)) "Batch $i, table $n"
                if ($r1 -eq 'loaded') { $loadedTables++; $loadedRows += $rowsOf[$n] }
                elseif ($r1 -eq 'rejected') { $rejected += $n; if (-not $state.tables.ContainsKey($n)) { $state.tables[$n] = @{ fp = ''; rows = 0; loadedAt = ''; export = '' } }; $state.tables[$n].rejectedFp = $fp[$n]; $state.tables[$n].rejectedReason = $script:lastWhy.Substring(0, [Math]::Min(300, $script:lastWhy.Length)); Save-State; Log "    $n REJECTED: $script:lastWhy" }
                else { $stopWhy = "table $n failed: $script:lastWhy"; break }
            }
            if ($stopWhy) { $code = 2; break }
            $done++; continue
        }
        if ($res -eq 'rejected') {
            if (-not $FirstLoad) { $n = $b[0]; $rejected += $n; $state.tables[$n].rejectedFp = $fp[$n]; $state.tables[$n].rejectedReason = $script:lastWhy.Substring(0, [Math]::Min(300, $script:lastWhy.Length)); Save-State; Log "    $n REJECTED by the website (its data there is unchanged): $script:lastWhy"; $done++; continue }
            $stopWhy = "batch $i was REJECTED by the website (nothing of it was loaded): $script:lastWhy"; $code = 4; break
        }
        $stopWhy = "batch $i FAILED (nothing of it was loaded): $script:lastWhy"; $code = 2; break
    }
    $left = @($names | Where-Object { -not $state.tables.ContainsKey($_) -or -not $state.tables[$_].loadedAt }).Count
    $summary = ("{0} batch(es) loaded: {1} table(s), {2:n0} rows. Extra tables on the website: {3} of {4}; never sent: {5}." -f $done, $loadedTables, $loadedRows, ($names.Count - $left), $names.Count, $left)
    if ($rejected) { $summary += " Rejected by the website: $($rejected -join ', ')." }
    if ($stopWhy) { $summary += " STOPPED: $stopWhy." }
    Log $summary
    Save-Result $(if ($code -eq 0 -and -not $rejected) { if ($stopWhy) { 'stopped' } else { 'uploaded' } } elseif ($code -eq 0) { 'rejected' } else { 'failed' }) $summary @{ batches = $done; tables = $loadedTables; rows = $loadedRows; neverSent = $left; rejected = @($rejected) }
    if ($code -ne 0 -or $rejected) { Notify 'MC Labor sync (extra tables)' ($summary.Substring(0, [Math]::Min(180, $summary.Length))) }
    exit $code
}
catch {
    $m = $_.Exception.Message
    Log "FAILED: $m"
    Save-Result 'failed' $m
    Notify 'MC Labor sync (extra tables) FAILED' ($m.Substring(0, [Math]::Min(180, $m.Length)))
    exit 2
}
finally {
    try { Log ("---- extra lane ends after {0:n0} s" -f $sw.Elapsed.TotalSeconds) } catch { }
    try { $mutex.ReleaseMutex() } catch { }
    $mutex.Dispose()
}
