@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: шаг 44 — CoreCon 12 (GAC + реестр)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\44_corecon12_reg.ps1"
echo.
echo Журнал: %~dp0logs\44_corecon12_reg.log — напиши Claude «проверяй».
pause
