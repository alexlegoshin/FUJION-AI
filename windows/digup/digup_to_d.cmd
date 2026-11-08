@chcp 65001 >nul
@echo off
title DigUp: индекс на D:
echo Закрой DigUp: значок в трее - Выход. Скрипт подождёт.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0digup_to_d.ps1"
pause
