@chcp 65001 >nul
@echo off
rem Сбор №3 для CoreCon 12 (FUJION, 09.11): запускать на ВТОРОМ ПК с флешки. Только копирует на флешку.
rem Нужны описания платформы Windows Phone 8.1 для CoreCon 12 (у нас в addons только эмуляторы GDR1, нет базового ImageConfig).
robocopy "%ProgramData%\Microsoft\Phone Tools\CoreCon\12.0" "%~dp0corecon12_v3\ProgramData_CoreCon_12.0" /E /R:1 /W:1 /NP /NFL /NDL
robocopy "%ProgramData%\Microsoft\Phone Tools\CoreCon\11.0" "%~dp0corecon12_v3\ProgramData_CoreCon_11.0" /E /R:1 /W:1 /NP /NFL /NDL
dir /s /b "%~dp0corecon12_v3" > "%~dp0corecon12_v3\_list.txt"
echo Готово: %~dp0corecon12_v3
pause
