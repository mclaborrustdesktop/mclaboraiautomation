# Stores a TEST upload key (written by start_test_target.py) DPAPI-encrypted exactly like Upload-Export.ps1 -SaveKey does, then deletes the plain file.
# This never touches the production key file (%LOCALAPPDATA%\MCLabor\upload-key.bin).
param([Parameter(Mandatory = $true)][string]$WorkDir)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$plainFile = Join-Path $WorkDir 'upload-key.plain.txt'
$keyFile = Join-Path $WorkDir 'upload-key.bin'
$entropy = [Text.Encoding]::UTF8.GetBytes("MC Labor export upload key for " + $env:COMPUTERNAME.ToUpper())
$plain = (Get-Content $plainFile -Raw).Trim()
$bytes = [Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes($plain), $entropy, 'LocalMachine')
[IO.File]::WriteAllBytes($keyFile, $bytes)
& icacls $keyFile /inheritance:r /grant:r "${env:USERNAME}:F" | Out-Null
Remove-Item $plainFile -Force
$plain = $null
"Test key stored encrypted: $keyFile (plain file removed)"
