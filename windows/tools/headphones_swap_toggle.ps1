# Переключатель: поменять местами L/R для наушников (Equalizer APO). Применяется сразу, без перезапуска.
$c = 'C:\Program Files\EqualizerAPO\config\config.txt'
$t = [IO.File]::ReadAllText($c)
if ($t -match '(?m)^Copy: L=R R=L') { $t = $t -replace '(?m)^Copy: L=R R=L', '# Copy: L=R R=L'; $state = 'ВЫКЛЮЧЕН (каналы как есть)' }
else { $t = $t -replace '(?m)^# Copy: L=R R=L', 'Copy: L=R R=L'; $state = 'ВКЛЮЧЕН (лево и право поменяны)' }
[IO.File]::WriteAllText($c, $t, [Text.Encoding]::ASCII)
Write-Host ''; Write-Host "  Переворот каналов наушников: $state"; Write-Host ''