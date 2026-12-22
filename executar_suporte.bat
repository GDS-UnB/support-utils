@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0"
set "PYTHONPATH=%CD%\src"

set "BASE_PY="
if exist ".venv\Scripts\python.exe" set "BASE_PY=.venv\Scripts\python.exe"
if not defined BASE_PY (
    where py >nul 2>&1 && py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "BASE_PY=py -3"
)
if not defined BASE_PY (
    where python >nul 2>&1 && python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1 && set "BASE_PY=python"
)

if not defined BASE_PY (
    powershell -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('Python 3.10 ou superior nao foi encontrado neste computador.\n\nInstale o Python em python.org/downloads marcando a opcao \"Add Python to PATH\" e abra este arquivo novamente.', 'Central Guardioes da Saude', 'OK', 'Error')" >nul 2>&1
    exit /b 1
)

rem Etapa 1: verifica/instala dependencias em janela grafica minimalista (somente na 1a vez ou apos atualizacoes)
%BASE_PY% -m support_utils.hub.bootstrap_splash
if errorlevel 1 (
    exit /b 1
)

rem Etapa 2: abre o Hub Grafico sem janela preta de console
set "HUB_PYW=.venv\Scripts\pythonw.exe"
if exist "%HUB_PYW%" (
    start "" "%HUB_PYW%" -m support_utils %*
) else (
    ".venv\Scripts\python.exe" -m support_utils %*
)

endlocal
