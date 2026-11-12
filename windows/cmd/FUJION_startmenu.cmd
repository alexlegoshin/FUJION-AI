@echo off
chcp 65001 >nul
title FUJION: Пуск после OBS и Flowframes
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo  [1/1] Пуск: OBS и Flowframes в Media, WSL в Development, игры в Games ...
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\steps\17_startmenu_delta.ps1"
echo.
pause
