# Can Computer 27 (COMP-27) run the live SQL-to-Railway synchronization? (2026-12-14, round 42)

NO LOGIN TO SERVER-1 WAS ATTEMPTED. Nothing was changed: no Access file, link, credential or SQL permission; nothing uploaded, deployed or scheduled. Only COMP-27's own configuration, file names and the local COMP-27 database were inspected, plus a plain TCP test of `10.1.10.32:1433` (reachable; reverse DNS = Server-1). Reachability is not authorization.

## 1. What COMP-27 already has (names only; no secret was read or printed)
| Item | Finding |
|---|---|
| ODBC data sources (user / system / 32-bit) | only the Microsoft Office defaults (dBASE, Excel, MS Access). No data source for SQL Server, none for SERVER-1 |
| Stored Windows credentials | none for SERVER-1 or any SQL Server (entries are Microsoft account, GitHub, another PC's remote desktop) |
| Protected secrets of the MC Labor tools (`%LOCALAPPDATA%\MCLabor`, DPAPI) | the website's sync key and upload key (for Railway); `staging-mclabor_web_read` = the read-only login of the COMP-27 COPY. NOTHING for SERVER-1 |
| Access front end currently in use (`Desktop\2026 12-05 MLS 5-46-4.accdb`) | all 288 SQL links point to `10.1.10.27` = COMP-27's own copy; covers all 85 approved tables / 958 columns |
| Older front ends (`2026 05-15 MLS 5-40-7.accdb`, `2025 10-23 MLS 5-32-9.accdb`) | their 283 / 277 SQL links point to `10.1.10.32` = SERVER-1, database McLabor, with a SQL login stored inside the file (the shared `mclabor` login; its password was never read). They lack newer columns (6 of the 958 are not in their link structure; the January one also lacks a table) |
| Dedicated read-only login on SERVER-1 (`mclabor_web_read`) | NEVER CREATED there. The November verification reports that say "READ-ONLY LOGIN VERIFIED" were run against COMP-27\SQLEXPRESS (the copy), not SERVER-1. The client one-time setup package on the Desktop has an EMPTY `results` folder: it was never run on SERVER-1 |
| Windows-integrated access to SERVER-1 | not tested; there is no evidence that this Windows account has a login there |

## 2. The shared login is a security finding
Probe of the COMP-27 copy through its Access links (`tools/access-export/Probe-LiveSource.ps1`, new): the login `mclabor` that those links use is **sysadmin, db_owner and db_datawriter** on COMP-27\SQLEXPRESS (the same login the SERVER-1 links of the older front ends use). An export through it would run with full control of the database, and it can read the 17 restricted columns. The owner declined using it for automation on 2026-11-27 (`20-access-link-findings.md`). I therefore did NOT run the probe against SERVER-1: that would have been the automated use of exactly that login.

## 3. Can COMP-27 read current data from SERVER-1 today?
Not established, and not something to assume: the only existing path to SERVER-1 on COMP-27 is the stored shared login inside the older front-end files. Using it, or relinking the current front end to SERVER-1, is excluded by your instructions and by the owner's decision, so the answer to "can it read live data" is: **not without one of the two decisions below**.

## 4. What is missing, and who must act
| Option | What it needs | Who |
|---|---|---|
| A (quick, uses the existing stored login, NOT recommended) | Ray authorizes, in writing, running `Probe-LiveSource.ps1` on a COPY of the May 2026 front end (SELECT-only: server identity, the login's rights, the newest assignment, five counts, and `SELECT <approved columns> ... WHERE 1=0` for the 85 tables, no row read; the front end itself is not touched). It would also record that the login is sysadmin on SERVER-1 if it is. Then the 85 tables still could not be exported from COMP-27 without a front end that has all columns, i.e. relinking or a new Access file with the stored login | Ray (authorization) |
| B (recommended) | The administrator of SERVER-1 runs the prepared one-time setup (`Desktop\MC Labor - one-time server setup\RUN-ME.cmd`, about ten minutes; creates the read-only login `mclabor_web_read` and installs a verified certificate), and returns the `results` folder. Then COMP-27 stores that login's password with `tools\sync\store-sync-secrets.ps1` (hidden prompt, DPAPI) and runs the new direct exporter | the office administrator of SERVER-1; Ray to request it |
With option B no Access front end and no shared login is involved at all: `python -m app.sqlexport` (new, tested) reads the 85 approved tables / 958 columns directly through the read-only login, with the agent's SELECT-only guard and server identity check, and writes the same export folder as the Access exporter, now including `server_reported` (what SERVER-1 itself answers), the newest assignment time stamp, per-table counts, duplicate counts and SHA-256. `Upload-Export.ps1` then sends it over HTTPS and the staging gates (pre-flight, one-transaction load, count reconciliation, rollback) decide. Tested end to end on synthetic data: export, upload, staged load, counts equal.
Limits of the direct exporter: it cannot compute the one office summary that needs an Access query (the Health Ins alarm count), so that label keeps its last value until the Access exporter or another source supplies it; the Railway pin label is whatever `--label` announces (default `SERVER-1/McLabor via SQL export`; the pin script takes `-Source`).

## 5. Can COMP-27 alone support the complete live synchronization?
Technically yes, after option B: it has Access, the Python tools, the Railway upload key and the sync tools; it is the machine where all tests ran. Today, no: it has no authorized, least-privilege path to SERVER-1 (needs the administrator's one-time setup, or Ray's explicit decision to use the shared login). The sequence after B: (1) administrator setup and results; (2) store the login; (3) read-only dry run: server identity must answer SERVER-1, newest assignment within days, counts plausible, all 85 tables readable; (4) pins applied after Ray's authorization; (5) first export + upload timed; (6) schedule only when Ray says so. Until then the website keeps the 2026-12-06 copy and says so in its banner.
