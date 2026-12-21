@echo off
rem Runs the upload job once, now, in this window (same checks as the scheduled run; if one is already running it says SKIPPED).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Sync-LocalSql.ps1" -AppDir "%LOCALAPPDATA%\MCLaborSync"
pause
