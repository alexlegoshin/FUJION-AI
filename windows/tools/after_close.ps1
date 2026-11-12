# Хвосты переезда 08.11 — запускать, когда Claude и всё остальное ЗАКРЫТО (FUJION_после_закрытия.cmd).
# 1) npm-кэш -> F:\cache\npm (cache_to_f.ps1)  2) FSCh -> F:\Documents\Programming + путь в её conda-окружении
# 3) память Claude по проектам — досинхронизировать  4) Ableton: папка проектов -> F:\Documents\Ableton  5) перезапуск проводника
# Ничего не удаляет, кроме пустой папки F:\Programming. -DryRun — только показать.
param([switch]$DryRun)
$ErrorActionPreference = 'Continue'
$T = 'F:\Documents\Agents_Utilities\Claude Code\_outside'
$log = "$T\logs\after_close.log"
function Log($m) { $l = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $l; Add-Content -LiteralPath $log -Value $l -Encoding UTF8 }
$bk = "$T\backups\move_docs_2026-11-08"
New-Item -ItemType Directory -Force -Path $bk | Out-Null
Log "=== старт, DryRun=$DryRun"

# --- 0. Claude закрыт?
$cl = @(Get-Process claude -EA SilentlyContinue)
if ($cl.Count) {
  Log "Claude ещё запущен ($($cl.Count) процессов). Закрой его (и в трее тоже) и запусти снова."
  if (-not $DryRun) { return }
}

# --- 1. npm-кэш
Log "[1/6] npm-кэш -> F:\cache\npm"
$out = & "$T\tools\cache_to_f.ps1" -DryRun:$DryRun 2>&1
$out | ForEach-Object { Log "  $_" }

