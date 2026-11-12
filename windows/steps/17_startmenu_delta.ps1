# Шаг 17 (от админа, 30.09): дочистка «Пуска» после OBS/Flowframes: OBS и Flowframes -> Media, WSL -> Development,
# игры (Steam *.url из пользовательского меню + Rockstar Launcher) -> ALL\Games. Ничего не удаляется: пустые папки — в архив.
param([switch]$DryRun)
$A = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$U = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu\Programs'
$ARC = 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '_delta'
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
function Move-Shortcut([string]$src, [string]$dstDir, [string]$name = '') {
  if (-not (Test-Path -LiteralPath $src)) { Add-Log "нет: $src"; return }
  $n = if ($name) { $name } else { Split-Path $src -Leaf }
  Add-Log ("{0} -> {1}\{2}" -f ($src.Replace($A,'ALL').Replace($U,'USER')), ($dstDir.Replace($A,'ALL')), $n)
  if (-not $DryRun) { New-Item -ItemType Directory -Force $dstDir | Out-Null; Move-Item -LiteralPath $src -Destination (Join-Path $dstDir $n) -Force }
}
if (-not $DryRun) { New-Item -ItemType Directory -Force $ARC | Out-Null; Copy-Item $A "$ARC\ALL" -Recurse; Copy-Item $U "$ARC\USER" -Recurse }
Add-Log "бэкап обоих меню -> $ARC"
Move-Shortcut "$A\OBS Studio.lnk" "$A\Media"
Move-Shortcut "$A\WSL.lnk" "$A\Development"
Move-Shortcut "$A\WSL Settings.lnk" "$A\Development"
# Flowframes: ярлыка нет — создать
$ff = 'C:\Users\Alexey Legoshin\AppData\Local\Flowframes\Flowframes.exe'
Add-Log "создать ALL\Media\Flowframes.lnk -> $ff"
if (-not $DryRun -and (Test-Path $ff)) { $w = New-Object -ComObject WScript.Shell; $s = $w.CreateShortcut("$A\Media\Flowframes.lnk"); $s.TargetPath = $ff; $s.WorkingDirectory = (Split-Path $ff); $s.Save() }
# игры
Get-ChildItem -LiteralPath "$U\Steam" -Filter *.url -ErrorAction SilentlyContinue | ForEach-Object { Move-Shortcut $_.FullName "$A\Games" }
Move-Shortcut "$U\Rockstar Games\Rockstar Games Launcher.lnk" "$A\Games"
foreach ($d in "$U\Steam", "$U\Rockstar Games") {
  if ((Test-Path $d) -and -not (Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue)) { Add-Log "пустая папка -> архив: $($d.Replace($U,'USER'))"; if (-not $DryRun) { Move-Item $d "$ARC\empty_$(Split-Path $d -Leaf)" -Force } }
}
if (-not $DryRun) { & "$env:SystemRoot\System32\ie4uinit.exe" -show }
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\17_startmenu_delta$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))