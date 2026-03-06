# Comprehensive Zensar Project Setup Check
Write-Host "==== Zensar Setup Verification ====" -ForegroundColor Green

# 1. Check .env file
Write-Host "`n[1] Checking .env configuration..." -ForegroundColor Cyan
$envPath = ".env"
if (Test-Path $envPath) {
    Write-Host "✓ .env file exists" -ForegroundColor Green
} else {
    Write-Host "✗ .env file not found" -ForegroundColor Red
}

# 2. Check backend Python environment
Write-Host "`n[2] Checking Backend Python..." -ForegroundColor Cyan
python --version

# 3. Check Flask
Write-Host "`n[3] Checking Flask..." -ForegroundColor Cyan
python -c "import flask; print('✓ Flask OK')" 2>&1

# 4. Check frontend dependencies
Write-Host "`n[4] Checking Frontend..." -ForegroundColor Cyan
Push-Location frontend
npm list react --depth=0 2>&1 | Select-String "@"
Pop-Location

# 5. Check Vite config
Write-Host "`n[5] Checking Vite config..." -ForegroundColor Cyan
if (Test-Path "frontend\vite.config.js") {
    Write-Host "✓ vite.config.js found" -ForegroundColor Green
} else {
    Write-Host "✗ vite.config.js not found" -ForegroundColor Red
}

# 6. Summary
Write-Host "`n==== READY TO START ====" -ForegroundColor Green
Write-Host "Backend:  python backend\api.py" -ForegroundColor Yellow
Write-Host "Frontend: cd frontend && npm run dev" -ForegroundColor Yellow
Write-Host "Open: http://localhost:3000" -ForegroundColor Yellow
