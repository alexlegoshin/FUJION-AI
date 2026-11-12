@echo off
chcp 65001 >nul
title FUJION: подкачка на G: (Seagate)
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo  [1/1] Подкачка: C: -^> G: (по выбору системы) + файл дампа 6 ГБ на C:. Применится после ПЕРЕЗАГРУЗКИ.
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\18_pagefile_seagate.ps1"
echo.
echo  Перезагрузись, когда закончатся загрузки моделей и стенд.
pause
