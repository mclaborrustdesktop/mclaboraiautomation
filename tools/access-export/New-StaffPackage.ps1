# New-StaffPackage.ps1 - builds, on the office PC, the folder to hand to the staff PC (and a zip of it):
#   the exporter and its column list + settings.txt (pre-filled) + the upload script + one-click launchers + README.
#   powershell -ExecutionPolicy Bypass -File tools\access-export\New-StaffPackage.ps1 -LiveServer <live-host-ip> -ServerLabel <live host name> -UploadUrl https://<website>
# Options: -AccessFile "<preset path of the staff's Access file>", -Out "<folder>" (default: Desktop\MC Labor - staff PC export)
# The upload key is NOT in the package: the staff member types it once (0-Save-upload-key.cmd) and it is stored encrypted on their PC.
param([Parameter(Mandatory = $true)][string]$LiveServer, [Parameter(Mandatory = $true)][string]$ServerLabel, [Parameter(Mandatory = $true)][string]$UploadUrl,
      [string]$AccessFile = '', [string]$Out = (Join-Path $env:USERPROFILE 'Desktop\MC Labor - staff PC export'))
$ErrorActionPreference = 'Stop'
if ($UploadUrl -notmatch '^https://' -and $UploadUrl -notmatch '^http://(127\.0\.0\.1|localhost)(:\d+)?') { throw "UploadUrl must be https:// (http only for a test on this PC)." }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (Test-Path $Out) { Remove-Item $Out -Recurse -Force }   # a fresh folder: no file from an earlier version of the package
New-Item -ItemType Directory -Force $Out | Out-Null
foreach ($f in 'Export-ApprovedTables.ps1', 'approved-columns.json', 'Upload-Export.ps1') { Copy-Item (Join-Path $here $f) (Join-Path $Out $f) -Force }

@"
# Settings for the MC Labor export on this staff PC (edit with Notepad if needed; keep KEY=VALUE).
# The server address the Access links must point to (the live database). The export refuses any other server or database.
EXPECT_SERVER=$LiveServer
EXPECT_DATABASE=McLabor
SERVER_LABEL=$ServerLabel
# The website the export is uploaded to (HTTPS). The upload key is stored separately, encrypted, by 0-Save-upload-key.cmd.
UPLOAD_URL=$UploadUrl
# Where the export is written on THIS PC before the upload (deleted exports beyond the last 3 are removed automatically).
OUT_DIR=%LOCALAPPDATA%\MCLaborExport
# The Access file you use for your work. Leave empty to use the newest *MLS*.accdb on your Desktop or in Documents.
ACCESS_FILE=$AccessFile
# Optional failure e-mail through an office mail relay that needs no password (leave empty to use only the Desktop alert file and the log):
ALERT_SMTP_HOST=
ALERT_FROM=
ALERT_TO=
"@ | Out-File -FilePath (Join-Path $Out 'settings.txt') -Encoding utf8

