# Upload-Export.ps1 - uploads an export written by Export-ApprovedTables.ps1 to the website over HTTPS, with the upload
# key, and waits until the website has loaded it. Windows PowerShell 5.1, nothing to install.
#   Upload-Export.ps1 -SaveKey                                   (once: type the key, stored encrypted for this PC)
#   Upload-Export.ps1 -Url https://<website> -Ping               (connection test: is the key accepted?)
#   Upload-Export.ps1 -Url https://<website> -ExportDir <OutDir> -Wait     (upload the newest complete export, wait for the result)
# The key file (%LOCALAPPDATA%\MCLabor\upload-key.bin) is encrypted with Windows DPAPI in machine scope plus a value
# derived from this PC's name, and readable by this Windows account only: it works for scheduled runs while nobody is
# signed in, and is useless on another PC. The key is never written in clear and never printed.
[CmdletBinding()]
param([string]$Url = '', [string]$ExportDir = '', [string]$ExportFolder = '', [switch]$SaveKey, [switch]$Ping, [switch]$Wait, [int]$WaitMinutes = 60,
      [int]$Retries = 3, [string]$RetryWaits = '5,15,30',        # a dropped connection (no answer, 408, 502, 503, 504) is tried again up to $Retries times, waiting these seconds
      [string]$KeyFile = (Join-Path $env:LOCALAPPDATA 'MCLabor\upload-key.bin'))
$ErrorActionPreference = 'Stop'
trap { Write-Output "STOPPED: $($_.Exception.Message)"; exit 2 }
Add-Type -AssemblyName System.Security
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13
$entropy = [Text.Encoding]::UTF8.GetBytes("MC Labor export upload key for " + $env:COMPUTERNAME.ToUpper())

if ($SaveKey) {
    $secure = Read-Host -AsSecureString "Upload key given by the owner (nothing appears while you type)"
    $plain = (New-Object System.Net.NetworkCredential('', $secure)).Password
    if ($plain.Length -lt 32) { throw "That is not a complete upload key (32 or more characters expected). Nothing saved." }
    New-Item -ItemType Directory -Force (Split-Path $KeyFile) | Out-Null
    $bytes = [Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes($plain), $entropy, 'LocalMachine')
    [IO.File]::WriteAllBytes($KeyFile, $bytes)
    & icacls $KeyFile /inheritance:r /grant:r "${env:USERNAME}:F" | Out-Null
    $plain = $null
    Write-Output "Upload key saved for this PC and this Windows account ($KeyFile)."
    exit 0
}

if (-not $Url) { throw "-Url is required." }
$Url = $Url.TrimEnd('/')
if ($Url -notmatch '^https://' -and $Url -notmatch '^http://(127\.0\.0\.1|localhost)(:\d+)?$') { throw "The website address must start with https:// ($Url)." }
if (-not (Test-Path $KeyFile)) { throw "No upload key saved yet on this PC: run 0-Save-upload-key.cmd first." }
$key = [Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($KeyFile), $entropy, 'LocalMachine'))
$H = @{ 'X-Upload-Key' = $key }

$waits = @($RetryWaits.Split(',') | ForEach-Object { [int]$_.Trim() }); if (-not $waits) { $waits = @(5) }
$script:retried = 0
function Call($method, $path, $body = $null, $inFile = $null, $contentType = 'application/json') {
    # one request; a dropped connection is tried again (the website's PUT of a table file and its GETs can be repeated safely)
    $try = 0
    while ($true) {
        try { return (CallOnce $method $path $body $inFile $contentType) }
        catch {
            if (-not $script:lastTransient -or $try -ge $Retries) { throw }
            $w = $waits[[Math]::Min($try, $waits.Count - 1)]; $try++; $script:retried++
            Write-Host "  connection problem ($method $($path -replace '^.*/tables/', 'table ') -> HTTP $($script:lastCode)); retry $try of $Retries in $w s"
            if ($w -gt 0) { Start-Sleep -Seconds $w }
        }
    }
}
function CallOnce($method, $path, $body = $null, $inFile = $null, $contentType = 'application/json') {
    $script:lastTransient = $false; $script:lastCode = 0
    $p = @{ Method = $method; Uri = "$Url$path"; Headers = $H; TimeoutSec = 600; UseBasicParsing = $true }
    if ($inFile) { $p.InFile = $inFile; $p.ContentType = $contentType } elseif ($body -ne $null) { $p.Body = $body; $p.ContentType = $contentType }
    try { return Invoke-RestMethod @p }
    catch {
        $resp = $_.Exception.Response
        $detail = ''
        if ($resp) { try { $sr = New-Object IO.StreamReader($resp.GetResponseStream()); $detail = $sr.ReadToEnd(); $sr.Close() } catch { } }
        $code = if ($resp) { [int]$resp.StatusCode } else { 0 }
        $script:lastCode = $code; $script:lastTransient = ($code -in 0, 408, 502, 503, 504)
        if ($code -eq 401) { throw "the website refused the upload key (401). Ask the owner for the current key and run 0-Save-upload-key.cmd again." }
        if ($code -eq 429) { throw "too many wrong keys from this PC recently; the website locked this address for a while (429)." }
        if ($code -eq 404) { throw "the website has no upload endpoint at $Url (404): wrong address, or uploads are not enabled there." }
        throw "$method $path -> HTTP $code $detail"
    }
}

