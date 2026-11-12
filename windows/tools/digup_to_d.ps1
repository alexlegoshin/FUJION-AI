# DigUp: индекс → D:\DigUp\index, на старом месте junction (09.11, Алексей: «индексы на D, модель оставь на C»).
# Запускать ВНЕ песочницы Claude (explorer → digup_to_d.cmd), без админа. DigUp закрыт (трей → Выход) — скрипт ждёт до 5 мин.
# Частичный перенос → возврат обратно, ссылка не ставится. -DryRun — только план.
param([switch]$DryRun)
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\digup_to_d.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
function Get-TreeStat($p) { $n = 0; [int64]$b = 0; $st = New-Object System.Collections.Stack; $st.Push((Get-Item -LiteralPath $p -Force))
  while ($st.Count) { $i = $st.Pop(); if (-not $i.PSIsContainer) { $n++; $b += $i.Length; continue }
    foreach ($c in (Get-ChildItem -LiteralPath $i.FullName -Force -EA SilentlyContinue)) { if (-not ($c.Attributes -band [IO.FileAttributes]::ReparsePoint)) { $st.Push($c) } } }
  [pscustomobject]@{ n = $n; b = $b } }
$s = "$env:LOCALAPPDATA\DigUp\index"; $d = 'D:\DigUp\index'
Log "=== старт, DryRun=$DryRun, LOCALAPPDATA=$env:LOCALAPPDATA"
$it = Get-Item -LiteralPath $s -Force -EA SilentlyContinue
if (-not $it) { Log "нет: $s"; exit 1 }
if ($it.LinkType -eq 'Junction') { Log "уже ссылка: $s -> $($it.Target)"; exit 0 }
if (-not $DryRun) {
  $t0 = Get-Date
  while (Get-Process DigUp, digup -EA SilentlyContinue) {
    if (((Get-Date) - $t0).TotalMinutes -gt 5) { Log "DigUp так и не закрыли — ничего не делаю"; exit 1 }
    Write-Host "Жду, пока DigUp закроется (трей → Выход)…"; [Threading.Thread]::Sleep(3000)
  }
}
$st = Get-TreeStat $s
Log ("{0} ({1} файлов, {2:N0} МБ) -> {3}" -f $s, $st.n, ($st.b / 1MB), $d)
if ($DryRun) { exit 0 }
& robocopy.exe $s $d /E /MOVE /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null; $rc = $LASTEXITCODE
$left = if (Test-Path -LiteralPath $s) { @(Get-ChildItem -LiteralPath $s -Recurse -File -Force -EA SilentlyContinue).Count } else { 0 }
$dd = Get-TreeStat $d
if ($rc -ge 8 -or $left -gt 0 -or $dd.n -ne $st.n -or $dd.b -ne $st.b) {
  Log ("НЕ ВЫШЛО (robocopy {0}, осталось {1}) — возвращаю" -f $rc, $left)
  & robocopy.exe $d $s /E /MOVE /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null; exit 2
}
if (Test-Path -LiteralPath $s) { [IO.Directory]::Delete($s, $true) }
& cmd.exe /d /c "mklink /J `"$s`" `"$d`"" | Out-Null
$j = Get-Item -LiteralPath $s -Force
Log ("ок: {0} -> {1}. Запусти DigUp из «Пуска» — продолжит индексацию с того же места." -f $j.LinkType, $j.Target)
