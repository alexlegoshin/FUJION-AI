@echo off
chcp 65001 >nul
net session >nul 2>&1 && goto :admin
if "%~1"=="" (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
) else (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%~1' -Verb RunAs"
)
exit /b
:admin
title FUJION - Wallpaper Engine на GTX 960
echo.
if /i "%~1"=="rollback" goto :rollback
echo   Wallpaper Engine будет рисовать на GTX 960: в его папку на G: ложатся d3d11.dll и dxgi.dll из DXVK 3.1.1 и файл dxvk.conf.
echo   Обои на несколько секунд пропадут, WE перезапустится.
echo   Если что-то пойдёт не так: FUJION_wallpaper_gpu960.cmd rollback, либо переустановка из Steam.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\15_wallpaper_dxvk.ps1"
goto :done
:rollback
echo   ОТКАТ: удалю d3d11.dll, dxgi.dll и dxvk.conf из папки Wallpaper Engine и перезапущу его.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\15_wallpaper_dxvk.ps1" -Rollback
:done
echo.
echo   Журнал: %~dp0logs\15_wallpaper_dxvk.log
pause