# Переезд «Документов» и «Рабочего стола» на F:, проекты из F:\Programming — в F:\Documents\Programming (08.11, решение Алексея)
# Старое не удаляется: перемещается в «E:\Documents Backup 2026-11-08» / «E:\Desktop Backup 2026-11-08».
# На E:\Documents остаются Claude Code, Agents, Monster — до переделки ЦУП/агентов под новое рабочее место.
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\move_docs_to_f.log'
function Log($m) { $l = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Output $l; Add-Content -LiteralPath $log -Value $l -Encoding UTF8 }

$Keep  = 'Claude Code', 'Agents', 'Monster'
$Bk    = 'E:\Documents Backup 2026-11-08'
$BkD   = 'E:\Desktop Backup 2026-11-08'
$BkCfg = 'F:\Documents\Agents_Utilities\Claude Code\_outside\backups\move_docs_2026-11-08'
$Proj  = "$HOME\.claude\projects"

function Get-TreeStat($p) {   # файлы и байты, без захода в reparse points
  $n = 0; [int64]$b = 0; $st = New-Object System.Collections.Stack; $st.Push((Get-Item -LiteralPath $p -Force))
  while ($st.Count) {
    $i = $st.Pop()
    if (-not $i.PSIsContainer) { $n++; $b += $i.Length; continue }
    foreach ($c in (Get-ChildItem -LiteralPath $i.FullName -Force -EA SilentlyContinue)) {
      if ($c.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
      $st.Push($c)
    }
  }
  [pscustomobject]@{ n = $n; b = $b }
}

# байтовая замена ASCII-строк, кодировка файла сохраняется как есть
function Edit-Paths($file, $pairs) {
  if (-not (Test-Path -LiteralPath $file)) { Log "  нет файла: $file"; return }
  $enc = [Text.Encoding]::GetEncoding(28591)
  $t = [IO.File]::ReadAllText($file, $enc); $o = $t
  foreach ($p in $pairs) { $t = $t.Replace($p[0], $p[1]) }
  if ($t -eq $o) { Log "  без изменений: $file"; return }
  Log "  правка: $file"
  if (-not $DryRun) {
    $rel = ($file -replace '^[A-Za-z]:\\', '') -replace '[\\/:]', '__'
    Copy-Item -LiteralPath $file -Destination (Join-Path $BkCfg $rel)
    [IO.File]::WriteAllText($file, $t, $enc)
  }
}

Log "=== старт, DryRun=$DryRun"

# --- 0. проверки
foreach ($p in 'F:\Documents', 'F:\Desktop', $Bk, $BkD) { if (Test-Path -LiteralPath $p) { throw "уже существует: $p" } }
$docItems  = @(Get-ChildItem -LiteralPath 'E:\Documents' -Force | Where-Object { $Keep -notcontains $_.Name })
$deskItems = @(Get-ChildItem -LiteralPath 'E:\Desktop' -Force)
$progItems = @(Get-ChildItem -LiteralPath 'F:\Programming' -Force)
foreach ($i in $progItems) { if (Test-Path -LiteralPath "E:\Documents\Programming\$($i.Name)") { throw "конфликт имён в Programming: $($i.Name)" } }
$rp = @(Get-ChildItem -LiteralPath 'E:\Documents', 'E:\Desktop' -Recurse -Force -Attributes ReparsePoint -EA SilentlyContinue | Where-Object { $_.FullName -notmatch '^E:\\Documents\\(Claude Code|Agents|Monster)(\\|$)' })
if ($rp.Count) { $rp | ForEach-Object { Log "  ссылка (robocopy /XJ пропустит): $($_.FullName)" } }
Log ("Документы -> F:\Documents: " + (($docItems | ForEach-Object Name) -join ' | '))
Log ("Остаются на E:\Documents: " + ($Keep -join ', '))
Log ("Рабочий стол -> F:\Desktop: " + (($deskItems | ForEach-Object Name) -join ' | '))
Log ("F:\Programming -> F:\Documents\Programming: " + (($progItems | ForEach-Object Name) -join ' | '))
$src = @{}; foreach ($i in $docItems + $deskItems) { $src[$i.FullName] = Get-TreeStat $i.FullName }
$tot = ($src.Values | Measure-Object b -Sum).Sum
Log ("к копированию: {0:N0} файлов, {1:N2} ГБ" -f ($src.Values | Measure-Object n -Sum).Sum, ($tot / 1GB))

if ($DryRun) {
  foreach ($d in (Get-ChildItem -LiteralPath $Proj -Directory | Where-Object Name -like 'F--Programming-*')) { Log ("  память Claude: {0} -> {1}" -f $d.Name, ($d.Name -replace '^F--Programming-', 'F--Documents-Programming-')) }
}

# --- 1. копия
if (-not $DryRun) {
  New-Item -ItemType Directory -Force -Path $BkCfg | Out-Null
  Log "[1/6] копирую E:\Documents -> F:\Documents"
  $x = $Keep | ForEach-Object { "E:\Documents\$_" }
  & robocopy.exe 'E:\Documents' 'F:\Documents' /E /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /XD @x | Out-Null
  if ($LASTEXITCODE -ge 8) { throw "robocopy Documents код $LASTEXITCODE" }
  Log "[1/6] копирую E:\Desktop -> F:\Desktop"
  & robocopy.exe 'E:\Desktop' 'F:\Desktop' /E /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH | Out-Null
  if ($LASTEXITCODE -ge 8) { throw "robocopy Desktop код $LASTEXITCODE" }
  & attrib.exe +R 'F:\Documents'; & attrib.exe +R 'F:\Desktop'   # иначе desktop.ini (имя «Документы», значок) не действует

  # --- 2. сверка
  Log "[2/6] сверка"
  foreach ($k in $src.Keys) {
    $dst = $k -replace '^E:\\Documents', 'F:\Documents' -replace '^E:\\Desktop', 'F:\Desktop'
    $d = Get-TreeStat $dst
    if ($d.n -ne $src[$k].n -or $d.b -ne $src[$k].b) { throw ("НЕ СОШЛОСЬ: {0} — было {1}/{2}, стало {3}/{4}. Ничего не переключено, оригиналы на месте." -f $k, $src[$k].n, $src[$k].b, $d.n, $d.b) }
  }
  Log "  всё сошлось"

  # --- 3. переключение папок Windows
  Log "[3/6] переключаю «Документы» и «Рабочий стол»"
  Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class FujionKF { [DllImport("shell32.dll", CharSet = CharSet.Unicode)] public static extern int SHSetKnownFolderPath(ref Guid id, uint flags, IntPtr token, string path); }
'@
  foreach ($kf in @(@('FDD39AD0-238F-46AF-ADB4-6C85480369C7', 'F:\Documents'), @('B4BFCC3A-DB2C-424C-B029-7FE99A87C641', 'F:\Desktop'))) {
    $g = [Guid]$kf[0]; $hr = [FujionKF]::SHSetKnownFolderPath([ref]$g, 0, [IntPtr]::Zero, $kf[1]); Log ("  SHSetKnownFolderPath {0} -> {1}: 0x{2:X8}" -f $kf[0], $kf[1], $hr)
  }
  # реестр — проверить и добить, что API не поменял
  $usf = 'HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
  foreach ($v in @(@('Personal', 'F:\Documents'), @('{F42EE2D3-909F-4907-8871-4C22FC0BF756}', 'F:\Documents'), @('Desktop', 'F:\Desktop'))) {
    $cur = (Get-ItemProperty "Registry::$usf").($v[0])
    if ($cur -ne $v[1]) { & reg.exe add $usf /v $v[0] /t REG_EXPAND_SZ /d $v[1] /f | Out-Null; Log "  реестр $($v[0]): $cur -> $($v[1])" } else { Log "  реестр $($v[0]) = $cur" }
  }

  # --- 4. оригиналы — в бэкап (перемещение внутри E:, мгновенно)
  Log "[4/6] оригиналы -> $Bk, $BkD"
  New-Item -ItemType Directory -Path $Bk, $BkD | Out-Null
  foreach ($i in $docItems)  { try { Move-Item -LiteralPath $i.FullName -Destination $Bk -Force } catch { Log "  НЕ перемещён (занят?): $($i.FullName) — $($_.Exception.Message)" } }
  foreach ($i in $deskItems) { try { Move-Item -LiteralPath $i.FullName -Destination $BkD -Force } catch { Log "  НЕ перемещён (занят?): $($i.FullName) — $($_.Exception.Message)" } }

  # --- 5. проекты F:\Programming -> F:\Documents\Programming (тот же диск, мгновенно)
  Log "[5/6] F:\Programming -> F:\Documents\Programming"
  foreach ($i in $progItems) { try { Move-Item -LiteralPath $i.FullName -Destination 'F:\Documents\Programming' } catch { Log "  НЕ перемещён (занят?): $($i.FullName) — $($_.Exception.Message)" } }
  if (-not @(Get-ChildItem -LiteralPath 'F:\Programming' -Force).Count) { [IO.Directory]::Delete('F:\Programming'); Log "  пустая F:\Programming убрана" }
}

# --- 6. пути в файлах + память Claude
Log "[6/6] пути в файлах"
$P = 'F:\Documents\Programming'
$fP = @(@('F:\\Programming\\', 'F:\\Documents\\Programming\\'), @('F:\Programming\', 'F:\Documents\Programming\'), @('F:/Programming/', 'F:/Documents/Programming/'),
        @('E:\Documents\Programming', 'F:\Documents\Programming'), @('E:/Documents/Programming', 'F:/Documents/Programming'))
$root = $(if ($DryRun) { 'F:\Programming' } else { $P })
$eRoot = $(if ($DryRun) { 'E:\Documents\Programming' } else { $P })
$fsEd = @(Get-ChildItem -LiteralPath "$root\FSCh\.conda\Lib\site-packages" -Force -EA SilentlyContinue | Where-Object Name -like '__editable__*fsch*' | ForEach-Object FullName)
foreach ($f in $fsEd + @("$root\TheHunterClasicOfflineMod\thc_launch.cmd", "$root\TheHunterClasicOfflineMod\tools\backup_game.ps1", "$root\Article_MIPT_VNIIFTRI\analysis\cloud_center.py",
                         "$eRoot\fujion-ai-subtrees.ps1", "$eRoot\fujion-ai-stage.py", "$eRoot\fujion-ai-staging\docs\machine\machine-notes.md", "$eRoot\FUJION-AI\docs\machine\machine-notes.md")) { Edit-Paths $f $fP }
# Ableton (Library.cfg ProjectPath = E:/Documents/Ableton) — НЕ отсюда: запись в %APPDATA% из песочницы Claude уходит в LocalCache. Меняет Алексей в Ableton → Preferences.
if (-not $DryRun) {
  foreach ($d in (Get-ChildItem -LiteralPath $Proj -Directory | Where-Object Name -like 'F--Programming-*')) {
    $n = Join-Path $Proj ($d.Name -replace '^F--Programming-', 'F--Documents-Programming-')
    if (-not (Test-Path -LiteralPath $n)) { Copy-Item -LiteralPath $d.FullName -Destination $n -Recurse; Log "  память Claude: $($d.Name) -> $(Split-Path $n -Leaf) (копия)" }
  }
}
Log "=== готово. Документы: $([Environment]::GetFolderPath('MyDocuments')) · Рабочий стол: $([Environment]::GetFolderPath('Desktop'))"
