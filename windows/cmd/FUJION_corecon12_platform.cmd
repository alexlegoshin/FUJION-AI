@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: шаг 45 — платформа CoreCon 12
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\45_corecon12_platform.ps1"
echo.
echo Журнал: %~dp0logs\45_corecon12_platform.log — напиши Claude «проверяй».
pause
