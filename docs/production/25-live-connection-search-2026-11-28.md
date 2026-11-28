# 25. Search for an authorized connection to current records from the office environment (2026-11-28)

Owner's instruction: find a usable, authorized connection to the **current** production SQL records from what the
office already has, without requesting administrator access to the live server; prepare the Railway production
deployment in parallel without charges or client data; report the exact remaining blocker without changing the
architecture (existing SQL source, office sync agent, Railway backend and database, React frontend, automatic
synchronization).

Everything below was read from the office PC (`DEV-PC`) with its own Windows account. No password was typed, guessed,
extracted or sent anywhere; nothing on the live server was changed; no sign-in to the live server was attempted.

## 1. What the office environment offers today (checked, read-only)

| Check | Result | Meaning for a connection |
|---|---|---|
| Windows identity of the office PC | `DEV-PC` is in a **WORKGROUP**, not a domain | Windows authentication carries no authority on the live server; only a SQL login can be used |
| Live server on the network | name resolves to `<live-host-ip>`; **TCP 1433 answers**; ping blocked | the network path exists |
| File shares on the live server | `net view` -> system error 53 (no shares reachable) | no backup folder or export is shared with this PC |
| Saved Windows credentials, mapped drives | none for the live server | nothing pre-authorized |
| ODBC data sources (user, machine, 32-bit) | only the Office drivers' defaults (Access, Excel, dBASE) | no configured SQL Server data source |
| Linked servers / subscriptions on the local instance | none; SQL Server Agent stopped; no log shipping | the local copy does not pull from anywhere |
| SQL logins known on this PC | `mclabor` (write-capable, rejected by the owner for automation) and `mclabor_web_read` (exists only on the copy) | **no read-only login exists on the live server** |
| **Certificate the live server presents** (read through the SQL pre-login handshake, no sign-in) | `CN=SSL_Self_Signed_Fallback`, self-issued, no host name, valid 2026-10-10 to 2056-10-10, SHA-1 `F62AD275B748B8D711CB06F08D40D02B516DFECB`; TLS 1.2 | this is SQL Server's **auto-generated fallback certificate**: it names no host and is re-created whenever the service restarts, so **no client can verify it**. Verified TLS is impossible until a certificate is installed on the live server itself |
| Origin of the November 13 backup (file header) | full backup of `McLabor` taken on `LIVE-HOST\SQLEXPRESS` by the login `mclabor`, started exactly 17:00:00, no name, no checksum | a backup is produced on the live server, possibly on a schedule; its folder is not reachable from this PC |

Conclusion: **there is no authorized connection to current records available from the office environment**, and no
office-side setting can create one. Two facts about the live server stand in the way, and both can only change on the
live server: no read-only login exists there, and its certificate cannot be verified. The office PC's rejected options
(the `mclabor` login, a certificate waiver) remain rejected.

## 2. The one refresh channel that already worked: a backup file from the live server

The November 13 data arrived as a backup file copied to this PC and restored here. That channel needs no login, no
certificate and no administrator credential shared with us: the client copies a newer backup of `McLabor` to the office
PC (or shares its backup folder read-only). The receiving end is now ready:

`tools/staging/refresh_copy_from_backup.py <file.bak>` (checks only) / `--execute` (restore):

- refuses anything that is not a full backup of `McLabor` from the same origin server as the current copy, or older
  than the current copy (`--allow-older` only for drills), or from a newer SQL Server version; `RESTORE VERIFYONLY`;
- restores over the copy (same files), re-creates the read-only user, role, **288 column grants and 18 + 17 DENYs**
  from `proposed-grants.sql` STEP 2 onward (the login is server-level and survives), and checks them;
- prints the key row counts before and after and the agent command that updates the website (changed rows only).

Drill on 2026-11-28 10:21 with the November 13 file itself (`--allow-older --execute`): verified, 27 sessions
disconnected, **restored in 22 s**, grants 288 on 33 tables, DENYs 18 + 17, no extra role, row counts identical
(tblEmployee 178,993; tblCustomer 106,828; tblProject 15,748; tblTracking 192,225; tblOfficeStaff 82). Afterwards:
`run-staging-check.ps1` READ-ONLY CONNECTION VERIFIED (0 warnings); the website answered the dashboard and searches
again without a restart; agent dry run with the snapshot-phase settings: 33 tables, 1,209,951 rows in 39.8 s, 0 warnings.

This is a **snapshot refresh, not live synchronization**: the website's label must carry the new backup date
(`SYNC_SOURCE_LABEL`, docs/production/24 section 1), and the data is as old as the last file received.

## 3. Railway production, prepared in parallel (no charges, no data)

- Signed in as the owner; staging project `mclabor-staging` online (frontend, backend, PostgreSQL).
- `deploy/railway/create-production.ps1` (plan mode) now verifies the snapshot-phase agent file by default
  (`-SyncEnvName sync.snapshot.env`; pass `sync.env` for the live phase): **RESULT: ALL PASSED**, 99 plan lines,
  about 12 USD a month, nothing created.

## 4. The exact remaining blocker

**Current records can only be reached after one action on the live server by the client's own administrator**, and
the office cannot substitute for it:

| What the live server lacks | Why it blocks | Already prepared |
|---|---|---|
| a read-only SQL login (`mclabor_web_read`) | the office PC's Windows identity has no standing on it (workgroup); the only existing login is write-capable and rejected | `docs/production/21`: the one-time package (15 minutes, run by the client, no credentials shared) creates it with the 288 grants and DENYs |
| a verifiable server certificate | it presents the auto-generated fallback certificate, which names no host and changes at every restart | same package: installs a certificate for the server name and hands its public part back |

Until that action, the system is not live-updated. What exists and is tested: the real November 13 snapshot on the
office copy, the website and agent for it (`23`, `24`), and the backup-file refresh above as the authorized way to
receive a newer real snapshot from the client. Everything else (cloud resources, first transfer, schedule) waits only
for the owner's approvals listed in `24` section 4.
