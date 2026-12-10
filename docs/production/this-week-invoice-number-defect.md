# Invoice-number defect in the office Access file (decision needed)

## Original behaviour (office file, unchanged)

`basMcLabor.CreateCustomerWeek` gives a new customer week its invoice number:

- It looks up the last number of that customer and year with `qryCustomerWeeks_LastInvoiceByYear`:
  `SELECT CustomerID, AssignYear, Max(InvoiceNum) AS LastInvoiceNum FROM tblCustomerWeeks GROUP BY CustomerID, AssignYear`.
- `tblCustomerWeeks.InvoiceNum` is **text** (SQL Server `nvarchar`), so `Max` compares text, not numbers.
- Customers with `SegmentNumber = 0` get `"01"`, `"02"` ... (`Right("0" & n + 1, 2)`). Up to 53 weeks a year, so text order and
  number order agree: no problem.
- A segmented customer starts at `SegmentNumber x 53 + 1` and counts up without padding (`CLng(n) + 1`).
  - Segment 1 numbers run 54 ... 106. Once the year reaches **"100"**, the text maximum of {"54" ... "99", "100"} is **"99"**, so
    every later week of that year is numbered **"100" again**: duplicate invoice numbers for the rest of the year.
  - Segment 2 (107 ... 159) and higher are all three digits: text order is correct, no problem.

## What the website does now

Setting `INVOICE_NUMBER_MODE` (backend):

| Mode | Behaviour | Default |
|---|---|---|
| `access` | Exactly the office behaviour (text maximum, repeats "100" for segment 1). | Demo data (local tests prove compatibility). |
| `numeric` | **Safe correction**: the numeric maximum. Every number is identical to Access except that the duplicate "100" becomes 101, 102 ... | Staging and production (real data) until Ray decides. |

Production write-back is OFF, so no invoice number is written to the office database by the website today in either mode.
Tests: `test_create_customer_week_invoice_numbers_text_maximum`, `test_invoice_numbering_mode` (backend/tests/test_access_reports.py).

## Decision for Ray

1. Keep `numeric` for production (recommended): no duplicates; identical numbers everywhere else.
2. Or set `INVOICE_NUMBER_MODE=access` to match the office file exactly, duplicates included.

If the office wants the Access file itself corrected, the minimal change is the query:
`Max(CLng([InvoiceNum])) AS LastInvoiceNum` in `qryCustomerWeeks_LastInvoiceByYear` (numeric maximum). Not applied - the
Access file is not modified by this project.
