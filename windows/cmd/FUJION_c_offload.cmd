@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: разгрузка C: (шаг 32)
echo Переношу на E:\Programs\From C то, что SDK и Build Tools положили на C:. На старых местах - ссылки.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\32_c_offload.ps1"
echo.
echo Журнал: %~dp0logs\32_c_offload.log
pause
