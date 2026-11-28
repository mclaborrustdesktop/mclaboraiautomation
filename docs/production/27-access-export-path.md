# 27. Current records through Microsoft Access: the staff-PC export path (2026-11-28)

Owner's instruction: find and implement the simplest alternative that brings **updated** MC Labor SQL records to the
existing AI Automation **through Microsoft Access**, twice daily (06:00 and 12:30), keeping Railway, FastAPI, React and the
existing sync agent; no access to or change on the live server; no administrator passwords; no rebuild; reuse the
existing authorized Access connection without extracting stored credentials or bypassing authentication.

## Result: READY FOR STAFF PC TEST

Built and tested end to end on the office PC against the November 13 copy (the office PC's own Access file links to
that copy). It has not run against current production data, because no PC available to us has an Access file whose
links point at the live database: that is the one thing a production-connected staff PC provides (section 5).

## 1. Why Access, and what it rides on

Microsoft Access on the staff PCs is the one reader of the live McLabor database that exists in the office today: its
linked tables already connect, and that is how staff work every day. The export utility reads **through those links**
and lets Access/ODBC connect exactly as it does for the staff. The utility never reads, prints or stores the credentials
inside the links; from each link it extracts only `SERVER=` and `DATABASE=` and refuses any table linked elsewhere.

To be stated plainly: underneath, this is the connection Access itself holds, the stored `mclabor` login over the SQL
Server Native Client without certificate verification. The owner asked for this route explicitly on 2026-11-28; the
utility only reads through it. The read-only login and the verified certificate of the direct path remain preferable
whenever the live server's owner provides them (`21`).

## 2. What was built (all reused: agent, website, Railway unchanged)

| Piece | File | Notes |
|---|---|---|
| Export utility (staff PC) | `tools/access-export/Export-ApprovedTables.ps1` | PowerShell 5.1 + the Access Database Engine already installed with Access (32/64-bit detected, re-launches itself); opens the Access file read-only and shared; `SELECT` of the approved columns per table; writes `tables/<table>.jsonl.gz` + `manifest.json` (origin, counts, SHA-256) + `latest.txt`; keeps the last 3 exports; refuses a local (non-linked) table, a link to another server or database, or a link missing an approved column |
| Approved columns for the utility | `tools/access-export/approved-columns.json` (`build_spec.py`) | generated from `backend/app/syncspec.py`: 33 tables, 288 columns, key per table; a test keeps it identical to the agent's list |
| Agent source | `backend/app/syncagent.py` `ExportSource`, `--source-export`, `--max-export-age-hours` | refuses another format, a partial export, a missing approved table, a column set other than the approved one (extra or sensitive columns can never enter), a checksum mismatch, an export older than 36 h; duplicate keys never duplicate rows; the same export offered twice ends as **NOTHING NEW** (exit 3) without touching the website's last-updated time |
| Runner / schedule (office PC) | `tools/sync/run-sync.ps1` (`SYNC_EXPORT_DIR`, `SYNC_EXPORT_MAX_AGE_HOURS`), `tools/sync/sync.export.env.example`, existing `register-sync-task.ps1` 06:00 / 12:30 | no database password needed on the office PC in this mode; only the website's sync key |
| Schedule (staff PC) | `tools/access-export/Register-ExportTask.ps1` | 05:30 and 12:00, limited rights, current user, runs when not logged on |
| Website source pin | `SYNC_EXPECTED_SOURCE` accepts `LIVE-HOST/McLabor via Access export` (`verify_production_variables.py`) | the website still refuses any other source |
| Tests | `backend/tests/test_access_export.py` (10) | full load, nothing-new then incremental (1 changed, 1 removed), duplicates, refusals, exit code 3; whole suite passes |

## 3. Local test on the November 13 copy (2026-11-28)

The office PC's Access file `2026 11-06 MLS 5-44-0.accdb` links 284 tables to `<dev-pc-ip>/McLabor`, i.e. this PC's
restored copy, through the SQL Server Native Client 11.0; all 33 approved tables are among them.

| Step | Result |
|---|---|
| Export through the links | 33 tables, **1,209,951 rows in 39.6 s**, 48.8 MB compressed, 288 columns, 0 duplicate keys, no sensitive column name present; label `DEV-PC/McLabor via Access export` |
| Agent, export -> fresh local mirror | full run, 33 tables, 1,209,951 upserted, 0 warnings, 520 s (1,235 batches) |
| Agent again, same export | `NOTHING NEW ... exit 3` |
| Row counts, export mirror vs SQL Server | 1,209,951 = 1,209,951, every table equal |
| Content, export mirror vs the mirror the agent filled directly from SQL Server (row by row, all 288 columns) | **33 of 33 tables identical** (the SQL-fed mirror refreshed first: incremental run, 176,895 employee rows updated with their contact columns, 175 s) |
| Values | dates `2019-11-22T00:00:00`, money as text `15`, booleans, NULLs: same canonical form as the agent's direct read |

### A finding on the way: the employee contact columns are not empty

Document `11` (2026-11-23) recorded that the copy's employee contact columns (city, state, ZIP, street, phones, e-mail)
were NULL for every row and concluded it was the source data. Today, after the copy was restored again from the same
November 13 backup (`25` section 2), those columns hold values for 175,083 of 178,993 employees, read identically by the
Windows administrator, by the read-only login and through the Access links. The copy had therefore been altered between
November 13 and November 23; the backup itself carries the contact data. The direct SQL mirror of 2026-11-27 was refreshed
accordingly (the comparison above was made after that refresh).

## 4. Twice-daily schedule

| Time | Where | What |
|---|---|---|
| 05:30 and 12:00 | staff PC (`Register-ExportTask.ps1`) | export through the Access links into the export folder (about 1 minute) |
| 06:00 and 12:30 | office PC (`register-sync-task.ps1`, existing) | agent reads the newest complete export, sends changed rows, deletes gone rows; NOTHING NEW if no fresh export |

Neither task is registered yet (owner's instruction: do not activate schedules without authorization).

## 5. Why a staff PC is needed, and the minimum action

The office PC's Access files link to this PC's copy and to a development database, never to the live `McLabor`
(`07`). Only the Access file a staff member uses for real work links to the live database. The utility must therefore run
where that file is. Minimum action, by the staff member under their own Windows account (no administrator, nothing
installed, nothing changed in Access or SQL Server):

1. copy the folder `tools\access-export` (three files) to the staff PC;
2. run one 10-row test: `Export-ApprovedTables.ps1 -AccessFile "<their file>" -OutDir "<export folder>" -ExpectServer <live-host-ip> -Tables tblFeature -Limit 10`
   (it prints the server and database behind the links and refuses anything unexpected);
3. run the full export (about 1 minute), then `Register-ExportTask.ps1` with the same parameters.

The export folder must be readable from the office PC: a shared folder on the office PC (the office account is a local
administrator there and can create it), a folder synchronized between the two PCs, or a share on the staff PC. The owner
chooses; the exported data is exactly the approved 288 columns, the same data that goes to the website.

## 6. Still needed before the website is live-updated (owner's approvals, unchanged)

Cloud resources (`24` section 4 step 1), first transfer of real records (step 3), the website's `SYNC_EXPECTED_SOURCE`
set to `LIVE-HOST/McLabor via Access export` and `SYNC_SOURCE_LABEL=the office McLabor system`, the risk acknowledgment,
and the go-ahead for the two scheduled tasks.
