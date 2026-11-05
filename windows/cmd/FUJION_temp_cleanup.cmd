@echo off
chcp 65001 >nul
title Очистка C: — распаковки mitmdump и дампы падений WSL
set "T=%LOCALAPPDATA%\Temp"

tasklist /fi "imagename eq mitmdump.exe" | find /i "mitmdump.exe" >nul && (
  echo mitmdump запущен — сначала capture_stop.cmd в проекте theHunter.
  pause & exit /b 1
)

powershell -NoProfile -Command "'C: free before: {0:N1} GB' -f ((Get-PSDrive C).Free/1GB)"
echo.
rem _MEI* (распаковки mitmdump) НЕ трогать — перенесены в проект theHunter (решение Алексея 20.10)
echo Удаляю дампы падений WSL %T%\wsl-crashes  (~11.7 ГБ)...
del /f /q "%T%\wsl-crashes\*.dmp" 2>nul
echo.
powershell -NoProfile -Command "'C: free after:  {0:N1} GB' -f ((Get-PSDrive C).Free/1GB)"
echo.
echo Готово. Корзину очисти сам (там ~0.1 ГБ).
pause
