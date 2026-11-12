# Step 3. Start Menu, English names (admin). Full backup first; nothing is deleted — junk goes to the archive.
param([switch]$DryRun)
$A  = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'
$U  = 'C:\Users\Alexey Legoshin\AppData\Roaming\Microsoft\Windows\Start Menu\Programs'
$BK = 'F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '_en'
$RM = "$BK\removed"
$L  = New-Object System.Collections.Generic.List[string]
$sysDirs = '^(Accessibility|Accessories|Administrative Tools|System Tools|Windows PowerShell|Maintenance|StartUp|Startup|Steam)$'
$ws = New-Object -ComObject WScript.Shell

if (-not $DryRun) {
  robocopy (Split-Path $A) "$BK\ALL_Start Menu" /E /XJ /R:1 /W:1 /NP /NFL /NDL /NJH /NJS | Out-Null
  robocopy (Split-Path $U) "$BK\USER_Start Menu" /E /XJ /R:1 /W:1 /NP /NFL /NDL /NJH /NJS | Out-Null
  $L.Add("backup: $BK")
}
function Move-Lnk([string]$src, [string]$folder, [string]$name) {
  if (-not (Test-Path -LiteralPath $src)) { return }
  $dir = if ($folder) { Join-Path $A $folder } else { $A }
  if (-not $name) { $name = Split-Path $src -Leaf }
  $dst = Join-Path $dir $name
  if ($src -eq $dst) { return }
  if (Test-Path -LiteralPath $dst) { Invoke-Archive $src; $L.Add("dup -> archive: $src"); return }
  $L.Add("move: $($src.Replace($A,'ALL').Replace($U,'USER'))  =>  $($dst.Substring($A.Length))")
  if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $dir | Out-Null; Move-Item -LiteralPath $src -Destination $dst -Force }
}
function Invoke-Archive([string]$src) {
  if (-not (Test-Path -LiteralPath $src)) { return }
  $rel = if ($src.StartsWith($A)) { 'ALL' + $src.Substring($A.Length) } else { 'USER' + $src.Substring($U.Length) }
  $L.Add("archive: $rel")
  if (-not $DryRun) { $dst = Join-Path $RM $rel; New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null; Move-Item -LiteralPath $src -Destination $dst -Force }
}
function New-Lnk([string]$folder, [string]$name, [string]$target, [string]$arg) {
  $p = Join-Path (Join-Path $A $folder) "$name.lnk"
  if (Test-Path -LiteralPath $p) { return }
  if (-not (Test-Path -LiteralPath $target)) { $L.Add("!! target missing, no shortcut: $target"); return }
  $L.Add("new: $folder\$name")
  if (-not $DryRun) { New-Item -ItemType Directory -Force (Split-Path $p) | Out-Null; $l = $ws.CreateShortcut($p); $l.TargetPath = $target; if ($arg) { $l.Arguments = $arg }; $l.IconLocation = "$target,0"; $l.WorkingDirectory = Split-Path $target; $l.Save() }
}

# 1. Russian folders -> English, with item renames
$ren = @{ 'ASUS AURA (подсветка).lnk' = 'ASUS AURA.lnk'; 'smartctl — SMART дисков (админ).lnk' = 'smartctl (admin).lnk'; 'Equalizer APO — редактор.lnk' = 'Equalizer APO Editor.lnk'; 'Equalizer APO — выбор устройств.lnk' = 'Equalizer APO Device Selector.lnk'; 'Ableton Push — панель.lnk' = 'Ableton Push Control Panel.lnk'; 'Языковые параметры Office.lnk' = 'Office Language Preferences.lnk'; 'Skype для бизнеса.lnk' = 'Skype for Business.lnk'; 'Логи APM и SMART (ProgramData-FUJION).lnk' = 'Logs - APM & SMART.lnk'; 'Логи тестов (pc-tests).lnk' = 'Logs - PC tests.lnk'; 'Папка программ (E-Programs).lnk' = 'Programs folder (E).lnk'; 'Планы DESKTOP-FUJION.lnk' = 'Plans - DESKTOP-FUJION.lnk' }
$fold = [ordered]@{ 'Офис' = 'Office'; 'Звук' = 'Audio'; 'Железо' = 'Hardware'; 'Сеть и защита' = 'Network & Security'; 'Разработка' = 'Development'; 'Утилиты' = 'Utilities'; 'LaTeX' = 'LaTeX'; 'FUJION' = 'FUJION' }
foreach ($ru in $fold.Keys) {
  $d = Join-Path $A $ru
  if (Test-Path -LiteralPath $d) { Get-ChildItem -LiteralPath $d -File -Force | Where-Object Name -ne 'desktop.ini' | ForEach-Object { $n = if ($ren.ContainsKey($_.Name)) { $ren[$_.Name] } else { $_.Name }; Move-Lnk $_.FullName $fold[$ru] $n } }
}
if (Test-Path -LiteralPath "$A\Skype для бизнеса.lnk") { Move-Lnk "$A\Skype для бизнеса.lnk" 'Office' 'Skype for Business.lnk' }