$run = @'
param([Parameter(Mandatory = $true)][ValidateSet('setkey', 'setup', 'test', 'export', 'schedule')][string]$Mode)
$ErrorActionPreference = 'Stop'
trap { Write-Output "STOPPED: $($_.Exception.Message)"; exit 2 }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$s = @{}
foreach ($line in Get-Content (Join-Path $here 'settings.txt')) { $t = $line.Trim(); if ($t -and -not $t.StartsWith('#') -and $t.Contains('=')) { $k, $v = $t.Split('=', 2); $s[$k.Trim()] = [Environment]::ExpandEnvironmentVariables($v.Trim()) } }
$exporter = Join-Path $here 'Export-ApprovedTables.ps1'
$uploader = Join-Path $here 'Upload-Export.ps1'
$keyFile = Join-Path $env:LOCALAPPDATA 'MCLabor\upload-key.bin'
if ($Mode -eq 'setkey') {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $uploader -SaveKey
    exit $LASTEXITCODE
}
if ($Mode -eq 'setup') {
    # one click: save the key only if it is not saved yet, then run the connection test
    if (-not (Test-Path $keyFile)) {
        Write-Output "First, the upload key (one time). Type the key the owner gave you; nothing appears while you type."
        & powershell -NoProfile -ExecutionPolicy Bypass -File $uploader -SaveKey
        if ($LASTEXITCODE -ne 0) { throw "The upload key was not saved; nothing else was done." }
        Write-Output ""
    } else {
        Write-Output "The upload key is already saved on this PC. Running the connection test..."
        Write-Output ""
    }
    $Mode = 'test'
}
if ($Mode -eq 'schedule') {
    Write-Output "This registers the twice-daily export + upload (05:30 and 12:00) on this PC. Only do this when the owner has told you to."
    $ok = Read-Host "Type YES to continue"
    if ($ok -ne 'YES') { Write-Output "Nothing changed."; exit 0 }
    $arg = "-NoProfile -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`" -Mode export"
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $here
    $triggers = @((New-ScheduledTaskTrigger -Daily -At '05:30'), (New-ScheduledTaskTrigger -Daily -At '12:00'))
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 90) -MultipleInstances IgnoreNew -RestartCount 1 -RestartInterval (New-TimeSpan -Minutes 10) -StartWhenAvailable -RunOnlyIfNetworkAvailable
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U -RunLevel Limited
    Register-ScheduledTask -TaskName 'MC Labor export for the website' -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
    Write-Output "Registered: 'MC Labor export for the website' at 05:30 and 12:00 daily as $env:USERDOMAIN\$env:USERNAME (limited rights, runs when not signed in; the PC must be on)."
    exit 0
}
$access = $s['ACCESS_FILE']
if (-not $access -or -not (Test-Path $access)) {
    $cands = Get-ChildItem "$env:USERPROFILE\Desktop", "$env:USERPROFILE\Documents", "$env:USERPROFILE\OneDrive\Desktop" -Filter '*.accdb' -Recurse -Depth 1 -ErrorAction SilentlyContinue |
             Where-Object { $_.Name -notlike '~*' -and $_.Name -like '*MLS*' } | Sort-Object LastWriteTime -Descending
    if (-not $cands) { throw "No Access file (*MLS*.accdb) found on the Desktop or in Documents. Put its full path in settings.txt as ACCESS_FILE=..." }
    $access = $cands[0].FullName
}
Write-Output "Access file: $access"
$common = @('-AccessFile', $access, '-ExpectServer', $s['EXPECT_SERVER'], '-ExpectDatabase', $s['EXPECT_DATABASE'])
if ($s['SERVER_LABEL']) { $common += @('-ServerLabel', $s['SERVER_LABEL']) }
New-Item -ItemType Directory -Force $s['OUT_DIR'] | Out-Null
switch ($Mode) {
    'test' {
        Write-Output "STEP 1 - connection test: 10 rows of one small table, written to a folder on THIS PC only."
        $testOut = Join-Path $env:LOCALAPPDATA 'MCLaborExportTest'
        $exp = & powershell -NoProfile -ExecutionPolicy Bypass -File $exporter @common -OutDir $testOut -Tables tblFeature -Limit 10 2>&1 | ForEach-Object { "$_" }
        $exp | ForEach-Object { Write-Output $_ }
        $exportOk = ($LASTEXITCODE -eq 0)
        $dbLine = ($exp | Where-Object { $_ -match 'Database behind the links|STOPPED' } | Select-Object -First 1)
        $verdict = 'VERDICT: not available (the test did not finish)'
        try {
            $mf = Get-ChildItem $testOut -Filter manifest.json -Recurse | Sort-Object LastWriteTime -Descending | Select-Object -First 1
            if ($mf) {
                $m = Get-Content $mf.FullName -Raw | ConvertFrom-Json
                $want = ([string]$s['SERVER_LABEL']).ToLower(); $got = ([string]$m.server_reported).Split('\')[0].ToLower()
                $age = if ($m.latest_activity) { [math]::Round(((Get-Date).ToUniversalTime() - [DateTime]::Parse($m.latest_activity)).TotalDays, 1) } else { $null }
                $idOk = ($got -and $want -and $got -eq $want)
                $fresh = ($age -ne $null -and $age -le 3)
                $verdict = "VERDICT: the SQL Server answers as '$($m.server_reported)' (expected '$($s['SERVER_LABEL'])'): $(if ($idOk) { 'MATCH' } else { 'DOES NOT MATCH - do not export' }); newest assignment $($m.latest_activity) = $age day(s) old: $(if ($fresh) { 'CURRENT' } else { 'NOT CURRENT - this looks like a copy' })"
            }
        } catch { $verdict = "VERDICT: could not be worked out: $($_.Exception.Message)" }
        Write-Output ""
        Write-Output "STEP 2 - the website: $($s['UPLOAD_URL'])"
        $ping = & powershell -NoProfile -ExecutionPolicy Bypass -File $uploader -Url $s['UPLOAD_URL'] -Ping 2>&1 | ForEach-Object { "$_" }
        $ping | ForEach-Object { Write-Output $_ }
        $pingLine = if ($LASTEXITCODE -eq 0) { ($ping | Where-Object { $_ -match 'Website' } | Select-Object -First 1) } else { "Website: the upload key was NOT accepted (ask the owner for the current key)." }
        # Save the line the owner needs regardless of the key result, so the database check is never lost.
        $resultFile = Join-Path ([Environment]::GetFolderPath('Desktop')) 'MC Labor - test result (send to owner).txt'
        @("MC Labor connection test on $env:COMPUTERNAME at $(Get-Date)", "", $dbLine, $verdict, $pingLine,
          "", "Send the line above that starts with 'Database behind the links' (or STOPPED) to the owner.") | Out-File -FilePath $resultFile -Encoding utf8
        Write-Output ""
        Write-Output "TEST FINISHED."
        Write-Output "  >>> $dbLine"
        Write-Output "  >>> $verdict"
        Write-Output "A copy was saved on your Desktop: 'MC Labor - test result (send to owner).txt'. Open it and send that line to the owner."
        if (-not $exportOk) { throw "The connection test did not pass (the line above says why)." }
        if ($LASTEXITCODE -ne 0) { Write-Output "NOTE: the website did not accept the key yet; the database line above is still valid to send." }
    }
    'export' {
        Write-Output "Full export of the approved tables (a few minutes; you can keep working in Access), then upload to $($s['UPLOAD_URL'])."
        $runInfo = [ordered]@{ started = (Get-Date).ToString('s'); computer = $env:COMPUTERNAME; status = 'running'; stage = 'export' }
        $logDir = $s['OUT_DIR']; $recordFile = Join-Path $logDir 'last-run.json'; $history = Join-Path $logDir 'run-history.log'
        $sw = [Diagnostics.Stopwatch]::StartNew()
        try {
            & powershell -NoProfile -ExecutionPolicy Bypass -File $exporter @common -OutDir $s['OUT_DIR']
            if ($LASTEXITCODE -ne 0) { throw "The export did not complete (see the messages above)." }
            $runInfo.export_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); $runInfo.stage = 'upload'
            $latest = Get-ChildItem $s['OUT_DIR'] -Directory -Filter 'export-*' | Where-Object { $_.Name -notlike '*.partial' } | Sort-Object Name -Descending | Select-Object -First 1
            if ($latest) {
                $runInfo.export_megabytes = [math]::Round(((Get-ChildItem (Join-Path $latest.FullName 'tables') -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
                $mm = Get-Content (Join-Path $latest.FullName 'manifest.json') -Raw | ConvertFrom-Json
                $runInfo.rows = $mm.row_total; $runInfo.server_reported = $mm.server_reported; $runInfo.latest_activity = $mm.latest_activity
            }
            $t1 = $sw.Elapsed.TotalSeconds
            & powershell -NoProfile -ExecutionPolicy Bypass -File $uploader -Url $s['UPLOAD_URL'] -ExportDir $s['OUT_DIR'] -Wait
            $upExit = $LASTEXITCODE
            $runInfo.upload_and_load_seconds = [math]::Round($sw.Elapsed.TotalSeconds - $t1, 1)
            if ($upExit -eq 3) { throw "The website REJECTED the export and kept its current data (the reasons are printed above; nothing was changed)." }
            if ($upExit -ne 0) { throw "The upload or the loading on the website did not complete (see above); the website keeps its current data." }
            $runInfo.status = 'ok'
        } catch {
            $runInfo.status = 'FAILED'; $runInfo.error = $_.Exception.Message
            # failure alert: a visible file on the Desktop and a line in the alert log; the website is NOT changed by a failed run (it keeps the last good data and its banner ages by itself)
            $alert = Join-Path ([Environment]::GetFolderPath('Desktop')) 'MC Labor export FAILED - tell the owner.txt'
            @("The MC Labor export for the website FAILED on $env:COMPUTERNAME at $(Get-Date).", "", $_.Exception.Message, "", "The website still shows the last good data. Details: $history") | Out-File -FilePath $alert -Encoding utf8
            Add-Content -Path (Join-Path $logDir 'alerts.log') -Value ("{0} FAILED at stage {1}: {2}" -f (Get-Date).ToString('s'), $runInfo.stage, $_.Exception.Message)
            if ($s['ALERT_SMTP_HOST'] -and $s['ALERT_TO'] -and $s['ALERT_FROM']) {
                try { Send-MailMessage -SmtpServer $s['ALERT_SMTP_HOST'] -From $s['ALERT_FROM'] -To $s['ALERT_TO'] -Subject "MC Labor website export FAILED ($env:COMPUTERNAME)" -Body ($runInfo | ConvertTo-Json) } catch { Add-Content -Path (Join-Path $logDir 'alerts.log') -Value "alert e-mail could not be sent: $($_.Exception.Message)" }
            }
            $failed = $_
        } finally {
            $runInfo.finished = (Get-Date).ToString('s'); $runInfo.total_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1)
            ($runInfo | ConvertTo-Json) | Out-File -FilePath $recordFile -Encoding utf8
            Add-Content -Path $history -Value (($runInfo | ConvertTo-Json -Compress))
        }
        if ($failed) { throw $failed }
        if (Test-Path ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'), 'MC Labor export FAILED - tell the owner.txt'))) { Remove-Item ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'), 'MC Labor export FAILED - tell the owner.txt')) -ErrorAction SilentlyContinue }
        Write-Output ("DONE: export {0} s, {1} MB, upload + load {2} s, total {3} s. Recorded in {4}" -f $runInfo.export_seconds, $runInfo.export_megabytes, $runInfo.upload_and_load_seconds, $runInfo.total_seconds, $recordFile)
    }
}
'@
$run | Out-File -FilePath (Join-Path $Out '_run.ps1') -Encoding utf8

