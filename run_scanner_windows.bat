@echo off
setlocal EnableExtensions EnableDelayedExpansion

rem Launcher interativo para Windows 11.
rem Uso direto: run_scanner_windows.bat "Z:\CQ\Equipamentos" "C:\Temp\saida_cq"

cd /d "%~dp0"

if not exist "cq_document_scanner\scanner.py" (
    echo.
    echo ERRO: Nao encontrei cq_document_scanner\scanner.py.
    echo Execute este arquivo .bat dentro da pasta do projeto, sem separar o .bat dos demais arquivos.
    pause
    exit /b 1
)

set "INPUT_DIR=%~1"
set "OUTPUT_DIR=%~2"
set "PYTHON_CMD="

if "%INPUT_DIR%"=="" (
    echo Informe a pasta de documentos do CQ.
    echo Exemplos:
    echo   Z:\CQ\Equipamentos
    echo   \\servidor\rede\CQ\Equipamentos
    set /p "INPUT_DIR=Pasta de entrada: "
)

if "%INPUT_DIR%"=="" (
    echo.
    echo ERRO: Nenhuma pasta de entrada informada.
    pause
    exit /b 1
)

if not exist "%INPUT_DIR%\" (
    echo.
    echo ERRO: A pasta de entrada nao existe ou nao esta acessivel:
    echo %INPUT_DIR%
    echo.
    echo Verifique se a unidade de rede esta mapeada ou se voce tem acesso ao caminho UNC.
    pause
    exit /b 1
)

if "%OUTPUT_DIR%"=="" (
    set "OUTPUT_DIR=%USERPROFILE%\Documents\saida_cq"
    echo.
    echo Nenhuma pasta de saida foi informada.
    echo Usando: %OUTPUT_DIR%
)

if not exist "%OUTPUT_DIR%" (
    mkdir "%OUTPUT_DIR%" >nul 2>nul
    if not !ERRORLEVEL!==0 (
        echo.
        echo ERRO: Nao consegui criar a pasta de saida:
        echo %OUTPUT_DIR%
        pause
        exit /b 1
    )
)

if exist ".venv\Scripts\python.exe" (
    set "PYTHON_CMD=.venv\Scripts\python.exe"
) else (
    where py >nul 2>nul
    if !ERRORLEVEL!==0 (
        set "PYTHON_CMD=py -3"
    ) else (
        where python >nul 2>nul
        if !ERRORLEVEL!==0 (
            set "PYTHON_CMD=python"
        )
    )
)

if "%PYTHON_CMD%"=="" (
    echo.
    echo ERRO: Python nao encontrado.
    echo Sem Python, o scanner completo nao consegue extrair texto de PDF, Word e Excel.
    call :ASK_POWERSHELL_FALLBACK
    exit /b !ERRORLEVEL!
)

echo.
echo Verificando Python...
%PYTHON_CMD% --version
if not !ERRORLEVEL!==0 (
    echo ERRO: Falha ao executar Python.
    call :ASK_POWERSHELL_FALLBACK
    exit /b !ERRORLEVEL!
)

echo.
echo Verificando dependencias basicas...
%PYTHON_CMD% -c "import pypdf, docx, openpyxl" >nul 2>nul
if not !ERRORLEVEL!==0 (
    echo.
    echo ERRO: Dependencias basicas nao instaladas neste Python.
    echo.
    echo Tente executar uma vez estes comandos na pasta do projeto:
    echo   py -3 -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
    echo.
    echo Se o comando py nao existir, troque a primeira linha por:
    echo   python -m venv .venv
    echo.
    echo Depois rode este .bat novamente.
    echo Se o pip ou a internet forem bloqueados, solicite apoio ao TI.
    call :ASK_POWERSHELL_FALLBACK
    exit /b !ERRORLEVEL!
)

echo.
echo Executando scanner completo em Python...
echo Entrada: %INPUT_DIR%
echo Saida:   %OUTPUT_DIR%
%PYTHON_CMD% -m cq_document_scanner.scanner "%INPUT_DIR%" --saida "%OUTPUT_DIR%"
set "SCAN_EXIT=!ERRORLEVEL!"

echo.
if "%SCAN_EXIT%"=="0" (
    echo Concluido. Verifique as saidas em:
    echo %OUTPUT_DIR%
) else (
    echo O scanner retornou erro: %SCAN_EXIT%
)

pause
exit /b %SCAN_EXIT%

:ASK_POWERSHELL_FALLBACK
echo.
echo Plano B: gerar inventario BASICO usando PowerShell.
echo Esse modo nao extrai texto de PDF/Word/Excel, mas lista arquivos, hashes,
echo duplicados, datas e tipo provavel pelo nome do arquivo.
set "RUN_PS="
set /p "RUN_PS=Deseja executar o inventario basico agora? (S/N): "
if /I "%RUN_PS%"=="S" goto RUN_POWERSHELL_FALLBACK
if /I "%RUN_PS%"=="SIM" goto RUN_POWERSHELL_FALLBACK
echo Operacao cancelada.
pause
exit /b 1

:RUN_POWERSHELL_FALLBACK
where powershell >nul 2>nul
if not !ERRORLEVEL!==0 (
    echo.
    echo ERRO: PowerShell tambem nao foi encontrado/liberado.
    echo Nesse caso, sera necessario pedir apoio ao TI ou rodar em outro computador liberado.
    pause
    exit /b 1
)
if not exist "collect_inventory_powershell.ps1" (
    echo.
    echo ERRO: Nao encontrei collect_inventory_powershell.ps1.
    pause
    exit /b 1
)
echo.
echo Executando inventario basico em PowerShell...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0collect_inventory_powershell.ps1" -InputDir "%INPUT_DIR%" -OutputDir "%OUTPUT_DIR%"
set "PS_EXIT=!ERRORLEVEL!"
echo.
if "%PS_EXIT%"=="0" (
    echo Inventario basico concluido. Verifique as saidas em:
    echo %OUTPUT_DIR%
) else (
    echo O inventario basico retornou erro: %PS_EXIT%
)
pause
exit /b %PS_EXIT%
