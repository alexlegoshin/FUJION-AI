@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: починка Windows Phone SDK (шаг 33)
echo Возвращаю ссылку Windows Phone на E: и чиню пакеты WP 8.1 SDK (AppDeploy 8.1, XDE 8.1).
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\33_wp_fix.ps1"
echo.
echo Журнал: %~dp0logs\30_w10m\33_wp_fix.log
pause
