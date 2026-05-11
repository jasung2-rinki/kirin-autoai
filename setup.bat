@echo off
setlocal EnableExtensions

REM ============================================================
REM cert-expiry-system / Windows setup script (run once)
REM   - create venv
REM   - install dependencies
REM   - copy .env.example -> .env (only if .env missing)
REM   - alembic upgrade head
REM   - seed document_types
REM ============================================================

cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] python was not found on PATH. Install Python 3.11+ first.
    pause
    exit /b 1
)

if not exist backend (
    echo [ERROR] backend directory not found. Run this script from repo root.
    pause
    exit /b 1
)

cd backend

if not exist .venv (
    echo [1/5] Creating venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] venv creation failed.
        pause
        exit /b 1
    )
) else (
    echo [1/5] Reusing existing venv.
)

echo [2/5] Activating venv ...
call .venv\Scripts\activate.bat
if errorlevel 1 (
    echo [ERROR] venv activation failed.
    pause
    exit /b 1
)

echo [3/5] Installing dependencies (this may take a few minutes) ...
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
if errorlevel 1 (
    echo [ERROR] dependency install failed.
    pause
    exit /b 1
)

if not exist .env (
    if exist .env.example (
        copy /Y .env.example .env >nul
        echo [4/5] Created .env from .env.example.
        echo       Edit ANTHROPIC_API_KEY in .env for real LLM calls.
        echo       Set LLM_PROVIDER=mock to run without an API key.
    ) else (
        echo [WARN] .env.example missing - skipped .env creation.
    )
) else (
    echo [4/5] .env already exists - left as is.
)

echo [5/5] Running migrations and seed ...
python -m alembic upgrade head
if errorlevel 1 (
    echo [ERROR] alembic upgrade failed.
    pause
    exit /b 1
)
python -m app.seeds.seed_runner
if errorlevel 1 (
    echo [ERROR] seed runner failed.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Setup complete. Run start.bat to launch.
echo ============================================
echo.
pause
endlocal
