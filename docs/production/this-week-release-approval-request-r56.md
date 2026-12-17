# This Week release - approval request for Ray (round 56)

Release candidate: commit `52cacac` (the docs/tools commits on top change no code). Live today: `9aa13a1`. Nothing has been pushed, deployed, or changed in GitHub, Railway, Cloudflare, DNS, staff records, SERVER-1 or the Access files. Production write-back stays OFF; the approved schema is unchanged.

## What was verified in round 56 (local staging, approved Computer 27 data, production-shaped build)
| Question | Result |
|---|---|
| Does a push to GitHub `main` deploy by itself? | **No.** Railway lists no deploy triggers for `backend` or `frontend` (queried read-only) and the repository has no workflow files. A deploy only happens when someone runs `railway redeploy --from-source`. The push and the deploy are two separate, separately authorized steps. |
| Can the Railway address be used to get around individual login? | **No** (25/25 probes, through the website's own `/api`, the only public address; the backend has no public address). Refused: password alone, plain e-mail headers, tokens with a forged signature / other audience / other Cloudflare team / expired / unsigned, e-mails that are not staff records, a stolen session token without the company sign-in, one person's session with another person's identity. |
| Is the shared password still the second step? | **Yes.** Right person + wrong password = refused (401); right person + right password = signed in; password without the company sign-in = refused. The password itself is unchanged. |
| Do protected This Week windows work for authorized users? | **Yes.** Ray's record (RMV; ray@mclabor.com maps to exactly one active record) and a second pilot (EOH) both open Employee Quick Search, Sick Hours and Assigned Employee Search; the earlier 10-staff browser run (43/43) opened every window. Unauthorized payroll companies and customers return 403/404 (earlier real-data matrix, unchanged). |
| Rollback | **Tested twice on the real-data mirror.** (a) Individual-authentication flags off on the new code: shared password works again; the payroll-company windows answer 403 (they cannot be reached without a person); WCC report and Vacation Hours stay closed; writes refused. (b) Previous release `9aa13a1` started on the same data: today's behaviour returns. Customer, document and tracking routes give the same answers in (a) and (b) (16 sampled rows, identical). Rollback is never wider than today. |

Honest limit: rollback returns to what the shared password shows **today** (customers, documents and the older windows are visible to anyone holding the shared password). Individual login is what closes that; rolling it back reopens it. Rollback (a) is the safer of the two because the payroll-company windows stay closed.

## Not done, because it needs the website owner (Cloudflare) - the real-Cloudflare staging test
I cannot run the test against the actual Cloudflare Access configuration until the owner creates it. Local staging proved the code against a Cloudflare-style token (signature, issuer, audience, expiry checked by the production code), but not Cloudflare itself. What is needed:
1. **Hostname** for the website, e.g. `thisweek.mclabor.com` (owner picks). It would be added as a custom domain on the Railway `frontend` service and proxied by Cloudflare. A separate staging name (e.g. `staging-thisweek.mclabor.com`) is recommended for the first test.
2. **Cloudflare Zero Trust**: team domain (`<team>.cloudflareaccess.com`), a self-hosted Access application for that hostname, and an Allow policy listing only the pilot e-mails. I need the team domain and the application's AUD tag (two values, not secrets).
3. **Pilot users**: Ray (RMV) plus at least one other. EOH was tested; any of RON, KH, RA2, RA3, S-L, LR, CB, NR also qualifies.
4. **A staging Railway environment** (a copy of production's services and database), deployed with `railway up` from the local 52cacac so nothing goes to GitHub. Costs a second set of Railway services for the test period.
Then I run the same probes against the real hostname with Ray's and the pilot's real Cloudflare sign-in.

## Six staff identities that cannot sign in individually
The website never edits `tblOfficeStaff`; fixing e-mails is done in Access by the office. Ray decides for each: **correct** (give a unique work e-mail) or **exclude** (they keep no access to payroll-company windows).
| Initials | Record | Problem | Payroll-company permissions held |
|---|---|---|---|
| 0 | Tech Support | no e-mail (shared/service-style record) | 10 |
| 1 | Database Admin | no e-mail (shared/service-style record) | 4 |
| BMV | Brian Mc Veigh | same e-mail as BMcV (looks like a duplicate record) | 11 |
| BMcV | Brian Mc Veigh- | same e-mail as BMV | 11 |
| SJ | Seamus Johnston | same e-mail as AN | 7 |
| AN | Arisa Namiki | same e-mail as SJ | 6 |
Suggested: correct SJ and AN (two people, one e-mail); BMV/BMcV is one person with two records - keep one active, or give each a distinct e-mail; exclude 0 and 1 unless real people use them. Until decided, these six are refused at the password screen once individual login is on (10 of 16 active staff can sign in).

## Decisions requested from Ray
1. **Hostname** for the website (and whether to test first on a staging name).
2. **Individual login**: approve Cloudflare Access with the e-mail allow-list above, and the required settings (`GATEWAY_PLATFORM=cloudflare-access`, team domain, AUD, `REQUIRE_GATEWAY_IDENTITY=true`, `REQUIRE_INDIVIDUAL_IDENTITY=true`) on the backend.
3. **Pilot users**: Ray (RMV) + which other(s). Production access list today is `WEB_ADMINS=RMV` only; confirm who else is on it.
4. **Six staff**: correct or exclude, per the table.
5. **Production deployment**: separate written go for (a) push of `52cacac` to `main` (fast-forward, 27 local commits), (b) Railway redeploy of `backend` then `frontend`, (c) activation of individual login **in the same window** - code and login go live together because the payroll-company windows fail closed (403) under the shared password alone. Runbook: `docs/production/this-week-release-runbook-r55.md`.

## Can production be released safely?
Code: yes - verified end to end locally. Release: **not yet**; it still lacks items 1-4 above (Cloudflare Access does not exist yet, so individual login cannot be activated) and the real-Cloudflare staging run. Releasing code alone, without individual login, would close Employees On Site, Employee Quick Search, Sick/Vacation Hours and all Assigned Employee Search modes for everyone until login is activated.

Evidence: `tools/this-week-tests/r56_origin_probe.py`, `tools/this-week-tests/evidence/r56/`.
