# 29. Simplified final setup: staff-PC export uploaded over HTTPS to the website (2026-11-28/29)

Owner's instruction: public HTTPS website for authorized staff with the password; keep the Access exporter but replace
the shared-folder transfer with an authenticated HTTPS upload to Railway; exports at 05:30 and 12:00, synchronization
complete by 06:00 and 12:30; HTTPS, securely managed upload credentials, approved columns only, file validation, access
logging, no public download of exported records; test the complete workflow on the local copy first; keep FastAPI,
React, Railway and the sync agent. No rebuild, no live-server access, no paid resources, no real records sent externally.

## 1. The final shape (three pieces, two of them already there)

| Where | What | State |
|---|---|---|
| **Staff PC** (one, whose Access file links to the live database) | `Export-ApprovedTables.ps1` reads the 33 approved tables through the Access links (unchanged from `27`); `Upload-Export.ps1` sends the file set over HTTPS to the website with the upload key and waits for the result. Task at 05:30 and 12:00. | built, tested locally |
| **Website on Railway** (public HTTPS, password-only entrance) | new upload endpoints under `/api/sync/upload/...`: receive the files into a private folder, validate, load into the website's own PostgreSQL with the same code the office agent uses, delete the files, log every request. | built, tested locally |
| **Office PC** | no longer in the daily path. Its sync agent keeps working as before (direct SQL read or export folder) for rehearsals and as a fallback. | unchanged |

Timing: export about 1 minute, upload about 1 minute (49 MB), loading a few minutes on the website; the first load
(every row) takes longest; later loads send only changed rows. Both runs are complete well before 06:00 and 12:30.

## 2. Security

