@echo off
chcp 65001 >nul
title FUJION: тихая автоочистка + тест тревоги SMART
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Нужны права администратора - сейчас появится запрос UAC...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set "S=F:\Documents\Agents_Utilities\Claude Code\_outside\steps"
echo  [1/2] Автоочистка Downloads: запуск без мелькания окна + пробный прогон ...
echo        (если сейчас НИЧЕГО не мелькнуло - готово)
powershell -NoProfile -ExecutionPolicy Bypass -File "%S%\13_hidden_cleanup.ps1"
echo.
echo  [2/2] Тест тревоги SMART: должно появиться ОДНО окно "Проверка дисков"
echo        про Seagate (было 1870, стало 1880) - это тест, нажми OK.
powershell -NoProfile -ExecutionPolicy Bypass -File "%S%\14_smart_alarm_test.ps1"
echo.
pause