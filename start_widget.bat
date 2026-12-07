@echo off
setlocal
cd /d "%~dp0"

title PINKU OCR - WIDGET (MODO DEMO)
echo ============================================================
echo   PINKU OCR - Widget de escritorio
echo   MODO DEMO: no ejecuta operaciones ni usa credenciales
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creando entorno virtual...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: no encontre Python. Instala Python 3.11 o superior.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Entorno virtual listo.
)

echo [2/4] Verificando dependencias...
".venv\Scripts\python.exe" -c "import PySide6, cv2" >nul 2>nul
if errorlevel 1 (
    echo       Instalando dependencias ^(puede tardar unos minutos^)...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: fallo la instalacion de dependencias.
        pause
        exit /b 1
    )
)

echo [3/4] Generando grafico de demostracion...
".venv\Scripts\python.exe" tools\make_demo_chart.py

echo [4/4] Iniciando widget...
echo.
echo El widget queda siempre visible y en la bandeja del sistema.
echo Atajo global: Ctrl+Alt+S ^(o Ctrl+Shift+S si esta ocupado^).
echo Doble clic en el widget: modo mini.
echo.
start "" ".venv\Scripts\pythonw.exe" run_widget.py
exit /b 0
