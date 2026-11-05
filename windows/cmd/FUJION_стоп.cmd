chcp 65001 >nul
@echo off
title FUJION — выключить стек
echo Выключить стек FUJION: модели, Диспетчер, мост, пульт и ВСЕ агенты в WSL (несохранённое у агентов пропадёт).
choice /c YN /n /m "Выключить? Y - да, N - нет: "
if errorlevel 2 exit /b
wsl --terminate Ubuntu-24.04
echo Готово: WSL остановлена. Снова поднять — FUJION_ЦУП.cmd
timeout /t 5 >nul
