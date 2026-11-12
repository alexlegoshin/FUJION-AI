# Шаг 41 (09.11, Алексей: «проверь, что Anaconda и Jupyter открывают нужный диск»): ярлыки Anaconda ставились, когда «Документы» были E:\Documents —
# рабочая папка (и корень Jupyter Notebook в аргументах) указывали туда. Переводим на F:\Documents. Бэкап ярлыков — _startmenu_backup\anaconda_<время>.
param([switch]$DryRun)
$LogFile = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\41_anaconda_docs.log'
function Log($m) { $line = "{0:HH:mm:ss} {1}" -f (Get-Date), $m; Write-Host $line; Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 }
$D = 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Development'
$B = "F:\Documents\Agents_Utilities\Claude Code\_startmenu_backup\anaconda_$(Get-Date -Format yyyy-MM-dd_HHmm)"
$sh = New-Object -ComObject WScript.Shell
Log "=== шаг 41, DryRun=$DryRun"
foreach ($n in 'Anaconda Navigator', 'Anaconda Prompt', 'Anaconda PowerShell Prompt', 'Jupyter Notebook', 'Spyder') {
  $f = "$D\$n.lnk"; if (-not (Test-Path -LiteralPath $f)) { Log "  нет: $n"; continue }
  $l = $sh.CreateShortcut($f)
  $newArgs = $l.Arguments -replace '(?i)E:\\Documents(?=$|\s|")', 'F:\Documents'
  Log ("  {0}: рабочая папка {1} -> F:\Documents{2}" -f $n, $l.WorkingDirectory, $(if ($newArgs -ne $l.Arguments) { "; аргумент-корень E:\Documents -> F:\Documents" } else { '' }))
  if ($DryRun) { continue }
  New-Item -ItemType Directory -Force $B | Out-Null; Copy-Item -LiteralPath $f -Destination $B -Force
  $l.WorkingDirectory = 'F:\Documents'; $l.Arguments = $newArgs; $l.Save()
}
Log "=== готово"
