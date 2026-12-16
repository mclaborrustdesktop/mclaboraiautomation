# Proposal for review: individual identity for the website (not applied)

Status: **proposal only.** Nothing here changes production authentication, replaces the shared password or touches Railway settings. It needs the owner's authorization.

## Why
With one shared passcode every session acts as the staff record named by `SITE_DEFAULT_USER`. The payroll-company permissions (`tblPayrollCoOnSitePermissions`), the salesman scope of the main screen, audit attribution and the `*UserName` columns all depend on knowing **who** is asking. Since round 49/50 the six payroll-scoped windows refuse to guess (403).

## Options (all already supported by the code)
| | A. Cloudflare Access identity (recommended) | B. Per-person trusted devices (`ACCESS_MODE=device`) | C. Per-user login (`ACCESS_MODE=login`) |
|---|---|---|---|
| How a person is identified | the company gateway authenticates the person (SSO / one-time e-mail code, optional MFA) and sends a signed certificate / token; the site matches its e-mail to `tblOfficeStaff.OfficeStaffEmail` (or initials) | an administrator approves each person's WebAuthn device for **that** staff record (`POST /api/auth/devices/{id}/approve {staff, label}`) | each person has a website account (password) |
| Code state | implemented (`GATEWAY_PLATFORM=cloudflare-access`, `CLOUDFLARE_ACCESS_TEAM_DOMAIN`, `CLOUDFLARE_ACCESS_AUD`; passcode or gateway mode) | implemented (`WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`, bootstrap code) | implemented (`WEB_USERS` / `WEB_ADMINS` lists) |
| Shared password | can stay as a second factor behind the gateway, or be retired | none | none |
| Revocation | remove the person in the gateway policy; immediate | revoke the device; immediate | disable the account |
| Work to roll out | create the Cloudflare Zero Trust application for the site, add the staff e-mails, set the three variables, test with two people | register one device per person, approve each, remove the passcode mode | create accounts, distribute passwords |
| Main risk | the e-mail in `tblOfficeStaff` must match the gateway e-mail exactly (unknown e-mail -> 403, by design) | a device approved for the shared record would be a shared identity again | password handling |

**Recommendation: A.** It gives each person an identity with MFA, keeps the shared password optional, is revocable in one place, needs no new application code, and the site already verifies the gateway token (`security.gateway_identity`, session bound to `cloudflare:<identity>`; a request whose gateway identity differs from the session's is ended). **B** is the fallback if a gateway is not wanted: it is already built and ties each browser to one named person; the rule is that **every device is approved for exactly one person** and none for the shared `SITE_DEFAULT_USER` record (the first, bootstrap device belongs to the owner personally).

## Proposed rollout (for approval, in this order)
1. Choose A or B and the pilot people (two or three).
2. Staging first: set the variables on the staging service only; check each pilot person's identity resolves to **their** staff record and that Check Weekly Rates, Employee Hours, Full-Time by Month, Employees On Site, Job Employees and Multiple Jobs return only their permitted companies and answer 403 for an unknown identity.
3. Review every staff member's `tblPayrollCoOnSitePermissions` rows (no rows = no data for that person).
4. Production: enable for the pilot, then everyone; retire the shared passcode (or leave it behind the gateway) only after you confirm.
5. Rollback: restore the previous variables; the six windows return to 403 under the shared passcode (they never fall back to the shared record).

## Verification before deployment (nothing is run against production)
* Unit and browser tests of the rule exist (`this-week-payroll-scope-r50.md`).
* On staging: two pilot identities with different permission sets see different rows for the same week; an unknown identity gets 403 at unlock; a session cannot be moved between identities (the token carries the identity and is checked on every request).
* The audit trail then records the real person for every write.

## Decisions needed from you
1. Option A or B (or C).
2. The pilot people and the e-mail addresses to map.
3. Whether the WCC Payroll / Sales Report, Employee Quick Search and the main screen's salesman scope should get the same fail-closed rule once identity exists (they are listed in the round-50 review; they are not changed now).

## Update - round 51 (preparation, still nothing applied)
* The e-mail -> staff mapping is now strict (`security.staff_for_identity`): exactly one active record, e-mail against e-mail only, common name against initials only.
* `tools/identity/check_staff_mapping.py <url>` is the read-only readiness check (counts only). On the 2026-12 copy it reports 16 active staff, **2 without an e-mail and 4 sharing an e-mail with another active record** (refused by the strict mapping - the office must fix the e-mail column first), and identical company permissions in both models for all 16.
* `REQUIRE_INDIVIDUAL_IDENTITY` (default off) is ready to gate the main This Week screen when identities go live.
* Added to the rollout: (0) fix the 6 staff e-mail records, (1) run the check tool on staging, (2) approve and enable the gateway, (3) enable `REQUIRE_INDIVIDUAL_IDENTITY`, (4) retire or keep the shared passcode.
Full detail: `this-week-identity-and-authorization-r51.md`.
