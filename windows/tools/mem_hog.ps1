# Тест уступки памяти Windows (07.10): занять в Windows N ГБ RAM на T секунд, потом отпустить.
# Нужен, чтобы проверить, что Диспетчер FUJION при свободной памяти Windows < 2 ГБ сбрасывает кэш WSL / выгружает модель и потом возвращается.
# mem_hog.ps1 -GB 3 -Seconds 120 [-StepGB 0.5]  — забирает по StepGB, пока свободно > FloorGB, не больше GB
param([double]$GB = 3, [int]$Seconds = 120, [double]$StepGB = 0.5, [double]$FloorGB = 1.2)
$blocks = New-Object System.Collections.Generic.List[byte[]]
$free = { (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB }
$taken = 0.0
while ($taken -lt $GB -and (& $free) -gt ($FloorGB + $StepGB)) {
    $b = New-Object byte[] ([int64]($StepGB * 1GB))
    for ($i = 0; $i -lt $b.Length; $i += 4096) { $b[$i] = 1 }      # «трогаем» страницы — память реально занята
    $blocks.Add($b); $taken += $StepGB
    "{0:HH:mm:ss} занято {1:N1} ГБ, у Windows свободно {2:N1} ГБ" -f (Get-Date), $taken, (& $free)
}
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt $Seconds) {
    [Threading.Thread]::Sleep(10000)
    "{0:HH:mm:ss} держу {1:N1} ГБ, свободно {2:N1} ГБ" -f (Get-Date), $taken, (& $free)
}
$blocks.Clear(); [GC]::Collect()
"{0:HH:mm:ss} отпустил, свободно {1:N1} ГБ" -f (Get-Date), (& $free)
