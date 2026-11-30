-- Accounts Receivable denormalized views over the approved raw mirror tables.
-- The AR report router (routers/accounts_receivable.py) reads ar_open_invoices and ar_customer.
-- These views resolve the lookups (legal status, payment status, credit-term days, salesman name)
-- exactly as the one-time local extract did, so the figures match the Microsoft Access AR report.
-- Idempotent: safe to re-run after every sync.

CREATE OR REPLACE VIEW ar_open_invoices AS
SELECT "QBOpenInvoicesID","CustomerID","InvoiceDate","DueDate","RefNumber","InvoiceNum",
       "InvoiceYear","Aging","OpenBalance","TotalDesc","InvoiceNote","CollectionsNote","Salesman"
FROM "tblQBOpenInvoices";

CREATE OR REPLACE VIEW ar_customer AS
SELECT c."CustomerID", c."CustBusName", c."State",
       c."LegalStatusID", ls."PullDownLegalStatus"            AS "LegalStatus",
       c."CustPaymentStatusID", ps."PullDownCustPaymentStatus" AS "PaymentStatus",
       c."CreditLimit",
       -- credit term in days: first run of digits in the pulldown label; 0 or no-digits -> default 30
       COALESCE(NULLIF((substring(ct."PullDownCreditTermLimit" from '[0-9]+'))::int, 0), 30) AS "CreditTermLimit",
       c."SalesmanID",
       NULLIF(btrim(concat_ws(' ', sm."PullDownSalesmanFName", sm."PullDownSalesmanLName")), '') AS "Salesman",
       c."OnHold", c."Phone", c."CustEmail"
FROM "tblCustomer" c
LEFT JOIN "tblPullDownLegalStatus"       ls ON ls."PullDownLegalStatusID"       = c."LegalStatusID"
LEFT JOIN "tblPullDownCustPaymentStatus" ps ON ps."PullDownCustPaymentStatusID" = c."CustPaymentStatusID"
LEFT JOIN "tblPullDownCreditTermLimits"  ct ON ct."PullDownCreditTermLimitID"   = c."CreditTermLimitID"
LEFT JOIN "tblPullDownSalesman"          sm ON sm."PullDownSalesmanID"          = c."SalesmanID"
WHERE c."CustomerID" IN (
    SELECT DISTINCT "CustomerID" FROM "tblQBOpenInvoices"
    WHERE "Aging" IS NOT NULL AND "TotalDesc" IS NULL
);
