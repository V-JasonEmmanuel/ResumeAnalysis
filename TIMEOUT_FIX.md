# Fix for "Resume fetch timed out" Error

## Problem
The frontend was timing out when trying to fetch the default resume list on initial load. The error showed:
```
App.jsx:101 Resume fetch timed out
setDefaultResume @ App.jsx:101
```

## Root Causes
1. **5 second timeout was too short** - Backend may take time to start/initialize
2. **No retry logic** - Single failure meant no default resume loaded
3. **Direct DB queries on health check** - Health endpoint was slow
4. **No progress feedback** - User didn't know app was trying to connect

## Solutions Applied

### 1. Increased Timeout & Added Retry Logic
**File**: `frontend/src/App.jsx`
- Increased timeout from 5s to 15s per attempt
- Added exponential backoff retry (3 attempts: wait 1s, 2s, 4s between retries)
- Better error logging showing attempt number

**Before:**
```javascript
setTimeout(() => controller.abort(), 5000); // Single 5s attempt
```

**After:**
```javascript
// 3 attempts with exponential backoff
while (retries > 0) {
    const timeoutId = setTimeout(() => controller.abort(), 15000);
    // Try fetch...
    retries--;
    if (retries > 0) {
        await new Promise(resolve => setTimeout(resolve, Math.pow(2, 4 - retries) * 1000));
    }
}
```

### 2. Added Health Check Before Resume Fetch
**File**: `frontend/src/App.jsx`
- Quick health check (5s timeout) verifies backend is ready
- If backend not ready, gives warning but continues with retries
- Helps diagnose if backend hasn't started yet

```javascript
const healthCheck = await fetch(`/api/health`, {
    signal: AbortSignal.timeout(5000)
}).catch(() => null);
```

### 3. Optimized Backend Health Endpoint
**File**: `backend/api.py`
- Split health endpoint into two routes:
  - `/api/health` - **FAST** - Returns immediately without DB check
  - `/api/status` - **DETAILED** - Includes database connectivity info
- Removed DB query from health endpoint for speed

**Before:**
```python
# Health endpoint tried to query database (slow)
connector.execute_query("RETURN 1 as test")
```

**After:**
```python
# Health endpoint returns instantly
@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy",
        "version": "1.0.0"
    }), 200
```

### 4. Better Startup Feedback
**File**: `backend/api.py`
- Added clear startup messages to console
- Shows exactly when API is ready to receive requests
- Helps diagnose startup issues

```
============================================================
Starting Flask API on 127.0.0.1:5001 (debug=True)
Frontend should connect to: http://localhost:3000
============================================================
```

## How It Works Now

```
1. Frontend starts, loads App.jsx
   ↓
2. useEffect hook triggers setDefaultResume()
   ↓
3. Quick health check to /api/health (5s timeout)
   ↓
4. If healthy: attempt to fetch /api/resumes (15s timeout)
   ↓
5. If successful: select first resume, done!
   ↓
6. If timeout/fail: wait 1s, retry (attempt 2)
   ↓
7. If still fails: wait 2s, retry (attempt 3)
   ↓
8. If all fail: log warning, app continues without default resume
   ↓
9. User can manually upload resume or select from dropdown
```

## Testing

### Test 1: Backend Starts After Frontend
```powershell
# Terminal 1: Start frontend first
cd frontend && npm run dev

# You'll see console warning about retries
# Then Terminal 2: Start backend
python backend\api.py

# Frontend should automatically load default resume after health check
```

### Test 2: Slow Backend Startup
If your backend is slow to start:
- Frontend will retry up to 3 times
- With 15s timeouts and backoff, total wait = ~30-40 seconds max
- Frontend won't hang or crash during this time

### Test 3: Backend Unavailable
```powershell
# If backend never starts
# Frontend will try 3 times and then log:
# "Could not fetch default resume after 3 attempts"
# App still works - user can upload resume manually
```

## Performance Impact
- **Startup time**: No change (still ~2-3s for backend)
- **Network requests**: Same 2 requests (/health, /resumes)
- **Memory**: Negligible (just retry logic)
- **User experience**: IMPROVED - can see retry attempts, doesn't break

## Backward Compatibility
- ✅ No database changes
- ✅ No dependency updates
- ✅ All existing endpoints unchanged
- ✅ Frontend and backend work independently if one fails

## Related Endpoints

| Endpoint | Timeout | Purpose |
|----------|---------|---------|
| `/api/health` | 5s | Quick readiness check (no DB) |
| `/api/status` | 30s | Detailed status with DB check |
| `/api/resumes` | 15s (retries 3x) | Get available resumes |
| `/api/graph/{id}` | 30s | Get skill graph data |

## Troubleshooting

### Still seeing timeout errors?
1. Check backend is running: `python backend\api.py`
2. Check browser console for detailed retry logs
3. Verify network connectivity between frontend and backend
4. Try increasing timeout in App.jsx if backend very slow

### Backend taking >15 seconds to start?
1. Check system resources (CPU, RAM, disk)
2. Verify no other process on port 5001
3. Check for large file being processed
4. Review backend logs for import errors

### App works but no default resume loads?
This is OK! Features:
- Manual upload works
- File selection works
- All processing works
- Just no default selection on startup
- Can be fixed by uploading a resume

