# Simple runner - starts both services and keeps them running
Write-Host "Starting Zensar Project..." -ForegroundColor Green

# Check if .env exists
$EnvPath = ".env"
if (-not (Test-Path $EnvPath)) {
    Write-Host "ERROR: .env file not found. Copy .env.example to .env and add your API keys." -ForegroundColor Red
    exit 1
}

Write-Host "Environment file found" -ForegroundColor Green
Write-Host "Starting Backend on port 5001..." -ForegroundColor Cyan

# Start backend in background using main api.py
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd backend; python api.py" -WindowStyle Minimized

Write-Host "Waiting for backend to initialize..." -ForegroundColor Yellow
Start-Sleep -Seconds 3

Write-Host "Starting Frontend on port 3000..." -ForegroundColor Cyan
# Start frontend in background
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd frontend; npm run dev" -WindowStyle Minimized

Write-Host "=== Zensar Running ===" -ForegroundColor Green
Write-Host "Backend API: http://127.0.0.1:5001" -ForegroundColor White
Write-Host "Frontend: http://localhost:3000" -ForegroundColor White
Write-Host "Check browser windows for services" -ForegroundColor Yellow
Write-Host "Close this window to stop services" -ForegroundColor Yellow

# Keep script running
try {
    while ($true) {
        Start-Sleep -Seconds 1
    }
} finally {
    Write-Host "Stopping services..." -ForegroundColor Red
    Get-Process python | Where-Object {$_.ProcessName -like "*api*"} | Stop-Process -Force -ErrorAction SilentlyContinue
    Get-Process node | Stop-Process -Force -ErrorAction SilentlyContinue
}
