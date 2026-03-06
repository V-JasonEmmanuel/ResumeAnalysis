# Debug 404 Errors Script
# Helps identify which API endpoint is returning 404

Write-Host "=== Zensar API Debug Tool ===" -ForegroundColor Green
Write-Host "`nTesting API connectivity..." -ForegroundColor Cyan

# Test if backend is running
$backendUrl = "http://127.0.0.1:5001"
$timeout = 5

Write-Host "`n[1] Testing Backend Health..." -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "$backendUrl/api/health" -TimeoutSec $timeout -ErrorAction Stop
    Write-Host "✓ Backend is running" -ForegroundColor Green
    Write-Host "  Status: $($response.StatusCode)" -ForegroundColor White
} catch {
    Write-Host "✗ Backend not responding" -ForegroundColor Red
    Write-Host "  Please start backend: python backend\api.py" -ForegroundColor Yellow
    exit 1
}

# Test API list endpoint
Write-Host "`n[2] Available API Endpoints..." -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "$backendUrl/api" -TimeoutSec $timeout -ErrorAction Stop
    $data = $response.Content | ConvertFrom-Json
    Write-Host "  Total endpoints: $($data.total_endpoints)" -ForegroundColor White
    Write-Host "  First 5 endpoints:" -ForegroundColor White
    $data.endpoints | Select-Object -First 5 | ForEach-Object {
        Write-Host "    - $($_.path) [$($_.methods -join ', ')]" -ForegroundColor Cyan
    }
} catch {
    Write-Host "✗ Could not fetch endpoint list" -ForegroundColor Red
}

# Test debug endpoint
Write-Host "`n[3] Debug Information..." -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "$backendUrl/api/debug" -TimeoutSec $timeout -ErrorAction Stop
    $data = $response.Content | ConvertFrom-Json
    Write-Host "  Python Version: $($data.debug_info.environment.python_version)" -ForegroundColor White
    Write-Host "  Port: $($data.debug_info.environment.port)" -ForegroundColor White
    Write-Host "  Database: $(if($data.debug_info.database.connected) { 'Connected ✓' } else { 'Disconnected ✗' })" -ForegroundColor $(if($data.debug_info.database.connected) { 'Green' } else { 'Yellow' })
} catch {
    Write-Host "✗ Could not fetch debug info" -ForegroundColor Red
}

# Test frontend connectivity
Write-Host "`n[4] Testing Frontend Proxy..." -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "http://localhost:3000/api/health" -TimeoutSec $timeout -ErrorAction Stop
    Write-Host "✓ Frontend proxy working" -ForegroundColor Green
} catch {
    Write-Host "⚠ Frontend not running (start with: cd frontend && npm run dev)" -ForegroundColor Yellow
}

Write-Host "`n=== Common Issues ===" -ForegroundColor Cyan
Write-Host "1. 404 on /api/resumes" -ForegroundColor White
Write-Host "   → Check endpoint exists: GET /api/resumes" -ForegroundColor Gray

Write-Host "`n2. 404 on /api/graph/{id}" -ForegroundColor White
Write-Host "   → Check database has resumes with that ID" -ForegroundColor Gray

Write-Host "`n3. Frontend can't reach backend" -ForegroundColor White
Write-Host "   → Check vite.config.js proxy target: http://127.0.0.1:5001" -ForegroundColor Gray

Write-Host "`n4. All endpoints return 404" -ForegroundColor White
Write-Host "   → Backend not running or API not initialized" -ForegroundColor Gray

Write-Host "`n=== Quick Fixes ===" -ForegroundColor Cyan
Write-Host "1. Restart backend: python backend\api.py" -ForegroundColor Yellow
Write-Host "2. Restart frontend: cd frontend && npm run dev" -ForegroundColor Yellow
Write-Host "3. Clear browser cache: Ctrl+Shift+Delete" -ForegroundColor Yellow
Write-Host "4. Check browser console for actual request URL" -ForegroundColor Yellow

Write-Host "`nDebug Complete!" -ForegroundColor Green
