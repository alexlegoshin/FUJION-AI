# Шаг 38 (09.11, Алексей: «зачем отдельная папка PascalABC.NET?»): ярлыки, лежащие в корне «Start Menu» (уровнем выше Programs),
# прошлые проходы не видели. PascalABC.NET (папка) и дубль Flowframes → бэкап; Ubuntu-24.04 → Development.
param([switch]$DryRun)
$SA = 'C:\ProgramData\Microsoft\Windows\Start Menu'; $SU = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu'
$B = "F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\strays_$(Get-Date -Format yyyy-MM-dd_HHmm)"
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\38_startmenu_strays.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
function Move-One([string]$src, [string]$dst) {
  if (-not (Test-Path -LiteralPath $src)) { Log "  нет: $src"; return }
  Log "  $src -> $dst"; if ($DryRun) { return }
  New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null; Move-Item -LiteralPath $src -Destination $dst -Force
}
Log "=== шаг 38, DryRun=$DryRun"
Move-One "$SA\PascalABC.NET" "$B\ALL\PascalABC.NET"
Move-One "$SU\Flowframes.lnk" "$B\USER\Flowframes.lnk"
Move-One "$SU\Ubuntu-24.04.lnk" "$SA\Programs\Development\Ubuntu 24.04.lnk"
Log ("  корень Start Menu (ALL): " + ((Get-ChildItem -LiteralPath $SA -Force | ForEach-Object Name) -join ', '))
Log ("  корень Start Menu (USER): " + ((Get-ChildItem -LiteralPath $SU -Force | ForEach-Object Name) -join ', '))
Log "=== готово"
