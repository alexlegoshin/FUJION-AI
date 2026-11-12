# Полный скан машины (только чтение), 08.11
$ErrorActionPreference = 'SilentlyContinue'
function H($t) { "`n===== $t" }
H 'Система'
$os = Get-CimInstance Win32_OperatingSystem
"Windows {0} (сборка {1}), аптайм {2:%d}д {2:hh}ч {2:mm}м, последняя загрузка {3:dd.MM HH:mm}" -f $os.Caption, $os.BuildNumber, ((Get-Date) - $os.LastBootUpTime), $os.LastBootUpTime
"RAM занято {0:N1} из {1:N1} ГБ; коммит {2:N1} из {3:N1} ГБ" -f (($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) / 1MB), ($os.TotalVisibleMemorySize / 1MB), (($os.TotalVirtualMemorySize - $os.FreeVirtualMemory) / 1MB), ($os.TotalVirtualMemorySize / 1MB)
"CPU загрузка: {0} %" -f [math]::Round((Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average)
"процессов {0}, служб запущено {1}" -f @(Get-Process).Count, @(Get-Service | Where-Object Status -eq Running).Count
Get-CimInstance Win32_PageFileUsage | ForEach-Object { "подкачка {0}: выделено {1} МБ, занято {2} МБ, пик {3} МБ" -f $_.Name, $_.AllocatedBaseSize, $_.CurrentUsage, $_.PeakUsage }
H 'Топ памяти'
Get-Process | Group-Object ProcessName | ForEach-Object { [pscustomobject]@{ n = $_.Name; mb = [math]::Round(($_.Group | Measure-Object WorkingSet64 -Sum).Sum / 1MB) } } | Sort-Object mb -Descending | Select-Object -First 10 | ForEach-Object { "{0,-24} {1,6} МБ" -f $_.n, $_.mb }
H 'Температуры и питание (LHM)'
try { $j = Invoke-RestMethod http://127.0.0.1:8085/data.json -TimeoutSec 5; "LHM отвечает"; Get-Content C:\ProgramData\FUJION\guard.log -Tail 1 -Encoding UTF8 } catch { "LHM НЕ отвечает" }
& 'C:\Windows\System32\nvidia-smi.exe' --query-gpu=name,temperature.gpu,memory.used,memory.total,utilization.gpu,power.draw --format=csv,noheader
H 'Диски: место и SMART'
Get-PSDrive -PSProvider FileSystem | Where-Object Used | ForEach-Object { "{0}: свободно {1,7:N1} из {2,7:N1} ГБ ({3:P0} занято)" -f $_.Name, ($_.Free / 1GB), (($_.Used + $_.Free) / 1GB), ($_.Used / ($_.Used + $_.Free)) }
Get-PhysicalDisk | ForEach-Object { "{0,-34} {1,-6} {2,-8} {3}" -f $_.FriendlyName, $_.MediaType, $_.HealthStatus, $_.OperationalStatus }
Get-Content C:\ProgramData\FUJION\diskwatch.log -Tail 2 -Encoding UTF8
H 'Журнал Windows: критичное и ошибки за 7 дней (System + Application), топ источников'
$since = (Get-Date).AddDays(-7)
foreach ($log in 'System', 'Application') {
  $ev = Get-WinEvent -FilterHashtable @{ LogName = $log; Level = 1, 2; StartTime = $since } -MaxEvents 3000
  "--- $log : всего $(@($ev).Count)"
  $ev | Group-Object ProviderName, Id | Sort-Object Count -Descending | Select-Object -First 8 | ForEach-Object { $e = $_.Group[0]; "  {0,4}× {1} [{2}] {3}" -f $_.Count, $e.ProviderName, $e.Id, (($e.Message -split "`n")[0]).Trim().Substring(0, [Math]::Min(110, (($e.Message -split "`n")[0]).Trim().Length)) }
}
"--- внезапные выключения/синие экраны (Kernel-Power 41, BugCheck 1001, EventLog 6008) за 30 дней:"
Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 41, 6008, 1001; StartTime = (Get-Date).AddDays(-30) } -MaxEvents 50 | ForEach-Object { "  {0:dd.MM HH:mm} {1} [{2}]" -f $_.TimeCreated, $_.ProviderName, $_.Id }
"--- падения приложений (Application Error 1000) за 7 дней, топ:"
Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Id = 1000; StartTime = $since } -MaxEvents 500 | ForEach-Object { ($_.Properties[0].Value) } | Group-Object | Sort-Object Count -Descending | Select-Object -First 8 | ForEach-Object { "  {0,3}× {1}" -f $_.Count, $_.Name }
H 'Защитник'
$m = Get-MpComputerStatus
if ($m) { "реальное время: {0}, базы от {1:dd.MM}, последняя быстрая проверка {2:dd.MM}, полная {3}" -f $m.RealTimeProtectionEnabled, $m.AntivirusSignatureLastUpdated, $m.QuickScanEndTime, $(if ($m.FullScanEndTime) { $m.FullScanEndTime.ToString('dd.MM') } else { 'не было' }) }
Get-MpThreatDetection | Sort-Object InitialDetectionTime -Descending | Select-Object -First 5 | ForEach-Object { "  угроза {0:dd.MM HH:mm}: {1}" -f $_.InitialDetectionTime, ($_.Resources -join '; ').Substring(0, [Math]::Min(120, ($_.Resources -join '; ').Length)) }
H 'Обновления Windows'
$hf = Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 3
$hf | ForEach-Object { "  {0} {1:dd.MM.yyyy}" -f $_.HotFixID, $_.InstalledOn }
H 'Автозагрузка (Run, Startup)'
foreach ($k in 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Run', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run') {
  $p = Get-ItemProperty $k; if ($p) { $p.PSObject.Properties | Where-Object { $_.Name -notmatch '^PS' } | ForEach-Object { "  [{0}] {1}" -f ($k -replace 'HKEY_.*?\\|Microsoft\\Windows\\CurrentVersion\\', ''), $_.Name } }
}
foreach ($d in "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup", "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\StartUp") { Get-ChildItem $d -File | ForEach-Object { "  [Startup] $($_.Name)" } }
H 'Задачи планировщика (не Microsoft, видимые без админа)'
Get-ScheduledTask | Where-Object { $_.TaskPath -notmatch '^\\Microsoft\\' } | ForEach-Object { $i = $_ | Get-ScheduledTaskInfo; "  {0}{1,-34} {2,-8} последний {3:dd.MM HH:mm} код {4}" -f $_.TaskPath, $_.TaskName, $_.State, $i.LastRunTime, $i.LastTaskResult }
H 'Службы не от Microsoft (автостарт/запущенные)'
Get-CimInstance Win32_Service | Where-Object { $_.PathName -and $_.PathName -notmatch '\\Windows\\(system32|SysWOW64)\\svchost|\\Windows\\' -and ($_.StartMode -eq 'Auto' -or $_.State -eq 'Running') } | Sort-Object Name | ForEach-Object { "  {0,-34} {1,-8} {2,-7} {3}" -f $_.Name, $_.State, $_.StartMode, ($_.PathName -replace '"', '').Substring(0, [Math]::Min(80, ($_.PathName -replace '"', '').Length)) }
