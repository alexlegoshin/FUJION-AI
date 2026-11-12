# Запуск программы на GTX 960 (02.10, идея Алексея: освободить TITAN X под модели).
# Для Chromium/Electron (Chrome, Edge, Zettlr, Tad, Dopamine…): флаг --use-adapter-luid=<старшая>,<младшая> — GPU-процесс программы
# идёт на нужную карту (проверено на Edge: 66 МБ на GTX 960). LUID карты МЕНЯЕТСЯ после каждой перезагрузки — ищется при запуске:
# имя карты в HKLM\SOFTWARE\Microsoft\DirectX (AdapterLuid) + сверка с живыми счётчиками «GPU Adapter Memory». Карта не найдена —
# программа запускается как есть: она не должна перестать открываться из-за обёртки. Журнал — _outside\logs\gpu960.log.
# gpu960.ps1 <exe> [аргументы программы...]       (из ярлыков — через run_hidden.vbs, без мелькания консоли)
param([Parameter(Mandatory)][string]$Exe, [Parameter(ValueFromRemainingArguments)][string[]]$Rest)
$Gpu = 'GTX 960'
$log = 'F:\Documents\Agents_Utilities\Claude Code\_outside\logs\gpu960.log'
function Log($m) { try { Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $m) } catch {} }

function Get-GpuLuid([string]$name) {
    $live = @{}
    try {
        (Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples | % {
            if ($_.InstanceName -match 'luid_0x([0-9a-f]+)_0x([0-9a-f]+)') { $live[([Convert]::ToUInt64($Matches[1], 16) -shl 32) + [Convert]::ToUInt64($Matches[2], 16)] = 1 }
        }
    } catch {}
    foreach ($k in Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\DirectX' -ErrorAction SilentlyContinue) {
        $p = Get-ItemProperty $k.PSPath -ErrorAction SilentlyContinue
        if ($p.Description -like "*$name*" -and $p.AdapterLuid) {
            $l = [uint64]$p.AdapterLuid
            if ($l -ne 0 -and ($live.Count -eq 0 -or $live.ContainsKey($l))) { return $l }
        }
    }
    return $null
}

$quote = { param($a) if ($a -match '\s') { '"' + $a + '"' } else { $a } }
$args2 = @($Rest | ? { $_ -ne $null })
$luid = Get-GpuLuid $Gpu
if ($luid) {
    $flag = '--use-adapter-luid={0},{1}' -f ([int64]($luid -shr 32)), ([int64]($luid -band 0xFFFFFFFF))
    $args2 = @($flag) + $args2
    Log "$([IO.Path]::GetFileName($Exe)): $flag"
} else {
    Log "$([IO.Path]::GetFileName($Exe)): карта '$Gpu' не найдена — запуск без флага"
}
$sp = @{ FilePath = $Exe; WorkingDirectory = (Split-Path $Exe) }
if ($args2.Count) { $sp.ArgumentList = ($args2 | % { & $quote $_ }) -join ' ' }
Start-Process @sp
