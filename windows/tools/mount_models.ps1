# FUJION: подключить D:\WSL\models.vhdx в WSL как /mnt/wsl/models (задача \FUJION\Mount models, повышенные права, без UAC).
$v = 'D:\WSL\models.vhdx'; $log = 'C:\ProgramData\FUJION\mount_models.log'
function Write-MLog([string]$m) { Add-Content -LiteralPath $log -Value ('{0}  {1}' -f (Get-Date -Format s), $m) -Encoding UTF8 }
# 09.10: при старте Windows задача \FUJION\WSL compact сжимает ext4.vhdx — WSL до конца сжатия не запускать (диск занят).
# Флаг старше 40 мин — брошенный (сбой задачи), не ждём
$flag = 'C:\ProgramData\FUJION\wsl_compact.busy'
$t0 = Get-Date
while ((Test-Path $flag) -and ((Get-Date) - (Get-Item $flag).LastWriteTime).TotalMinutes -lt 40) { [Threading.Thread]::Sleep(5000) }
if (((Get-Date) - $t0).TotalSeconds -gt 5) { Write-MLog ("ждал сжатия диска WSL {0:N0} с" -f ((Get-Date) - $t0).TotalSeconds) }
& wsl.exe -d Ubuntu-24.04 -u root -- mountpoint -q /mnt/wsl/models
if ($LASTEXITCODE -eq 0) { Write-MLog 'уже подключён'; exit 0 }
$out = (& wsl.exe --mount --vhd $v --name models 2>&1) -join ' ' -replace "`0",''
& wsl.exe -d Ubuntu-24.04 -u root -- mountpoint -q /mnt/wsl/models
$ok = ($LASTEXITCODE -eq 0)
Write-MLog ("подключение: " + $(if ($ok) { 'OK' } else { "ОШИБКА: $out" }))
if ($ok) { exit 0 } else { exit 1 }