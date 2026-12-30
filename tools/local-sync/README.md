# SQL Server to website (automatic upload)

Keeps the website's mirror equal to the McLabor SQL database named in `settings.json`: either the local SQL Server on this PC or SERVER-1.

- **Reads:** one plain `SELECT` at a time. `SqlSource.ps1` refuses every other statement before it is sent, and refuses every server except the local instance and SERVER-1 (`10.1.10.32`). It never uses the Access file.
- **Statement log:** every statement's type and table is logged in `logs\statements-yyyyMMdd.log`. Values and results are never logged.
- **Login:** the local instance uses the Windows login. SERVER-1 uses a SQL login kept only in Windows Credential Manager (`MCLaborSync:SERVER-1`). It is never printed or written to a file.
- **Employee contact data follows one switch.** With `"withholdEmployeeContact": true` in `settings.json` the 17 columns in `withheld-columns.json` (address, city, state, zip, phones, text addresses, email) are selected as `NULL`, so the values never leave the server. The owner approved exporting them on 2026-12-28, so this PC runs with `false`; a fresh install starts with `true`.
- **Uploads:** every table and column of the McLabor database (298 tables, 3,396 columns; owner's decision of 2026-12-29: the website mirrors 100 % of it, view only), with a manifest and SHA-256 checksums. The list is `approved-columns.json`, generated from `tools/prod-check/mirror_schema.json`.
- **Held until the owner says so:** the 6 columns in `held-columns.json` (SSN, bank account number, bank routing number and three password columns) are selected as `NULL`, so their values never leave the server. One switch turns them on: `"withholdSecrets": false` in `settings.json`. The website already has the (empty) columns, so nothing else is needed; the load that first carries them records a note.
- **Tables without a number key** (`RelativeTableSizes`, `WebCustomerSavedView`, `WebEmployeeSavedView`): the export numbers their rows in a fixed order (`MirrorRowID`) and the website uses that number as the key.
- **Website safeguards:** the website validates the files, refuses data older than what it holds, loads in one transaction and caps deletions at 10%.

## Switches

| What | How |
|---|---|
| Use the read-only login (replaces the temporary Access-link login) | `Set-SyncSource.ps1 -Login mclabor_web_sync` (asks for the password once, hidden) |
| Temporary: use the login of the Access links | `Set-SyncSource.ps1 -FromAccessLink "C:\path\copy.accdb"` |
| Back to the local SQL Server on this PC | `Set-SyncSource.ps1 -Local` |
| Export the employee contact columns (approved 2026-12-28) | `"withholdEmployeeContact": false` in `settings.json` |
| Withhold them again | `"withholdEmployeeContact": true` in `settings.json`; the next upload blanks them on the website |
| Export SSN, bank account / routing number and passwords (only when the owner says so) | `"withholdSecrets": false` in `settings.json` |
| Hold them again | `"withholdSecrets": true` in `settings.json`; the next upload blanks them on the website |

`Set-SyncSource.ps1` tests the login with one `SELECT` before it saves anything.

## One run
1. If the `PAUSED` file exists, the run stops.
2. Only one run can happen at a time.
3. It takes a fingerprint of all tables (row count and checksum per table, about 15 s). If it matches the last successful upload, it logs **NOTHING NEW** and exits.
4. If something changed, it exports the tables (about 100 s, 340 MB) and takes the fingerprint again:
   - **No business table changed during the export:** the export is kept. Changes in the presence and activity tables (`volatileTables` in `settings.json`) are accepted.
   - **A business table changed:** only the tables that changed are read again (a few seconds), up to `rereadTries` (3) times, and their files replace the first ones in the export. The log says **SETTLED** when every business table ended up exactly as the server holds it.
   - **A table is still changing after that:** the log says **STILL MOVING**, the export is uploaded as last read, and the next run picks up the rest. A busy office no longer defers a run.
5. It compares the export with the last uploaded one:
   - **Identical:** it logs **NOTHING NEW** and uploads nothing.
   - **A table would lose more than 10% of its rows:** it holds the upload and shows a notification.
   - **`holdIfChangedRowsOver` is set and more rows would change:** it holds the upload.
   - **Run with `-ExpectTables a,b` and any other table differs:** it holds the upload.
6. Otherwise it uploads and waits until the website has loaded the data. A dropped connection is tried again up to `uploadRetries` (3) times per request, after 5, 15 and 30 s. A refusal by the website (wrong key, bad file) is never retried, and the manifest is never sent twice.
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
| Test the busy-office re-read, the upload retries and the task (local SQL and a stand-in website only) | `powershell -ExecutionPolicy Bypass -File dev\Test-SyncReliability.ps1` |
| Run while nobody is signed in (asks for this account's Windows password) | `powershell -ExecutionPolicy Bypass -File Install-SyncTask.ps1 -RunWhenSignedOut` |

## When it runs
- The task starts at logon, then every 30 minutes. It wakes the PC from sleep to run, and a start that was missed runs as soon as it can.
- **By default it only runs while this Windows account is signed in.** A locked screen is fine; a signed-out account or a PC that is off is not. After a restart nothing is uploaded until someone signs in.
- `Install-SyncTask.ps1 -RunWhenSignedOut` removes that limit: the task then also starts 2 minutes after the PC starts, signed in or not. You run it yourself because Windows asks for the account's password; the account needs the right "Log on as a batch job".

## Two lanes (2026-12-30)

- **Core lane** - `Sync-LocalSql.ps1`, `approved-columns.json`: the 86 tables the website's screens read. Every table in every export, every 30 minutes. Unchanged.
- **Extra lane** - `Sync-ExtraTables.ps1`, `extra-columns.json`: the other 212 tables of the office database. Own lock, log (`logs\extra-yyyyMMdd.log`), state (`state-extra.json`), exports folder (`exports-extra`) and result file (`last-result-extra.json`); on the website its own lock, state and transaction. Nothing in this lane can hold up the core lane.
  - First load, by hand after office hours: `Sync-ExtraTables.ps1 -FirstLoad [-StopAt 18:40]` - batches, smallest tables first; the first failure stops the run and the next run continues.
  - Afterwards set `"extraLane": "on"` in `settings.json`: each core run then starts the extra lane as a separate process, which sends only the tables that changed.
  - `Sync-ExtraTables.ps1 -CheckOnly` (add `-FirstLoad` to see the batches) reads the fingerprints and sends nothing.
- The same `PAUSED` file pauses both lanes. SSN, bank account / routing number and passwords stay held by `"withholdSecrets": true` in both.
