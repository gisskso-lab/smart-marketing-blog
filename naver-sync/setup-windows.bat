@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo  naver-sync setup (Windows)
echo ============================================================

set "PY=python"
where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 goto :nopython
    set "PY=py -3"
)

echo [1/4] Creating virtual environment (.venv) ...
%PY% -m venv .venv
if errorlevel 1 goto :err
call ".venv\Scripts\activate.bat"

echo [2/4] Installing Python packages (playwright) ...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 goto :err

echo [3/4] Installing Chromium for Playwright (first run may take a few minutes) ...
python -m playwright install chromium
if errorlevel 1 goto :err

if exist config.json (
    echo [4/4] config.json already exists - keeping it.
) else (
    copy /Y config.example.json config.json >nul
    echo [4/4] Created config.json from config.example.json
    echo       Edit config.json and set "blog_id" to your Naver blog ID.
)

echo.
echo Setup complete!
echo.
echo Next steps:
echo   1. Edit config.json  -^>  "blog_id": your Naver blog ID (keep "mode": "draft")
echo   2. .venv\Scripts\python.exe sync_naver.py --login-check
echo   3. .venv\Scripts\python.exe sync_naver.py --dry-run
echo   4. .venv\Scripts\python.exe sync_naver.py
echo.
exit /b 0

:nopython
echo.
echo ERROR: Python was not found.
echo Install Python 3.10 or newer from https://www.python.org/downloads/
echo and check "Add python.exe to PATH" during installation.
exit /b 1

:err
echo.
echo Setup failed. See the messages above.
exit /b 1
