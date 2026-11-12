# Шаг 11 (от админа). Сторож v2:
# (а) новый guard.ps1 (флаг для WSL на ступени 1, пульс раз в минуту, подписи GPU, режим -Live для теста);
# (б) LHM — копия в C:\ProgramData\FUJION\lhm (пишут только админы) и задача от SYSTEM при старте ПК (без входа в систему);
# (в) «Пуск»: ярлык LHM → веб-страница 127.0.0.1:8085 (второй экземпляр LHM = второй читатель чипа = мусор).
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$F   = 'C:\ProgramData\FUJION'
$src = 'C:\Users\Alexey Legoshin\scoop\apps\librehardwaremonitor\current'
$lhm = "$F\lhm"
$SM  = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Hardware'
$ARC = 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '_lhm'

# (а) guard.ps1 — старый в архив рядом
$new = 'F:\Documents\Agents_Utilities\Claude Code\_outside\guard\guard.ps1'
Add-Log "guard.ps1: $F\guard.ps1 -> guard.ps1.v1 (архив), новый из _outside\guard"
if (-not $DryRun) {
  if (-not (Test-Path "$F\guard.ps1.v1")) { Copy-Item "$F\guard.ps1" "$F\guard.ps1.v1" }
  Copy-Item $new "$F\guard.ps1" -Force
}

# (б) LHM от SYSTEM
Add-Log "LHM: копия $src -> $lhm"
if (-not $DryRun) { & robocopy.exe $src $lhm /E /NFL /NDL /NJH /NJS /NP | Out-Null }
$exe = "$lhm\LibreHardwareMonitor.exe"
$running = @(Get-Process LibreHardwareMonitor -ErrorAction SilentlyContinue)
Add-Log ("LHM: остановить экземпляры пользователя: " + (($running | ForEach-Object { "$($_.Id)/сессия $($_.SessionId)" }) -join ', '))
if (-not $DryRun) {
  $running | Stop-Process -Force -ErrorAction SilentlyContinue
  & schtasks.exe /delete /tn '\FUJION\LibreHardwareMonitor' /f 2>$null | Out-Null
  $a = New-ScheduledTaskAction -Execute $exe -WorkingDirectory $lhm
  $t = New-ScheduledTaskTrigger -AtStartup
  $p = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
  $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -StartWhenAvailable
  Register-ScheduledTask -TaskPath '\FUJION\' -TaskName 'LibreHardwareMonitor' -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null
  Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'LibreHardwareMonitor'
  $ok = $false
  for ($i = 0; $i -lt 30 -and -not $ok; $i++) {
    [Threading.Thread]::Sleep(1000)
    try { $j = Invoke-RestMethod http://127.0.0.1:8085/data.json -TimeoutSec 2; $ok = ($j | ConvertTo-Json -Depth 30 -Compress) -match '/lpc/it8721f/0/temperature/0' } catch {}
  }
  $pr = Get-Process LibreHardwareMonitor -ErrorAction SilentlyContinue | Select-Object -First 1
  Add-Log ("LHM от SYSTEM: " + $(if ($ok) { "ОК, веб отвечает, сокет виден (процесс $($pr.Id), сессия $($pr.SessionId))" } else { 'ОШИБКА — веб не ответил за 30 с' }))
}

# (в) «Пуск»
$lnk = "$SM\Libre Hardware Monitor.lnk"
Add-Log "Пуск: $lnk -> архив, вместо него «Libre Hardware Monitor (web).url»"
if (-not $DryRun) {
  if (Test-Path -LiteralPath $lnk) { New-Item -ItemType Directory -Force $ARC | Out-Null; Move-Item -LiteralPath $lnk -Destination $ARC -Force }
  $url = "[InternetShortcut]`r`nURL=http://127.0.0.1:8085/`r`nIconFile=$exe`r`nIconIndex=0`r`n"
  [IO.File]::WriteAllText("$SM\Libre Hardware Monitor (web).url", $url, [Text.Encoding]::ASCII)
}

# (г) перезапуск сторожа
Add-Log 'Guard: перезапуск задачи'
if (-not $DryRun) {
  Stop-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard'
  [Threading.Thread]::Sleep(2000)
  Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard'
  [Threading.Thread]::Sleep(8000)
  Add-Log ('Guard: ' + (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard').State)
  Get-Content "$F\guard.log" -Tail 3 -Encoding UTF8 | ForEach-Object { Add-Log "  $_" }
}
New-Item -ItemType Directory -Force 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs' | Out-Null
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\11_guard_upgrade$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))
