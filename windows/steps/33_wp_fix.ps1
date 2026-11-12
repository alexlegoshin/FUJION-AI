# Шаг 33 (09.11): починка после бандла эмуляторов WP 8.1 GDR1 (шаг 31 ч.2, код 0x80048bc7).
# Бандл переустановил пакеты WP 8.1 SDK и СНЁС junction «Microsoft SDKs\Windows Phone» (шаг 32) — на C: появилась обычная папка
# только с v8.1\Emulation\Images; AppDeploy 8.1 и XDE 8.1 пропали; v7.x/v8.0 целы на E:, но путь на C: их больше не видит.
#  1) содержимое C:-папки → E:\Programs\From C\…\Windows Phone, ссылка обратно
#  2) repair (msiexec /fa) четырёх пакетов WP 8.1 SDK из _outside\installers\WindowsPhone\wp81_msi (те же, что в образе Update 1)
#  3) проверка по факту. Бандл MobileTools_EmulatorWP81GDR1.exe больше НЕ запускать. -DryRun — только план.
param([switch]$DryRun, [switch]$Install)   # -Install: msiexec /i вместо /fa (repair вернул 1605 — пакеты бандл удалил)
$ErrorActionPreference = 'Continue'
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\30_w10m\33_wp_fix.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
function Get-TreeStat($p) { $n = 0; [int64]$b = 0; $st = New-Object System.Collections.Stack; $st.Push((Get-Item -LiteralPath $p -Force))
  while ($st.Count) { $i = $st.Pop(); if (-not $i.PSIsContainer) { $n++; $b += $i.Length; continue }
    foreach ($c in (Get-ChildItem -LiteralPath $i.FullName -Force -EA SilentlyContinue)) { if (-not ($c.Attributes -band [IO.FileAttributes]::ReparsePoint)) { $st.Push($c) } } }
  [pscustomobject]@{ n = $n; b = $b } }
$C = 'C:\Program Files (x86)\Microsoft SDKs\Windows Phone'; $E = 'E:\Programs\From C\Program Files (x86)\Microsoft SDKs\Windows Phone'
$M = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\WindowsPhone\wp81_msi'
Log "=== шаг 33, DryRun=$DryRun"

Log "[1/3] Windows Phone: C: → E: и ссылка"
$it = Get-Item -LiteralPath $C -Force -EA SilentlyContinue
if ($it -and $it.LinkType -eq 'Junction') { Log "  уже ссылка -> $($it.Target)" }
elseif ($it) {
  $s = Get-TreeStat $C; $e0 = Get-TreeStat $E
  Log ("  на C: {0} файлов {1:N2} ГБ; на E: сейчас {2} файлов" -f $s.n, ($s.b / 1GB), $e0.n)
  foreach ($sub in Get-ChildItem -LiteralPath $C -Force) { if (Test-Path -LiteralPath (Join-Path $E $sub.Name)) { Log "  ВНИМАНИЕ: $($sub.Name) есть и на C:, и на E: — robocopy сольёт (новые файлы с C: победят)" } }
  if (-not $DryRun) {
    & robocopy.exe $C $E /E /MOVE /COPYALL /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null; $rc = $LASTEXITCODE
    $left = if (Test-Path -LiteralPath $C) { @(Get-ChildItem -LiteralPath $C -Recurse -File -Force -EA SilentlyContinue).Count } else { 0 }
    $e1 = Get-TreeStat $E
    if ($rc -ge 8 -or $left) { Log "  НЕ ВЫШЛО (robocopy $rc, осталось на C: $left) — стоп, ссылку не ставлю"; exit 1 }
    Log ("  перенесено (robocopy {0}); на E: стало {1} файлов (+{2})" -f $rc, $e1.n, ($e1.n - $e0.n))
    if (Test-Path -LiteralPath $C) { [IO.Directory]::Delete($C, $true) }
    & cmd.exe /d /c "mklink /J `"$C`" `"$E`"" | Out-Null
    $j = Get-Item -LiteralPath $C -Force; Log "  ссылка: $($j.LinkType) -> $($j.Target)"
  }
}

Log "[2/3] repair пакетов WP 8.1 SDK"
foreach ($pkg in 'WindowsPhoneSdk-Desktop.msi', 'WindowsPhoneSdk-Desktop-x64.msi', 'WindowsPhoneSdk-x86.msi', 'WindowsPhoneSdk-ARM.msi') {
  $mode = $(if ($Install) { '/i' } else { '/fa' }); $a = "$mode `"$M\$pkg`" /qb /norestart /l*v `"F:\Documents\Agents_Utilities\Claude Code\_outside\logs\30_w10m\33_repair_$pkg.log`""
  Log "  > msiexec $a"
  if (-not $DryRun) { $proc = Start-Process msiexec.exe -ArgumentList $a -Wait -PassThru; Log "  код $($proc.ExitCode) ($pkg)" }
}

Log "[3/3] проверка"
foreach ($p in "$C\v8.1\Tools\AppDeploy\AppDeploy.exe", "$C\v8.1\Tools\AppDeploy\AppDeployCmd.exe", "$C\v8.0\Tools\XAP Deployment\XapDeploy.exe",
               "$C\v7.1\Tools\XAP Deployment\XapDeploy.exe", 'C:\Program Files (x86)\Microsoft XDE\8.1\XDE.exe', 'C:\Program Files (x86)\Microsoft XDE\8.0\XDE.exe',
               'E:\Programs\Windows Kits\10\bin\10.0.19041.0\x86\WinAppDeployCmd.exe') { Log ("  {0,-5} {1}" -f (Test-Path -LiteralPath $p), $p) }
$img = Get-ChildItem -LiteralPath $C -Recurse -Include *.vhd -Force -EA SilentlyContinue
Log ("  образы эмуляторов: {0} шт., {1:N2} ГБ" -f $img.Count, (($img | Measure-Object Length -Sum).Sum / 1GB))
Log ("  IpOverUsbSvc: {0}; C: свободно {1:N1} ГБ" -f (Get-Service IpOverUsbSvc -EA SilentlyContinue).Status, ((Get-PSDrive C).Free / 1GB))
Log "=== готово"
