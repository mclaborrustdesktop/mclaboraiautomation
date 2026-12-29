# SyncLogic.ps1 - the parts of the sync job that decide WHAT is sent while the office is working (dot-sourced by Sync-LocalSql.ps1; tested by dev\Test-SyncReliability.ps1).
# Nothing here opens a connection: the caller hands in the fingerprints and two script blocks (take a fingerprint, re-read a list of tables).
#
# A busy server changes while it is read. The job does NOT throw the whole export away for that any more:
#   * a table whose fingerprint is the same before and after it was read is known to be exported exactly as the server holds it;
#   * the tables that moved are read again, alone (seconds instead of the whole export), up to maxRereads times;
#   * what is still moving after that is uploaded as it was last read; the next scheduled run picks up the rest.
# The website's own safeguards (no going backwards, deletion cap, rebuild list, presence table) are untouched: they judge the upload exactly as before.
# Windows PowerShell 5.1.

function Get-McLaborStaleTables($Known, $Map, [string[]]$Volatile = @()) {
    # the business tables whose exported file is not known to equal the newest fingerprint (presence / activity tables are never read again)
    return @($Map.Keys | Where-Object { $_ -notin $Volatile -and $Known[$_] -ne $Map[$_] } | Sort-Object)
}

function Invoke-McLaborSettle {
    # $Before / $After: fingerprint maps (table -> "rows:checksum") taken before and after the full export.
    # $Fingerprint: script block, returns a new map.   $Reread: script block, receives the table names to read again (it replaces their files in the export).
    # Returns: settled (every business table known equal to the last fingerprint), moving (tables still changing), rounds, reread (every table read again),
    #          final (the last fingerprint map), exact (EVERY table, the presence tables too, equals the last fingerprint: the export is exactly that state).
    param($Before, $After, [string[]]$Volatile = @(), [int]$MaxRereads = 3, [scriptblock]$Fingerprint, [scriptblock]$Reread, [scriptblock]$Log = { param($m) }, [int]$WaitSeconds = 0)
    $known = @{}
    foreach ($t in $After.Keys) { if ($Before[$t] -eq $After[$t]) { $known[$t] = $After[$t] } }
    $last = $After; $rounds = 0; $all = New-Object System.Collections.Generic.List[string]
    while ($true) {
        $stale = @(Get-McLaborStaleTables $known $last $Volatile)
        if (-not $stale -or $rounds -ge $MaxRereads) { break }
        $rounds++
        $null = & $Log "Changed while the export ran: $($stale -join ', '). Reading only these again (re-read $rounds of $MaxRereads)."
        if ($WaitSeconds -gt 0) { Start-Sleep -Seconds $WaitSeconds }
        $null = & $Reread $stale
        foreach ($t in $stale) { if ($t -notin $all) { $all.Add($t) } }
        $new = & $Fingerprint
        foreach ($t in $stale) { if ($last[$t] -eq $new[$t]) { $known[$t] = $new[$t] } else { $known.Remove($t) } }
        $last = $new
    }
    $exact = @($last.Keys | Where-Object { $known[$_] -ne $last[$_] }).Count -eq 0
    return [pscustomobject]@{ settled = (-not $stale); moving = @($stale); rounds = $rounds; reread = @($all); final = $last; exact = $exact }
}

function Merge-McLaborReread([string]$MainFolder, [string]$PartFolder, [string[]]$Tables) {
    # Puts the re-read table files into the full export and corrects its manifest (rows, checksum, size, totals, newest assignment). The export stays a complete one.
    $mf = Join-Path $MainFolder 'manifest.json'
    $mm = Get-Content $mf -Raw | ConvertFrom-Json
    $pm = Get-Content (Join-Path $PartFolder 'manifest.json') -Raw | ConvertFrom-Json
    if ($pm.spec_hash -ne $mm.spec_hash) { throw 're-read: the approved-columns list differs from the export it belongs to; nothing merged.' }
    if ($pm.source_label -ne $mm.source_label -or $pm.server_name -ne $mm.server_name -or $pm.database -ne $mm.database) { throw 're-read: it was read from another source than the export; nothing merged.' }
    foreach ($t in $Tables) {
        $pt = $pm.tables.$t
        if (-not $pt -or -not $mm.tables.$t) { throw "re-read: table $t is missing; nothing merged." }
        $src = Join-Path $PartFolder ($pt.file -replace '/', '\')
        if ((Get-FileHash -Algorithm SHA256 -Path $src).Hash.ToLower() -ne $pt.sha256) { throw "re-read: the file of $t does not match its checksum; nothing merged." }
    }
    foreach ($t in $Tables) {
        $pt = $pm.tables.$t
        Copy-Item (Join-Path $PartFolder ($pt.file -replace '/', '\')) (Join-Path $MainFolder ($mm.tables.$t.file -replace '/', '\')) -Force
        $mm.tables.$t = $pt
    }
    $rows = 0L; $dup = 0L
    foreach ($p in $mm.tables.PSObject.Properties) { $rows += [long]$p.Value.rows; $dup += [long]$p.Value.duplicate_keys }
    $mm.row_total = $rows; $mm.duplicate_keys_total = $dup
    if ('tblTracking' -in $Tables -and $pm.latest_activity) { $mm.latest_activity = $pm.latest_activity }
    ($mm | ConvertTo-Json -Depth 6) | Out-File -FilePath $mf -Encoding utf8
    return $mm
}
