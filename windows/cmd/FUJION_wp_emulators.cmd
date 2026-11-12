@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%1' -Verb RunAs" & exit /b)
set PART=%1
if "%PART%"=="" set PART=1
title FUJION: Hyper-V, WP SDK 7.0/7.1, эмуляторы (шаг 31, часть %PART%)
echo Шаг 31, часть %PART%. Часть 1: Hyper-V + SDK 7.0 + 7.1, потом перезагрузка. Часть 2: эмуляторы 8.1.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\31_wp_emulators.ps1" -Part %PART%
echo.
echo Журнал: %~dp0logs\30_w10m\31_wp_emulators.log
pause
