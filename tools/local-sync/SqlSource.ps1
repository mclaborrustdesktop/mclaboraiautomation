# SqlSource.ps1 - shared by Sync-LocalSql.ps1, Export-FromLocalSql.ps1 and Set-SyncSource.ps1 (dot-sourced).
#
# The ONE place that opens a SQL Server connection for the sync job, and the ONE place that lets a statement through:
#   * Which server: the local instance on this PC (Windows login), or an APPROVED remote host with a login kept in Windows Credential Manager. Every other host is refused.
#   * Which statements: one single SELECT. Anything else (INSERT, UPDATE, DELETE, EXEC, ALTER, CREATE, DROP, SELECT ... INTO, a second statement, ...) is refused BEFORE it is sent.
#   * Every statement is logged with its TYPE and the object it reads - never its values or results.
# The login is never printed, logged or written to a file: it lives in Windows Credential Manager (this Windows account only) and travels as a SecureString.
# Windows PowerShell 5.1.

$script:McLaborApprovedRemoteHosts = @('10.1.10.32')          # SERVER-1 (approved by Ray, read-only). Nothing else.
$script:McLaborStatementLog = ''                               # set by the caller: <AppDir>\logs\statements-yyyyMMdd.log
$script:McLaborServerTag = ''

Add-Type -AssemblyName System.Data
if (-not ('McLaborCred' -as [type])) {
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices; using System.Security;
public static class McLaborCred {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct CREDENTIAL { public int Flags; public int Type; public string TargetName; public string Comment; public long LastWritten; public int CredentialBlobSize; public IntPtr CredentialBlob;
                        public int Persist; public int AttributeCount; public IntPtr Attributes; public string TargetAlias; public string UserName; }
    [DllImport("advapi32.dll", EntryPoint = "CredReadW", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool CredRead(string target, int type, int flags, out IntPtr cred);
    [DllImport("advapi32.dll", EntryPoint = "CredWriteW", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool CredWrite(ref CREDENTIAL cred, int flags);
    [DllImport("advapi32.dll")] static extern void CredFree(IntPtr p);
    public static bool Read(string target, out string user, out SecureString password) {
        user = null; password = null; IntPtr p;
        if (!CredRead(target, 1, 0, out p)) return false;
        try {
            CREDENTIAL c = (CREDENTIAL)Marshal.PtrToStructure(p, typeof(CREDENTIAL));
            user = c.UserName; password = new SecureString();
            for (int i = 0; i + 1 < c.CredentialBlobSize; i += 2) password.AppendChar((char)Marshal.ReadInt16(c.CredentialBlob, i));
            password.MakeReadOnly(); return true;
        } finally { CredFree(p); }
    }
    public static void Write(string target, string user, SecureString password, string comment) {
        IntPtr blob = Marshal.SecureStringToGlobalAllocUnicode(password);
        try {
            CREDENTIAL c = new CREDENTIAL(); c.Type = 1; c.TargetName = target; c.UserName = user; c.Comment = comment; c.Persist = 2; c.CredentialBlob = blob; c.CredentialBlobSize = password.Length * 2;
            if (!CredWrite(ref c, 0)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        } finally { Marshal.ZeroFreeGlobalAllocUnicode(blob); }
    }
}
"@
}

function Get-McLaborSqlCredential([string]$Target) {
    $u = $null; $p = $null
    if (-not [McLaborCred]::Read($Target, [ref]$u, [ref]$p)) { throw "No login named '$Target' is stored in Windows Credential Manager for this Windows account (Set-SyncSource.ps1 stores it)." }
    return (New-Object System.Data.SqlClient.SqlCredential($u, $p))
}

function Test-McLaborLocalHost([string]$SqlServer) {
    $h = ($SqlServer -split '[,\\]')[0].Trim().ToLower()
    return ($h -in @('localhost', '127.0.0.1', '.', '(local)', $env:COMPUTERNAME.ToLower()))
}

function Open-McLaborSql([string]$SqlServer, [string]$CredentialTarget, [string]$AppName = 'MCLaborSync', [string]$Database = 'McLabor', $Credential = $null) {
    $h = ($SqlServer -split '[,\\]')[0].Trim().ToLower()
    $base = "Server=$SqlServer;Database=$Database;Application Name=$AppName;ApplicationIntent=ReadOnly;Connect Timeout=15;Encrypt=False"
    $script:McLaborServerTag = $h
    if (Test-McLaborLocalHost $SqlServer) {
        $cn = New-Object System.Data.SqlClient.SqlConnection("$base;Integrated Security=SSPI")
    } elseif ($h -in $script:McLaborApprovedRemoteHosts) {
        if (-not $Credential) {
            if (-not $CredentialTarget) { throw "Reading '$SqlServer' needs a login stored in Windows Credential Manager (settings.json: sqlCredential)." }
            $Credential = Get-McLaborSqlCredential $CredentialTarget
        }
        $cn = New-Object System.Data.SqlClient.SqlConnection($base, $Credential)
    } else {
        throw "Refusing to read '$SqlServer': only the local SQL Server on this PC or an approved server ($($script:McLaborApprovedRemoteHosts -join ', ')) may be read."
    }
    $cn.Open()
    return $cn
}

# Returns the statement's type and the object it reads; ok = it is one single plain SELECT.
function Test-McLaborSelectOnly([string]$Sql) {
    $s = $Sql -replace "'(?:[^']|'')*'", "''"            # string literals cannot hide a keyword
    $s = $s -replace '\[[^\]]*\]', '[x]'                 # neither can a bracketed name (a column called [Update Date] is fine)
    $type = if ($s -match '^\s*([A-Za-z_]+)') { $Matches[1].ToUpper() } else { 'UNKNOWN' }
    $object = if ($Sql -match '(?i)\bFROM\s+((?:(?:\[[^\]]+\]|\w+)\.)*(?:\[[^\]]+\]|\w+))') { $Matches[1].Trim() } else { '(server properties)' }
    $why = ''
    if ($type -ne 'SELECT') { $why = "it is a $type statement" }
    elseif ($s -match ';|--|/\*') { $why = 'more than one statement, or a comment' }
    elseif ($s -match '(?i)\b(INSERT|UPDATE|DELETE|MERGE|EXEC|EXECUTE|ALTER|CREATE|DROP|TRUNCATE|INTO|GRANT|REVOKE|DENY|BACKUP|RESTORE|SHUTDOWN|DBCC|USE|SET|DECLARE|BEGIN|COMMIT|ROLLBACK|OPENROWSET|OPENQUERY|OPENDATASOURCE|WAITFOR|KILL|BULK|RECONFIGURE|sp_\w*|xp_\w*)\b') { $why = "it contains $($Matches[1].ToUpper())"; $type = "SELECT+$($Matches[1].ToUpper())" }
    return [pscustomobject]@{ ok = (-not $why); type = $type; object = $object; why = $why }
}

function New-McLaborSelect($Connection, [string]$Sql) {
    $t = Test-McLaborSelectOnly $Sql
    if ($script:McLaborStatementLog) {
        try { Add-Content -Path $script:McLaborStatementLog -Encoding UTF8 -Value ("{0} {1} {2} {3} {4}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $script:McLaborServerTag, $(if ($t.ok) { 'SENT   ' } else { 'REFUSED' }), $t.type, $t.object) } catch { }
    }
    if (-not $t.ok) { throw "Only one plain SELECT statement may be sent to the SQL Server (refused: $($t.why))." }
    $cmd = $Connection.CreateCommand(); $cmd.CommandText = $Sql; $cmd.CommandTimeout = 0
    return $cmd
}

# What the server says about itself; throws unless it is the expected machine / instance / database.
function Assert-McLaborServer($Connection, [string]$ExpectMachine, [string]$ExpectInstance = 'SQLEXPRESS', [string]$ExpectDatabase = 'McLabor') {
    $c = New-McLaborSelect $Connection "SELECT CAST(SERVERPROPERTY('MachineName') AS nvarchar(128)), CAST(SERVERPROPERTY('InstanceName') AS nvarchar(128)), DB_NAME(), CAST(SERVERPROPERTY('ServerName') AS nvarchar(128))"
    $r = $c.ExecuteReader(); [void]$r.Read(); $o = [pscustomobject]@{ machine = $r.GetString(0); instance = $(if ($r.IsDBNull(1)) { '' } else { $r.GetString(1) }); database = $r.GetString(2); serverName = $r.GetString(3) }; $r.Close()
    if (-not $ExpectMachine) { throw "No expected machine name is set for this server (settings.json: expectMachine). Nothing read." }
    if ($o.machine.ToLower() -ne $ExpectMachine.ToLower()) { throw "The SQL Server reached calls itself '$($o.machine)', not the expected '$ExpectMachine'. Nothing read." }
    if ($o.instance.ToUpper() -ne $ExpectInstance.ToUpper()) { throw "The instance is '$($o.instance)', not $ExpectInstance. Nothing read." }
    if ($o.database.ToLower() -ne $ExpectDatabase.ToLower()) { throw "The database is '$($o.database)', not $ExpectDatabase. Nothing read." }
    return $o
}

# Columns that are never read (withheld-columns.json): table name -> column names. Empty when the switch is off.
function Get-McLaborWithheld([string]$File, [bool]$Enabled = $true) {
    $map = @{}
    if (-not $Enabled) { return $map }
    if (-not (Test-Path $File)) { throw "withheld-columns.json is missing ($File): refusing to export without knowing which columns to withhold." }
    $j = Get-Content $File -Raw | ConvertFrom-Json
    foreach ($p in $j.tables.PSObject.Properties) { $map[$p.Name] = @($p.Value | ForEach-Object { [string]$_ }) }
    return $map
}

# Two withheld lists as one (employee contact columns, and the held secrets: SSN, bank account / routing number, passwords).
function Join-McLaborWithheld($A, $B) {
    $map = @{}
    foreach ($m in @($A, $B)) { if ($m) { foreach ($k in $m.Keys) { $map[$k] = @(@($map[$k]) + @($m[$k]) | Where-Object { $_ } | Select-Object -Unique) } } }
    return $map
}

# The select list of one table: a withheld column is read as NULL (its values never leave the server); the key column can never be withheld.
# A table without an integer key ($RowKey = the columns that order it): its key column is the row number in that order.
function Get-McLaborSelectList([string[]]$Columns, [string[]]$Withheld, [string]$Key, [string[]]$RowKey = @()) {
    if ($Withheld -and $Key -in $Withheld) { throw "The key column [$Key] cannot be withheld." }
    return (($Columns | ForEach-Object {
        if ($RowKey -and $_ -eq $Key) { "CAST(ROW_NUMBER() OVER (ORDER BY " + (($RowKey | ForEach-Object { "[$_]" }) -join ', ') + ") AS int) AS [$_]" }
        elseif ($Withheld -and $_ -in $Withheld) { "NULL AS [$_]" } else { "[$_]" } }) -join ', ')
}
