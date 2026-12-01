# No-Login (Unauthenticated) Website — Data-Exposure Analysis

**Status: analysis for client review. NOT implemented on production, NOT deployed.**
Prepared 2026-12-01 at the client's request to document exactly what becomes publicly accessible if the website is
served with **no password and no login of any kind** (the demo `open` access mode) over the **real** office data.

> Record counts below are the current data scale (from the authorized 2026-11-13 extract). The live mirror is the same
> order of magnitude. "Served columns" = exactly the fields the website's API returns today (the approved mirror
> columns); with no login, **any person on the internet with the URL could read all of them for every record.**

## What a no-login site exposes

With no authentication, every read endpoint (`/api/employees`, `/api/customers`, `/api/projects`, `/api/tracking`,
`/api/accounts-receivable`, `/api/dashboard`, `/api/search`) is open to the public, and the matching pages render for
anyone. The following confidential records become **publicly readable in full**:

### 1. Employees — ~178,000 people (personal information)
Served fields include: **full name** (first/middle/last), **home street address, city, state, ZIP**, **home phone**,
**mobile phone**, **personal email**, **base salary**, trade/sub-trades, qualifications, license numbers &
expiry, OSHA status, employment status, recruiter/referrer, and internal **admin notes / sales notes**.
→ Mass exposure of worker PII and pay. (Note: SSN, bank, DOB, race, sex, citizenship, I-9/W-4 are **excluded** from
the mirror and are **not** served — but everything above is.)

### 2. Customers — ~106,000 businesses (commercial & contact data)
Served fields include: **business name**, **street/city/state/ZIP**, **phone/fax**, **email**, website, industry,
revenue/year, employee size, **credit limit**, **labor rate ranges (A/B, from/to)**, OT multiplier, payment/sales
status, on-hold flag, salesman, and **collections / invoice / customer notes**.
→ Full customer list with pricing, credit terms, and internal collections notes — a competitor's dream.

### 3. Jobs / Projects — ~15,700 (contracts & site data)
Served fields include: **customer contact name, email, phone**, **site name & address**, **contract amount**,
**contract balance owed**, **total payments**, rate quantities, shift differential, and job/office notes.
→ Contract values and amounts owed per job, publicly.

### 4. Weekly Tracking — ~192,000 rows (labor & payroll detail)
Served fields include: per-employee, per-week **daily hours**, **regular/overtime hours**, **pay rate / OT pay rate**,
**gross payroll**, **bill rate**, **invoice amount**, and **calculated profit margin**.
→ Effectively who worked where, what they were paid, what the customer was billed, and the margin — publicly.

### 5. Accounts Receivable — 115 customers, **$1,741,736.83** total owed
Served fields: per customer the **open balance**, aging bands, **over-term amount** ($685,098.89), **legal/collections
status**, and per-invoice detail (invoice #, dates, amount, notes).
→ The company's entire receivables position and which customers are in collections, publicly. (Historical snapshot as
of 2026-11-13.)

### 6. Dashboard & AI Search
Aggregate counts and the AI search over all of the above — i.e., a public, queryable interface to every record.

## Severity
This is **mass exposure of third-party personal data** (≈178k workers, ≈106k customers) and **confidential financial
data** (payroll, margins, receivables). Beyond the client's own risk, it exposes **employees' and customers'** personal
and commercial information — people who are not party to this decision. Likely consequences: privacy-law liability
(state data-protection statutes), breach-notification obligations, competitive harm, and collections/relationship harm.

## What is preserved regardless
- Read-only is unchanged (no public writes; the site is already a search-only mirror).
- The 17 sensitive columns (SSN, bank, DOB, etc.) remain excluded from the mirror.
- The office SQL synchronization is unaffected.

## Recommendation
A no-login site over this data is mass publication of third-party PII and financials. The "no password" experience can
be met **without** exposing records (one-tap SSO or a device passkey authenticates staff with no typed password), but
the client has declined those. If the client still wants the fully-open version after reading this, that is a decision
with the consequences above; it would also require removing the application's built-in guard that refuses `open` mode on
real data. The local preparation and testing below use **synthetic demo data only** and expose nothing real.
