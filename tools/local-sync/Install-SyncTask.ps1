# Install-SyncTask.ps1 - installs the automatic upload "MC Labor - local SQL to website" for THIS Windows account.
#   * copies the job files to %LOCALAPPDATA%\MCLaborSync\app (the scheduled task runs those copies, not the repository)
#   * writes %LOCALAPPDATA%\MCLaborSync\settings.json (website address, key file, local SQL instance) unless it already exists
#   * registers the task: at logon of this account + every 2 hours while signed in; a second start is ignored while one runs; 3-hour time limit
# Nothing is uploaded by installing. Uninstall: Uninstall-SyncTask.ps1.  Pause: Pause-Sync.ps1.  Run by hand: Run-SyncNow.cmd (or Start-ScheduledTask).
[CmdletBinding()]
param([string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'), [string]$TaskName = 'MC Labor - local SQL to website')
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$bin = Join-Path $AppDir 'app'
New-Item -ItemType Directory -Force $bin, (Join-Path $AppDir 'logs'), (Join-Path $AppDir 'exports') | Out-Null
foreach ($f in 'Sync-LocalSql.ps1', 'Export-FromLocalSql.ps1', 'Upload-Export.ps1', 'approved-columns.json', 'Pause-Sync.ps1', 'Resume-Sync.ps1', 'Show-SyncStatus.ps1', 'Run-SyncNow.cmd', 'Uninstall-SyncTask.ps1', 'README.md') {
    Copy-Item (Join-Path $here $f) (Join-Path $bin $f) -Force
}
$sf = Join-Path $AppDir 'settings.json'
if (-not (Test-Path $sf)) {
    [ordered]@{ url = 'https://frontend-production-f142ea42.up.railway.app'; keyFile = (Join-Path $env:LOCALAPPDATA 'MCLabor\upload-key.bin'); sqlServer = 'localhost,1433'
                keepExports = 3; holdIfChangedRowsOver = -1; maxDeletePercent = 10; uploadWaitMinutes = 180 } | ConvertTo-Json | Out-File $sf -Encoding utf8
}
$arg = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $bin 'Sync-LocalSql.ps1')`" -AppDir `"$AppDir`""
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $bin
$user = "$env:USERDOMAIN\$env:USERNAME"
$atLogon = New-ScheduledTaskTrigger -AtLogOn -User $user
$every2h = New-ScheduledTaskTrigger -Once -At ((Get-Date).Date.AddHours((Get-Date).Hour + 1)) -RepetitionInterval (New-TimeSpan -Hours 2) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($atLogon, $every2h) -Settings $settings -Principal $principal `
    -Description "Uploads the local SQL Server data (COMP-27\SQLEXPRESS / McLabor, read-only) to the website when it changed. Log: $AppDir\logs. Pause: create $AppDir\PAUSED." -Force | Out-Null
"Installed task '$TaskName' for $user : at logon + every 2 hours while signed in. Files: $bin. Settings: $sf. Logs: $AppDir\logs"
