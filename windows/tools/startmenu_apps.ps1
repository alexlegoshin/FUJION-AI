# Список программ из «Пуска» (все папки): папка | имя | exe | тип (Electron/Chromium, Qt, .NET, …) по файлам рядом с exe
$sh = New-Object -ComObject WScript.Shell
$roots = @("$env:ProgramData\Microsoft\Windows\Start Menu\Programs")
$out = foreach ($r in $roots) {
    Get-ChildItem $r -Recurse -Filter *.lnk -ErrorAction SilentlyContinue | % {
        $t = $null; try { $t = $sh.CreateShortcut($_.FullName).TargetPath } catch {}
        if ($t -and $t -match '\.exe$' -and (Test-Path $t)) {
            $d = Split-Path $t
            $kind = if ((Test-Path "$d\resources\app.asar") -or (Test-Path "$d\resources\app")) { 'Electron' }
                    elseif (Get-ChildItem $d -Filter 'chrome_elf.dll' -ErrorAction SilentlyContinue) { 'Chromium' }
                    elseif (Get-ChildItem $d -Filter 'Qt*Core.dll' -ErrorAction SilentlyContinue) { 'Qt' }
                    elseif (Get-ChildItem $d -Filter 'Qt*.dll' -ErrorAction SilentlyContinue) { 'Qt' }
                    elseif (Get-ChildItem $d -Filter 'libcef.dll' -ErrorAction SilentlyContinue) { 'CEF' }
                    elseif (Get-ChildItem $d -Filter '*.deps.json' -ErrorAction SilentlyContinue) { '.NET' }
                    else { '' }
            [pscustomobject]@{ Папка = (Split-Path $_.DirectoryName -Leaf); Имя = $_.BaseName; Exe = $t; Тип = $kind }
        }
    }
}
$out | Sort-Object Папка, Имя | Format-Table -AutoSize | Out-String -Width 250
