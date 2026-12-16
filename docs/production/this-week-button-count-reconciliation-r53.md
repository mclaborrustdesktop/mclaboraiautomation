# Verified-button total - reconciliation (244 -> 243, and round 53)

Source: `tools/this-week-tests/evidence/button_audit_final.json` at each commit (701 rows = every visible Access button of every menu entry). Computed by comparing the state of each (form, button) row between commits.

| Round (commit) | VERIFIED | PARTIAL | BLOCKED | NOT IMPLEMENTED | What changed |
|---|---:|---:|---:|---:|---|
| 46 (`b72a4f1`) | 203 | 21 | 398 | 79 | baseline of the 79 unbuilt |
| 47 batch 1 (`2c6a3e9`) | 226 | 21 | 398 | 56 | +23 Multiple Jobs per Employee buttons |
| 47 batch 2 (`63385bb`) | 244 | 20 | 437 | 0 | Current Jobs / Deleted Employees Report verified; Invoice Payments Search and Employee Data Entry re-classified (the 79 unbuilt were all given a real state) |
| 47 final (`0921d8d`) | 244 | 20 | 437 | 0 | no change |
| 48 (`bb55cad`) | **243** | 20 | 430 | 8 | **-1** and the Employee Data Entry split |
| 53 (this round) | **249** | 21 | 430 | 1 | +6 Employee Data Entry buttons |

**244 -> 243 (round 48)**: exactly one row left VERIFIED: `frmProjectSearch.cmdHLinkRateReportBrowse` (the rate-report browse button). In round 47 it was verified in the only mode then built, where Form_Load hides it. Building the Rate Jobs mode in round 48 - the one mode where Access shows it - showed that its function (browsing / opening the rate report link, `tblProjectWeeks.HLinkRateReport`) cannot work on approved data, so the honest state became BLOCKED (Unavailable database fields), with a browser-tested message. Nothing else moved out of VERIFIED, and no row was counted twice: the five new Project Search modes (All Jobs, OCIP, Rate, Shift Differential, Job Employees) re-use the buttons of the existing Project Search rows, so they added test evidence (modes) but no new buttons.

**Round 53**: `frmEmployeeDataEntry` Previous, Next, Help, Shortcuts, Copy (full name) and Copy for Mobile App are VERIFIED by `tw_pass45_employee_data_entry.py` (clicks, clipboard contents, the exact Access messages). Search Duplicates is PARTIAL (the validation and message are exact; the target is the website's own employee search, not `frmEmployeeSearch3` filtered to the duplicates). Work History is the one remaining NOT IMPLEMENTED row: the button states that Access's `frmAssignedEmployeeSearch` "Employee Work History" mode is not mirrored (its query has to be exported from Access first; the data, `tblTracking`, is approved).
