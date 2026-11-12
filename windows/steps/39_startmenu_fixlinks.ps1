# Шаг 39 (09.11): ярлыки FUJION «Plans» и «Logs - PC tests» после переезда «Документов» на F: Windows переписала на F:\Documents\Claude Code
# (ярлык хранил путь относительно известной папки «Документы»). Пересоздаём с абсолютным путём; у WinRAR рабочая папка E:\Desktop → F:\Desktop.
param([switch]$DryRun)
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\39_startmenu_fixlinks.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
$F = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs\FUJION'
$fix = @(
  @("$F\Plans - DESKTOP-FUJION.lnk", 'F:\Documents\Agents\ПЛАНЫ_DESKTOP-FUJION.md'),
  @("$F\Logs - PC tests.lnk", 'F:\Documents\Agents_Utilities\Claude Code\pc-tests')
)
$sh = New-Object -ComObject WScript.Shell
Log "=== шаг 39, DryRun=$DryRun"
foreach ($x in $fix) {
  $old = $sh.CreateShortcut($x[0]); Log "  $($x[0] | Split-Path -Leaf): $($old.TargetPath) -> $($x[1]) (цель есть: $(Test-Path -LiteralPath $x[1]))"
  if ($DryRun) { continue }
  Copy-Item -LiteralPath $x[0] -Destination "F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\$(Split-Path $x[0] -Leaf).before-39" -Force
  [IO.File]::Delete($x[0])                                   # пересоздать с нуля — без старой привязки к «Документам»
  $l = $sh.CreateShortcut($x[0]); $l.TargetPath = $x[1]; $l.Save()
  Log "    стало: $($sh.CreateShortcut($x[0]).TargetPath)"
}
$w = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Utilities\WinRAR.lnk'
$l = $sh.CreateShortcut($w); Log "  WinRAR: рабочая папка $($l.WorkingDirectory) -> F:\Desktop"
if (-not $DryRun) { $l.WorkingDirectory = 'F:\Desktop'; $l.Save() }
Log "=== готово"
