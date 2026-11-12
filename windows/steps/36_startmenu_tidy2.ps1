# Шаг 36 (09.11, Алексей: «посмотри ещё раз весь Пуск, это ещё не всё», «минималистично», «сторож хрома чтоб не сломался»).
# 0) переустановка сторожа ярлыков GPU 960 (шаг 22 → копия исправленного шага 14 в ProgramData + немедленный запуск: чинит ярлык Chrome,
#    испорченный обновлением 07.11 — флаг --source-shortcut-location перед обёрткой)
# 1–5) второй проход «Пуска». Ничего не удаляет: убранное → _startmenu_backup\tidy2_<время>\removed; полная копия — \full.
param([switch]$DryRun)
$ErrorActionPreference = 'Continue'
$P = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$U = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu\Programs'
$T = Get-Date -Format yyyy-MM-dd_HHmm
$B = "F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\tidy2_$T"
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\36_startmenu_tidy2.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
function Short([string]$pathText) { $pathText -replace [regex]::Escape($P), 'ALL' -replace [regex]::Escape($U), 'USER' }   # НЕ $p — это тот же $P (регистр)
function Ensure($d) { if (-not $DryRun -and -not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force $d | Out-Null } }
function Put($src, $dstDir, $newName) {
  if (-not (Test-Path -LiteralPath $src)) { Log "  нет: $(Short $src)"; return }
  $n = if ($newName) { $newName + [IO.Path]::GetExtension($src) } else { Split-Path $src -Leaf }
  $dst = Join-Path $dstDir $n; Log "  перенос: $(Short $src) -> $(Short $dst)"
  if ($DryRun) { return }; Ensure $dstDir; Move-Item -LiteralPath $src -Destination $dst -Force
}
function Retire($path) {
  if (-not (Test-Path -LiteralPath $path)) { Log "  нет: $(Short $path)"; return }
  $rel = Short $path; Log "  в бэкап: $rel"
  if ($DryRun) { return }; $dst = Join-Path "$B\removed" $rel; Ensure (Split-Path $dst); Move-Item -LiteralPath $path -Destination $dst -Force
}

Log "=== шаг 36, DryRun=$DryRun"
Log "[0/5] сторож ярлыков GPU 960 (шаг 22)"
if ($DryRun) { & 'F:\Documents\Agents_Utilities\Claude Code\_outside\steps\14_gpu960_shortcuts.ps1' -DryRun | ForEach-Object { Log "  $_" } }
else { & 'F:\Documents\Agents_Utilities\Claude Code\_outside\steps\22_gpu960_autostart.ps1' | ForEach-Object { Log "  $_" }; [Threading.Thread]::Sleep(8000)
  Get-Content 'C:\ProgramData\FUJION\gpu960_shortcuts.log' -Tail 6 -Encoding UTF8 | ForEach-Object { Log "  сторож: $_" } }
if (-not $DryRun) {
  & robocopy.exe $P "$B\full\ALL" /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null
  & robocopy.exe $U "$B\full\USER" /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null
  Log "  полная копия «Пуска»: $B\full"
}
Log "[1/5] Steam: дубль ярлыка Steam, EA app — к играм"
Retire "$P\Steam\Steam.lnk"                     # второй Steam.lnk есть в USER\Steam
Put "$P\EA\EA.lnk" "$P\Steam" 'EA app'
Retire "$P\EA"
Log "[2/5] корень пользователя → по папкам (Discord остаётся в корне, как Telegram)"
Put "$U\Ableton Live 11 Suite.lnk" "$P\Audio"
Put "$U\Auto Dark Mode.lnk" "$P\Utilities"
Put "$U\DigUp.lnk" "$P\Utilities"
Put "$P\Microsoft Edge.lnk" "$P\Utilities"       # заблокирован в simplewall, каждый день не нужен; сторож GPU 960 ищет его по имени во всех папках
Retire "$U\Scoop Apps"                          # mitmdump/mitmproxy/mitmweb — консольные, из «Пуска» не запускаются
Log "[3/5] Office — только программы"
foreach ($n in 'Database Compare', 'Office Language Preferences', 'Skype for Business', 'Spreadsheet Compare') { Retire "$P\Office\$n.lnk" }
Log "[4/5] LaTeX — без TeXworks (редактор — Texmaker)"
Retire "$P\LaTeX\TeXworks.lnk"
Log "[5/5] итог"
foreach ($r in @(@('ALL', $P), @('USER', $U))) {
  Log ("  {0} корень: {1}" -f $r[0], ((Get-ChildItem -LiteralPath $r[1] -File -Force | Where-Object Name -ne 'desktop.ini' | ForEach-Object BaseName) -join ', '))
}
Get-ChildItem -LiteralPath $P -Directory -Force | ForEach-Object { Log ("  [{0}] {1}" -f $_.Name, @(Get-ChildItem -LiteralPath $_.FullName -Recurse -File -Force | Where-Object Name -ne 'desktop.ini').Count) }
$sc = (New-Object -ComObject WScript.Shell).CreateShortcut("$P\Google Chrome.lnk"); Log "  Chrome: $($sc.TargetPath) $($sc.Arguments)"
Log "=== готово"
