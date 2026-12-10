# Approval request: customer payment status (This Week)

Production SQL access is **not** expanded. These are the details for the decision; the grant lines are in
`tools/prod-check/proposed-grants-production.sql` (a proposal, not executed).

## What is requested

| Table | Column | Type | Why This Week needs it | Access source |
|---|---|---|---|---|
| tblCustomer | CustPaymentStatusID | int | Header "Payment Status" box; New Assignment sets it to 3 (New) on a customer's first assignment | frmTrackingEdit `cboCustomerSelectDropDown_AfterUpdate`; frmNewAssignment `CreateJobAssignment` |
| tblCustomer | SegmentNumber | int | Invoice numbering of segmented customers (`SegmentNumber x 53 + 1`) | basMcLabor `CreateCustomerWeek` |
| tblPullDownCustPaymentStatus | PullDownCustPaymentStatusID, PullDownCustPaymentStatus, PullDownCustPaymentStatusSort | int, nvarchar, int | The status names (the front end reads its local copy `tblPullDownCustPaymentStatusLocal`) | header DLookup |
| tblCustomerCustPaymentStatusNotes | CustomerCustPaymentStatusNoteID, CustomerID, CustomerCustPaymentStatusID, CustomerCustPaymentStatusNote, CustomerCustPaymentStatusNoteUserName, CustomerCustPaymentStatusNoteTimestamp | int, int, int, nvarchar, nvarchar, datetime2 | History row written with the status change ("New" on first assignment) | basMcLabor `CustomerCustPaymentStatusNotes_Add` |

Permission: **SELECT** on the read-only mirror login for all of them. **Write** (UPDATE tblCustomer.CustPaymentStatusID, INSERT
into tblCustomerCustPaymentStatusNotes) only if and when production write-back is enabled - today it is OFF and the website
writes these only to the local demo database.

## Sensitivity

Payment status is a customer's **credit standing** (values: New, Good, A Plus, Be Careful, Bad, NOI, NOI After 30, Red Zone,
Terminated, Do Not Do Business). It is business-confidential, not personal data. The note text may contain free-text remarks
by office staff. Recommendation: approve SELECT; restrict display to staff who already see the This Week screen (as in Access).

## Health information stays excluded

- `tblEmployeePayrollCoOnSite.EmployeePayrollCoOnSiteHealthInsuranceID` and `...HealthInsuranceNotes` are now **withheld from
  production** like EmDOB / SSN: not mapped, never requested, not granted (an explicit DENY is in the proposed script), and the
  notes endpoint refuses on real data. They exist only in the local demo.
- `tblTracking.HealthInsuranceDesc` and `tblTracking.CoExpHealthInsPerHr` were already in the approved baseline (41 tables / 416
  columns) and are unchanged. `tblEmployee.CoExpHealthInsPerHr` is a company cost rate per hour (no personal health data).

## Counts

Proposed read set: 63 tables / 685 columns (baseline 41 / 416). Sensitive columns never readable: 19 (was 17: + the two health
columns). Full list with Access sources: `this-week-schema-approval.md` / `.csv`.
