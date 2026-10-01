# Статистика Windows для ЦУП (01.10): память Windows, FX-8320 (загрузка, частота — Windows; сокет — LHM IT8721F, как у сторожа).
# Вызов из WSL: powershell.exe -NoProfile -ExecutionPolicy Bypass -File \\wsl.localhost\Ubuntu-24.04\home\phoenix\fujion\cup\winstat.ps1
[Console]::OutputEncoding = [Text.Encoding]::UTF8   # иначе «°C» уходит в cp866 и ломает разбор в WSL
$o = Get-CimInstance Win32_OperatingSystem
$p = Get-CimInstance Win32_Processor
$r = [ordered]@{ win_free_kb = $o.FreePhysicalMemory; win_total_kb = $o.TotalVisibleMemorySize;
                 cpu_load = ($p | Measure-Object LoadPercentage -Average).Average; cpu_mhz = ($p | Select-Object -First 1).CurrentClockSpeed;
                 cpu_name = ($p | Select-Object -First 1).Name.Trim(); socket_c = $null }
try {
  $j = Invoke-RestMethod -Uri http://127.0.0.1:8085/data.json -TimeoutSec 3
  $chip = $j.Children[0].Children | ForEach-Object { $_.Children } | Where-Object { $_.Text -like 'ITE IT87*' } | Select-Object -First 1
  foreach ($g in $chip.Children) {
    foreach ($s in $g.Children) {
      if ($g.Text -eq 'Temperatures' -and $s.Text -eq 'Temperature #1') { $r.socket_c = $s.Value }
    }
  }
} catch {}
$r | ConvertTo-Json -Compress
