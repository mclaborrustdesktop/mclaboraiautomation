# Local SQL to website (automatic upload)

Keeps the website's mirror equal to the local SQL Server on this PC (`COMP-27\SQLEXPRESS`, database `McLabor`).

- **Reads:** only from that local instance, with the Windows login and read-only SELECT statements. Any other server, including SERVER-1, is refused. It never uses the Access file.
- **Uploads:** the same file set as the Dec 10 load: the 85 approved tables, approved columns only, with a manifest and SHA-256 checksums. It uses the same upload key and the same endpoint.
- **Website safeguards:** the website validates the files and runs pre-flight gates. It loads in one transaction, caps deletions at 10%, rolls back on a count mismatch, and reports "nothing new".

## One run
1. If the `PAUSED` file exists, the run stops.
2. Only one run can happen at a time (a mutex, plus the task's IgnoreNew setting).
3. It takes a fingerprint of the approved tables (row count and checksum, about 5 s). If the fingerprint matches the last successful upload, it logs **NOTHING NEW** and exits.
4. If something changed, it exports the tables (about 40 s). It checks that the data didn't change during the export, then compares the result with the last uploaded export:
   - **Identical:** it logs **NOTHING NEW** and uploads nothing.
   - **A table would lose more than 10% of its rows:** it holds the upload and shows a notification.
   - **`holdIfChangedRowsOver` is set and more rows would change:** it holds the upload.
   - **Run with `-ExpectTables a,b` and any other table differs** (or there is no earlier export to compare with): it holds the upload.
5. Otherwise it uploads and waits until the website has loaded the data.
6. **If the website rejects the export** (for example, the newest record is older than the data the website already holds): it notifies you once and waits until the local data changes. Run it with `-Resend` after the owner has authorized that exact export on the website.
7. **Any other failure:** it logs the error and shows a Windows notification. The next run tries again.

## Files
Everything lives in `%LOCALAPPDATA%\MCLaborSync`:

| What | Where |
|---|---|
| Job files the task runs | `app\` |
| Log, one file per day, 60 days kept | `logs\sync-yyyyMMdd.log` |
| Last outcome | `last-result.json` |
| What the website holds | `state.json` |
| Newest exports and the one the website holds | `exports\` |
| Website address, key file, limits | `settings.json` |

The upload key is in `%LOCALAPPDATA%\MCLabor\upload-key.bin`. It is DPAPI-encrypted, readable by this Windows account only, and never stored in the repository.

## Commands
| What | How |
|---|---|
| Install or update the task | `powershell -ExecutionPolicy Bypass -File Install-SyncTask.ps1` |
| Run once by hand | `%LOCALAPPDATA%\MCLaborSync\app\Run-SyncNow.cmd`, or `Start-ScheduledTask -TaskName "MC Labor - local SQL to website"` |
| Pause (nothing is uploaded) | `...\app\Pause-Sync.ps1`, or `Disable-ScheduledTask -TaskName "MC Labor - local SQL to website"` |
| Resume | `...\app\Resume-Sync.ps1`, or `Enable-ScheduledTask -TaskName "MC Labor - local SQL to website"` |
| Status | `...\app\Show-SyncStatus.ps1` |
| Turn off for good | `...\app\Uninstall-SyncTask.ps1` |

The task runs at logon, then every 2 hours while this account is signed in. It does not run while nobody is signed in, because the Windows login is what reads the local SQL Server.
