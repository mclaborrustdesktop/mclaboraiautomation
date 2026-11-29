# 30. Production deployment on Railway (2026-11-29, owner-approved)

Owner's approval (2026-11-28/29): create the MC Labor Railway production project at about 12 USD a month; deploy the
existing FastAPI backend, React frontend and PostgreSQL; keep the upload endpoints secured and the website
password-protected; **no real client data uploaded, no scheduled synchronization activated**.

## 1. What exists now

| Item | Value |
|---|---|
| **Production website** | `https://frontend-production-f142ea42.up.railway.app` (the only public address) |
| Railway project | `mclabor-production`, environment `production`, workspace of the owner's account |
| Services | `frontend` (public HTTPS, serves the site and proxies `/api` over the private network), `backend` (FastAPI, **no public domain**, port 8000 pinned), `Postgres` (**no public domain**, no TCP proxy), `Postgres-PITR` |
| Database content | **empty**: the 33 mirror tables were created (bootstrap with the sync key), zero rows; the site answers "The website has not been loaded with the office records yet" to the right password until the first approved upload |
| Backups | point-in-time recovery enabled; daily and weekly volume snapshots scheduled; one manual snapshot taken (52 MB, never expires) |
| Variables | the prepared, verified production set (`verify_production_variables.py` ALL PASSED): password-only entrance with the production password hash (label production-2026-11), search-only, device layer off, `SYNC_API_KEY` and a distinct `UPLOAD_API_KEY`, `SYNC_UPLOAD_DIR=/tmp/mclabor-uploads`, `SYNC_EXPECTED_SOURCE=LIVE-HOST/McLabor via Access export`, `SITE_DEFAULT_USER=RMV`, `WEB_ADMINS=RMV` (the owner's own record; change on request), `CORS_ORIGINS` = the site, `PORT=8000` |
| Cost | about 12 USD a month estimated (backend + frontend + 1 GB PostgreSQL volume + snapshots), inside the Pro allowance |

## 2. What happened during the creation (and the fixes committed)

1. `create-production.ps1 -Execute`: project, PostgreSQL and both services created. The service-settings step was refused by
   Railway: "Config as Code (railway.json) is deprecated". The same settings (root directory, Dockerfile path, health
   check, restart policy, replicas, watch patterns) were applied directly; the script now does that (commit 45c7ebe).
2. The CLI returns the domain with its scheme; the first `CORS_ORIGINS` value was `https://https://...` and was corrected
   at once; the script now strips the scheme.
3. The site answered "The API is not reachable": Railway injected `PORT=8080` into the backend while the frontend's proxy
   expects port 8000 (staging had `PORT=8000` set explicitly). `PORT=8000` was set and the backend redeployed.
4. The right password answered HTTP 500 (`relation "tblOfficeStaff" does not exist`): the mirror tables did not exist
   yet. The 33 empty tables were created with the sync key (no data), and the backend now answers a clear 503 "not loaded
   yet" when the staff table is missing or empty (commit a564a7a, test added). The backend was redeployed from source.
5. `WEB_ADMINS` was empty in the prepared set (the owner's choice was pending); without it the default identity would be
   refused after the data load. Set to `RMV`, the owner's own record, as in the local tests; changeable at any time.

## 3. Checks

Run from the office PC against the public address on 2026-11-29 after the last redeploy (scripts: the production variant of
`staging_checks_passcode.py`, and the upload-endpoint probes; the production password was decrypted from the owner's DPAPI
store into the checking process only).

| Check | Result |
|---|---|
| Health | `environment production, access_mode passcode, database postgres, writes false, site_mode search-only`; `/api/ready` ok; password screen renders |
| Nothing without the password | employees, customers, projects, tracking, users, system status, sync status, unlock log, search: all 401; user-name sign-in disabled (403); forged token refused |
| Password screen | wrong password 401 with the generic message; the password never appears in a response; **right password: 503 "The website has not been loaded with the office records yet"** (the intended state of an empty production; the session checks that follow cannot run until the first approved upload) |
| Upload endpoints (through the site, over HTTPS) | no key 401; wrong key 401; production upload key 200 with `expected_source LIVE-HOST/McLabor via Access export`; the agent's sync key refused as an upload key (401: the two keys are distinct); GET on a file path 405 (no download route); unknown upload 404; upload log without a session 401; agent ingest without key 401 |
| Browser-facing headers | Content-Security-Policy (no `unsafe-eval`), HSTS 2 years with subdomains, X-Frame-Options DENY, nosniff, Referrer-Policy strict-origin-when-cross-origin |
| Public exposure | only the frontend has a domain; `railway domain list` for backend and Postgres: none; no TCP proxy on Postgres |
| Backups | PITR enabled, daily + weekly schedule, manual snapshot 52 MB present |
| Data | 33 empty mirror tables, 0 rows; no client record on Railway |

Pending until data is loaded (needs the owner's approval of the first upload): session checks (search-only session, lists,
AI search, writes 423 with a session, unlock audit entries, lockout drill). They all passed on this PC against the local
PostgreSQL mirror with the same build (`29`).

## 4. Not done (by instruction)

No real record was uploaded; the scheduled export on the staff PC was not registered; the Desktop staff package has not
been rebuilt with the production address yet (one command, `New-StaffPackage.ps1 ... -UploadUrl
https://frontend-production-f142ea42.up.railway.app`, when the owner is ready to hand it over with the upload key).
The local repository folder is linked to the production project now (`railway link` back to `mclabor-staging` for
staging work).

## 5. Later the same day

- The owner opened the root address and saw "The site cannot reach its server". Not an outage: in password-only mode the
  website redirected to the password screen only for the user-name mode and fell through to that page otherwise.
  Fixed (commit a462dea: redirect for the passcode mode too, health retried three times, hosted wording), frontend
  redeployed; verified in a browser: the root address now lands on the password screen (`/login?next=/`).
- The staff package on the Desktop was rebuilt with the production address (`settings.txt`: live server address,
  database McLabor, label LIVE-HOST, `UPLOAD_URL=https://frontend-production-f142ea42.up.railway.app`); the builder now
  starts from an empty folder. The upload key is handed over separately (owner's local secrets file, never in the package).

## 6. Real November 13 snapshot loaded (owner-approved first transfer)

The owner approved the first transfer. The office PC exported the real November 13 records through its Access links and
uploaded them over HTTPS to the production website, which loaded them into its PostgreSQL. Verified on the live site:

| Check | Result |
|---|---|
| Upload + load | 33 files, 46.6 MB over HTTPS; website loaded **1,209,951 rows in 822 s** |
| Reconcile | **all 33 tables match**, 1,209,951 = 1,209,951; last run source `COMP-27/McLabor via Access export`, success |
| Label | the site shows "the office McLabor database (snapshot of November 13, 2026; not yet refreshed from the live server)" |
| Dashboard | 178,993 employees (5,179 active, 85 available), 106,828 customers (1,694 active), 15,748 jobs (7,178 active), 16 staff |
| Searches | employee "electric" 74,702; customer "electric" 11,486; job "school" 294; contact columns present; no sensitive value in a record |
| AI Search | "licensed electricians in Texas" -> 21,611 (filters trade=Electrician, licensed=true); "available welders with 5+ years" -> 19 |
| Security | writes refused (423); sign-in with the production password only |

### Deployment obstacles solved during this load (all committed)

Railway built the backend with its auto-detector (RAILPACK), not our Dockerfile, so the approved-columns data file was
not in the image and loads failed with `FileNotFoundError`. Fixes: the schema spec and column types are now **embedded
as a Python module** (`app/_schema_data.py`, generated by `tools/prod-check/build_schema_data.py`) and read from there by
`syncspec` and `synthdb`; `/api/health` now reports a `build` marker and `schema_tables` count so the deployed code can be
confirmed; and deploys must be done with `railway redeploy --from-source` (the CLI `railway up` served cached builds).

## 7. Still NOT operational: fresh twice-daily updates

The data online is the **November 13 snapshot**, not live. The 05:30/12:00 export and 06:00/12:30 refresh are **not
activated**, because they require a production-connected data source (a staff PC whose Access points at the live server,
or the client's one-time server setup). This office PC reads only the November 13 copy. This is not claimed operational.
