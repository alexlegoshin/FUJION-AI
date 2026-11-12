@chcp 65001 >nul
@echo off
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
title FUJION: Anaconda и Jupyter → F:\Documents (шаг 41)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0steps\41_anaconda_docs.ps1"
pause
