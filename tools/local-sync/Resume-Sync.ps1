# Resumes the automatic upload (removes the PAUSED file). The next scheduled run - or Run-SyncNow.cmd - checks the data again.
param([string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'))
$p = Join-Path $AppDir 'PAUSED'
if (Test-Path $p) { Remove-Item $p -Force; "Resumed (PAUSED file removed)." } else { "Not paused." }
