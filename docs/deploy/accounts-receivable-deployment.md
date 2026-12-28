# Accounts Receivable — Production Deployment Runbook

Status: **prepared, not executed.** Nothing is uploaded or deployed until the owner gives the final GO.
Last validated locally: 2026-11-30. Baseline total owed **$1,741,736.83** (322 open invoices, 115 customers).

The AR report is read-only and reproduces the Microsoft Access report `rptAccountsReceivableReport`.

---

## 0. Reconciliation (why the screenshot differs from the website) — RESOLVED

The Access AR report reads `tblQBOpenInvoices` as a **live linked ODBC table on the office SQL Server**
(not stored data). The total is a live QuickBooks balance that changes with every payment and new invoice.

- Screenshot (earlier capture): **$1,504,069.24** — capture date not recorded in the image (needs the client;
  the lower figure implies a date before 2026-11-13).
- Authorized extract used to build/verify the website: **$1,741,736.83**, QuickBooks **as-of date 2026-11-13**
  (proven: `InvoiceDate + Aging` = `DueDate + Aging` = 2026-11-13 for all 322 invoices; the office Access file is
  named "11-06" but its linked QuickBooks data was last refreshed 2026-11-13). Read into the local extract 2026-11-30.
- Difference **$237,667.59 (13.6%)** is ordinary AR movement between the two capture dates. It matches **no**
  filter, aging cap, legal-status, salesman, customer or date-slice of the extract, and the source has no history,
  so the earlier figure cannot be regenerated from current data. To tie it to an exact date, supply the date the
  screenshot was taken and re-read the live balance for that day.

**Every calculation, aging band, legal split, over-term and total matches the Access report to the cent** (verified
twice: via the API against the extract, and via the production views over the raw source tables).

---

## 1. What changed (all local, committed, not pushed)

**Backend**
- `tools/prod-check/required_schema.json` (+ regenerated `backend/app/_schema_data.py`,
  `backend/app/_data/required_schema.json`, `tools/access-export/approved-columns.json`): approved 4 raw AR source
  tables — `tblQBOpenInvoices`, `tblPullDownLegalStatus`, `tblPullDownCustPaymentStatus`,
  `tblPullDownCreditTermLimits` — and 3 AR columns on `tblCustomer` (`LegalStatusID`, `CustPaymentStatusID`,
  `CreditTermLimitID`). 33 → 37 approved tables. No sensitive columns added.
- `backend/app/_data/ar_views.sql` + `backend/app/arviews.py`: two denormalizing views `ar_open_invoices` and
  `ar_customer` over the raw mirror tables (resolve legal/payment/credit-term/salesman lookups). Re-created
  idempotently by `syncmirror.bootstrap()` after every mirror build; also runnable standalone.
- `backend/app/routers/accounts_receivable.py`: AR report endpoints, **gated by `financials.view`** (admins +
  `FINANCIALS_VIEWERS` only). Unchanged calculation logic.
- `backend/app/security.py`, `backend/app/config.py`: `financials.view` feature + `FINANCIALS_VIEWERS` allowlist.

**Frontend**
- `src/app/accounts-receivable/page.tsx`, `src/components/AppShell.tsx`: AR page + sidebar item, gated by
  `financials.view`; `src/lib/api.ts`, `src/lib/types.ts`: AR client + types.

**No change** to AI Automation / AI search, the Modern Dashboard plan, or the Classic Interface plan.

---

## 2. Pre-flight (before the first financial-data transfer) — GATES

> **⚠ SOURCE-OF-TRUTH CORRECTION (2026-12-01).** The 37-table export must be produced by a **production-connected
> machine with live read access to the office database** (`DATABASE=McLabor` on the live server, observed in the
> links as `SERVER=10.1.10.27`). **The snapshot Access files and the local extract on the dev/office PC used to
> build and verify this feature are NOT a production source** — that PC does not have access to current production
> records. In particular the local AR extract is the QuickBooks position **as-of 2026-11-13 (stale)** and must
> **never** be uploaded to production (it would overwrite live balances with an outdated snapshot). Verified by
> metadata probe: in the MLS Access file all 37 approved tables — including `tblQBOpenInvoices` and the 3 AR
> pulldowns — link to a **single** source (`McLabor`), so one production-connected Access file *can* export all 37
> in one run. What remains to confirm is that a machine with **live** access to that source runs the export.

1. **Owner GO** for the cloud transfer of financial data (invoice balances). Standing rule: do not move client
   records to Railway without explicit authorization.
2. **Confirm `FINANCIALS_VIEWERS`.** Until the additional staff IDs are confirmed, leave it **empty** — only website
   administrators can open AR. Add initials/OfficeStaffIDs (comma separated) later; no redeploy of data needed.
3. **Verified LIVE production export source.** Confirm the machine that runs the twice-daily export (a) has the
   updated 37-table `approved-columns.json` installed, and (b) has **working, current** read access to the office
   `McLabor` database for all 37 tables — through the Access links (the SQL login stored in them) **or** a hardened read-only SQL
   login (then extend its `SELECT` grants to `tblQBOpenInvoices`, `tblPullDownLegalStatus`,
   `tblPullDownCustPaymentStatus`, `tblPullDownCreditTermLimits`, and the 3 new `tblCustomer` columns — see
   `tools/prod-check/on-server/Setup-ReadOnlyLogin-OnServer.ps1`). **Proof of life:** a fresh run of
   `Export-ApprovedTables.ps1` on that machine emits **37** table files and the manifest's `latest_activity` /
   AR `DueDate`+`Aging` resolves to a **current** date (not 2026-11-13). Client/DBA action — not done from here,
   and the live server is never contacted from the dev environment.

