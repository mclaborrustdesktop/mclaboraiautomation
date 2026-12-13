# Customer documents - inventory reconciliation (2026-12-12)

Original inventory: 324 documents for the customers of the newest week (this-week list; customers + their flagship customers).
Ray approved 300 (no W-9). Counts below are distinct (customer, kind) pairs.

| Kind | Inventory | Uploaded (stored now) | Withheld: bank number | Withheld: W-9 | Removed after upload |
|---|---|---|---|---|---|
| Contract | 109 | 95 | 13 | - | 1 |
| Workers' comp (WC) | 94 | 94 | 0 | - | 0 |
| General liability (GL) | 97 | 97 | 0 | - | 0 |
| W-9 | 24 | 0 | - | 24 | 0 |
| Total | 324 | 286 | 13 | 24 | 1 |

The "109 contracts expected versus 96 uploaded plus 12 withheld" difference is explained: 13 were withheld, not 12 (an earlier
count was wrong by one), and 96 included the document removed in the incident, so the stored number is 95. 95 + 13 + 1 = 109.

Withheld contracts (customer id / kind): 770 contract, 791 contract, 891 contract, 918 contract, 1047 contract-ISG,
1144 contract-IPG, 12511 contract-IPG, 23238 contract-IPG, 30148 contract-IPG, 31004 contract-IPG, 31236 contract-ISG,
61399 contract-IPG, 75834 contract-IPG. Reason: a filled-in bank reference account number on a credit-information page
(1144 and 75834 were read by eye; the rest by the text scan or the visual check). Removed: 138430 contract-IPG (incident report).
Withheld for another reason: nothing.

## Verification of what is stored (live database, read-only queries)

- 286 rows, 74 customers; 0 W-9 rows; 0 employee rows; none of the 13 withheld contracts present.
- One overall SHA-256 over "customer id / kind / length / SHA-256 of the bytes" for every stored row, ordered by id and kind, is
  6e6c60bd92af3fdd5a0c5cf30d6088385f6f6b0ffb2c57608b8f798f1e31b466 on the live database and the same value when computed from
  the office files the Access links name. So every stored document is the exact file of the right customer and kind. The office
  files had not changed since the inventory (0 differences).
- Not done: opening each document through the signed-in website (needs the shared password) and the 74 customers' buttons on live.

## Notes found while screening (for the office, not code)

- 28780 contract-IPG: the agreement names a different company than the customer it is filed under (probable misfiling).
- 1289 contract-IPG: headed Industrial Service Group although filed under IPG.
- 603 and 791 workers' comp: 2014 certificates whose insured is GS Staffing.
- 50602 contract-IPG: the file is only a credit application (no service agreement).
