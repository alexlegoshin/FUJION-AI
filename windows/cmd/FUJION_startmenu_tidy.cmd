@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: уборка «Пуска» (шаг 35)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\35_startmenu_tidy.ps1"
echo.
echo Журнал: %~dp0logs\35_startmenu_tidy.log
pause
