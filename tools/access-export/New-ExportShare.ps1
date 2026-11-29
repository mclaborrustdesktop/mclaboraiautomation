# New-ExportShare.ps1 - ONE-TIME, on the OFFICE PC, in an elevated PowerShell (the office account is a local administrator;
# Windows shows its own UAC prompt, no other credential is involved):
#   powershell -ExecutionPolicy Bypass -File tools\access-export\New-ExportShare.ps1
#
# Creates the folder the staff PC's exports are written to and shares it to ONE dedicated local account only:
#   - local account 'mclabor-export' (standard user, no local sign-in, password typed here, hidden, never stored by this script)
#   - folder C:\MCLaborExport: Administrators, SYSTEM and the office account full control; mclabor-export may write; nobody else
#   - share 'MCLaborExport' for mclabor-export only (Change), with SMB encryption required (the export is encrypted on the LAN)
# The staff PC saves that account for this PC once (cmdkey /add:<office-pc> /user:mclabor-export /pass) - see the package README.
# Remove everything:  New-ExportShare.ps1 -Remove
param([string]$Folder = 'C:\MCLaborExport', [string]$ShareName = 'MCLaborExport', [string]$Account = 'mclabor-export', [switch]$Remove)
$ErrorActionPreference = 'Stop'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { throw "Run this in an elevated PowerShell (right-click, Run as administrator) on the office PC." }
if ($Remove) {
    Remove-SmbShare -Name $ShareName -Force -ErrorAction SilentlyContinue
    Remove-LocalUser -Name $Account -ErrorAction SilentlyContinue
    Write-Output "Share '$ShareName' and account '$Account' removed. The folder $Folder and its files are kept."
    exit 0
}
if (-not (Get-LocalUser -Name $Account -ErrorAction SilentlyContinue)) {
    $pw = Read-Host -AsSecureString "New password for the local account '$Account' (12+ characters; you will type it once on the staff PC too)"
    if ((New-Object System.Net.NetworkCredential('', $pw)).Password.Length -lt 12) { throw "Password too short. Nothing created." }
    New-LocalUser -Name $Account -Password $pw -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires -Description 'MC Labor export drop (network access only)' | Out-Null
    Remove-Variable pw
    Write-Output "Local account '$Account' created (not a member of any group: no local sign-in; network access to the share only)."
} else { Write-Output "Local account '$Account' already exists; password unchanged." }
# Deny local/interactive sign-in for that account via the Guests group membership trick is NOT used; the account is in no
# group, so it cannot open a session on this PC's desktop. Its only use is the share.
New-Item -ItemType Directory -Force $Folder | Out-Null
$acl = Get-Acl $Folder
$acl.SetAccessRuleProtection($true, $false)   # no inherited rights (removes 'Users: read')
foreach ($r in @($acl.Access)) { $acl.RemoveAccessRule($r) | Out-Null }
$full = [Security.AccessControl.FileSystemRights]::FullControl
$modify = [Security.AccessControl.FileSystemRights]::Modify
$inh = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
foreach ($who in @('BUILTIN\Administrators', 'NT AUTHORITY\SYSTEM', "$env:USERDOMAIN\$env:USERNAME")) {
    $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($who, $full, $inh, 'None', 'Allow')))
}
$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule("$env:COMPUTERNAME\$Account", $modify, $inh, 'None', 'Allow')))
Set-Acl $Folder $acl
if (Get-SmbShare -Name $ShareName -ErrorAction SilentlyContinue) { Remove-SmbShare -Name $ShareName -Force }
New-SmbShare -Name $ShareName -Path $Folder -ChangeAccess "$env:COMPUTERNAME\$Account" -EncryptData $true -FolderEnumerationMode AccessBased -Description 'MC Labor approved-table exports from the staff PC' | Out-Null
Write-Output "Folder $Folder shared as \\$env:COMPUTERNAME\$ShareName for $env:COMPUTERNAME\$Account only, SMB encryption required."
Write-Output "Check:  Get-SmbShareAccess -Name $ShareName;  (Get-Acl $Folder).Access | Format-Table IdentityReference, FileSystemRights"
Write-Output "On the staff PC (once, as the staff member):  cmdkey /add:$env:COMPUTERNAME /user:$env:COMPUTERNAME\$Account /pass   then  dir \\$env:COMPUTERNAME\$ShareName"