$cmd = @'
@echo off
title MC Labor export - __TITLE__
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_run.ps1" -Mode __MODE__
echo.
pause
'@
$cmd.Replace('__TITLE__', 'save the upload key (once)').Replace('__MODE__', 'setkey') | Out-File -FilePath (Join-Path $Out '0-Save-upload-key.cmd') -Encoding ascii
$cmd.Replace('__TITLE__', 'set up the key and run the connection test').Replace('__MODE__', 'setup') | Out-File -FilePath (Join-Path $Out '1-Setup-and-test.cmd') -Encoding ascii
$cmd.Replace('__TITLE__', 'connection test (10 rows, nothing uploaded)').Replace('__MODE__', 'test') | Out-File -FilePath (Join-Path $Out '1b-Test-connection-again.cmd') -Encoding ascii
$cmd.Replace('__TITLE__', 'full export and upload to the website').Replace('__MODE__', 'export') | Out-File -FilePath (Join-Path $Out '2-Export-and-upload.cmd') -Encoding ascii
$cmd.Replace('__TITLE__', 'schedule the twice-daily export (only when told)').Replace('__MODE__', 'schedule') | Out-File -FilePath (Join-Path $Out '3-Schedule-exports.cmd') -Encoding ascii

@"
MC LABOR - EXPORT FOR THE WEBSITE (staff PC)
============================================

