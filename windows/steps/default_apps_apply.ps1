# Применить программы по умолчанию из C:\ProgramData\FUJION\default_apps.xml через PS-SFTA (без админа).
# .pdf/http/https защищены драйвером UCPD — только вручную в «Параметрах». Лог: _outside\logs\default_apps_apply.log
. 'F:\Documents\Agents_Utilities\Claude Code\_outside\tools\SFTA.ps1'
$x = [xml](Get-Content 'C:\ProgramData\FUJION\default_apps.xml' -Encoding UTF8)
$override = @{ '.csv' = 'Excel.CSV' }
$L = New-Object System.Collections.Generic.List[string]; $ok = 0
foreach ($a in $x.DefaultAssociations.Association) {
  if ($a.Identifier -eq '.pdf') { continue }
  $id = if ($override.ContainsKey($a.Identifier)) { $override[$a.Identifier] } else { $a.ProgId }
  try { Set-FTA $id $a.Identifier -ErrorAction Stop 2>$null | Out-Null } catch {}
  if ((Get-FTA $a.Identifier) -eq $id) { $ok++ } else { $L.Add("не встало: $($a.Identifier) -> $id") }
}
$L.Insert(0, ("{0:s}  назначено {1}" -f (Get-Date), $ok))
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\default_apps_apply.log', $L, (New-Object Text.UTF8Encoding $true))
$L