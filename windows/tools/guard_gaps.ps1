# Разбор guard.log за сегодня: пропажи LHM (начало/конец/длительность), паузы между пульсами (сон? зависание?), нагрузка в эти моменты.
param([string]$Day = (Get-Date -Format 'yyyy-MM-dd'))
$lines = Get-Content 'C:\ProgramData\FUJION\guard.log' -Encoding UTF8 | ? { $_ -match "^$Day" }
$ev = foreach ($l in $lines) { if ($l -match '^(\S+)\s+(.*)$') { [pscustomobject]@{ T = [datetime]$Matches[1]; Text = $Matches[2] } } }
"строк за ${Day}: $($ev.Count)"
"`n=== пропажи LHM"
$down = $null
foreach ($e in $ev) {
    if ($e.Text -match 'НЕТ ДАННЫХ LHM') { if (-not $down) { $down = $e.T; "  с {0:HH:mm:ss}" -f $e.T } }
    elseif ($down -and ($e.Text -match 'LHM отвечает|пульс')) { "     до {0:HH:mm:ss}  (длилась {1:N0} с)" -f $e.T, ($e.T - $down).TotalSeconds; $down = $null }
}
if ($down) { "     (всё ещё нет данных)" }
"`n=== паузы между пульсами больше 100 с"
$p = $ev | ? { $_.Text -match '^пульс' }
for ($i = 1; $i -lt $p.Count; $i++) { $g = ($p[$i].T - $p[$i - 1].T).TotalSeconds; if ($g -gt 100) { "  {0:HH:mm:ss} -> {1:HH:mm:ss}  пауза {2:N0} с" -f $p[$i - 1].T, $p[$i].T, $g } }
"`n=== прочие события (не пульс)"
$ev | ? { $_.Text -notmatch '^пульс' -and $_.Text -notmatch 'НЕТ ДАННЫХ LHM|LHM отвечает' } | % { "  {0:HH:mm:ss}  {1}" -f $_.T, $_.Text.Substring(0, [Math]::Min(150, $_.Text.Length)) }
"`n=== максимумы за день"
$vals = $p | % { if ($_.Text -match 'сокет (\d+)') { [int]$Matches[1] } }
"сокет: макс {0} °C, мин {1} °C" -f ($vals | Measure-Object -Maximum).Maximum, ($vals | Measure-Object -Minimum).Minimum
$v12 = $p | % { if ($_.Text -match '\+12V ([\d,]+)') { [double]($Matches[1] -replace ',', '.') } }
"+12V: мин {0}, макс {1}" -f ($v12 | Measure-Object -Minimum).Minimum, ($v12 | Measure-Object -Maximum).Maximum
$g1 = $p | % { if ($_.Text -match 'TITAN X (\d+)') { [int]$Matches[1] } }
"TITAN X: макс {0} °C" -f ($g1 | Measure-Object -Maximum).Maximum
