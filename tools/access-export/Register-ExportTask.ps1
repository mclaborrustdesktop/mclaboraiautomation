# Registers (or removes) the Windows scheduled task on a STAFF PC that exports the approved tables through its Access
# links, by default at 05:30 and 12:00 so that the office agent's 06:00 / 12:30 runs find a fresh export.
#   powershell -ExecutionPolicy Bypass -File Register-ExportTask.ps1 -AccessFile "C:\...\MLS.accdb" -OutDir "\\OFFICE-PC\MCLaborExport" -ExpectServer <live-host-ip>
#   powershell -ExecutionPolicy Bypass -File Register-ExportTask.ps1 -Remove
# Runs as the CURRENT Windows account with limited rights (no administrator), whether or not it is logged on; one
# instance at a time; 90-minute limit; retried once after 10 minutes if it failed. The PC must be on at those times.
#
# -StorePassword: when the export folder is a network share, a task that runs while nobody is logged on needs the staff
# member's Windows password stored by Task Scheduler (Windows asks for it here, hidden; it is never written anywhere else).
# Without -StorePassword the task runs without a stored password and can only write to a folder on this PC.
param([string]$AccessFile = '', [string]$OutDir = '', [string]$ExpectServer = '', [string]$ExpectDatabase = 'McLabor', [string]$ServerLabel = '',
      [string]$Times = '05:30,12:00', [string]$TaskName = 'MC Labor export for the website', [switch]$StorePassword, [switch]$Remove)
$ErrorActionPreference = 'Stop'
if ($Remove) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue; Write-Output "Task '$TaskName' removed."; exit 0 }
foreach ($p in 'AccessFile', 'OutDir', 'ExpectServer') { if (-not (Get-Variable $p -ValueOnly)) { throw "-$p is required (or -Remove)." } }
if (-not (Test-Path $AccessFile)) { throw "Access file not found: $AccessFile" }
$script = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'Export-ApprovedTables.ps1'
$arg = "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -AccessFile `"$AccessFile`" -OutDir `"$OutDir`" -ExpectServer `"$ExpectServer`" -ExpectDatabase `"$ExpectDatabase`""
if ($ServerLabel) { $arg += " -ServerLabel `"$ServerLabel`"" }
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory (Split-Path $script)
$triggers = @()
foreach ($t in $Times.Split(',')) {
    $t = $t.Trim()
    if ($t -notmatch '^\d{1,2}:\d{2}$') { throw "Bad time '$t' (use HH:MM)." }
    $triggers += New-ScheduledTaskTrigger -Daily -At $t
}
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 90) -MultipleInstances IgnoreNew -RestartCount 1 -RestartInterval (New-TimeSpan -Minutes 10) -StartWhenAvailable -RunOnlyIfNetworkAvailable
if ($StorePassword) {
    $secure = Read-Host -AsSecureString "Windows password of $env:USERDOMAIN\$env:USERNAME (stored by Task Scheduler only, so the export can reach the network folder while nobody is logged on)"
    $plain = (New-Object System.Net.NetworkCredential('', $secure)).Password
    try { Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings -User "$env:USERDOMAIN\$env:USERNAME" -Password $plain -RunLevel Limited -Force | Out-Null }
    finally { $plain = $null; Remove-Variable plain, secure -ErrorAction SilentlyContinue }
    Write-Output "Task '$TaskName' registered for $Times daily as $env:USERDOMAIN\$env:USERNAME (limited rights, password stored by Task Scheduler, network folder reachable when not logged on)."
} else {
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U -RunLevel Limited
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
    Write-Output "Task '$TaskName' registered for $Times daily as $env:USERDOMAIN\$env:USERNAME (limited rights, no stored password: the export folder must be on this PC)."
}
Write-Output "Test it now:  Start-ScheduledTask -TaskName '$TaskName';  then look for <OutDir>\latest.txt and the export.log in the newest export folder."