What this does: it reads the office database the same way your Microsoft Access does, copies only the approved
information (no Social Security numbers, no bank details, no dates of birth, no passwords) into a compressed file set on
this PC, and uploads that file set over HTTPS to the website, which loads it and then deletes the files. It changes
nothing in Access or in the database. You keep working.

You need: your normal Windows sign-in. No administrator, nothing to install.

ONE TIME, SETUP AND TEST (one double-click):
   Double-click  1-Setup-and-test.cmd
   - It first asks for the upload key the owner gives you (nothing appears while you type; it is stored encrypted on
     this PC only, and is not your website password).
   - Then it reads 10 test rows on this PC only and shows a line
     "Database behind the links: SERVER=$LiveServer DATABASE=McLabor; latest assignment time stamp: <date and time>".
     That date must be today or yesterday.
   - It saves that line to a file on your Desktop, "MC Labor - test result (send to owner).txt". Open it and send that
     line to the owner. If any line says STOPPED, send that instead and stop.
   (1b-Test-connection-again.cmd repeats only the test later; 0-Save-upload-key.cmd changes the key if the owner sends a new one.)

STEP C - first full export and upload (one to three minutes):
   Double-click  2-Export-and-upload.cmd  and wait for "WEBSITE LOADED".

LATER, ONLY WHEN THE OWNER SAYS SO - automatic exports at 05:30 and 12:00:
   Double-click  3-Schedule-exports.cmd  and type YES. The PC must be on (not shut down) at those times; you need not be signed in.

If your Access file is not found automatically: open settings.txt with Notepad and put its full path after ACCESS_FILE=.
Questions or anything unexpected: stop and contact the owner. Nothing you do here can change the database.
"@ | Out-File -FilePath (Join-Path $Out 'README-for-staff.txt') -Encoding utf8

$zip = "$Out.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $Out '*') -DestinationPath $zip
Write-Output "Package: $Out"
Get-ChildItem $Out | ForEach-Object { "  $($_.Name)  $($_.Length) bytes" }
Write-Output "Zip:     $zip"
