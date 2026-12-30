# Install-SyncTask.ps1 - installs the automatic upload "MC Labor - local SQL to website" for THIS Windows account.
#   * copies the job files to %LOCALAPPDATA%\MCLaborSync\app (the scheduled task runs those copies, not the repository)
#   * writes %LOCALAPPDATA%\MCLaborSync\settings.json (website address, key file, local SQL instance) unless it already exists
#   * registers the task: at logon of this account + every -EveryMinutes (default 30) while signed in; a second start is ignored while one runs; 3-hour time limit;
#     it wakes the PC to run and runs a missed start as soon as it can
#   * -RunWhenSignedOut (run it yourself, in a window): asks for THIS account's Windows password and registers the task to run whether or not anyone is signed in, also at
#     startup. Windows keeps the password (this script never stores or prints it). The account needs the right 'Log on as a batch job'.
# Nothing is uploaded by installing. Uninstall: Uninstall-SyncTask.ps1.  Pause: Pause-Sync.ps1.  Run by hand: Run-SyncNow.cmd (or Start-ScheduledTask).
[CmdletBinding()]
param([string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'), [string]$TaskName = 'MC Labor - local SQL to website', [int]$EveryMinutes = 30, [switch]$RunWhenSignedOut)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$bin = Join-Path $AppDir 'app'
New-Item -ItemType Directory -Force $bin, (Join-Path $AppDir 'logs'), (Join-Path $AppDir 'exports') | Out-Null
foreach ($f in 'Sync-LocalSql.ps1', 'Export-FromLocalSql.ps1', 'SqlSource.ps1', 'SyncLogic.ps1', 'Set-SyncSource.ps1', 'withheld-columns.json', 'held-columns.json', 'Upload-Export.ps1', 'approved-columns.json', 'Pause-Sync.ps1', 'Resume-Sync.ps1', 'Show-SyncStatus.ps1', 'Run-SyncNow.cmd', 'Uninstall-SyncTask.ps1', 'Enable-SignedOutSync.ps1', 'Sync-ExtraTables.ps1', 'extra-columns.json', 'README.md') {
    Copy-Item (Join-Path $here $f) (Join-Path $bin $f) -Force
}
$sf = Join-Path $AppDir 'settings.json'
if (-not (Test-Path $sf)) {
    [ordered]@{ url = 'https://frontend-production-f142ea42.up.railway.app'; keyFile = (Join-Path $env:LOCALAPPDATA 'MCLabor\upload-key.bin'); sqlServer = 'localhost,1433'
                keepExports = 2; holdIfChangedRowsOver = -1; maxDeletePercent = 10; uploadWaitMinutes = 180 } | ConvertTo-Json | Out-File $sf -Encoding utf8
}
$arg = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $bin 'Sync-LocalSql.ps1')`" -AppDir `"$AppDir`""
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $bin
$user = "$env:USERDOMAIN\$env:USERNAME"
$atLogon = New-ScheduledTaskTrigger -AtLogOn -User $user
$now = Get-Date; $first = $now.Date.AddMinutes([math]::Floor($now.TimeOfDay.TotalMinutes / $EveryMinutes) * $EveryMinutes + $EveryMinutes)
$every2h = New-ScheduledTaskTrigger -Once -At $first -RepetitionInterval (New-TimeSpan -Minutes $EveryMinutes) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3) -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable
$desc = "Uploads the McLabor SQL data (the server named in $sf, read-only, SELECT only) to the website when it changed. Log: $AppDir\logs. Pause: create $AppDir\PAUSED."
if ($RunWhenSignedOut) {
    $cred = Get-Credential -UserName $user -Message "Windows password of $user (kept by Windows Task Scheduler only; needed to run the upload while nobody is signed in)"
    if (-not $cred) { throw 'No password given; nothing changed.' }
    $atStart = New-ScheduledTaskTrigger -AtStartup; $atStart.Delay = 'PT2M'
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($atStart, $atLogon, $every2h) -Settings $settings -User $user -Password $cred.GetNetworkCredential().Password -RunLevel Limited -Description $desc -Force | Out-Null
    "Installed task '$TaskName' for $user : at startup + at logon + every $EveryMinutes minutes, whether or not anyone is signed in. Files: $bin. Settings: $sf. Logs: $AppDir\logs"
} else {
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($atLogon, $every2h) -Settings $settings -Principal $principal -Description $desc -Force | Out-Null
    "Installed task '$TaskName' for $user : at logon + every $EveryMinutes minutes while signed in (wakes the PC; a missed start runs as soon as it can). Files: $bin. Settings: $sf. Logs: $AppDir\logs"
}
