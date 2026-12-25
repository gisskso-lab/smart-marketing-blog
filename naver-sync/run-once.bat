@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if not exist config.json (
    echo config.json not found. Run setup-windows.bat first.
    exit /b 1
)

echo [1/3] git pull ...
git -C .. pull --ff-only
if errorlevel 1 echo [warn] git pull failed - continuing with local files.

echo [2/3] Running sync_naver.py %* ...
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)
"%PY%" sync_naver.py %*
set "RC=%ERRORLEVEL%"

echo [3/3] Exit code: %RC%
for /f "delims=" %%F in ('dir /b /o-d logs\sync-*.log 2^>nul') do (
    echo Latest log: logs\%%F
    powershell -NoProfile -Command "Get-Content -Encoding UTF8 -Tail 25 'logs\%%F'" 2>nul
    goto :done
)
:done
exit /b %RC%
