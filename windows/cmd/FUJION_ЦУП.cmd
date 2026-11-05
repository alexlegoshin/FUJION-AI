chcp 65001 >nul
@echo off
rem ЦУП FUJION: то же, что ярлык на рабочем столе — сеанс без окон (стек, пульт; закрыл ЦУП — wsl --shutdown)
wscript.exe //B //Nologo "%~dp0tools\FUJION_CUP.vbs"
