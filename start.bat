@echo off
setlocal
cd /d "%~dp0"

title PINKU OCR - MODO DEMO
echo ============================================================
echo   PINKU OCR - Escaner de velas multiestrategia
echo   MODO DEMO: no ejecuta operaciones ni usa credenciales
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creando entorno virtual...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: no encontre Python. Instala Python 3.11 o superior.
        pause
        exit /b 1
    )
    echo [2/3] Instalando dependencias ^(puede tardar unos minutos^)...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: fallo la instalacion de dependencias.
        pause
        exit /b 1
    )
) else (
    echo [1/2] Entorno virtual listo.
)

echo [3/3] Generando grafico de demostracion...
".venv\Scripts\python.exe" tools\make_demo_chart.py

echo.
echo Iniciando PINKU OCR en http://127.0.0.1:8090 ...
echo.
".venv\Scripts\python.exe" run.py
pause
