<#
.SYNOPSIS
  Checks and updates the office Selenium chromedriver - the Access "Update Chrome Driver" button,
  rebuilt from the proven basUpdateChromeDriver VBA (read-only byte scan of the front-end file).

.DESCRIPTION
  Exactly what the Access button did, with safeguards added:
   1. Reads the installed Chrome version (registry HKCU\Software\Google\Chrome\BLBeacon\version,
      falling back to chrome.exe's file version) - same source as the VBA.
   2. Reads the installed driver version by running "<target>\chromedriver.exe --version".
   3. Compares the major versions. A match means no update is needed.
   4. On a mismatch, finds the matching win64 chromedriver on Google's official chrome-for-testing
      list (known-good-versions-with-downloads.json - the SAME URL the VBA used), preferring the
      exact Chrome version and falling back to the latest build of the same major version.
   5. WITH -Install ONLY (and after a confirmation unless -Force): downloads the zip, verifies it,
      BACKS UP the current driver to chromedriver.exe.bak-<version> (the VBA overwrote it without a
      backup), stops a running chromedriver.exe, installs the new one and verifies its version.
  Without -Install the script only checks and reports - it changes nothing.

  With -ReportTo (and the staff PC's upload key in -UploadKey or $env:MCLABOR_UPLOAD_KEY) the result
  is reported to the MC Labor website, where the home screen's Update Chrome Driver dialog shows it.

.EXAMPLE
  .\Update-ChromeDriver.ps1
  Check only: show installed Chrome, installed driver, and whether an update is needed.

.EXAMPLE
  .\Update-ChromeDriver.ps1 -Install -ReportTo https://frontend-production-f142ea42.up.railway.app
  Update the SeleniumBasic driver (asks first) and report the result to the website.
#>
[CmdletBinding()]
param(
  [switch]$Install,
  [switch]$Force,
  [string]$Target = "$env:LOCALAPPDATA\SeleniumBasic",   # where the VBA kept chromedriver.exe
  [string]$ReportTo = "",
  [string]$UploadKey = $env:MCLABOR_UPLOAD_KEY
)

$ErrorActionPreference = "Stop"
$CftBase = "https://googlechromelabs.github.io/chrome-for-testing"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Get-ChromeVersion {
  try {
    $v = (Get-ItemProperty "HKCU:\Software\Google\Chrome\BLBeacon" -ErrorAction Stop).version
    if ($v) { return $v }
  } catch {}
  foreach ($p in "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
                 "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
                 "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") {
    if (Test-Path $p) { return (Get-Item $p).VersionInfo.ProductVersion }
  }
  return $null
}

function Get-DriverVersion([string]$exe) {
  if (-not (Test-Path $exe)) { return $null }
  try {
    $out = & $exe --version 2>$null | Select-Object -First 1   # "ChromeDriver 131.0.6778.85 (...)"
    if ($out -match "(\d+(?:\.\d+)+)") { return $Matches[1] }
  } catch {}
  return $null
}

function Send-Report([string]$action, [string]$result, [string]$chromeV, [string]$driverV) {
  if (-not $ReportTo) { return }
  if (-not $UploadKey) { Write-Warning "No upload key (-UploadKey or MCLABOR_UPLOAD_KEY) - not reporting."; return }
  $body = @{ computer = $env:COMPUTERNAME; chrome_version = $chromeV; driver_version = $driverV
             action = $action; target = $Target; result = $result } | ConvertTo-Json
  try {
    Invoke-RestMethod -Method Post -Uri ($ReportTo.TrimEnd('/') + "/api/menu/chromedriver/report") `
      -Headers @{ "X-Upload-Key" = $UploadKey } -ContentType "application/json" -Body $body | Out-Null
    Write-Host "Reported to the website."
  } catch { Write-Warning "Could not report to the website: $($_.Exception.Message)" }
}

# ---- 1-2: versions (the same two sources the Access VBA read) ----
$driverExe = Join-Path $Target "chromedriver.exe"
$chromeV  = Get-ChromeVersion
$driverV  = Get-DriverVersion $driverExe
Write-Host "Chrome installed:      $(if ($chromeV) { $chromeV } else { 'not found' })"
Write-Host "Chromedriver ($Target): $(if ($driverV) { $driverV } else { 'not found' })"

if (-not $chromeV) {
  Send-Report "check" "Chrome is not installed on this PC" $null $driverV
  throw "Google Chrome was not found on this PC."
}

# ---- 3: major-version comparison (what the VBA checked) ----
$chromeMajor = $chromeV.Split('.')[0]
$driverMajor = if ($driverV) { $driverV.Split('.')[0] } else { $null }
if ($driverMajor -eq $chromeMajor -and -not $Force) {
  $msg = "The latest version of the Chrome Driver is already installed."   # the VBA's own message
  Write-Host $msg -ForegroundColor Green
  Send-Report "check" $msg $chromeV $driverV
  return
}
$state = if ($driverMajor -eq $chromeMajor) { "Driver $driverV already matches Chrome $chromeV - reinstalling because -Force was given." }
         elseif ($driverV) { "The driver for Chrome is incompatible: Chrome is $chromeV, driver is $driverV." }
         else { "No chromedriver.exe is installed in $Target." }
Write-Host $state -ForegroundColor Yellow

# ---- 4: the matching driver on Google's official list (the VBA's URL) ----
$known = Invoke-RestMethod "$CftBase/known-good-versions-with-downloads.json"
$pick = $known.versions | Where-Object { $_.version -eq $chromeV } | Select-Object -Last 1
if (-not $pick) {   # the VBA's fallback: the latest build of the same major version
  $pick = $known.versions | Where-Object { $_.version.Split('.')[0] -eq $chromeMajor } | Select-Object -Last 1
}
$dl = if ($pick) { $pick.downloads.chromedriver | Where-Object { $_.platform -eq "win64" } | Select-Object -First 1 }
if (-not $dl) {
  $msg = "A matching driver could not be found for the current Chrome version of $chromeV."  # VBA wording
  Write-Host $msg -ForegroundColor Red
  Send-Report "check" $msg $chromeV $driverV
  throw $msg
}
Write-Host "Matching driver available: $($pick.version)  ($($dl.url))"

if (-not $Install) {
  $msg = "Update needed: driver $(if ($driverV) { $driverV } else { 'none' }) -> $($pick.version). Run again with -Install to update."
  Write-Host $msg
  Send-Report "check" $msg $chromeV $driverV
  return
}

# ---- 5: authorized install, with a backup the VBA never made ----
if (-not $Force) {
  $answer = Read-Host "Install chromedriver $($pick.version) into $Target ? (y/N)"
  if ($answer -notmatch '^[yY]') { Write-Host "Nothing changed."; return }
}
$tmp = Join-Path $env:TEMP ("chromedriver-update-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
  $zip = Join-Path $tmp "Chromedriver.zip"
  Invoke-WebRequest $dl.url -OutFile $zip
  Expand-Archive $zip -DestinationPath $tmp
  $newExe = Get-ChildItem $tmp -Recurse -Filter "chromedriver.exe" | Select-Object -First 1
  if (-not $newExe) { throw "The driver for the current Chrome version of $chromeV did not download properly." }
  New-Item -ItemType Directory -Force -Path $Target | Out-Null
  if (Test-Path $driverExe) {
    Copy-Item $driverExe (Join-Path $Target "chromedriver.exe.bak-$driverV") -Force   # backup (new)
    Get-Process chromedriver -ErrorAction SilentlyContinue | Stop-Process -Force      # the VBA's taskkill
  }
  Copy-Item $newExe.FullName $driverExe -Force
  $installedV = Get-DriverVersion $driverExe
  if (-not $installedV) { throw "chromedriver.exe did not run after the install." }
  $msg = "The driver for Chrome version $chromeV was updated successfully (now $installedV)."   # VBA wording
  Write-Host $msg -ForegroundColor Green
  Send-Report "update" $msg $chromeV $installedV
} catch {
  Send-Report "update" "FAILED: $($_.Exception.Message)" $chromeV $driverV
  throw
} finally {
  Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
