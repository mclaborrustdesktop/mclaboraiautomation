# Security incident 2026-12-12 - one customer contract uploaded that carries a bank reference account number

Status: CONTAINED. Production write-back is OFF, the website password and SQL permissions are unchanged. No bank number is
written in this report, in a log or in any file produced for it.

## What happened

- During the release of rounds 25-26 (commit 011cd1a) the 300 approved customer documents were uploaded in batches, each
  screened first (a text scan, then a page-by-page visual check of the scanned files).
- The screen found that several scanned contracts contain a "Client Credit Information Form" or "Trade References" page with a
  filled-in bank reference account number. Those contracts were withheld (13 of them, section 3).
- One of them - customer 138430, kind contract-IPG (JT&S Energy LLC.pdf) - was uploaded by mistake in the last batch. The cause was
  mine: the last batch list was built from a results file of the visual check that was damaged when its reviewer was stopped, and
  the files with no row in it were treated as cleared without a re-check. Both the earlier text scan and the reviewer had already
  flagged this file.
- Upload time: 2026-12-12 10:26 UTC (PUT /api/sync/documents/customer/138430/contract-IPG, HTTP 200, 815,412 bytes).

## Containment

| Step | Result |
|---|---|
| Stored object identified | table web_documents, one row: id 283, entity customer, entity_id 138430, kind contract-IPG, 815,412 bytes. No other row exists for this customer. |
| Removal | `DELETE ... WHERE id = 283 AND entity = 'customer' AND entity_id = 138430 AND kind = 'contract-IPG'` through the Railway database console, authorized by Ray for this one document. 1 row affected. |
| Collateral check | web_documents holds 286 rows (287 uploaded - 1); 0 rows for customer 138430; no other table was touched. |
| Not recoverable through the website | the website serves a document only from that row; the route returns the Access "file is missing" message for it. (Not re-tested signed in: that needs the shared password, which is not entered by the assistant.) |
| Other withheld files | a query for all 13 withheld contracts returns no rows: none of them is stored. 0 W-9 forms and 0 non-customer (employee) documents are stored. |
| Byte-level check of what remains | an overall SHA-256 over every stored document's id, kind, length and content hash equals the same value computed from the office files for the 286 intended documents (see the reconciliation report). Nothing else changed. |
| Access logs | the live backend's deployment log (from the 2026-12-11 deployment to 2026-12-12 10:28 UTC) contains, for customer 138430, only the upload itself. It contains no successful (HTTP 200) read of any document route: the only document reads in the window are three 401 refusals from the assistant's own anonymous tests on 2026-12-11. The platform's HTTP-log view returned nothing, so the application log is the evidence; it records every request. |
| Exposure window | about 2 hours at most (10:26 UTC until the removal). Reading needed the website password. No read was logged. |
| Backups | the daily backup of 2026-12-10 22:28 and the point-in-time recovery archive predate the upload and do not hold the document. A backup or recovery point taken after 10:26 UTC on 2026-12-12 may hold it until it ages out; none was created by the assistant (the manual-backup limit was already reached). Backups were not deleted. |

## Preventive measures

- The upload tool now has to be fed only files whose result is a recorded OK; a missing result is treated as "not cleared".
- The 13 withheld contracts and the 24 W-9 forms stay out of every upload list.
- A website guard that refuses uploads of known-withheld files is NOT built (it would need a deployment, which is not approved).
- Recommended for Ray (office process, not code): remove or redact the credit-information page from the contract files that carry a bank
  reference number; the contracts can then be uploaded.
