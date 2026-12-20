# This Week - Round 65 (short report)

Baseline: backend b8c8391, frontend 9fb2ea2. Settings unchanged: SHARED_FINANCIALS=false, ACCESS_MODE=passcode, SITE_MODE=search-only, company scope and write-back OFF. No migrations, no variable changes.

## Fixed (Part A)

| # | Problem | Root cause | Change |
|---|---|---|---|
| 1 | Sick Time, OH (WccCode/WccTracking), WccCode_WccTracking and CPM visible to the shared password; TIA showed `$0.00` | Values derived from pay have no money word in their names, so the name-based policy missed them; the page turned null into `$0.00` | Added them to `financial_policy.py` (list and fast-path filter); API returns null, never 0; TIA/profit boxes blank for null |
| 2 | Wrong rows while loading | Previous answer stayed on screen while the next was pending | Page tracks which selection its data belongs to; shows "Loading assignments..."; late answers ignored |
| 3 | No stale-data warning on This Week | Page has its own window, never loaded the banner | One-line note in the title bar |
| 4 | Misleading empty message | One message for every empty case | Separate messages: loading / select a customer / newer data may not be loaded yet |
| 5 | Headings scroll away in all 4 views | Inline `position: relative` on `<th>` overrode `sticky` | Removed the inline style |

Why R64 missed item 1: it used the same name-based policy to decide what is financial. The new test varies every money input of the row calculation and requires every column that moves to be withheld.

Loading time (8-14 s): about 3,300 single-row lookups per edit-screen request (`_wc_gl` per assigned customer), independent of the chosen customer; about 3.4 s locally, Railway network round trips explain the rest. No performance change made.

## Investigated only (Part B)

- Write endpoints behind New, End, Transfer, Delete, Delete Week: all 11 refused with HTTP 423 under production-equivalent settings; no rows changed.
- `/api/tracking/presence` is exempt from search-only and does a committed DELETE on a business-mirror table (`tblConcurrentOfficeStaff`); its insert fails with 409. Not changed.
- ProjectSort: 34 of 15,806 jobs have a value; live-check weeks are all 2014-2015.
- City, Cell, Mobile, Address: empty at the source for all employees.
- Ryan contract: customer page reads `ContractOnFile` (false everywhere) instead of the date/link.
- Dec 10 data load: documented; a regular refresh lacks a live source pin, scheduler, upload key, alerting and automatic rollback.

## Tests

- Backend suite: 527 passed, 0 failed, 0 skipped. New financial tests: 3 fail on the old policy, 3 pass now.
- Frontend unit tests: 13 passed (3 files). Typecheck clean. Production build OK.
- Browser: R64 21/21, R65 30/30; layouts 980x569, 1366x768, 1920x1080 pass.
- `next lint` is not configured in this project (no ESLint config); it only offers interactive setup.

## Decisions pending (Ray)

1. Keep OH and CPM withheld (done) or show.
2. Fix presence (move to web store or skip while search-only).
3. Customer page contract badge: use date/link.
4. Approve a fix for the ~3,300-lookup contract check.
5. Employee contact data (was the backup scrubbed?), refresh source/scheduler/upload PC, admin-only employee flag.

## Rollback targets

Backend d2cbd6ac (b8c8391); frontend 2dc5c263 (9fb2ea2).
