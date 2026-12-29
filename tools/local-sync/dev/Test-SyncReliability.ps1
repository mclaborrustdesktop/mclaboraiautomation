# Test-SyncReliability.ps1 - tests of what keeps the sync running during office hours and overnight.
#   A. busy office: only the tables that changed during an export are read again, at most 3 times; what still moves is uploaded anyway (SyncLogic.ps1)
#   B. a re-read table is merged into the export and the manifest stays consistent (rows, checksum, totals, newest assignment)
#   C. upload retries: a dropped connection is tried again up to 3 times; a refusal is never retried; the manifest is not sent twice
#   D. the scheduled task: wakes the PC, runs a missed start, every 30 minutes, one run at a time
# Reads ONLY the local SQL Server on this PC (two tiny partial exports into a temp folder) and talks ONLY to a stand-in website on 127.0.0.1. Never SERVER-1, never the real website.
# Prints counts only - never a value.   powershell -ExecutionPolicy Bypass -File dev\Test-SyncReliability.ps1 [-SkipSql] [-SkipTask]
param([switch]$SkipSql, [switch]$SkipTask, [string]$TaskName = 'MC Labor - local SQL to website')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
. (Join-Path $root 'SyncLogic.ps1')
$script:pass = 0; $script:fail = 0
function Check([string]$name, [bool]$ok) { if ($ok) { $script:pass++; "PASS  $name" } else { $script:fail++; "FAIL  $name" } }
$tmp = Join-Path $env:TEMP ("mclabor-reliability-test-{0}" -f [guid]::NewGuid().ToString('N')); New-Item -ItemType Directory -Force $tmp | Out-Null

