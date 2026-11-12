# Шаг 23 (09.10, от админа; просьба Алексея — сжимать диск WSL при каждом запуске системы).
# Задача \FUJION\WSL compact (SYSTEM, при старте Windows, без задержки): C:\ProgramData\FUJION\wsl_compact_boot.ps1 — diskpart compact
# для C:\WSL\Ubuntu-24.04\ext4.vhdx, пока WSL не запущена; флаг wsl_compact.busy — его ждут вход в систему (mount_models.ps1, тоже
# обновляется здесь) и ЦУП. Если WSL уже работает — пропуск. -DryRun — только показать. Лог шага: _outside\logs\23_wsl_compact_boot.log
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$T = 'F:\Documents\Agents_Utilities\Claude Code\_outside\tools'
$pairs = @(@("$T\wsl_compact_boot.ps1", 'C:\ProgramData\FUJION\wsl_compact_boot.ps1'), @("$T\mount_models.ps1", 'C:\ProgramData\FUJION\mount_models.ps1'))
$bad = 0
foreach ($pp in $pairs) { $e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($pp[0], [ref]$null, [ref]$e); if ($e.Count) { $bad++; Add-Log "СИНТАКСИС $($pp[0]): ошибок $($e.Count)" } }
if ($bad) { Add-Log 'ничего не делаю' }
elseif ($DryRun) {
    foreach ($pp in $pairs) { Add-Log "[dry] скопировал бы $($pp[0]) -> $($pp[1])" }
    Add-Log '[dry] прежний mount_models.ps1 -> mount_models.ps1.before-09.10'
    Add-Log '[dry] задача \FUJION\WSL compact: SYSTEM, при старте, предел 45 мин: powershell -File C:\ProgramData\FUJION\wsl_compact_boot.ps1'
    Add-Log '[dry] пробный запуск (WSL сейчас работает — задача должна записать «пропущено»)'
} else {
    $old = 'C:\ProgramData\FUJION\mount_models.ps1'
    if ((Test-Path $old) -and -not (Test-Path "$old.before-09.10")) { Copy-Item $old "$old.before-09.10"; Add-Log "[1/4] копия прежнего: $old.before-09.10" }
    foreach ($pp in $pairs) { Copy-Item $pp[0] $pp[1] -Force; Add-Log "[2/4] скопировано: $($pp[1])" }
    $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\ProgramData\FUJION\wsl_compact_boot.ps1"'
    $t = New-ScheduledTaskTrigger -AtStartup
    $p = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 45) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskPath '\FUJION\' -TaskName 'WSL compact' -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null
    Add-Log "[3/4] задача \FUJION\WSL compact: $((Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'WSL compact').State)"
    Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'WSL compact'
    for ($i = 0; $i -lt 30 -and (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'WSL compact').State -eq 'Running'; $i++) { [Threading.Thread]::Sleep(1000) }
    Add-Log "[4/4] пробный запуск: код $((Get-ScheduledTaskInfo -TaskPath '\FUJION\' -TaskName 'WSL compact').LastTaskResult)"
    if (Test-Path 'C:\ProgramData\FUJION\wsl_compact.log') { Get-Content 'C:\ProgramData\FUJION\wsl_compact.log' -Tail 3 -Encoding UTF8 | ForEach-Object { Add-Log "      $_" } }
}
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\23_wsl_compact_boot$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))
