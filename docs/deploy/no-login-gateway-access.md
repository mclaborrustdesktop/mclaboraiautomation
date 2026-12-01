# No-Login-Screen Access via a Pre-Authorized Boundary (gateway mode)

**Goal (client):** the website opens directly to the dashboard with **no password screen and no login prompt** (no OTP/SSO/passkey), while confidential employee and financial records are **not** published to the public internet.

**How:** the app already supports `gateway` access mode — a *transparent, pre-authorized access boundary*. A company edge
(Cloudflare Access / Tunnel, or an equivalent reverse proxy) sits in front of the site, lets through only pre-authorized
staff (by **network / device** policy — no interactive login), and stamps each request with a shared secret and the
staff member's identity. The app serves the dashboard directly for those requests and **refuses everything else (401)**.
Verified locally: no secret → 401, wrong secret → 401, correct secret + authorized identity → served; per-user
authorization (admin vs user, `financials.view` → AR admins-only) still applies.

This is **not** a login screen — the boundary is invisible to staff on the authorized network/device.

---

## What is ready to deploy now
- **Mobile responsiveness** — tested at 360/390/430 and desktop; one fix (tracking table horizontal scroll). Standalone
  and safe; can ship immediately.

## The no-login interface — app side is ready; turn it on together with the edge
The app code already supports this; enabling it is configuration + the edge boundary. **Do both together** — the app in
gateway mode without the edge returns 401 to everyone (fails closed, safe but unreachable); and never use `open` mode on
real data (that is the fully-public version — see `no-login-exposure-analysis.md`).

### 1. Client sets up the pre-authorized boundary (their infrastructure)
Put **Cloudflare Access + Tunnel** (recommended) in front of the Railway frontend, with a **transparent policy** (no login
prompt): allow the **office network / company VPN egress IPs**, and/or **managed company devices** (device posture).
Configure the edge to add to every forwarded request:
- `X-Gateway-Secret: <SECRET>` — a long random value (32+ chars).
- `X-Auth-Request-Email: <staff email>` — the authorized person's address (Cloudflare Access provides this; for a pure
  network policy with no per-user identity, map the office to a single default staff identity instead).

### 2. Set backend variables on Railway (app side — I apply these)
```
ACCESS_MODE=gateway
GATEWAY_SECRET=<same SECRET as the edge>
GATEWAY_PLATFORM=cloudflare-access        # or "proxy" for a plain reverse proxy
GATEWAY_EMAIL_HEADER=X-Auth-Request-Email
GATEWAY_TRUSTED_PROXIES=<the edge's egress IPs>   # requests from anywhere else are refused even with the secret
# (for cloudflare-access also set CF_ACCESS_TEAM_DOMAIN / AUD — see config.py)
```
Ensure `WEB_ADMINS` / `WEB_USERS` list the staff identities so authorization resolves (admins see AR; users don't).
Remove `ACCESS_MODE=passcode` / `SITE_PASSWORD_HASH`.

### 3. Verify (before trusting it)
- From a non-authorized network: the site is unreachable / 401 (public blocked).
- From the authorized network/device: the site **opens straight to the dashboard**, no password screen.
- A non-admin staff identity cannot open Accounts Receivable (403); an admin can.
- Employees / Customers / Jobs / Weekly Tracking / AI Search all load.

## Rollback
Set `ACCESS_MODE=passcode` (and restore `SITE_PASSWORD_HASH`) and redeploy — back to the shared-password screen in one
variable change; or remove the edge policy.

## What stays the same
React / FastAPI / PostgreSQL / Railway architecture, the search-only mirror and office sync, all features, read-only,
and every backend authorization check. Nothing becomes public.
