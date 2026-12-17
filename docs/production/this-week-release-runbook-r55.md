# Release runbook - commit 52cacac to Railway (round 55)

**Status: prepared and rehearsed locally. NOTHING was pushed, deployed or changed** (no GitHub, Railway variable, Cloudflare setting, DNS record, shared password, staff record, SQL Server / SERVER-1, write-back switch or Access file). Every step in sections 6-8 needs Ray's separate authorization.

## 1. What the release is
* Candidate: `52cacac` (local `main`). Live today: `9aa13a1` (= `origin/main`), so the push is a plain fast-forward of 25 commits (rounds 38-54); no force push, no history rewrite.
* 144 files changed (33 in `backend/app` + `frontend/src`; the rest are docs, test suites and evidence). **No change** to the approved schema (`models.py`, `pgschema.py`, `_schema_data.py`, `syncspec.py`), `requirements.txt`, `package.json`, the backend / frontend Dockerfiles or the Railway service settings. The PDF Dockerfile files in the diff are not used by the live services.
* Content scan of the diff: no `.env`, database, key, certificate, CSV or log file; no credential pattern; the only e-mail addresses are synthetic test ones (`@mclabor.example` / `.test`).
* New behaviour: the read-only Access mirrors built in rounds 38-54 (Check Weekly Rates, Employee Hours, Full-Time by Month, Yearly Revenue, Invoices / Margin by Week, Active Customers, WCC On Site, Employee Review Search, Multiple Jobs per Employee, Current Jobs and the Project Search modes, Deleted Employees, Employee Data Entry, Employee Work History, Duplicate Mobile Phone ...), the date picker and read-only invoice View / Print, **fail-closed payroll-company authorization**, the prepared (OFF) individual-identity switches and document guard, the staged validation of uploaded exports, and the speed-up of Job App Problems (39 s to 5 s).

