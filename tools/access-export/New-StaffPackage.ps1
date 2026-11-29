# New-StaffPackage.ps1 - builds, on the office PC, the folder to hand to the staff PC (and a zip of it):
#   the three utility files + settings.txt (pre-filled) + three one-click launchers + README-for-staff.txt.
#   powershell -ExecutionPolicy Bypass -File tools\access-export\New-StaffPackage.ps1 -LiveServer <live-host-ip> -ServerLabel <live host name>
# Options: -OfficePc (default: this PC), -ShareName MCLaborExport, -AccessFile "<preset path of the staff's Access file>",
#          -Out "<folder>" (default: Desktop\MC Labor - staff PC export)
param([Parameter(Mandatory = $true)][string]$LiveServer, [Parameter(Mandatory = $true)][string]$ServerLabel,
      [string]$OfficePc = $env:COMPUTERNAME, [string]$ShareName = 'MCLaborExport', [string]$AccessFile = '',
      [string]$Out = (Join-Path $env:USERPROFILE 'Desktop\MC Labor - staff PC export'))
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
New-Item -ItemType Directory -Force $Out | Out-Null
foreach ($f in 'Export-ApprovedTables.ps1', 'approved-columns.json', 'Register-ExportTask.ps1') { Copy-Item (Join-Path $here $f) (Join-Path $Out $f) -Force }

@"
# Settings for the MC Labor export on this staff PC (edit with Notepad if needed; keep KEY=VALUE).
# The server address the Access links must point to (the live database). The export refuses any other server or database.
EXPECT_SERVER=$LiveServer
EXPECT_DATABASE=McLabor
SERVER_LABEL=$ServerLabel
# Where the export is written: the office PC's protected shared folder.
OUT_DIR=\\$OfficePc\$ShareName
# The Access file you use for your work. Leave empty to use the newest *MLS*.accdb on your Desktop or in Documents.
ACCESS_FILE=$AccessFile
"@ | Out-File -FilePath (Join-Path $Out 'settings.txt') -Encoding utf8