| Requirement | How it is met |
|---|---|
| HTTPS only | the upload script refuses any address that is not `https://` (plain `http` only for `127.0.0.1`/`localhost` tests); Railway's frontend domain is HTTPS; the backend has no public address, the upload goes through the website's own `/api` proxy over the private network |
| Securely managed upload credential | a second key, `UPLOAD_API_KEY` (48 random characters, different from the agent's `SYNC_API_KEY`; the website refuses to enable uploads if they are equal or shorter than 32). On the staff PC it is typed once, stored with Windows DPAPI in machine scope plus a value derived from the PC name, in a file only that Windows account can read: usable by the scheduled task while nobody is signed in, useless on another PC, never in `settings.txt`, never printed. Wrong keys: 10 from one address in 15 minutes lock that address (429, `Retry-After`). |
| Approved columns only | the exporter selects only `approved-columns.json` (generated from the agent's specification); the website refuses any file set whose columns are not exactly the approved ones (an extra or sensitive column is a 422 refusal of the whole upload) and any table that is not approved |
| File validation | export id and table names must match strict patterns (no paths); each file must be gzip, within size limits (200 MB per file, 1 GB per upload); the manifest's SHA-256 and size must match every stored file; every file must decompress completely; a partial export (subset or row limit) is refused; an export older than 36 h is refused; the manifest's source label must equal the website's `SYNC_EXPECTED_SOURCE` |
| Access logging | table `sync_upload_log` in the website's store: time, address, export id, action (file, manifest, status, ping, auth-failed, process), table, bytes, outcome, detail; never a key, never a row of data. Administrators read it at `GET /api/sync/uploads`; wrong keys are logged as `auth-failed` |
| No public download | uploaded files live in `SYNC_UPLOAD_DIR` (private folder of the backend service, never served by any route; `GET` on a file path answers 405) and are deleted as soon as the load finishes or fails; only a small status record stays |
| Website entrance | unchanged: single access password, lockout, 8-hour sessions, search-only, no writes |

What stays as it is (stated in `27` and `28`): the Access links themselves use the stored write-capable login without
certificate verification between the staff PC and the live server; the utility only reads through them.

## 3. Processing on the website

`uploadsync.process`: `syncagent.run(ExportSource(folder), DirectTarget(engine=website's engine), State)` with the
hash state kept in the private folder (a redeploy loses it, which only costs one full load). After a full load, rows
present in the mirror but absent from the complete export are removed (the export is complete by construction).
Search caches are cleared; the run is recorded in `sync_runs` like an agent run, so the website's "last updated" and
staleness warning work unchanged. The same export offered twice ends as `nothing_new`. Status per upload:
`receiving -> validating -> processing -> done | nothing_new | failed`, polled by the staff script.

## 4. Local test of the complete workflow (this PC, copy of November 13, 2026-11-28 evening)

Website run locally exactly as on Railway: FastAPI as a PostgreSQL mirror (bundled PostgreSQL 16), production shape,
search-only, password-only, upload enabled with a test key; the production build of the React site in front, proxying
`/api`; the staff package built with `New-StaffPackage.ps1` pointed at `http://127.0.0.1:3000` and at this PC's Access
file (whose links go to this PC's copy).

| Step | Result |
|---|---|
| `1-Test-connection.cmd` | Access file found; 10 rows exported locally; `Database behind the links: SERVER=<dev-pc-ip> DATABASE=McLabor; latest assignment time stamp: 2026-11-13T16:50:17` with the "looks like a copy" warning (correct for the copy); `Website reached, upload key accepted (environment: staging; it accepts data labelled 'DEV-PC/McLabor via Access export')` |
| Refusals through the website | wrong key 401, no key 401, plain text instead of gzip 422, unapproved table 422, unknown upload 404, GET on a file path 405 |
| `2-Export-and-upload.cmd`, first attempt | export 33 tables / 1,209,951 rows in 39.6 s; 33 files, 46.6 MB uploaded through the website in 44 s; manifest accepted; **load failed** on `tblCustomer`: a note longer than 255 characters. Cause: the structure export says only "nvarchar" for columns that are `nvarchar(max)` in the office database (50 such columns in `tblCustomer` alone), and the mirror typed them as 255 characters. Fixed the same evening: every mirror text column is unbounded (`syncspec.mirror_metadata`, test `test_mirror_text_columns_are_unbounded`). This would have failed on Railway too; the local test caught it. |
| `2-Export-and-upload.cmd`, after the fix | export 33 tables / 1,209,951 rows in 40.5 s; 33 files, 46.6 MB uploaded through the website in 44 s; manifest accepted; **WEBSITE LOADED: full run, 1,209,951 rows, 633 s** (first load; later loads carry only changed rows). Verification through the website with the staff password: fresh update shown; all 33 mirror tables equal the manifest; dashboard 178,993 employees / 106,828 customers / 15,748 jobs; employee and customer word searches answer with contact columns present; upload log holds file, manifest, process, ping and the earlier wrong-key attempts, never the key; no sensitive column in a record (date of birth and citizenship are empty placeholders, the mirror has no such columns); writes refused (423); the log needs an administrator session (401 without). |
| Unit tests | `tests/test_upload_sync.py` (6: key and lockout, full upload processed and cleaned up, nothing new, refusals, admin-only log) + `tests/test_access_export.py` (10); whole suite passes |

## 5. Deployment (owner's approvals; nothing created yet)

The production variables already carry `UPLOAD_API_KEY`, `SYNC_UPLOAD_DIR=/tmp/mclabor-uploads`,
`SYNC_EXPECTED_SOURCE=LIVE-HOST/McLabor via Access export` and `SYNC_SOURCE_LABEL=the office McLabor system`;
`verify_production_variables.py` and the plan: **ALL PASSED**. Order:

1. approval: `deploy\railway\create-production.ps1 -Execute` (about 12 USD a month); the website is empty and says so until step 3;
2. `New-StaffPackage.ps1 -LiveServer <live-host-ip> -ServerLabel LIVE-HOST -UploadUrl https://<production domain>`; hand the folder and, separately and in person, the upload key to the staff member;
3. on the staff PC: `0-Save-upload-key.cmd`, `1-Test-connection.cmd` (the freshness line must show today's date), `2-Export-and-upload.cmd` (this is the first transfer of real records: approval);
4. administrator check: `GET /api/sync/uploads` and the "last updated" on the site; row counts against the manifest;
5. approval: `3-Schedule-exports.cmd` on the staff PC (05:30 and 12:00). No office-PC task is needed.

## 6. Staff-PC testing instructions (the simplest form)

Hand over the folder `MC Labor - staff PC export` and say: "Double-click 0, type the key I give you. Double-click 1 and
read me the line that starts with 'Database behind the links'. If it names our server and today's date, double-click 2
and wait for WEBSITE LOADED. Do not touch 3 until I say so." Everything else is in `README-for-staff.txt` in the folder.
