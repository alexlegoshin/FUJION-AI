@echo off
chcp 65001 >nul
title FUJION: сторож v2 + живой тест
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set "O=F:\Documents\Agents_Utilities\Claude Code\_outside"
set "S=%O%\steps"
set "RUN=powershell -NoProfile -ExecutionPolicy Bypass -File"
echo  [1/2] Сторож v2: LHM от SYSTEM, флаг для WSL, пульс раз в минуту, архив сбоев ...
%RUN% "%S%\11_guard_upgrade.ps1"
echo.
echo  ============================================================
echo   [2/2] ЖИВОЙ ТЕСТ СТОРОЖА (подставные датчики: сокет 82 C)
echo   Будет: 2 окна FUJION guard, закроется подставной стресс-тест,
echo   в WSL погасится подставной llama-server, Windows назначит
echo   ВЫКЛЮЧЕНИЕ через 90 с - скрипт сам его отменит.
echo   СОХРАНИ ВСЁ ОТКРЫТОЕ. Если что-то пойдёт не так:
echo   Win+R  -^>  shutdown /a  -^>  Enter
echo  ============================================================
pause
%RUN% "%S%\12_guard_livetest.ps1"
echo.
echo ================= ИТОГИ =================
type "%O%\logs\11_guard_upgrade.log"
echo.
type "%O%\logs\12_guard_livetest.log"
echo.
pause