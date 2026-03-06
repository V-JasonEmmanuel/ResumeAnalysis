# Zensar Fast Launcher - Skips heavy dependencies for quick startup

Write-Host "================================" -ForegroundColor Cyan
Write-Host "  ZENSAR FAST LAUNCHER" -ForegroundColor Cyan
Write-Host "  Quick Startup Mode" -ForegroundColor Cyan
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

# Quick minimal pip setup
Write-Host "STEP 3: Installing minimal Python packages..." -ForegroundColor Cyan
Write-Host "(Full installation happens in background)" -ForegroundColor Yellow
& $PythonExe -m pip install --upgrade pip --quiet --disable-pip-version-check

# Install only REQUIRED backend packages (skip torch, transformers for now)
$MinimalPackages = @(
    "Flask==3.0.0",
    "Flask-CORS==4.0.0",
    "python-dotenv==1.0.0",
    "PyPDF2==3.0.1",
    "numpy>=1.24.3,<2.0.0"
)

foreach ($package in $MinimalPackages) {
    Write-Host "  Installing $package..." -ForegroundColor Yellow
    & $PythonExe -m pip install $package --quiet --disable-pip-version-check --no-cache-dir 2>&1 | Out-Null
}
Write-Host "OK: Core packages ready" -ForegroundColor Green

# Install NPM (if not already done)
Write-Host "STEP 4: Checking Node packages..." -ForegroundColor Cyan
if (-not (Test-Path "$FrontendPath\node_modules")) {
    Write-Host "Installing npm packages..." -ForegroundColor Yellow
    Set-Location $FrontendPath
    npm install --no-save 2>&1 | Select-Object -Last 3
    Set-Location $ProjectRoot
    Write-Host "OK: Node packages installed" -ForegroundColor Green
} else {
    Write-Host "OK: Node packages already installed" -ForegroundColor Green
}

# Install remaining heavy packages in background
Write-Host ""
Write-Host "STEP 5: Starting background package installation..." -ForegroundColor Cyan
$PipJob = Start-Job -Name "PipInstall" -ScriptBlock {
    param($PythonExe, $BackendPath)
    Set-Location $BackendPath
    & $PythonExe -m pip install -r requirements.txt --quiet 2>&1 | Out-Null
} -ArgumentList $PythonExe, $BackendPath
Write-Host "Heavy packages installing (torch, transformers, etc.)..." -ForegroundColor Yellow
Write-Host "(Services will run with fallbacks while this completes)" -ForegroundColor Yellow

# Copy .env to backend if needed
$BackendEnv = Join-Path $BackendPath ".env"
if (Test-Path $EnvPath) {
    Copy-Item $EnvPath $BackendEnv -Force -ErrorAction SilentlyContinue
}

# Start Backend
Write-Host ""
Write-Host "STEP 6: Starting Backend API..." -ForegroundColor Cyan
$env:PYTHONUNBUFFERED = "1"
$BackendProc = Start-Process -FilePath $PythonExe -ArgumentList "api.py" `
    -WorkingDirectory $BackendPath -PassThru -WindowStyle Hidden
Write-Host "OK: Backend started (PID: $($BackendProc.Id))" -ForegroundColor Green

# Wait for backend to be ready
Write-Host "  Waiting for backend..." -ForegroundColor Yellow
$Ready = $false
for ($i = 0; $i -lt 15; $i++) {
    Start-Sleep -Seconds 1
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:5001/api/health" -UseBasicParsing -TimeoutSec 2 -ErrorAction SilentlyContinue
        if ($response.StatusCode -eq 200) { $Ready = $true; break }
    } catch {}
}
if ($Ready) {
    Write-Host "OK: Backend API responding on port 5001" -ForegroundColor Green
} else {
    Write-Host "WARNING: Backend may still be loading..." -ForegroundColor Yellow
}

# Start Frontend
Write-Host "STEP 7: Starting Frontend Server..." -ForegroundColor Cyan
$FrontendProc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npm run dev" `
    -WorkingDirectory $FrontendPath -PassThru -WindowStyle Hidden
Start-Sleep -Seconds 3
Write-Host "OK: Frontend started (PID: $($FrontendProc.Id))" -ForegroundColor Green

# Open browser
Start-Sleep -Seconds 2
Start-Process "http://localhost:3000"

# Display Status
Write-Host ""
Write-Host "================================" -ForegroundColor Green
Write-Host "  ALL SYSTEMS RUNNING" -ForegroundColor Green
Write-Host "================================" -ForegroundColor Green
Write-Host ""
Write-Host "Backend:  http://127.0.0.1:5001" -ForegroundColor White
Write-Host "Frontend: http://localhost:3000" -ForegroundColor White
Write-Host ""
Write-Host "Browser opened automatically." -ForegroundColor Cyan
Write-Host ""
Write-Host "IMPORTANT:" -ForegroundColor Yellow
Write-Host "- Background package installation may still be in progress" -ForegroundColor Yellow
Write-Host "- Some AI features may not work until complete" -ForegroundColor Yellow
Write-Host "- You can still upload resumes and use basic features" -ForegroundColor Yellow
Write-Host ""
Write-Host "Press Ctrl+C to stop all services" -ForegroundColor Yellow
Write-Host ""

# Monitor Services
try {
    $LastPipCheck = 0
    while ($true) {
        # Check pip job status periodically
        $PipState = (Get-Job -Name "PipInstall" -ErrorAction SilentlyContinue).State
        if ($LastPipCheck -eq 0 -and $PipState -eq "Completed") {
            Write-Host ""
            Write-Host "[BACKGROUND COMPLETE] Heavy packages installed!" -ForegroundColor Green
            Write-Host "All AI features now available." -ForegroundColor Green
            $LastPipCheck = 1
        }

        # Check if processes are still running
        if ($BackendProc.HasExited) {
            Write-Host "WARNING: Backend stopped unexpectedly!" -ForegroundColor Red
            break
        }

        Start-Sleep -Seconds 5
    }
} catch {
} finally {
    Write-Host ""
    Write-Host "Shutting down..." -ForegroundColor Yellow
    Get-Job -ErrorAction SilentlyContinue | Stop-Job -ErrorAction SilentlyContinue
    Get-Job -ErrorAction SilentlyContinue | Remove-Job -ErrorAction SilentlyContinue
    if (-not $BackendProc.HasExited) { Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue }
    if (-not $FrontendProc.HasExited) { Stop-Process -Id $FrontendProc.Id -Force -ErrorAction SilentlyContinue }
    Get-Process -Name "python" -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*Zensarr*" } | Stop-Process -Force -ErrorAction SilentlyContinue
    Get-Process -Name "node" -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*Zensarr*" } | Stop-Process -Force -ErrorAction SilentlyContinue
    Write-Host "Done!" -ForegroundColor Green
}