if ($Ping) {
    $r = Call 'GET' '/api/sync/upload-ping'
    Write-Output "Website reached, upload key accepted (environment: $($r.environment); it accepts data labelled '$($r.expected_source)')."
    exit 0
}

# ---- which export
if (-not $ExportFolder) {
    if (-not $ExportDir) { throw "-ExportDir (the exporter's OutDir) or -ExportFolder is required." }
    $latest = Join-Path $ExportDir 'latest.txt'
    if (-not (Test-Path $latest)) { throw "No complete export in $ExportDir yet (latest.txt missing)." }
    $ExportFolder = Join-Path $ExportDir ((Get-Content $latest -Raw).Trim())
}
$manifestPath = Join-Path $ExportFolder 'manifest.json'
if (-not (Test-Path $manifestPath)) { throw "manifest.json not found in $ExportFolder" }
$manifest = Get-Content $manifestPath -Raw | ConvertFrom-Json
if ($manifest.partial) { throw "this export is a test export (table subset or row limit); only complete exports are uploaded." }
$eid = $manifest.export_id
Write-Output "Uploading export $eid ($('{0:n0}' -f $manifest.row_total) rows, newest record $($manifest.latest_activity), label '$($manifest.source_label)') to $Url"
$sw = [Diagnostics.Stopwatch]::StartNew()
$total = 0
foreach ($t in $manifest.tables.PSObject.Properties) {
    $file = Join-Path $ExportFolder ($t.Value.file -replace '/', '\')
    $r = Call 'PUT' "/api/sync/upload/$eid/tables/$($t.Name)" -inFile $file -contentType 'application/gzip'
    if ($r.sha256 -ne $t.Value.sha256) { throw "$($t.Name): the website received a file with a different checksum; upload stopped." }
    $total += [long]$r.bytes
}
Write-Output ("  {0} files, {1:n1} MB sent in {2:n0} s{3}" -f @($manifest.tables.PSObject.Properties).Count, ($total / 1MB), $sw.Elapsed.TotalSeconds, $(if ($script:retried) { " ($($script:retried) retry/retries after a connection problem)" } else { '' }))
# The manifest starts the load, so it is not simply sent twice: after a dropped connection the job first asks the website whether it already has it.
$mBody = Get-Content $manifestPath -Raw; $mTry = 0
while ($true) {
    try { $r = CallOnce 'POST' "/api/sync/upload/$eid/manifest" $mBody; break }
    catch {
        if (-not $script:lastTransient -or $mTry -ge $Retries) { throw }
        $w = $waits[[Math]::Min($mTry, $waits.Count - 1)]; $mTry++; $script:retried++
        Write-Host "  connection problem (POST manifest -> HTTP $($script:lastCode)); retry $mTry of $Retries in $w s"
        if ($w -gt 0) { Start-Sleep -Seconds $w }
        $seen = $null; try { $seen = Call 'GET' "/api/sync/upload/$eid" } catch { }
        if ($seen -and $seen.state -and $seen.state -ne 'receiving') { Write-Host "  the website already has the manifest (state: $($seen.state)); not sent again"; break }
    }
}
Write-Output "  manifest accepted; the website is validating and loading the export."
if (-not $Wait) { exit 0 }
$deadline = (Get-Date).AddMinutes($WaitMinutes)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 15
    $st = Call 'GET' "/api/sync/upload/$eid"
    switch ($st.state) {
        'done' { Write-Output ("WEBSITE LOADED: {0} run, {1:n0} rows changed, {2:n0} removed, {3:n0} unchanged, {4:n0} s" -f $st.mode, $st.upserted, $st.deleted, $st.unchanged, $st.seconds); exit 0 }
        'nothing_new' { Write-Output "WEBSITE UNCHANGED: this export holds exactly what the website already has ($($st.detail))."; exit 0 }
        'failed' { throw "the website could not load the export: $($st.error)" }
        'rejected' { Write-Output "WEBSITE REJECTED THE EXPORT ($($st.phase)): the website kept its current data. $($st.error)"; if ($st.problems) { $st.problems | ForEach-Object { Write-Output "  - $_" } }; exit 3 }
        default { Write-Output "  ... $($st.state) ($([int]$sw.Elapsed.TotalSeconds) s)" }
    }
}
throw "the website is still processing after $WaitMinutes minutes; check again later (GET /api/sync/upload/$eid)."
