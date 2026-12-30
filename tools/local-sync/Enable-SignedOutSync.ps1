# Enable-SignedOutSync.ps1 - lets the upload task run whether or not anyone is signed in, WITHOUT a Windows password (a "do not store password" task).
#
# Run it ONCE, signed in as the account that owns the sync, in a PowerShell window opened with "Run as administrator":
#       powershell -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\MCLaborSync\app\Enable-SignedOutSync.ps1"
# Back to the former task (runs only while signed in):
#       powershell -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\MCLaborSync\app\Enable-SignedOutSync.ps1" -Undo
#
# What it does:
#   1. Saves the present task definition to <AppDir>\task.before-signed-out.xml (for -Undo).
#   2. Writes <AppDir>\sql-login.bin: a copy of the SQL login from Windows Credential Manager, encrypted by Windows for this PC and readable only by this
#      account, SYSTEM and this PC's administrators. A run without a sign-in cannot open Credential Manager, so it reads this file. Nothing is printed.
#   3. Registers the same task (same program, same 30-minute rhythm) to run at startup and every 30 minutes whether or not anyone is signed in.
#      No Windows password is asked for, stored or changed. Such a task has no Windows network identity; the job does not need one (SQL login + HTTPS).
#   4. Starts one run and shows its result.
# It does not touch any other task, any password or any Windows sign-in setting. -Undo also removes sql-login.bin.
[CmdletBinding()]
param([string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'), [string]$TaskName = 'MC Labor - local SQL to website', [int]$EveryMinutes = 30, [switch]$Undo)
$ErrorActionPreference = 'Stop'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw 'Open PowerShell with "Run as administrator" and run this again. Nothing was changed.' }
$bin = Join-Path $AppDir 'app'
. (Join-Path $bin 'SqlSource.ps1')
$backup = Join-Path $AppDir 'task.before-signed-out.xml'
$loginFile = Join-Path $AppDir 'sql-login.bin'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name

if ($Undo) {
    if (-not (Test-Path $backup)) { throw "No saved task definition ($backup). Nothing was changed." }
    Register-ScheduledTask -TaskName $TaskName -Xml (Get-Content $backup -Raw) -Force | Out-Null
    if (Test-Path $loginFile) { Remove-Item -LiteralPath $loginFile -Force }
    "The task '$TaskName' is back to its former definition (runs while $user is signed in). The protected login file was removed."
    exit 0
}

$old = Get-ScheduledTask -TaskName $TaskName
if ($old.Principal.LogonType -ne 'S4U') { Export-ScheduledTask -TaskName $TaskName | Out-File $backup -Encoding unicode }
$settings = Get-Content (Join-Path $AppDir 'settings.json') -Raw | ConvertFrom-Json
if ([string]$settings.sqlCredential) { Save-McLaborSqlLoginFile ([string]$settings.sqlCredential) $loginFile; "Protected login file written (readable by $user, SYSTEM and administrators only)." }
else { "The job reads the local SQL Server with the Windows login; no login file is needed." }

$arg = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $bin 'Sync-LocalSql.ps1')`" -AppDir `"$AppDir`""
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $bin
$atStart = New-ScheduledTaskTrigger -AtStartup; $atStart.Delay = 'PT2M'
$now = Get-Date; $first = $now.Date.AddMinutes([math]::Floor($now.TimeOfDay.TotalMinutes / $EveryMinutes) * $EveryMinutes + $EveryMinutes)
$every = New-ScheduledTaskTrigger -Once -At $first -RepetitionInterval (New-TimeSpan -Minutes $EveryMinutes) -RepetitionDuration (New-TimeSpan -Days 3650)
$set = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3) -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
$desc = "Uploads the McLabor SQL data (read-only, SELECT only) to the website when it changed. Runs whether or not anyone is signed in; no Windows password is stored. Log: $AppDir\logs. Pause: create $AppDir\PAUSED."
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($atStart, $every) -Settings $set -Principal $principal -Description $desc -Force | Out-Null
"Task '$TaskName' registered for $user : at startup + every $EveryMinutes minutes, whether or not anyone is signed in (no password stored)."

$before = (Get-Item (Join-Path $AppDir 'last-result.json') -ErrorAction SilentlyContinue).LastWriteTime
Start-ScheduledTask -TaskName $TaskName
'One run started; waiting for its result (up to 15 minutes) ...'
$deadline = (Get-Date).AddMinutes(15); $done = $false
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 5
    $f = Get-Item (Join-Path $AppDir 'last-result.json') -ErrorAction SilentlyContinue
    if ($f -and $f.LastWriteTime -ne $before -and (Get-ScheduledTask -TaskName $TaskName).State -ne 'Running') { $done = $true; break }
}
if ($done) { $r = Get-Content (Join-Path $AppDir 'last-result.json') -Raw | ConvertFrom-Json; "RESULT: $($r.status) - $($r.detail)" }
else { "No result yet. Look at $AppDir\logs. To go back: run this script again with -Undo." }