# --- 2. FSCh
Log "[2/6] FSCh -> F:\Documents\Programming\FSCh"
$old = 'F:\Programming\FSCh'; $new = 'F:\Documents\Programming\FSCh'
if (Test-Path -LiteralPath $new) { Log "  уже на месте" }
elseif (-not (Test-Path -LiteralPath $old)) { Log "  НЕТ ни там, ни там — проверь вручную" }
elseif ($DryRun) { Log "  [dry] перенос $old -> $new" }
else {
  try { Move-Item -LiteralPath $old -Destination $new -ErrorAction Stop; Log "  перенесена" }
  catch { Log "  НЕ перенесена: $($_.Exception.Message) — что-то ещё держит папку (терминал/проводник/редактор там открыт?)" }
}
$root = $(if (Test-Path -LiteralPath $new) { $new } else { $old })
$enc = [Text.Encoding]::GetEncoding(28591)   # байт в байт — кодировка файла не меняется
Get-ChildItem -LiteralPath "$root\.conda\Lib\site-packages" -Force -EA SilentlyContinue | Where-Object Name -like '__editable__*fsch*' | ForEach-Object {
  $t = [IO.File]::ReadAllText($_.FullName, $enc)
  $n = $t.Replace('F:\\Programming\\', 'F:\\Documents\\Programming\\').Replace('F:\Programming\', 'F:\Documents\Programming\')
  if ($n -ne $t -and $root -eq $new) {
    if (-not $DryRun) { Copy-Item -LiteralPath $_.FullName -Destination "$bk\fsch_$($_.Name)" -Force; [IO.File]::WriteAllText($_.FullName, $n, $enc) }
    Log "  путь в окружении поправлен: $($_.Name)"
  }
}
if ((Test-Path -LiteralPath $new) -and -not $DryRun) {
  $py = "$new\.conda\python.exe"
  $r = & $py -c "import importlib.util as u; s=u.find_spec('fsch'); print(s.origin if s else 'НЕ НАЙДЕН')" 2>&1
  Log "  проверка: fsch -> $r"
}
if ((Test-Path -LiteralPath 'F:\Programming') -and -not @(Get-ChildItem -LiteralPath 'F:\Programming' -Force).Count -and -not $DryRun) {
  [IO.Directory]::Delete('F:\Programming'); Log "  пустая F:\Programming убрана"
}

# --- 3. память Claude: новые файлы старых проектов -> новые ключи (старые папки остаются)
Log "[3/6] память Claude по проектам"
$P = "$HOME\.claude\projects"
Get-ChildItem -LiteralPath $P -Directory | Where-Object Name -like 'F--Programming-*' | ForEach-Object {
  $dst = Join-Path $P ($_.Name -replace '^F--Programming-', 'F--Documents-Programming-')
  if ($DryRun) { Log "  [dry] $($_.Name) -> $(Split-Path $dst -Leaf)"; return }
  & robocopy.exe $_.FullName $dst /E /XO /COPY:DAT /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
  Log "  $($_.Name) -> $(Split-Path $dst -Leaf) (код robocopy $LASTEXITCODE, <8 = ок)"
}

# --- 4. Ableton
Log "[4/6] Ableton: папка проектов"
if (Get-Process 'Ableton*' -EA SilentlyContinue) { Log "  Ableton запущен — пропуск (закрой и запусти скрипт ещё раз)" }
else {
  Get-ChildItem "$env:APPDATA\Ableton\*\Preferences\Library.cfg" -EA SilentlyContinue | ForEach-Object {
    $t = [IO.File]::ReadAllText($_.FullName, $enc)
    $n = $t.Replace('E:/Documents/Ableton', 'F:/Documents/Ableton').Replace('E:\Documents\Ableton', 'F:\Documents\Ableton')
    if ($n -eq $t) { Log "  без изменений: $($_.FullName)"; return }
    if (-not $DryRun) {
      Copy-Item -LiteralPath $_.FullName -Destination ("$bk\ableton_" + $_.Directory.Parent.Name + '_Library.cfg') -Force
      [IO.File]::WriteAllText($_.FullName, $n, $enc)
    }
    Log "  поправлено: $($_.FullName)"
  }
}

# --- 5. проводник — подхватить новые «Документы» и «Рабочий стол» (только если он запущен до переключения 08.11 23:09)
$ex = Get-Process explorer -EA SilentlyContinue | Sort-Object StartTime | Select-Object -First 1
if ($ex -and $ex.StartTime -gt [datetime]'2026-11-08 23:10') { Log "[5/6] проводник уже перезапускался после переезда — не трогаю" }
else {
  Log "[5/6] перезапуск проводника"
  if (-not $DryRun) {
    Stop-Process -Name explorer -Force -EA SilentlyContinue
    [Threading.Thread]::Sleep(3000)
    if (-not (Get-Process explorer -EA SilentlyContinue)) { Start-Process explorer.exe }
  }
}

# --- 6. pdf-viewer Claude: после переноса npm-кэша npx считает свой список пакетов устаревшим и при КАЖДОМ запуске
#        переставляет 105 пакетов (~50 с на HDD) — Claude ждёт 30 с и бросает. Один чистый прогон при закрытом Claude чинит.
Log "[6/6] pdf-viewer: прогрев npx"
$npx = 'F:\cache\npm\_npx\6583fba12287d067\node_modules'
if (Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -match 'server-pdf' }) { Log "  pdf-сервер запущен (Claude открыт?) — пропуск" }
elseif ($DryRun) { Log "  [dry] убрать хвосты npm в $npx, два прогона npx" }
else {
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
  Add-Type -AssemblyName Microsoft.VisualBasic
  Get-ChildItem -LiteralPath $npx -Recurse -Directory -Force -Depth 1 -EA SilentlyContinue | Where-Object { $_.Name -match '^\.[^.].*-[A-Za-z0-9]{8}$' } | ForEach-Object {
    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($_.FullName, 'OnlyErrorDialogs', 'SendToRecycleBin'); Log "  хвост npm -> Корзина: $($_.Name)"
  }
  foreach ($try in 1, 2) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $p = Start-Process cmd.exe -ArgumentList '/c', 'npx -y @modelcontextprotocol/server-pdf --stdio < nul > nul 2>&1' -PassThru -WindowStyle Hidden
    if (-not $p.WaitForExit(180000)) { & taskkill /PID $p.Id /T /F | Out-Null; Log "  прогон $try — завис, снят" ; break }
    $l = (Get-ChildItem "$env:USERPROFILE\scoop\persist\nodejs-lts\cache\_logs\*.log" | Sort-Object LastWriteTime | Select-Object -Last 1).FullName
    $ret = @(Select-String -LiteralPath $l -Pattern 'mark retired').Count
    Log ("  прогон {0}: {1:N1} с, код {2}, переставлено пакетов {3}" -f $try, $sw.Elapsed.TotalSeconds, $p.ExitCode, $ret)
  }
  Log "  норма: второй прогон — 0 пакетов и несколько секунд"
}
Log "=== готово. Документы: $([Environment]::GetFolderPath('MyDocuments')) · Рабочий стол: $([Environment]::GetFolderPath('Desktop'))"
