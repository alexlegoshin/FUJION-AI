# Шаг 28: Lazarus 4.8 (+ Free Pascal 3.2.2, win64) и PascalABC.NET 4.0.1 Beta → E:\Programs. Ярлыки «Пуска» → Development.
# Lazarus: SHA256 сверяется с манифестом winget, подпись «Free Pascal & Lazarus Foundation».
# PascalABC.NET: не подписан, хэша у издателя нет — сверяется с хэшем файла, который скачан с pascalabc.net 10.10.
# -DryRun — только проверки и план, без установки.
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$I   = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers'
$Log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\28_pascal_install.log'
function Write-Log([string]$m) { $l = '{0:HH:mm:ss} {1}' -f (Get-Date), $m; Write-Host $l; for ($k = 0; $k -lt 5; $k++) { try { Add-Content -LiteralPath $Log -Value $l -Encoding UTF8; break } catch { [Threading.Thread]::Sleep(200) } } }

$pkgs = @(
  @{ Name='Lazarus'; File='lazarus-4.8-fpc-3.2.2-win64.exe'; Sha='ed25ee171d55e23cf14e0633159fdd2325efba56e186f8ab817ad3bf97d267d7'; Dir='E:\Programs\Lazarus'; Exe='lazarus.exe'
     Args={ param($d) @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-',"/DIR=`"$d`"",'/GROUP="Development\Lazarus"') } }
  @{ Name='PascalABC.NET'; File='PascalABCNETSetup_4-0-1-Beta.exe'; Sha='768aee81063e6e3ad85fa5ff73e05212d1b4707269558d1af01dd50290bc142b'; Dir='E:\Programs\PascalABC.NET'; Exe='PascalABCNET.exe'
     Args={ param($d) @('/S',"/D=$d") } }
)
Write-Log ("=== шаг 28: Lazarus + PascalABC.NET" + $(if ($DryRun) { ' (DRY RUN)' } else { '' }))
$n = 0
foreach ($p in $pkgs) {
  $n++
  $f = Join-Path $I $p.File
  Write-Log "[$n/3] $($p.Name): проверка $($p.File)"
  if (-not (Test-Path $f)) { Write-Log "  НЕТ ФАЙЛА — пропуск"; continue }
  $h = (Get-FileHash $f -Algorithm SHA256).Hash.ToLower()
  if ($h -ne $p.Sha) { Write-Log "  SHA256 НЕ СОВПАЛ ($h) — НЕ СТАВЛЮ"; continue }
  Write-Log "  SHA256 ок; подпись: $((Get-AuthenticodeSignature $f).Status)"
  if (Test-Path (Join-Path $p.Dir $p.Exe)) { Write-Log "  уже установлен в $($p.Dir) — пропуск"; continue }
  $a = & $p.Args $p.Dir
  Write-Log "  запуск: $($p.File) $($a -join ' ')"
  if ($DryRun) { continue }
  $pr = Start-Process -FilePath $f -ArgumentList $a -Wait -PassThru
  Write-Log "  код выхода: $($pr.ExitCode); exe: $(Test-Path (Join-Path $p.Dir $p.Exe))"
}

Write-Log "[3/3] ярлыки «Пуска» PascalABC.NET → Development"
$sm  = Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs'
$dev = Join-Path $sm 'Development'
foreach ($src in @((Join-Path $sm 'PascalABC.NET'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\PascalABC.NET'))) {
  if (-not (Test-Path $src)) { continue }
  $dst = Join-Path $dev 'PascalABC.NET'
  Write-Log "  $src → $dst"
  if ($DryRun) { continue }
  New-Item -ItemType Directory -Force $dst | Out-Null
  Get-ChildItem $src -Filter *.lnk | ForEach-Object { Move-Item -LiteralPath $_.FullName -Destination (Join-Path $dst $_.Name) -Force }
  if (-not (Get-ChildItem $src -Force)) { [IO.Directory]::Delete($src) }
}
Get-ChildItem $dev -Recurse -Filter *.lnk -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'Lazarus|Pascal' } | ForEach-Object { Write-Log "  ярлык: $($_.FullName.Substring($sm.Length + 1))" }
Write-Log "=== готово"
