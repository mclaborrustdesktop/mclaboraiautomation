# Which database does the website's data come from? Source verification (2026-12-14)

NOTHING WAS CHANGED: no connection string, no Railway variable, no SQL permission, no setting, no scheduled task. Passwords were never read, printed or recorded.
Evidence below is: the link definitions of the PRIVATE COPY of the office Access file on this PC (server / database only), the SQL Server's own metadata and AGGREGATES on this PC (counts, newest dates; no row of any table), and the website's own sync history (administrator view).

## 1. The Access links on this PC
| Links | Server | Database | Notes |
|---|---|---|---|
| 288 SQL Server tables | `10.1.10.27` | `McLabor` | SQL Server Native Client 11.0, a stored SQL login (user and password exist; neither was read) |
| 3 QuickBooks tables | QODBC / DSN "QuickBooks Data" | - | not part of the export |
| 769 tables | none (local Access tables) | - | |

`10.1.10.27` is THIS PC: the reverse lookup answers `Comp-27`, and the SQL Server instance behind it is `COMP-27\SQLEXPRESS`. So the Access file on this PC does NOT point at the live office server; it points at a restored copy on this PC.

## 2. Identity of that database (SQL Server's own answer)
| Fact | Value |
|---|---|
| `@@SERVERNAME` | `COMP-27\SQLEXPRESS` (the export utility, updated this round, now asks the server this question over the link and records the answer in the manifest) |
| McLabor database created | 2026-11-13 18:46 |
| Restore history of McLabor | 2026-11-13 18:46 from a backup taken on `SERVER-1\SQLEXPRESS` at 2026-11-13 17:00; 2026-11-28 10:21 from the same Nov 13 backup; **2026-12-06 11:52 from a backup taken on `SERVER-1\SQLEXPRESS` at 2026-12-06 11:00** |
| Newest assignment time stamp (tblTracking) | 2026-12-04 16:43 |
| Newest week ending (tblTracking) | 2026-12-11 |
| Rows | tblTracking 192,911; tblEmployee 179,208; tblCustomer 107,881; tblProject 15,806; tblCustomerWeeks 64,406 |

So the copy is a restore of the live server's (`SERVER-1\SQLEXPRESS`) database as it was on **2026-12-06 11:00**. Today it is 8 days behind the live server.

## 3. The November 13 versus December inconsistency - resolved
- "November 13" is the date the local database was FIRST created, from a SERVER-1 backup taken on 2026-11-13 (it is also the "as of" date of the Accounts Receivable snapshot and of the old 33-table load on 2026-11-29).
- The website's December data (loaded 2026-12-10 19:25-19:57 UTC, 85 tables, 2,503,586 rows) came from the 2026-12-06 re-restore of that same local database. Proof: every count in the website's mirror equals this database (tblTracking 192,911; tblEmployee 179,208; tblCustomer 107,881; tblProject 15,806; tblCustomerWeeks 64,406), and a fresh export made from it today holds exactly 2,503,586 rows, the same as the website's last load. Nothing in the mirror is from November.
- The website's source label "COMP-27/McLabor via Access export" is not a decision that the local copy is the source; it is what the export utility wrote: the name found by looking up the IP address in the links (10.1.10.27 = COMP-27). The pin on Railway (`SYNC_EXPECTED_SOURCE`) was then set to match it.
- Conclusion: the mirror is genuinely December data, but it is a COPY of the live database as of 2026-12-06 11:00, not the live database. A twice-daily schedule on THIS PC's links would only repeat that copy.

## 4. What the live (authorized, current) source would be
- The live database is `SERVER-1\SQLEXPRESS` (the machine that took the backups). It was not accessed, and its IP address and the staff PC whose Access links point to it are not known from here.
- Two ways to a current mirror (decision for you / the office): (a) a staff PC whose Access file links to SERVER-1 runs the exporter with `-ExpectServer <SERVER-1's address>`; or (b) the office restores the newest SERVER-1 backup onto this PC before each export (the data is then as old as the backup).
- The export utility's manifest now carries `server_reported` (the SQL Server's own answer). With `SYNC_EXPECTED_SERVER=SERVER-1` the website rejects an export whose SQL Server does not answer as SERVER-1, so this PC's copy can never again be announced as the live source (see `this-week-twice-daily-sync-approval-package.md`).
- NOT changed: `SYNC_EXPECTED_SOURCE` stays `COMP-27/McLabor via Access export` until the correct source is verified and authorized.

## 5. Benchmark with the REAL 85-table export (2026-12-14, this PC; counts and times only, no value of any row was read)
The unchanged read-only exporter (`tools/access-export/Export-ApprovedTables.ps1`) was run against this PC's Access links (the local COMP-27 copy) into the scratchpad, then the staged load ran into a LOCAL PostgreSQL 16 (`tools/sync/benchmark_real_export.py`). Nothing was sent to Railway.

| Step | Result |
|---|---|
| Export through the Access links (85 tables, approved columns only) | 125.1 s; 2,503,586 rows; 122.7 MB; 0 duplicate keys; manifest: server_reported `COMP-27\SQLEXPRESS`, database `McLabor`, newest record 2026-12-04 16:43 |
| Pre-flight (rows, keys, duplicates, source, age, deletions) | 23.6 s. It FLAGGED the export: "the newest record is 10.1 days older than the export itself (limit 5 days): this looks like an outdated copy" - a soft refusal, which is exactly what should happen for this source today |
| First (full) load into an empty mirror, one transaction | 1,828 s (30.5 min), 2,503,586 rows, count reconciliation 0.4 s, no problems |
| The same export again (the "nothing changed" daily case) | 95.7 s in total (23.7 s pre-flight, 71.7 s load); 0 rows rewritten, 2,503,586 unchanged |
| Memory of the loading process | peak 289 MB for the first load, 312 MB for the second |

Not measured: the HTTPS upload (122.7 MB must travel from the staff PC to Railway: about 50 s at 20 Mbit/s, about 3.3 min at 5 Mbit/s; the real figure needs the staff PC's connection and an authorized upload), the load on Railway's PostgreSQL (a different machine; the website's mirror already holds this same dataset, so its next load would be the "nothing changed / few changes" kind), and any export from the staff PC / the live server.
Reading for planning: export 2 min + upload a few minutes + about 2 min staged check and load per cycle for a day's changes; the 05:30 / 12:00 schedule has ample room (task limit 90 minutes). The schedule stays OFF until the source is verified and the first authorized run has been timed.
