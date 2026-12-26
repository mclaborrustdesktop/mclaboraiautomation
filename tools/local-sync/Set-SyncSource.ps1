# Set-SyncSource.ps1 - chooses WHERE the sync job reads from. One command each:
#
#   Switch to the read-only login (the permanent setup; asks for its password once, hidden):
#       powershell -ExecutionPolicy Bypass -File Set-SyncSource.ps1 -Login mclabor_web_sync
#   TEMPORARY: use the login of the Access links (read from an Access file's link settings, never shown):
#       powershell -ExecutionPolicy Bypass -File Set-SyncSource.ps1 -FromAccessLink "C:\path\copy.accdb"
#   Back to the local SQL Server on this PC (Windows login):
#       powershell -ExecutionPolicy Bypass -File Set-SyncSource.ps1 -Local
#
# The login is tested first (one SELECT). If the test fails, nothing is changed. The login is stored ONLY in Windows Credential Manager (this Windows account),
# under one fixed name, so storing the read-only login REPLACES the temporary one. settings.json keeps the server and that name - never the login itself.
[CmdletBinding(DefaultParameterSetName = 'Login')]
param(
    [Parameter(ParameterSetName = 'Login', Mandatory = $true)][string]$Login,
    [Parameter(ParameterSetName = 'Access', Mandatory = $true)][string]$FromAccessLink,
    [Parameter(ParameterSetName = 'Local', Mandatory = $true)][switch]$Local,
    [string]$Server = '10.1.10.32,1433',               # SERVER-1\SQLEXPRESS by its port (the instance name cannot be looked up from this PC)
    [string]$ExpectMachine = '',                     # what the server must call itself; empty: keep the saved value (first time: shown and saved)
    [string]$CredentialName = 'MCLaborSync:SERVER-1',
    [string]$AppDir = (Join-Path $env:LOCALAPPDATA 'MCLaborSync')
)
$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'SqlSource.ps1')
$script:McLaborStatementLog = Join-Path $AppDir ("logs\statements-{0}.log" -f (Get-Date -Format 'yyyyMMdd'))
$sf = Join-Path $AppDir 'settings.json'
if (-not (Test-Path $sf)) { throw "settings.json not found in $AppDir (run Install-SyncTask.ps1 first)." }
$settings = [ordered]@{}
$j = Get-Content $sf -Raw | ConvertFrom-Json; foreach ($p in $j.PSObject.Properties) { $settings[$p.Name] = $p.Value }
function Save-Settings { ($settings | ConvertTo-Json) | Out-File $sf -Encoding utf8 }

if ($Local) {
    $settings.sqlServer = 'localhost,1433'; $settings.sqlCredential = ''; $settings.expectMachine = ''; $settings.sqlLoginTemporary = $false; $settings.sourceNote = 'local SQL Server on this PC (Windows login)'
    Save-Settings
    "The sync job now reads the LOCAL SQL Server on this PC again (Windows login). The stored SERVER-1 login was left in Credential Manager."
    exit 0
}

if ($FromAccessLink) {
    $temporary = $true
    $e = New-Object -ComObject DAO.DBEngine.120
    $d = $e.OpenDatabase((Resolve-Path $FromAccessLink).Path, $false, $true)      # shared, READ-ONLY
    try {
        $u = ''; $pw = $null
        foreach ($t in $d.TableDefs) {
            $c = [string]$t.Connect
            if ($c -match '(?i)(?:^|;)UID=([^;]+)' ) { $u = $Matches[1]; if ($c -match '(?i)(?:^|;)PWD=([^;]*)') { $pw = New-Object Security.SecureString; foreach ($ch in $Matches[1].ToCharArray()) { $pw.AppendChar($ch) }; $pw.MakeReadOnly() }; break }
        }
    } finally { $d.Close(); $c = $null; $Matches = $null }
    if (-not $u -or -not $pw) { throw "No SQL login was found in the link settings of that Access file." }
    $user = $u
} else {
    $temporary = $false
    $user = $Login
    $pw = Read-Host -AsSecureString "Password of the SQL login '$Login' on $Server (not shown, stored only in Windows Credential Manager)"
    $pw.MakeReadOnly()
}

# test BEFORE anything is saved: connect, check which server answers, read one row count
$cn = Open-McLaborSql -SqlServer $Server -AppName 'MCLaborSync-setup' -Credential (New-Object System.Data.SqlClient.SqlCredential($user, $pw))
try {
    $c = New-McLaborSelect $cn "SELECT CAST(SERVERPROPERTY('MachineName') AS nvarchar(128))"
    $machine = [string]$c.ExecuteScalar()
    $want = if ($ExpectMachine) { $ExpectMachine } elseif ($settings.expectMachine) { [string]$settings.expectMachine } else { $machine }
    $info = Assert-McLaborServer $cn $want
    $c = New-McLaborSelect $cn 'SELECT COUNT_BIG(*) FROM [dbo].[tblTracking] WITH (NOLOCK)'
    $n = [long]$c.ExecuteScalar()
} finally { $cn.Close() }

[McLaborCred]::Write($CredentialName, $user, $pw, $(if ($temporary) { 'TEMPORARY: login of the Access links, until the read-only login exists' } else { 'read-only login for the website sync' }))
$settings.sqlServer = $Server; $settings.sqlCredential = $CredentialName; $settings.expectMachine = $info.machine; $settings.sqlLoginTemporary = $temporary
$settings.sourceNote = $(if ($temporary) { "TEMPORARY since $(Get-Date -Format 'yyyy-MM-dd'): the login of the Access links. Switch with: Set-SyncSource.ps1 -Login mclabor_web_sync" } else { "read-only login, set $(Get-Date -Format 'yyyy-MM-dd')" })
Save-Settings
"Connected to $($info.serverName) / $($info.database) and read a row count ({0:n0} assignments)." -f $n
"The sync job now reads $Server with the $(if ($temporary) { 'TEMPORARY Access-link' } else { 'read-only' }) login (kept in Windows Credential Manager as '$CredentialName'; nothing was printed or written to a file)."