# 2. New/stray shortcuts anywhere (ALL + USER): sort by target
$rules = @(
  @{ re = 'uninst|unins\d|uninstall|удал|деинстал'; to = '#archive' },
  @{ re = '\.(chm|txt|pdf|html?|url)$|readme|help|website|web site|documentation|release notes|faq|changelog|license'; to = '#archive' },
  @{ re = '\\dopamine\\'; to = 'Media' }, @{ re = '\\imageglass\\'; to = 'Media' }, @{ re = '\\mpv\\'; to = 'Media' },
  @{ re = '\\xnviewmp\\'; to = 'Graphics & 3D' }, @{ re = '\\pinta\\'; to = 'Graphics & 3D' }, @{ re = '\\f3d\\'; to = 'Graphics & 3D' },
  @{ re = '\\tad\\'; to = 'Data' }, @{ re = 'db browser for sqlite'; to = 'Data' }, @{ re = '\\tableplus\\'; to = 'Data' },
  @{ re = 'homepage'; to = '#archive' },
  @{ re = '\\celemony\\|melodyne'; to = 'Audio' }, @{ re = '\\izotope\\'; to = 'Audio' }, @{ re = '\\splice\\'; to = 'Audio' },
  @{ re = '\\zettlr\\'; to = '' }
)
$roots = @($A, $U)
foreach ($r in $roots) {
  Get-ChildItem -LiteralPath $r -Recurse -Force -File -Include *.lnk,*.url -ErrorAction SilentlyContinue | ForEach-Object {
    $rel = $_.FullName.Substring($r.Length).TrimStart('\'); $top = ($rel -split '\\')[0]
    if ($top -match $sysDirs) { return }
    if ($r -eq $A -and ($fold.Values -contains $top -or $top -in 'Media','Graphics & 3D','Data')) { return }
    $atRoot = ($rel -notmatch '\\')
    $tgt = ''; if ($_.Extension -eq '.lnk') { $tgt = $ws.CreateShortcut($_.FullName).TargetPath }
    $key = ($_.FullName + ' ' + $tgt).ToLower()
    $hit = $rules | Where-Object { $key -match $_.re } | Select-Object -First 1
    if (-not $hit) { if (-not $atRoot) { $L.Add("?? left as is: $rel -> $tgt") }; return }
    if ($atRoot -and $hit.to -eq '' ) { if ($r -eq $A) { return } }
    if ($hit.to -eq '#archive') { Invoke-Archive $_.FullName } else { Move-Lnk $_.FullName $hit.to '' }
  }
}
# mpv (scoop) has no real shortcut — create one
New-Lnk 'Media' 'mpv' 'C:\Users\Alexey Legoshin\scoop\apps\mpv\current\mpv.exe' '--player-operation-mode=pseudo-gui'
New-Lnk 'Hardware' 'Libre Hardware Monitor' 'C:\Users\Alexey Legoshin\scoop\apps\librehardwaremonitor\current\LibreHardwareMonitor.exe' ''

# 3. Empty folders out (never touch junctions or Windows folders)
if (-not $DryRun) {
  foreach ($r in $roots) {
    Get-ChildItem -LiteralPath $r -Recurse -Directory -Force -ErrorAction SilentlyContinue | Where-Object { -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) } | Sort-Object { $_.FullName.Length } -Descending | ForEach-Object {
      $top = ($_.FullName.Substring($r.Length).TrimStart('\') -split '\\')[0]
      if ($top -match $sysDirs) { return }
      if (-not (Get-ChildItem -LiteralPath $_.FullName -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object Name -ne 'desktop.ini')) {
        Get-ChildItem -LiteralPath $_.FullName -File -Force | ForEach-Object { Invoke-Archive $_.FullName }
        [IO.Directory]::Delete($_.FullName, $false); $L.Add("empty folder removed: $($_.FullName)")
      }
    }
  }
  & "$env:SystemRoot\System32\ie4uinit.exe" -show
  $L.Add(''); $L.Add('=== RESULT (ALL Programs):'); Get-ChildItem $A -Recurse -Force -Include *.lnk,*.url | Where-Object { ($_.FullName.Substring($A.Length).TrimStart('\') -split '\\')[0] -notmatch '^(Accessibility|Accessories|Administrative Tools|System Tools|Windows PowerShell)$' } | ForEach-Object { $L.Add('  ' + $_.FullName.Substring($A.Length)) }
  $L.Add('=== RESULT (USER Programs, non-system):'); Get-ChildItem $U -Recurse -Force -Include *.lnk,*.url | Where-Object { ($_.FullName.Substring($U.Length).TrimStart('\') -split '\\')[0] -notmatch '^(Accessibility|Accessories|System Tools|Windows PowerShell)$' } | ForEach-Object { $L.Add('  ' + $_.FullName.Substring($U.Length)) }
}
New-Item -ItemType Directory -Force 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs' | Out-Null
[IO.File]::WriteAllLines("F:\Documents\Agents_Utilities\Claude Code\_outside\logs\3_startmenu_en$(if ($DryRun) {'_dryrun'}).log", $L, (New-Object Text.UTF8Encoding $true))
