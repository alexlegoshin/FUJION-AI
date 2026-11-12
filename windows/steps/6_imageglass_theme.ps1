# Шаг 6. Тема «Karton» для ImageGlass (от админа: папка тем в Program Files) + она по умолчанию (igconfig.default.json)
$L = New-Object System.Collections.Generic.List[string]
$ig = 'C:\Program Files\ImageGlass'
if (Test-Path "$ig\ImageGlass.exe") {
  robocopy 'F:\Documents\Agents_Utilities\Claude Code\_outside\themes\ImageGlass\Karton' "$ig\Themes\Karton" /E /NP /NFL /NDL /NJH /NJS | Out-Null
  $L.Add("тема скопирована: " + (Test-Path "$ig\Themes\Karton\igtheme.json"))
  $def = "$ig\igconfig.default.json"
  if (Test-Path $def) { Copy-Item $def "$def.bak" -Force; $j = Get-Content $def -Raw -Encoding UTF8 | ConvertFrom-Json } else { $j = [pscustomobject]@{} }
  foreach ($k in 'DarkTheme','LightTheme') { $j | Add-Member -NotePropertyName $k -NotePropertyValue 'Karton' -Force }
  [IO.File]::WriteAllText($def, ($j | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding $false))
  $L.Add("igconfig.default.json: DarkTheme/LightTheme = Karton")
} else { $L.Add("ImageGlass не найден") }
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\6_imageglass_theme.log', $L, (New-Object Text.UTF8Encoding $true))