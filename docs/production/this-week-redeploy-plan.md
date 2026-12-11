# This Week - why the live screen was empty on 2026-12-10, and the redeployment procedure

Status: the live site is back on the 7 December build (commit 84993e6). The new build (commit 11d9555) is NOT live.
No real office record was transferred. No SQL permission was changed. Production write-back is OFF.

## 1. What happened

| Time (UTC) | Event |
|---|---|
| 16:58 | Manual Railway backup of the production database (1.93 GB); point-in-time recovery on |
| 16:59 | Backend deployed from 11d9555; the mirror upgraded add-only from 41 to 85 tables, 157 columns added to existing tables |
| 17:00 | Frontend deployed from 11d9555 |
| 17:05 | Live check: This Week showed the new layout and "The logged in user is not set up as a salesman and cannot view Tracking records."; Assigned Cust empty |
| 17:17 | Both services rolled back to 84993e6; This Week shows records again (week of 2026-11-20: 259 assignments, 82 customers) |

The production database was not restored and did not need to be: the upgrade only added empty tables and empty columns, which the 7 December build ignores.

## 2. The exact reason This Week was empty

The new screen applies the Access customer rules (FillCustomerSelectDropDown, SetPullDownSalesmanSeeCustomersID, FillOfficeStaffSalesman,
qryContractWithPermissions). Those rules read columns and tables that the live mirror had only just gained, so they held no values:

| Rule in Access | Reads | State on the live mirror |
|---|---|---|
| The user must be a salesman with a "see customers" value | tblPullDownSalesman.PullDownSalesmanSeeCustomersID | new column, empty -> every user is "not set up as a salesman" |
| The customer list = profile type 1 and shown in tracking | tblCustomer.CustomerProfileTypeID, CustomerShowInTracking | new columns, empty -> no customer qualifies |
| Own customers = salesman or contract salesman | tblCustomer.ContractSalesmanID (SalesmanID was already there) | new column, empty |
| Other salesmen the user may see | tblPullDownSalesmanSeeOtherSalesmen | new table, empty |
| Payroll companies the user may see | tblFeature / tblOfficeStaffPermission ("Contract With" permissions) | already synchronized on 13 November; content not inspected |

The first row alone produces the message; the second alone would empty the list. The 7 December build had none of these rules: it listed every customer.

This is a data gap, not a layout or code fault. In total the upgrade left 44 new tables (373 columns) and 170 new columns on 15 existing tables empty:
tblCustomer 52, tblEmployee 33, tblTracking 16, tblProject 13, tblPullDownReferralAgencies 10, tblPullDownContractWith_PayrollCo 9, tblEmployeePayrollCoOnSite 9,
tblEmployeeB 8, tblEmployeeContacts 6, tblEmployeeNotes 6, tblCustomerContacts 2, tblPullDownSalesman 2, tblPullDownStates 2, tblPullDownPayrollCoOnSite 1,
tblPullDownStatusFlag 1.

Why testing missed it: the synthetic office database used for production-shape tests left exactly these columns empty, and the rehearsal counted a refusal
(HTTP 200 with a message) as a pass. Both are corrected (section 5).

## 3. Is a fresh office export sufficient?

Yes for the mechanism, with two conditions that only the office data can answer:

