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

---
## Update 2026-12-14 (round 39): staging and validation, source authority, benchmark

STILL NOT ACTIVATED. The following was built and tested locally (backend `app/syncstage.py`, `app/uploadsync.py`; 42 sync tests pass); it runs live only after an approved release.

### A. Staging and validation: an invalid export cannot replace the active mirror
1. **Pre-flight (nothing is written).** The uploaded export is read as a staged dataset and judged before any change to the mirror:

| Check | Refuses when | Can an administrator accept it? |
|---|---|---|
| Completeness / row counts | a table file is missing, a file holds a different number of rows than the manifest announces, the manifest's row total does not add up | never |
| Checksum, size, column set, approved tables only | (already existed) | never |
| Source identity | the announced server (`SYNC_EXPECTED_SERVER`) or source label (`SYNC_EXPECTED_SOURCE`) is not the pinned one | never |
| Duplicate records | duplicate keys in any table except the known one (`SYNC_ALLOWED_DUPLICATE_TABLES`, default tblEmployeeB) | only that exact export, by naming its id in `SYNC_ACCEPT_EXPORT_ID` |
| Outdated copy | no "latest activity" time stamp, or the newest record is more than 120 h (`SYNC_MAX_DATA_AGE_HOURS`) older than the export (a snapshot exported today is still a snapshot), or older than the data already on the website (no going back in time) | same |
| Unexpected deletions | a table is EMPTY while the website holds rows, or drops by more than 10 % and 100 rows (`SYNC_MAX_SHRINK_PCT`, `SYNC_MAX_SHRINK_ROWS`) against the mirror | same |

A refused upload ends as state `rejected` with every reason listed; the uploader prints them and exits 3; the upload log records it; the mirror and the banner's last-success time are untouched.

2. **Transactional load.** The load runs inside ONE database transaction. PostgreSQL readers keep seeing the old data until it commits, so the new dataset becomes active in one step or not at all.
3. **Post-load validation before the commit.** Every approved table must be present and equal in count to the export (missing tables, row-count mismatches), and no deletion may have been held back as implausible. Any failure = rollback: the mirror is exactly as before, the agent's remembered state is discarded with it, and the run records that the load wrote as "success" are turned into "failed" so the banner cannot show fresh data.
4. Tests (`test_upload_sync.py`): row-count mismatch, emptied and shrunk tables, duplicates (rejected, then accepted for one named export), an outdated snapshot, going back in time, a wrong server, a forced post-load failure that leaves the mirror empty and the state unchanged, and a normal commit.

### B. Is the export source the authorized CURRENT office database? NOT YET: this is the first blocker
- The live website's pin today is `SYNC_EXPECTED_SOURCE = COMP-27/McLabor via Access export`. COMP-27 is this office PC's restored COPY of the McLabor database (the November 13 snapshot), not the live server. The data on the site (2026-12-10) came from that source.
- So today the website would accept (and a schedule would repeat) a copy of an outdated snapshot. With the new gates an old snapshot is also refused by its age, but the PIN itself must change.
- Needed from you / the office (none of it was changed): (1) the live SQL Server's identity (the name the staff PC's Access links use in `SERVER=`, and the utility's `-ExpectServer`), (2) set on Railway `SYNC_EXPECTED_SOURCE=<live server name>/McLabor via Access export` and `SYNC_EXPECTED_SERVER=<live server name>`, (3) the staff PC whose Access file links to that server runs the first export by hand; the manifest's `server_name` and `latest_activity` prove which database it read.
- The exporter already stops when the links point to a different `SERVER=` than `-ExpectServer`, and warns when the newest record is more than 7 days old; the website now enforces the age rule itself.

### C. Benchmark (synthetic data, 85 tables, 866,523 rows, local PostgreSQL 16 on this Windows PC; `tools/sync/benchmark_staged_load.py`)
| Step | Result |
|---|---|
| Export files (equivalent to the staff PC writing them) | 60.6 s, 49.6 MB |
| Pre-flight on the staged export | 3.7 s |
| First (full) load in one transaction | 1,358 s = 22.6 min; 866,523 rows |
| Count reconciliation | 0.2 s |
| Daily load, 1 % of tracking / employee rows changed (1,790 rows) | 52.6 s total (3.6 s pre-flight, 48.9 s load, 0.1 s reconcile) |
| Memory of the benchmark process | peak about 956 MB, reached while generating and writing the export; the load itself added no higher peak |

