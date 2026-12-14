# Live-source synchronization plan (2026-12-14, round 41)

NOTHING WAS CHANGED, ACTIVATED, UPLOADED OR DEPLOYED. No connection to SERVER-1 was opened (only a plain TCP reachability test of port 1433 and a reverse-DNS lookup). No password was requested, read or printed. No export was repeated from the COMP-27 copy (the round-40 export and benchmark are the only ones and were not uploaded).

## 1. What is established about the live source
| Question | Answer | Evidence |
|---|---|---|
| Which machine is the live database? | `SERVER-1` = `10.1.10.32` (reverse DNS answers Server-1; port 1433 reachable from this PC); SQL Server instance `SERVER-1\SQLEXPRESS`, database `McLabor` | `backend/office-hosts.txt`; the backup history of the COMP-27 copy (backups taken on SERVER-1\SQLEXPRESS); the staff package settings of 2026-11-29 (`EXPECT_SERVER=10.1.10.32`, label SERVER-1); two older Access front ends on this PC whose 283 / 277 SQL links show `SERVER=10.1.10.32 DATABASE=McLabor` |
| Which Access files on THIS PC link to SERVER-1? | Older front-end versions only: `OneDrive\Desktop\2026 05-15 MLS 5-40-7.accdb` (May 2026) and `...\New folder 2026 02-16\2025 10-23 MLS 5-32-9.accdb` (Jan 2026) | link definitions read from copies (server, database, driver only) |
| Does the CURRENT front end here (`Desktop\2026 12-05 MLS 5-46-4.accdb`) link to SERVER-1? | No: all 288 SQL links point to `10.1.10.27` (this PC's COMP-27 copy) | same method |
| Could those older SERVER-1 files run the 85-table export? | No: they were linked before newer columns existed; from their cached link structure the May file covers 82 of 85 tables fully (952 of 958 columns: missing tblCustomerForeman.CustomerForemanEmail, tblCustomer.FlagshipCustomerID and SegmentNumber, tblTracking.S2ID / S2IDTimestamp / S2IDUserName); the January file also lacks tblPullDownEmailUsers. The current 5.46.4 file covers all 85 tables / 958 columns (but is linked to COMP-27) | structure only, no server contact |
| Which office PC must run the exporter? | The staff PC (or the PC of the person who works in the current front end, version 5.46.x) whose Access file is linked to `SERVER-1` (10.1.10.32) with all 85 tables. It is NOT identifiable from this PC: no staff PC was accessed and no network discovery was done. Ray or the office administrator must name it | |
| Is a verified connection to live SERVER-1 established? | NO. Not attempted: it needs the staff PC's links (or the shared `mclabor` login, which the owner declined on 2026-11-27) and your authorization | |
| Are all 85 approved tables readable on the live source? | NOT verified (unknown until the staff PC's test runs). The exporter checks every table and stops with a plain `STOPPED:` if one is missing or a column differs | |

Why the earlier loads said COMP-27: the 2026-12-10 package (`Desktop\MC Labor - export package (85 tables, 2026-12-10)`) was deliberately configured with `EXPECT_SERVER=10.1.10.27`, `SERVER_LABEL=COMP-27`, i.e. to export this PC's restored copy; the live pin followed. The 2026-11-29 package (`Desktop\MC Labor - staff PC export`) is the one aimed at SERVER-1, but it is the old 33-table version.
Hostname alone proves nothing: the new rules compare what the SQL Server itself answers (`@@SERVERNAME`), the newest assignment time stamp (must be within 5 days of the export, and not older than the data already loaded) and the counts.

## 2. The new package for the staff PC (prepared, not delivered)
Built in the scratchpad (not the Desktop; existing packages untouched): `staff_pkg_live_r41\` (+ `.zip`), by `tools/access-export/New-StaffPackage.ps1 -LiveServer 10.1.10.32 -ServerLabel SERVER-1 -UploadUrl https://frontend-production-f142ea42.up.railway.app`.
- exporter with the identity probe; `approved-columns.json` = 85 tables / 958 columns (same list as the website's approved schema; restricted columns absent); the uploader exits 3 and prints the reasons when the website rejects an export;
- `1-Setup-and-test.cmd` now prints and saves a VERDICT: the SQL Server's own answer against SERVER-1 (MATCH / DOES NOT MATCH) and the age of the newest assignment (CURRENT / NOT CURRENT). Only a MATCH + CURRENT result may lead to the first export;
- `2-Export-and-upload.cmd` records measured timings in `%LOCALAPPDATA%\MCLaborExport\last-run.json` and `run-history.log` (export seconds, MB, rows, upload + load seconds) - this IS the staff-PC benchmark; on any failure it writes a Desktop file "MC Labor export FAILED - tell the owner.txt", a line in `alerts.log`, optionally an e-mail through a password-less office relay (`ALERT_*` in `settings.txt`), and exits non-zero. A failed run never touches the website's data;
- a negative test passed: a copy of the current front end (linked to COMP-27) is REFUSED by this package ("linked to SERVER=10.1.10.27, not the expected 10.1.10.32. Nothing exported.").

## 3. First live-source sync - the sequence (each step needs the named person)
1. Ray / the office administrator: name the staff PC and confirm its front end is 5.46.x linked to SERVER-1; give permission to run the connection test there (10 rows of one table; read-only; no upload).
2. Staff PC: `1-Setup-and-test.cmd` (the upload key is typed there once). Required result: `VERDICT ... MATCH ... CURRENT`; send the saved result file. If `STOPPED`, it says what differs (a missing table or column is then an item for the office administrator, not for us to change).
3. Ray: authorize the pins (below). Then, in this order: release the code of `5568c6b` (+ this round); run `tools/railway/Set-LiveSourcePins.ps1 -Apply -Authorization "RAY AUTHORIZES SERVER-1 SOURCE PINS"` and redeploy the backend.
4. Staff PC: `2-Export-and-upload.cmd` once, in the evening or early morning. Expected on the website: pre-flight, then either WEBSITE LOADED (counts equal) or WEBSITE REJECTED with reasons (the last good data stays). The first live load is mostly changes against the 2026-12-06 data, not a full load. Time it (`last-run.json`).
5. Compare a few counts and one customer's assignments with Access, then Ray decides on `3-Schedule-exports.cmd`.

## 4. The two Railway variables (prepared, NOT changed)
`tools/railway/Set-LiveSourcePins.ps1` (dry run by default; refuses without the exact phrase; saves the previous values for rollback):
| Variable | Now | To become |
|---|---|---|
| `SYNC_EXPECTED_SOURCE` | `COMP-27/McLabor via Access export` | `SERVER-1/McLabor via Access export` |
| `SYNC_EXPECTED_SERVER` | not set | `SERVER-1` |
The ingest has the designed re-pointing rule (the same database continued): rows that changed since the snapshot are updated and rows gone since are deleted, guarded by the 10 % rules.

## 5. Schedule (05:30 and 12:00), based on what could be measured
- Measured on this PC against its own local copy: export 125 s for the 85 tables (123 MB); website-side staged check 24 s; "nothing changed" load 72 s; first full load 30.5 min (not needed again: the mirror is already loaded).
- NOT measured: the same export over the LAN from SERVER-1, and the 123 MB HTTPS upload from the staff PC (the first manual run records both).
- Plan: export starts 05:30 / 12:00, expect the website to be current by about 05:40 / 12:10; the task limit stays 90 minutes, one retry after 10 minutes.
- Monitoring: the website banner (amber after 14 h, red after 28 h) and the status page; the staff PC's failure file / log / optional e-mail; the upload log (administrators) shows `rejected` and `override` entries.
- The schedule is registered only by `3-Schedule-exports.cmd`, which asks for YES, after Ray says so.

## 6. Safety already verified (commit 5568c6b, local)
Pre-flight validation, one-transaction staged load, post-load count reconciliation, rollback that leaves the last known good mirror untouched (tested on PostgreSQL 16 with a second connection: users never see partial data), never-overridable duplicate keys / integrity violations, traceable overrides (id + who + reason, logged).
