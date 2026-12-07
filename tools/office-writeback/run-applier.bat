@echo off
rem MC Labor write-back applier - office PC runner.
rem Applies website-queued tracking edits to the office SQL Server, with a JSONL backup of every
rem touched row and a dry-run default. ONLY run this after Ray authorizes production write-back.
rem
rem One-time setup on the office PC:
rem   1. Install Python 3.11+ and:  pip install pyodbc
rem   2. Put the staff upload key in upload.key next to this file (same key as the sync agent).
rem   3. Edit SITE and CONN below (CONN = the same ODBC connection the sync agent uses,
rem      with a login that may UPDATE/INSERT/DELETE tblTracking - NOT the read-only login).
rem
rem First runs: leave APPLY empty (dry-run - prints what would change, changes nothing).
rem Authorized operation: set APPLY=--apply  (and optionally WATCH=--watch 60 to keep polling).

set SITE=https://frontend-production-f142ea42.up.railway.app
set CONN=Driver={ODBC Driver 17 for SQL Server};Server=SERVER-1;Database=McLabor;Trusted_Connection=yes;
set APPLY=
set WATCH=

set /p MCLABOR_UPLOAD_KEY=<"%~dp0upload.key"
python "%~dp0apply_writeback.py" --site "%SITE%" --conn "%CONN%" --backup "%~dp0writeback-backup.jsonl" %APPLY% %WATCH%
pause
