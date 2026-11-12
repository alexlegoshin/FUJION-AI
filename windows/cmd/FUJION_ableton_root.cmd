@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: Ableton в корень «Пуска» (шаг 40)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\40_ableton_root.ps1"
pause
