# Готовит ПРЕДЛАГАЕМЫЙ профиль simplewall (живой profile.xml НЕ трогает): копия + правки из аудита 02.10.
# Результат: _outside\simplewall\profile_proposed.xml и список изменений. Применяет Алексей: simplewall → Файл → Импорт.
$live = "$env:USERPROFILE\AppData\Roaming\Henry++\simplewall\profile.xml"
$outDir = 'F:\Documents\Agents_Utilities\Claude Code\_outside\simplewall'; New-Item -ItemType Directory $outDir -Force | Out-Null
$stamp = Get-Date -Format yyyy-MM-dd_HHmm
Copy-Item $live "$outDir\profile_живой_до_правок_$stamp.xml" -Force          # снимок текущего — для отката
$doc = New-Object Xml.XmlDocument; $doc.PreserveWhitespace = $true; $doc.Load($live)
$apps = $doc.SelectSingleNode('//apps')
$rows = Import-Clixml "$env:TEMP\sw_audit.clixml"
$byOrig = @{}; foreach ($r in $rows) { $byOrig[$r.Исходный] = $r }
$log = New-Object Collections.Generic.List[string]
function Item([string]$path) { foreach ($n in $apps.SelectNodes('item')) { if ($n.GetAttribute('path') -eq $path) { return $n } } }
function Remove-Item2($n, $why) { $log.Add("УДАЛЕНО      : $($n.GetAttribute('path'))   [$why]"); [void]$apps.RemoveChild($n) }

# 1) удалить: разрешённые без файла, блок без файла, временные установщики
foreach ($n in @($apps.SelectNodes('item'))) {
    $o = $n.GetAttribute('path'); $r = $byOrig[$o]
    if (-not $r) { continue }
    if ($r.Файл -and -not $r.Есть) { Remove-Item2 $n 'файла нет' ; continue }
    if ($r.Файл -and $r.Есть -and $o -match '\\downloads\\.*installer.*\.exe$|\\temp\\winget\\|\\temp\\occt\\') { Remove-Item2 $n 'временный установщик' }
}
# 2) снять разрешение (оставить в списке заблокированным)
$disable = @('%systemroot%\system32\compattelrunner.exe', 'S-1-15-2-536077884-713174666-1066051701-3219990555-339840825-1966734348-1611281757',
             '%userprofile%\appdata\local\programs\autodarkmode\adm-app\core\autodarkmodesvc.exe', '%allusersprofile%\chocolatey\choco.exe',
             'e:\programs\ableton\live 11 suite\program\ableton live 11 suite.exe')
foreach ($d in $disable) {
    $n = Item $d
    if (-not $n) { foreach ($c in $apps.SelectNodes('item')) { if ($c.GetAttribute('path') -ieq $d) { $n = $c; break } } }
    if ($n) { if ($n.HasAttribute('is_enabled')) { [void]$n.RemoveAttribute('is_enabled'); $log.Add("ЗАПРЕЩЕНО     : $($n.GetAttribute('path'))") } else { $log.Add("уже блок      : $($n.GetAttribute('path'))") } } else { $log.Add("НЕ НАЙДЕНО    : $d") }
}
# 3) разрешить нужное (с хешем и меткой времени, как у остальных записей)
$epoch = [int][double]::Parse((Get-Date -UFormat %s))
$add = @{ '%programfiles%\git\mingw64\libexec\git-core\git-remote-https.exe' = 'C:\Program Files\Git\mingw64\libexec\git-core\git-remote-https.exe'
          'e:\programs\miktex\miktex\bin\x64\mpm.exe' = 'E:\Programs\MiKTeX\miktex\bin\x64\mpm.exe'
          'e:\programs\miktex\miktex\bin\x64\miktex.exe' = 'E:\Programs\MiKTeX\miktex\bin\x64\miktex.exe' }
foreach ($k in $add.Keys) {
    $real = $add[$k]
    if (-not (Test-Path -LiteralPath $real)) { $log.Add("НЕТ ФАЙЛА     : $real"); continue }
    $n = Item $k
    if (-not $n) { $n = $doc.CreateElement('item'); $n.SetAttribute('path', $k); $n.SetAttribute('hash', (Get-FileHash -LiteralPath $real -Algorithm SHA256).Hash); $n.SetAttribute('timestamp', "$epoch"); [void]$apps.AppendChild($doc.CreateWhitespace("`t")); [void]$apps.AppendChild($n); [void]$apps.AppendChild($doc.CreateWhitespace("`r`n`t")) }
    $n.SetAttribute('is_enabled', 'true'); $log.Add("РАЗРЕШЕНО     : $k")
}
$doc.Save("$outDir\profile_proposed.xml")
$log | Set-Content "$outDir\изменения.txt" -Encoding UTF8
"записей было: $(@([xml](Get-Content $live -Raw -Encoding UTF8)).SelectNodes('//apps/item').Count)  стало: $($doc.SelectNodes('//apps/item').Count)"
$log