1. The export must be the new 85-table / 958-column one, loaded by the new build (the 7 December build refuses any column set other than its own 41 tables).
2. The staff member the shared password signs in as (Ray's own office staff record) must, in the office data,
   - have a row in tblPullDownSalesman with a "see customers" value (1, 2 or 3), and
   - hold the "Contract With" permission for each payroll company whose customers should be listed.
   If Ray can open This Week in Access under his own name and sees customers there, both are true. If not, the website will refuse exactly as Access would,
   and the fix belongs in the office's own permission screens, not in the website.

Nothing is invented on the website: no salesman mapping, no default "see everything".

## 4. The shared password and the Access salesman rules

- The website keeps its one existing password. It signs every visitor in as one office staff record (the site's default user: Ray).
- The Access rules are then applied to that record from the office's own rows. So everyone who has the password sees This Week with Ray's scope:
  the customers Ray's salesman row, his see-other-salesmen rows and his Contract With permissions allow, and nothing beyond.
- Consequence to accept knowingly: the website cannot narrow the view per staff member, because the shared password does not say who is at the keyboard.
  A salesman limited to his own customers in Access sees Ray's wider scope on the website. Narrowing per person needs individual sign-in, which is not proposed here.
- If the default user has no valid salesman setup, the screen stays closed (the refusal above). It never falls back to showing all customers.

## 5. Test with representative data (done locally, synthetic records only)

`rehearse_mirror_upgrade.py` on a real PostgreSQL: the live build creates and fills a 41-table mirror; the new build upgrades it; a full sync refreshes it.

| Stage | Result |
|---|---|
| After the upgrade, before any refresh | Same refusal as on the live site (the incident is reproduced) |
| After the refresh | Customer list filled; 99 page routes read, no server error; every write refused (423) |
| Staff with "see all" (3), both payroll companies | 842 listed = 842 expected, all readable |
| Staff with "own only" (1), one payroll company, one other salesman | 147 listed = 147 expected (own + the other salesman's, that company only) |
| Staff with value 2 | 842 listed, 187 readable (own) |
| Salesman row without a value; staff with no salesman row | Refused, 0 listed |

The synthetic office database (`backend/app/synthdb.py`) now carries permission data (see-customers values, see-other rows, Contract With /
Payroll Company On Site permissions, profile type, show-in-tracking), so production-shape tests exercise these rules from now on.

## 6. Redeployment procedure

Order matters: the new build must be live before the new export can be loaded, so there is a window in which This Week is closed. Do it outside office hours.

Before the day:

1. Ray confirms in Access that his own login opens This Week and lists customers (section 3, condition 2).
2. Ray authorizes the transfer of the 85-table export (real office records leave the office PC over HTTPS to the website's database).
   The approved column list is `tools/access-export/approved-columns.json` (85 tables, 958 columns; no pending round-16 item, no restricted column).
3. Rebuild the export package so the exporter carries the new column list: `tools/access-export/New-StaffPackage.ps1` with the same server, label and upload
   address as before. The upload key stays where it is; it is not regenerated.
4. Dry run without transferring anything: run the exporter with `-Tables <three small tables> -Limit 5` into a local folder to confirm the Access links can read the
   new columns. A partial export cannot be uploaded (the website refuses it). If a column cannot be read, stop: that is a SQL permission question for the server
   administrator (`tools/prod-check/proposed-grants-production.sql`), not something to work around.

On the day:

5. Take a manual Railway backup of the Postgres volume.
6. Deploy backend, then frontend, from the approved commit (`railway up --service backend --detach`, then `frontend`). Check `/api/health`: 85 schema tables, writes false.
7. Run the full export and upload from the office PC (`2-Export-and-upload.cmd` in the package). Last time: about 40 seconds to export, about 14 minutes for the website to load.
8. Check on the live site: last-updated status is fresh; This Week lists customers for the newest week with assignments; Assigned Cust is filled; three secondary
   windows open; a save is refused (423); Employees, Customers, Dashboard and Accounts Receivable answer.
9. If step 7 or 8 fails: redeploy 84993e6 (the folder used for the rollback on 10 December works as is). The database needs no restore.

Still true after a successful redeploy: the data is as fresh as the last export (the twice-daily schedule is not active), write-back is OFF, the round-16 imports
are refused, documents and templates are not on the server, and client acceptance is open.

## 7. Small defects found during the deployment (not yet fixed)

- Two backend workers start the mirror upgrade at the same moment; one logs "Mirror schema check failed" (a create-table race) while the other completes it.
  Harmless on 10 December, but it should be serialized.
- The build label in `/api/health` is hard-coded and still reads `employee-search-2026-12-07` in the new commit.
- A refusal by the customer rules should be shown on the health / status page so a data gap is visible without opening This Week.
