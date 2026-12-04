@echo off
setlocal
cd /d "%~dp0"

echo ==================================================
echo   PawsHome - Auto Setup and Launcher (Windows)
echo ==================================================
echo.

set "PY_CMD="
where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py -3"
    goto :found_python
)
where python >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=python"
    goto :found_python
)

echo [ERROR] Python 3.11+ was not found on this PC.
echo Please install Python from https://www.python.org/downloads/
echo Make sure to check "Add Python to PATH" during installation.
pause
exit /b 1

:found_python
if exist ".venv\Scripts\python.exe" goto :check_deps
echo [1/4] Creating virtual environment (.venv)...
%PY_CMD% -m venv .venv
if errorlevel 1 (
    echo [ERROR] Failed to create virtual environment.
    pause
    exit /b 1
)

:check_deps
if exist ".venv\.deps_installed" goto :seed_db
echo [2/4] Installing required packages (first run only)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Package installation failed. Check internet connection.
    pause
    exit /b 1
)
type nul > ".venv\.deps_installed"

:seed_db
echo [3/4] Preparing database and sample shelter data...
".venv\Scripts\flask.exe" --app wsgi seed-data
if errorlevel 1 (
    echo [ERROR] Database initialization failed.
    pause
    exit /b 1
)

echo [4/4] Starting PawsHome at http://127.0.0.1:5000 ...
echo Press Ctrl+C in this window to stop the server.
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:5000"
".venv\Scripts\flask.exe" --app wsgi run
pause