try {
# ============================================================ A. busy office
# A scripted server: $script:states is the list of fingerprints it will show next; every re-read is recorded.
function Run-Settle($before, $after, [object[]]$next, [int]$max = 3) {
    $script:queue = New-Object System.Collections.Queue; foreach ($n in $next) { $script:queue.Enqueue($n) }
    $script:rereads = New-Object System.Collections.Generic.List[string]; $script:fpCalls = 0
    return Invoke-McLaborSettle -Before $before -After $after -Volatile @('tblPresence') -MaxRereads $max -Fingerprint { $script:fpCalls++; $script:queue.Dequeue() } -Reread { param($t) $script:rereads.Add(($t -join '+')) }
}
$s0 = @{ tblA = '10:1'; tblB = '20:2'; tblC = '30:3'; tblPresence = '1:1' }
function With($base, $changes) { $h = @{}; foreach ($k in $base.Keys) { $h[$k] = $base[$k] }; foreach ($k in $changes.Keys) { $h[$k] = $changes[$k] }; return $h }

$r = Run-Settle $s0 $s0 @()
Check 'quiet office: nothing is read again, the export is exact' ($r.settled -and $r.exact -and $r.rounds -eq 0 -and $script:rereads.Count -eq 0 -and $script:fpCalls -eq 0)

$r = Run-Settle $s0 (With $s0 @{ tblPresence = '2:9' }) @()
Check 'only the presence table changed: nothing is read again, the upload goes ahead, the export is not called exact' ($r.settled -and -not $r.exact -and $r.rounds -eq 0 -and $script:rereads.Count -eq 0)

$s1 = With $s0 @{ tblA = '11:7' }
$r = Run-Settle $s0 $s1 @($s1)
Check 'one table changed during the export: ONLY that table is read again, once, and the export is exact' ($r.settled -and $r.exact -and $r.rounds -eq 1 -and ($script:rereads -join '|') -eq 'tblA' -and ($r.reread -join ',') -eq 'tblA')

$s2 = With $s1 @{ tblA = '12:8' }
$r = Run-Settle $s0 $s1 @($s2, $s2)
Check 'the table changes again during the first re-read: read a second time, then settled' ($r.settled -and $r.rounds -eq 2 -and ($script:rereads -join '|') -eq 'tblA|tblA')

$s3 = With $s1 @{ tblB = '21:5' }
$r = Run-Settle $s0 $s1 @($s3, $s3)
Check 'another table changes while the first is read again: it is read in the next round (nothing is missed)' ($r.settled -and $r.exact -and $r.rounds -eq 2 -and ($script:rereads -join '|') -eq 'tblA|tblB')

$m1 = With $s0 @{ tblA = '11:1'; tblC = '31:1' }; $m2 = With $m1 @{ tblA = '12:1' }; $m3 = With $m2 @{ tblA = '13:1' }; $m4 = With $m3 @{ tblA = '14:1' }
$r = Run-Settle $s0 $m1 @($m2, $m3, $m4, $m4)
Check 'a table that never stops changing: read again exactly 3 times, then uploaded anyway and reported as still moving' ((-not $r.settled) -and (-not $r.exact) -and $r.rounds -eq 3 -and $script:rereads.Count -eq 3 -and $script:fpCalls -eq 3 -and ($r.moving -join ',') -eq 'tblA')
Check '... and the table that settled in round 1 was not read a second time' (($script:rereads -join '|') -eq 'tblA+tblC|tblA|tblA')

$r = Run-Settle $s0 $s1 @() 0
Check 'rereadTries = 0: nothing is read again, the changed table is reported as still moving' ((-not $r.settled) -and $r.rounds -eq 0 -and ($r.moving -join ',') -eq 'tblA')

$p1 = With $s1 @{ tblPresence = '5:5' }; $p2 = With $p1 @{ tblPresence = '6:6' }
$r = Run-Settle $s0 $p1 @($p2)
Check 'the presence table is never read again even when it changes every time' (@($script:rereads | Where-Object { $_ -match 'tblPresence' }).Count -eq 0)

# ============================================================ B. merge of a re-read
function New-Gz([string]$path, [string[]]$lines) {
    $fs = [IO.File]::Create($path); $gz = New-Object IO.Compression.GZipStream($fs, [IO.Compression.CompressionLevel]::Fastest); $w = New-Object IO.StreamWriter($gz, (New-Object Text.UTF8Encoding($false)))
    foreach ($l in $lines) { $w.Write($l + "`n") }; $w.Dispose()
}
function New-FakeExport([string]$folder, $tables, [string]$spec = 'spec1', [string]$latest = '2026-01-05T10:00:00', [bool]$partial = $false) {
    New-Item -ItemType Directory -Force (Join-Path $folder 'tables') | Out-Null
    $mt = [ordered]@{}; $total = 0
    foreach ($name in $tables.Keys) {
        $f = Join-Path $folder "tables\$name.jsonl.gz"; $rows = @($tables[$name]); New-Gz $f $rows
        $mt[$name] = [ordered]@{ file = "tables/$name.jsonl.gz"; rows = $rows.Count; duplicate_keys = 0; key = 'ID'; columns = @('ID'); sha256 = (Get-FileHash -Algorithm SHA256 $f).Hash.ToLower(); bytes = (Get-Item $f).Length }
        $total += $rows.Count
    }
    ([ordered]@{ format = 'mclabor-access-export/1'; export_id = (Split-Path -Leaf $folder); source_label = 'TEST/McLabor via Access export'; server_name = 'TEST'; database = 'McLabor'; latest_activity = $latest; spec_hash = $spec
                 partial = $partial; row_total = $total; duplicate_keys_total = 0; withheld_columns = [ordered]@{}; tables = $mt } | ConvertTo-Json -Depth 6) | Out-File (Join-Path $folder 'manifest.json') -Encoding utf8
}
$main = Join-Path $tmp 'main'; $part = Join-Path $tmp 'part'
New-FakeExport $main ([ordered]@{ tblA = @('{"ID":1}', '{"ID":2}'); tblTracking = @('{"ID":1}'); tblC = @('{"ID":1}', '{"ID":2}', '{"ID":3}') })
New-FakeExport $part ([ordered]@{ tblA = @('{"ID":1}', '{"ID":2}', '{"ID":3}', '{"ID":4}') }) 'spec1' '2026-01-05T11:11:11' $true
$before = Get-Content (Join-Path $main 'manifest.json') -Raw | ConvertFrom-Json
$mm = Merge-McLaborReread $main $part @('tblA')
$after = Get-Content (Join-Path $main 'manifest.json') -Raw | ConvertFrom-Json
Check 'merge: the re-read file replaces the old one and the manifest carries its rows and checksum' ($after.tables.tblA.rows -eq 4 -and $after.tables.tblA.sha256 -eq (Get-FileHash -Algorithm SHA256 (Join-Path $main 'tables\tblA.jsonl.gz')).Hash.ToLower() -and $after.tables.tblA.sha256 -ne $before.tables.tblA.sha256)
Check 'merge: the row total is corrected (6 -> 8) and the export is still a complete one' ($after.row_total -eq 8 -and $after.partial -eq $false -and $after.export_id -eq 'main')
Check 'merge: the other tables are untouched' ($after.tables.tblC.sha256 -eq $before.tables.tblC.sha256 -and $after.tables.tblTracking.sha256 -eq $before.tables.tblTracking.sha256 -and @($after.tables.tblC.columns).Count -eq 1)
Check 'merge: the newest assignment is NOT moved when tblTracking was not read again' ($after.latest_activity -eq '2026-01-05T10:00:00')
$part2 = Join-Path $tmp 'part2'; New-FakeExport $part2 ([ordered]@{ tblTracking = @('{"ID":1}', '{"ID":2}') }) 'spec1' '2026-01-05T12:12:12' $true
[void](Merge-McLaborReread $main $part2 @('tblTracking')); $after2 = Get-Content (Join-Path $main 'manifest.json') -Raw | ConvertFrom-Json
Check 'merge: the newest assignment follows tblTracking when that table was read again' ($after2.latest_activity -eq '2026-01-05T12:12:12' -and $after2.row_total -eq 9)
$part3 = Join-Path $tmp 'part3'; New-FakeExport $part3 ([ordered]@{ tblC = @('{"ID":9}') }) 'OTHER-SPEC' '2026-01-05T12:12:12' $true
$threw = $false; try { [void](Merge-McLaborReread $main $part3 @('tblC')) } catch { $threw = $true }
Check 'merge: a re-read made with another approved-columns list is refused, the export is unchanged' ($threw -and (Get-Content (Join-Path $main 'manifest.json') -Raw | ConvertFrom-Json).tables.tblC.rows -eq 3)
$part4 = Join-Path $tmp 'part4'; New-FakeExport $part4 ([ordered]@{ tblA = @('{"ID":7}'); tblC = @('{"ID":9}') }) 'spec1' '2026-01-05T12:12:12' $true
New-Gz (Join-Path $part4 'tables\tblC.jsonl.gz') @('{"ID":10}', '{"ID":11}')       # damaged after the manifest was written
$threw = $false; try { [void](Merge-McLaborReread $main $part4 @('tblA', 'tblC')) } catch { $threw = $true }
$m4 = Get-Content (Join-Path $main 'manifest.json') -Raw | ConvertFrom-Json
Check 'merge: a file that does not match its checksum is refused and NOTHING of that re-read is merged' ($threw -and $m4.tables.tblA.rows -eq 4 -and $m4.tables.tblC.rows -eq 3)

if (-not $SkipSql) {
    # the real exporter, read-only, on the LOCAL SQL Server: two tiny tables, then one of them again; the merged export must be consistent file by file
    function Export-Part([string]$out, [string]$tables) {
        $o = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Export-FromLocalSql.ps1') -OutDir $out -Tables $tables 2>&1 | ForEach-Object { "$_" }
        $line = $o | Where-Object { $_ -like 'EXPORT COMPLETE:*' } | Select-Object -Last 1
        if (-not $line) { throw "test export failed: $($o | Select-Object -Last 2)" }
        return $line.Substring('EXPORT COMPLETE:'.Length).Trim()
    }
    $e1 = Export-Part (Join-Path $tmp 'sql-main') 'SettingsBE,tblConcurrentOfficeStaff'
    $e2 = Export-Part (Join-Path $tmp 'sql-part') 'SettingsBE'
    $mm = Merge-McLaborReread $e1 $e2 @('SettingsBE')
    $ok = $true; $sum = 0
    foreach ($p in $mm.tables.PSObject.Properties) { $f = Join-Path $e1 ($p.Value.file -replace '/', '\'); if ((Get-FileHash -Algorithm SHA256 $f).Hash.ToLower() -ne $p.Value.sha256 -or (Get-Item $f).Length -ne $p.Value.bytes) { $ok = $false }; $sum += $p.Value.rows }
    Check "merge of a real re-read (local SQL, read-only): every file matches its checksum and size, totals add up ($(@($mm.tables.PSObject.Properties).Count) tables)" ($ok -and $sum -eq $mm.row_total)
}

# ============================================================ C. upload retries
# A stand-in website on 127.0.0.1 (HttpListener in its own runspace). $plan says how many times a request is dropped before it is answered.
Add-Type -AssemblyName System.Security
$keyFile = Join-Path $tmp 'test-upload-key.bin'
$entropy = [Text.Encoding]::UTF8.GetBytes("MC Labor export upload key for " + $env:COMPUTERNAME.ToUpper())
[IO.File]::WriteAllBytes($keyFile, [Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes(([guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))), $entropy, 'LocalMachine'))
$exp = Join-Path $tmp 'export-20260105-101010'
New-FakeExport $exp ([ordered]@{ tblA = @('{"ID":1}', '{"ID":2}'); tblTracking = @('{"ID":1}') })
function Start-FakeSite([hashtable]$plan) {
    $l = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, 0); $l.Start(); $port = $l.LocalEndpoint.Port; $l.Stop()
    $shared = [hashtable]::Synchronized(@{ plan = $plan; hits = @{}; stop = $false; manifest = $false; port = $port; error = '' })
    $ps = [PowerShell]::Create(); [void]$ps.AddScript({
        param($s)
        try {
            $hl = New-Object Net.HttpListener; $hl.Prefixes.Add("http://127.0.0.1:$($s.port)/"); $hl.Start(); $s.ready = $true
            $sha = [Security.Cryptography.SHA256]::Create()
            while (-not $s.stop) {
                $ar = $hl.BeginGetContext($null, $null)
                while (-not $ar.AsyncWaitHandle.WaitOne(100)) { if ($s.stop) { $hl.Stop(); return } }
                $ctx = $hl.EndGetContext($ar); $rq = $ctx.Request; $path = $rq.Url.AbsolutePath
                $kind = if ($rq.HttpMethod -eq 'PUT') { 'PUT ' + ($path -replace '^.*/tables/', '') } elseif ($rq.HttpMethod -eq 'POST') { 'POST manifest' } else { 'GET status' }
                $s.hits[$kind] = 1 + [int]$s.hits[$kind]
                $ms = New-Object IO.MemoryStream; $rq.InputStream.CopyTo($ms); $body = $ms.ToArray()
                $mode = [string]$s.plan[$kind]; $code = 200; $json = '{}'
                if ($kind -eq 'POST manifest') { $s.manifest = $true }       # the website has it, whatever happens to the answer
                if ($mode -match '^drop(\d+)$' -and [int]$s.hits[$kind] -le [int]$Matches[1]) { $ctx.Response.Abort(); continue }
                if ($mode -match '^status(\d+)$') { $code = [int]$Matches[1]; $json = '{"detail":"refused"}' }
                elseif ($kind -like 'PUT *') { $json = '{"sha256":"' + ([BitConverter]::ToString($sha.ComputeHash($body)).Replace('-', '').ToLower()) + '","bytes":' + $body.Length + '}' }
                elseif ($kind -eq 'POST manifest') { $json = '{"accepted":true,"state":"processing"}' }
                else { $json = if ($s.manifest) { '{"state":"done","mode":"incremental","upserted":3,"deleted":0,"unchanged":0,"seconds":1}' } else { '{"state":"receiving"}' } }
                $b = [Text.Encoding]::UTF8.GetBytes($json); $ctx.Response.StatusCode = $code; $ctx.Response.ContentType = 'application/json'; $ctx.Response.OutputStream.Write($b, 0, $b.Length); $ctx.Response.Close()
            }
            $hl.Stop()
        } catch { $s.error = $_.Exception.Message }
    }).AddArgument($shared)
    $h = $ps.BeginInvoke(); $n = 0; while (-not $shared.ready -and -not $shared.error -and $n -lt 100) { Start-Sleep -Milliseconds 50; $n++ }
    if (-not $shared.ready) { throw "the stand-in website did not start: $($shared.error)" }
    return [pscustomobject]@{ shared = $shared; ps = $ps; handle = $h; url = "http://127.0.0.1:$port" }
}
function Stop-FakeSite($site) { $site.shared.stop = $true; Start-Sleep -Milliseconds 300; try { $site.ps.Stop() } catch { }; $site.ps.Dispose() }
function Run-Upload($site, [string[]]$extra = @()) {
    $o = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Upload-Export.ps1') -Url $site.url -ExportFolder $exp -KeyFile $keyFile -Wait -WaitMinutes 1 -RetryWaits '0,0,0' @extra 2>&1 | ForEach-Object { "$_" }
    return [pscustomobject]@{ code = $LASTEXITCODE; lines = @($o) }
}
# (the uploader waits 15 s before its first status question; each upload test below therefore takes about 15 s)

$site = Start-FakeSite @{}
try { $u = Run-Upload $site } finally { Stop-FakeSite $site }
Check 'upload, healthy connection: loaded, every request sent once, no retry' ($u.code -eq 0 -and @($u.lines | Where-Object { $_ -like 'WEBSITE LOADED*' }).Count -eq 1 -and $site.shared.hits['PUT tblTracking'] -eq 1 -and $site.shared.hits['POST manifest'] -eq 1 -and @($u.lines | Where-Object { $_ -match 'retry \d of' }).Count -eq 0)

$site = Start-FakeSite @{ 'PUT tblTracking' = 'drop2' }
try { $u = Run-Upload $site } finally { Stop-FakeSite $site }
Check 'upload, the connection drops twice on tblTracking: tried again, third try goes through, the website loads the export' ($u.code -eq 0 -and @($u.lines | Where-Object { $_ -like 'WEBSITE LOADED*' }).Count -eq 1 -and $site.shared.hits['PUT tblTracking'] -eq 3 -and $site.shared.hits['PUT tblA'] -eq 1 -and @($u.lines | Where-Object { $_ -match 'retry [12] of 3' }).Count -eq 2)

$site = Start-FakeSite @{ 'PUT tblTracking' = 'drop99' }
try { $u = Run-Upload $site } finally { Stop-FakeSite $site }
Check 'upload, the connection never comes back: 1 try + 3 retries, then STOPPED; no manifest is sent (the website keeps its data)' ($u.code -eq 2 -and $site.shared.hits['PUT tblTracking'] -eq 4 -and -not $site.shared.hits['POST manifest'] -and @($u.lines | Where-Object { $_ -like 'STOPPED:*' }).Count -eq 1)

$site = Start-FakeSite @{ 'PUT tblA' = 'status401' }
try { $u = Run-Upload $site } finally { Stop-FakeSite $site }
Check 'upload, the website refuses the key (401): NOT tried again' ($u.code -eq 2 -and $site.shared.hits['PUT tblA'] -eq 1 -and @($u.lines | Where-Object { $_ -match 'retry \d of' }).Count -eq 0)

$site = Start-FakeSite @{ 'PUT tblA' = 'status422' }
try { $u = Run-Upload $site } finally { Stop-FakeSite $site }
Check 'upload, the website refuses a file (422): NOT tried again' ($u.code -eq 2 -and $site.shared.hits['PUT tblA'] -eq 1)

$site = Start-FakeSite @{ 'POST manifest' = 'drop1' }
try { $u = Run-Upload $site } finally { Stop-FakeSite $site }
Check 'upload, the answer to the manifest is lost: the job asks the website first and does NOT send the manifest twice; the load is reported' ($u.code -eq 0 -and $site.shared.hits['POST manifest'] -eq 1 -and @($u.lines | Where-Object { $_ -like 'WEBSITE LOADED*' }).Count -eq 1 -and @($u.lines | Where-Object { $_ -match 'already has the manifest' }).Count -eq 1)

$site = Start-FakeSite @{ 'PUT tblTracking' = 'drop99' }
try { $u = Run-Upload $site @('-Retries', '1') } finally { Stop-FakeSite $site }
Check 'upload: the number of retries follows the setting (uploadRetries = 1 -> 2 tries)' ($u.code -eq 2 -and $site.shared.hits['PUT tblTracking'] -eq 2)

# ============================================================ D. the scheduled task
$inst = Get-Content (Join-Path $root 'Install-SyncTask.ps1') -Raw
Check 'installer: the task wakes the PC, runs a missed start, ignores a second start, and installs SyncLogic.ps1' ($inst -match '-WakeToRun' -and $inst -match '-StartWhenAvailable' -and $inst -match '-MultipleInstances IgnoreNew' -and $inst -match "'SyncLogic\.ps1'")
Check 'installer: -RunWhenSignedOut adds a start at startup and never writes the password anywhere' ($inst -match 'New-ScheduledTaskTrigger -AtStartup' -and $inst -match 'Get-Credential' -and $inst -notmatch 'Out-File[^\r\n]*[Pp]assword|Set-Content[^\r\n]*[Pp]assword')
if (-not $SkipTask) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($t) {
        Check 'installed task: WakeToRun and StartWhenAvailable are on, a second start is ignored' ($t.Settings.WakeToRun -and $t.Settings.StartWhenAvailable -and "$($t.Settings.MultipleInstances)" -eq 'IgnoreNew')
        Check 'installed task: starts at logon and every 30 minutes' (@($t.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' }).Count -ge 1 -and @($t.Triggers | Where-Object { $_.Repetition.Interval -eq 'PT30M' }).Count -ge 1)
        Check 'installed task: runs the installed copy that has the re-read logic' ((Test-Path (Join-Path $env:LOCALAPPDATA 'MCLaborSync\app\SyncLogic.ps1')) -and ((Get-Content (Join-Path $env:LOCALAPPDATA 'MCLaborSync\app\Sync-LocalSql.ps1') -Raw) -match 'Invoke-McLaborSettle'))
        $ac = (powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE | Select-String 'Current AC Power Setting Index').Line
        Check 'power: on mains power this PC never goes to sleep by itself' ($ac -match '0x00000000')
    } else { "SKIP  the task '$TaskName' is not installed on this PC" }
}
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }

"$($script:pass) passed, $($script:fail) failed"
exit $(if ($script:fail) { 1 } else { 0 })
