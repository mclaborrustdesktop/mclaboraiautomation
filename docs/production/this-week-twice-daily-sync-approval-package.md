# Twice-daily office export and Railway synchronization - approval package (2026-12-14)

STATUS: PREPARED, NOT ACTIVATED. No scheduled task exists on any PC, nothing was uploaded, no new sync job runs, production write-back is OFF, no SQL permission
was changed. The website still shows the copy loaded by hand on 2026-12-10 19:57 UTC (its banner says so and turns amber / red as it ages).

## 1. What is proposed
| Step | Where | When (office local time) | What it does |
|---|---|---|---|
| 1. Export | a staff PC whose Microsoft Access file already links to the live McLabor database (`tools/access-export/Export-ApprovedTables.ps1`) | 05:30 and 12:00 daily | reads, through the Access links and read-only, only the 85 approved tables / 958 approved columns (`approved-columns.json`, same list as `tools/prod-check/required_schema.json`), writes `export-<stamp>\manifest.json` + one gzip file per table, then `latest.txt` |
| 2. Upload | the same PC (`Upload-Export.ps1 -Wait`, key `X-Upload-Key` stored with DPAPI) | right after the export | sends the export over HTTPS to the website's `/api/sync/upload/...`, waits for the result and returns an exit code |
| 3. Load | Railway backend (`uploadsync.process`) | within minutes | validates, loads into the PostgreSQL mirror with upserts and guarded deletions, then reconciles counts |
The website is refreshed by about 06:00 and 12:30. The data flows one way (office -> mirror). The office SQL Server and the Access files are never written; the website never connects to the office.

Cost / load: the earlier 33-table export took about 40 s and 49 MB (1.2 million rows). The 85-table export is larger and has NOT been timed on a staff PC yet (the 2026-12-10 copy was loaded by hand); the first load is full, later loads send only changed rows.

## 2. What it does NOT change
Production write-back stays OFF (the site remains search-only, writes answer 423). No SQL login, grant or permission changes: the export uses the connections already stored in the staff PC's Access file (the utility never reads, prints or stores those credentials and only checks `SERVER=` / `DATABASE=`).
Nothing outside the 85 approved tables / 958 columns can be exported or loaded. FaceMeetingNotes, EmOSHANotes, EmAddress, EmDOB, health, identity, bank and other restricted columns are not in the list (the loader refuses any column set that is not exactly the approved one).

## 3. Data-integrity checks that already exist (each refuses or flags; tests in `test_sync*.py`, `test_upload_sync.py`)
| Check | Where | Result when it fails |
|---|---|---|
| The export comes from the expected server and database | export utility (`-ExpectServer`, `-ExpectDatabase`), website pins `SYNC_EXPECTED_SOURCE` | export stops / upload refused |
| Table list and column sets equal the approved spec (spec hash); sensitive-name pattern check | export, loader | missing table, extra or sensitive column: refused |
| SHA-256 of every table file against the manifest | upload validation | upload refused, nothing loaded |
| Partial exports (table subset or row limit) | loader | refused |
| Export older than 36 h (`SYNC_EXPORT_MAX_AGE_HOURS`) | loader | refused: old data is never shown as fresh |
| Duplicate keys in an export | loader | first row wins, counted in the manifest |
| Deletion guard: a table that is empty or shrank by more than 10 % and 100 rows | agent side | deletions skipped, run ends with a warning |
| Cloud delete budget: at most 10 % of the mirror (minimum 500 rows) per run | cloud side | batch refused (409), mirror left as it was |
| Wrong / missing upload key; repeated wrong keys | upload API | 401 and a lock-out per address, all logged in the upload log |
| Same export again | loader | "nothing new", the last-updated time stays honest |
| **NEW (prepared in this round): post-load count reconciliation** - every table's source count against the mirror's count | `uploadsync.reconcile_counts` | a difference is written as `INTEGRITY: ...` into the load's warnings, the upload status (`integrity_problems`) and the upload log. The load is not undone; the warning is visible to administrators. Tested (25 sync tests pass). Needs the next release to run live |

## 4. Failure detection - what you would see
| Failure | Detected by | Visible as |
|---|---|---|
| Staff PC off / task not run / export fails | no new export; the website's banner | banner turns amber after 14 h and red after 28 h (`SYNC_STALE_HOURS`); the status page keeps the last successful time |
| Task fails once | Task Scheduler setting | retried once after 10 minutes, 90-minute limit, one instance at a time |
| Upload refused or fails | `Upload-Export.ps1` exit code and message (STOPPED: ...), upload log on the website (administrators) | task result in Task Scheduler; the website keeps the previous copy |
| Load fails half-way | run log (`sync_runs`), status `failed`; a run that never finishes is marked abandoned by the next one | status page; the mirror is consistent because batches are acknowledged one by one |
| Counts do not match after a load | new reconciliation | warning on the status / upload log |
| Mass deletion | guards above | skipped or 409 and a warning |
| Wrong source (another database) | pinned source | refused |

Gaps that remain (decision for you): there is no push notification. The staleness banner and the upload log are the alarms. An optional e-mail / Teams alert on "no successful load in 14 hours" can be added (a small check that calls the website's status and the office's mail), but it is not built and would be a separate approval.

## 5. Activation steps (only after you approve; none was done)
1. Release the code that contains the count reconciliation (this round's backend change) - a normal approved release.
2. On the staff PC: the existing package (`New-StaffPackage.ps1` output): `0-Save-upload-key.cmd` (type the upload key once), `1-Test-connection.cmd` (read-only ping), one manual export + upload and comparison of counts with the Access links.
3. Compare Tracking, Customers, Employees counts and one customer's assignments against Access for the loaded week.
4. `3-Schedule-exports.cmd` registers the task "MC Labor export for the website" at 05:30 and 12:00 (limited rights, runs while nobody is signed in, the PC must be on).
5. Watch two cycles (banner, status page, upload log); rollback = remove the task (`Register-ExportTask.ps1 -Remove`); the website keeps the last copy.

## 6. Open points for your decision
- Which staff PC runs it (it must be on at 05:30 and 12:00) and whether its Access links point at the live server.
- Whether the e-mail / Teams alert on stale data is wanted.
- The 85-table export has not yet been run against the live server from a staff PC (the 2026-12-10 copy was loaded by hand); the first run is the test in step 2-3.
