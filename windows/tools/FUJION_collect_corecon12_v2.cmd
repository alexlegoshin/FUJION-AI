@chcp 65001 >nul
@echo off
rem Сбор №2 для CoreCon 12 (FUJION, 09.11): запускать на ВТОРОМ ПК с флешки. Только читает систему и пишет на флешку.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0collect_corecon12_v2.ps1"
pause
