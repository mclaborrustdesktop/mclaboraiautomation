# SQL Server to website (automatic upload)

Keeps the website's mirror equal to the McLabor SQL database named in `settings.json`: either the local SQL Server on this PC or SERVER-1.

- **Reads:** one plain `SELECT` at a time. `SqlSource.ps1` refuses every other statement before it is sent, and refuses every server except the local instance and SERVER-1 (`10.1.10.32`). It never uses the Access file.
- **Statement log:** every statement's type and table is logged in `logs\statements-yyyyMMdd.log`. Values and results are never logged.
- **Login:** the local instance uses the Windows login. SERVER-1 uses a SQL login kept only in Windows Credential Manager (`MCLaborSync:SERVER-1`). It is never printed or written to a file.
- **Employee contact data follows one switch.** With `"withholdEmployeeContact": true` in `settings.json` the 17 columns in `withheld-columns.json` (address, city, state, zip, phones, text addresses, email) are selected as `NULL`, so the values never leave the server. The owner approved exporting them on 2026-12-28, so this PC runs with `false`; a fresh install starts with `true`.
- **Uploads:** the 86 approved tables, approved columns only, with a manifest and SHA-256 checksums.
- **Website safeguards:** the website validates the files, refuses data older than what it holds, loads in one transaction and caps deletions at 10%.

## Switches

| What | How |
|---|---|
| Use the read-only login (replaces the temporary Access-link login) | `Set-SyncSource.ps1 -Login mclabor_web_sync` (asks for the password once, hidden) |
| Temporary: use the login of the Access links | `Set-SyncSource.ps1 -FromAccessLink "C:\path\copy.accdb"` |
| Back to the local SQL Server on this PC | `Set-SyncSource.ps1 -Local` |
| Export the employee contact columns (approved 2026-12-28) | `"withholdEmployeeContact": false` in `settings.json` |
| Withhold them again | `"withholdEmployeeContact": true` in `settings.json`; the next upload blanks them on the website |

`Set-SyncSource.ps1` tests the login with one `SELECT` before it saves anything.

## One run
1. If the `PAUSED` file exists, the run stops.
2. Only one run can happen at a time.
3. It takes a fingerprint of the approved tables (row count and checksum per table, about 5 s). If it matches the last successful upload, it logs **NOTHING NEW** and exits.
4. If something changed, it exports the tables (about 40 s) and takes the fingerprint again:
   - **No business table changed during the export:** the export is kept. Changes in the presence and activity tables (`volatileTables` in `settings.json`) are accepted.
   - **A business table changed:** the export is discarded and tried again, up to `exportTries` (3) times. After that the run logs **DEFERRED**, uploads nothing, and the next run tries again.
5. It compares the export with the last uploaded one:
   - **Identical:** it logs **NOTHING NEW** and uploads nothing.
   - **A table would lose more than 10% of its rows:** it holds the upload and shows a notification.
   - **`holdIfChangedRowsOver` is set and more rows would change:** it holds the upload.
   - **Run with `-ExpectTables a,b` and any other table differs:** it holds the upload.
6. Otherwise it uploads and waits until the website has loaded the data.
7. **If the website rejects the export:** it notifies you once and waits until the data changes. Run it with `-Resend` after the owner has authorized that exact export on the website.
8. **Any other failure:** it logs the error and shows a Windows notification. The next run tries again.

`-ExportOnly` exports and compares without uploading. `-UseExport <folder>` uploads an export that was reviewed that way, without reading the server again.

## Files
Everything lives in `%LOCALAPPDATA%\MCLaborSync`:

| What | Where |
|---|---|
| Job files the task runs | `app\` |
| Run log and statement log, one file per day, 60 days kept | `logs\sync-yyyyMMdd.log`, `logs\statements-yyyyMMdd.log` |
| Last outcome | `last-result.json` |
| What the website holds | `state.json` |
| The newest 2 exports and the one the website holds | `exports\` |
| Website address, server, limits, switches | `settings.json` |

The upload key is in `%LOCALAPPDATA%\MCLabor\upload-key.bin`. It is DPAPI-encrypted, readable by this Windows account only, and never stored in the repository.

## Commands
| What | How |
|---|---|
| Install or update the task | `powershell -ExecutionPolicy Bypass -File Install-SyncTask.ps1 -EveryMinutes 30` |
| Run once by hand | `%LOCALAPPDATA%\MCLaborSync\app\Run-SyncNow.cmd` |
| Pause (nothing is uploaded) | `...\app\Pause-Sync.ps1` |
| Resume | `...\app\Resume-Sync.ps1` |
| Status | `...\app\Show-SyncStatus.ps1` |
| Turn off for good | `...\app\Uninstall-SyncTask.ps1` |
| Test the safeguards (local SQL only) | `powershell -ExecutionPolicy Bypass -File dev\Test-SyncGuards.ps1` |

The task runs at logon, then on its interval while this account is signed in. It does not run while nobody is signed in.
