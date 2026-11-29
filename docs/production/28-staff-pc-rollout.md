# 28. Staff-PC rollout of the Access export (2026-11-28, evening)

Follows `27` (commit 807b08d). Everything here is prepared on the office PC and verified against the office PC's own
Access file and copy. **No staff PC was accessed, no schedule registered, nothing sent to Railway.** Production
synchronization is therefore not claimed to be working: it becomes verifiable only when the staff member runs the
connection test on their PC (section 3) and the line "Database behind the links" shows the live server and a current time stamp.

## 1. The files, and where they are

Built by `tools\access-export\New-StaffPackage.ps1` (office PC) into **`Desktop\MC Labor - staff PC export\`** and
`...\MC Labor - staff PC export.zip`:

| File | Role |
|---|---|
| `Export-ApprovedTables.ps1`, `approved-columns.json`, `Register-ExportTask.ps1` | the three utility files (`tools/access-export/`, unchanged logic; the exporter now prints the freshness line and stops with one plain `STOPPED:` line) |
| `settings.txt` | pre-filled: the live server address the links must show, database `McLabor`, the server name for the label, the office folder `\\<office-pc>\MCLaborExport`, optional preset of the Access file |
| `_run.ps1` | the launcher logic: finds the staff's `*MLS*.accdb` (newest on Desktop / Documents, or the preset), runs the test, the export, or the scheduling |
| `1-Test-connection.cmd` | **10-row connection test**: one small table into a folder on the staff PC only; then checks the office folder is writable |
| `2-Export-now.cmd` | **full read-only export** to the office folder (about one minute) |
| `3-Schedule-exports.cmd` | registers the 05:30 / 12:00 task; asks for `YES` and is to be used only when the owner says so |
| `README-for-staff.txt` | the staff-facing instructions (section 3) |

## 2. Transfer: a protected folder on the office PC, one account, encrypted on the wire

`tools\access-export\New-ExportShare.ps1`, run once by the owner **on the office PC in an elevated PowerShell** (the office
account is a local administrator; the prompt is Windows' own UAC for that account, no other credential is involved):

- local account `mclabor-export`, standard user in no group (cannot sign in at the desk), password typed at the prompt
  (12+ characters), never stored by the script;
- folder `C:\MCLaborExport`: Administrators, SYSTEM and the office account full control; `mclabor-export` may write; no
  one else, no inherited "Users: read";
- share `MCLaborExport` for `mclabor-export` only, **SMB encryption required** (the export crosses the office LAN
  encrypted), access-based enumeration.

The staff PC saves that account once (`cmdkey /add:<office-pc> /user:<office-pc>\mclabor-export /pass`). Nothing is
exposed to the rest of the office: no "Everyone", no guest, no cloud folder. The office agent reads `C:\MCLaborExport`
locally (`%LOCALAPPDATA%\MCLabor\production\sync.export.env`, prepared; `SYNC_EXPORT_DIR=C:\MCLaborExport`).

**Not run yet** (needs the owner's UAC click at the office PC): the share does not exist as of this document.

Why the staff task stores the staff member's password (`-StorePassword`, Windows asks for it, hidden): a scheduled task
without a stored password runs under a limited logon that cannot reach network folders. With it, the export reaches the
office folder while nobody is signed in. Alternative with no stored password: `3-Schedule-exports.cmd` without the
option writes only to a folder on the staff PC, and the office PC would have to fetch from there (same limitation on
the office side). The stored password never leaves the staff PC's Task Scheduler.

## 3. What the staff member does (normal Windows account, no administrator, nothing installed)

1. **Once:** Command Prompt, `cmdkey /add:<office-pc> /user:<office-pc>\mclabor-export /pass`, type the `mclabor-export`
   password the owner gives them (not their own).
2. **Once:** double-click `1-Test-connection.cmd`. Read the line
   `Database behind the links: SERVER=<live-host-ip> DATABASE=McLabor; latest assignment time stamp: <date time>`.
   The date must be today or yesterday. Then `Office folder reachable and writable: YES`. Any `STOPPED:` or `NOT writable`
   line: stop and tell the owner.
3. Double-click `2-Export-now.cmd`; wait for `EXPORT COMPLETE`.
4. **Only when the owner says so:** `3-Schedule-exports.cmd`, type `YES`, enter their own Windows password when Windows asks.

## 4. Verification that the links point at the current production database (before anything is exported)

Built into the utility and shown by the 10-row test:

- every table's link must carry `SERVER=` equal to the live server address and `DATABASE=McLabor` exactly (the
  development database `McLabor 20260811 Development` and any copy are refused: `STOPPED: 'tblFeature' is linked to
  SERVER=..., not the expected ...`);
- the **freshness probe** reads `MAX(AssignmentTimestamp)` of `tblTracking` through the same links and prints it; if it is
  older than 7 days the utility warns "this looks like a copy, not the live database". The manifest carries it as
  `latest_activity`, and the office agent logs it on every run.

Verified on the office PC on 2026-11-28 22:20: the package as built (expecting the live server) **refused** the office
PC's Access file (`linked to SERVER=<dev-pc-ip>, not the expected <live-host-ip>. Nothing exported.`); a temporary copy of
the package pointed at the office copy ran the full test: 10 rows, `latest assignment time stamp: 2026-11-13T16:50:17`
with the "looks like a copy" warning, office folder writable YES, manifest `partial: true` (never synchronized).

## 5. Unchanged

Railway (staging online, production not created), FastAPI, React, the agent's SQL Server path and its tests. The agent's
export source and the exporter are the additions of `27`; today's changes are the launchers, the package builder, the
share script, the freshness line and the stored-password option.

## 6. Security of reusing Access's existing connection, and the protections possible without touching the live server

| Risk | Fact | Protection in place (office side only) |
|---|---|---|
| The connection is the stored `mclabor` login, which can write | true for every staff PC already; the login and its password sit readably inside every Access file | the utility issues only `SELECT`s, opens the Access file read-only, never reads or stores the credential; it cannot be turned into a writer without rewriting it; the website refuses writes; the office agent refuses anything outside the 288 columns |
| No server certificate verification; data crosses the LAN unencrypted between staff PC and server | the Native Client links encrypt the login but not the data; changing that means editing the links (not done) or a server certificate (`21`) | the exported file set is written over an SMB-encrypted share into a folder only one account can write; the export holds only approved columns (no SSN, bank, date of birth, passwords) |
| A wrong database behind the links (development copy, old copy) | possible: files on the office PC link elsewhere | server and database check on every table; freshness probe with warning; website pinned to one source label |
| Someone tampers with an export on the way | | SHA-256 per table in the manifest, verified by the agent; export older than 36 h refused; same export twice: nothing happens |
| The staff PC is off or the export fails | | the office agent reports NOTHING NEW and leaves the website's last-updated time alone, so the staleness warning appears by itself |
| Credentials in our files | none: the staff password goes to Windows Task Scheduler only; the share account's password is typed by the staff into Windows Credential Manager only | |

What cannot be fixed without the live server's owner: the write-capable login shared by all Access files, and the
unverified connection between Access and SQL Server. Those are the existing conditions of the Access workflow itself.
