# Шаг 37 (09.11, Алексей): EA — оставить как было (обновление всё равно создаст заново); Ableton — в корень; Windows Phone → Development.
param([switch]$DryRun)
$ErrorActionPreference = 'Continue'
$P = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$U = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu\Programs'
$Bk = 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\tidy2_2026-11-09_1146\removed\ALL\EA'
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\37_startmenu_tidy3.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
function Move-One([string]$src, [string]$dst) {
  if (-not (Test-Path -LiteralPath $src)) { Log "  нет: $src"; return }
  Log ("  {0} -> {1}" -f ($src -replace [regex]::Escape($P), 'ALL' -replace [regex]::Escape($U), 'USER'), ($dst -replace [regex]::Escape($P), 'ALL' -replace [regex]::Escape($U), 'USER'))
  if ($DryRun) { return }
  New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null; Move-Item -LiteralPath $src -Destination $dst -Force
}
Log "=== шаг 37, DryRun=$DryRun"
Log "[1/3] EA — как было"
Move-One "$P\Steam\EA app.lnk" "$P\EA\EA.lnk"
if (Test-Path -LiteralPath $Bk) { Get-ChildItem -LiteralPath $Bk -File -Force | ForEach-Object { Move-One $_.FullName "$P\EA\$($_.Name)" } } else { Log "  нет бэкапа $Bk" }
Log "[2/3] Ableton — в корень"
Move-One "$P\Audio\Ableton Live 11 Suite.lnk" "$U\Ableton Live 11 Suite.lnk"
Log "[3/3] Windows Phone → Development"
if (Test-Path -LiteralPath "$P\Windows Phone") {
  Get-ChildItem -LiteralPath "$P\Windows Phone" -File -Force | Where-Object Name -ne 'desktop.ini' | ForEach-Object { Move-One $_.FullName "$P\Development\$($_.Name)" }
  if (-not $DryRun -and -not @(Get-ChildItem -LiteralPath "$P\Windows Phone" -Recurse -File -Force | Where-Object Name -ne 'desktop.ini').Count) { [IO.Directory]::Delete("$P\Windows Phone", $true); Log "  пустая папка Windows Phone убрана" }
}
Log ("  Development: " + ((Get-ChildItem -LiteralPath "$P\Development" -File | ForEach-Object BaseName) -join ', '))
Log ("  EA: " + ((Get-ChildItem -LiteralPath "$P\EA" -File -EA SilentlyContinue | ForEach-Object BaseName) -join ', '))
Log "=== готово"
