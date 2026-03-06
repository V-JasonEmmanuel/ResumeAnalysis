# How to Fix "404 Not Found" Errors

## Quick Diagnosis

The 404 error happens when the frontend tries to fetch data from an API endpoint that doesn't exist or the backend isn't running. Here's how to fix it:

### Step 1: Verify Backend is Running

**Check if backend started:**
```powershell
# In a terminal, run:
python backend\api.py

# You should see:
# ============================================================
# Starting Flask API on 127.0.0.1:5001 (debug=True)
# Frontend should connect to: http://localhost:3000
# ============================================================
```

If you don't see this, the backend isn't running. Fix it:
```powershell
cd backend
python api.py
```

### Step 2: Use the Debug Tool

Run the built-in debugging script:
```powershell
.\DEBUG_404.ps1
```

This will check:
- ✓ Backend is responding
- ✓ List all available API endpoints
- ✓ Database connectivity
- ✓ Frontend proxy working

### Step 3: Check Browser Console

Open browser DevTools (F12) → Console tab:
- Look for the exact failing URL
- Check what status code it's returning (404, 503, etc)
- Note the request path and method

**Example:**
```
GET http://localhost:3000/api/resumes 404 (Not Found)
```

### Step 4: Verify Endpoint Exists

Check if the endpoint actually exists in the API. Visit:
```
http://127.0.0.1:5001/api
```

This shows all available endpoints. If your endpoint isn't listed, it doesn't exist.

---

## Common 404 Causes & Fixes

### Issue 1: Backend Not Started
**Error:** All `/api/*` calls return 404

**Solution:**
```powershell
# Terminal 1
python backend\api.py

# Wait 2-3 seconds for startup
# Then in Terminal 2
cd frontend && npm run dev
```

**Why:** Frontend tries to fetch before backend is ready. Now it will retry automatically.

---

### Issue 2: Wrong Port Number
**Error:** All requests timeout or fail

**Solution:**
1. Check `.env` file has `FLASK_PORT=5001`
2. Check `frontend/vite.config.js` proxy target is `http://127.0.0.1:5001`
3. Check no other service is using port 5001

```powershell
# Test if port 5001 is in use:
netstat -ano | findstr :5001
```

---

### Issue 3: Frontend Proxy Not Working
**Error:** Requests go to frontend port (3000) instead of backend (5001)

**Solution:**
1. Verify `frontend/vite.config.js` has correct proxy:
```javascript
proxy: {
    '/api': {
        target: 'http://127.0.0.1:5001',
        changeOrigin: true,
    }
}
```

2. Restart dev server:
```powershell
cd frontend
npm run dev
```

---

### Issue 4: Missing Specific Endpoint
**Error:** Some endpoints work, but specific one returns 404

**Example:** `GET /api/graph/resume-123` returns 404

**Solution:**
1. Check if resume exists: `GET /api/resumes`
2. Check endpoint exists: `GET http://127.0.0.1:5001/api` (look for `/api/graph/<resume_id>`)
3. Check resume ID is valid (no typos, correct format)

---

### Issue 5: CORS or Mixed Content Error
**Error:** Request blocked or returns 0 status code

**Solution:**
This is usually HTTPS/HTTP mismatch. Fix:
1. Ensure both frontend and backend use HTTP (not HTTPS for localhost)
2. Check `vite.config.js` target uses `http://` not `https://`
3. Check all API calls use relative paths (`/api/...`) not absolute

---

## Advanced Debugging

### Check Which Endpoint is 404

Add this to browser console:
```javascript
// Log all fetch requests
const originalFetch = window.fetch;
window.fetch = function(...args) {
    console.log('Fetching:', args[0]);
    return originalFetch.apply(this, args)
        .then(r => {
            if (!r.ok) console.warn(`Got ${r.status} from:`, args[0]);
            return r;
        });
};
```

Now reload and check console for failing endpoints.

### Test Endpoints Directly

```powershell
# Test health
curl http://127.0.0.1:5001/api/health

# Test resumes list
curl http://127.0.0.1:5001/api/resumes

# Test specific endpoints
curl http://127.0.0.1:5001/api/debug
```

### Check Backend Logs

The backend logs which endpoints are being called. Look for:
```
[Backend Console]
INFO: GET /api/health
INFO: GET /api/resumes
WARNING: 404 Not Found: GET /api/nonexistent
```

---

## Prevention Tips

1. **Always start backend first:**
   ```powershell
   # Terminal 1
   python backend\api.py
   
   # Terminal 2 (wait 3 seconds)
   cd frontend && npm run dev
   ```

2. **Use the startup script:**
   ```powershell
   .\run-simple.ps1  # Opens both in separate windows
   ```

3. **Check browser console after reload** - it will show which endpoint failed

4. **Look at actual network request** - DevTools → Network tab shows exact URL and status

5. **Use the debug endpoint** - Visit `http://127.0.0.1:5001/api/debug` to see all routes

---

## API Endpoints Reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/health` | GET | Quick health check |
| `/api/status` | GET | Detailed status with DB |
| `/api/debug` | GET | List all endpoints |
| `/api/resumes` | GET | List all resumes |
| `/api/graph/{id}` | GET | Get skill graph |
| `/api/metrics/{id}` | GET | Get T-shape metrics |
| `/api/upload` | POST | Upload resume PDF |
| `/api/process-standalone` | POST | Process resume locally |
| `/api/rag-documents` | GET | List RAG documents |
| `/api/rag-upload` | POST | Upload RAG document |
| `/api/rag-chat` | POST | Chat with RAG |

For complete list:
```
http://127.0.0.1:5001/api
```

---

## If All Else Fails

1. **Clear everything:**
   ```powershell
   cd frontend && npm cache clean --force && npm install
   cd backend && pip install -r requirements.txt
   ```

2. **Restart completely:**
   - Close all terminals
   - Kill any remaining Python/Node processes
   - Start fresh: `.\run-simple.ps1`

3. **Check port conflicts:**
   ```powershell
   # Kill processes on ports 3000 and 5001
   Get-Process | Where-Object {$_.ProcessName -eq "node" -or $_.ProcessName -eq "python"} | Stop-Process
   ```

4. **Run debug tool:**
   ```powershell
   .\DEBUG_404.ps1
   ```

---

## Success Indicators

You'll know it's working when:
- ✅ Browser shows app without console errors
- ✅ `/api/health` returns `{"status": "healthy", ...}`
- ✅ `/api/resumes` returns an array (might be empty)
- ✅ No red errors in browser console
- ✅ No red errors in backend terminal

If you see these, the connection is working! 🎉

