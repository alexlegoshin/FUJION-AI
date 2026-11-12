# Сбор №2 для CoreCon 12 (FUJION, 09.11). Запускать на ВТОРОМ ПК (где WPAD 8.1 работает). Только ЧИТАЕТ систему и пишет на флешку.
# Не хватает сборки Microsoft.VisualStudio.DeviceConnectivity.Interop.11.0 версии 12.0.0.0 и, вероятно, COM-регистрации
# нативных DLL из CoreCon\12.0 (ConMan2.dll и др. — у CoreCon 11.0 они прописаны в реестре как InprocServer32).
$ErrorActionPreference = 'Continue'
$OUT = Join-Path $PSScriptRoot 'corecon12_v2'
New-Item -ItemType Directory -Force "$OUT\GAC", "$OUT\reg" | Out-Null
"[1/3] GAC: Microsoft.VisualStudio.DeviceConnectivity.*, Microsoft.SmartDevice.*"
foreach ($g in 'GAC_MSIL', 'GAC_32', 'GAC_64') {
  Get-ChildItem "$env:WINDIR\Microsoft.NET\assembly\$g" -Directory -EA SilentlyContinue |
    Where-Object { $_.Name -like 'Microsoft.VisualStudio.DeviceConnectivity*' -or $_.Name -like 'Microsoft.SmartDevice*' } |
    ForEach-Object { New-Item -ItemType Directory -Force "$OUT\GAC\$g" | Out-Null; Copy-Item -LiteralPath $_.FullName -Destination "$OUT\GAC\$g\$($_.Name)" -Recurse -Force; "  $g\$($_.Name)" }
}
"[2/3] реестр: COM-классы, библиотеки типов и интерфейсы, указывающие на CoreCon\12.0"
$keys = New-Object System.Collections.Generic.HashSet[string]
foreach ($root in 'HKLM\SOFTWARE\WOW6432Node\Classes\CLSID', 'HKLM\SOFTWARE\Classes\CLSID', 'HKLM\SOFTWARE\WOW6432Node\Classes\TypeLib', 'HKLM\SOFTWARE\Classes\TypeLib') {
  $cur = $null
  foreach ($line in (& reg.exe query $root /s /f 'CoreCon\12.0' 2>$null)) {
    if ($line -match '^HKEY_') { $cur = $line.Trim() }
    elseif ($cur -and $line -match 'CoreCon\\12\.0') {
      $parts = $cur -split '\\'; $i = [Array]::IndexOf(($parts | ForEach-Object { $_.ToUpper() }), $(if ($root -match 'CLSID') { 'CLSID' } else { 'TYPELIB' }))
      if ($i -ge 0 -and $parts.Count -gt $i + 1) { [void]$keys.Add(($parts[0..($i + 1)] -join '\')) }
    }
  }
}
# интерфейсы, чей ProxyStubClsid32 указывает на найденные классы (ConManPS.dll)
$clsids = @($keys | Where-Object { $_ -match '\\CLSID\\' } | ForEach-Object { ($_ -split '\\')[-1] })
foreach ($root in 'HKLM\SOFTWARE\WOW6432Node\Classes\Interface', 'HKLM\SOFTWARE\Classes\Interface') {
  foreach ($c in $clsids) {
    $cur = $null
    foreach ($line in (& reg.exe query $root /s /f $c /d 2>$null)) { if ($line -match '^HKEY_') { $cur = $line.Trim() } elseif ($cur -and $line -match [regex]::Escape($c)) { $p = $cur -split '\\'; $j = [Array]::IndexOf(($p | ForEach-Object { $_.ToUpper() }), 'INTERFACE'); if ($j -ge 0) { [void]$keys.Add(($p[0..($j + 1)] -join '\')) } } }
  }
}
$n = 0; foreach ($k in $keys) { $n++; $f = "$OUT\reg\{0:D3}_{1}.reg" -f $n, (($k -split '\\')[-2] + '_' + ($k -split '\\')[-1]) -replace '[{}]', ''; & reg.exe export $k $f /y | Out-Null; "  $k" }
"  ключей: $n"
"[3/3] прочее: ключи CoreCon / SmartDevice в настройках Microsoft"
& reg.exe query 'HKLM\SOFTWARE\WOW6432Node\Microsoft' /s /f 'CoreCon' /k 2>$null | Out-File "$OUT\reg\_keys_corecon.txt" -Encoding UTF8
& reg.exe query 'HKLM\SOFTWARE\WOW6432Node\Microsoft' /s /f 'SmartDevice' /k 2>$null | Out-File "$OUT\reg\_keys_smartdevice.txt" -Encoding UTF8
Get-ChildItem $OUT -Recurse -File | ForEach-Object { $_.FullName.Substring($OUT.Length + 1) } | Out-File "$OUT\_list.txt" -Encoding UTF8
"Готово: $OUT"
