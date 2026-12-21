# This Week - Round 66 (short report)

Baseline: deployed main 1d7838c (R65). Settings unchanged: SHARED_FINANCIALS=false, ACCESS_MODE=passcode, SITE_MODE=search-only, company scope and write-back OFF. No migrations, no variable changes, no production data writes.

## Changes

| Item | Change |
|---|---|
| Presence | `/api/tracking/presence` and `/presence/leave` do nothing while search-only (no insert, no delete, no commit). The box is a disabled field, as in Access. |
| Write guard | The search-only guard (`_production_read_only`) used suffix and prefix matching; it now uses an exact list of route shapes (`EXEMPT_WRITE_ROUTES` in `main.py`). A new route that merely ends or starts like an allowed one is refused (423). |
| Browser gating | Transfer, home-page Delete Week and Delete Blank Employees show the search-only message and send no request. |
| Contract badge | Customer screens show "On file" when the flag OR a contract date OR a contract file link exists (`ContractDisplayOnFile`, display only; data and the This Week Contracts check are unchanged). |
| Loading speed | The WC/GL certificate-date check made about 3,300 single-row lookups per request; it now uses a few set-based queries. Output identical on 8 weeks and 21 customer-weeks. |
| Design | Contract Date shown as m/d/yyyy; the three page-drawn combos (View, Additional Notes, Additional Notes Schedule) are Calibri 11 pt on white; the pressed Tracking toggle keeps Access's white back color with a black frame; the Help Topics pop-up keeps its Access size and the overlay scrolls in a smaller window; Tab walks the form-level controls in the Access TabIndex order. |

## Speed (local, shared-password view, real-data mirror)

| Request | Before | After |
|---|---|---|
| Week-only (all assigned customers) | 3.17 s | 0.52 s |
| One customer | 3.12 s | 0.41 s |

Not timed on Railway, where each statement is a network round trip (the 8-14 s seen live).

## Tests (final code)

- Backend suite: 535 passed, 0 failed, 0 skipped, 4 warnings (849 s). It was 527 before Round 66; the 8 new tests are in `test_round66_write_guard.py`.
- New tests: `backend/tests/test_round66_write_guard.py` (8 tests; the guard, presence, statement-count and contract-display tests fail on the R65 code).
- Frontend unit tests 13 passed; typecheck clean; production build OK. `next lint` is not configured in this project.
- Browser: R64 21/21, R65 30/30, R66 16/16, layout suite 56/56 (R65 also covers 980x569, 1366x768, 1920x1080).

## Part A parity (frmTrackingEdit and its subforms, 1,102 items, strict: MATCH only if a test passed today)

| Class | Items |
|---|---|
| MATCH | 124 |
| UNVERIFIED | 445 |
| BLOCKED BY POLICY | 279 |
| NOT APPLICABLE | 198 |
| PARTIAL | 38 |
| BLOCKED BY DATA | 16 |
| MISSING | 2 |

Total parity 11.3% (124 / 1,102). Achievable parity 19.8% (124 / 625). 292 of the UNVERIFIED items are static layout controls whose geometry was measured to the pixel by the Round 66 design run (a measurement, not a regression test); counting them gives 37.7% total and 66.6% achievable. Part B (the 81 forms opened directly) and the deeper forms were not re-tested.

## Open items

- Suites that fail or crash on unchanged code (not fixed): `tw_pass25` (HTTP 404 on a face-sheet request), `tw_pass38` (Employee Hours By Week report, 0 rows), `tw_pass39` (357/365: Employee Hours By Week/Month and Full-Time Employees by Month report buttons load 0 rows). `tw_pass44` needs the individual-login key directory and was not run.
- 153 non-layout Part A items have no passing test (Project/Assigned Customer/Assigned Job drop-downs and buttons, hours cells, Co Contacts fields, WC/GL and contract links, send-as-text, Select buttons, status-flag edits).
- Alt accelerator keys (Alt+S, Alt+H and the `&` keys on every built form) are not handled.
- Tab order covers the form-level controls; controls inside subforms and the datasheet are unchanged.
- The pressed look of an Access toggle is theme-drawn; only the measured back color was matched.
- "Who else is editing" is off while the site is search-only.
- Speed gain not yet measured on Railway.
- Business-data gaps (tables and columns outside the approved 85) are listed in the Round 66 pre-check report.
