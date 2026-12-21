# Shows the state of the automatic upload: task, pause flag, last result and the end of today's log.
param([string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'), [string]$TaskName = 'MC Labor - local SQL to website')
$t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($t) { $i = $t | Get-ScheduledTaskInfo; "Task: $($t.State); last run $($i.LastRunTime) (result $($i.LastTaskResult)); next run $($i.NextRunTime)" } else { "Task: not installed" }
"Paused: " + (Test-Path (Join-Path $AppDir 'PAUSED'))
$r = Join-Path $AppDir 'last-result.json'
if (Test-Path $r) { "Last result:"; Get-Content $r }
$log = Get-ChildItem (Join-Path $AppDir 'logs') -Filter 'sync-*.log' -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
if ($log) { "--- $($log.FullName) (last 15 lines)"; Get-Content $log.FullName -Tail 15 }
