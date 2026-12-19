@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
call "executar_suporte.bat" --aba reconciliar
endlocal
