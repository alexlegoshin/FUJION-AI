# Шаг 32 (09.11, Алексей: «C: верни 49.4, насколько возможно»). Запуск: _outside\FUJION_c_offload.cmd (админ).
# Переносит с C: на E:\Programs\From C то, что поставили SDK/Build Tools 08–09.11, на старом месте — junction (пути не меняются).
# robocopy /MOVE = перенос на другой диск (не удаление). Частичный перенос (занятые файлы) → всё возвращается обратно, ссылка не ставится.
# -DryRun — только размеры и план.
param([switch]$DryRun)
$ErrorActionPreference = 'Continue'
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\32_c_offload.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
function Get-TreeStat($p) { $n = 0; [int64]$b = 0; $st = New-Object System.Collections.Stack; $st.Push((Get-Item -LiteralPath $p -Force))
  while ($st.Count) { $i = $st.Pop(); if (-not $i.PSIsContainer) { $n++; $b += $i.Length; continue }
    foreach ($c in (Get-ChildItem -LiteralPath $i.FullName -Force -EA SilentlyContinue)) { if (-not ($c.Attributes -band [IO.FileAttributes]::ReparsePoint)) { $st.Push($c) } } }
  [pscustomobject]@{ n = $n; b = $b } }
$Root = 'E:\Programs\From C'
$items = @(
  'C:\Program Files (x86)\Microsoft SDKs\UWPNuGetPackages',
  'C:\Program Files (x86)\Microsoft SDKs\Windows Phone',
  'C:\Program Files (x86)\Microsoft SDKs\NuGetPackages',
  'C:\Program Files (x86)\Microsoft SDKs\Windows Kits',
  'C:\ProgramData\Package Cache\{3299B00B-69F1-4DAE-8D0B-F9ED5279DB19}v11.0.0.0',
  'C:\ProgramData\Package Cache\{7515082B-0B97-331C-9725-9D42EF0DE501}v11.0.50727'
)
$freeBefore = (Get-PSDrive C).Free / 1GB
Log ("=== шаг 32, DryRun={0}, C: свободно {1:N1} ГБ" -f $DryRun, $freeBefore)
$svc = Get-Service IpOverUsbSvc -EA SilentlyContinue
if (-not $DryRun -and $svc -and $svc.Status -eq 'Running') { Stop-Service IpOverUsbSvc -Force; Log "  IpOverUsbSvc остановлена на время переноса" }
foreach ($src in $items) {
  $it = Get-Item -LiteralPath $src -Force -EA SilentlyContinue
  if (-not $it) { Log "нет: $src"; continue }
  if ($it.LinkType -eq 'Junction') { Log "уже ссылка: $src -> $($it.Target)"; continue }
  $dst = Join-Path $Root ($src -replace '^C:\\', '')
  $s = Get-TreeStat $src
  Log ("{0}  ({1:N0} файлов, {2:N2} ГБ) -> {3}" -f $src, $s.n, ($s.b / 1GB), $dst)
  if ($DryRun) { continue }
  & robocopy.exe $src $dst /E /MOVE /COPYALL /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null; $rc = $LASTEXITCODE
  $left = if (Test-Path -LiteralPath $src) { @(Get-ChildItem -LiteralPath $src -Recurse -File -Force -EA SilentlyContinue).Count } else { 0 }
  $d = Get-TreeStat $dst
  if ($rc -ge 8 -or $left -gt 0 -or $d.n -ne $s.n -or $d.b -ne $s.b) {
    Log ("  НЕ ВЫШЛО (robocopy {0}, осталось на C: {1}, на E: {2}/{3}) — возвращаю обратно" -f $rc, $left, $d.n, $s.n)
    & robocopy.exe $dst $src /E /MOVE /COPYALL /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null
    Log ("  возвращено (robocopy {0}); ссылка не ставилась" -f $LASTEXITCODE); continue
  }
  if (Test-Path -LiteralPath $src) { [IO.Directory]::Delete($src, $true) }   # остались только пустые папки
  & cmd.exe /d /c "mklink /J `"$src`" `"$dst`"" | Out-Null
  $j = Get-Item -LiteralPath $src -Force
  Log ("  ок: ссылка {0} -> {1}" -f $j.LinkType, $j.Target)
}
if (-not $DryRun -and $svc -and $svc.Status -eq 'Running') { Start-Service IpOverUsbSvc; Log "  IpOverUsbSvc запущена" }
Log ("=== готово. C: свободно {0:N1} ГБ (было {1:N1})" -f ((Get-PSDrive C).Free / 1GB), $freeBefore)
Log ("  проверка: AppDeploy 8.1 = {0}; WinAppDeployCmd = {1}" -f (Test-Path 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone\v8.1\Tools\AppDeploy\AppDeploy.exe'), (Test-Path 'E:\Programs\Windows Kits\10\bin\10.0.19041.0\x86\WinAppDeployCmd.exe'))
