# Set-LiveSourcePins.ps1 - PREPARED, NOT RUN. Points the website's ingest at the verified LIVE source (SERVER-1) instead of the COMP-27 copy.
#
# It changes exactly two Railway variables on the production BACKEND service:
#   SYNC_EXPECTED_SOURCE = "SERVER-1/McLabor via Access export"   (the label the exporter writes: <ServerLabel>/<database> via Access export)
#   SYNC_EXPECTED_SERVER = "SERVER-1"                             (the name the SQL Server itself must answer with; app/syncstage.py)
# Nothing else. Without -Apply it only PRINTS what it would do and the rollback values. With -Apply it needs the exact authorization phrase, saves the previous values
# next to this script's run folder for rollback, sets the two variables and prints the redeploy command (a variable change takes effect on the next deployment).
#
#   powershell -File Set-LiveSourcePins.ps1                                  # dry run (default): prints only
#   powershell -File Set-LiveSourcePins.ps1 -Apply -Authorization "RAY AUTHORIZES SERVER-1 SOURCE PINS"
#
# Run ONLY after: (1) a staff PC's connection test prints "VERDICT: ... MATCH ... CURRENT", (2) Ray authorizes this change in writing.
param([switch]$Apply, [string]$Authorization = '',
      [string]$Project = 'a0099b0d-f56c-405f-bd84-aada0d3812ec', [string]$Environment = 'production', [string]$Service = 'backend',
      [string]$Source = 'SERVER-1/McLabor via Access export', [string]$Server = 'SERVER-1')
$ErrorActionPreference = 'Stop'
$wanted = [ordered]@{ SYNC_EXPECTED_SOURCE = $Source; SYNC_EXPECTED_SERVER = $Server }
$current = @{}
$kv = & railway variables --service $Service --project $Project --environment $Environment --kv 2>$null
foreach ($line in $kv) { $k = ($line -split '=', 2)[0]; if ($wanted.Contains($k)) { $current[$k] = ($line -split '=', 2)[1] } }   # only these two (non-secret) values are ever read out of the list
Write-Output "Target: project $Project, environment $Environment, service $Service"
foreach ($k in $wanted.Keys) { Write-Output ("  {0}: now '{1}'  ->  '{2}'" -f $k, $(if ($current.ContainsKey($k)) { $current[$k] } else { '(not set)' }), $wanted[$k]) }
if (-not $Apply) { Write-Output "DRY RUN: nothing was changed. Use -Apply -Authorization '<the phrase>' after Ray's written authorization."; exit 0 }
if ($Authorization -ne 'RAY AUTHORIZES SERVER-1 SOURCE PINS') { throw "Refusing: the exact authorization phrase is required. Nothing was changed." }
$rb = Join-Path $PSScriptRoot ("rollback-source-pins-{0}.txt" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
($current.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) | Out-File -FilePath $rb -Encoding ascii
foreach ($k in $wanted.Keys) { & railway variables --service $Service --project $Project --environment $Environment --set "$k=$($wanted[$k])" | Out-Null }
Write-Output "Set. Previous values saved in $rb (to roll back: set them again). The backend picks the change up at its next deployment:"
Write-Output "  railway redeploy --service $Service --project $Project --environment $Environment -y"
