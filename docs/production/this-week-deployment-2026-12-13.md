# This Week - release of commit 14aeec9 to Railway (2026-12-13)

Authorized by Ray. Pushed to GitHub main: 011cd1a..14aeec9 (aa67b50, 5edfe0e, 47fb5e1, 14aeec9). The pushed diff contained no .env, database, key, certificate, CSV or log file and
no credential pattern (scanner: only the 3 known office-name findings, in a file that was not part of the push).

## Deployment
| Item | Value |
|---|---|
| Source | `git archive 14aeec9`, built from a clean folder (no .env present) |
| Backend deployment | 8cd6d36e-d6a3-4e77-b13c-6aec9038a397 - SUCCESS (previous 26287908-8be9-4e3f-8321-d471aae6766c) |
| Frontend deployment | 66bdf8f6-45f1-4dd0-a6c8-beeee70f3e89 - SUCCESS (previous 48300ed2-8cd5-4896-b2e9-03d8230e8498) |
| Backup | no new manual backup (plan limit of 10 per volume, none deleted); point-in-time recovery restore point 2026-12-13 07:03 UTC plus the daily backups |
| Image | the current backend.Dockerfile; the PDF-capable image was NOT deployed |
| Rollback | redeploy the 011cd1a folder (scratchpad deploy_011cd1a): not needed |
| Unchanged | write-back OFF (health: writes false, search-only), shared password, 85-table schema, SQL permissions, sync schedule, stored documents |

## Live verification (signed-in session, real data)
| Check | Result |
|---|---|
| Pages | /login, /tracking/week, /employees, /customers, /dashboard, /tracking, /system: 200 |
| This Week | week 2026-12-11, The Ryan Company: jobs (Fe Taft BESS 200MW Uxbridge MA ...), real employees and assignments, contract / WC / GL dates; JT&S Energy LLC: 1 assignment (Bemis Solar Project) |
| Fix 1 source label | Banner now reads "Last update from the office McLabor database: Dec 10, 2026, 2:57 PM (59 hours ago; automatic refresh is not set up - the office loads a new copy by hand)"; no "snapshot of November 13" |
| Fix 2 missing file | JT&S Energy LLC > Open Contract: "The file is missing or the Hyperlinks button needs to be clicked." (no developer path); the removed document is still inaccessible |
| Fix 3 System status | Approved schema 85 tables, 958 columns; mode "production: PostgreSQL mirror, read-only for the website"; Website access Read-only (search-only mirror); Write-back Disabled; Write approval on record "None - writes were never approved for this site" |
| Fix 4 Employees header | "176,428 skilled-trades workers" (no "demo database") |
| Fix 5 address box | "5445 DTC Company Greenwood Village CO  80111" (no `&nbsp;`) |
| Fix 6 extra write | selecting customers produced only GET edit-screen and the website-only presence call; no POST /api/tracking/semus-reset (it returned 423 before) |
| Footer | "Search-only copy of the office McLabor system; records are changed in the office" (no "twice a day") |
| Modules | Customers (107,881), Dashboard (179,208 employees), Weekly Tracking (week list, same banner), Accounts Receivable ($1,741,737, as of 2026-11-13 as its own label says), Jobs (15,806): no API error |
| Anonymous | documents, face sheet, WCC report, customers: 401; writes: 423; upload with a wrong key: 401 |
| Health | environment production, writes false, site_mode search-only, 85 schema tables |
| Not changed / not tested | no production data, document or setting was changed; no write was attempted while signed in; PDF and e-mail actions remain unavailable (refused) |

Remaining on live (unchanged by this release): data is from the 2026-12-10 export; the Health Ins label has no count; `build` in /api/health still reads
"this-week-controls-2026-12-11" (the label was not bumped in this release); the Railway variable SYNC_SOURCE_LABEL still holds the old remark (the code hides it).