$run = @'
param([Parameter(Mandatory = $true)][ValidateSet('test', 'export', 'schedule')][string]$Mode)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$s = @{}
foreach ($line in Get-Content (Join-Path $here 'settings.txt')) { $t = $line.Trim(); if ($t -and -not $t.StartsWith('#') -and $t.Contains('=')) { $k, $v = $t.Split('=', 2); $s[$k.Trim()] = $v.Trim() } }
$access = $s['ACCESS_FILE']
if (-not $access -or -not (Test-Path $access)) {
    $cands = Get-ChildItem "$env:USERPROFILE\Desktop", "$env:USERPROFILE\Documents", "$env:USERPROFILE\OneDrive\Desktop" -Filter '*.accdb' -Recurse -Depth 1 -ErrorAction SilentlyContinue |
             Where-Object { $_.Name -notlike '~*' -and $_.Name -like '*MLS*' } | Sort-Object LastWriteTime -Descending
    if (-not $cands) { throw "No Access file (*MLS*.accdb) found on the Desktop or in Documents. Put its full path in settings.txt as ACCESS_FILE=..." }
    $access = $cands[0].FullName
}
Write-Output "Access file: $access"
$exporter = Join-Path $here 'Export-ApprovedTables.ps1'
$common = @('-AccessFile', $access, '-ExpectServer', $s['EXPECT_SERVER'], '-ExpectDatabase', $s['EXPECT_DATABASE'])
if ($s['SERVER_LABEL']) { $common += @('-ServerLabel', $s['SERVER_LABEL']) }
switch ($Mode) {
    'test' {
        Write-Output "STEP 1 - connection test: 10 rows of one small table, written to a folder on THIS PC only."
        $testOut = Join-Path $env:LOCALAPPDATA 'MCLaborExportTest'
        & powershell -NoProfile -ExecutionPolicy Bypass -File $exporter @common -OutDir $testOut -Tables tblFeature -Limit 10
        if ($LASTEXITCODE -ne 0) { throw "The connection test did not pass (see the messages above)." }
        Write-Output ""
        Write-Output "STEP 2 - the office folder: $($s['OUT_DIR'])"
        try {
            $probe = Join-Path $s['OUT_DIR'] ("probe-" + $env:COMPUTERNAME + ".txt")
            Set-Content -Path $probe -Value "written by $env:USERNAME on $env:COMPUTERNAME at $(Get-Date)" -Encoding ascii
            Remove-Item $probe -Force
            Write-Output "  Office folder reachable and writable: YES"
        } catch {
            Write-Output "  Office folder NOT writable: $($_.Exception.Message)"
            Write-Output "  If you have not saved the office folder account yet, run (once):  cmdkey /add:$($s['OUT_DIR'].Split('\')[2]) /user:$($s['OUT_DIR'].Split('\')[2])\mclabor-export /pass"
        }
        Write-Output ""
        Write-Output "TEST FINISHED. Read the line 'Database behind the links': it must show SERVER=$($s['EXPECT_SERVER']) DATABASE=$($s['EXPECT_DATABASE']) and a recent time stamp."
    }
    'export' {
        Write-Output "Full export of the approved tables to $($s['OUT_DIR']) (about one minute; you can keep working in Access)."
        & powershell -NoProfile -ExecutionPolicy Bypass -File $exporter @common -OutDir $s['OUT_DIR']
        if ($LASTEXITCODE -ne 0) { throw "The export did not complete (see the messages above)." }
    }
    'schedule' {
        Write-Output "This registers the twice-daily export (05:30 and 12:00) on this PC. Only do this when the owner has told you to."
        $ok = Read-Host "Type YES to continue"
        if ($ok -ne 'YES') { Write-Output "Nothing changed."; exit 0 }
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'Register-ExportTask.ps1') @common -OutDir $s['OUT_DIR'] -StorePassword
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
$cmd.Replace('__TITLE__', 'connection test (10 rows, nothing sent)').Replace('__MODE__', 'test') | Out-File -FilePath (Join-Path $Out '1-Test-connection.cmd') -Encoding ascii
$cmd.Replace('__TITLE__', 'full export to the office folder').Replace('__MODE__', 'export') | Out-File -FilePath (Join-Path $Out '2-Export-now.cmd') -Encoding ascii
$cmd.Replace('__TITLE__', 'schedule the twice-daily export (only when told)').Replace('__MODE__', 'schedule') | Out-File -FilePath (Join-Path $Out '3-Schedule-exports.cmd') -Encoding ascii

@"
MC LABOR - EXPORT FOR THE WEBSITE (staff PC)
============================================

What this does: it reads the office database the same way your Microsoft Access does, copies only the approved
information (no Social Security numbers, no bank details, no dates of birth, no passwords) into a file set, and puts that
file set in a protected folder on the office PC. It changes nothing in Access or in the database. You keep working.

You need: your normal Windows sign-in. No administrator, nothing to install.

ONE TIME, STEP A - save the office folder account (so this PC may write into the protected folder):
   1. Press the Windows key, type  cmd  and open "Command Prompt".
   2. Type exactly:   cmdkey /add:$OfficePc /user:$OfficePc\mclabor-export /pass
   3. When asked, type the password the owner gives you for "mclabor-export" (it is not your own password). Enter.
      (Nothing appears while you type: that is normal.)

ONE TIME, STEP B - connection test:
   Double-click  1-Test-connection.cmd
   It shows the Access file it uses and a line "Database behind the links: SERVER=$LiveServer DATABASE=McLabor;
   latest assignment time stamp: <date and time>". That date must be today or yesterday. It then writes 10 test rows on
   this PC only and checks that the office folder can be written. If it says REFUSED or NOT writable, stop and tell the owner.

STEP C - first full export (about one minute):
   Double-click  2-Export-now.cmd   and wait for "EXPORT COMPLETE".

LATER, ONLY WHEN THE OWNER SAYS SO - automatic exports at 05:30 and 12:00:
   Double-click  3-Schedule-exports.cmd  and type YES. Windows asks for YOUR Windows password once; it keeps it so the
   export can run while you are not signed in. The PC must be on (not shut down) at those times.

If your Access file is not found automatically: open settings.txt with Notepad and put its full path after ACCESS_FILE=.
Questions or anything unexpected: stop and contact the owner. Nothing you do here can change the database.
"@ | Out-File -FilePath (Join-Path $Out 'README-for-staff.txt') -Encoding utf8

$zip = "$Out.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $Out '*') -DestinationPath $zip
Write-Output "Package: $Out"
Get-ChildItem $Out | ForEach-Object { "  $($_.Name)  $($_.Length) bytes" }
Write-Output "Zip:     $zip"
