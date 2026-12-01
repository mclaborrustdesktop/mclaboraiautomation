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

1. **Owner GO** for the cloud transfer of financial data (invoice balances). Standing rule: do not move client
   records to Railway without explicit authorization.
2. **Confirm `FINANCIALS_VIEWERS`.** Until the additional staff IDs are confirmed, leave it **empty** — only website
   administrators can open AR. Add initials/OfficeStaffIDs (comma separated) later; no redeploy of data needed.
3. **Office read access to the new tables.** The twice-daily export reads through the office Access links
   (`UID=mclabor`), which already see these tables. **If** a hardened read-only SQL login is used instead, extend its
   `SELECT` grants to `tblQBOpenInvoices`, `tblPullDownLegalStatus`, `tblPullDownCustPaymentStatus`,
   `tblPullDownCreditTermLimits`, and the 3 new `tblCustomer` columns (see
   `tools/prod-check/on-server/Setup-ReadOnlyLogin-OnServer.ps1`). Client/DBA action — not done from here.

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

## 6. Rollback

- Code: `railway redeploy` the previous image, or revert the commits and redeploy.
- Data: AR is additive. To remove it from the cloud, drop the views and the 4 AR tables; the rest of the mirror is
  unaffected:
  ```sql
  DROP VIEW IF EXISTS ar_open_invoices, ar_customer;
  DROP TABLE IF EXISTS "tblQBOpenInvoices","tblPullDownLegalStatus",
                       "tblPullDownCustPaymentStatus","tblPullDownCreditTermLimits";
  ```
  (and remove the 4 tables + 3 tblCustomer columns from `required_schema.json` if reverting the spec).
