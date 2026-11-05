# На какой видеокарте работают процессы (счётчики Windows «GPU Process Memory» / «GPU Engine» по LUID адаптера).
# gpu_where.ps1 [-Name chrome,obs64,...] [-Top 25] [-Sample 2]    без параметров — всё, что использует видеопамять
param([string[]]$Name, [int]$Top = 25, [int]$Sample = 2)

# LUID -> имя карты: пробуем реестр DirectX (AdapterLuid), иначе по занятой памяти сверяем с nvidia-smi
$luidName = @{}
Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\DirectX' -ErrorAction SilentlyContinue | % {
    $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
    if ($p.AdapterLuid -and $p.Description) { $l = [uint64]$p.AdapterLuid; $luidName[('0x{0:x8}_0x{1:x8}' -f ($l -shr 32), ($l -band 0xFFFFFFFF))] = $p.Description }
}
$mem = (Get-Counter '\GPU Process Memory(*)\Dedicated Usage').CounterSamples | ? { $_.CookedValue -gt 0 }
$eng = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval $Sample -MaxSamples 2).CounterSamples | ? { $_.CookedValue -gt 0 }
function LuidOf($inst) { if ($inst -match 'luid_(0x[0-9a-f]+)_(0x[0-9a-f]+)') { return "$($Matches[1])_$($Matches[2])" } }
function PidOf($inst)  { if ($inst -match 'pid_(\d+)_') { return [int]$Matches[1] } }
$smi = nvidia-smi --query-gpu=index,name,memory.used --format=csv,noheader 2>$null
$rows = foreach ($g in ($mem | Group-Object { "$(PidOf $_.InstanceName)|$(LuidOf $_.InstanceName)" })) {
    $pid_, $luid = $g.Name -split '\|'
    $pr = Get-Process -Id $pid_ -ErrorAction SilentlyContinue
    $u = ($eng | ? { (PidOf $_.InstanceName) -eq [int]$pid_ -and (LuidOf $_.InstanceName) -eq $luid } | Measure-Object CookedValue -Sum).Sum
    [pscustomobject]@{ Процесс = $(if ($pr) { $pr.Name } else { "pid $pid_" }); PID = [int]$pid_; Карта = $(if ($luidName[$luid]) { $luidName[$luid] } else { $luid })
                       'ВидеоПамять,МБ' = [math]::Round(($g.Group | Measure-Object CookedValue -Sum).Sum / 1MB); 'GPU,%' = [math]::Round([double]$u, 1) }
}
if ($Name) { $rows = $rows | ? { $r = $_; $Name | ? { $r.Процесс -like "*$_*" } } }
$rows | Sort-Object 'ВидеоПамять,МБ' -Descending | Select-Object -First $Top | Format-Table -AutoSize | Out-String -Width 200
"nvidia-smi:"; $smi
"LUID -> карта: " + (($luidName.GetEnumerator() | % { "$($_.Key)=$($_.Value)" }) -join '; ')
