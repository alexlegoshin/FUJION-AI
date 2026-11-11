# Калибровка LHM (сырые каналы IT8721F) по HWiNFO (откалиброванные) под нагрузкой + аварийная остановка OCCT.
param([string]$HwCsv, [string]$Out = 'F:\Documents\Agents_Utilities\Claude Code\pc-tests\calib_lhm_hwinfo.csv', [int]$Minutes = 40)
$inv = [Globalization.CultureInfo]::InvariantCulture
$status = 'F:\Documents\Agents_Utilities\Claude Code\pc-tests\calib_status.txt'
function Num($s) { $v = 0.0; if ([double]::TryParse(("$s" -replace '"','' -replace ',','.' -replace '[^\d\.\-]',''), [Globalization.NumberStyles]::Float, $inv, [ref]$v)) { $v } else { $null } }
function Say($m) { $l = '{0:HH:mm:ss}  {1}' -f (Get-Date), $m; Add-Content -LiteralPath $status -Value $l -Encoding UTF8 }
[IO.File]::WriteAllText($status, '', (New-Object Text.UTF8Encoding $true))
# колонки HWiNFO по именам
$fsH = [IO.File]::Open($HwCsv, 'Open', 'Read', 'ReadWrite, Delete'); $srH = New-Object IO.StreamReader($fsH, [Text.Encoding]::UTF8); $h = $srH.ReadLine() -replace '^\uFEFF',''; $srH.Close()
$n = $h -split ','
function Col($name) { for ($i = 0; $i -lt $n.Count; $i++) { if ($n[$i].Trim('"') -eq $name) { return $i } }; return -1 }
$C = @{ v12 = (Col '+12V [В]'); v5 = (Col '+5V [В]'); vc = (Col 'Vcore [В]'); v33 = (Col '+3.3V [В]'); sock = (Col 'ЦП [°C]'); mb = (Col 'Системная плата [°C]'); tctl = (Col 'ЦП (Tctl) [°C]'); p8 = (Col 'GPU 8-pin #1 Входное напряжение [В]'); tx = (Col 'Температура ГП [°C]'); load = (Col 'Общая загрузка ЦП [%]') }
Say ("колонки HWiNFO: " + (($C.GetEnumerator() | Sort-Object Name | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join ' '))
"time,occt,load,hw_v12,hw_v5,hw_vcore,hw_v33,hw_sock,hw_mb,hw_tctl,hw_8pin,hw_titan,lhm_v0,lhm_v1,lhm_v2,lhm_v3,lhm_v4,lhm_v5,lhm_v6,lhm_v7,lhm_v8,lhm_t0,lhm_t1,lhm_gpu0,lhm_gpu1" | Set-Content -LiteralPath $Out -Encoding UTF8
function Last-Line($f) { $fs = [IO.File]::Open($f, 'Open', 'Read', 'ReadWrite, Delete'); try { $len = $fs.Length; if ($len -lt 10) { return $null }; $take = [Math]::Min(32768, $len); [void]$fs.Seek(-$take, 'End'); $b = New-Object byte[] $take; [void]$fs.Read($b, 0, $take); ([Text.Encoding]::UTF8.GetString($b).TrimEnd("`r","`n") -split "`r?`n")[-1] } finally { $fs.Close() } }
$cnt = @{}; $killed = $false; $end = (Get-Date).AddMinutes($Minutes); $lastSay = Get-Date '2000-01-01'; $maxS = 0; $minV = 99
while ((Get-Date) -lt $end) {
  $t0 = Get-Date
  $occt = [bool](Get-Process | Where-Object { $_.ProcessName -match 'occt' })
  $f = $null; $line = Last-Line $HwCsv; if ($line -and $line -match '^\d') { $f = $line -split ',' }
  $g = { param($k) if ($f -and $C[$k] -ge 0) { Num $f[$C[$k]] } else { $null } }
  $hw = @{}; foreach ($k in $C.Keys) { $hw[$k] = & $g $k }
  $l = @{}
  try { $j = Invoke-RestMethod -Uri 'http://127.0.0.1:8085/data.json' -TimeoutSec 2
        function Walk($x) { if ($x.SensorId) { $l[$x.SensorId] = Num $x.Value }; foreach ($c in $x.Children) { Walk $c } }; Walk $j } catch {}
  $row = @(('{0:HH:mm:ss}' -f $t0), [int]$occt, $hw.load, $hw.v12, $hw.v5, $hw.vc, $hw.v33, $hw.sock, $hw.mb, $hw.tctl, $hw.p8, $hw.tx) + (0..8 | ForEach-Object { $l["/lpc/it8721f/0/voltage/$_"] }) + @($l['/lpc/it8721f/0/temperature/0'], $l['/lpc/it8721f/0/temperature/1'], $l['/gpu-nvidia/0/temperature/0'], $l['/gpu-nvidia/1/temperature/0'])
  Add-Content -LiteralPath $Out -Value (($row | ForEach-Object { if ($_ -is [double]) { $_.ToString($inv) } else { "$_" } }) -join ',') -Encoding UTF8
  # --- аварийная остановка OCCT (2 замера подряд) ---
  $chk = @{ sock = ($hw.sock -ne $null -and $hw.sock -ge 72); tctl = ($hw.tctl -ne $null -and $hw.tctl -gt 62); vc = ($hw.vc -ne $null -and $hw.vc -gt 1.45); p8 = ($hw.p8 -ne $null -and $hw.p8 -gt 9 -and $hw.p8 -lt 11.4); tx = ($hw.tx -ne $null -and $hw.tx -ge 90) }
  foreach ($k in $chk.Keys) { if ($chk[$k]) { $cnt[$k] = 1 + [int]$cnt[$k] } else { $cnt[$k] = 0 }
    if ($cnt[$k] -ge 2 -and $occt) { Get-Process | Where-Object { $_.ProcessName -match 'occt' } | Stop-Process -Force -ErrorAction SilentlyContinue; Say "АВАРИЙНАЯ ОСТАНОВКА OCCT: $k (сокет $($hw.sock), Tctl $($hw.tctl), Vcore $($hw.vc), 8-pin $($hw.p8), TITAN $($hw.tx))"; $killed = $true } }
  if ($hw.sock -gt $maxS) { $maxS = $hw.sock }; if ($hw.v12 -and $hw.v12 -lt $minV) { $minV = $hw.v12 }
  if (((Get-Date) - $lastSay).TotalSeconds -ge 30) { $lastSay = Get-Date; Say ("OCCT={0} load={1}% | HW: +12V {2} (min {3}) сокет {4} (max {5}) Tctl {6} Vcore {7} 8pin {8} TITAN {9} | LHM: v0 {10} v1 {11} t0 {12}" -f $occt, $hw.load, $hw.v12, $minV, $hw.sock, $maxS, $hw.tctl, $hw.vc, $hw.p8, $hw.tx, $l['/lpc/it8721f/0/voltage/0'], $l['/lpc/it8721f/0/voltage/1'], $l['/lpc/it8721f/0/temperature/0']) }
  $dt = 2000 - ((Get-Date) - $t0).TotalMilliseconds; if ($dt -gt 0) { [Threading.Thread]::Sleep([int]$dt) }
}
Say "конец записи, аварийная остановка была: $killed"
