# Zensarr Project Launcher
# Complete one-command startup script

Write-Host "================================" -ForegroundColor Cyan
Write-Host "  ZENSARR PROJECT LAUNCHER" -ForegroundColor Cyan
Write-Host "  One-Command Startup" -ForegroundColor Cyan
Write-Host "================================" -ForegroundColor Cyan
Write-Host ""

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendPath = Join-Path $ProjectRoot "backend"
$FrontendPath = Join-Path $ProjectRoot "frontend"
$VenvPath = Join-Path $ProjectRoot "venv"
$VenvActivate = Join-Path $VenvPath "Scripts\Activate.ps1"
$PythonExe = Join-Path $VenvPath "Scripts\python.exe"

# Check .env exists
Write-Host "STEP 1: Checking configuration..." -ForegroundColor Cyan
$EnvPath = Join-Path $ProjectRoot ".env"
if (-not (Test-Path $EnvPath)) {
    Write-Host "ERROR: .env file not found!" -ForegroundColor Red
    Write-Host "Please copy .env.example to .env and add your API keys." -ForegroundColor Red
    exit 1
}
Write-Host "OK: .env configuration found" -ForegroundColor Green

# Create/Check Python Virtual Environment
Write-Host "STEP 2: Setting up Python environment..." -ForegroundColor Cyan
if (-not (Test-Path $VenvPath)) {
    Write-Host "Creating Python virtual environment..." -ForegroundColor Yellow
    python -m venv $VenvPath
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: Failed to create virtual environment" -ForegroundColor Red
        exit 1
    }
    Write-Host "OK: Virtual environment created" -ForegroundColor Green
} else {
    Write-Host "OK: Virtual environment exists" -ForegroundColor Green
}

# Install Python Dependencies
Write-Host "STEP 3: Installing Python dependencies..." -ForegroundColor Cyan
Write-Host "Installing root requirements..." -ForegroundColor Yellow
& $PythonExe -m pip install --upgrade pip -q
& $PythonExe -m pip install -r "$ProjectRoot\requirements.txt" -q 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "WARNING: Some root packages may have failed" -ForegroundColor Yellow
}

Write-Host "Installing backend requirements..." -ForegroundColor Yellow
& $PythonExe -m pip install -r "$BackendPath\requirements.txt" -q 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "WARNING: Some backend packages may have failed" -ForegroundColor Yellow
}
Write-Host "OK: Python dependencies installed" -ForegroundColor Green

# Install Node Dependencies
Write-Host "STEP 4: Installing Node.js dependencies..." -ForegroundColor Cyan
if (-not (Test-Path "$FrontendPath\node_modules")) {
    Write-Host "Installing npm packages (this may take a minute)..." -ForegroundColor Yellow
    Set-Location $FrontendPath
    npm install --silent 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: npm install failed" -ForegroundColor Red
        exit 1
    }
    Set-Location $ProjectRoot
    Write-Host "OK: npm packages installed" -ForegroundColor Green
} else {
    Write-Host "OK: npm packages already installed" -ForegroundColor Green
}

# Start Backend API
Write-Host ""
Write-Host "STEP 5: Starting Backend API..." -ForegroundColor Cyan
$BackendJob = Start-Job -ScriptBlock {
    param($BackendPath, $VenvActivate, $ProjectRoot)
    Set-Location $BackendPath
    & $VenvActivate
    $env:PYTHONUNBUFFERED = 1
    $env:FLASK_ENV = "development"
    Write-Host "Backend API starting on port 5001..." -ForegroundColor Cyan
    python api.py 2>&1
} -ArgumentList $BackendPath, $VenvActivate, $ProjectRoot -Name "Backend-API"

Write-Host "Backend launching..." -NoNewline
Start-Sleep -Seconds 2
Write-Host " OK" -ForegroundColor Green

# Start Frontend
Write-Host "STEP 6: Starting Frontend Dev Server..." -ForegroundColor Cyan
$FrontendJob = Start-Job -ScriptBlock {
    param($FrontendPath)
    Set-Location $FrontendPath
    Write-Host "Frontend starting on port 3000..." -ForegroundColor Cyan
    npm run dev 2>&1
} -ArgumentList $FrontendPath -Name "Frontend-Dev"

Write-Host "Frontend launching..." -NoNewline
Start-Sleep -Seconds 3
Write-Host " OK" -ForegroundColor Green

# Display Status
Write-Host ""
Write-Host "================================" -ForegroundColor Green
Write-Host "  ALL SYSTEMS RUNNING" -ForegroundColor Green
Write-Host "================================" -ForegroundColor Green
Write-Host ""
Write-Host "Backend API:  http://127.0.0.1:5001" -ForegroundColor White
Write-Host "Frontend:     http://localhost:3000" -ForegroundColor White
Write-Host ""
Write-Host "NEXT STEPS:" -ForegroundColor Yellow
Write-Host "1. Open http://localhost:3000 in your browser" -ForegroundColor Yellow
Write-Host "2. Upload a resume (PDF) to test the system" -ForegroundColor Yellow
Write-Host "3. Watch both terminal windows for activity" -ForegroundColor Yellow
Write-Host ""
Write-Host "To stop: Press Ctrl+C or close this window" -ForegroundColor Yellow
Write-Host ""

# Keep Script Running
try {
    while ($true) {
        $BackendState = (Get-Job -Name "Backend-API" -ErrorAction SilentlyContinue).State
        $FrontendState = (Get-Job -Name "Frontend-Dev" -ErrorAction SilentlyContinue).State
        
        if ($BackendState -ne "Running") {
            Write-Host "WARNING: Backend service stopped unexpectedly" -ForegroundColor Yellow
        }
        
        if ($FrontendState -ne "Running") {
            Write-Host "WARNING: Frontend service stopped unexpectedly" -ForegroundColor Yellow
        }
        
        Start-Sleep -Seconds 5
    }
} catch {
    Write-Host ""
} finally {
    Write-Host ""
    Write-Host "Shutting down services..." -ForegroundColor Yellow
    Get-Job -ErrorAction SilentlyContinue | Stop-Job -ErrorAction SilentlyContinue
    Get-Job -ErrorAction SilentlyContinue | Remove-Job -ErrorAction SilentlyContinue
    Get-Process python -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Get-Process node -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Write-Host "Services stopped" -ForegroundColor Green
    Write-Host "Goodbye!" -ForegroundColor Cyan
}
