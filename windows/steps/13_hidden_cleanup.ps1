# Шаг 13 (от админа). Автоочистка Downloads без мелькания консоли: задача запускает .ps1 через wscript + run_hidden.vbs.
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$F = 'C:\ProgramData\FUJION'; $v = "$F\run_hidden.vbs"
$act = "//B //Nologo `"$v`" `"$F\downloads_cleanup.ps1`" -Days 14"
Add-Log "run_hidden.vbs -> $v"
Add-Log "задача \FUJION\Downloads cleanup: wscript.exe $act"
if (-not $DryRun) {
  Copy-Item 'F:\Documents\Agents_Utilities\Claude Code\_outside\tools\run_hidden.vbs' $v -Force
  $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument $act
  Set-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Downloads cleanup' -Action $a | Out-Null
  $t = Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Downloads cleanup'
  Add-Log ("теперь: " + $t.Actions.Execute + ' ' + $t.Actions.Arguments + ' | от ' + $t.Principal.UserId)
  Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Downloads cleanup'
  for ($i = 0; $i -lt 60 -and (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Downloads cleanup').State -eq 'Running'; $i++) { [Threading.Thread]::Sleep(1000) }
  [Threading.Thread]::Sleep(1000)
  $i = Get-ScheduledTaskInfo -TaskPath '\FUJION\' -TaskName 'Downloads cleanup'
  Add-Log ("пробный запуск: {0}, код {1}" -f $i.LastRunTime, $i.LastTaskResult)
  Get-Content 'C:\Users\Alexey Legoshin\AppData\Local\FUJION\downloads_cleanup.log' -Tail 2 -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Add-Log "  лог: $_" }
}
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\13_hidden_cleanup$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))