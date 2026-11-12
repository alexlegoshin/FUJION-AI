chcp 65001 >nul
@echo off
rem Шаг 19: выключить гибернацию и быстрый запуск (hiberfil.sys 13.7 ГБ на C: уходит). Решение Алексея 30.09.
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
set LOG=F:\Documents\Agents_Utilities\Claude Code\_outside\logs\19_hibernate_off.log
echo [1/2] powercfg /h off
powercfg /h off
echo [2/2] проверка
(
  echo %date% %time%
  powercfg /a
  reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power" /v HiberbootEnabled
  if exist C:\hiberfil.sys (echo hiberfil.sys ЕЩЁ ЕСТЬ) else (echo hiberfil.sys удалён)
) > "%LOG%" 2>&1
type "%LOG%"
echo.
echo Готово. Место на C: освободилось сразу, перезагрузка не нужна.
pause
