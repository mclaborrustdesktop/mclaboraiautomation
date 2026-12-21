# Commit guard

The repository is public, and screenshots, evidence JSON and test scripts have held real names, addresses, amounts and credentials. `.githooks/pre-commit` refuses a commit that adds:

- an image (`.png .jpg .jpeg .gif .webp`) or a `.json` file under `docs/` or `tools/this-week-tests/` (reviewed exceptions: `.githooks/allowed-paths.txt`);
- a database / Access / backup / key file or a real `.env` file (`*.example` templates are fine);
- a password-like string: a password / secret / API key / token assigned a literal, `PWD=` or `user:password@host` in a connection string, a private key or a well-known API token. Read the value from the environment or generate it. A reviewed test fixture can carry `pragma: allowlist secret` on its line.

Install once per clone: `git config core.hooksPath .githooks` (or run `tools/git-hooks/install-hooks.ps1`). Run it by hand on staged changes: `sh .githooks/pre-commit`.
The matching `.gitignore` rules keep new screenshots and evidence output under those folders out of `git status`. A hook can be skipped with `--no-verify`; GitHub secret scanning and push protection (repository settings) are the server-side second layer and need the owner to switch them on.
