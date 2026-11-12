# 22.10 (Алексей: «проверь потом, будет ли C засираться»): снимок того, что на C: может расти.
# c_growth.ps1            — записать снимок в _outside\logs\c_growth.csv (дата;место;ГБ) и показать разницу с прошлым
# Без админа. Папки, которых нет, пропускаются.
$U = $env:USERPROFILE
$places = [ordered]@{
  'C: свободно'             = $null
  'WSL ext4.vhdx'           = 'C:\WSL\Ubuntu-24.04\ext4.vhdx'
  'Temp пользователя (C:)'  = "$U\AppData\Local\Temp"
  'anaconda3 (base+envs)'   = 'C:\anaconda3'
  'anaconda3\envs'          = 'C:\anaconda3\envs'
  'anaconda3\pkgs (д.б. 0)' = 'C:\anaconda3\pkgs'
  'scoop'                   = "$U\scoop"
  'Claude (Roaming)'        = "$U\AppData\Roaming\Claude"
  'Claude (Packages)'       = (Get-ChildItem "$U\AppData\Local\Packages" -Directory -Filter 'Claude_*' -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
  'Google (Chrome)'         = "$U\AppData\Local\Google"
  'npm-cache'               = "$U\AppData\Local\npm-cache"
  'pip cache (д.б. 0)'      = "$U\AppData\Local\pip\cache"
  '.cache'                  = "$U\.cache"
  'Program Files'           = 'C:\Program Files'
  'Program Files (x86)'     = 'C:\Program Files (x86)'
  'ProgramData'             = 'C:\ProgramData'
  'Windows\Temp'            = 'C:\Windows\Temp'
  'Windows\SoftwareDistribution' = 'C:\Windows\SoftwareDistribution'
  'Windows\Installer'       = 'C:\Windows\Installer'
  'Корзина C:'              = 'C:\$Recycle.Bin'
  'Users\<я> всего'         = $U
}
function Get-SizeGB([string]$p) {
  if (-not $p -or -not (Test-Path -LiteralPath $p)) { return $null }
  $i = Get-Item -LiteralPath $p -Force
  if (-not $i.PSIsContainer) { return [math]::Round($i.Length / 1GB, 2) }
  [math]::Round(((Get-ChildItem -LiteralPath $p -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum) / 1GB, 2)
}
$csv = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\c_growth.csv'
$prev = @{}
if (Test-Path $csv) {
  $rows = Import-Csv $csv -Delimiter ';' -Encoding UTF8
  $last = ($rows | Select-Object -ExpandProperty date -Unique | Sort-Object | Select-Object -Last 1)
  # 05.11: числа в CSV — с точкой (InvariantCulture); старые строки 22.10 записаны с запятой — читаем оба вида
  foreach ($r in $rows | Where-Object date -eq $last) { $prev[$r.place] = [double]::Parse(($r.gb -replace ',', '.'), [Globalization.CultureInfo]::InvariantCulture) }
  "сравнение с $last"
}
$now = Get-Date -Format 'yyyy-MM-dd HH:mm'
$out = foreach ($k in $places.Keys) {
  $v = if ($k -eq 'C: свободно') { [math]::Round((Get-PSDrive C).Free / 1GB, 2) } else { Get-SizeGB $places[$k] }
  if ($v -eq $null) { continue }
  $d = if ($prev.ContainsKey($k)) { '{0:+0.00;-0.00;0}' -f ($v - $prev[$k]) } else { '' }
  "{0,-30} {1,8:N2} ГБ  {2}" -f $k, $v, $d | Write-Host
  [pscustomobject]@{ date = $now; place = $k; gb = $v.ToString([Globalization.CultureInfo]::InvariantCulture) }
}
$out | Export-Csv $csv -Delimiter ';' -Encoding UTF8 -NoTypeInformation -Append
