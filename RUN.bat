@echo off
REM ==========================================
REM ZENSAR - BATCH LAUNCHER (Alternative)
REM For Windows users who prefer .bat files
REM ==========================================

setlocal enabledelayedexpansion

echo.
echo ========================================
echo       ZENSAR PROJECT LAUNCHER
echo    One-Command Automated Startup
echo ========================================
echo.

cd /d "%~dp0"
set "ProjectRoot=%cd%"
set "BackendPath=%ProjectRoot%\backend"
set "FrontendPath=%ProjectRoot%\frontend"
set "VenvPath=%ProjectRoot%\venv"

REM Check .env exists
if not exist ".env" (
    echo ERROR: .env file not found!
    echo Please copy .env.example to .env and add your API keys.
    pause
    exit /b 1
)

echo [1/4] Creating Python virtual environment...
if not exist "%VenvPath%" (
    python -m venv "%VenvPath%"
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment
        echo Make sure Python 3.8^+ is installed and in PATH
        pause
        exit /b 1
    )
)
echo [OK]

echo [2/4] Installing Python dependencies...
call "%VenvPath%\Scripts\activate.bat"
python -m pip install --upgrade pip -q
python -m pip install -r "%ProjectRoot%\requirements.txt" -q
python -m pip install -r "%BackendPath%\requirements.txt" -q
echo [OK]

echo [3/4] Installing Node.js dependencies...
if not exist "%FrontendPath%\node_modules" (
    cd "%FrontendPath%"
    call npm install --silent
    if errorlevel 1 (
        echo ERROR: npm install failed
        pause
        exit /b 1
    )
    cd /d "%ProjectRoot%"
)
echo [OK]

echo [4/4] Starting services...
echo.
echo ========================================
echo    Starting Backend API on port 5001
echo    Starting Frontend on port 3000
echo ========================================
echo.

REM Start Backend
cd /d "%BackendPath%"
start "Zensar Backend API" cmd /k "python api.py"
cd /d "%ProjectRoot%"

timeout /t 3 /nobreak

REM Start Frontend
cd /d "%FrontendPath%"
start "Zensar Frontend" cmd /k "npm run dev"
cd /d "%ProjectRoot%"

timeout /t 3 /nobreak

echo.
echo ========================================
echo     ALL SYSTEMS RUNNING
echo ========================================
echo.
echo Backend API:  http://127.0.0.1:5001
echo Frontend:     http://localhost:3000
echo.
echo Open http://localhost:3000 in your browser
echo.
pause
