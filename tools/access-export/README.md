# Export through Microsoft Access (staff PC) for the office sync agent

The one reader of the live McLabor database that exists in the office without any server change is Microsoft Access on
a staff PC: its linked tables already connect. This utility reads **through those links**, read-only, selecting only the
33 approved tables and 294 approved columns (`approved-columns.json`, generated from `backend/app/syncspec.py`), and
writes an export folder that the existing sync agent reads with `--source-export` (or `SYNC_EXPORT_DIR` in `sync.env`).
Nothing in Access, in the file, or in SQL Server is modified; the connection credentials inside the links are never
read, printed or stored (only `SERVER=` and `DATABASE=` are checked, so the export cannot come from the wrong database).

| File | Role |
|---|---|
| `Export-ApprovedTables.ps1` | the utility (Windows PowerShell 5.1 + the Access Database Engine that comes with Access; 32/64-bit handled) |
| `approved-columns.json` | the only columns it may select; `build_spec.py` regenerates it; a test keeps it equal to the agent's list |
| `Register-ExportTask.ps1` | the staff PC's scheduled task (default 05:30 and 12:00, limited rights, current user; `-StorePassword` when the export folder is a network share) |
| `Upload-Export.ps1` | **staff PC: uploads the export over HTTPS to the website** (`/api/sync/upload/...`, key `X-Upload-Key`), waits for the website to load it; `-SaveKey` stores the key encrypted (DPAPI machine scope + PC-bound entropy, owner-only file) (`docs/production/29`) |
| `New-StaffPackage.ps1` | office PC: builds `Desktop\MC Labor - staff PC export\` (+ zip): exporter, column list, uploader, pre-filled `settings.txt`, `_run.ps1`, the launchers `0-Save-upload-key.cmd` / `1-Test-connection.cmd` / `2-Export-and-upload.cmd` / `3-Schedule-exports.cmd`, `README-for-staff.txt` |
| `New-ExportShare.ps1` | the earlier shared-folder transfer (`docs/production/28`), kept as an alternative; not needed with the HTTPS upload |
| `../sync/sync.export.env.example` | the office agent's settings for this source |

## Flow, twice a day

1. **Staff PC, 05:30 and 12:00:** the task runs the utility against the staff's Access file. Output:
   `<OutDir>\export-<stamp>\tables\<table>.jsonl.gz` + `manifest.json` (origin server/database, counts, SHA-256), then
   `<OutDir>\latest.txt`. About 40 s and 49 MB for the 1.2 million rows. Older exports beyond `-Keep` (3) are removed.
2. **Office PC, 06:00 and 12:30:** the existing agent (`tools\sync\run-sync.ps1`, `register-sync-task.ps1`) reads the
   newest complete export and sends the changed rows to the website; rows gone since the last export are deleted.
   If no newer export arrived it does nothing and exits 3 ("NOTHING NEW"), so the website's last-updated time stays
   honest and its staleness warning appears by itself.

## What the agent refuses from an export

Another format; a partial export (table subset or row limit, tests only); a missing approved table; a column set that
is not exactly the approved one (an extra or sensitive column can never enter); a checksum mismatch; an export older
than `SYNC_EXPORT_MAX_AGE_HOURS` (36). Duplicate keys inside an export never duplicate rows (first row wins). The
website additionally pins the announced source (`SYNC_EXPECTED_SOURCE`, e.g. `LIVE-HOST/McLabor via Access export`).

## Test on the office PC (done 2026-11-28)

The office PC's own Access file links to the office PC's copy of McLabor (the November 13 snapshot), so the whole path
could be exercised locally: export 33 tables / 1,209,951 rows in 39.6 s, agent into a fresh local mirror, mirror compared
row by row with the mirror the agent had filled directly from SQL Server, and with the SQL Server counts. See
`docs/production/27-access-export-path.md`.

## Hand-over to a staff PC

Copy this folder (three files) to the staff PC, then as the staff member's own Windows account:

    powershell -ExecutionPolicy Bypass -File Export-ApprovedTables.ps1 -AccessFile "<their Access file>" -OutDir "<export folder>" -ExpectServer <live-host-ip> -Tables tblFeature -Limit 10

(a 10-row test of one table; it prints the server and database behind the links and refuses anything unexpected), then the
full run without `-Tables`/`-Limit`, then `Register-ExportTask.ps1` with the same parameters. The export folder must be
reachable from the office PC (a shared folder on the office PC, a folder synchronized between the two PCs, or a share on
the staff PC): the owner's choice.
