# Шаг 21 (от админа, 02.10): сторож v2.1 — nvidia-smi с таймаутом, «LHM не отвечает» считается от начала серии неудачных опросов, простой цикла пишется в журнал.
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$F = 'C:\ProgramData\FUJION'
$src = 'F:\Documents\Agents_Utilities\Claude Code\_outside\guard\guard.ps1'
$e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($src, [ref]$null, [ref]$e)
if ($e.Count) { Add-Log "СИНТАКСИС: ошибок $($e.Count) - не ставлю"; }
else {
  Add-Log 'сторож: новый guard.ps1 (старый -> guard.ps1.v2.0), перезапуск задачи'
  if (-not $DryRun) {
    Copy-Item "$F\guard.ps1" "$F\guard.ps1.v2.0" -Force
    Copy-Item $src "$F\guard.ps1" -Force
    Stop-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard'; [Threading.Thread]::Sleep(2000)
    Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard'; [Threading.Thread]::Sleep(8000)
    Add-Log ('сторож: ' + (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard').State)
    Get-Content "$F\guard.log" -Tail 3 -Encoding UTF8 | ForEach-Object { Add-Log "  $_" }
  }
}
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\21_guard_v21$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))
