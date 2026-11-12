# Шаг 14 (от админа). Тест окна тревоги SMART: эталон Seagate a5 1880 -> 1870, запуск \FUJION\Disk health watch
# (ждём ТРЕВОГУ + окно), второй запуск (ждём тишину, эталон вернулся к 1880). Копия эталона — в test\.
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$F = 'C:\ProgramData\FUJION'; $st = "$F\diskwatch_state.json"; $sn = 'ZDE7205E'
function Invoke-Watch() {
  Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Disk health watch'
  [Threading.Thread]::Sleep(2000)
  for ($i = 0; $i -lt 90 -and (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Disk health watch').State -eq 'Running'; $i++) { [Threading.Thread]::Sleep(1000) }
  [Threading.Thread]::Sleep(1000)
}
$j = Get-Content $st -Raw -Encoding UTF8 | ConvertFrom-Json
Add-Log "эталон Seagate a5 сейчас: $($j.$sn.a5) -> ставлю 1870"
if ($DryRun) { [IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\14_smart_alarm_test_dryrun.log', $L, (New-Object Text.UTF8Encoding $true)); return }
New-Item -ItemType Directory -Force "$F\test" | Out-Null
Copy-Item $st "$F\test\diskwatch_state.before_test.json" -Force
$j.$sn.a5 = 1870
$j | ConvertTo-Json -Depth 4 | Set-Content $st -Encoding UTF8
$n0 = (Get-Content "$F\diskwatch.log" -Encoding UTF8).Count
Add-Log 'запуск 1 (ждём тревогу и окно) ...'
Invoke-Watch
Get-Content "$F\diskwatch.log" -Encoding UTF8 | Select-Object -Skip $n0 | ForEach-Object { Add-Log "  лог: $_" }
Add-Log ('окно: ' + $(if (Test-Path "$F\diskwatch_pending.txt") { 'НЕ доставлено (pending остался) — ПРОВАЛ' } else { 'msg доставлен (pending очищен) — OK' }))
$n1 = (Get-Content "$F\diskwatch.log" -Encoding UTF8).Count
Add-Log 'запуск 2 (ждём тишину) ...'
Invoke-Watch
Get-Content "$F\diskwatch.log" -Encoding UTF8 | Select-Object -Skip $n1 | ForEach-Object { Add-Log "  лог: $_" }
$a5 = (Get-Content $st -Raw -Encoding UTF8 | ConvertFrom-Json).$sn.a5
Add-Log ("эталон Seagate a5 после: $a5 " + $(if ($a5 -eq 1880) { '— вернулся, OK' } else { '— НЕ 1880, проверить' }))
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\14_smart_alarm_test.log', $L, (New-Object Text.UTF8Encoding $true))