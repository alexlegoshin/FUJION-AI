# Шаг 15 (02.10): Wallpaper Engine рисует на GTX 960 — подмена DirectX 11 на DXVK (d3d11.dll + dxgi.dll рядом с wallpaper64.exe) и
# dxvk.conf с фильтром карты. DXVK 3.1.1, архив проверен по SHA256 из API GitHub; DLL перед копированием сверяются с эталонными хешами.
# -DryRun — только показать; -Rollback — удалить три файла (только если они наши) и перезапустить WE. Лог: _outside\logs\15_wallpaper_dxvk.log
param([switch]$DryRun, [switch]$Rollback)
$ErrorActionPreference = 'Stop'
$we   = 'G:\SteamLibrary\steamapps\common\wallpaper_engine'
$src  = 'F:\Documents\Agents_Utilities\Claude Code\_outside\installers\dxvk-3.1.1\dxvk-3.1.1\x64'
$svc  = 'Wallpaper Engine Service'
$log  = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\15_wallpaper_dxvk.log'
$hash = @{ 'd3d11.dll' = '0a203b6255c893430f0a8461c618962df04e62aa41538d5a875b21868317cf9f'; 'dxgi.dll' = 'e3c1178eb7f0dd59f91bcfcc257549e5b9cfdb5e8508719293de7f8704f53160' }
$conf = "# FUJION 02.10: Wallpaper Engine рисует на GTX 960 (TITAN X скрыта от программы).
# Откат: FUJION_wallpaper_gpu960.cmd rollback
dxvk.deviceFilter = GTX 960
"
function Log($m) { Write-Host $m; Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $m) -Encoding UTF8 }
function Hash($p) { (Get-FileHash $p -Algorithm SHA256).Hash.ToLower() }
function Restart-WE {
    Log '[·] останавливаю Wallpaper Engine'
    if (Get-Service $svc -ErrorAction SilentlyContinue) { Stop-Service $svc -Force -ErrorAction SilentlyContinue }
    Get-Process wallpaper64, wallpaper32 -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    [Threading.Thread]::Sleep(3000)
}
function Start-WE {
    Log '[·] запускаю службу Wallpaper Engine (она поднимет обои в твоей сессии)'
    if (Get-Service $svc -ErrorAction SilentlyContinue) { Start-Service $svc }
    [Threading.Thread]::Sleep(8000)
    $p = Get-Process wallpaper64 -ErrorAction SilentlyContinue
    if ($p) { Log "wallpaper64 работает (pid $($p.Id))" } else { Log 'wallpaper64 НЕ поднялся — запусти Wallpaper Engine из Steam; если не стартует — FUJION_wallpaper_gpu960.cmd rollback' }
}
Log "=== шаг 15: Wallpaper Engine на GTX 960 (DryRun=$DryRun, Rollback=$Rollback)"
if (-not (Test-Path $we)) { Log "нет папки $we"; return }

if ($Rollback) {
    Log '[1/3] проверяю, что файлы — наши'
    $mine = foreach ($n in $hash.Keys) { $p = Join-Path $we $n; if ((Test-Path $p) -and (Hash $p) -eq $hash[$n]) { $p } elseif (Test-Path $p) { Log "  $n — НЕ наш файл (хеш другой), не трогаю" } }
    $cf = Join-Path $we 'dxvk.conf'; if (Test-Path $cf) { $mine += $cf }
    if (-not $mine) { Log 'наших файлов нет — откатывать нечего'; return }
    if ($DryRun) { $mine | % { Log "[dry] удалил бы $_" }; return }
    Log '[2/3] останавливаю WE и удаляю файлы'; Restart-WE
    $mine | % { [IO.File]::Delete($_); Log "  удалён $_" }
    Log '[3/3] запуск'; Start-WE; Log 'откат завершён'; return
}

Log '[1/5] проверяю источники по хешам'
foreach ($n in $hash.Keys) { $p = Join-Path $src $n; if (-not (Test-Path $p) -or (Hash $p) -ne $hash[$n]) { Log "  $n — нет или хеш не совпал, ОСТАНАВЛИВАЮСЬ"; return } else { Log "  $n — ок" } }
foreach ($n in 'd3d11.dll', 'dxgi.dll', 'dxvk.conf') { if (Test-Path (Join-Path $we $n)) { Log "  в папке WE уже есть $n — остановка (сначала rollback или проверь руками)"; return } }
if ($DryRun) { Log "[dry] скопировал бы d3d11.dll, dxgi.dll, dxvk.conf в $we и перезапустил службу '$svc'"; return }
Log '[2/5] останавливаю Wallpaper Engine'; Restart-WE
Log '[3/5] копирую d3d11.dll, dxgi.dll'
foreach ($n in $hash.Keys) { Copy-Item (Join-Path $src $n) (Join-Path $we $n) }
Log '[4/5] пишу dxvk.conf'
[IO.File]::WriteAllText((Join-Path $we 'dxvk.conf'), $conf, (New-Object Text.UTF8Encoding($false)))
Log '[5/5] запускаю Wallpaper Engine'; Start-WE
Log 'готово. Проверка: _outside\tools\gpu_where.ps1 -Name wallpaper64'