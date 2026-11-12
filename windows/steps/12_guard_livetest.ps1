# Шаг 12 (от админа). Синтетический живой тест сторожа: подставные датчики (сокет 82 °C, не остывает),
# действия НАСТОЯЩИЕ, от SYSTEM, как в бою:
#   ступень 1 — закрыть подставной стресс-тест (heavyload.exe = копия ping), флаг → служба WSL гасит подставной llama-server, окно msg;
#   ступень 2 — shutdown /s /t 90 → скрипт проверяет, что выключение назначено, и сразу отменяет (shutdown /a).
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$F = 'C:\ProgramData\FUJION'; $TD = $(if ($DryRun) { "$env:TEMP\fujion_test" } else { "$F\test" })
$distro = 'Ubuntu-24.04'
New-Item -ItemType Directory -Force $TD | Out-Null

# сценарий: 2 строки нормы, потом сокет 82 °C без остывания (HWiNFO-формат, колонка «ЦП [°C]»)
$lines = [IO.File]::ReadAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\guard\tests\1_norma.csv', [Text.Encoding]::UTF8)
$hdr = $lines[0]; $idx = [array]::IndexOf(($hdr -replace '^\uFEFF','' -split ','), '"ЦП [°C]"')
$row = $lines[1] -split ','
$out = New-Object System.Collections.Generic.List[string]; $out.Add($hdr)
foreach ($v in @(55,55) + @(82) * 16) { $r = $row.Clone(); $r[$idx] = "$v"; $out.Add($r -join ',') }
$csv = "$TD\live_socket82.csv"
[IO.File]::WriteAllLines($csv, $out, (New-Object Text.UTF8Encoding $true))
Add-Log "сценарий: $csv (колонка сокета $idx, 2×55 + 16×82 °C, шаг 1.5 с)"

if ($DryRun) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File 'F:\Documents\Agents_Utilities\Claude Code\_outside\guard\guard.ps1' -Replay $csv -ReplayDelayMs 0 -LogPath "$TD\dryrun.log" | ForEach-Object { Add-Log "  $_" }
  [IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\12_guard_livetest_dryrun.log', $L, (New-Object Text.UTF8Encoding $true)); return
}

# подставной стресс-тест
Copy-Item "$env:SystemRoot\System32\PING.EXE" "$TD\heavyload.exe" -Force
$hl = Start-Process "$TD\heavyload.exe" -ArgumentList '-t','127.0.0.1' -WindowStyle Hidden -PassThru
Add-Log "подставной стресс-тест heavyload.exe: PID $($hl.Id)"

# подставная нейросеть в WSL + служба relief
Start-Process wsl.exe -ArgumentList '-d',$distro,'-u','phoenix','--','bash','-c','"exec -a llama-server sleep 600"' -WindowStyle Hidden
[Threading.Thread]::Sleep(4000)
$pre = & wsl.exe -d $distro -u root -- bash -c 'for i in 1 2 3 4 5 6 7 8 9 10; do systemctl is-active -q fujion-relief && break; sleep 1; done; echo relief: $(systemctl is-active fujion-relief); pgrep -fa ^llama-server || echo нейросеть: нет'
$pre | ForEach-Object { Add-Log "WSL до: $_" }

# тест от SYSTEM
$tl = "$F\guard_test.log"
$arg = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$F\guard.ps1`" -Replay `"$csv`" -Live -ReplayDelayMs 1500 -ShutdownDelaySec 90 -LogPath `"$tl`" -IncidentDir `"$TD\incidents`" -ArchiveDir `"$TD\logs`""
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg
$p = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GuardLiveTest' -Action $a -Principal $p -Force | Out-Null
$mark = (Get-Date).AddSeconds(-1)
Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GuardLiveTest'
Add-Log 'тест запущен от SYSTEM, жду до 60 с ...'
$abort = $null
try {
  for ($i = 0; $i -lt 60; $i++) {
    [Threading.Thread]::Sleep(1000)
    if ((Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GuardLiveTest').State -ne 'Running') { break }
  }
} finally {
  [Threading.Thread]::Sleep(1500)
  & shutdown.exe /a 2>$null; $abort = $LASTEXITCODE
}
Add-Log ("ВЫКЛЮЧЕНИЕ: " + $(if ($abort -eq 0) { 'было назначено сторожем и ОТМЕНЕНО (shutdown /a = 0) — OK' } elseif ($abort -eq 1116) { 'НЕ было назначено (1116) — ПРОВАЛ' } else { "код shutdown /a = $abort" }))
Unregister-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GuardLiveTest' -Confirm:$false

# проверки
Add-Log ("стресс-тест: " + $(if (Get-Process -Id $hl.Id -ErrorAction SilentlyContinue) { 'ЖИВ — ПРОВАЛ'; Stop-Process -Id $hl.Id -Force } else { 'закрыт сторожем — OK' }))
$fl = Get-Item "$F\guard_relief.flag" -ErrorAction SilentlyContinue
Add-Log ("флаг WSL: " + $(if ($fl -and $fl.LastWriteTime -gt $mark) { 'записан — OK: ' + (Get-Content $fl.FullName -Encoding UTF8) } else { 'НЕ записан — ПРОВАЛ' }))
[Threading.Thread]::Sleep(3000)
$post = & wsl.exe -d $distro -u root -- bash -c 'tail -3 /var/log/fujion-relief.log; pgrep -fa ^llama-server && echo нейросеть ЖИВА — ПРОВАЛ || echo нейросеть погашена — OK'
$post | ForEach-Object { Add-Log "WSL после: $_" }
Add-Log ('архив сбоев теста: ' + ((Get-ChildItem "$TD\incidents" -ErrorAction SilentlyContinue | ForEach-Object { $_.Name + ' [' + ((Get-ChildItem $_.FullName | ForEach-Object Name) -join ', ') + ']' }) -join '; '))
Add-Log '--- журнал теста (от SYSTEM):'
Get-Content $tl -Encoding UTF8 -ErrorAction SilentlyContinue | Select-Object -Last 12 | ForEach-Object { Add-Log "  $_" }
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\12_guard_livetest.log', $L, (New-Object Text.UTF8Encoding $true))
