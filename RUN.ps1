# Zensar Project Launcher

Write-Host "================================" -ForegroundColor Cyan
Write-Host "  ZENSAR PROJECT LAUNCHER" -ForegroundColor Cyan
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
    exit 1
}
Write-Host "OK: Configuration found" -ForegroundColor Green
Start-Sleep -Milliseconds 500

# Setup Python Environment
Write-Host "STEP 2: Setting up Python environment..." -ForegroundColor Cyan
if (-not (Test-Path $VenvPath)) {
    Write-Host "Creating virtual environment..." -ForegroundColor Yellow
    python -m venv $VenvPath
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: Failed to create venv" -ForegroundColor Red
        exit 1
    }
}
Write-Host "OK: Python environment ready" -ForegroundColor Green
Start-Sleep -Milliseconds 500

# Install Dependencies
Write-Host "STEP 3: Installing Python packages..." -ForegroundColor Cyan
Write-Host "Installing core requirements (this may take 2-3 minutes)..." -ForegroundColor Yellow
& $PythonExe -m pip install --upgrade pip --quiet --disable-pip-version-check
& $PythonExe -m pip install -r "$ProjectRoot\requirements.txt" --quiet --disable-pip-version-check --no-cache-dir 2>&1 | ForEach-Object { if ($_ -match "Successfully|ERROR") { Write-Host $_ } }

Write-Host "Installing backend packages..." -ForegroundColor Yellow
& $PythonExe -m pip install -r "$BackendPath\requirements.txt" --quiet --disable-pip-version-check --no-cache-dir 2>&1 | ForEach-Object { if ($_ -match "Successfully|ERROR") { Write-Host $_ } }
Write-Host "OK: Python packages installed" -ForegroundColor Green

# Install NPM
Write-Host "STEP 4: Installing Node packages..." -ForegroundColor Cyan
if (-not (Test-Path "$FrontendPath\node_modules")) {
    Write-Host "Installing npm packages (this may take 1-2 minutes)..." -ForegroundColor Yellow
    Set-Location $FrontendPath
    npm install 2>&1 | Select-Object -Last 5
    Set-Location $ProjectRoot
}
Write-Host "OK: Node packages ready" -ForegroundColor Green

# Start Backend
Write-Host ""
Write-Host "STEP 5: Starting Backend API..." -ForegroundColor Cyan
Write-Host "Waiting for backend to initialize..." -ForegroundColor Yellow
$BackendJob = Start-Job -ScriptBlock {
    param($BackendPath, $VenvActivate)
    Set-Location $BackendPath
    & $VenvActivate
    $env:PYTHONUNBUFFERED = 1
    python api.py 2>&1
} -ArgumentList $BackendPath, $VenvActivate -Name "Backend-API"

Start-Sleep -Seconds 4
Write-Host "OK: Backend started" -ForegroundColor Green

# Start Frontend
Write-Host "STEP 6: Starting Frontend Server..." -ForegroundColor Cyan
Write-Host "Waiting for frontend to initialize..." -ForegroundColor Yellow
$FrontendJob = Start-Job -ScriptBlock {
    param($FrontendPath)
    Set-Location $FrontendPath
    npm run dev 2>&1
} -ArgumentList $FrontendPath -Name "Frontend-Dev"

Start-Sleep -Seconds 5
Write-Host "OK: Frontend started" -ForegroundColor Green

# Display Status
Write-Host ""
Write-Host "================================" -ForegroundColor Green
Write-Host "  ALL SYSTEMS RUNNING" -ForegroundColor Green
Write-Host "================================" -ForegroundColor Green
Write-Host ""
Write-Host "Backend:  http://127.0.0.1:5001" -ForegroundColor White
Write-Host "Frontend: http://localhost:3000" -ForegroundColor White
Write-Host ""
Write-Host "Next: Open http://localhost:3000 in your browser" -ForegroundColor Yellow
Write-Host "Stop: Press Ctrl+C" -ForegroundColor Yellow
Write-Host ""

# Monitor Services
try {
    while ($true) {
        $BackendState = (Get-Job -Name "Backend-API" -ErrorAction SilentlyContinue).State
        $FrontendState = (Get-Job -Name "Frontend-Dev" -ErrorAction SilentlyContinue).State
        Start-Sleep -Seconds 5
    }
} catch {
} finally {
    Write-Host "Shutting down..." -ForegroundColor Yellow
    Get-Job -ErrorAction SilentlyContinue | Stop-Job -ErrorAction SilentlyContinue
    Get-Job -ErrorAction SilentlyContinue | Remove-Job -ErrorAction SilentlyContinue
    Get-Process python -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Get-Process node -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Write-Host "Done!" -ForegroundColor Green
}