## 2. Staging that was built and what it proved (all on this computer, Computer 27's approved data)
Production shape: local PostgreSQL mirror of the approved 85-table / 958-column export, `DATA_SOURCE=staging` (real-data rules, restricted columns withheld), `SITE_MODE=search-only` (writes refused), `ACCESS_MODE=passcode` with a staging-only password, Cloudflare-Access-style verification (a local RSA key replaces Cloudflare's published keys; signature, issuer, audience and expiry are checked by the production code), `REQUIRE_GATEWAY_IDENTITY=true`, `REQUIRE_INDIVIDUAL_IDENTITY=true`, the production Next.js build (`next build` + `next start`). Launcher: `tools/this-week-tests/start_staging_real_cf.py`; probes: `tools/this-week-tests/staging_r55_probe.py`, `tools/this-week-tests/tw_pass47_real_staging.py`.

| Check | Result |
|---|---|
| Backend pytest (whole suite) | 511 passed |
| Frontend | `tsc` clean, vitest 13/13, **production `next build` succeeds** |
| Browser suites on the demo database (13, 14, 25, 26, 34-43, 45, 46) | all passed (750 assertions; 46 = Employee Work History, 30/30); pass44 individual authentication 49/49 |
| Real-data staging API, 10 real staff records unlocking as themselves, 32-37 routes each | every person unlocks with the password plus their own gateway token and acts as exactly their own staff record; every scoped window answers 200 (the only non-200 answers are the stated ones: WCC report closed on real data, no stored timesheet file, an employee without a mobile phone for Duplicate Mobile Phone) |
| Real-data staging in a REAL browser (production build, `tw_pass47`, 10 real staff records, password screen + own gateway token) | 43/43 passed: each person signs in as exactly their own record, This Week opens (26 assignments for The Ryan Company, week 2026-12-04, for the 8 people who may list that customer; RA3 and LR only see their 3 assigned customers), 20 windows open for each person with no page error, and Vacation Hours states its restriction. Scoping is visible: Email Addresses lists 463 employees for RMV/KH/NR, 459 for CB, 447 for the others |
| Negative checks on real data | no gateway token 403; unknown e-mail 403; forged token 401; wrong password 401; a session replayed without the person's gateway token 401 on every route |
| Document permissions on real data (customer contract / W-9 / WC / GL documents, tracking documents, timesheet files) | for 3 people with different permissions: a customer whose Contract With company the person does not hold answers 403, a tracking document of a payroll company outside the person's scope answers 404, exactly as the permission tables say; allowed ones answer 200 / "file not uploaded" |
| Access-vs-website comparisons (saved Access queries run in real Access) | 16 functions, 0 differences (Employee Work History 34/34 rows) |
| Real-data speed | Job App Problems 7 023 rows 4.9 s; MLS 492 rows 3.6 s; Deleted Employees 4.7 s; all other modes 0.2-2.4 s |

## 3. What would disrupt Ray's existing access, and how it is resolved
Measured by running the SAME probes against the live commit (`9aa13a1`) and the candidate, both under today's shared password, on the real-data mirror (`r55/old_shared.json` / `new_shared.json`):

| Window / route | Live today | Candidate, shared password alone |
|---|---|---|
| This Week main screen, Job Info, customers, jobs, employees, dashboard, customer list, contract / W-9 / WC / GL documents, face sheet, Active Customers, Current Jobs, Invoices by Week ... | 200 | **200 (unchanged)** |
| **Employees On Site**, **Employee Quick Search**, **Sick Hours**, **Vacation Hours**, **Assigned Employee Search: Job App Problems, MLS Job App Problems, Attendance, Email Addresses, Smart Phone, Licenses, T Sheets, Deleted Employees** | 200 | **403** - they are limited by payroll company and the shared password does not say whose companies apply |
| New windows (Check Weekly Rates, Employee Hours, Full-Time by Month, Multiple Jobs, Job Employees, Employee Data Entry, Work History, Duplicate Mobile Phone) | not present | 403 under the shared password, 200 once the request is tied to one person |

**The disruption is real and cannot be switched off** (the rule is fail-closed on purpose: a shared session would otherwise act as `SITE_DEFAULT_USER`, the owner's own record, with every company). Resolution = deliver individual identity at the same moment the code goes live (section 7), never the code alone. Other differences checked and found harmless: no schema or data change, no new required variable, `/api/health` still reports writes off, the upload path only gains stated "rejected, mirror unchanged" refusals (round 39 gates; the next office upload is validated before it can touch the mirror).

Individual identity facts on the real records (active staff = 16): **10 can sign in individually today** (RMV, EOH, RON, KH, RA2, RA3, S-L, LR, CB, NR); **6 cannot** until the office fixes `tblOfficeStaff` - records `0` and `1` (no e-mail) and `BMV`, `SJ`, `BMcV`, `AN` (an e-mail shared with another active record). Several of those hold broad permissions (BMV, BMcV), so they would lose the scoped windows. The website never edits `tblOfficeStaff`.

## 4. Who can use what after deployment (once individual authentication is active)
| Person group | Sign-in | Main screen, customers, jobs, documents | Payroll-company windows (Hours, Check Rates, Quick Search, Assigned Search, Sick Hours, Multiple Jobs, Work History ...) |
|---|---|---|---|
| RMV (owner), NR | password + own Cloudflare identity | customers allowed by their salesman setting and the Contract With companies they hold | all 11 companies they hold in both permission models |
| KH, CB | same | customers of the Contract With companies they hold | their 9-10 companies |
| EOH, RON | same | customers of their Contract With companies (EOH: 2, 3, 4, 8) | companies 1, 2, 5, 6, 9 |
| RA2, RA3, S-L, LR | same | their Contract With customers | companies 1, 2, 3, 5, 6, 9 |
| BMV, SJ, BMcV, AN, `0`, `1` | **refused until their e-mail is fixed** | - | - |
| Everyone else | refused (not a staff record / not on the access list) | - | - |
Still closed for everybody on real data (separate approvals): WCC Payroll / Sales Report, Vacation Hours, Full-Time by Month's exclusion flag; all writes (production is search-only); PDF and e-mail actions; HL browse / TS history; the unapproved columns (they stay empty, never zero).

## 5. What still needs Ray's approval (nothing below has been done)
1. **Authorization to push and deploy** (sections 6-7).
2. **Cloudflare Access** (individual identity): a Cloudflare account / zone for a company hostname that points at the Railway frontend, an Access application with an allow policy of the staff e-mails, the team domain and AUD tag. Today production is only the Railway address `frontend-production-f142ea42.up.railway.app` (no Cloudflare in front). *Alternative if Cloudflare is not wanted:* approved-device sign-in (the dormant device layer: Ray approves each person's device once). It needs a small code change (a password session whose device is approved for one staff member counts as individual) plus its own test round, so it is NOT part of 52cacac; say so if you prefer it.
3. **The six staff e-mail corrections** in the office system (by the office; or accept that those six lose the scoped windows).
4. **The website access list** (production `WEB_ADMINS` is `RMV`; individual sessions need every person on the list): which of the 10 people to include for the pilot, and the seat limit (20).
5. Pilot group and go / no-go after the pilot (section 7 step 5).
6. Decisions that are not part of this release: write-back, WCC report columns, Vacation Hours, the shared password's retirement.

## 6. GitHub push (needs authorization)
```
git fetch origin                       # origin/main must still be 9aa13a1; if it moved, stop and re-plan
git log --oneline origin/main..main    # 25 commits ending in 52cacac
git status --short                     # clean
git push origin main                   # fast-forward only, never --force
```
Pre-push gate (already run today, rerun on the day): the content scan of `git diff 9aa13a1..52cacac` for credentials / data files, and `git diff --stat` unchanged (144 files).

## 7. Railway deployment and authentication activation (needs authorization; sequence designed so that Ray never has a session in the 403 gap)
Project `mclabor-production`, environment `production`; services `backend`, `frontend` (public), `Postgres`. Production hostname today: `frontend-production-f142ea42.up.railway.app`.

**Step 0 - prerequisites, no production change:** Cloudflare Access application ready and tested by the office (section 5.2); staff e-mails fixed or accepted; access list decided; the two rollback targets written down (`railway deployment list --service backend` / `frontend`: the deployments running 9aa13a1, backend `edb1adc9...`, frontend `c17c79d2...`); a manual Postgres backup / PITR restore point noted (no schema change is involved).

**Step 1 - custom hostname:** add the company hostname to the Railway `frontend` service and the Cloudflare record; add it to `CORS_ORIGINS`. The Railway address keeps working for the password screen as today.

**Step 2 - Cloudflare variables first (harmless while `REQUIRE_*` are false: without a token behaviour is unchanged, with a token the site simply knows who is asking):** on `backend`: `GATEWAY_PLATFORM=cloudflare-access`, `CLOUDFLARE_ACCESS_TEAM_DOMAIN=<team>.cloudflareaccess.com`, `CLOUDFLARE_ACCESS_AUD=<aud tag>`. Leave `ACCESS_MODE=passcode`, `SITE_PASSWORD_HASH`, `SITE_MODE=search-only`, `SYNC_API_KEY` / `UPLOAD_API_KEY` exactly as they are.

**Step 3 - deploy the code AND activate in one maintenance window (about 15 minutes, outside office hours):**
1. `railway variables --set REQUIRE_GATEWAY_IDENTITY=true --set REQUIRE_INDIVIDUAL_IDENTITY=true` on `backend` (no redeploy yet; the live 9aa13a1 does not read them).
2. `railway redeploy --service backend --from-source -y` (builds `main` = 52cacac), wait for SUCCESS, then `railway redeploy --service frontend --from-source -y`. (`railway up` served cached builds earlier; always `--from-source`.)
3. Ray opens the **company hostname**, passes Cloudflare, types the unchanged password, lands on This Week as himself.
Result: existing shared-password sessions end at their next request (re-unlock required); nobody is ever on the 403 path because the identity switch goes live with the code.

**Step 4 - verification (read-only, same day):** `/api/health` = writes false, search-only, 85 tables; Ray: This Week, a customer, Open Contract; Employee Quick Search, Employees On Site, Job App Problems, Sick Hours, Check Weekly Rates, Multiple Jobs, Employee Data Entry > Work History; a second pilot person (different companies) sees only theirs; a person with a shared e-mail, an unknown e-mail and a wrong password are refused; the Railway address without Cloudflare cannot unlock; `/api/auth/unlock-log` shows `cloudflare:<e-mail>` identities. Local equivalent already passed: `tw_pass47_real_staging.py`, `staging_r55.py`.

**Step 5 - pilot, then everyone:** add further people to the access list in groups; monitor the unlock log, 403 counts and the audit trail. Retire the shared password only after separate approval.

## 8. Rollback (never exposes unauthorized data)
| Situation | Action | Effect |
|---|---|---|
| Cloudflare / identity problem, code fine | set `REQUIRE_GATEWAY_IDENTITY=false` and `REQUIRE_INDIVIDUAL_IDENTITY=false`, redeploy `backend` | back to the shared password; the payroll-company windows answer 403 again (they cannot be reached without a person) - access is never wider than today |
| Code problem | redeploy the previous deployments (backend `edb1adc9...`, frontend `c17c79d2...`; Railway "Redeploy" on those deployments), or `git revert` the push and `--from-source` | exactly today's behaviour (9aa13a1); no data or schema change to undo; the 403 gap disappears because the old code has no such rule |
| Cloudflare outage | do not bypass; wait or use the first row | the origin refuses unlock without a verified identity |
| Bad office upload | none needed: a rejected export leaves the mirror unchanged; point-in-time recovery exists | - |
Rollback needs no database restore: the release writes nothing and changes no table.

## 9. Evidence
`tools/this-week-tests/evidence/r55/*.json` (old vs new shared-password probe, individual probes for 10 people, document guard, browser report), `docs/production/this-week-work-history-performance-security-r54.md`, `this-week-authentication-activation-r52.md` (earlier design, superseded here for the sequence), `tools/this-week-tests/evidence/`.
