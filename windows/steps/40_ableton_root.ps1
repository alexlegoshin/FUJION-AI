# Шаг 40 (09.11): Ableton Live 11 Suite в корне «Пуска» не виден — перенесённого ярлыка нет в shell:AppsFolder (индекс «Пуска»).
# Пересоздаём ярлык с нуля в общем корне (ALL\Programs), старый — в бэкап. Затем перезапуск StartMenuExperienceHost.
param([switch]$DryRun)
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\40_ableton_root.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
$old = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Ableton Live 11 Suite.lnk'
$new = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Ableton Live 11 Suite.lnk'
$exe = 'E:\Programs\Ableton\Live 11 Suite\Program\Ableton Live 11 Suite.exe'
Log "=== шаг 40, DryRun=$DryRun; exe есть: $(Test-Path -LiteralPath $exe)"
$sh = New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $old) { $o = $sh.CreateShortcut($old); Log "  старый: $($o.TargetPath) [wd $($o.WorkingDirectory)] [icon $($o.IconLocation)]" }
if ($DryRun) { Log "  [dry] создал бы $new, старый — в бэкап"; exit 0 }
if (Test-Path -LiteralPath $old) { Move-Item -LiteralPath $old -Destination 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\Ableton Live 11 Suite.lnk.before-40' -Force }
$l = $sh.CreateShortcut($new); $l.TargetPath = $exe; $l.WorkingDirectory = Split-Path $exe; $l.IconLocation = "$exe,0"; $l.Save()
Log "  создан: $new"
Get-Process StartMenuExperienceHost -EA SilentlyContinue | Stop-Process -Force; [Threading.Thread]::Sleep(5000)
$hit = @((New-Object -ComObject Shell.Application).NameSpace('shell:AppsFolder').Items() | Where-Object { $_.Name -match 'Ableton Live' } | ForEach-Object Name)
Log "  в индексе «Пуска»: $(if ($hit) { $hit -join ', ' } else { 'пока нет (может появиться через минуту)' })"
Log "=== готово"
