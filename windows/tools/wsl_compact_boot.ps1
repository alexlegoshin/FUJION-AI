# FUJION: сжатие диска WSL (C:\WSL\Ubuntu-24.04\ext4.vhdx) при каждом старте Windows (09.10, просьба Алексея).
# Задача \FUJION\WSL compact (SYSTEM, при старте). WSL в этот момент не запущена (её поднимают вход в систему и ЦУП) — они ждут флага
# C:\ProgramData\FUJION\wsl_compact.busy. Освобождённое внутри WSL возвращается, только если перед выключением был fstrim (ЦУП делает
# это при закрытии). Журнал C:\ProgramData\FUJION\wsl_compact.log. -DryRun — только проверки, без diskpart.
param([switch]$DryRun)
$vhd  = 'C:\WSL\Ubuntu-24.04\ext4.vhdx'
$flag = 'C:\ProgramData\FUJION\wsl_compact.busy'
$log  = 'C:\ProgramData\FUJION\wsl_compact.log'
function Write-CLog([string]$m) { Add-Content -LiteralPath $log -Value ('{0}  {1}' -f (Get-Date -Format s), $m) -Encoding UTF8 }

if (-not (Test-Path $vhd)) { Write-CLog "нет файла $vhd — пропуск"; exit 0 }
$wsl = @(Get-Process -Name 'vmmem', 'vmmemWSL', 'wslhost', 'wslservice' -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne 'wslservice' })
if ($wsl.Count -gt 0) { Write-CLog ("WSL уже запущена ({0}) — сжатие пропущено" -f (($wsl | ForEach-Object Name) -join ', ')); exit 0 }
$before = (Get-Item $vhd).Length
if ($DryRun) { Write-CLog ("DryRun: сжал бы {0} ({1:N1} ГБ)" -f $vhd, ($before / 1GB)); "DryRun: {0:N1} ГБ, WSL не запущена — сжатие было бы" -f ($before / 1GB); exit 0 }

Set-Content -LiteralPath $flag -Value (Get-Date -Format s) -Encoding UTF8
$t0 = Get-Date
try {
  $ds = Join-Path $env:TEMP 'fujion_compact_boot.txt'
  Set-Content -LiteralPath $ds -Encoding ASCII -Value @("select vdisk file=`"$vhd`"", 'attach vdisk readonly', 'compact vdisk', 'detach vdisk', 'exit')
  $p = Start-Process -FilePath "$env:SystemRoot\System32\diskpart.exe" -ArgumentList '/s', "`"$ds`"" -WindowStyle Hidden -PassThru
  if (-not $p.WaitForExit(30 * 60 * 1000)) {
    $p.Kill()
    Set-Content -LiteralPath $ds -Encoding ASCII -Value @("select vdisk file=`"$vhd`"", 'detach vdisk', 'exit')
    Start-Process -FilePath "$env:SystemRoot\System32\diskpart.exe" -ArgumentList '/s', "`"$ds`"" -WindowStyle Hidden -Wait
    Write-CLog 'ОШИБКА: diskpart дольше 30 мин — прерван, диск отсоединён'
  } else {
    $after = (Get-Item $vhd).Length
    Write-CLog ("сжато за {0:N0} с: {1:N2} -> {2:N2} ГБ (вернул {3:N2} ГБ), код diskpart {4}" -f ((Get-Date) - $t0).TotalSeconds, ($before / 1GB), ($after / 1GB), (($before - $after) / 1GB), $p.ExitCode)
  }
} catch {
  Write-CLog "ОШИБКА: $_"
} finally {
  Remove-Item -LiteralPath $flag -Force -ErrorAction SilentlyContinue
}
