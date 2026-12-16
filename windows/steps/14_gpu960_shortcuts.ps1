# Шаг 14 (02.10): ярлыки «Пуска» запускают программы через обёртку на GTX 960 (gpu960.ps1: --use-adapter-luid).
# -DryRun — только показать, что будет; -Rollback — вернуть ярлыки из последнего бэкапа. Лог: _outside\logs\14_gpu960_shortcuts.log
# 07.10: копия этого файла — C:\ProgramData\FUJION\gpu960_shortcuts.ps1, её при каждом старте машины запускает задача \FUJION\GPU960 shortcuts
# (SYSTEM) с -Startup: обёртку не копирует (её копия в ProgramData — главная), только возвращает ярлыкам цель wscript.exe, если
# обновление программы (Chrome) её подменило; журнал — C:\ProgramData\FUJION\gpu960_shortcuts.log
param([switch]$DryRun, [switch]$Rollback, [switch]$Startup)
$ErrorActionPreference = 'Stop'
$root   = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$srcWrap = Join-Path $PSScriptRoot '..\tools\gpu960.ps1'
$wrap   = 'C:\ProgramData\FUJION\gpu960.ps1'          # копия в ProgramData: туда без админа не записать — ярлыки на неё безопаснее
$vbs    = 'C:\ProgramData\FUJION\run_hidden.vbs'
$bkRoot = 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup'
$log    = if ($Startup) { 'C:\ProgramData\FUJION\gpu960_shortcuts.log' } else { 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\14_gpu960_shortcuts.log' }
$names  = 'Google Chrome', 'Microsoft Edge', 'Zettlr', 'Dopamine 3', 'DigUp', 'PDFgear', 'ImageGlass', 'Happ'
function Log($m) { Write-Host $m; Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $m) -Encoding UTF8 }
$sh = New-Object -ComObject WScript.Shell
Log "=== шаг 14: ярлыки на GTX 960 (DryRun=$DryRun, Rollback=$Rollback)"

if ($Rollback) {
    $last = Get-ChildItem $bkRoot -Directory -Filter 'gpu960_*' | Sort-Object Name | Select-Object -Last 1
    if (-not $last) { Log 'бэкапов нет — откатывать нечего'; return }
    foreach ($f in Get-ChildItem $last.FullName -Filter *.lnk) {
        $dst = Get-ChildItem $root -Recurse -Filter $f.Name | Select-Object -First 1
        if ($dst) { if ($DryRun) { Log "[dry] вернул бы $($f.Name)" } else { Copy-Item $f.FullName $dst.FullName -Force; Log "[откат] $($f.Name)" } }
    }
    Log "откат из $($last.Name) завершён"; return
}

