# This Week imports - original Access behavior kept as found (2026-12-10)

Each behavior below is reproduced exactly and has a parity test, so the website does what Access does. Nothing was corrected. The Risk column says
whether the behavior can put wrong data into the production database; the last column is what a correction would be, for Ray to decide.

| # | Import(s) | Access behavior | Risk to production data | Parity test | Possible correction (not applied) |
|---|---|---|---|---|---|
| 1 | Employees, Customers, 2C, 3C, 3C [NR] | A row with no City / State takes the PREVIOUS row's city and state in its mailing address (employees: EmMailAddress) or street address (customers: Address). The VBA never clears strCity / strState between rows. The first such rows get ',' as the address. | HIGH - a wrong city in a stored address, silently, for every row without its own city. | backend test_import_employees (three['EmMailAddress']); helpers test (',') | Clear the two variables at the start of each row. |
| 2 | 3C [NR] | The customer's street Address takes the PERMIT city when the row has a permit city (same variables reused). | HIGH - the customer's address shows the job-site city. | backend test_import_customers_3c_new, test_round17 (Address) | Use separate variables for the permit city. |
| 3 | Employees, New Addresses | In the datasheet, choosing State (Database) for a city that ALREADY exists sets the StateCityID to empty (the VBA only fills the ID when it adds a new city). City and State text stay filled. | MEDIUM - the employee is imported with a city name but no city ID, so city-based searches and reports miss them. Only happens when a user changes the State by hand. | pass-17 browser ('KEPT AS IN ACCESS') | Use the existing city's ID. |
| 4 | 3C | PPE Loan Amount is never updated on EXISTING customers: the saved update queries set the import table's own column. New customers do get it. | LOW - data is not updated when the user expects it; nothing wrong is written. | backend test_import_customers_3c (PPELoanAmount stays 5) | Set tblCustomer.PPELoanAmount (only if I7 is approved). |
| 5 | 3C [NR] | An unknown permit city is never added to the city list (the saved query joins on the wrong column), so the permit is stored without a city. | LOW - a permit row without city / state; the street, fee and value are kept. | backend test_round17 (PermitStateCityID is None) | Join on the import column. |
| 6 | All except Carriers | Analyze appends: pressing Analyze twice doubles the rows. In Employees, Customers, 2C and 3C, Check then reports the doubles as repeated. | MEDIUM for 3 Contacts [NR], which has no repeat check: the doubled rows would be imported as duplicate customers. LOW elsewhere (caught by Check; in New Addresses a doubled row only repeats the same update). | backend test_round17 (IDs 1, 2) | Empty the holding rows first, as Carriers does. |
| 7 | Carriers | Matching the same Database Field twice is not caught by the check (the repeats query counts the wrong table); Analyze then fails with error 3063 after emptying the rows. | NONE - nothing is written. | backend test_import_employee_carriers | Count the match rows. |
| 8 | Carriers | 'Missing Text Msg Address (Database)' is only reported when the Carriers list on the form has a selection other than 'No Carrier' (the VBA tests the form's combo, not the row). | LOW - a row with a carrier that has no gateway address can pass Check and blank the employee's text address. | backend test_import_employee_carriers | Test the row's own carrier. |

Also kept: the Import has no undo in Access; on the website each Import is one transaction (a failure writes nothing). That is a safety difference, not a data difference.

## Import Safety Check (round 18) - a website-only guard that intentionally differs from Access

The Access logic above is unchanged and still covered by the parity tests. What was added is a check that runs when Import is pressed, after the Access prompts and
before anything is written. It corrects nothing. If it finds one of the cases below it shows them with the row IDs and asks:
'No = go back and correct the rows.  Yes = import them anyway, exactly as Access does.' Access has no such prompt.

| Finding | Quirk it guards | Imports |
|---|---|---|
| Mailing address does not match the row's own city / state | 1 | Employees |
| Street address does not match the row's own city / state (includes the ',' address of rows with no city, and the permit city) | 1, 2 | Customers, 2C, 3C, 3C [NR] |
| City is filled but has no city ID | 3 | Employees, New Addresses |
| Identical rows (Analyze run more than once, or a repeated line) | 6 | all six |
| The same Company Name more than once | 6 | 3C [NR] (the import with no repeat check) |

Not guarded: quirks 4 and 5 (nothing wrong is written), 7 (nothing is written), 8 (Employee Carriers has no guard yet).
The guard is on the server (POST .../import returns guard = true unless as_access = true), so a script cannot skip it by accident.
Tests: backend test_import_customers_2c / _3c / _3c_new (guard, then as_access), pass-18 browser (No imports nothing; Yes imports as Access).
Decision for Ray: keep the prompt, make it a hard stop (no Yes), or remove it.

## Round 19: the Import Safety Check is a hard stop (Ray's decision, 2026-12-10)

This replaces the Yes / No prompt described above. INTENTIONAL DIFFERENCE FROM ACCESS: when Import (or Update) is pressed and the check finds any of the cases
below, the website shows 'Import Safety Check', imports nothing, marks every affected row with a red ! in its row selector (the reason shows on hover) and
leaves the rows in the datasheet. There is no way to continue past it; the user corrects the rows and presses Import again. Access would have imported them.

| Stopped | How the user corrects it (all with the original Access controls) |
|---|---|
| Address that does not match the row's own city / state (carried over, the ',' address, the permit city) | Double-click City, State and choose the city, or Clear it; or retype the street / zip. Each of these runs the subform's own AfterUpdate, which rebuilds the address from the row's own values |
| City filled but no city ID | Double-click City, State and choose the city |
| Identical rows; the same Company Name twice in 3 Contacts [NR] | Select the row by its row selector and press Delete |
| Employee Carriers: an update that would blank an employee's carrier or text address; the same employee twice | Choose a Carrier (Database), or delete the row |

Where the original Access behavior still lives: the import code itself is unchanged, and the backend parity tests run it in an isolated parity mode
(settings.import_access_parity, off by default and never honoured on real data) to prove the website would import exactly what Access imports.
Outside that mode even a request that asks to skip the check is stopped (test_round19_import_safety_check_is_a_hard_stop).
Not stopped, because nothing wrong is written: quirks 4, 5 and 7.