---

## 3. Deploy (code) — after GO

> **⚠ ORDERING IS CRITICAL — deploy the backend and cut the office over to 37 tables in the SAME window.**
> The upload validator (`backend/app/syncagent.py` `ExportSource`) refuses any export that is **missing an approved
> table**. This deploy raises the approved set 33 → 37. If the backend goes live on 37 tables while the office is
> still exporting 33, **every twice-daily upload is refused and the whole mirror (Employees, Customers, Jobs,
> Tracking, AI Search) stops refreshing.** So do NOT push/redeploy the backend ahead of time. Sequence:
> 1. First update the office PC to export 37 tables: install the new `approved-columns.json` (37 tables) and confirm
>    the office read access in §2.3, so the next export will include the 4 AR tables.
> 2. Then push + redeploy (below).
> 3. Then run the office export/upload once (§4) in the same window.
>
> Verify step 1 with: `tools\access-export\Export-ApprovedTables.ps1` produces 37 table files **before** redeploying.

```bash
# from the repo root — only after the office is ready to export 37 tables
git push origin main                       # pushes commits (AR report, financials gate, AR export/views)
railway redeploy --service backend  --from-source -y
railway redeploy --service frontend --from-source -y
```
Set on the backend service (Railway → Variables):
```
FINANCIALS_VIEWERS=            # empty = administrators only (fill in confirmed staff IDs later)
```
No schema migration command is required: the search-only mirror **creates the new tables on the next sync run**, and
`bootstrap()` creates the AR views automatically once the base tables exist. (Manual fallback, if ever needed:
`python -m app.arviews apply "$DATABASE_URL"`.)

---

## 4. First financial-data transfer (the actual upload) — after GO

On the office PC (the normal twice-daily export, now including AR):
```
tools\access-export\Export-ApprovedTables.ps1      # emits 37 table files incl. tblQBOpenInvoices + AR pulldowns
tools\access-export\Upload-Export.ps1              # HTTPS upload with UPLOAD_API_KEY
```
The website validates (approved tables/columns, checksums) and loads the mirror; the AR views then resolve.
The twice-daily scheduled task (`Register-ExportTask.ps1`) already runs the export — **activate/confirm the schedule
only after the first manual run is verified.**

---

## 5. Verification (post-deploy)

```bash
curl -s https://<site>/api/health        # build + schema_tables should reflect 37 approved tables
```
Then sign in as an administrator and check **Accounts Receivable**:
- Total amount owed, customers, open invoices, aging bands, legal split, over-term — compare against the office
  Access report **run at the same time** (live balance; expect them to match to the cent for the same moment).
- Drill-down: a customer's open invoices load; over-term invoices flagged.
- **Access control:** a website user WITHOUT `financials.view` gets "no access" and `GET /api/accounts-receivable`
  returns **403**. An administrator succeeds.
- **No regressions:** Employees, Customers, Jobs, Weekly Tracking, AI Search all load.

SQL spot-check (read-only):
```sql
SELECT count(*) AS invoices, round(sum("OpenBalance"),2) AS total_owed,
       count(DISTINCT "CustomerID") AS customers
FROM ar_open_invoices i
WHERE "Aging" IS NOT NULL AND "TotalDesc" IS NULL;
```

---

## 6. Rollback (by failure mode)

The current production image is build `tracking-fix-2026-11-29c` on the **33-table** spec. Note its backend
deployment ID before starting (`railway status`) so you can redeploy exactly it.

**A. Backend/frontend deploy fails or fails healthcheck (`/api/ready` 503, or `/api/health` not 37).**
Re-pin the previous deployment: `railway redeploy --service backend <previous-deployment-id>` (and frontend).
No data was touched; the 33-table mirror keeps serving. Then diagnose before retrying.

**B. The live site is fine but the office upload is refused after deploy** ("approved table(s) missing" /
"columns differ"). This means the export machine is still on the 33-table spec or lacks access to an AR table —
i.e. the backend was taken to 37 before the source was ready (see §3 ordering). Fastest recovery: redeploy the
previous **33-table** backend image (A) so uploads validate again; the mirror resumes. Fix the export source,
then re-attempt the coordinated cutover. (The mirror is **not** wiped by a refused upload — a failed validation
discards only that upload; the last good data stays.)

**C. A wrong or stale dataset was uploaded** (e.g. the 2026-11-13 snapshot, or a partial export). AR data is
additive and lives only in the 4 AR tables + 2 views; the other 33 tables are refreshed by the same upload, so
first confirm whether the bad upload also replaced core tables (check `latest_activity` / sync status). To remove
just AR from the cloud and return the AR page to "not available":
  ```sql
  DROP VIEW IF EXISTS ar_open_invoices, ar_customer;
  DROP TABLE IF EXISTS "tblQBOpenInvoices","tblPullDownLegalStatus",
                       "tblPullDownCustPaymentStatus","tblPullDownCreditTermLimits";
  ```
  Then re-run a **correct, current** export+upload from the verified live source (§2.3, §4). If the bad upload also
  staled the 33 core tables, the next good 37-table upload overwrites them to current — the mirror is a full mirror,
  not append-only, so a correct subsequent export self-heals.

**D. Full revert of the feature** (abandon AR). Redeploy the previous 33-table backend (A), and if reverting the
code, drop the views/tables as in (C) and remove the 4 tables + 3 `tblCustomer` columns from
`tools/prod-check/required_schema.json` (regenerate the embedded spec). Frontend AR page/nav disappear with the
revert; nothing else is affected.
