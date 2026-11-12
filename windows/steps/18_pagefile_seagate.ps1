# Шаг 18 (от админа, 30.09): подкачка -> G: (Seagate), размер — по выбору системы; на C: подкачки нет (решение Алексея: не изнашивать SSD).
# Дамп при синем экране — отдельный файл 6 ГБ на C:, только для дампа ядра (в подкачке не участвует).
# Применится после перезагрузки. Старый C:\pagefile.sys Windows уберёт сама.
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Add-Log([string]$m) { $L.Add($m); Write-Host "   $m" }
$cs = Get-CimInstance Win32_ComputerSystem
Add-Log ("сейчас: автоуправление={0}; файлы: {1}" -f $cs.AutomaticManagedPagefile, ((Get-CimInstance Win32_PageFileSetting | % { "$($_.Name) $($_.InitialSize)-$($_.MaximumSize) МБ" }) -join '; '))
Add-Log 'будет: автоуправление выкл; G:\pagefile.sys — по выбору системы (0/0); на C: — нет'
if (-not $DryRun) {
  if ($cs.AutomaticManagedPagefile) { Set-CimInstance -InputObject $cs -Property @{ AutomaticManagedPagefile = $false } }
  Get-CimInstance Win32_PageFileSetting | Remove-CimInstance
  New-CimInstance -ClassName Win32_PageFileSetting -Property @{ Name = 'G:\pagefile.sys'; InitialSize = [uint32]0; MaximumSize = [uint32]0 } | Out-Null
  Add-Log ("стало: " + ((Get-CimInstance Win32_PageFileSetting | % { "$($_.Name) $($_.InitialSize)-$($_.MaximumSize) (0-0 = по выбору системы)" }) -join '; '))
}
# дамп при синем экране: отдельный файл на C: (никогда не используется для подкачки), дамп ядра, 6 ГБ фиксированно
$cc = 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl'
$o = Get-ItemProperty $cc
Add-Log ("дамп сейчас: тип {0} (7=автоматический, 2=ядро, 1=полный, 3=мини), DedicatedDumpFile={1}" -f $o.CrashDumpEnabled, $o.DedicatedDumpFile)
Add-Log 'дамп будет: ядро (2), C:\dedicateddumpfile.sys, 6144 МБ, DumpFile=%SystemRoot%\MEMORY.DMP'
if (-not $DryRun) {
  Set-ItemProperty $cc -Name CrashDumpEnabled -Value 2 -Type DWord
  Set-ItemProperty $cc -Name DedicatedDumpFile -Value 'C:\dedicateddumpfile.sys' -Type String
  Set-ItemProperty $cc -Name DumpFileSize -Value 6144 -Type DWord
  $n = Get-ItemProperty $cc; Add-Log ("дамп стал: тип {0}, {1}, {2} МБ" -f $n.CrashDumpEnabled, $n.DedicatedDumpFile, $n.DumpFileSize)
}
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\18_pagefile_seagate$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))