# Individual authentication - recommended implementation, isolated test results, release sequence and rollback (round 52)

**Status: prepared and tested in isolation only.** Nothing was deployed; Railway variables, the shared password, DNS and Cloudflare were not touched.

## 1. Recommended implementation
**Cloudflare Access in front of the site, with the existing shared password kept as a SECOND factor** (`ACCESS_MODE=passcode`, unchanged), and two new switches that make the identity mandatory:

| Variable | Value | Effect |
|---|---|---|
| `ACCESS_MODE` | `passcode` (unchanged) | the password screen stays |
| `GATEWAY_PLATFORM` | `cloudflare-access` | the gateway's signed token names the person |
| `CLOUDFLARE_ACCESS_TEAM_DOMAIN` | `<team>.cloudflareaccess.com` | the issuer; keys are fetched from `https://<team>.../cdn-cgi/access/certs` |
| `CLOUDFLARE_ACCESS_AUD` | the application's AUD tag | the audience the token must carry |
| `REQUIRE_GATEWAY_IDENTITY` | `true` (new) | an unlock needs a VERIFIED identity that maps to exactly one active staff record; no fallback to `SITE_DEFAULT_USER`; a session whose request has no matching identity is refused every time |
| `REQUIRE_INDIVIDUAL_IDENTITY` | `true` (new) | the main This Week screen's user-dependent routes and a customer opened by id follow the individual's own scope |

Why this and not the alternatives: it identifies each person (SSO / one-time code, optional MFA at Cloudflare); it keeps today's password screen and session lifetime, so staff see one extra sign-in and nothing else changes; it needs no new application login, no per-device registration and no password handling; it is revocable in three independent places (the Cloudflare policy, `tblOfficeStaff.OfficeStaffActive`, the permission rows); it is reversible by switching two variables back. Device approval (`ACCESS_MODE=device`, one WebAuthn device per person) is the fallback and already works; per-user passwords (`ACCESS_MODE=login`) are the least attractive.

What the server verifies (production code, not test doubles): RS256 signature against the team's published keys, issuer, audience, `exp` and `iat` (30 s leeway) and an `email` claim; the plain `Cf-Access-Authenticated-User-Email` header and any client-supplied identity header are ignored. The e-mail then maps to **exactly one active** `tblOfficeStaff` record by e-mail only (none, or several active records, is a 403); the session token is bound to `cloudflare:<email>` and refused if the next request names somebody else or nobody. The payroll-company permissions of BOTH models are enforced per request.

## 2. Does it work completely in isolated testing? Yes
* `backend/tests/test_individual_auth_e2e.py` (7 tests, the full production code path with only Cloudflare's key source replaced): refusals (no token, forged signature, wrong audience / issuer, expired, unknown e-mail, inactive record, shared e-mail, wrong password), the unlock names exactly the person (audit log shows `cloudflare:<email>`), a session cannot be moved to another identity or used without the gateway, a pre-activation shared-record session is refused, the eight windows show each person only their companies (alice {1}, bob {2,3}, carol none, fay with the two models disagreeing), exports and Delete Assignments cannot reach another company, revoking a permission / deactivating a person takes effect on the next request, switching the two variables off restores today's behaviour, and the main screen's customer list follows each person (See Customers 1 / 3 and Access's "not set up as a salesman" refusal; a customer outside the list cannot be opened by id).
* `tools/this-week-tests/tw_pass44_individual_auth.py` (49 checks, real browser + the real password screen, backend started by `start_isolated_backend_cf.py` with a local RSA key pair): three people unlock with the password plus their gateway token, the windows open and show only their companies, the other person's rows are disjoint, an export of the other company's row is refused (403), the WCC report refuses another company, a session fails with another person's token or none, deactivating a person ends the session at once.

## 3. The eight protected windows for authorized staff
All eight answer 200 with only the person's companies in the isolated flow (Check Weekly Rates, Employee Hours, Full-Time Employees by Month, Employees On Site, Job Employees, Multiple Jobs, Employee Quick Search, WCC Payroll / Sales Report). On **real data** two stay closed regardless of identity: Full-Time by Month (needs `tblEmployeeB.EmployeeExcludeFromReports`) and the WCC report (its fields are not approved) - this round does not open them.