if ($Startup) {
    if (-not (Test-Path $wrap)) { Log "нет обёртки $wrap — ярлыки не трогаю"; return }
} else {
    if (-not (Test-Path $srcWrap)) { Log "нет $srcWrap"; return }
    if (-not $DryRun) { Copy-Item $srcWrap $wrap -Force; Log "[1] обёртка скопирована в $wrap" } else { Log "[dry] скопировал бы обёртку в $wrap" }
}
$bk = Join-Path $bkRoot ("gpu960_{0:yyyy-MM-dd_HHmm}" -f (Get-Date))
# 09.11: Chrome 157 при обновлении (07.11 08:19) вписал «--source-shortcut-location=start-menu» ПЕРЕД обёрткой →
# wscript принимал флаг за имя скрипта, Chrome из «Пуска» не открывался, а сторож писал «уже через обёртку» (смотрел только цель).
# Теперь порядок аргументов приводится к «//B //Nologo "vbs" "gpu960.ps1" "exe" [прочее]»; чужое уходит в хвост (его получит сама программа).
function Repair-WrapArgs([string]$a) {
    $m = [regex]::Match($a, '"([^"]*run_hidden\.vbs)"\s+"([^"]*gpu960\.ps1)"\s+"([^"]+?\.exe)"(.*)$', 'IgnoreCase')
    if (-not $m.Success) { return $a }
    $before = ($a.Substring(0, $m.Index) -replace '(?i)//b\b|//nologo\b', '').Trim()
    $extra = (@($m.Groups[4].Value.Trim(), $before) | Where-Object { $_ }) -join ' '
    return "//B //Nologo `"$($m.Groups[1].Value)`" `"$($m.Groups[2].Value)`" `"$($m.Groups[3].Value)`"" + $(if ($extra) { " $extra" } else { '' })
}
$i = 0
foreach ($n in $names) {
    $i++
    $f = Get-ChildItem $root -Recurse -Filter "$n.lnk" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $f) { Log "[$($i + 1)] $n — ярлыка нет, пропуск"; continue }
    $l = $sh.CreateShortcut($f.FullName)
    if ($l.Arguments -match 'gpu960' -and $l.TargetPath -match 'wscript\.exe$') {
        $fixed = Repair-WrapArgs $l.Arguments
        if ($fixed -ceq $l.Arguments) { Log "[$($i + 1)] $n — уже через обёртку"; continue }
        if ($DryRun) { Log "[dry] $n : аргументы испорчены обновлением: '$($l.Arguments)' -> '$fixed'"; continue }
        New-Item -ItemType Directory -Path $bk -Force | Out-Null
        Copy-Item $f.FullName (Join-Path $bk $f.Name) -Force
        $l.Arguments = $fixed; $l.Save()
        Log "[$($i + 1)] $n — аргументы исправлены (обновление программы вписало своё перед обёрткой; бэкап в $bk): $fixed"; continue
    }
    if ($l.Arguments -match 'gpu960') {
        # 07.10: Chrome при обновлении «чинит» свой ярлык — возвращает целью chrome.exe, а наши аргументы оставляет
        # (запуск из «Пуска» открывал бы chrome.exe с путями обёртки как адресами). Возвращаем цель wscript.exe, аргументы — как есть
        if ($DryRun) { Log "[dry] $n : цель $($l.TargetPath) -> wscript.exe (аргументы обёртки уже на месте — ярлык испорчен обновлением программы)"; continue }
        New-Item -ItemType Directory -Path $bk -Force | Out-Null
        Copy-Item $f.FullName (Join-Path $bk $f.Name) -Force
        $l.TargetPath = "$env:SystemRoot\System32\wscript.exe"; $l.Arguments = Repair-WrapArgs $l.Arguments; $l.Save()
        Log "[$($i + 1)] $n — цель исправлена на wscript.exe (обновление программы её подменило; бэкап в $bk)"; continue
    }
    $exe = $l.TargetPath; $oldArgs = $l.Arguments
    if ($exe -notmatch '\.exe$' -or -not (Test-Path $exe)) { Log "[$($i + 1)] $n — цель не exe или не найдена ($exe), пропуск"; continue }
    $icon = if ($l.IconLocation -and $l.IconLocation -notmatch '^,') { $l.IconLocation } else { "$exe,0" }
    $new = "//B //Nologo `"$vbs`" `"$wrap`" `"$exe`"" + $(if ($oldArgs) { " $oldArgs" } else { '' })
    if ($DryRun) { Log "[dry] $n : $exe $oldArgs  ->  wscript.exe $new  (иконка $icon)"; continue }
    New-Item -ItemType Directory -Path $bk -Force | Out-Null
    Copy-Item $f.FullName (Join-Path $bk $f.Name) -Force
    $l.TargetPath = "$env:SystemRoot\System32\wscript.exe"; $l.Arguments = $new; $l.IconLocation = $icon
    $l.WorkingDirectory = Split-Path $exe
    $l.Save()
    Log "[$($i + 1)] $n — ярлык переписан (бэкап в $bk)"
}
Log 'готово'
