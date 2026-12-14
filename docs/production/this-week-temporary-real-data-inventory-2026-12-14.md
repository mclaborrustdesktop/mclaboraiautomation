# Inventory of temporary copies that may hold real office data (2026-12-14) - names and sizes only

NOTHING WAS DELETED. This list is for your decision. None of these paths is inside the Git repository; the repository's `.gitignore` now also blocks Access files, export folders, `*.jsonl.gz`, benchmark results, rollback files and scratch scripts, and a check confirmed that no such file is tracked.
Scratchpad = `C:\Users\COMP-2~1\AppData\Local\Temp\claude\c79ecebb85dd6a27\a6491d1f-db4f-4744-95dd-fe8771892316\scratchpad`.

## A. Real approved-column data from the COMP-27 copy (exports and databases built from them) - recommend secure deletion once you confirm they are not needed
| Path (under the scratchpad unless stated) | MB | What it is |
|---|---|---|
| `exp_r40_full` | 117 | the round-40 real 85-table export (benchmark); NOT uploaded |
| `exp_r40_probe` | small | a 17-row test export |
| `bench_real` | 1,092 | local PostgreSQL loaded with that real export (benchmark) + state files |
| `export85`, `export85b`, `export85c` | 117 each | the 2026-12-10 real exports (the one on the website came from these) |
| `pg_real_1` | 1,184 | the local real-data rehearsal mirror (loaded from the December exports) |
| `pg_rehearsal_1` .. `pg_rehearsal_4` | 74 each | earlier local rehearsal mirrors |
| `pgdata` | 704 | the 2026-11-28 local PostgreSQL with the first real loads |
| `uploads` | 93 | upload staging of 2026-11-28 |
| `ar_export_full` | 47 | the Accounts Receivable snapshot export (customer financial data) |
| `C:\Users\Comp-27-User\AppData\Local\MCLaborExport` | 140 | the export folder of the 2026-12-10 run on this PC (outside the scratchpad) |
## B. Copies of the Access front end (local tables may include office-internal records) - recommend deletion when no longer needed
| Path | MB | Note |
|---|---|---|
| `MLS-links-check-r23.accdb` (the private COM copy used since round 23), `tw-copy`, `r10-copy`, `r16-copy`, `dn-copy`, `dsci-copy`, `vis-copy`, `lookup-copy`, `lookup-copy2/3/4` | about 200 each | copies of the December front end made for design exports; links point to COMP-27 |
| `MLS-desktop-copy-r41.accdb`, `MLS-may-copy-r41.accdb`, `MLS-oct-copy-r41.accdb` | 201 / 429 / 186 | copies made this round to read link definitions (server / database only); no connection to SERVER-1 was made |
| `accdb-inspect` | 1,522 | an earlier inspection area |
## C. Synthetic or design-only (no real data) - harmless
`bench_full` (823), `bench_r39` (107), `pgtest`, `synthetic-source.db`, `tw-export` and the other design exports of forms and queries (no rows), `deploy_*` folders (source code only), the repository's 100 `mclabor_testrun_*.db` files (about 100 MB, demo data), `staff_pkg_live_r41` (scripts and the column list).
## D. Keep (not temporary)
`C:\Users\Comp-27-User\AppData\Local\MCLabor` (635 MB): the DPAPI-protected secret files, state, logs and settings of the sync tools. It contains credentials stores: do not copy or delete it without a deliberate decision.
The three Access files on the Desktop / OneDrive are the office's own and are untouched.

## Recommended secure cleanup (after you confirm)
1. Delete group A and B (about 6.4 GB) with Windows delete followed by `cipher /w:C:\` (overwrites free space) or, if the disk is BitLocker-encrypted, a normal delete is adequate; the repository and the live website are unaffected.
2. Keep one real export only if you want a rollback copy of the website's current data; the website's Railway backups already cover that.
3. Do the cleanup yourself or say "delete group A/B" explicitly: I will not remove anything without that approval.
