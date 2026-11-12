@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: переустановка WP 8.1 SDK (шаг 33b)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\33_wp_fix.ps1" -Install
echo.
echo Журнал: %~dp0logs\30_w10m\33_wp_fix.log
pause
