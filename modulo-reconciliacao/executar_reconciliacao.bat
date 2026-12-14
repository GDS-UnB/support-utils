@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0"

set "PYTHON_EXE="
if exist "..\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=..\.venv\Scripts\python.exe"
) else (
    where python >nul 2>&1
    if %ERRORLEVEL%==0 (
        set "PYTHON_EXE=python"
    ) else (
        where py >nul 2>&1
        if %ERRORLEVEL%==0 (
            set "PYTHON_EXE=py"
        )
    )
)

if "%PYTHON_EXE%"=="" (
    echo [ERRO] Python nao encontrado no computador.
    echo Peca ajuda a equipe tecnica para criar o ambiente (.venv) ou instalar o Python.
    pause
    exit /b 1
)

:menu
cls
echo ============================================================
echo   Reconciliador Multi-Sinal de Bases (Guardioes da Saude)
echo ============================================================
echo.
echo   [1] Executar com a configuracao atual (config_reconciliacao.json)
echo   [2] Escolher os arquivos agora (modo guiado com janelas)
echo   [3] Sair
echo.
set /p OPCAO="Digite o numero da opcao desejada e aperte Enter: "

if "%OPCAO%"=="1" goto run_config
if "%OPCAO%"=="2" goto run_interactive
if "%OPCAO%"=="3" goto end
echo Opcao invalida. Tente novamente.
timeout /t 2 >nul
goto menu

:run_config
echo.
"%PYTHON_EXE%" "reconciliar.py" --perguntar-abrir
goto after_run

:run_interactive
echo.
"%PYTHON_EXE%" "reconciliar.py" --interativo --perguntar-abrir
goto after_run

:after_run
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ATENCAO] Ocorreu um problema durante a execucao. Leia a mensagem acima.
    pause
    exit /b %ERRORLEVEL%
)
echo.
pause

:end
endlocal
