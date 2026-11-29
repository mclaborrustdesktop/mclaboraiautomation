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
"@ | Out-File -FilePath (Join-Path $Out 'settings.txt') -Encoding utf8

$run = @'
param([Parameter(Mandatory = $true)][ValidateSet('setkey', 'test', 'export', 'schedule')][string]$Mode)
$ErrorActionPreference = 'Stop'
trap { Write-Output "STOPPED: $($_.Exception.Message)"; exit 2 }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$s = @{}
foreach ($line in Get-Content (Join-Path $here 'settings.txt')) { $t = $line.Trim(); if ($t -and -not $t.StartsWith('#') -and $t.Contains('=')) { $k, $v = $t.Split('=', 2); $s[$k.Trim()] = [Environment]::ExpandEnvironmentVariables($v.Trim()) } }
$exporter = Join-Path $here 'Export-ApprovedTables.ps1'
$uploader = Join-Path $here 'Upload-Export.ps1'
if ($Mode -eq 'setkey') {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $uploader -SaveKey
    exit $LASTEXITCODE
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
        & powershell -NoProfile -ExecutionPolicy Bypass -File $exporter @common -OutDir $testOut -Tables tblFeature -Limit 10
        if ($LASTEXITCODE -ne 0) { throw "The connection test did not pass (see the messages above)." }
        Write-Output ""
        Write-Output "STEP 2 - the website: $($s['UPLOAD_URL'])"
        & powershell -NoProfile -ExecutionPolicy Bypass -File $uploader -Url $s['UPLOAD_URL'] -Ping
        if ($LASTEXITCODE -ne 0) { throw "The website did not accept the upload key (see above)." }
        Write-Output ""
        Write-Output "TEST FINISHED. Read the line 'Database behind the links': it must show SERVER=$($s['EXPECT_SERVER']) DATABASE=$($s['EXPECT_DATABASE']) and a recent time stamp."
    }
    'export' {
        Write-Output "Full export of the approved tables (about one minute; you can keep working in Access), then upload to $($s['UPLOAD_URL'])."
        & powershell -NoProfile -ExecutionPolicy Bypass -File $exporter @common -OutDir $s['OUT_DIR']
        if ($LASTEXITCODE -ne 0) { throw "The export did not complete (see the messages above)." }
        & powershell -NoProfile -ExecutionPolicy Bypass -File $uploader -Url $s['UPLOAD_URL'] -ExportDir $s['OUT_DIR'] -Wait
        if ($LASTEXITCODE -ne 0) { throw "The upload or the loading on the website did not complete (see above)." }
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
$cmd.Replace('__TITLE__', 'connection test (10 rows, nothing uploaded)').Replace('__MODE__', 'test') | Out-File -FilePath (Join-Path $Out '1-Test-connection.cmd') -Encoding ascii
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

ONE TIME, STEP A - save the upload key:
   Double-click  0-Save-upload-key.cmd  and type the upload key the owner gives you (nothing appears while you type).
   It is stored encrypted on this PC, for this PC only. It is not your website password.

ONE TIME, STEP B - connection test:
   Double-click  1-Test-connection.cmd
   It shows the Access file it uses and a line "Database behind the links: SERVER=$LiveServer DATABASE=McLabor;
   latest assignment time stamp: <date and time>". That date must be today or yesterday. It writes 10 test rows on this
   PC only and checks that the website accepts the key. If it says STOPPED, stop and tell the owner.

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
