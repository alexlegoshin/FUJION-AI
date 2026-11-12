@echo off
chcp 65001 >nul
rem 08.10: видит ли findstr кириллицу в UTF-8 выводе (как в скриптах моста: chcp 65001)
echo ^<p^>Лучшая серия: 5 дней^</p^> > "%TEMP%\cyr_test.html"
echo --- findstr "Лучшая":
type "%TEMP%\cyr_test.html" | findstr "Лучшая" && echo НАШЁЛ || echo НЕ НАШЁЛ
echo --- PowerShell Select-String:
powershell -NoProfile -Command "if ((Get-Content -Raw -Encoding UTF8 '%TEMP%\cyr_test.html') -match 'Лучшая') { 'НАШЁЛ' } else { 'НЕ НАШЁЛ' }"
echo --- python:
C:\anaconda3\python.exe -c "import sys; print('НАШЁЛ' if 'Лучшая' in open(r'%TEMP%\cyr_test.html', encoding='utf-8').read() else 'НЕ НАШЁЛ')"
