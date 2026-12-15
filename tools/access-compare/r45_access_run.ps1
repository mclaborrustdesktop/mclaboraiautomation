# Round 45 phase 3: run the office's EXPORTED saved queries in REAL Access (ACE) on a LOCAL Access file filled with the isolated test data (never the office database, no linked table).
# Input: a spec JSON {tables:[{name, cols:[[name,type]...], rows:[[...]]}], steps:[{sql}|{q}|{def,sql}], dump:[name...]}.  Output: dump JSON.
param([string]$SpecPath, [string]$OutPath)
$ErrorActionPreference = "Stop"
$spec = Get-Content $SpecPath -Raw -Encoding UTF8 | ConvertFrom-Json
$file = Join-Path (Split-Path $OutPath) ("r45_test_" + (Get-Date -Format "HHmmssfff") + ".accdb")
$app = New-Object -ComObject Access.Application
$ci = [Globalization.CultureInfo]::InvariantCulture
function Lit($v, $t) {
  if ($null -eq $v -or "$v" -eq "") { return "Null" }
  switch ($t) {
    "t" { $x = [datetime]::Parse("$v", $ci); return "#" + $x.ToString("M/d/yyyy HH:mm:ss", $ci) + "#" }
    "s" { return "'" + ("$v" -replace "'", "''") + "'" }
    "m" { return "'" + ("$v" -replace "'", "''") + "'" }
    "b" { if ($v -eq $true -or "$v" -eq "True" -or "$v" -eq "1") { return "True" } else { return "False" } }
    default { return ([double]$v).ToString("R", $ci) }
  }
}
$ddl = @{ l = "LONG"; d = "DOUBLE"; s = "TEXT(255)"; m = "MEMO"; t = "DATETIME"; b = "YESNO" }
$log = @()
try {
  $app.AutomationSecurity = 3; $app.Visible = $false
  $app.NewCurrentDatabase($file); $db = $app.CurrentDb()
  foreach ($t in $spec.tables) {
    $cols = ($t.cols | ForEach-Object { "[" + $_[0] + "] " + $ddl[$_[1]] }) -join ", "
    $db.Execute("CREATE TABLE [$($t.name)] ($cols)")
    $names = ($t.cols | ForEach-Object { "[" + $_[0] + "]" }) -join ","
    foreach ($r in $t.rows) {
      $vals = @(); for ($i = 0; $i -lt $t.cols.Count; $i++) { $vals += (Lit $r[$i] $t.cols[$i][1]) }
      $db.Execute("INSERT INTO [$($t.name)] ($names) VALUES ($($vals -join ','))")
    }
  }
  foreach ($s in $spec.steps) {
    try {
      if ($s.def) { $db.CreateQueryDef($s.def, $s.sql) | Out-Null }
      elseif ($s.q) { $qd = $db.CreateQueryDef("", $s.sql); $qd.Execute(); $log += "ok  $($s.q)" }
      else { $db.Execute($s.sql); $log += "ok  sql" }
    } catch { $log += ("ERR " + ($s.q + $s.def + $s.sql).Substring(0, [Math]::Min(60, ($s.q + $s.def + $s.sql).Length)) + " :: " + $_.Exception.Message) }
  }
  $res = @{}
  foreach ($n in $spec.dump) {
    $rs = $db.OpenRecordset("SELECT * FROM [$n]"); $list = @()
    while (-not $rs.EOF) { $o = [ordered]@{}; foreach ($f in $rs.Fields) { $v = $f.Value; if ($v -is [datetime]) { $v = $v.ToString("yyyy-MM-dd HH:mm:ss") }; $o[$f.Name] = $v }; $list += [pscustomobject]$o; $rs.MoveNext() }
    $rs.Close(); $res[$n] = $list
  }
  $res["_log"] = $log
  [IO.File]::WriteAllText($OutPath, ($res | ConvertTo-Json -Depth 6 -Compress), [Text.Encoding]::UTF8)
  Write-Output (($log | Where-Object { $_ -like "ERR*" }) -join "`n")
  Write-Output ("steps {0}, errors {1}; dumped: {2}" -f $spec.steps.Count, ($log | Where-Object { $_ -like "ERR*" }).Count, ($spec.dump -join ","))
} finally { try { $app.CloseCurrentDatabase() } catch {}; try { $app.Quit() } catch {} }
