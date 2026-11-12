# Шаг 2. Программы по умолчанию (от админа). Строит C:\ProgramData\FUJION\default_apps.xml и включает политику
# DefaultAssociationsConfiguration — Windows применяет её при каждом входе. Поменять выбор: правка XML + выход/вход.
param([switch]$DryRun)
$L = New-Object System.Collections.Generic.List[string]
function Find-Exe([string[]]$cands) { foreach ($c in $cands) { $e = [Environment]::ExpandEnvironmentVariables($c); if (Test-Path -LiteralPath $e) { return $e } }; return $null }
$apps = [ordered]@{
  'ImageGlass'  = Find-Exe 'C:\Program Files\ImageGlass\ImageGlass.exe'
  'mpv'         = Find-Exe 'C:\Users\Alexey Legoshin\scoop\apps\mpv\current\mpv.exe'
  'Dopamine'    = Find-Exe 'C:\Program Files\Dopamine\Dopamine.exe','C:\Users\Alexey Legoshin\AppData\Local\Programs\Dopamine\Dopamine.exe'
  'SumatraPDF'  = Find-Exe 'C:\Program Files\SumatraPDF\SumatraPDF.exe'
  'Notepad++'   = Find-Exe 'C:\Program Files\Notepad++\notepad++.exe'
  'WinRAR'      = Find-Exe 'C:\Program Files\WinRAR\WinRAR.exe'
  'UltraISO'    = Find-Exe 'C:\Program Files (x86)\UltraISO\UltraISO.exe'
  'Texmaker'    = Find-Exe 'E:\Programs\Texmaker\texmaker.exe'
  'Zettlr'      = Find-Exe 'C:\Program Files\Zettlr\Zettlr.exe','C:\Users\Alexey Legoshin\AppData\Local\Programs\Zettlr\Zettlr.exe'
  'Tad'         = Find-Exe 'C:\Program Files\Tad\Tad.exe','C:\Users\Alexey Legoshin\AppData\Local\Programs\Tad\Tad.exe'
  'DB Browser'  = Find-Exe 'C:\Program Files\DB Browser for SQLite\DB Browser for SQLite.exe'
  'TablePlus'   = Find-Exe 'C:\Program Files\TablePlus\TablePlus.exe'
  'F3D'         = Find-Exe 'C:\Program Files\F3D\bin\f3d.exe'
}
$map = [ordered]@{
  'ImageGlass' = '.jpg .jpeg .jfif .png .gif .bmp .webp .heic .heif .avif .tif .tiff .ico .svg .dng .cr2 .cr3 .nef .arw .raf .orf'
  'mpv'        = '.mp4 .m4v .mkv .mov .avi .webm .wmv .flv .ts .mts .m2ts .3gp .mpg .mpeg .vob .ogv .hevc'
  'Dopamine'   = '.mp3 .flac .m4a .aac .wav .ogg .opus .wma .aiff .aif .ape .alac .m3u .m3u8'
  'SumatraPDF' = '.pdf .djvu .epub .cbz .cbr .xps .fb2 .mobi'
  'Notepad++'  = '.txt .log .ini .cfg .conf .json .jsonc .xml .yml .yaml .toml .csv .tsv .py .c .cpp .h .hpp .cs .java .js .ts .css .scss .lua .sh .cmake .srt .ass .nfo .gitignore .gitattributes .editorconfig .env .properties .diff .patch'
  'WinRAR'     = '.rar .zip .7z .tar .gz .tgz .bz2 .xz .zst .cab .lz .lzma'
  'UltraISO'   = '.bin .cue .nrg .mdf .mds .isz .uif .ccd'
  'Texmaker'   = '.tex .bib .cls .sty .bst .ltx'
  'Zettlr'     = '.md .markdown'
  'Tad'        = '.parquet'
  'DB Browser' = '.db .db3 .sqlite .sqlite3'
  'TablePlus'  = '.sql .psql'
  'F3D'        = '.step .stp .stl .obj .3mf .gltf .glb .ply .iges .igs .fbx .3ds .off .vtp .vtu'
}
# .csv оставлен Notepad++ осознанно? — нет: таблицы Алексей открывает в Excel. Перекидываем .csv на Excel, если он есть.
$excel = Find-Exe 'C:\Program Files (x86)\Microsoft Office\root\Office16\EXCEL.EXE'
function Get-AppProgId([string]$ext, [string]$exe) {
  $leaf = [IO.Path]::GetFileName($exe)
  foreach ($root in 'HKLM:\SOFTWARE\Classes','HKCU:\Software\Classes') {
    $k = "$root\$ext\OpenWithProgids"
    if (Test-Path $k) {
      foreach ($pid2 in (Get-Item $k).Property) {
        foreach ($r2 in 'HKLM:\SOFTWARE\Classes','HKCU:\Software\Classes') {
          $cmd = (Get-ItemProperty "$r2\$pid2\shell\open\command" -ErrorAction SilentlyContinue).'(default)'
          if ($cmd -and $cmd -like "*$leaf*") { return $pid2 }
        }
      }
    }
  }
  return $null
}
function Ensure-FujionProgId([string]$app, [string]$exe, [string]$ext) {
  $id = 'FUJION.' + ($app -replace '[^A-Za-z0-9]','')
  $base = "HKLM:\SOFTWARE\Classes\$id"
  if (-not $DryRun) {
    if (-not (Test-Path "$base\shell\open\command")) {
      New-Item "$base\shell\open\command" -Force | Out-Null
      Set-ItemProperty $base -Name '(default)' -Value "$app file"
      New-Item "$base\DefaultIcon" -Force | Out-Null
      Set-ItemProperty "$base\DefaultIcon" -Name '(default)' -Value "`"$exe`",0"
      Set-ItemProperty "$base\shell\open\command" -Name '(default)' -Value "`"$exe`" `"%1`""
    }
    New-Item "HKLM:\SOFTWARE\Classes\$ext\OpenWithProgids" -Force | Out-Null
    New-ItemProperty "HKLM:\SOFTWARE\Classes\$ext\OpenWithProgids" -Name $id -PropertyType String -Value '' -Force | Out-Null
  }
  return $id
}
$xml = New-Object System.Collections.Generic.List[string]
$xml.Add('<?xml version="1.0" encoding="UTF-8"?>'); $xml.Add('<DefaultAssociations>')
foreach ($app in $map.Keys) {
  $exe = $apps[$app]
  if (-not $exe) { $L.Add("!! не найдена программа: $app — пропуск ($($map[$app]))"); continue }
  $own = 0; $our = 0
  foreach ($ext in ($map[$app] -split ' ')) {
    if ($ext -eq '.csv' -and $excel) { $pid3 = Get-AppProgId $ext $excel; if ($pid3) { $xml.Add("  <Association Identifier=`"$ext`" ProgId=`"$pid3`" ApplicationName=`"Excel`" />"); continue } }
    $pid3 = Get-AppProgId $ext $exe
    if ($pid3) { $own++ } else { $pid3 = Ensure-FujionProgId $app $exe $ext; $our++ }
    $xml.Add("  <Association Identifier=`"$ext`" ProgId=`"$pid3`" ApplicationName=`"$app`" />")
  }
  $L.Add(("{0,-11} {1} | свои ProgID программы: {2}, созданы FUJION.*: {3}" -f $app, $exe, $own, $our))
}
$xml.Add('</DefaultAssociations>')
$out = if ($DryRun) { 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\default_apps_preview.xml' } else { 'C:\ProgramData\FUJION\default_apps.xml' }
New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
[IO.File]::WriteAllLines($out, $xml, (New-Object Text.UTF8Encoding $false))
if (-not $DryRun) {
  New-Item 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System' -Force | Out-Null
  Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System' -Name DefaultAssociationsConfiguration -Value $out
  $L.Add("политика включена: $out (применится при следующем входе в систему)")
}
$L.Add("ассоциаций в XML: $($xml.Count - 3)")
New-Item -ItemType Directory -Force 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs' | Out-Null
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\2_default_apps$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))
