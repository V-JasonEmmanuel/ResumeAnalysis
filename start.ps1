# Start Zensarr Project - Backend + Frontend
Write-Host "Starting Zensarr Project..." -ForegroundColor Green

# Get current directory
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

# Check if .env exists
$EnvPath = Join-Path $ProjectRoot ".env"
if (-not (Test-Path $EnvPath)) {
    Write-Host "ERROR: .env file not found. Copy .env.example to .env and add your API keys." -ForegroundColor Red
    exit 1
}

Write-Host "Environment file found" -ForegroundColor Green

# Start Backend
Write-Host "Starting Backend on port 5001..." -ForegroundColor Cyan
$BackendJob = Start-Job -ScriptBlock {
    $ProjectRoot = "c:\Users\jason\OneDrive\Desktop\Zensarr"
    Set-Location (Join-Path $ProjectRoot "backend")
    & "c:\Users\jason\OneDrive\Desktop\Zensarr\venv\Scripts\python.exe" api.py
} -Name "Backend"

# Show backend output
Start-Sleep -Seconds 3
$BackendOutput = Receive-Job $BackendJob
if ($BackendOutput) {
    Write-Host "Backend Output:" -ForegroundColor Yellow
    $BackendOutput | Write-Host
}

# Wait for backend to start
Write-Host "Waiting for backend to initialize..." -ForegroundColor Yellow
Start-Sleep -Seconds 3

# Start Frontend
Write-Host "Starting Frontend on port 3000..." -ForegroundColor Cyan
$FrontendJob = Start-Job -ScriptBlock {
    param($Root)
    Set-Location (Join-Path $Root "frontend")
    npm run dev
} -ArgumentList $ProjectRoot -Name "Frontend"

# Show frontend output
Start-Sleep -Seconds 3
$FrontendOutput = Receive-Job $FrontendJob
if ($FrontendOutput) {
    Write-Host "Frontend Output:" -ForegroundColor Yellow
    $FrontendOutput | Write-Host
}

# Show status
Write-Host "=== Zensarr Running ===" -ForegroundColor Green
Write-Host "Backend: http://127.0.0.1:5001" -ForegroundColor White
Write-Host "Frontend: http://localhost:3000 (or 3001/3002 if busy)" -ForegroundColor White
Write-Host "Press Ctrl+C to stop both services" -ForegroundColor Yellow

# Wait for both jobs
try {
    $BackendJob | Wait-Job
    $FrontendJob | Wait-Job
} finally {
    Write-Host "Stopping services..." -ForegroundColor Red
    Stop-Job $BackendJob -ErrorAction SilentlyContinue
    Stop-Job $FrontendJob -ErrorAction SilentlyContinue
    Write-Host "Services stopped" -ForegroundColor Green
}
