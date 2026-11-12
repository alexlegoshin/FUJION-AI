@echo off
chcp 65001 >nul
title FUJION: admin steps 2 (guard)
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set "O=F:\Documents\Agents_Utilities\Claude Code\_outside"
set "S=%O%\steps"
set "RUN=powershell -NoProfile -ExecutionPolicy Bypass -File"
echo  [1/2] Автозапуск LHM + аварийный сторож ...
%RUN% "%S%\9_guard.ps1"
echo  [2/2] Дочистка меню Пуск ...
%RUN% "%S%\10_startmenu_fix.ps1"
echo.
echo ================= ИТОГИ =================
type "%O%\logs\9_guard.log"
type "%O%\logs\10_startmenu_fix.log"
echo.
pause