@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION - сжатие диска WSL
set "VHD=C:\WSL\Ubuntu-24.04\ext4.vhdx"
set "LOG=F:\Documents\Agents_Utilities\Claude Code\_outside\logs\wsl_compact.log"
echo.
echo   Сожмёт файл %VHD% — вернёт на диск C: место, освобождённое «Уборкой» в ЦУП.
echo   WSL и ЦУП будут ОСТАНОВЛЕНЫ, окна агентов закроются. Несохранённого в WSL быть не должно.
echo.
choice /c YN /m "  Y — сжать, N — отмена"
if errorlevel 2 exit /b
for %%F in ("%VHD%") do set "BEFORE=%%~zF"
echo.
echo [1/3] wsl --shutdown
wsl --shutdown
timeout /t 8 /nobreak >nul
echo [2/3] diskpart compact vdisk (долго: минуты, не закрывай окно)
> "%TEMP%\fujion_compact.txt" echo select vdisk file="%VHD%"
>> "%TEMP%\fujion_compact.txt" echo attach vdisk readonly
>> "%TEMP%\fujion_compact.txt" echo compact vdisk
>> "%TEMP%\fujion_compact.txt" echo detach vdisk
>> "%TEMP%\fujion_compact.txt" echo exit
diskpart /s "%TEMP%\fujion_compact.txt"
for %%F in ("%VHD%") do set "AFTER=%%~zF"
echo.
echo [3/3] было %BEFORE% байт, стало %AFTER% байт
>> "%LOG%" echo %date% %time%  было %BEFORE%  стало %AFTER%
echo.
echo   Готово. WSL поднимется сама при следующем запуске ЦУП.
pause