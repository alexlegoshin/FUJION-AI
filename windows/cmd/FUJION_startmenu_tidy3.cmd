@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: «Пуск», правки (шаг 37)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\37_startmenu_tidy3.ps1"
pause
