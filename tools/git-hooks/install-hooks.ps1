# Enables the commit guard for this clone (see .githooks/README.md).
Set-Location (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
git config core.hooksPath .githooks
"core.hooksPath = " + (git config core.hooksPath)
