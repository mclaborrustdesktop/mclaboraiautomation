# Pauses the automatic upload: the task keeps running on schedule but does nothing while the PAUSED file exists (each run logs "PAUSED").
param([string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync'), [string]$Reason = 'paused by hand')
New-Item -ItemType Directory -Force $AppDir | Out-Null
"$(Get-Date -Format s) $Reason ($env:USERNAME)" | Out-File (Join-Path $AppDir 'PAUSED') -Encoding utf8
"Paused. Nothing will be uploaded until Resume-Sync.ps1 is run ($AppDir\PAUSED)."
