param([switch]$DryRun)
# Шаг 20: ярлыки ЦУП в «Пуск» → папка FUJION (английские названия, правило «Пуска»). Запуск — FUJION_startmenu_cup.cmd (админ).
$ErrorActionPreference = 'Stop'
$Log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\20_startmenu_fujion_cup.log'
$Dir = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs\FUJION'
$Out = 'F:\Documents\Agents_Utilities\Claude Code\_outside'
function Write-Step($t) { $l = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $t"; Write-Host $l; if (-not $DryRun) { Add-Content -Path $Log -Value $l -Encoding UTF8 } }
$Items = @(
  @{ Name = 'FUJION Control Center'; Target = "$Out\FUJION_ЦУП.cmd";          Icon = "$env:SystemRoot\System32\imageres.dll,-1023"; Win = 7; Desc = 'ЦУП FUJION: поднять стек в WSL и открыть пульт' },
  @{ Name = 'FUJION Offline Chat';    Target = "$Out\FUJION_offline_chat.cmd"; Icon = "$env:SystemRoot\System32\imageres.dll,-1013"; Win = 1; Desc = 'Чат с моделью без цензуры: без сети, папка Offline только на чтение' }
)
Write-Step "[1/2] проверка файлов"
foreach ($i in $Items) { if (-not (Test-Path $i.Target)) { throw "нет $($i.Target)" }; Write-Step "  есть: $($i.Target)" }
Write-Step "[2/2] ярлыки в $Dir$(if ($DryRun) {' (ХОЛОСТОЙ ПРОГОН — ничего не создаю)'})"
$sh = New-Object -ComObject WScript.Shell
foreach ($i in $Items) {
  $lnk = Join-Path $Dir ($i.Name + '.lnk')
  Write-Step "  $($i.Name).lnk → $($i.Target)"
  if ($DryRun) { continue }
  $s = $sh.CreateShortcut($lnk)
  $s.TargetPath = $i.Target; $s.WorkingDirectory = $Out; $s.IconLocation = $i.Icon; $s.Description = $i.Desc; $s.WindowStyle = $i.Win   # 7 — свёрнуто (запускатель), 1 — обычное (чат)
  $s.Save()
  if (Test-Path $lnk) { Write-Step "    создан" } else { Write-Step "    НЕ создан" }
}
Write-Step "готово"
