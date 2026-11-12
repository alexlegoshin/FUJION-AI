# Шаг 22 (07.10, от админа): ярлыки «Пуска» на GTX 960 проверяются и чинятся при КАЖДОМ старте машины.
# Обновление Chrome «чинит» свой ярлык (цель снова chrome.exe) — задача \FUJION\GPU960 shortcuts (SYSTEM, при старте +1 мин) возвращает
# цель wscript.exe. Запускает КОПИЮ шага 14 из C:\ProgramData\FUJION (туда без админа не записать — от SYSTEM не исполняется файл с E:).
# -DryRun — только показать. Лог шага: _outside\logs\22_gpu960_autostart.log; журнал задачи — C:\ProgramData\FUJION\gpu960_shortcuts.log
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$src = 'F:\Documents\Agents_Utilities\Claude Code\_outside\steps\14_gpu960_shortcuts.ps1'
$dst = 'C:\ProgramData\FUJION\gpu960_shortcuts.ps1'
$e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($src, [ref]$null, [ref]$e)
if ($e.Count) { Add-Log "СИНТАКСИС шага 14: ошибок $($e.Count) — ничего не делаю" }
elseif ($DryRun) {
    Add-Log "[dry] скопировал бы $src -> $dst"
    Add-Log "[dry] задача \FUJION\GPU960 shortcuts: SYSTEM, при старте с задержкой 1 мин: powershell -File $dst -Startup"
    Add-Log "[dry] и запустил бы её сейчас"
} else {
    Copy-Item $src $dst -Force
    Add-Log "[1/3] шаг 14 скопирован в $dst"
    $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$dst`" -Startup"
    $t = New-ScheduledTaskTrigger -AtStartup; $t.Delay = 'PT1M'
    $p = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GPU960 shortcuts' -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null
    Add-Log "[2/3] задача \FUJION\GPU960 shortcuts зарегистрирована: $((Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GPU960 shortcuts').State)"
    Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GPU960 shortcuts'
    for ($i = 0; $i -lt 30 -and (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'GPU960 shortcuts').State -eq 'Running'; $i++) { [Threading.Thread]::Sleep(1000) }
    $info = Get-ScheduledTaskInfo -TaskPath '\FUJION\' -TaskName 'GPU960 shortcuts'
    Add-Log "[3/3] пробный запуск: код $($info.LastTaskResult)"
    if (Test-Path 'C:\ProgramData\FUJION\gpu960_shortcuts.log') { Get-Content 'C:\ProgramData\FUJION\gpu960_shortcuts.log' -Tail 7 -Encoding UTF8 | ForEach-Object { Add-Log "      $_" } }
}
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\22_gpu960_autostart$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))
