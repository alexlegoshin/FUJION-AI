# Шаг 9 (от админа). (а) Автозапуск LHM — пересоздать задачу с корректными кавычками (пробел в «Alexey Legoshin»).
# (б) Аварийный сторож: C:\ProgramData\FUJION\guard.ps1, задача \FUJION\Guard — SYSTEM, при старте ПК, без лимита времени,
#     перезапуск при падении. Источник данных — LHM (127.0.0.1:8085), запасной канал GPU — nvidia-smi.
$L = New-Object System.Collections.Generic.List[string]
$user = "$env:COMPUTERNAME\Alexey Legoshin"

# (а) LHM
$lhm = 'C:\Users\Alexey Legoshin\scoop\apps\librehardwaremonitor\current\LibreHardwareMonitor.exe'
& schtasks.exe /delete /tn '\FUJION\LibreHardwareMonitor' /f 2>$null | Out-Null
$a = New-ScheduledTaskAction -Execute $lhm -WorkingDirectory (Split-Path $lhm)
$t = New-ScheduledTaskTrigger -AtLogOn -User $user; $t.Delay = 'PT20S'
$p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskPath '\FUJION\' -TaskName 'LibreHardwareMonitor' -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null
$L.Add("LHM автозапуск: " + (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'LibreHardwareMonitor').Actions.Execute)
if (-not (Get-Process LibreHardwareMonitor -ErrorAction SilentlyContinue)) { Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'LibreHardwareMonitor'; $L.Add('LHM запущен задачей') } else { $L.Add('LHM уже запущен') }

# (б) сторож
$dst = 'C:\ProgramData\FUJION\guard.ps1'
Copy-Item 'F:\Documents\Agents_Utilities\Claude Code\_outside\guard\guard.ps1' $dst -Force
$a2 = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$dst`""
$t2 = New-ScheduledTaskTrigger -AtStartup
$p2 = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$s2 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard' -Action $a2 -Trigger $t2 -Principal $p2 -Settings $s2 -Force | Out-Null
Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard'
[Threading.Thread]::Sleep(12000)
$L.Add("сторож: задача " + (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard').State)
$L.Add('--- guard.log:'); Get-Content 'C:\ProgramData\FUJION\guard.log' -Tail 4 -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { $L.Add("  $_") }
[IO.File]::WriteAllLines('F:\Documents\Agents_Utilities\Claude Code\_outside\logs\9_guard.log', $L, (New-Object Text.UTF8Encoding $true))
