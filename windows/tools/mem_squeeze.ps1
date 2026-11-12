# Тест «gen под нехваткой памяти» (09.10): держать у Windows свободно ~TargetGB (регулятор), Seconds секунд, потом отпустить.
# В отличие от mem_hog.ps1 добирает память, когда она освобождается (сброс кэша WSL, выгрузка модели), и отдаёт, если свободно < MinGB.
# mem_squeeze.ps1 -TargetGB 0.8 -Seconds 240 [-MaxGB 20] [-MinGB 0.4] [-Log путь]
param([double]$TargetGB = 0.8, [int]$Seconds = 240, [double]$MaxGB = 20, [double]$MinGB = 0.4, [double]$StepGB = 0.25,
      [string]$Log = "F:\Documents\Agents_Utilities\Claude Code\_outside\logs\mem_squeeze.log")
$blocks = New-Object System.Collections.Generic.List[byte[]]
$free = { (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB }
$gdisk = (Get-Counter -ListSet PhysicalDisk).PathsWithInstances | ? { $_ -like '*G:)\Avg. Disk sec/Transfer' } | select -First 1
function Write-Line($s) { $s; Add-Content -Path $Log -Value $s -Encoding UTF8 }
Write-Line ("{0:HH:mm:ss} старт: цель {1} ГБ свободно, {2} с, потолок {3} ГБ" -f (Get-Date), $TargetGB, $Seconds, $MaxGB)
$t0 = Get-Date; $last = [datetime]::MinValue
while (((Get-Date) - $t0).TotalSeconds -lt $Seconds) {
    $f = & $free
    if ($f -gt $TargetGB + $StepGB -and ($blocks.Count * $StepGB) -lt $MaxGB) {
        $b = New-Object byte[] ([int64]($StepGB * 1GB))
        for ($i = 0; $i -lt $b.Length; $i += 4096) { $b[$i] = 1 }
        $blocks.Add($b); continue
    }
    if ($f -lt $MinGB -and $blocks.Count -gt 0) { $blocks.RemoveAt($blocks.Count - 1); [GC]::Collect() }
    if (((Get-Date) - $last).TotalSeconds -ge 5) {
        $g = try { "{0:N3}" -f (Get-Counter $gdisk -ErrorAction Stop).CounterSamples[0].CookedValue } catch { "?" }
        Write-Line ("{0:HH:mm:ss} держу {1:N2} ГБ, свободно {2:N2} ГБ, G: {3} с/оп" -f (Get-Date), ($blocks.Count * $StepGB), $f, $g)
        $last = Get-Date
    }
    [Threading.Thread]::Sleep(500)
}
$blocks.Clear(); [GC]::Collect()
Write-Line ("{0:HH:mm:ss} отпустил, свободно {1:N2} ГБ" -f (Get-Date), (& $free))
