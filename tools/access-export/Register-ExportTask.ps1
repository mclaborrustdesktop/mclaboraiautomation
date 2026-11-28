# Registers (or removes) the Windows scheduled task on a STAFF PC that exports the approved tables through its Access
# links, by default at 05:30 and 12:00 so that the office agent's 06:00 / 12:30 runs find a fresh export.
#   powershell -ExecutionPolicy Bypass -File Register-ExportTask.ps1 -AccessFile "C:\...\MLS.accdb" -OutDir "\\OFFICE-PC\MCLaborExport" -ExpectServer <live-host-ip>
#   powershell -ExecutionPolicy Bypass -File Register-ExportTask.ps1 -Remove
# Runs as the CURRENT Windows account with limited rights (no administrator), whether or not it is logged on; one
# instance at a time; 90-minute limit; retried once after 10 minutes if it failed. The PC must be on at those times.
param([string]$AccessFile = '', [string]$OutDir = '', [string]$ExpectServer = '', [string]$ExpectDatabase = 'McLabor',
      [string]$Times = '05:30,12:00', [string]$TaskName = 'MC Labor export for the website', [switch]$Remove)
$ErrorActionPreference = 'Stop'
if ($Remove) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue; Write-Output "Task '$TaskName' removed."; exit 0 }
foreach ($p in 'AccessFile', 'OutDir', 'ExpectServer') { if (-not (Get-Variable $p -ValueOnly)) { throw "-$p is required (or -Remove)." } }
if (-not (Test-Path $AccessFile)) { throw "Access file not found: $AccessFile" }
$script = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'Export-ApprovedTables.ps1'
$arg = "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -AccessFile `"$AccessFile`" -OutDir `"$OutDir`" -ExpectServer `"$ExpectServer`" -ExpectDatabase `"$ExpectDatabase`""
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory (Split-Path $script)
$triggers = @()
foreach ($t in $Times.Split(',')) {
    $t = $t.Trim()
    if ($t -notmatch '^\d{1,2}:\d{2}$') { throw "Bad time '$t' (use HH:MM)." }
    $triggers += New-ScheduledTaskTrigger -Daily -At $t
}
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 90) -MultipleInstances IgnoreNew -RestartCount 1 -RestartInterval (New-TimeSpan -Minutes 10) -StartWhenAvailable -RunOnlyIfNetworkAvailable
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
Write-Output "Task '$TaskName' registered for $Times daily as $env:USERDOMAIN\$env:USERNAME (limited rights, runs when not logged on)."
Write-Output "Test it now:  Start-ScheduledTask -TaskName '$TaskName';  then look for <OutDir>\latest.txt and the export.log in the newest export folder."
