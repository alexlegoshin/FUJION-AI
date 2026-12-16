# ЦУП FUJION — сеанс (01.10 вечер, Алексей): ярлык на рабочем столе -> FUJION_CUP.vbs (без окон) -> этот скрипт.
# 1) стек в WSL без окна (start.sh: диск моделей, llama-swap, Диспетчер, мост, пульт, держатель fujion-holder)
# 2) пульт — окно-приложение Chrome на весь экран, ОТДЕЛЬНЫЙ профиль (E:\Programs\FUJION\cup-chrome): так видно, когда закрыт именно ЦУП
# 3) окно ЦУП закрыто -> wsl --shutdown: WSL, модели, агенты — всё выключается, Windows возвращается чистой
# Повторный запуск при открытом ЦУП — просто показать окно. Журнал — _outside\logs\cup_session.log
$ErrorActionPreference = 'Continue'
$ProfileDir = 'E:\Programs\FUJION\cup-chrome'
$Log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\cup_session.log'
function Write-Log([string]$m) { Add-Content -Path $Log -Value ('{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $m) -Encoding UTF8 }
function Get-CupChrome { @(Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.CommandLine -like '*cup-chrome*' }) }
# 08.10: стадии для заставки загрузки (tools\splash\FujionSplash.exe, её запускает FUJION_CUP.vbs первой); «__close__» — убрать заставку.
# Тот же файл пишет и start.sh в WSL (/mnt/c/Users/Public/fujion-cup/stage.txt)
$StageDir = 'C:\Users\Public\fujion-cup'
New-Item -ItemType Directory -Force -Path $StageDir | Out-Null
function Set-Stage([string]$s) { try { [IO.File]::WriteAllText("$StageDir\stage.txt", $s, (New-Object Text.UTF8Encoding $false)) } catch { } }

$open = Get-CupChrome
if ($open.Count -gt 0) {
  Set-Stage '__close__'
  $main = $open | Where-Object { $_.CommandLine -notlike '*--type=*' } | Select-Object -First 1
  if ($main) { [void](New-Object -ComObject WScript.Shell).AppActivate([int]$main.ProcessId) }
  Write-Log 'ЦУП уже открыт — показал окно'; exit 0
}
# 09.10 (Алексей: сжимать диск WSL при каждом запуске системы): задача \FUJION\WSL compact сжимает ext4.vhdx при старте Windows;
# WSL, запущенная посреди сжатия, не поднимется (файл диска занят) — ждём, пока флаг не уйдёт (флаг старше 40 мин — брошенный)
$Flag = 'C:\ProgramData\FUJION\wsl_compact.busy'
function Test-Compacting { (Test-Path $Flag) -and ((Get-Date) - (Get-Item $Flag).LastWriteTime).TotalMinutes -lt 40 }
if (Test-Compacting) {
  Write-Log 'жду конца сжатия диска WSL'; $tc = Get-Date
  while (Test-Compacting) { Set-Stage 'сжатие диска WSL после включения ПК — подожди'; [Threading.Thread]::Sleep(1000) }
  Write-Log ("сжатие кончилось, ждал {0:N0} с" -f ((Get-Date) - $tc).TotalSeconds)
}
Write-Log 'старт стека'
Set-Stage 'запуск WSL (Ubuntu 24.04)'
Start-Process -FilePath "$env:SystemRoot\System32\wsl.exe" -WindowStyle Hidden `
  -ArgumentList '-d', 'Ubuntu-24.04', '-u', 'phoenix', '--', 'bash', '-lc', '"bash ~/fujion/cup/start.sh > /tmp/cup_stack.log 2>&1"'
$ok = $false
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt 120) {
  & curl.exe -s -o NUL -m 2 http://localhost:7000/
  if ($LASTEXITCODE -eq 0) { $ok = $true; break }
  [Threading.Thread]::Sleep(500)
}
Write-Log ('пульт ' + $(if ($ok) { 'отвечает' } else { 'НЕ ответил за 2 мин — открываю всё равно' }))
Set-Stage $(if ($ok) { 'пульт готов — открываю окно ЦУП' } else { 'пульт не ответил за 2 мин — открываю окно ЦУП всё равно' })
$chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
if (-not (Test-Path $chrome)) { $chrome = "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe" }
New-Item -ItemType Directory -Force -Path $ProfileDir | Out-Null
$chromeArgs = @('--app=http://localhost:7000', "--user-data-dir=$ProfileDir", '--start-maximized', '--no-first-run', '--no-default-browser-check')
$gpuLauncher = 'C:\ProgramData\FUJION\gpu960.ps1'
if (Test-Path -LiteralPath $gpuLauncher -PathType Leaf) {
    & $gpuLauncher $chrome @chromeArgs
} else {
    Start-Process -FilePath $chrome -ArgumentList (($chromeArgs | ForEach-Object { '"{0}"' -f $_ }) -join ' ')
}
# заставка уходит, когда окно ЦУП уже на экране (не раньше 10 с ожидания)
for ($i = 0; $i -lt 40; $i++) {
  if (Get-Process -Name chrome -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -and $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -like '*ЦУП*' }) { break }
  [Threading.Thread]::Sleep(250)
}
[Threading.Thread]::Sleep(700)
Set-Stage '__close__'
[Threading.Thread]::Sleep(4000)
# ждём, пока закроют окно ЦУП (все процессы этого профиля Chrome)
while ((Get-CupChrome).Count -gt 0) { [Threading.Thread]::Sleep(2000) }
Write-Log 'ЦУП закрыт -> fstrim, wsl --shutdown'
# 09.10: освобождённое внутри WSL помечается свободным только fstrim — без него сжатие диска при старте Windows вернуть нечего
$tr = (& "$env:SystemRoot\System32\wsl.exe" -d Ubuntu-24.04 -u root -- fstrim -v / 2>&1) -join ' ' -replace "`0", ''
Write-Log "fstrim: $tr"
& "$env:SystemRoot\System32\wsl.exe" --shutdown
Write-Log 'WSL выключена'
# 07.10: фоновые задачи агентов (мост job_start: локальные серверы и т.п.) — процессы WINDOWS, wsl --shutdown их не трогает
# (uvicorn агента TutorScope пережил закрытие ЦУП). Гасим деревом: cmd.exe /c C:\Users\Public\fujion-bridge\job_*.cmd и всё под ним
foreach ($p in @(Get-CimInstance Win32_Process -Filter "Name='cmd.exe' or Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'fujion-bridge\\job_' })) {
  $kids = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.ProcessId)" | ForEach-Object { $_.Name }) -join ', '
  & "$env:SystemRoot\System32\taskkill.exe" /PID $p.ProcessId /T /F | Out-Null
  Write-Log ("задача агента остановлена: PID {0} ({1}) {2}" -f $p.ProcessId, $kids, ($p.CommandLine -replace '.*fujion-bridge\\', ''))
}
