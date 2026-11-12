@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "F:\Documents\Agents_Utilities\Claude Code\_outside\tools\headphones_swap_toggle.ps1"
timeout /t 3 >nul