Not measured: the real export on a staff PC (needs the live source through Access; the 33-table export took 39.6 s / 49 MB on 2026-11-28), the upload over the internet, the first load on Railway's PostgreSQL (a different machine from this PC), and memory on the Railway backend while it loads (the load runs in the web process; the first full load is the heavy case: schedule it outside office hours). The mirror already holds the 2026-12-10 copy, so normal runs are the daily kind.

### D. Activation order (revised, nothing done)
1. Release (backend with the staging gates). 2. Set `SYNC_EXPECTED_SOURCE` / `SYNC_EXPECTED_SERVER` to the live server (decision above). 3. One manual export + upload from the staff PC: it must either load (counts match Access) or be rejected with readable reasons. 4. Time that first run. 5. Only then `3-Schedule-exports.cmd`.

---
## Update 2026-12-14 (round 40): overrides tightened, server identity proof, atomic visibility on PostgreSQL

STILL NOT ACTIVATED; nothing deployed. See also `this-week-sync-source-verification-2026-12-14.md` (the current source is a December 6 COPY on COMP-27, not the live server).

### Review of the validation overrides (replaces the round 39 rules)
| Rule | Now |
|---|---|
| Primary-key duplicates in any table except the known one (tblEmployeeB) | HARD refusal. Never overridable, not even with a complete authorization. Duplicates are counted from the files themselves, not trusted from the manifest |
| Manifest says one thing, the files another (duplicate count, row count, row total) | HARD refusal |
| Duplicates in tblEmployeeB (a known quirk of the office data) | allowed only up to 1 % of the table (`SYNC_MAX_DUPLICATE_PCT`); the FIRST row of each key is loaded, and every load records a visible `NOTE:` with the count and example keys in the status, the load warnings and the upload log: never silent |
| A row that cannot be read or has no valid integer primary key | HARD refusal (integrity violation) |
| Wrong server / source label; the SQL Server does not answer as the pinned server; an export without the SQL Server's own answer once a server is pinned | HARD refusal |
| Missing table, incomplete file, checksum / size / column-set differences, post-load count mismatch | HARD refusal (the load is rolled back) |
| Soft rules: unexpected deletions (empty or shrunk table), outdated copy (no / old "latest activity", going back in time) | refused; may be accepted for ONE named export only with a COMPLETE recorded authorization: `SYNC_ACCEPT_EXPORT_ID`, `SYNC_ACCEPT_BY` (who) and `SYNC_ACCEPT_REASON` (why, at least 20 characters). Any of the three missing = not accepted. The acceptance is written to the upload log (action `override`: who, why, every problem accepted) and to the load's warnings (`ACCEPTED by ...`); a different export is not covered |
How an authorized exception is loaded: a rejected export can be resent unchanged (same export id) after the three variables are set on Railway (a production setting: separate authorization each time); the staff PC's uploader prints the refusal reasons and exits 3.
Foreign keys: the mirror deliberately has none (the office data contains orphan references that Access never enforced), so orphan references are not treated as errors; primary keys are.

### The export now proves WHICH SQL Server it read
`Export-ApprovedTables.ps1` asks the server behind the links `SELECT @@SERVERNAME, DB_NAME()` over the link's own connection (credentials stay inside it) and stores the answer as `server_reported` / `database_reported` in the manifest, next to the link's `SERVER=` text. Tested on this PC: the answer was `COMP-27\SQLEXPRESS` / `McLabor` and the utility warned that the newest record (2026-12-04) is more than 7 days old.

### Last known good mirror, and no partial data for users - verified on PostgreSQL 16
`tests/test_staged_load_postgres.py` loads through the real upload path into PostgreSQL with a second, independent connection playing "a user": while the new export has been fully applied inside the loader's transaction, the user still reads the OLD rows and counts; after the commit every changed value is the new one; for a load that fails validation after being fully applied the user's view and the table counts are exactly the previous dataset (a value that only the failed load contained is nowhere in the table), and no run is left marked "success".
