# Turns the automatic upload off completely: removes the scheduled task. Logs, state and exports in %LOCALAPPDATA%\MCLaborSync stay (delete that folder by hand if wanted).
param([string]$TaskName = 'MC Labor - local SQL to website')
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false; "Task '$TaskName' removed." } else { "Task '$TaskName' is not installed." }
