# Шаг 35 (09.11, Алексей: «папок много стало», «Games вернуть в Steam», «Blender и т.п. продублировать в каталоги», «Лазаруса в Пуске нет»).
# Запуск: _outside\FUJION_startmenu_tidy.cmd (админ). Ничего не удаляет: убранное → _startmenu_backup\tidy_<время>\removed.
# Перед правкой — полная копия обоих корней «Пуска». Win10 «Пуск» не показывает вложенные папки — всё кладём на один уровень.
param([switch]$DryRun)
$ErrorActionPreference = 'Continue'
$P = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$U = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu\Programs'
$T = Get-Date -Format yyyy-MM-dd_HHmm
$B = "F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\tidy_$T"
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\35_startmenu_tidy.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
function Ensure($d) { if (-not $DryRun -and -not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force $d | Out-Null } }
function Put($src, $dstDir, $newName, [switch]$Copy) {   # переместить/скопировать ярлык (с переименованием)
  if (-not (Test-Path -LiteralPath $src)) { Log "  нет: $src"; return }
  $n = if ($newName) { $newName + [IO.Path]::GetExtension($src) } else { Split-Path $src -Leaf }
  $dst = Join-Path $dstDir $n
  Log ("  {0}: {1} -> {2}" -f $(if ($Copy) { 'копия' } else { 'перенос' }), ($src -replace [regex]::Escape($P), 'ALL' -replace [regex]::Escape($U), 'USER'), ($dst -replace [regex]::Escape($P), 'ALL' -replace [regex]::Escape($U), 'USER'))
  if ($DryRun) { return }
  Ensure $dstDir
  if ($Copy) { Copy-Item -LiteralPath $src -Destination $dst -Force } else { Move-Item -LiteralPath $src -Destination $dst -Force }
}
function Retire($path) {   # убрать в бэкап (папку или ярлык), с сохранением пути
  if (-not (Test-Path -LiteralPath $path)) { return }
  $rel = if ($path.StartsWith($P)) { 'ALL' + $path.Substring($P.Length) } else { 'USER' + $path.Substring($U.Length) }
  Log "  в бэкап: $rel"
  if ($DryRun) { return }
  $dst = Join-Path "$B\removed" $rel; Ensure (Split-Path $dst)
  Move-Item -LiteralPath $path -Destination $dst -Force
}

Log "=== шаг 35, DryRun=$DryRun"
if (-not $DryRun) {
  & robocopy.exe $P "$B\full\ALL" /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null
  & robocopy.exe $U "$B\full\USER" /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null
  Log "  полная копия «Пуска»: $B\full"
}

Log "[1/6] Games → Steam (+ копии не-игр в каталоги)"
foreach ($n in 'Blender', 'OCCT', 'Wallpaper Engine') {
  $dst = @{ 'Blender' = 'Graphics & 3D'; 'OCCT' = 'Hardware'; 'Wallpaper Engine' = 'Utilities' }[$n]
  Put "$P\Games\$n.url" "$P\$dst" -Copy
}
Put "$P\Games\SolidFace Pro 2015 Demo.url" "$P\Graphics & 3D"
if (Test-Path -LiteralPath "$P\Games") { Get-ChildItem -LiteralPath "$P\Games" -File -Force | Where-Object Name -ne 'desktop.ini' | ForEach-Object { Put $_.FullName "$P\Steam" } }
Retire "$P\Games"

Log "[2/6] новая папка Windows Phone"
$WP = "$P\Windows Phone"
Put "$P\Windows Phone SDK 8.0\Application Deployment.lnk" $WP 'WP Application Deployment 8.0'
Put "$P\Windows Phone SDK 8.1\Windows Phone Application Deployment 8.1.lnk" $WP 'WP Application Deployment 8.1'
Put "$P\Windows Phone SDK 8.1\Windows Phone Developer Power Tools 8.1.lnk" $WP 'WP Developer Power Tools 8.1'
Put "$P\Windows Phone SDK 8.1\Windows Phone Developer Registration 8.1.lnk" $WP 'WP Developer Registration 8.1'
Put "$P\Windows Phone SDK 8.0\VS Express for Windows Phone.lnk" $WP 'VS 2012 Express for Windows Phone'
Put "$P\Microsoft Visual Studio 2012\Blend for Visual Studio 2012.lnk" $WP
Log "  ярлык: WP Emulator 8.1 (1080p 6 inch) -> _outside\FUJION_wp_emulator.cmd"
if (-not $DryRun) {
  Ensure $WP; $sh = (New-Object -ComObject WScript.Shell).CreateShortcut("$WP\WP Emulator 8.1 (1080p 6 inch).lnk")
  $sh.TargetPath = 'F:\Documents\Agents_Utilities\Claude Code\_outside\FUJION_wp_emulator.cmd'; $sh.WorkingDirectory = 'F:\Documents\Agents_Utilities\Claude Code\_outside'
  $sh.IconLocation = 'C:\Program Files (x86)\Microsoft XDE\8.1\XDE.exe,0'; $sh.Description = 'Эмулятор Windows Phone 8.1, внутренняя сеть (шаг 34)'; $sh.Save()
}
foreach ($f in 'Windows Phone SDK 8.0', 'Windows Phone SDK 8.1', 'Microsoft Visual Studio 2012', 'Microsoft Visual Studio 2012 Express', 'Microsoft Expression', 'Microsoft Silverlight', 'Microsoft Silverlight 4 SDK') { Retire "$P\$f" }

Log "[3/6] Development — без вложенных папок"
$D = "$P\Development"
Put "$D\Lazarus\Lazarus.lnk" $D
Put "$D\PascalABC.NET\PascalABC.NET.lnk" $D
Retire "$D\Lazarus"; Retire "$D\PascalABC.NET"
Put "$P\Visual Studio 2019\Visual Studio Tools\Developer Command Prompt for VS 2019.lnk" $D
Put "$P\Visual Studio 2019\Visual Studio Tools\Developer PowerShell for VS 2019.lnk" $D
Retire "$P\Visual Studio 2019"
Put "$P\Visual Studio Installer.lnk" $D
Put "$P\Windows Kits\Debugging Tools for Windows (X64)\WinDbg (X64).lnk" $D
Put "$P\Windows Kits\Windows Performance Toolkit\Windows Performance Analyzer.lnk" $D
Put "$P\Windows Kits\Windows Performance Toolkit\Windows Performance Recorder.lnk" $D
Retire "$P\Windows Kits"

Log "[4/6] сеть: дубли AnyDesk, Radmin VPN → Network & Security"
Retire "$P\AnyDesk"
Put "$P\Radmin VPN\Radmin VPN.lnk" "$P\Network & Security"
Put "$P\Radmin VPN\Radmin Viewer 3.lnk" "$P\Network & Security"
Retire "$P\Radmin VPN"

Log "[5/6] пользовательский «Пуск»: дубль Discord, пустая Ubuntu-24.04"
Retire "$U\Discord Inc"
if ((Test-Path -LiteralPath "$U\Ubuntu-24.04") -and -not @(Get-ChildItem -LiteralPath "$U\Ubuntu-24.04" -Recurse -File -Force).Count) { Retire "$U\Ubuntu-24.04" }

Log "[6/6] итог — папки верхнего уровня (ALL):"
Get-ChildItem -LiteralPath $P -Directory -Force | ForEach-Object { Log ("  [{0}] {1}" -f $_.Name, @(Get-ChildItem -LiteralPath $_.FullName -Recurse -File -Force | Where-Object Name -ne 'desktop.ini').Count) }
Log "=== готово. Если «Пуск» не обновился — выйти и войти или перезапустить проводник."
