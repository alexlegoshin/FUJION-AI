@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: «Пуск», второй проход + сторож Chrome (шаг 36)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\36_startmenu_tidy2.ps1"
echo.
echo Журнал: %~dp0logs\36_startmenu_tidy2.log
pause
