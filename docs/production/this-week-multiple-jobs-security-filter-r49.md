# Multiple Jobs per Employee - payroll-company security filter (round 49)

Approved by the owner before the production release of this form.

## What changed
`GET /api/tracking/multiple-jobs` now limits the result **on the server** to the payroll companies on site the signed-in staff member is permitted to see (`tblPayrollCoOnSitePermissions`, the same permission model as Check Weekly Rates, Employee Hours, Full-Time by Month and Employees On Site). The frontend does no filtering of its own; it shows what the API returns.

* `report_forms.multiple_jobs(db, week_end, pcos=None)` - with `pcos=None` the original Access calculation runs unchanged (kept for parity comparisons); the route always passes the caller's scope.
* `security.payroll_scope(request, db, user)` - resolves the scope for the request and **fails closed**.

## Intentional differences from the Access query
The Access queries (`qryMultipleJobsPerEmployeeSearchCount` / `_Append` / `_UpdateMisc`) have no payroll-company join. The website adds one, on purpose:

1. Only assignments (`tblTracking.PayrollCoOnSiteID`) of permitted companies take part. A tracking row without a company, or of a company the staff member may not see, is excluded.
2. The `Count(ProjectID) > 1` test is made **on the permitted rows only**. An employee with one job in a permitted company and one in a forbidden company is therefore not listed: otherwise the second job's existence would leak through the count even though its row is hidden.
3. Nothing else changes: joins, the INNER JOIN of the customer week, the salesman initials, `NotMostRecent`, the sort.

For a staff member who may see every company the result is identical to Access.

## Fail-closed rule (production / real data)
The shared website password does not say who is asking. In production the scope is established only when the request is tied to one person:

| Access mode | Scope established? |
|---|---|
| `login` (per-user sign-in) | yes - the signed-in account's own permissions |
| `gateway` | yes - the gateway identity |
| `passcode` / `device` **with** a verified gateway identity (Cloudflare Access) | yes - that person's staff record |
| `passcode` / `device` **without** a gateway identity (everyone acts as `SITE_DEFAULT_USER`) | **no -> HTTP 403, no rows** |

No permission is invented and nothing defaults to unrestricted access. A staff member with no permission rows gets no rows. Demo / test environments keep using the demo account's permission rows.

Consequence for the current production setup: while the site is on the shared passcode without a Cloudflare Access identity, **Multiple Jobs per Employee returns 403** ("This list is limited by payroll company, and this session is not tied to one person ..."). It becomes available when each user signs in individually or the gateway identity is enabled.

## Exports and other paths
* The grid, the saved views and the report are built from the API response only; Export View posts the rows already on screen (nothing is re-read server-side), so forbidden-company rows cannot reach an export.
* The Delete Assignments button deletes by tracking id and is a write: refused (423) while write-back is OFF. When write-back is later enabled, that route needs the same company check before it may be used on this form (open item, not part of this release).
* Not changed in this round: Current Jobs, All Jobs, OCIP / Rate / Shift Differential Jobs (no employee data; Access has no company join) and the older forms that already used `permitted_pcos` directly with the signed-in user (they keep their behaviour; they do not yet apply the fail-closed identity rule - listed in the release-readiness report).

## Tests
Backend (`tests/test_class_b_forms.py`):
* `test_multiple_jobs_payroll_scope_positive_and_negative` - employees A (two jobs, company 1), B (two jobs, company 2), C (one job in each). Scope {1,2}: all six rows (equals the unrestricted engine). Scope {1}: only A; no id of B or C appears anywhere in the response body. Scope {2}: only B. Scope {}: nothing. Direct API requests with the same token.
* `test_multiple_jobs_scope_fails_closed_without_an_individual_identity` - production + passcode / device without a gateway identity: 403 from the function and from the route (no `rows` key); with a gateway identity or the per-user login the scope resolves.

Browser (`tools/this-week-tests/tw_pass42_multiple_jobs.py`, 35/35): the account is limited to each single company in turn, the real Refresh button is pressed, the grid shows only that company's rows and equals a direct API request; with no permitted company the grid and the API are empty; the scope is restored and the full grid returns.

Access parity (`tools/access-compare/r45_cmp.py multijobs`): the unchanged saved queries were run in real Access on (a) all companies and (b) each single company's rows; the website, limited to the same company, matches in all four runs (0 differences, 28 rows across the runs).
