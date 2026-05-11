@echo off
setlocal EnableExtensions

REM ============================================================
REM cert-expiry-system / Windows start script
REM   - activate venv
REM   - open dashboard in browser (after 3s)
REM   - run uvicorn in foreground (Ctrl+C to stop)
REM ============================================================

cd /d "%~dp0"

if not exist backend\.venv\Scripts\activate.bat (
    echo [ERROR] backend\.venv not found. Run setup.bat first.
    pause
    exit /b 1
)

cd backend
call .venv\Scripts\activate.bat

REM Open the dashboard in the default browser after a short delay.
REM Spawn a detached PowerShell so the wait does not block uvicorn.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:8000/'"

echo.
echo ============================================
echo  cert-expiry-system starting...
echo  Dashboard: http://127.0.0.1:8000/
echo  Stop:      press Ctrl+C in this window
echo ============================================
echo.

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

echo.
echo Server stopped.
pause
endlocal
