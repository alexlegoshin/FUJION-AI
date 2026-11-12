@echo off
chcp 65001 >nul
title FUJION: сторож (без ложных тревог) + OBS
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo  [1/1] Сторож: тревога только после 45 с молчания датчиков. OBS Studio 32.2.2 -^> E:\Programs\obs-studio ...
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\16_guard_obs.ps1"
echo.
pause