## 4. Exact release sequence (nothing in it is authorized yet)
0. **Prerequisites (office / owner):** (a) correct the six active staff records with a missing or shared e-mail (`tools/identity/check_staff_mapping.py` lists the counts; the website never edits `tblOfficeStaff`); (b) confirm every person's permission rows in both models; (c) decide the pilot group.
1. **Cloudflare (separate authorization):** create the Access application for the production host with an allow policy limited to the staff e-mails; note the team domain and AUD tag. No Railway change yet.
2. **Staging rehearsal:** deploy the release candidate commit to a staging Railway service with the variables of section 1 and test with two pilot people: each unlocks as themselves, sees only their companies; an unknown e-mail, a removed person and a wrong password are refused; run `tw_pass44` equivalents by hand. Keep production on the old build.
3. **Release the code to production with both new variables OFF** (`REQUIRE_GATEWAY_IDENTITY=false`, `REQUIRE_INDIVIDUAL_IDENTITY=false`, Cloudflare variables unset): behaviour = today's, except the eight windows answer 403 under the shared passcode (the fail-closed rule is not switchable; it cannot expose data). Verify the unscoped windows and the main screen.
4. **Set the Cloudflare variables, then `REQUIRE_GATEWAY_IDENTITY=true`** on production. Existing shared sessions end at their next request (re-unlock needed). Pilot people confirm the eight windows; everybody else keeps the sign-in.
5. **Set `REQUIRE_INDIVIDUAL_IDENTITY=true`** after the pilot confirms the main screen shows the right customers per person.
6. Monitor: unlock log (`/api/auth/unlock-log`), 403 counts, the audit trail names persons. Retire the shared password only after separate approval.

## 5. Rollback (never exposes unauthorized data)
* Step 5 -> set `REQUIRE_INDIVIDUAL_IDENTITY=false`: the main screen returns to the identity of the session; payroll windows keep their rule.
* Step 4 -> set `REQUIRE_GATEWAY_IDENTITY=false` and remove the Cloudflare variables: the site returns to the shared password. The eight windows go back to 403 for those sessions (they cannot be reached by a shared session in production - the rule does not depend on these variables), so a rollback cannot widen access.
* Code rollback: redeploy the previous Railway image / commit. The newer windows disappear with it; no data or schema change is involved (the release writes nothing and changes no table).
* Cloudflare outage or lock-out: do **not** bypass; fix the policy or use the rollback above. The origin refuses requests without a verified identity once `REQUIRE_GATEWAY_IDENTITY` is on.

## 6. Requirements for a safe Railway release (checklist)
1. Authorization to push and deploy; the exact commit (this document's commit) and its Docker image built from it.
2. `ACCESS_MODE=passcode`, `SITE_PASSWORD_HASH` / `SITE_PASSWORD_LABEL` unchanged; `SYNC_API_KEY` / `UPLOAD_API_KEY` **unset** (SERVER-1 synchronization paused); write-back OFF (`SITE_MODE=search-only`); the approved 85-table schema untouched (the release adds no table or column).
3. Cloudflare Access application and the six staff e-mail fixes (steps 0-1).
4. The frontend must forward `Cf-Access-Jwt-Assertion` / the `CF_Authorization` cookie to the API (the Next.js proxy does; shown by the browser test, which sends the header only to the frontend).
5. Staging rehearsal passed (step 2); the rollback variables prepared.
6. Known limits to accept: see `this-week-identity-and-authorization-r51.md` and section 7.

## 7. Additional sensitive-data risks found (not changed in this round)
Access relies on payroll-company permissions in more places than the eight windows; the website does **not** yet apply them there (the data are visible to any signed-in staff member, including shared-passcode sessions):
* **Assigned Employee Search** (Job App Problems, MLS, Deleted Employees, Email Addresses, Smart Phone, Attendance, Employee Licenses): employee names, phones and e-mail addresses across all companies; Access limits the company pick-list (`qryPullDownPayrollCoOnSite_Permissions`).
* **Sick Hours / Vacation Hours reports**: Access joins the permission query in its append queries; the website does not (on real data these are limited by missing approved tables).
* Employee search / employee pages, the Tracking Search and the 16 customer- or project-keyed routes: Access applies no company join (the restriction is only the main screen's drop-downs), so the website matches Access - but with individual identities these could be tightened.
* Employee Quick Search returns every permitted-company employee (about 179,000 rows on the real copy, with city, state and mobile phone), as Access does.
Recommendation: authorize applying `payroll_scope` to the first two groups in the next round (same one-line rule; they would then also answer 403 to shared sessions).
