# 26. Final hand-over (2026-11-28)

The MC Labor AI Automation is complete and preserved: FastAPI backend, React (Next.js) frontend, SQL Server
integration through the read-only login, the office sync agent, and the Railway deployment configuration. Development
and deployment are stopped at the owner's instruction. Nothing was created in the cloud, no paid service was started,
and no client record left the office PC. The architecture is unchanged.

## 1. Where everything is saved

| What | Where | State on 2026-11-28 |
|---|---|---|
| Source code, documentation, deployment configuration | GitHub `mclaborrustdesktop/mclaboraiautomation`, branch `main` | commit `deb9dcc` and this hand-over; local tree identical to the remote, nothing uncommitted; 36 commits, 325 files |
| Off-line copy of the whole repository | `%USERPROFILE%\MCLabor-handover-2026-11-28\mclabor-ai-automation-<commit>.bundle` (verified with `git bundle verify`) | restore with `git clone <bundle> <folder>` |
| Earlier safety copy | `%USERPROFILE%\MCLabor-repo-before-rewrite-2026-11-26.bundle` | kept |
| Real data: the office copy of McLabor (data as of 2026-11-13 17:00) | `DEV-PC\SQLEXPRESS`, database `McLabor`, ONLINE, SIMPLE recovery | re-restorable at any time from the backup file below (`tools/staging/refresh_copy_from_backup.py --allow-older`) |
| The backup file the copy came from | `C:\ZZZ-SQL\McLabor_2026_11_13_170000.80.bak`, 1,707 MB, untouched | contains SSNs and bank details: keep the folder's access limited |
| Local SQLite mirror of the 33 approved tables (1,209,951 rows, reconciled) | `%LOCALAPPDATA%\MCLabor\sync\local-mirror-staging.db` | 288 approved columns only, 0 sensitive |
| Secrets (bound to this Windows account, cannot be copied to another PC) | `%LOCALAPPDATA%\MCLabor\`: read-only login password (staging), production site password, production sync key, Railway staging secrets; the setup-transfer private key in `Cert:\CurrentUser\My` (non-exportable) | if this PC or account is lost, regenerate: `store-sync-secrets.ps1`, the production password (`docs/cloud/19`), a new transfer certificate (`New-ClientSetupPackage.ps1`) |
| Prepared production settings (not uploaded) | `%LOCALAPPDATA%\MCLabor\production\`: `backend.production.variables.env`, `frontend.production.variables.env`, `sync.snapshot.env`, `sync.env`, `railway-production-secrets.json` | verifier: ALL PASSED |
| Local-only configuration files (ignored by git) | `backend\.env` (staging, password-only sign-in), `backend\.env.off` (DEMO), `backend\office-hosts.txt`, `tools\repo-check\local-names.txt`, `frontend\.env.local`, `tools\prod-check\prodcheck.env` | present; `tools\sync\sync.env` is created by the import script when the client's results arrive |
| Client one-time package | `Desktop\MC Labor - one-time server setup\` and `.zip` | built and rehearsed; only used if the client ever decides to run it |
| Railway | project `mclabor-staging` (synthetic data, online, inside the Pro allowance); **no production project** | `deploy/railway/create-production.ps1` plan: ALL PASSED, not executed |

The office PC's local test servers (backend 127.0.0.1:8000 and website 127.0.0.1:3000) were stopped for the hand-over;
ports closed, no server processes left. The backend test suite was run from the saved tree: see section 5.

## 2. WORKING (verified on real data, the November 13 snapshot)

- Sign-in with the single access password; sessions of 8 hours; lockout after 5 wrong passwords; audit log of unlocks.
- Dashboard (178,993 employees, 106,828 customers, 15,748 jobs, 16 staff accounts, charts), employee / customer / job /
  staffing searches and AI Search: every count equal to the database (pilot, 90 checks; 513 records opened).
- Read-only end to end: the website refuses every change (423); SQL Server refuses writes and the 17 sensitive columns
  for the login; `SELECT *` refused.
- Sync agent: SQL Server to mirror, 33 tables, 1,209,951 rows, reconciled 33 of 33; about 2,000 rows/s; dry runs
  against the production settings pass; source guard pins the website to one source.
- Performance for 20 people: 160 of 160 searches answered, typical 0.33 s, 95 % within 2.4 s. Security: 52 checks.
- Production build of the website with the strict content-security policy; same-origin `/api` proxy.
- Backup-file refresh of the office copy (restore, grants, checks) drilled in 22 s.

## 3. BLOCKED, and the exact reason

| Item | Reason |
|---|---|
| Current (live) records | the office PC has no authorized way to read the live server: it is a workgroup machine (no Windows standing there), the only existing SQL login is the write-capable one the owner rejected for automation, the server presents an unverifiable fallback certificate, and no export or share of its data reaches this PC (`23` C, `25`). |
| Twice-daily updates (06:00 and 12:30) | they need current records (above); the schedule itself is ready (`register-sync-task.ps1`, limited-rights task for this user). |
| Production website on Railway | not created: the owner's approval of the cloud resources (about 12 USD a month) and of the first transfer of real records is pending; both deliberately withheld while the data cannot be refreshed. |
| Risk acknowledgment | the owner's signature and the administrator-list choice (`docs/cloud/20`). |

## 4. What activating the 06:00 and 12:30 updates would require

Under the client's restrictions as stated (no administrator credentials, no change on the live server, no use of the
stored write-capable login, no certificate waiver), **the twice-daily updates cannot be activated.** Every element on
the office side exists and is tested; the missing elements are on the live server and only its owner can supply them:

1. a SQL login on the live server that may read the 288 approved columns and nothing else (the one the agent uses);
2. a server certificate the office PC can verify (the live server currently has only the auto-generated fallback one);
3. then, on the office PC: import the two above (`Import-ClientSetupResults.ps1`), point the production website's
   expected source at the live server, one full run and reconcile, `register-sync-task.ps1` for 06:00 and 12:30.

Steps 1 and 2 are the client's decision about their own server; the prepared material for them stays on the Desktop
and in `docs/production/21` without being proposed again. Until the client decides otherwise, the application serves
the real November 13 snapshot and says so on every page that shows the data's age; a newer backup file handed over by
the client refreshes that snapshot (`25` section 2).

## 4b. Added later the same day: the Access export path (`27`)

At the owner's request, a route through Microsoft Access was built and tested locally: a staff PC exports the approved
tables through its Access links; the existing agent reads the export. Result **READY FOR STAFF PC TEST**: it needs one
staff PC whose Access file links to the live database (`27` section 5). It rides on the connection Access itself holds.

## 5. Final verification from the saved tree

Backend test suite (`pytest`, whole suite) run on 2026-11-28 after the last commit: all 213 tests passed, 0 failures (exit code 0).
