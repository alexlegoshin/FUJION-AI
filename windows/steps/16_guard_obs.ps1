# Шаг 16 (от админа, 30.09): (а) сторож — тревога LHM только после 45 с молчания; (б) OBS Studio 32.2.2 -> E:\Programs\obs-studio, ярлык в «Пуск\Media».
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$F = 'C:\ProgramData\FUJION'; $SM = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
Add-Log 'сторож: новый guard.ps1 (старый -> guard.ps1.v2), перезапуск задачи'
if (-not $DryRun) {
  Copy-Item "$F\guard.ps1" "$F\guard.ps1.v2" -Force
  Copy-Item 'F:\Documents\Agents_Utilities\Claude Code\_outside\guard\guard.ps1' "$F\guard.ps1" -Force
  Stop-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard'; [Threading.Thread]::Sleep(2000)
  Start-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard'; [Threading.Thread]::Sleep(6000)
  Add-Log ('сторож: ' + (Get-ScheduledTask -TaskPath '\FUJION\' -TaskName 'Guard').State)
  Get-Content "$F\guard.log" -Tail 2 -Encoding UTF8 | ForEach-Object { Add-Log "  $_" }
}
$inst = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\OBS-Studio-32.2.2-Windows-x64-Installer.exe'
$ok = (Get-FileHash $inst).Hash -eq 'C3A0B880ADBE64DC4BCB68F93016916AB5B55AE43FD227115287BF80257D92DC'
Add-Log ("OBS: SHA256 " + $(if ($ok) {'совпал'} else {'НЕ СОВПАЛ — не ставлю'}))
if ($ok -and -not $DryRun) {
  $p = Start-Process $inst -ArgumentList '/S','/D=E:\Programs\obs-studio' -Wait -PassThru; Add-Log "OBS установщик: код $($p.ExitCode)"
  $exe = 'E:\Programs\obs-studio\bin\64bit\obs64.exe'; Add-Log ("OBS: " + $(if (Test-Path $exe) { (Get-Item $exe).VersionInfo.ProductVersion } else { 'НЕ НАЙДЕН' }))
  $d = "$SM\OBS Studio"
  if (Test-Path $d) {
    New-Item -ItemType Directory -Force "$SM\Media" | Out-Null
    $lnk = Get-ChildItem $d -Filter '*.lnk' | Where-Object { $_.Name -notmatch '(?i)uninstall|удал' } | Select-Object -First 1
    if ($lnk) { Move-Item $lnk.FullName "$SM\Media\OBS Studio.lnk" -Force; Add-Log 'ярлык -> Пуск\Media\OBS Studio' }
    $arc = 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '_obs'
    New-Item -ItemType Directory -Force $arc | Out-Null; Move-Item $d $arc -Force; Add-Log "остальное из папки OBS -> $arc"
  }
}
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\16_guard_obs$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))